# -*- coding: utf-8 -*-
"""
utils/portal_recursos.py — Recursos do Portal do Colaborador (2026-10-21)
========================================================================
  • Meu dia            — hoje (escala + horário), batidas de hoje, batida faltando ontem
                         (atalho para pedir ajuste), documentos para assinar, vencimentos
  • Para assinar       — documentos do fluxo gov.br (utils/assinaturas.py): baixar, assinar no
                         assinador do ITI e devolver o PDF assinado pelo envio leve
  • Holerite comparado — o que mudou em relação ao mês anterior
  • Ouvir              — lê um texto em voz alta (voz do próprio celular, pt-BR)
  • Modo fácil         — letras e botões maiores, salvo por colaborador
  • Aviso pelo WhatsApp — mensagem pronta para o RH avisar o colaborador (link wa.me)
"""
from __future__ import annotations

import html
import json
import logging
from datetime import date, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

try:
    from utils.portal_colaborador import _consulta, _escala_do_mes, _fmt_data, _prazo, url_portal
except ImportError:
    from portal_colaborador import _consulta, _escala_do_mes, _fmt_data, _prazo, url_portal

logger = logging.getLogger(__name__)

_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_ROTULO_BATIDA = {"entrada": "entrada", "almoco_ida": "saída p/ almoço",
                  "almoco_retorno": "volta do almoço", "saida": "saída"}


def _cadastro(nome: str) -> dict:
    try:
        from abas.tab_holerite import _dados_cadastrais
    except ImportError:
        from tab_holerite import _dados_cadastrais
    try:
        return _dados_cadastrais(nome) or {}
    except Exception:
        return {}


def _batidas(nome: str, dia: date) -> dict:
    try:
        from utils.aprovacao import batidas_do_dia
    except ImportError:
        from aprovacao import batidas_do_dia
    return batidas_do_dia(nome, dia.isoformat())


def _status_escala(nome: str, dia: date) -> str:
    try:
        return str(_escala_do_mes(nome, dia.year, dia.month).get(dia.day) or "")
    except Exception:
        return ""


def _trabalha(status: str) -> bool:
    """Dia de trabalho pela escala (sem escala publicada, considera que sim)."""
    s = status.strip().lower()
    return not s or s in ("trabalho", "t")


# ─── Meu dia ─────────────────────────────────────────────────────────────────

def dados_meu_dia(nome: str, hoje: date) -> dict:
    """Tudo o que a caixa 'Meu dia' mostra (sem Streamlit — testável)."""
    status = _status_escala(nome, hoje)
    batidas = _batidas(nome, hoje)
    ontem = hoje - timedelta(days=1)
    b_ontem = _batidas(nome, ontem)
    faltando_ontem = []
    if _trabalha(_status_escala(nome, ontem)) and any(b_ontem.values()):
        faltando_ontem = [_ROTULO_BATIDA[c] for c in ("entrada", "saida") if not b_ontem.get(c)]

    vencimentos = []
    for _, r in _consulta(
            "SELECT tipo_exame, data_prevista FROM agenda_exames WHERE UPPER(TRIM(funcionario)) = "
            "UPPER(TRIM(?)) AND (data_realizado IS NULL OR TRIM(data_realizado) = '')", [nome]).iterrows():
        vencimentos.append((f"Exame {r['tipo_exame']}", r["data_prevista"]))
    for _, r in _consulta(
            "SELECT nr_codigo, data_vencimento FROM cursos_nr WHERE UPPER(TRIM(nome_funcionario)) = "
            "UPPER(TRIM(?)) AND COALESCE(ativo, 1) = 1 AND data_vencimento IS NOT NULL", [nome]).iterrows():
        vencimentos.append((f"Curso {r['nr_codigo']}", r["data_vencimento"]))
    for _, r in _consulta(
            "SELECT COALESCE(e.nome, 'EPI') AS epi, x.data_validade FROM entrega_epi x LEFT JOIN epis e "
            "ON e.id = x.epi_id WHERE UPPER(TRIM(x.funcionario)) = UPPER(TRIM(?)) AND "
            "COALESCE(x.devolvido, 0) = 0 AND x.data_validade IS NOT NULL", [nome]).iterrows():
        vencimentos.append((f"Troca do {r['epi']}", r["data_validade"]))
    alertas = []
    for titulo, data_txt in vencimentos:
        p = _prazo(data_txt, hoje)
        if p.startswith(("🔴", "🟡")):
            alertas.append(f"{titulo}: {p}")

    return {"hoje": hoje, "status": status, "horario": str(_cadastro(nome).get("horario_trabalho") or ""),
            "batidas": batidas, "ontem": ontem, "faltando_ontem": faltando_ontem,
            "para_assinar": len(pendentes_assinatura(nome)), "alertas": alertas}


def texto_meu_dia(d: dict) -> str:
    """Resumo em frases curtas (é o que o botão 🔊 lê)."""
    hoje = d["hoje"]
    st_txt = d["status"] or "dia de trabalho"
    partes = [f"Hoje é {_DIAS[hoje.weekday()]}, {hoje:%d/%m}: {st_txt.lower()}"
              + (f", horário {d['horario']}" if d["horario"] and _trabalha(d["status"]) else "") + "."]
    batidas = [f"{_ROTULO_BATIDA[c]} {h}" for c, h in d["batidas"].items() if h]
    if batidas:
        partes.append("Seu ponto hoje: " + ", ".join(batidas) + ".")
    elif _trabalha(d["status"]):
        partes.append("Nenhuma batida de ponto hoje ainda.")
    if d["faltando_ontem"]:
        partes.append(f"Ontem ficou faltando: {' e '.join(d['faltando_ontem'])}.")
    if d["para_assinar"]:
        n = d["para_assinar"]
        partes.append(f"Você tem {n} documento{'s' if n > 1 else ''} para assinar.")
    for a in d["alertas"]:
        partes.append(a.replace("🔴 ", "").replace("🟡 ", "") + ".")
    return " ".join(partes)


def meu_dia(nome: str, hoje: date | None = None) -> None:
    hoje = hoje or date.today()
    try:
        d = dados_meu_dia(nome, hoje)
    except Exception as e:
        logger.warning("portal: meu dia indisponível: %s", e)
        return
    with st.container(border=True):
        status = d["status"] or "Trabalho"
        st.markdown(f"**📅 Meu dia — {_DIAS[hoje.weekday()]}, {hoje:%d/%m}:** {status}"
                    + (f" · {d['horario']}" if d["horario"] and _trabalha(d["status"]) else ""))
        batidas = [f"{_ROTULO_BATIDA[c]} **{h}**" for c, h in d["batidas"].items() if h]
        if batidas:
            st.markdown("🕓 Ponto de hoje: " + " · ".join(batidas))
        elif _trabalha(d["status"]):
            st.markdown("🕓 Nenhuma batida de ponto hoje ainda.")
        if d["faltando_ontem"]:
            st.warning(f"Ontem ({d['ontem']:%d/%m}) ficou faltando: {' e '.join(d['faltando_ontem'])}. "
                       "Se você esqueceu de bater, peça o ajuste em **📝 Solicitar → Ajuste de ponto**.")
        if d["para_assinar"]:
            n = d["para_assinar"]
            st.markdown(f"✍️ **{n} documento{'s' if n > 1 else ''} para assinar** — veja logo abaixo.")
        for a in d["alertas"]:
            st.markdown(f"⚠️ {a}")
        botao_ouvir(texto_meu_dia(d), "meu_dia")


# ─── Ouvir ───────────────────────────────────────────────────────────────────

def botao_ouvir(texto: str, chave: str) -> None:
    """🔊 Lê o texto em voz alta com a voz do aparelho (Web Speech API, pt-BR)."""
    # string JS dentro do <script>: '</' escapado para um "</script>" no texto não fechar o script
    alvo = json.dumps(str(texto)).replace("</", "<\\/")
    st.iframe(f"""
<div style="font-family:sans-serif">
  <button id="ouvir" style="border:1px solid #c9d6e8;border-radius:8px;background:#f4f8fd;color:#1a3550;
          padding:8px 14px;font-size:.9rem;cursor:pointer;min-height:40px">🔊 Ouvir</button>
  <button id="parar" style="display:none;border:1px solid #c9d6e8;border-radius:8px;background:#fff;
          color:#1a3550;padding:8px 14px;font-size:.9rem;cursor:pointer;min-height:40px">⏹ Parar</button>
  <span id="sem" style="display:none;font-size:.8rem;color:#6b7280">Este aparelho não lê textos.</span>
</div>
<script>
(function() {{
  var fala = window.speechSynthesis, texto = {alvo};
  var ouvir = document.getElementById('ouvir'), parar = document.getElementById('parar');
  if (!fala) {{ ouvir.style.display = 'none'; document.getElementById('sem').style.display = 'inline'; return; }}
  function fim() {{ ouvir.style.display = 'inline-block'; parar.style.display = 'none'; }}
  ouvir.onclick = function() {{
    fala.cancel();
    var u = new SpeechSynthesisUtterance(texto);
    u.lang = 'pt-BR'; u.rate = 0.95;
    var voz = fala.getVoices().find(function(v) {{ return /^pt(-|_)BR/i.test(v.lang); }});
    if (voz) u.voice = voz;
    u.onend = fim; u.onerror = fim;
    fala.speak(u);
    ouvir.style.display = 'none'; parar.style.display = 'inline-block';
  }};
  parar.onclick = function() {{ fala.cancel(); fim(); }};
}})();
</script>""", height=48, alt=f"kit-ouvir-{html.escape(chave)}")


# ─── Modo fácil (por colaborador) ────────────────────────────────────────────

def modo_facil_portal(nome: str) -> None:
    """Chave '🔎 Letras maiores' + aplica o CSS do modo fácil quando ligado."""
    try:
        from utils.ui_estilo import alternador_modo_facil, aplicar_modo_facil
    except ImportError:
        from ui_estilo import alternador_modo_facil, aplicar_modo_facil
    usuario = f"portal:{nome}"
    alternador_modo_facil("portal_modo_facil", usuario=usuario, rotulo="🔎 Letras maiores")
    aplicar_modo_facil(usuario)


# ─── Para assinar (gov.br) ───────────────────────────────────────────────────

def pendentes_assinatura(nome: str) -> list[dict]:
    try:
        from utils.assinaturas import listar
    except ImportError:
        from assinaturas import listar
    try:
        return listar(status="pendente", funcionario=nome)
    except Exception:
        return []


def para_assinar(nome: str) -> dict | None:
    """Caixa com os documentos pendentes. Devolve o envio leve recebido (o Portal trata)."""
    docs = pendentes_assinatura(nome)
    if not docs:
        return None
    try:
        from utils.assinaturas import URL_ASSINADOR, obter_pdf
        from utils.envio_leve import formulario
    except ImportError:
        from assinaturas import URL_ASSINADOR, obter_pdf
        from envio_leve import formulario
    recebido = None
    with st.container(border=True):
        st.markdown(f"**✍️ Para assinar ({len(docs)})**")
        st.caption("Baixe o PDF, abra o assinador do gov.br, entre com sua conta gov.br e assine. Depois "
                   "baixe o arquivo assinado e envie aqui — não tire foto nem imprima.")
        for d in docs:
            st.markdown(f"📄 **{d['titulo']}** — enviado em {_fmt_data(d.get('criado_em'))}")
            c1, c2 = st.columns(2)
            with c1:
                pdf = obter_pdf(int(d["id"]))
                if pdf:
                    st.download_button("⬇️ Baixar o PDF", pdf, file_name=d["arquivo_nome"],
                                       mime="application/pdf", key=f"ass_pdf_{d['id']}", width="stretch")
            with c2:
                st.link_button("✍️ Abrir o assinador gov.br", URL_ASSINADOR, width="stretch")
            env = formulario(f"portal_ass_{d['id']}", tipo="assinatura", dono=nome,
                             meta={"doc_id": int(d["id"]), "titulo": f"{d['titulo']} assinado"},
                             rotulo="📎 Escolher o PDF assinado", aceita="application/pdf", max_arquivos=1)
            recebido = recebido or env
    return recebido


def receber_assinatura(nome, meta, arquivos, envio_id, gestor) -> str:
    """Envio leve → confere a assinatura (mesma regra do RH) e conclui. ValueError = recusa com motivo."""
    try:
        from utils.assinaturas import concluir, listar
    except ImportError:
        from assinaturas import concluir, listar
    try:
        doc_id = int(meta.get("doc_id"))
    except (TypeError, ValueError):
        raise ValueError("documento inválido") from None
    item = next((d for d in listar(funcionario=nome) if int(d["id"]) == doc_id), None)
    if not item:
        raise ValueError("documento não encontrado")
    if item["status"] == "assinado":
        return f"{item['titulo']} assinado"  # reenvio (a confirmação se perdeu)
    if item["status"] != "pendente":
        raise ValueError("o RH cancelou este documento")
    nome_arq, pdf = arquivos[0]
    if not pdf.startswith(b"%PDF"):
        raise ValueError("envie o PDF baixado do assinador, não uma foto")
    res = concluir(doc_id, pdf, usuario="Portal do Colaborador")
    if not res.get("ok"):
        problemas = (res.get("conferencia") or {}).get("problemas") or []
        raise ValueError(" ".join(problemas) or res.get("erro") or "assinatura não conferiu")
    return f"{item['titulo']} assinado"


# ─── Holerite comparado ──────────────────────────────────────────────────────

_ITENS_HOLERITE = [
    ("total_horas_extras", "Horas extras", "h"),
    ("total_extras", "Valor das horas extras", "R$"),
    ("total_horas_noturno", "Horas de adicional noturno", "h"),
    ("total_adic_noturno", "Valor do adicional noturno", "R$"),
    ("valor_dsr", "DSR sobre extras", "R$"),
    ("dias_ferias", "Dias de férias", "dias"),
    ("salario_bruto", "Total bruto (antes dos descontos)", "R$"),
    ("descontos", "Descontos lançados pelo RH", "R$"),
]


def resumo_holerite(nome: str, ano: int, mes: int) -> dict:
    try:
        from abas.tab_holerite import _registros_ponto
        from utils.calculos_pagamento import calcular_pagamento
    except ImportError:
        from tab_holerite import _registros_ponto
        from calculos_pagamento import calcular_pagamento
    try:
        from utils.descontos import obter_descontos
    except ImportError:
        from descontos import obter_descontos
    sal = float(_cadastro(nome).get("salario_base") or 0)
    res = calcular_pagamento(_registros_ponto(nome, f"{ano}-{mes:02d}"), sal)
    res["descontos"] = round(sum(float(x.get("valor") or 0) for x in obter_descontos(nome, mes, ano)), 2)
    return res


def comparar_holerites(atual: dict, anterior: dict) -> list[tuple[str, str, str, str]]:
    """[(item, anterior, atual, diferença)] só do que mudou."""
    linhas = []
    for chave, rotulo, unid in _ITENS_HOLERITE:
        a, b = float(anterior.get(chave) or 0), float(atual.get(chave) or 0)
        if abs(b - a) < 0.005:
            continue

        def fmt(v):
            if unid == "R$":
                return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"{v:g} {unid}".replace(".", ",")
        sinal = "+" if b > a else "−"
        linhas.append((rotulo, fmt(a), fmt(b), f"{sinal} {fmt(abs(b - a))}"))
    return linhas


def holerite_comparado(nome: str, ano: int, mes: int) -> None:
    ano_ant, mes_ant = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    try:
        linhas = comparar_holerites(resumo_holerite(nome, ano, mes), resumo_holerite(nome, ano_ant, mes_ant))
    except Exception as e:
        logger.warning("portal: comparação do holerite: %s", e)
        return
    with st.container(border=True):
        st.markdown(f"**📊 O que mudou em relação a {mes_ant:02d}/{ano_ant}**")
        if not linhas:
            st.caption("Nada mudou nos valores de horas e descontos em relação ao mês anterior.")
            return
        st.dataframe(pd.DataFrame(linhas, columns=["Item", f"{mes_ant:02d}/{ano_ant}", f"{mes:02d}/{ano}",
                                                    "Diferença"]), hide_index=True, width="stretch")
        st.caption("Comparação das horas e dos valores calculados pelo ponto. INSS, IRRF e o líquido "
                   "estão no holerite em PDF, que é o documento oficial.")


# ─── Aviso pelo WhatsApp (lado do RH) ────────────────────────────────────────

def link_whatsapp(telefone: str, texto: str) -> str:
    """wa.me com a mensagem; sem telefone válido, o WhatsApp abre para escolher o contato."""
    d = "".join(c for c in str(telefone or "") if c.isdigit())
    if len(d) in (10, 11):  # DDD + número, sem o 55
        d = "55" + d
    if len(d) not in (12, 13):
        d = ""
    return f"https://wa.me/{d}?text={quote(texto)}" if d else f"https://wa.me/?text={quote(texto)}"


def texto_resposta(nome: str, tipo_rotulo: str, status: str, observacao: str = "") -> str:
    primeiro = (nome.split() or [nome])[0].title()
    situacao = "foi APROVADO ✅" if status == "aprovado" else "não foi aprovado ❌"
    txt = f"Olá, {primeiro}! Seu pedido de {tipo_rotulo.lower()} {situacao}."
    if observacao:
        txt += f"\nObservação do RH: {observacao}"
    try:
        txt += f"\n\nVeja no Portal do Colaborador: {url_portal(nome)}"
    except Exception:
        pass
    return txt


def texto_comunicado(titulo: str, mensagem: str) -> str:
    return (f"📢 *{titulo}*\n{mensagem}\n\nAbra o Portal do Colaborador e marque *Li e estou ciente*.")


def telefone(nome: str) -> str:
    return str(_cadastro(nome).get("telefone") or "")
