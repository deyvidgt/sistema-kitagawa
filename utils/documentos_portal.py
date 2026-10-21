# -*- coding: utf-8 -*-
"""
utils/documentos_portal.py — 🩺 Atestado e 🪪 documento pessoal enviados pelo Portal do Colaborador
================================================================================================
O colaborador manda a foto pelo envio leve (utils/envio_leve.py — compacta e guarda no celular
com internet fraca). Vira solicitação com o arquivo anexado (um PDF):
  • atestado          — ao aprovar, entra em 🩺 Atestados (o RH confere datas/CID antes)
  • documento_pessoal — ao aprovar, vai para a pasta digital do funcionário (📁 Arquivo Digital)
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection
try:
    from utils.aprovacao import criar_solicitacao, obter_anexo, resolver_solicitacao, salvar_anexo
except ImportError:
    from aprovacao import criar_solicitacao, obter_anexo, resolver_solicitacao, salvar_anexo

logger = logging.getLogger(__name__)

ATESTADO, DOCUMENTO = "atestado", "documento_pessoal"
MAX_DIAS_ATESTADO = 180

# rótulo no Portal → tipo do 📁 Arquivo Digital
DOCUMENTOS_PESSOAIS: dict[str, str] = {
    "RG / Identidade": "RG / Identidade",
    "CPF": "CPF",
    "CNH": "Outros",
    "CTPS (carteira de trabalho)": "CTPS",
    "Comprovante de endereço": "Declaração de Residência",
    "Certificado de curso": "Certificado de Treinamento",
    "Outro": "Outros",
}


def _pdf(arquivos: list[tuple[str, bytes]]) -> tuple[bytes, int]:
    try:
        from utils.folha_ponto_foto import montar_pdf
    except ImportError:
        from folha_ponto_foto import montar_pdf
    return montar_pdf(arquivos)


def _criar_com_anexo(tipo: str, nome: str, dados: dict, arquivos, envio_id: str, gestor, nome_pdf: str) -> int:
    pdf, n = _pdf(arquivos)
    sid = criar_solicitacao(tipo, nome, {**dados, "paginas": n, "envio_id": envio_id,
                                         "origem": "portal_colaborador"}, gestor)
    try:
        salvar_anexo(sid, nome_pdf, pdf, "application/pdf", origem="colaborador", usuario=nome)
    except Exception:
        with get_connection() as conn:
            conn.execute("DELETE FROM solicitacoes_aprovacao WHERE id = ?", (sid,))
        raise
    return sid


# ─── Recebimento (envio leve → pedido) ───────────────────────────────────────

def _validar_atestado(meta: dict) -> tuple[date, int]:
    try:
        inicio = date.fromisoformat(str(meta.get("inicio"))[:10])
        dias = int(meta.get("dias"))
    except (TypeError, ValueError):
        raise ValueError("data ou dias do atestado inválidos") from None
    if not 1 <= dias <= MAX_DIAS_ATESTADO:
        raise ValueError(f"dias do atestado devem ficar entre 1 e {MAX_DIAS_ATESTADO}")
    if inicio > date.today() + timedelta(days=30):
        raise ValueError("data do atestado muito no futuro")
    return inicio, dias


def receber_atestado(nome, meta, arquivos, envio_id, gestor) -> str:
    inicio, dias = _validar_atestado(meta)
    fim = inicio + timedelta(days=dias - 1)
    dados = {"data_inicio": inicio.isoformat(), "data_fim": fim.isoformat(), "dias": dias,
             "cid": str(meta.get("cid") or "").upper().strip()[:10],
             "motivo": str(meta.get("observacao") or "").strip()[:300]}
    _criar_com_anexo(ATESTADO, nome, dados, arquivos, envio_id, gestor, f"atestado_{inicio:%Y-%m-%d}.pdf")
    return f"Atestado de {inicio:%d/%m/%Y} ({dias} dia{'s' if dias > 1 else ''})"


def receber_documento(nome, meta, arquivos, envio_id, gestor) -> str:
    rotulo = str(meta.get("documento") or "")
    if rotulo not in DOCUMENTOS_PESSOAIS:
        raise ValueError("tipo de documento inválido")
    dados = {"documento": rotulo, "motivo": str(meta.get("descricao") or "").strip()[:200]}
    _criar_com_anexo(DOCUMENTO, nome, dados, arquivos, envio_id, gestor,
                     f"{rotulo.split(' ')[0].lower()}_{date.today():%Y-%m-%d}.pdf")
    return rotulo


# ─── Aprovação (RH) ──────────────────────────────────────────────────────────

def lancar_atestado(nome: str, inicio: date, fim: date, cid: str, medico: str, crm: str,
                    observacao: str, anexo: dict | None) -> None:
    """Grava em 🩺 Atestados (mesmas colunas da tela de Atestados)."""
    try:
        from utils.atestados import criar_tabela_atestados
    except ImportError:
        from atestados import criar_tabela_atestados
    criar_tabela_atestados()
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO atestados
               (nome_funcionario, data_inicio, data_fim, dias, cid, descricao_cid, medico, crm, tipo,
                observacao, arquivo_bytes, arquivo_nome, arquivo_tipo)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (nome, inicio.isoformat(), fim.isoformat(), (fim - inicio).days + 1, cid, "", medico, crm,
             "Médico", observacao, anexo["conteudo"] if anexo else None,
             anexo["nome_arquivo"] if anexo else "", anexo["mime"] if anexo else ""),
        )
    try:
        from utils.cache import invalidar
    except ImportError:
        from cache import invalidar
    try:
        invalidar("atestados")
    except Exception:
        pass


def aprovar_atestado(sid: int, nome: str, inicio: date, fim: date, cid: str = "", medico: str = "",
                     crm: str = "", observacao: str = "") -> str:
    """'' se aprovou; senão o problema (o pedido continua pendente)."""
    if fim < inicio:
        return "o fim é antes do início"
    try:
        lancar_atestado(nome, inicio, fim, cid, medico, crm, observacao or "Enviado pelo Portal",
                        obter_anexo(sid))
    except Exception as e:
        logger.error("aprovar_atestado: %s", e)
        return str(e)
    return "" if resolver_solicitacao(sid, "aprovado", "Atestado lançado.") else "não foi possível aprovar"


def aprovar_documento(sid: int, nome: str, rotulo: str, descricao: str = "", validade: str = "",
                      usuario: str = "") -> str:
    """Guarda na pasta digital e aprova. '' se deu certo; senão o problema."""
    try:
        from utils.arquivo_digital import salvar_documento
    except ImportError:
        from arquivo_digital import salvar_documento
    anexo = obter_anexo(sid)
    if not anexo:
        return "o arquivo enviado não foi encontrado"
    descr = " — ".join(p for p in (rotulo if DOCUMENTOS_PESSOAIS.get(rotulo) == "Outros" else "", descricao) if p)
    if not salvar_documento(nome, DOCUMENTOS_PESSOAIS.get(rotulo, "Outros"), anexo["nome_arquivo"],
                            anexo["conteudo"], anexo["mime"], descr, validade, usuario):
        return "não foi possível guardar na pasta digital"
    return "" if resolver_solicitacao(sid, "aprovado", "Guardado na pasta digital.") else "não foi possível aprovar"


# ─── Telas ───────────────────────────────────────────────────────────────────

def formulario_atestado(nome: str) -> dict | None:
    """Portal → Solicitar → Atestado médico."""
    try:
        from utils.envio_leve import formulario
    except ImportError:
        from envio_leve import formulario
    st.caption("Mande a foto do atestado para o RH. Com internet fraca, a foto fica guardada no celular "
               "e sai sozinha quando a conexão melhorar. Entregue o atestado original se o RH pedir.")
    c1, c2 = st.columns(2)
    with c1:
        inicio = st.date_input("Primeiro dia do afastamento", value=date.today(), format="DD/MM/YYYY",
                               max_value=date.today() + timedelta(days=30), key="portal_at_ini")
    with c2:
        dias = st.number_input("Quantos dias", min_value=1, max_value=MAX_DIAS_ATESTADO, value=1, step=1,
                               key="portal_at_dias")
    cid = st.text_input("CID (opcional — só se quiser informar)", max_chars=10, key="portal_at_cid")
    obs = st.text_input("Observação (opcional)", max_chars=300, key="portal_at_obs")
    meta = {"inicio": inicio.isoformat(), "dias": int(dias), "cid": cid, "observacao": obs,
            "titulo": f"Atestado de {inicio:%d/%m/%Y}"}
    return formulario("portal_at_envio", tipo=ATESTADO, dono=nome, meta=meta)


def formulario_documento(nome: str) -> dict | None:
    """Portal → Solicitar → Documento pessoal (RG, CNH, comprovante...)."""
    try:
        from utils.envio_leve import formulario
    except ImportError:
        from envio_leve import formulario
    st.caption("Mande a foto do documento (frente e verso, se tiver) para o RH guardar na sua pasta.")
    rotulo = st.selectbox("Documento", list(DOCUMENTOS_PESSOAIS), key="portal_dp_tipo")
    descr = st.text_input("Descrição (opcional)", max_chars=200, key="portal_dp_desc",
                          placeholder="Ex.: curso de NR-31, CNH renovada")
    return formulario("portal_dp_envio", tipo=DOCUMENTO, dono=nome,
                      meta={"documento": rotulo, "descricao": descr, "titulo": rotulo})


def _baixar(sid: int, chave: str) -> dict | None:
    anexo = obter_anexo(sid)
    if anexo:
        st.download_button("⬇️ Baixar o arquivo enviado (PDF)", anexo["conteudo"], file_name=anexo["nome_arquivo"],
                           mime=anexo["mime"], key=chave)
    else:
        st.warning("O arquivo enviado não foi encontrado.")
    return anexo


def detalhe(tipo: str, dados: dict) -> str:
    if tipo == ATESTADO:
        ini, fim = dados.get("data_inicio", ""), dados.get("data_fim", "")
        txt = f"**Período:** {ini[8:10]}/{ini[5:7]}/{ini[:4]} a {fim[8:10]}/{fim[5:7]}/{fim[:4]} " \
              f"({dados.get('dias', '?')} dia(s))"
        return txt + (f" · **CID:** {dados['cid']}" if dados.get("cid") else "")
    return f"**Documento:** {dados.get('documento', '—')}" + (f" · {dados['motivo']}" if dados.get("motivo") else "")


def acoes_rh(row, dados: dict, usuario: str = "") -> None:
    """Aprovações → pendente de atestado ou documento pessoal."""
    sid, nome = int(row["id"]), row["funcionario"]
    _baixar(sid, f"dp_pdf_{sid}")
    if row["tipo"] == ATESTADO:
        st.caption("Confira com a foto. Ao aprovar, o atestado entra em 🩺 Atestados com a foto anexada.")
        c1, c2 = st.columns(2)
        with c1:
            ini = st.date_input("Início", value=date.fromisoformat(dados["data_inicio"]), format="DD/MM/YYYY",
                                key=f"dp_ini_{sid}")
            cid = st.text_input("CID", value=dados.get("cid", ""), max_chars=10, key=f"dp_cid_{sid}")
            crm = st.text_input("CRM do médico", max_chars=20, key=f"dp_crm_{sid}")
        with c2:
            fim = st.date_input("Fim", value=date.fromisoformat(dados["data_fim"]), format="DD/MM/YYYY",
                                key=f"dp_fim_{sid}")
            medico = st.text_input("Médico", max_chars=100, key=f"dp_med_{sid}")
    else:
        st.caption("Ao aprovar, o documento vai para a pasta digital do funcionário (📁 Arquivo Digital).")
        validade = st.date_input("Validade (opcional — CNH, ASO...)", value=None, format="DD/MM/YYYY",
                                 key=f"dp_val_{sid}")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e lançar" if row["tipo"] == ATESTADO else "✅ Aprovar e guardar",
                     key=f"aprov_ok_{sid}", type="primary", width="stretch"):
            if row["tipo"] == ATESTADO:
                erro = aprovar_atestado(sid, nome, ini, fim, cid.upper().strip(), medico.strip(), crm.strip(),
                                        obs or dados.get("motivo", ""))
            else:
                erro = aprovar_documento(sid, nome, dados.get("documento", "Outro"),
                                         obs or dados.get("motivo", ""),
                                         validade.isoformat() if validade else "", usuario)
            if erro:
                st.error(f"❌ Não foi aprovado: {erro}")
            else:
                st.success("Aprovado.")
                st.rerun()
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs or "Não aceito — fale com o RH."):
                st.warning("Rejeitado.")
                st.rerun()
