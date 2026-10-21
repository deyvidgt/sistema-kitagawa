# -*- coding: utf-8 -*-
"""
utils/aprovacao.py — Fluxo de aprovação de solicitações RH
===========================================================
DB helpers + UI (aba_aprovacoes) em módulo único.

Tipos:
    ferias        — Período de férias
    hora_extra    — Autorização de hora extra
    abono_falta   — Abono de falta justificada
    troca_escala  — Troca de turno / escala
    documento     — Declaração / comprovante (entregue em PDF ao aprovar)
    ajuste_ponto  — Esqueci de bater / horário errado (ao aprovar grava no ponto e recalcula)
    epi           — Requisição de EPI (ao aprovar registra a entrega na ficha de EPI e baixa o estoque)
    folha_ponto   — Foto/PDF da folha de ponto mandada pelo Portal (utils/folha_ponto_foto.py)
    atestado / documento_pessoal — Foto mandada pelo Portal (utils/documentos_portal.py)
    adiantamento  — Adiantamento / vale pedido no Portal (ao aprovar, entra em Vales para descontar na folha)
    correcao_cadastral — Correção de dado do cadastro

Ciclo: pendente → aprovado | rejeitado
Pedido de documento: ao aprovar, o documento (gerado preenchido por utils/documentos_rh.py
ou anexado pelo gestor) fica em solicitacoes_anexos e o funcionário baixa no Portal.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
except ImportError:
    from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

try:
    from utils.documentos_rh import DOCUMENTOS, GERAVEIS, DOC_RENDIMENTOS, gerar_documento
except ImportError:
    from documentos_rh import DOCUMENTOS, GERAVEIS, DOC_RENDIMENTOS, gerar_documento

try:
    from utils.db import _validar_identificador
except ImportError:
    from db import _validar_identificador

logger = logging.getLogger(__name__)

_ANEXO_MAX_MB = 5

# Correção cadastral: coluna do cadastro → rótulo. Ao aprovar, o valor novo é gravado no cadastro.
# Nome e CPF ficam de fora de propósito: mudam só pelo cadastro, conferindo o documento.
CAMPOS_CORRECAO: dict[str, str] = {
    "telefone": "Telefone",
    "email": "E-mail",
    "endereco": "Endereço",
    "estado_civil": "Estado civil",
    "grau_instrucao": "Escolaridade",
    "rg": "RG",
    "rg_uf": "RG — UF",
    "pis": "PIS",
    "ctps": "CTPS — número",
    "ctps_serie": "CTPS — série",
    "ctps_uf": "CTPS — UF",
    "titulo_eleitor": "Título de eleitor",
    "zona_eleitoral": "Zona eleitoral",
    "secao_eleitoral": "Seção eleitoral",
    "banco_codigo": "Banco (código)",
    "agencia_banco": "Agência",
    "conta_banco": "Conta bancária",
    "dependentes_salario_familia": "Dependentes (salário-família)",
}

_TIPOS: dict[str, str] = {
    "ferias":       "🌴 Férias",
    "hora_extra":   "⏰ Hora Extra",
    "abono_falta":  "📋 Abono de Falta",
    "troca_escala": "🔄 Troca de Escala",
    "documento":    "📄 Documento",
    "correcao_cadastral": "✏️ Correção Cadastral",
    "ajuste_ponto": "🕓 Ajuste de Ponto",
    "epi":          "🦺 Requisição de EPI",
    "folha_ponto":  "📷 Folha de Ponto",
    "atestado":     "🩺 Atestado",
    "documento_pessoal": "🪪 Documento Pessoal",
    "adiantamento": "💵 Adiantamento / Vale",
}
# Vêm só do Portal (não aparecem em "Nova Solicitação" do RH; vale o RH lança em Vales)
_TIPOS_DO_PORTAL = ("folha_ponto", "atestado", "documento_pessoal", "adiantamento")

_STATUS_LABEL: dict[str, str] = {
    "pendente":  "⏳ Pendente",
    "aprovado":  "✅ Aprovado",
    "rejeitado": "❌ Rejeitado",
}

_STATUS_COLOR: dict[str, str] = {
    "pendente":  "alerta",
    "aprovado":  "ok",
    "rejeitado": "perigo",
}


# ─── DB helpers ───────────────────────────────────────────────────────────────

def criar_solicitacao(
    tipo: str,
    funcionario: str,
    dados: dict,
    gestor: str | None = None,
) -> int:
    """Insere nova solicitação. Retorna o ID gerado."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO solicitacoes_aprovacao (tipo, funcionario, gestor, dados_json)
            VALUES (?, ?, ?, ?)
            """,
            (tipo, funcionario, gestor, json.dumps(dados, ensure_ascii=False)),
        )
        novo_id = cur.lastrowid or 0
    try:
        if _audit:
            _audit.registrar_criacao(
                "solicitacoes_aprovacao", novo_id,
                {"tipo": tipo, "funcionario": funcionario, "gestor": gestor, **dados},
            )
    except Exception:
        pass
    return novo_id


def listar_solicitacoes(
    status: str | None = None,
    funcionario: str | None = None,
    tipo: str | None = None,
    limite: int = 500,
) -> pd.DataFrame:
    """Retorna solicitações como DataFrame."""
    conds, params = [], []
    if status:
        conds.append("status = ?")
        params.append(status)
    if funcionario:
        conds.append("funcionario = ?")
        params.append(funcionario)
    if tipo:
        conds.append("tipo = ?")
        params.append(tipo)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"SELECT * FROM solicitacoes_aprovacao {where} ORDER BY criado_em DESC LIMIT {int(limite)}"
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("listar_solicitacoes: %s", e)
        return pd.DataFrame()


def _avisar_aprovacao(id_: int) -> None:
    """Webhook 'solicitacao.aprovada' (sistemas externos cadastrados em Configurações → Integrações)."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT tipo, funcionario, dados_json FROM solicitacoes_aprovacao WHERE id = ?", (id_,),
            ).fetchone()
        if not row:
            return
        try:
            from utils.webhooks import disparar
        except ImportError:
            from webhooks import disparar
        disparar("solicitacao.aprovada", {"id": id_, "tipo": row[0], "funcionario": row[1],
                                          "dados": json.loads(row[2] or "{}")})
    except Exception as e:
        logger.warning("aprovacao: webhook não disparado: %s", e)


def resolver_solicitacao(id_: int, novo_status: str, observacao: str = "") -> bool:
    """Aprova ou rejeita uma solicitação pendente. Retorna True em sucesso."""
    if novo_status not in ("aprovado", "rejeitado"):
        return False
    try:
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE solicitacoes_aprovacao
                SET status = ?,
                    observacao = ?,
                    resolvido_em = datetime('now','localtime')
                WHERE id = ? AND status = 'pendente'
                """,
                (novo_status, observacao, id_),
            )
        try:
            if _audit:
                _audit.registrar_edicao(
                    "solicitacoes_aprovacao", id_,
                    {"status": "pendente"},
                    {"status": novo_status, "observacao": observacao},
                )
        except Exception:
            pass
        if novo_status == "aprovado":
            _avisar_aprovacao(id_)
        _lembrar_aviso_whatsapp(id_, novo_status, observacao)
        return True
    except Exception as e:
        logger.error("resolver_solicitacao: %s", e)
        return False


def _lembrar_aviso_whatsapp(id_: int, status: str, observacao: str) -> None:
    """Depois de aprovar/recusar, a tela oferece 'Avisar pelo WhatsApp' (mensagem pronta)."""
    try:
        with get_connection() as conn:
            row = conn.execute("SELECT tipo, funcionario FROM solicitacoes_aprovacao WHERE id = ?",
                               (id_,)).fetchone()
        if row:
            st.session_state["_aviso_wa"] = {"funcionario": row[1], "tipo": _TIPOS.get(row[0], row[0]),
                                             "status": status, "observacao": observacao or ""}
    except Exception as e:
        logger.debug("aviso WhatsApp: %s", e)


def _botao_aviso_whatsapp() -> None:
    """💬 Avisar <funcionário> no WhatsApp — aparece depois de aprovar/recusar."""
    aviso = st.session_state.get("_aviso_wa")
    if not aviso:
        return
    try:
        from utils import portal_recursos as pr
    except ImportError:
        import portal_recursos as pr
    nome = aviso["funcionario"]
    tipo = aviso["tipo"].split(" ", 1)[-1]  # sem o emoji
    texto = pr.texto_resposta(nome, tipo, aviso["status"], aviso["observacao"])
    with st.container(border=True):
        st.markdown(f"**💬 Avisar {nome} no WhatsApp** que o pedido de {tipo.lower()} foi "
                    f"{'aprovado' if aviso['status'] == 'aprovado' else 'recusado'}?")
        c1, c2 = st.columns([3, 1])
        with c1:
            st.link_button("💬 Abrir o WhatsApp com a mensagem pronta",
                           pr.link_whatsapp(pr.telefone(nome), texto), width="stretch")
        with c2:
            if st.button("Dispensar", key="aviso_wa_ok", width="stretch"):
                st.session_state.pop("_aviso_wa", None)
                st.rerun()
        if not pr.telefone(nome):
            st.caption("Sem telefone no cadastro: o WhatsApp abre para você escolher o contato.")


def salvar_anexo(
    solicitacao_id: int,
    nome_arquivo: str,
    conteudo: bytes,
    mime: str = "application/pdf",
    origem: str = "gerado",
    usuario: str | None = None,
) -> None:
    """Grava (ou substitui) o documento entregue para a solicitação."""
    with get_connection() as conn:
        conn.execute("DELETE FROM solicitacoes_anexos WHERE solicitacao_id = ?", (int(solicitacao_id),))
        conn.execute(
            """INSERT INTO solicitacoes_anexos
                   (solicitacao_id, nome_arquivo, mime, conteudo, origem, criado_por)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (int(solicitacao_id), nome_arquivo, mime, bytes(conteudo), origem, usuario),
        )


def obter_anexo(solicitacao_id: int) -> dict | None:
    """Documento entregue: {nome_arquivo, mime, conteudo} ou None."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT nome_arquivo, mime, conteudo FROM solicitacoes_anexos WHERE solicitacao_id = ?",
                (int(solicitacao_id),),
            ).fetchone()
    except Exception as e:
        logger.error("obter_anexo: %s", e)
        return None
    if not row:
        return None
    return {"nome_arquivo": row[0], "mime": row[1], "conteudo": bytes(row[2])}


def ids_com_anexo(ids) -> set[int]:
    """Quais destas solicitações têm documento entregue (sem carregar os arquivos)."""
    ids = [int(i) for i in ids]
    if not ids:
        return set()
    try:
        with get_connection() as conn:
            marcas = ",".join("?" * len(ids))
            rows = conn.execute(
                f"SELECT solicitacao_id FROM solicitacoes_anexos WHERE solicitacao_id IN ({marcas})", ids
            ).fetchall()
        return {int(r[0]) for r in rows}
    except Exception as e:
        logger.error("ids_com_anexo: %s", e)
        return set()


def aprovar_com_documento(
    id_: int,
    nome_arquivo: str,
    conteudo: bytes,
    mime: str = "application/pdf",
    origem: str = "gerado",
    usuario: str | None = None,
    observacao: str = "",
) -> bool:
    """Grava o documento e aprova a solicitação. Sem documento gravado, não aprova."""
    try:
        salvar_anexo(id_, nome_arquivo, conteudo, mime, origem, usuario)
    except Exception as e:
        logger.error("aprovar_com_documento: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


def respostas_nao_vistas(funcionario: str) -> pd.DataFrame:
    """Pedidos do funcionário já aprovados/negados que ele ainda não viu no Portal."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT id, tipo, status, dados_json, observacao, resolvido_em
                   FROM solicitacoes_aprovacao
                   WHERE funcionario = ? AND status != 'pendente' AND COALESCE(visto_portal, 0) = 0
                   ORDER BY resolvido_em DESC""",
                conn, params=[funcionario],
            )
    except Exception as e:  # coluna ainda não migrada: sem avisos, sem erro
        logger.error("respostas_nao_vistas: %s", e)
        return pd.DataFrame()


def marcar_vistas(funcionario: str, ids) -> None:
    """Marca as respostas como vistas — só as do próprio funcionário."""
    ids = [int(i) for i in ids]
    if not ids:
        return
    marcas = ",".join("?" * len(ids))
    with get_connection() as conn:
        conn.execute(
            f"UPDATE solicitacoes_aprovacao SET visto_portal = 1 "
            f"WHERE funcionario = ? AND id IN ({marcas})",
            [funcionario, *ids],
        )


def valores_atuais(funcionario: str) -> dict:
    """Valores de hoje no cadastro para os campos corrigíveis que existem na tabela."""
    try:
        with get_connection() as conn:
            existentes = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            cols = [c for c in CAMPOS_CORRECAO if c in existentes]
            if not cols:
                return {}
            for c in cols:
                _validar_identificador(c, "valores_atuais")
            row = conn.execute(
                f"SELECT {', '.join(cols)} FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) LIMIT 1",
                (funcionario,),
            ).fetchone()
    except Exception as e:
        logger.error("valores_atuais: %s", e)
        return {}
    if not row:
        return {}
    return {c: ("" if v is None else str(v)) for c, v in zip(cols, row)}


def aplicar_correcoes(funcionario: str, correcoes: list[dict], usuario: str | None = None) -> None:
    """Grava no cadastro os valores novos (só campos de CAMPOS_CORRECAO). Levanta erro se falhar."""
    validas = [c for c in correcoes if c.get("campo") in CAMPOS_CORRECAO]
    if not validas:
        raise ValueError("Nenhum campo corrigível nesta solicitação.")
    with get_connection() as conn:
        existentes = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
        faltando = [c["campo"] for c in validas if c["campo"] not in existentes]
        if faltando:
            raise ValueError(f"Campo(s) inexistente(s) no cadastro: {', '.join(faltando)}")
        for c in validas:
            _validar_identificador(c["campo"], "aplicar_correcoes")
        sets = ", ".join(f"{c['campo']} = ?" for c in validas)
        cur = conn.execute(
            f"UPDATE funcionarios SET {sets} WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?))",
            [str(c.get("novo", "")).strip() for c in validas] + [funcionario],
        )
        if getattr(cur, "rowcount", 1) == 0:
            raise ValueError(f"Funcionário não encontrado: {funcionario}")
    try:
        if _audit:
            _audit.registrar_edicao(
                "funcionarios", 0,
                {c["campo"]: c.get("atual", "") for c in validas},
                {c["campo"]: c.get("novo", "") for c in validas},
                usuario,
            )
    except Exception:
        pass
    try:
        from utils.cache import invalidar
    except ImportError:
        try:
            from cache import invalidar
        except ImportError:
            invalidar = None
    if invalidar:
        try:
            invalidar("funcionarios")
        except Exception:
            pass


def aprovar_correcao(id_: int, funcionario: str, correcoes: list[dict],
                     usuario: str | None = None, observacao: str = "") -> bool:
    """Grava as correções no cadastro e aprova. Se a gravação falhar, a solicitação continua pendente."""
    try:
        aplicar_correcoes(funcionario, correcoes, usuario)
    except Exception as e:
        logger.error("aprovar_correcao: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


def formulario_correcoes(funcionario: str, prefixo: str) -> list[dict]:
    """Escolhe um ou mais campos e informa o valor correto. Devolve só o que mudou de verdade."""
    atuais = valores_atuais(funcionario)
    disponiveis = [c for c in CAMPOS_CORRECAO if c in atuais] or list(CAMPOS_CORRECAO)
    escolhidos = st.multiselect(
        "O que precisa corrigir?", disponiveis, format_func=lambda c: CAMPOS_CORRECAO[c],
        key=f"{prefixo}_campos", placeholder="Escolha um ou mais dados",
    )
    correcoes = []
    for campo in escolhidos:
        atual = atuais.get(campo, "")
        novo = st.text_input(
            f"{CAMPOS_CORRECAO[campo]} — valor correto",
            key=f"{prefixo}_novo_{campo}",
            help=f"Hoje no cadastro: {atual or '(vazio)'}",
            placeholder=f"Hoje: {atual}" if atual else "Hoje: (vazio)",
        )
        if novo.strip() and novo.strip() != atual.strip():
            correcoes.append({"campo": campo, "rotulo": CAMPOS_CORRECAO[campo],
                              "atual": atual, "novo": novo.strip()})
    return correcoes


def limpar_formulario(prefixos: tuple[str, ...], mensagem: str) -> None:
    """Pede para esvaziar os campos (chaves que começam com os prefixos) e guarda a mensagem de
    sucesso para depois do rerun — sem isso a observação continuava escrita depois de enviar.
    A limpeza é feita por mostrar_aviso_envio(), ANTES de os campos serem desenhados."""
    st.session_state["_limpar_campos"] = tuple(prefixos)
    st.session_state["_aviso_envio"] = mensagem
    st.rerun()


def mostrar_aviso_envio() -> None:
    """Esvazia os campos pedidos por limpar_formulario() e mostra (uma vez) a confirmação.
    Chamar no topo do formulário, antes dos widgets: só apagar a chave não basta (o navegador
    devolve o texto antigo); atribuir o valor vazio antes do widget existir, sim."""
    prefixos = st.session_state.pop("_limpar_campos", None)
    if prefixos:
        for chave in [k for k in list(st.session_state.keys()) if str(k).startswith(prefixos)]:
            valor = st.session_state[chave]
            if isinstance(valor, str):
                st.session_state[chave] = ""
            elif isinstance(valor, list):
                st.session_state[chave] = []
            elif isinstance(valor, date):
                st.session_state[chave] = date.today()
            else:
                del st.session_state[chave]
    msg = st.session_state.pop("_aviso_envio", None)
    if msg:
        st.success(msg)


# ─── Ajuste de ponto ─────────────────────────────────────────────────────────

HORARIOS_PONTO: tuple[tuple[str, str], ...] = (
    ("entrada", "Entrada"), ("almoco_ida", "Saída p/ almoço"),
    ("almoco_retorno", "Volta do almoço"), ("saida", "Saída"),
)


def _hora_ok(valor: str) -> bool:
    import re
    return not valor or bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", valor))


def batidas_do_dia(funcionario: str, data_iso: str) -> dict:
    """Horários gravados no ponto daquele dia ({campo: 'HH:MM' ou ''})."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT entrada, almoco_ida, almoco_retorno, saida FROM registros "
                "WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) AND data = ? LIMIT 1",
                (funcionario, data_iso),
            ).fetchone()
    except Exception as e:
        logger.error("batidas_do_dia: %s", e)
        row = None
    return {c: (str(row[i])[:5] if row and row[i] else "") for i, (c, _) in enumerate(HORARIOS_PONTO)}


def formulario_ajuste_ponto(funcionario: str, prefixo: str) -> dict | None:
    """Dia + horários corretos (já preenchidos com o que está no ponto) + motivo.
    Devolve os dados do pedido, ou None se faltar algo (mostrando o erro)."""
    dia = st.date_input("Dia do ajuste", value=date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key=f"{prefixo}_dia")
    data_iso = dia.isoformat()
    atual = batidas_do_dia(funcionario, data_iso)
    st.caption("No ponto hoje: " + " · ".join(f"{rot} {atual[c] or '—'}" for c, rot in HORARIOS_PONTO))
    cols = st.columns(2)
    novos = {}
    for i, (campo, rotulo) in enumerate(HORARIOS_PONTO):
        with cols[i % 2]:
            novos[campo] = st.text_input(rotulo, value=atual[campo], placeholder="HH:MM", max_chars=5,
                                         key=f"{prefixo}_{campo}_{data_iso}").strip()
    motivo = st.text_input("Motivo", placeholder="Ex.: esqueci de bater a saída",
                           key=f"{prefixo}_motivo")
    return {"data": data_iso, "atual": atual, "horarios": novos, "motivo": motivo.strip()}


def validar_ajuste_ponto(dados: dict) -> str:
    """'' se o pedido está ok; senão a mensagem do problema."""
    novos, atual = dados.get("horarios") or {}, dados.get("atual") or {}
    ruins = [rot for c, rot in HORARIOS_PONTO if not _hora_ok(novos.get(c, ""))]
    if ruins:
        return f"Use o formato HH:MM em: {', '.join(ruins)}."
    if not (novos.get("entrada") and novos.get("saida")):
        return "Informe ao menos a entrada e a saída do dia."
    if all(novos.get(c, "") == atual.get(c, "") for c, _ in HORARIOS_PONTO):
        return "Nenhum horário mudou."
    if not dados.get("motivo"):
        return "Informe o motivo do ajuste."
    return ""


def aplicar_ajuste_ponto(funcionario: str, dados: dict) -> dict:
    """Grava os horários no ponto (registros e registros_ponto) e recalcula as horas do dia.
    Levanta erro se não conseguir; devolve as horas recalculadas."""
    erro = validar_ajuste_ponto({**dados, "motivo": dados.get("motivo") or "-"})
    if erro and erro != "Nenhum horário mudou.":
        raise ValueError(erro)
    try:
        from utils.db_registros import inserir_registro
        from utils.calculos_lote import recalcular_horas_dia
    except ImportError:
        from db_registros import inserir_registro
        from calculos_lote import recalcular_horas_dia
    horarios = {c: (dados["horarios"].get(c) or None) for c, _ in HORARIOS_PONTO}
    with get_connection() as conn:
        if not inserir_registro(conn, {"nome": funcionario, "data": dados["data"], **horarios}):
            raise ValueError("Não foi possível gravar os horários no ponto.")
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM registros WHERE nome = ? AND data = ?",
                           (funcionario, dados["data"])).fetchone()
    if not row:
        raise ValueError("Registro de ponto não encontrado depois de gravar.")
    horas = recalcular_horas_dia(int(row[0]))
    if horas is None:
        raise ValueError("Não foi possível recalcular as horas do dia.")
    try:
        from utils.cache import invalidar
    except ImportError:
        try:
            from cache import invalidar
        except ImportError:
            invalidar = None
    if invalidar:
        try:
            invalidar("registros")
        except Exception:
            pass
    return horas


def aprovar_ajuste_ponto(id_: int, funcionario: str, dados: dict, observacao: str = "") -> bool:
    """Grava o ajuste no ponto, recalcula e aprova. Se a gravação falhar, continua pendente."""
    try:
        aplicar_ajuste_ponto(funcionario, dados)
    except Exception as e:
        logger.error("aprovar_ajuste_ponto: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


# ─── Férias, abono e troca de escala ─────────────────────────────────────────
# Ao aprovar, o pedido vira registro de verdade. Hora extra não grava nada: as extras
# batidas no ponto já entram sozinhas no banco de horas (lançar aqui contaria em dobro).

def _invalidar(*tabelas: str) -> None:
    try:
        from utils.cache import invalidar
    except ImportError:
        try:
            from cache import invalidar
        except ImportError:
            return
    try:
        invalidar(*tabelas)
    except Exception:
        pass


def _marcar_escala(conn, nome: str, dia_iso: str, status: str) -> None:
    conn.execute(
        "INSERT INTO escala (nome, data, status) VALUES (?, ?, ?) "
        "ON CONFLICT(nome, data) DO UPDATE SET status=excluded.status",
        (nome, dia_iso, status),
    )


def periodo_do_pedido(dados: dict) -> tuple[date, date]:
    """(início, fim) do pedido. A tela de Aprovações grava inicio/fim (abono: data);
    o Portal do Colaborador grava data_inicio/data_fim."""
    ini = dados.get("inicio") or dados.get("data_inicio") or dados.get("data")
    fim = dados.get("fim") or dados.get("data_fim") or ini
    return date.fromisoformat(str(ini)[:10]), date.fromisoformat(str(fim)[:10])


def aplicar_ferias(funcionario: str, dados: dict) -> None:
    """Grava as férias (tabela ferias + escala 'Férias' em cada dia). Levanta erro se conflitar."""
    ini, fim = periodo_do_pedido(dados)
    if fim < ini:
        raise ValueError("O fim das férias é antes do início.")
    with get_connection() as conn:
        conflito = conn.execute(
            "SELECT data_inicio, data_fim FROM ferias WHERE nome_funcionario = ? "
            "AND data_inicio <= ? AND data_fim >= ? LIMIT 1",
            (funcionario, fim.isoformat(), ini.isoformat()),
        ).fetchone()
        if conflito:
            raise ValueError(f"Conflita com férias já registradas: {conflito[0]} → {conflito[1]}.")
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, observacao) VALUES (?, ?, ?, ?)",
            (funcionario, ini.isoformat(), fim.isoformat(), "Aprovada em Aprovações"),
        )
        for i in range((fim - ini).days + 1):
            _marcar_escala(conn, funcionario, (ini + timedelta(days=i)).isoformat(), "Férias")
    _invalidar("ferias", "escala")


def aplicar_abono(funcionario: str, dados: dict) -> None:
    """Falta abonada: os dias ficam como 'Dispensa' na escala (não contam como falta sem justificativa)."""
    ini, fim = periodo_do_pedido(dados)
    if fim < ini:
        raise ValueError("O fim do período é antes do início.")
    with get_connection() as conn:
        for i in range((fim - ini).days + 1):
            _marcar_escala(conn, funcionario, (ini + timedelta(days=i)).isoformat(), "Dispensa")
    _invalidar("escala")


def aplicar_troca_escala(funcionario: str, dados: dict) -> str | None:
    """Data original vira Folga e a nova vira Trabalho. Se o substituto for funcionário cadastrado,
    ele fica como Trabalho na data original. Devolve o nome do substituto marcado (ou None)."""
    orig = date.fromisoformat(dados["data_original"]).isoformat()
    nova = date.fromisoformat(dados["data_nova"]).isoformat()
    if orig == nova:
        raise ValueError("A data original e a nova são iguais.")
    sub = (dados.get("substituto") or "").strip()
    with get_connection() as conn:
        achado = conn.execute(
            "SELECT nome FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(?) LIMIT 1", (sub,),
        ).fetchone() if sub else None
        _marcar_escala(conn, funcionario, orig, "Folga")
        _marcar_escala(conn, funcionario, nova, "Trabalho")
        if achado:
            _marcar_escala(conn, achado[0], orig, "Trabalho")
    _invalidar("escala")
    return achado[0] if achado else None


# ─── Requisição de EPI ────────────────────────────────────────────────────────

MOTIVOS_EPI = ("Primeira entrega", "Troca por desgaste", "Troca por dano", "Perda", "Outro")


def epis_disponiveis() -> list[dict]:
    """EPIs ativos do catálogo: [{id, nome, ca, estoque}]."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT id, nome, COALESCE(ca_numero, ''), COALESCE(estoque, 0) FROM epis WHERE ativo = 1 ORDER BY nome"
            ).fetchall()
    except Exception as e:  # tabela ainda não criada (banco novo)
        logger.warning("epis_disponiveis: %s", e)
        return []
    return [{"id": int(r[0]), "nome": r[1], "ca": r[2], "estoque": int(r[3] or 0)} for r in rows]


def formulario_epi(prefixo: str) -> dict | None:
    """EPI, tamanho, quantidade e motivo. None se não houver EPI cadastrado (mostra o aviso)."""
    try:
        from utils.epi_db import TAMANHOS_PADRAO
    except ImportError:
        from epi_db import TAMANHOS_PADRAO
    epis = epis_disponiveis()
    if not epis:
        st.info("Nenhum EPI cadastrado no catálogo.")
        return None
    por_id = {e["id"]: e for e in epis}
    c1, c2 = st.columns([3, 2])
    epi_id = c1.selectbox("EPI", list(por_id), key=f"{prefixo}_epi",
                          format_func=lambda i: f"{por_id[i]['nome']}" + (f" (CA {por_id[i]['ca']})" if por_id[i]["ca"] else ""))
    tamanho = c2.selectbox("Tamanho", TAMANHOS_PADRAO, key=f"{prefixo}_tam")
    c3, c4 = st.columns([1, 2])
    qtd = c3.number_input("Quantidade", min_value=1, max_value=20, value=1, step=1, key=f"{prefixo}_qtd")
    motivo = c4.selectbox("Motivo", MOTIVOS_EPI, key=f"{prefixo}_motivo")
    return {"epi_id": int(epi_id), "epi": por_id[epi_id]["nome"], "tamanho": tamanho,
            "quantidade": int(qtd), "motivo": motivo}


def aplicar_epi(funcionario: str, dados: dict) -> None:
    """Registra a entrega (entrega_epi) e baixa o estoque. Levanta erro se faltar estoque."""
    qtd = int(dados.get("quantidade") or 1)
    with get_connection() as conn:
        row = conn.execute("SELECT nome, COALESCE(estoque, 0) FROM epis WHERE id = ? AND ativo = 1",
                           (int(dados["epi_id"]),)).fetchone()
        if not row:
            raise ValueError("EPI não encontrado ou inativo no catálogo.")
        if int(row[1]) < qtd:
            raise ValueError(f"Estoque insuficiente de {row[0]}: {int(row[1])} disponível(is), pedido {qtd}.")
        conn.execute(
            "INSERT INTO entrega_epi (funcionario, epi_id, tamanho, quantidade, data_entrega, data_validade, "
            "responsavel, observacao) VALUES (?, ?, ?, ?, ?, '', ?, ?)",
            (funcionario, int(dados["epi_id"]), dados.get("tamanho", ""), qtd, date.today().isoformat(),
             "Requisição aprovada", f"Requisição: {dados.get('motivo', '')}"),
        )
        conn.execute("UPDATE epis SET estoque = MAX(0, estoque - ?), updated_at = datetime('now','localtime') "
                     "WHERE id = ?", (qtd, int(dados["epi_id"])))


def aplicar_adiantamento(funcionario: str, dados: dict) -> None:
    """Lança em Vales para descontar na folha do mês (ou do mês seguinte, se a do mês já fechou)."""
    try:
        from utils.vales import competencia, folha_fechada, lancar_vale
    except ImportError:
        from vales import competencia, folha_fechada, lancar_vale
    hoje = date.today()
    comp = competencia(hoje.month, hoje.year)
    if folha_fechada(funcionario, comp):
        prox = (hoje.replace(day=1) + timedelta(days=32))
        comp = competencia(prox.month, prox.year)
    tipo = "adiantamento" if dados.get("tipo_vale") == "adiantamento" else "vale"
    lancar_vale(funcionario, float(dados.get("valor") or 0), hoje, comp, tipo=tipo,
                descricao=("Pedido pelo Portal" + (f" — {dados['motivo']}" if dados.get("motivo") else "")),
                usuario="Aprovações")


_APLICAR = {"ferias": aplicar_ferias, "abono_falta": aplicar_abono, "troca_escala": aplicar_troca_escala,
            "epi": aplicar_epi, "adiantamento": aplicar_adiantamento}


def aprovar_e_aplicar(id_: int, tipo: str, funcionario: str, dados: dict, observacao: str = "") -> str:
    """Grava o efeito do pedido (férias, abono, troca de escala) e aprova.
    Devolve '' se deu certo; senão o motivo, e a solicitação continua pendente."""
    aplicar = _APLICAR.get(tipo)
    if aplicar:
        try:
            aplicar(funcionario, dados)
        except Exception as e:
            logger.error("aprovar_e_aplicar(%s): %s", tipo, e)
            return str(e)
    if not resolver_solicitacao(id_, "aprovado", observacao):
        return "Não foi possível gravar a aprovação."
    return ""


def efeito_da_aprovacao(tipo: str, dados: dict) -> str:
    """Texto curto do que acontece ao aprovar (mostrado ao gestor antes do botão)."""
    if tipo == "ferias":
        return "Ao aprovar, as férias entram na tela Férias e na escala."
    if tipo == "abono_falta":
        return "Ao aprovar, o período fica como Dispensa (falta abonada) na escala."
    if tipo == "troca_escala":
        txt = (f"Ao aprovar, {dados.get('data_original')} vira Folga e {dados.get('data_nova')} "
               "vira Trabalho na escala")
        return txt + (f"; {dados['substituto']} fica como Trabalho no dia original." if dados.get("substituto") else ".")
    if tipo == "epi":
        est = next((e["estoque"] for e in epis_disponiveis() if e["id"] == dados.get("epi_id")), None)
        return ("Ao aprovar, a entrega é registrada na ficha de EPI do funcionário e sai do estoque"
                + (f" ({est} disponível(is) hoje)." if est is not None else "."))
    if tipo == "hora_extra":
        return ("A aprovação vale como autorização. As horas entram no banco de horas "
                "sozinhas quando forem batidas no ponto.")
    if tipo == "adiantamento":
        return ("Ao aprovar, o valor entra em 💵 Vales e é descontado na folha do mês "
                "(ou do mês seguinte, se a do mês já estiver fechada).")
    return ""


def correcoes_da_solicitacao(dados: dict) -> list[dict]:
    """Lista de correções do pedido (formato novo) ou [] (pedido antigo, de um campo em texto livre)."""
    return [c for c in dados.get("correcoes") or [] if isinstance(c, dict)]


def _contar_pendentes() -> int:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM solicitacoes_aprovacao WHERE status = 'pendente'"
            ).fetchone()
            return row[0] if row else 0
    except Exception:
        return 0


# ─── UI ───────────────────────────────────────────────────────────────────────

def _secao_nova_solicitacao(usuario: str) -> None:
    with st.container(border=True):
        st.markdown("#### 📝 Nova Solicitação")
        mostrar_aviso_envio()
        nomes = listar_nomes_funcionarios_ativos()
        if not nomes:
            st.info("Nenhum funcionário ativo encontrado.")
            return

        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox(
                "Funcionário", nomes,
                index=nomes.index(usuario) if usuario in nomes else 0,
                key="aprov_func",
            )
        with c2:
            tipo_key = st.selectbox(
                "Tipo de solicitação",
                [k for k in _TIPOS if k not in _TIPOS_DO_PORTAL],
                format_func=lambda k: _TIPOS[k],
                key="aprov_tipo",
            )

        dados: dict = {}

        if tipo_key == "ferias":
            c3, c4 = st.columns(2)
            with c3:
                dados["inicio"] = str(st.date_input("Início", value=date.today(), key="aprov_ferias_ini", format="DD/MM/YYYY"))
            with c4:
                dados["fim"] = str(st.date_input("Fim", value=date.today(), key="aprov_ferias_fim", format="DD/MM/YYYY"))
            dados["dias"] = (
                (date.fromisoformat(dados["fim"]) - date.fromisoformat(dados["inicio"])).days + 1
            )

        elif tipo_key == "hora_extra":
            c3, c4 = st.columns(2)
            with c3:
                dados["data"] = str(st.date_input("Data", value=date.today(), key="aprov_he_data", format="DD/MM/YYYY"))
            with c4:
                dados["horas"] = st.number_input("Horas extras", min_value=0.5, max_value=12.0,
                                                  value=1.0, step=0.5, key="aprov_he_h")

        elif tipo_key == "abono_falta":
            dados["data"] = str(st.date_input("Data da falta", value=date.today(), key="aprov_ab_data", format="DD/MM/YYYY"))
            dados["motivo"] = st.text_input("Motivo", key="aprov_ab_motivo")

        elif tipo_key == "troca_escala":
            c3, c4 = st.columns(2)
            with c3:
                dados["data_original"] = str(st.date_input("Data original", key="aprov_te_orig", format="DD/MM/YYYY"))
            with c4:
                dados["data_nova"] = str(st.date_input("Nova data", key="aprov_te_nova", format="DD/MM/YYYY"))
            dados["substituto"] = st.selectbox(
                "Substituto (opcional)", [""] + [n for n in nomes if n != func], key="aprov_te_sub",
                format_func=lambda n: n or "— ninguém —")

        elif tipo_key == "documento":
            dados["documento"] = st.selectbox("Documento desejado", DOCUMENTOS, key="aprov_doc_tipo")

        elif tipo_key == "correcao_cadastral":
            dados["correcoes"] = formulario_correcoes(func, "aprov_cc")

        elif tipo_key == "ajuste_ponto":
            dados.update(formulario_ajuste_ponto(func, "aprov_ap"))

        elif tipo_key == "epi":
            dados.update(formulario_epi("aprov_epi") or {})

        observacao = st.text_area("Observação (opcional)", height=68, key="aprov_obs")
        if observacao:
            dados["observacao_solicitante"] = observacao

        if st.button("📤 Enviar Solicitação", type="primary", width="stretch",
                     key="aprov_btn_enviar"):
            if tipo_key == "correcao_cadastral" and not dados.get("correcoes"):
                st.error("Informe ao menos um valor correto diferente do atual.")
                return
            if tipo_key == "ajuste_ponto" and validar_ajuste_ponto(dados):
                st.error(validar_ajuste_ponto(dados))
                return
            if tipo_key == "epi" and not dados.get("epi_id"):
                st.error("Cadastre o EPI no catálogo antes de pedir.")
                return
            if tipo_key == "ferias" and dados["dias"] < 1:
                st.error("O fim das férias é antes do início.")
                return
            if tipo_key == "troca_escala" and dados["data_original"] == dados["data_nova"]:
                st.error("A data original e a nova são iguais.")
                return
            try:
                novo_id = criar_solicitacao(tipo_key, func, dados)
            except Exception as e:
                _exibir_erro(e, "enviar a solicitação")
                return
            limpar_formulario(("aprov_obs", "aprov_ab_motivo", "aprov_te_sub", "aprov_cc_", "aprov_ap_motivo"),
                              f"✅ Solicitação #{novo_id} enviada. Aguardando aprovação do gestor.")


def _secao_pendentes(is_gestor: bool) -> None:
    df = listar_solicitacoes(status="pendente")
    n = len(df)

    _botao_aviso_whatsapp()
    with st.container(border=True):
        st.markdown(f"#### ⏳ Pendentes ({n})")
        if df.empty:
            st.success("Nenhuma solicitação pendente.")
            return

        for _, row in df.iterrows():
            dados = json.loads(row.get("dados_json") or "{}")
            tipo_label = _TIPOS.get(row["tipo"], row["tipo"])
            with st.expander(
                f"{tipo_label} — **{row['funcionario']}** · {row['criado_em'][:10]}",
                expanded=False,
            ):
                # Detalhes da solicitação
                if row["tipo"] in ("ferias", "abono_falta"):
                    try:
                        _ini, _fim = periodo_do_pedido(dados)
                        _per = (f"{_ini:%d/%m/%Y}" if _ini == _fim
                                else f"{_ini:%d/%m/%Y} → {_fim:%d/%m/%Y} ({(_fim - _ini).days + 1} dias)")
                    except (TypeError, ValueError):
                        _per = "—"
                    st.write(f"**Período:** {_per}" + (f" · **Motivo:** {dados['motivo']}" if dados.get("motivo") else ""))
                elif row["tipo"] == "hora_extra":
                    st.write(f"**Data:** {dados.get('data')} · **Horas:** {dados.get('horas')}")
                elif row["tipo"] == "troca_escala":
                    st.write(f"**De:** {dados.get('data_original')} → **Para:** {dados.get('data_nova')}")
                    if dados.get("substituto"):
                        st.write(f"**Substituto:** {dados['substituto']}")
                elif row["tipo"] == "documento":
                    st.write(f"**Documento:** {dados.get('documento', '—')}")
                    if dados.get("motivo"):
                        st.write(f"**Observação:** {dados['motivo']}")
                elif row["tipo"] == "ajuste_ponto":
                    _dia = dados.get("data", "")
                    st.write(f"**Dia:** {_dia[8:10]}/{_dia[5:7]}/{_dia[:4]}" if len(_dia) == 10 else f"**Dia:** {_dia}")
                    for _c, _rot in HORARIOS_PONTO:
                        _a = (dados.get("atual") or {}).get(_c, "") or "—"
                        _n = (dados.get("horarios") or {}).get(_c, "") or "—"
                        st.write(f"{_rot}: {_a} → **{_n}**" if _a != _n else f"{_rot}: {_n}")
                    if dados.get("motivo"):
                        st.write(f"**Motivo:** {dados['motivo']}")
                elif row["tipo"] == "folha_ponto":
                    st.write(_folha_ponto().detalhe(dados))
                elif row["tipo"] == "adiantamento":
                    _v = f"R$ {float(dados.get('valor') or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                    st.write(f"**{'Adiantamento salarial' if dados.get('tipo_vale') == 'adiantamento' else 'Vale'}:**"
                             f" {_v}" + (f" · **Motivo:** {dados['motivo']}" if dados.get("motivo") else ""))
                elif row["tipo"] in ("atestado", "documento_pessoal"):
                    st.write(_documentos_portal().detalhe(row["tipo"], dados))
                elif row["tipo"] == "epi":
                    st.write(f"**EPI:** {dados.get('epi', '—')} · **Tamanho:** {dados.get('tamanho', '—')} · "
                             f"**Quantidade:** {dados.get('quantidade', 1)} · **Motivo:** {dados.get('motivo', '—')}")
                elif row["tipo"] == "correcao_cadastral":
                    _corr = correcoes_da_solicitacao(dados)
                    for c in _corr:
                        st.write(f"**{c.get('rotulo') or c.get('campo')}:** {c.get('atual') or '(vazio)'} "
                                 f"→ **{c.get('novo')}**")
                    if not _corr:  # pedido antigo (texto livre): corrigir à mão no cadastro
                        st.write(f"**Campo:** {dados.get('campo', '—')} · "
                                 f"**Valor correto:** {dados.get('valor_correto', '—')}")
                        if is_gestor:
                            st.caption("Pedido antigo: aprovar não altera o cadastro — corrija em Funcionários.")
                if dados.get("observacao_solicitante"):
                    st.caption(f"💬 {dados['observacao_solicitante']}")

                if is_gestor and row["tipo"] == "documento":
                    _acoes_documento(row, dados)
                elif is_gestor and row["tipo"] == "correcao_cadastral" and correcoes_da_solicitacao(dados):
                    _acoes_correcao(row, dados)
                elif is_gestor and row["tipo"] == "ajuste_ponto" and dados.get("horarios"):
                    _acoes_ajuste_ponto(row, dados)
                elif is_gestor and row["tipo"] == "folha_ponto":
                    _folha_ponto().acoes_rh(row, dados)
                elif is_gestor and row["tipo"] in ("atestado", "documento_pessoal"):
                    _documentos_portal().acoes_rh(row, dados, st.session_state.get("usuario_logado", ""))
                elif is_gestor:
                    _efeito = efeito_da_aprovacao(row["tipo"], dados)
                    if _efeito:
                        st.caption(f"ℹ️ {_efeito}")
                    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{row['id']}")
                    c_ap, c_rej = st.columns(2)
                    with c_ap:
                        if st.button("✅ Aprovar", key=f"aprov_ok_{row['id']}",
                                     type="primary", width="stretch"):
                            _erro = aprovar_e_aplicar(int(row["id"]), row["tipo"],
                                                      row["funcionario"], dados, obs)
                            if _erro:
                                st.error(f"❌ Não foi possível aprovar: {_erro}")
                            else:
                                st.success("Aprovado.")
                                st.rerun()
                    with c_rej:
                        if st.button("❌ Rejeitar", key=f"aprov_rej_{row['id']}",
                                     width="stretch"):
                            if resolver_solicitacao(int(row["id"]), "rejeitado", obs):
                                st.warning("Rejeitado.")
                                st.rerun()
                else:
                    st.info("Aguardando decisão do gestor.")


def _acoes_documento(row, dados: dict) -> None:
    """Gestor: confere a prévia do documento gerado (ou anexa um arquivo) e aprova enviando-o."""
    sid = int(row["id"])
    doc = dados.get("documento", "")
    geravel = doc in GERAVEIS
    ano = None
    if doc == DOC_RENDIMENTOS:
        ano = int(st.number_input("Ano-calendário", min_value=2000, max_value=date.today().year,
                                  value=date.today().year - 1, step=1, key=f"aprov_doc_ano_{sid}"))

    if geravel:
        st.caption("O documento é gerado já preenchido com o cadastro. Se preferir, anexe uma versão "
                   "assinada — ela substitui a gerada.")
    else:
        st.caption("Este documento não tem modelo: anexe o arquivo para aprovar.")
    arquivo = st.file_uploader(
        "Anexar arquivo (opcional)" if geravel else "Anexar o documento",
        type=["pdf", "png", "jpg", "jpeg"], key=f"aprov_doc_arq_{sid}",
    )

    _chave_prev = f"_aprov_prev_{sid}"
    if geravel and arquivo is None:
        if st.button("👁️ Gerar prévia", key=f"aprov_doc_prev_{sid}"):
            try:
                st.session_state[_chave_prev] = gerar_documento(doc, row["funcionario"], ano)
            except Exception as e:
                _exibir_erro(e, "gerar o documento")
            if not st.session_state.get(_chave_prev):
                st.warning("Não há dados para gerar este documento. Anexe o arquivo.")
        _prev = st.session_state.get(_chave_prev)
        if _prev:
            st.download_button("⬇️ Baixar prévia", data=_prev[0], file_name=_prev[1],
                               mime="application/pdf", key=f"aprov_doc_baixar_prev_{sid}")

    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e enviar documento", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch", disabled=not (geravel or arquivo is not None)):
            if arquivo is not None:
                if arquivo.size > _ANEXO_MAX_MB * 1024 * 1024:
                    st.error(f"Arquivo maior que {_ANEXO_MAX_MB} MB.")
                    return
                entrega = (arquivo.name, arquivo.getvalue(), arquivo.type or "application/pdf", "anexado")
            else:
                try:
                    gerado = gerar_documento(doc, row["funcionario"], ano)
                except Exception as e:
                    _exibir_erro(e, "gerar o documento")
                    return
                if not gerado:
                    st.error("Não há dados para gerar este documento. Anexe o arquivo.")
                    return
                entrega = (gerado[1], gerado[0], "application/pdf", "gerado")
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            nome_arq, conteudo, mime, origem = entrega
            if aprovar_com_documento(sid, nome_arq, conteudo, mime, origem, usuario_logado(), obs):
                st.session_state.pop(_chave_prev, None)
                st.success("Aprovado. O documento já está no Portal do Colaborador.")
                st.rerun()
            else:
                st.error("Não foi possível gravar o documento. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_ajuste_ponto(row, dados: dict) -> None:
    """Gestor: aprovar grava os horários no ponto do dia e recalcula as horas."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os horários são gravados no ponto do dia e as horas são recalculadas.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e ajustar ponto", key=f"aprov_ok_{sid}", type="primary", width="stretch"):
            if aprovar_ajuste_ponto(sid, row["funcionario"], dados, obs):
                st.success("Aprovado. O ponto foi ajustado e recalculado.")
                st.rerun()
            else:
                st.error("Não foi possível ajustar o ponto. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_correcao(row, dados: dict) -> None:
    """Gestor: aprovar grava os valores novos no cadastro; rejeitar não muda nada."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os valores novos são gravados no cadastro do funcionário.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e atualizar cadastro", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch"):
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            if aprovar_correcao(sid, row["funcionario"], correcoes_da_solicitacao(dados),
                                usuario_logado(), obs):
                st.success("Aprovado. O cadastro foi atualizado.")
                st.rerun()
            else:
                st.error("Não foi possível atualizar o cadastro. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _secao_historico(usuario: str, is_gestor: bool) -> None:
    df = listar_solicitacoes() if is_gestor else listar_solicitacoes(funcionario=usuario)
    df = df[df["status"] != "pendente"] if not df.empty else df

    with st.container(border=True):
        st.markdown("#### 📜 Histórico")

        if df.empty:
            st.info("Nenhuma solicitação resolvida.")
            return

        # Filtros rápidos
        c1, c2 = st.columns(2)
        with c1:
            filtro_status = st.selectbox(
                "Status", ["Todos", "aprovado", "rejeitado"],
                format_func=lambda s: _STATUS_LABEL.get(s, s.capitalize()),
                key="hist_status_fil",
            )
        with c2:
            filtro_tipo = st.selectbox(
                "Tipo", ["Todos"] + list(_TIPOS.keys()),
                format_func=lambda k: _TIPOS.get(k, k.capitalize()),
                key="hist_tipo_fil",
            )

        if filtro_status != "Todos":
            df = df[df["status"] == filtro_status]
        if filtro_tipo != "Todos":
            df = df[df["tipo"] == filtro_tipo]

        if df.empty:
            st.info("Nenhum resultado para os filtros selecionados.")
            return

        colunas = {
            "id": "ID", "tipo": "Tipo", "funcionario": "Funcionário",
            "status": "Status", "criado_em": "Criado em", "resolvido_em": "Resolvido em",
            "observacao": "Obs. Gestor",
        }
        df_exib = df[[c for c in colunas if c in df.columns]].rename(columns=colunas)
        df_exib["Tipo"] = df_exib["Tipo"].map(lambda k: _TIPOS.get(k, k))
        df_exib["Status"] = df_exib["Status"].map(lambda s: _STATUS_LABEL.get(s, s))
        st.dataframe(df_exib, width="stretch", hide_index=True)

        _com_doc = sorted(ids_com_anexo(df["id"]), reverse=True)
        if _com_doc:
            _rotulo = {int(r["id"]): f"#{int(r['id'])} — {r['funcionario']} · "
                                     f"{json.loads(r.get('dados_json') or '{}').get('documento', 'Documento')}"
                       for _, r in df.iterrows()}
            c_doc, c_bx = st.columns([3, 1], vertical_alignment="bottom")
            with c_doc:
                _sel = st.selectbox("Documento entregue", _com_doc,
                                    format_func=lambda i: _rotulo.get(i, f"#{i}"), key="aprov_hist_doc")
            _anexo = obter_anexo(_sel) if _sel else None
            with c_bx:
                if _anexo:
                    st.download_button("⬇️ Baixar", data=_anexo["conteudo"], file_name=_anexo["nome_arquivo"],
                                       mime=_anexo["mime"], width="stretch", key="aprov_hist_doc_baixar")

        # Exportar
        try:
            from utils.export_utils import botoes_exportar
        except ImportError:
            from export_utils import botoes_exportar
        botoes_exportar(
            df_exib, nome="historico_aprovacoes", key_prefix="aprov_hist",
            titulo_pdf="Histórico de Aprovações",
        )


def aba_aprovacoes() -> None:
    """Aba principal do fluxo de aprovação."""
    cabecalho_pagina(
        "Fluxo de Aprovação",
        subtitulo="Solicitações de férias, hora extra, abono, troca de escala e documentos",
        icone="✅",
    )

    try:
        from utils.auth import usuario_logado, nivel_acesso
    except ImportError:
        try:
            from auth import usuario_logado, nivel_acesso
        except ImportError:
            usuario_logado = lambda: "Usuário"
            nivel_acesso = lambda: "operador"

    usuario = usuario_logado()
    is_gestor = nivel_acesso() == "gestor"

    # Métricas rápidas
    n_pend = _contar_pendentes()
    try:
        df_total = listar_solicitacoes()
        n_aprov = len(df_total[df_total["status"] == "aprovado"]) if not df_total.empty else 0
        n_rej = len(df_total[df_total["status"] == "rejeitado"]) if not df_total.empty else 0
    except Exception:
        n_aprov = n_rej = 0

    c1, c2, c3 = st.columns(3)
    with c1:
        card_metrica("Pendentes", str(n_pend), icone="⏳",
                     status="alerta" if n_pend > 0 else "ok")
    with c2:
        card_metrica("Aprovadas", str(n_aprov), icone="✅", status="ok")
    with c3:
        card_metrica("Rejeitadas", str(n_rej), icone="❌",
                     status="perigo" if n_rej > 0 else "")

    divisor_secao()

    tab_nova, tab_pend, tab_papel, tab_hist = st.tabs([
        "📝 Nova Solicitação", "⏳ Pendentes", "📄 Folhas de papel", "📜 Histórico",
    ])
    with tab_nova:
        _secao_nova_solicitacao(usuario)
    with tab_pend:
        _secao_pendentes(is_gestor)
    with tab_papel:
        _folha_ponto().secao_folhas_papel(usuario, is_gestor)
    with tab_hist:
        _secao_historico(usuario, is_gestor)


def _folha_ponto():
    """utils/folha_ponto_foto importa daqui: import tardio para não fazer ciclo."""
    try:
        from utils import folha_ponto_foto
    except ImportError:
        import folha_ponto_foto
    return folha_ponto_foto


def _documentos_portal():
    """utils/documentos_portal importa daqui: import tardio para não fazer ciclo."""
    try:
        from utils import documentos_portal
    except ImportError:
        import documentos_portal
    return documentos_portal
