# -*- coding: utf-8 -*-
"""
vencimentos.py — Painel único de vencimentos (ASO, NR, CNH, experiência, EPI, documentos)
=======================================================================================
Junta numa lista só o que hoje fica espalhado em vários alertas, cada item com o
mesmo formato, e envia um resumo semanal ao gestor pelo WhatsApp.

Fontes reaproveitadas (não duplica regra de negócio):
  ASO         atestados.relatorio_asos_vencimento()
  NR          cursos_nr.alertas_cursos_nr()
  CNH         cnh.alertas_cnh_vencimento()
  Experiência dashboard_alertas.alertas_experiencia_vencendo()
  EPI         entrega_epi.data_validade (itens em uso) + epis.ca_validade (CA)
  Documentos  documentos_funcionario.validade (Arquivo Digital)

UI em vencimentos_ui.py (facade `aba_vencimentos`).
"""
from __future__ import annotations

import logging
import os
import threading
from datetime import date, timedelta
from typing import Callable

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

JANELA_PADRAO_DIAS = 60
CRITICO_DIAS = 15

TIPOS = ("ASO", "NR", "CNH", "Experiência", "EPI", "CA do EPI", "Documento")

# Configurações (tabela configuracoes) do aviso semanal
CHAVE_ATIVO = "vencimentos_wha_ativo"
CHAVE_DIA_SEMANA = "vencimentos_wha_dia_semana"     # 0 = segunda … 6 = domingo
CHAVE_ULTIMA_SEMANA = "vencimentos_wha_ultima_semana"  # "2026-W42"
CHAVE_TEL_GESTOR = "alertas_wha_tel_gestor"         # o mesmo telefone do aviso de férias

DIAS_SEMANA = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")


def _item(tipo: str, funcionario: str, descricao: str, vencimento, hoje: date) -> dict | None:
    """Item no formato único; None se a data for inválida."""
    try:
        d = vencimento if isinstance(vencimento, date) else date.fromisoformat(str(vencimento)[:10])
    except (TypeError, ValueError):
        return None
    dias = (d - hoje).days
    nivel = "vencido" if dias < 0 else "critico" if dias <= CRITICO_DIAS else "atencao"
    return {"tipo": tipo, "funcionario": funcionario or "—", "descricao": descricao,
            "vencimento": d.isoformat(), "dias": dias, "nivel": nivel}


# ─────────────────────────────────────────────────────────────────────────────
# COLETORES — cada um devolve itens no formato único
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_aso(hoje: date, janela: int) -> tuple[list[dict], int]:
    """(itens com vencimento na janela, quantidade sem ASO registrado)."""
    try:
        from utils.atestados import relatorio_asos_vencimento
    except ImportError:
        from atestados import relatorio_asos_vencimento
    itens, sem_aso = [], 0
    for r in relatorio_asos_vencimento():
        if r.get("status") == "SEM_ASO":
            sem_aso += 1
            continue
        dias = r.get("dias_restantes")
        if dias is None or dias > janela:
            continue
        it = _item("ASO", r["funcionario"], f"ASO periódico ({r.get('funcao', '—')})",
                   r.get("proximo_aso"), hoje)
        if it:
            itens.append(it)
    return itens, sem_aso


def _coletar_nr(hoje: date, janela: int) -> list[dict]:
    try:
        from utils.cursos_nr import alertas_cursos_nr
    except ImportError:
        from cursos_nr import alertas_cursos_nr
    itens = []
    for r in alertas_cursos_nr(dias_alerta=janela, dias_critico=CRITICO_DIAS):
        it = _item("NR", r["funcionario"], f"{r['nr_codigo']} — {r['nr_nome']}", r["vencimento"], hoje)
        if it:
            itens.append(it)
    return itens


def _coletar_cnh(hoje: date, janela: int) -> list[dict]:
    try:
        from utils.cnh import alertas_cnh_vencimento
    except ImportError:
        from cnh import alertas_cnh_vencimento
    itens = []
    for r in alertas_cnh_vencimento():
        it = _item("CNH", r["funcionario"], f"CNH categoria {r.get('categoria') or '—'}",
                   r["validade"], hoje)
        if it and it["dias"] <= janela:
            itens.append(it)
    return itens


def _coletar_experiencia(hoje: date, janela: int) -> list[dict]:
    try:
        from utils.dashboard_alertas import alertas_experiencia_vencendo
    except ImportError:
        from dashboard_alertas import alertas_experiencia_vencendo
    itens = []
    for r in alertas_experiencia_vencendo(dias=janela):
        it = _item("Experiência", r["nome"], "Fim do contrato de experiência", r["data_fim"], hoje)
        if it:
            itens.append(it)
    return itens


def _coletar_epi(hoje: date, janela: int) -> list[dict]:
    limite = (hoje + timedelta(days=janela)).isoformat()
    with get_connection() as conn:
        entregas = conn.execute(
            """SELECT e.funcionario, ep.nome, e.data_validade
               FROM entrega_epi e JOIN epis ep ON ep.id = e.epi_id
               WHERE e.devolvido = 0 AND e.data_validade IS NOT NULL AND e.data_validade != ''
                 AND date(e.data_validade) <= date(?)""",
            (limite,),
        ).fetchall()
        cas = conn.execute(
            """SELECT nome, ca_numero, ca_validade FROM epis
               WHERE ativo = 1 AND ca_validade IS NOT NULL AND ca_validade != ''
                 AND date(ca_validade) <= date(?)""",
            (limite,),
        ).fetchall()
    itens = []
    for func, nome_epi, validade in entregas:
        it = _item("EPI", func, f"{nome_epi} (item em uso)", validade, hoje)
        if it:
            itens.append(it)
    for nome_epi, ca, validade in cas:
        it = _item("CA do EPI", "—", f"{nome_epi} — CA {ca or 's/n'}", validade, hoje)
        if it:
            itens.append(it)
    return itens


def _coletar_documentos(hoje: date, janela: int) -> list[dict]:
    limite = (hoje + timedelta(days=janela)).isoformat()
    with get_connection() as conn:
        tabela = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='documentos_funcionario'"
        ).fetchone()
        if not tabela:
            return []
        rows = conn.execute(
            """SELECT nome_func, tipo_doc, arquivo_nome, validade FROM documentos_funcionario
               WHERE validade IS NOT NULL AND validade != '' AND date(validade) <= date(?)""",
            (limite,),
        ).fetchall()
    itens = []
    for func, tipo_doc, arquivo, validade in rows:
        it = _item("Documento", func, f"{tipo_doc or 'Documento'} — {arquivo or ''}".strip(" —"),
                   validade, hoje)
        if it:
            itens.append(it)
    return itens


_COLETORES: dict[str, Callable[[date, int], list[dict]]] = {
    "NR": _coletar_nr,
    "CNH": _coletar_cnh,
    "Experiência": _coletar_experiencia,
    "EPI": _coletar_epi,
    "Documento": _coletar_documentos,
}


def listar_vencimentos(janela: int = JANELA_PADRAO_DIAS, hoje: date | None = None) -> dict:
    """Junta todas as fontes. Retorna {itens, sem_aso, falhas}.

    itens: vencidos primeiro, depois por data. falhas: nomes das fontes que não
    puderam ser lidas (a tela avisa em vez de mostrar uma lista incompleta calada).
    """
    hoje = hoje or date.today()
    itens: list[dict] = []
    falhas: list[str] = []
    sem_aso = 0
    try:
        aso, sem_aso = _coletar_aso(hoje, janela)
        itens += aso
    except Exception as e:
        logger.warning("vencimentos: ASO — %s", e)
        falhas.append("ASO")
    for nome, coletor in _COLETORES.items():
        try:
            itens += coletor(hoje, janela)
        except Exception as e:
            logger.warning("vencimentos: %s — %s", nome, e)
            falhas.append(nome)
    itens.sort(key=lambda i: (i["dias"], i["tipo"], i["funcionario"]))
    return {"itens": itens, "sem_aso": sem_aso, "falhas": falhas}


# ─────────────────────────────────────────────────────────────────────────────
# RESUMO PARA O WHATSAPP
# ─────────────────────────────────────────────────────────────────────────────

_LIMITE_LINHAS = 25  # mensagem curta o bastante para ler no celular


def montar_resumo(dados: dict, hoje: date | None = None) -> str:
    hoje = hoje or date.today()
    itens = dados["itens"]
    vencidos = [i for i in itens if i["nivel"] == "vencido"]
    criticos = [i for i in itens if i["nivel"] == "critico"]
    linhas = [f"*📅 Vencimentos — Kitagawa ({hoje.strftime('%d/%m/%Y')})*", ""]
    if not itens:
        linhas.append("✅ Nada vencido nem vencendo nos próximos dias.")
    else:
        linhas.append(f"🔴 {len(vencidos)} vencido(s) · 🟠 {len(criticos)} em até {CRITICO_DIAS} dias · "
                      f"🟡 {len(itens) - len(vencidos) - len(criticos)} depois")
        linhas.append("")
        for i in itens[:_LIMITE_LINHAS]:
            icone = {"vencido": "🔴", "critico": "🟠"}.get(i["nivel"], "🟡")
            quando = (f"venceu há {-i['dias']}d" if i["dias"] < 0
                      else "vence hoje" if i["dias"] == 0 else f"vence em {i['dias']}d")
            quem = "" if i["funcionario"] == "—" else f"{i['funcionario']} — "
            linhas.append(f"{icone} {i['tipo']}: {quem}{i['descricao']} ({quando})")
        if len(itens) > _LIMITE_LINHAS:
            linhas.append(f"… e mais {len(itens) - _LIMITE_LINHAS}. Veja a tela 📅 Vencimentos.")
    if dados.get("sem_aso"):
        linhas.append(f"\n⚠️ {dados['sem_aso']} funcionário(s) sem ASO registrado.")
    if dados.get("falhas"):
        linhas.append(f"\n_Não foi possível ler: {', '.join(dados['falhas'])}._")
    return "\n".join(linhas)


# ─────────────────────────────────────────────────────────────────────────────
# AVISO SEMANAL
# ─────────────────────────────────────────────────────────────────────────────

def _cfg_get(chave: str, padrao: str = "") -> str:
    try:
        from utils.db_config import get_configuracao
    except ImportError:
        from db_config import get_configuracao
    valor = get_configuracao(chave, padrao)
    return padrao if valor is None else str(valor)


def _cfg_set(chave: str, valor: str) -> bool:
    try:
        from utils.db_config import set_configuracao
    except ImportError:
        from db_config import set_configuracao
    return set_configuracao(chave, valor)


def semana_iso(d: date) -> str:
    ano, semana, _ = d.isocalendar()
    return f"{ano}-W{semana:02d}"


def envio_semanal_devido(hoje: date | None = None) -> bool:
    """Ligado, já chegou o dia da semana escolhido e a semana ainda não recebeu."""
    hoje = hoje or date.today()
    if _cfg_get(CHAVE_ATIVO, "0") != "1":
        return False
    try:
        dia = int(_cfg_get(CHAVE_DIA_SEMANA, "0"))
    except ValueError:
        dia = 0
    if hoje.weekday() < dia:
        return False
    return _cfg_get(CHAVE_ULTIMA_SEMANA, "") != semana_iso(hoje)


def enviar_resumo(telefone: str, texto: str) -> dict:
    """Envia pela API oficial do WhatsApp (Meta). {'ok': bool, 'detalhe': str}"""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return {"ok": False, "detalhe": "Modo demonstração: envio desligado."}
    if not telefone:
        return {"ok": False, "detalhe": "Telefone do gestor não configurado."}
    try:
        from abas.whatsapp import _enviar_via_api
    except ImportError:
        from whatsapp import _enviar_via_api
    return _enviar_via_api(telefone, texto)


_trava_envio = threading.Lock()


def verificar_e_enviar_semanal(hoje: date | None = None) -> bool:
    """Envia o resumo da semana se devido. Chamado em segundo plano ao abrir o app.

    Marca a semana como enviada mesmo se a API falhar, para não repetir a cada
    sessão; a falha fica no log e o gestor ainda tem o botão manual na tela.
    """
    hoje = hoje or date.today()
    if not _trava_envio.acquire(blocking=False):
        return False
    try:
        if not envio_semanal_devido(hoje):
            return False
        _cfg_set(CHAVE_ULTIMA_SEMANA, semana_iso(hoje))
        texto = montar_resumo(listar_vencimentos(hoje=hoje), hoje)
        res = enviar_resumo(_cfg_get(CHAVE_TEL_GESTOR, ""), texto)
        if res.get("ok"):
            logger.info("vencimentos: resumo semanal enviado ao gestor")
        else:
            logger.warning("vencimentos: resumo semanal não enviado — %s", res.get("detalhe"))
        return bool(res.get("ok"))
    except Exception as e:
        logger.warning("vencimentos: falha no aviso semanal — %s", e)
        return False
    finally:
        _trava_envio.release()


def aba_vencimentos() -> None:
    """Facade — implementação em utils/vencimentos_ui.py."""
    try:
        from utils.vencimentos_ui import aba_vencimentos as _fn
    except ImportError:
        from vencimentos_ui import aba_vencimentos as _fn
    _fn()
