# -*- coding: utf-8 -*-
"""
utils/folha_ponto_foto.py — 📷 Folha de ponto enviada pelo Portal do Colaborador
================================================================================
1. Portal → Solicitar → Folha de ponto: fotos e/ou PDF da folha viram UM PDF anexado à
   solicitação 'folha_ponto' (dados: mes, ano, paginas, folha_fisica='aguardando').
2. Aprovações: o RH vê a folha, lê os horários (OCR, opcional — se o leitor não rodar, digita),
   compara com o ponto do sistema dia a dia e escolhe o que vale nos dias diferentes.
   Aprovar grava os dias marcados "Folha" (mesmo caminho do ajuste de ponto) e recalcula as horas.
3. A folha de papel fica "aguardando" até o RH marcar "Folha recebida" (lista em Aprovações).
"""
from __future__ import annotations

import io
import json
import logging
import os
import tempfile
from datetime import date, datetime

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection
try:
    from utils.aprovacao import (HORARIOS_PONTO, aplicar_ajuste_ponto, criar_solicitacao, listar_solicitacoes,
                                 obter_anexo, resolver_solicitacao, salvar_anexo, validar_ajuste_ponto)
except ImportError:
    from aprovacao import (HORARIOS_PONTO, aplicar_ajuste_ponto, criar_solicitacao, listar_solicitacoes,
                           obter_anexo, resolver_solicitacao, salvar_anexo, validar_ajuste_ponto)

logger = logging.getLogger(__name__)

TIPO = "folha_ponto"
MAX_PAGINAS = 6
_LADO_MAX = 1600  # px — legível para o OCR e leve no banco (~200 KB por página)
_CAMPOS = [c for c, _ in HORARIOS_PONTO]
_DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

IGUAL, DIFERENTE, SO_FOLHA, SO_SISTEMA, VAZIO = "✅ Igual", "⚠️ Diferente", "➕ Só na folha", "❓ Só no sistema", "—"
FOLHA, SISTEMA = "Folha", "Sistema"


def _paginas_pdf(dados: bytes) -> list[bytes]:
    try:
        from abas.registro_importacao import _paginas_pdf as _fn
    except ImportError:
        from registro_importacao import _paginas_pdf as _fn
    return _fn(dados)


# ─── Envio (Portal) ──────────────────────────────────────────────────────────

def montar_pdf(arquivos: list[tuple[str, bytes]]) -> tuple[bytes, int]:
    """Fotos e/ou PDFs → um PDF (uma página por foto/página). Devolve (pdf, nº de páginas)."""
    from fpdf import FPDF
    from PIL import Image, ImageOps

    paginas: list[bytes] = []
    for nome, dados in arquivos:
        paginas += _paginas_pdf(dados) if nome.lower().endswith(".pdf") else [dados]
    if not paginas:
        raise ValueError("Nenhuma página para enviar.")
    if len(paginas) > MAX_PAGINAS:
        raise ValueError(f"No máximo {MAX_PAGINAS} páginas por envio (vieram {len(paginas)}).")
    pdf = FPDF(unit="pt")
    for dados in paginas:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(dados))).convert("RGB")  # foto de celular "deitada"
        img.thumbnail((_LADO_MAX, _LADO_MAX))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        buf.seek(0)
        pdf.add_page(format=(img.width, img.height))
        pdf.image(buf, 0, 0, img.width, img.height)
    return bytes(pdf.output()), len(paginas)


def enviar_folha(nome: str, mes: int, ano: int, arquivos: list[tuple[str, bytes]],
                 gestor: str | None = None) -> int:
    """Cria a solicitação com a folha anexada. Devolve o ID."""
    pdf, n = montar_pdf(arquivos)
    sid = criar_solicitacao(TIPO, nome, {"mes": int(mes), "ano": int(ano), "paginas": n,
                                         "folha_fisica": "aguardando", "origem": "portal_colaborador"}, gestor)
    try:
        salvar_anexo(sid, f"folha_ponto_{mes:02d}-{ano}.pdf", pdf, "application/pdf",
                     origem="colaborador", usuario=nome)
    except Exception:
        with get_connection() as conn:  # sem a folha o pedido não serve
            conn.execute("DELETE FROM solicitacoes_aprovacao WHERE id = ?", (sid,))
        raise
    return sid


# ─── Leitura e comparação (RH) ───────────────────────────────────────────────

def _atualizar_dados(sid: int, dados: dict) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE solicitacoes_aprovacao SET dados_json = ? WHERE id = ?",
                     (json.dumps(dados, ensure_ascii=False), int(sid)))


def ler_folha(sid: int, nome: str, dados: dict) -> dict:
    """Roda o OCR nas páginas da folha e guarda o resultado em dados['leitura'] ({data: horários})."""
    try:
        from utils.ocr_ponto_melhorado import ler_horarios_folha
    except ImportError:
        from ocr_ponto_melhorado import ler_horarios_folha
    dados = {k: v for k, v in dados.items() if k not in ("leitura", "leitura_erro")}
    try:
        anexo = obter_anexo(sid)
        if not anexo:
            raise ValueError("a folha não foi encontrada")
        leitura: dict[str, dict] = {}
        for png in _paginas_pdf(anexo["conteudo"]):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                tmp.write(png)
                caminho = tmp.name
            try:
                for r in ler_horarios_folha(caminho, nome, mes=dados.get("mes"), ano=dados.get("ano")):
                    leitura[r["data"]] = {"entrada": r.get("entrada") or "", "almoco_ida": r.get("alm_ida") or "",
                                          "almoco_retorno": r.get("alm_ret") or "", "saida": r.get("saida") or ""}
            finally:
                try:
                    os.unlink(caminho)
                except OSError:
                    pass
        dados["leitura"] = leitura
    except Exception as e:
        msg = str(e)
        if "easyocr" in msg.lower() or "torch" in msg.lower():
            msg = "o leitor automático (easyocr) não está disponível neste servidor"
        logger.warning("folha_ponto_foto: leitura da folha %s falhou: %s", sid, e)
        dados["leitura_erro"] = msg
    _atualizar_dados(sid, dados)
    return dados


def registros_do_mes(nome: str, mes: int, ano: int) -> dict[str, dict]:
    """Ponto do sistema no mês: {data: {campo: 'HH:MM' ou ''}}."""
    ini = date(int(ano), int(mes), 1)
    fim = date(ano + 1, 1, 1) if mes == 12 else date(ano, mes + 1, 1)
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT data, entrada, almoco_ida, almoco_retorno, saida FROM registros "
                "WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) AND data >= ? AND data < ?",
                (nome, ini.isoformat(), fim.isoformat()),
            ).fetchall()
    except Exception as e:
        logger.error("registros_do_mes: %s", e)
        rows = []
    return {str(r[0])[:10]: {c: (str(r[i + 1])[:5] if r[i + 1] else "") for i, c in enumerate(_CAMPOS)}
            for r in rows}


def comparar(leitura: dict, sistema: dict, mes: int, ano: int) -> pd.DataFrame:
    """Uma linha por dia do mês: o que a folha diz, o que o sistema tem, a situação e o que usar."""
    import calendar
    linhas = []
    for dia in range(1, calendar.monthrange(ano, mes)[1] + 1):
        d = date(ano, mes, dia)
        iso = d.isoformat()
        folha = {c: (leitura.get(iso) or {}).get(c, "") for c in _CAMPOS}
        sis = {c: (sistema.get(iso) or {}).get(c, "") for c in _CAMPOS}
        tem_f, tem_s = any(folha.values()), any(sis.values())
        if tem_f and tem_s:
            situacao, usar = (IGUAL, SISTEMA) if folha == sis else (DIFERENTE, None)
        elif tem_f:
            situacao, usar = SO_FOLHA, FOLHA
        elif tem_s:
            situacao, usar = SO_SISTEMA, SISTEMA
        else:
            situacao, usar = VAZIO, SISTEMA
        linhas.append({"data": iso, "dia": f"{d:%d/%m} {_DIAS_SEMANA[d.weekday()]}", "situacao": situacao,
                       "sistema": " · ".join(sis[c] or "—" for c in _CAMPOS) if tem_s else "",
                       **folha, "usar": usar})
    return pd.DataFrame(linhas)


def aprovar_folha(sid: int, nome: str, tabela: pd.DataFrame, sistema: dict,
                  observacao: str = "") -> tuple[bool, list[str], int]:
    """Grava os dias marcados 'Folha' que diferem do sistema e aprova.
    Devolve (aprovado, problemas, dias lançados). Com problema, nada é aprovado."""
    problemas, lancar = [], []
    for _, r in tabela.iterrows():
        rotulo = r["dia"]
        if r["usar"] not in (FOLHA, SISTEMA):
            problemas.append(f"{rotulo}: escolha Folha ou Sistema")
            continue
        if r["usar"] != FOLHA:
            continue
        horarios = {c: str(r[c] or "").strip() for c in _CAMPOS}
        if horarios == {c: (sistema.get(r["data"]) or {}).get(c, "") for c in _CAMPOS}:
            continue
        erro = validar_ajuste_ponto({"horarios": horarios, "atual": {}, "motivo": "folha"})
        if erro:
            problemas.append(f"{rotulo}: {erro}")
            continue
        lancar.append((r["data"], horarios, rotulo))
    if problemas:
        return False, problemas, 0
    for data_iso, horarios, rotulo in lancar:
        try:
            aplicar_ajuste_ponto(nome, {"data": data_iso, "horarios": horarios})
        except Exception as e:
            problemas.append(f"{rotulo}: {e}")
    lancados = len(lancar) - len(problemas)
    if problemas:
        return False, problemas, lancados
    obs = observacao or f"{lancados} dia(s) lançado(s) da folha de ponto."
    return resolver_solicitacao(int(sid), "aprovado", obs), [], lancados


# ─── Folha de papel ──────────────────────────────────────────────────────────

def marcar_folha_recebida(sid: int, dados: dict, usuario: str = "") -> None:
    _atualizar_dados(sid, {**dados, "folha_fisica": "recebida",
                           "recebida_em": datetime.now().strftime("%Y-%m-%d %H:%M"), "recebida_por": usuario})


def folhas_aguardando() -> list[dict]:
    """Folhas enviadas pelo Portal (não rejeitadas) cujo papel ainda não chegou ao RH."""
    df = listar_solicitacoes(tipo=TIPO)
    saida = []
    for _, r in df.iterrows():
        dados = json.loads(r.get("dados_json") or "{}")
        if r["status"] != "rejeitado" and dados.get("folha_fisica") != "recebida":
            saida.append({"id": int(r["id"]), "funcionario": r["funcionario"], "status": r["status"],
                          "criado_em": str(r["criado_em"])[:10], "dados": dados})
    return saida


# ─── Telas ───────────────────────────────────────────────────────────────────

def formulario_portal(nome: str, gestor: str | None) -> None:
    """Portal → Solicitar → Folha de ponto."""
    try:
        from utils.aprovacao import limpar_formulario
    except ImportError:
        from aprovacao import limpar_formulario
    try:
        from abas.registro_importacao import _ultimos_meses
    except ImportError:
        from registro_importacao import _ultimos_meses
    st.caption("Tire foto da sua folha de ponto (ou envie o PDF) e mande para o RH conferir. "
               "Depois, entregue a folha de papel ao RH.")
    mes, ano = st.selectbox("Mês da folha", _ultimos_meses(date.today(), 3),
                            format_func=lambda c: f"{c[0]:02d}/{c[1]}", key="portal_fp_mes")
    n = st.session_state.get("_portal_fp_n", 0)  # chave nova a cada envio: esvazia o campo
    arquivos = st.file_uploader("📎 Foto(s) e/ou PDF da folha — no celular, abre a câmera",
                                type=["png", "jpg", "jpeg", "webp", "pdf"], accept_multiple_files=True,
                                key=f"portal_fp_arq_{n}")
    if st.button("📤 Enviar folha ao RH", type="primary", key="portal_fp_btn"):
        if not arquivos:
            st.error("Tire a foto ou escolha o arquivo da folha.")
            return
        try:
            enviar_folha(nome, mes, ano, [(a.name, a.getvalue()) for a in arquivos], gestor)
        except Exception as e:
            st.error(f"Não foi possível enviar. Motivo: {e}")
            return
        st.session_state["_portal_fp_n"] = n + 1
        limpar_formulario(("portal_fp_obs",), f"✅ Folha de {mes:02d}/{ano} enviada ao RH! "
                                              "Agora entregue a folha de papel. A resposta aparece aqui no Portal.")


def detalhe(dados: dict) -> str:
    papel = "📄 papel recebido" if dados.get("folha_fisica") == "recebida" else "⏳ aguardando a folha de papel"
    return f"**Mês:** {int(dados.get('mes', 0)):02d}/{dados.get('ano', '')} · " \
           f"**Páginas:** {dados.get('paginas', '—')} · {papel}"


def acoes_rh(row, dados: dict) -> None:
    """Aprovações → pendente 'folha_ponto': ver a folha, ler, comparar, decidir e lançar."""
    sid, nome = int(row["id"]), row["funcionario"]
    mes, ano = int(dados["mes"]), int(dados["ano"])
    anexo = obter_anexo(sid)
    if not anexo:
        st.error("A folha enviada não foi encontrada.")
    else:
        st.download_button("⬇️ Baixar a folha (PDF)", anexo["conteudo"], file_name=anexo["nome_arquivo"],
                           mime="application/pdf", key=f"fp_pdf_{sid}")
        if st.toggle("🖼️ Ver a folha aqui", key=f"fp_ver_{sid}"):
            for png in _paginas_pdf(anexo["conteudo"]):
                st.image(png, width="stretch")

    if "leitura" not in dados:
        st.caption("Leitura automática: o sistema tenta ler os horários da foto. Se não conseguir, "
                   "digite os horários na tabela olhando a folha.")
    if st.button("🔎 Ler horários da folha" if "leitura" not in dados else "🔄 Ler de novo",
                 key=f"fp_ler_{sid}", disabled=not anexo):
        with st.spinner("Lendo a folha… pode levar um minuto."):
            ler_folha(sid, nome, dados)
        st.rerun()
    if dados.get("leitura_erro"):
        st.warning(f"⚠️ Não foi possível ler automaticamente: {dados['leitura_erro']}. "
                   "Digite os horários da folha na tabela.")
    elif "leitura" in dados:
        st.caption(f"Leitura automática: {len(dados['leitura'])} dia(s) lido(s) — confira com a folha.")

    sistema = registros_do_mes(nome, mes, ano)
    tabela = comparar(dados.get("leitura") or {}, sistema, mes, ano)
    n_dif = int((tabela["situacao"] == DIFERENTE).sum())
    st.markdown(f"**Folha × sistema — {mes:02d}/{ano}**" + (f" · ⚠️ {n_dif} dia(s) diferente(s)" if n_dif else ""))
    st.caption("Colunas da folha são editáveis (HH:MM). Em **Usar**, escolha o que vale em cada dia: "
               "**Folha** grava os horários da folha no ponto; **Sistema** mantém o que já está.")
    rotulos = dict(HORARIOS_PONTO)
    editada = st.data_editor(
        tabela, hide_index=True, width="stretch", key=f"fp_tab_{sid}",
        column_order=["dia", "situacao", "sistema", *_CAMPOS, "usar"],
        disabled=["dia", "situacao", "sistema"],
        column_config={
            "dia": st.column_config.TextColumn("Dia"),
            "situacao": st.column_config.TextColumn("Situação"),
            "sistema": st.column_config.TextColumn("No sistema"),
            **{c: st.column_config.TextColumn(f"Folha: {rotulos[c]}", max_chars=5) for c in _CAMPOS},
            "usar": st.column_config.SelectboxColumn("Usar", options=[FOLHA, SISTEMA]),
        },
    )
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e lançar", key=f"aprov_ok_{sid}", type="primary", width="stretch"):
            ok, problemas, n = aprovar_folha(sid, nome, editada, sistema, obs)
            if ok:
                st.success(f"Aprovado. {n} dia(s) lançado(s) no ponto.")
                st.rerun()
            else:
                st.error("Não foi aprovado. Corrija:\n\n" + "\n".join(f"- {p}" for p in problemas)
                         + (f"\n\n{n} dia(s) já foram gravados." if n else ""))
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs or "Folha não aceita — fale com o RH."):
                st.warning("Rejeitado.")
                st.rerun()


def secao_folhas_papel(usuario: str, is_gestor: bool) -> None:
    """Aprovações → 📄 Folhas de papel: quem mandou a foto e ainda não entregou o papel."""
    pend = folhas_aguardando()
    st.markdown(f"#### 📄 Folhas de papel a receber ({len(pend)})")
    if not pend:
        st.success("Nenhuma folha de papel pendente.")
        return
    st.caption("Folhas de ponto enviadas por foto no Portal que ainda não chegaram em papel ao RH.")
    for f in pend:
        d = f["dados"]
        c1, c2 = st.columns([3, 1])
        with c1:
            situacao = {"pendente": "⏳ conferência pendente", "aprovado": "✅ lançada"}.get(f["status"], f["status"])
            st.write(f"**{f['funcionario']}** — folha de {int(d.get('mes', 0)):02d}/{d.get('ano', '')} · "
                     f"enviada em {f['criado_em'][8:10]}/{f['criado_em'][5:7]} · {situacao}")
        with c2:
            if is_gestor and st.button("📄 Folha recebida", key=f"fp_rec_{f['id']}", width="stretch"):
                marcar_folha_recebida(f["id"], d, usuario)
                st.rerun()
