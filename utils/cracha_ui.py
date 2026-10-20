# -*- coding: utf-8 -*-
"""
utils/cracha_ui.py
Camada de apresentação Streamlit — Gerador de Crachá.
"""
from __future__ import annotations

import io
import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button

try:
    from utils.cracha import (
        _decifrar_cpf_safe, _fmt_data_br, _logo_padrao, _mascarar_cpf,
        gerar_cracha_pdf, gerar_cracha_lote,
    )
except ImportError:
    from cracha import (
        _decifrar_cpf_safe, _fmt_data_br, _logo_padrao, _mascarar_cpf,
        gerar_cracha_pdf, gerar_cracha_lote,
    )


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)


def aba_cracha() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Gerador de Crachá",
        subtitulo=(
            "Crachá padrão PVC (54 × 85,6 mm) — retrato. "
            "Frente: foto, nome, cargo, código de barras. "
            "Verso: nome, RG, CPF, instruções, código de barras. "
            "Furo tipo jacaré oval no topo."
        ),
        icone="🆔",
    )

    # ── Carrega funcionários ──────────────────────────────────────────────────
    try:
        with get_connection() as conn:
            df_f = pd.read_sql(
                """SELECT nome, funcao, equipe, matricula,
                          foto_bytes, cpf, rg, data_nascimento
                   FROM funcionarios WHERE status='Ativo'
                   ORDER BY equipe, nome""",
                conn,
            )
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        return

    if df_f.empty:
        st.info("Nenhum funcionário ativo cadastrado.")
        return

    # ── Configurações globais ────────────────────────────────────────────────
    with st.expander("⚙️ Logo e Configurações", expanded=True):
        c1, c2, c3 = st.columns([2, 2, 3])
        with c1:
            logo_file = st.file_uploader(
                "Logo da empresa (PNG/JPG)",
                type=["png", "jpg", "jpeg"],
                key="crc_logo",
                help="Aparece no canto superior da faixa colorida.",
            )
            logo_bytes = logo_file.read() if logo_file else _logo_padrao()
            if logo_bytes:
                st.image(logo_bytes, width=80, caption="Logo")
        with c2:
            cor_hex = st.color_picker("Cor do crachá", value="#1a3a5c", key="crc_cor",
                                      help="Cor da faixa do topo e rodapé")
            _h = cor_hex.lstrip("#")
            cor_fundo_cfg: tuple = tuple(int(_h[i:i+2], 16) for i in (0, 2, 4))
            cnpj_empresa = st.text_input("CNPJ da empresa", value=_dados_empresa()["cnpj"],
                                         placeholder="00.000.000/0001-00", key="crc_cnpj")
            validade_cfg = st.text_input("Válido até (MM/AAAA)",
                                         placeholder="ex: 12/2026 — opcional", key="crc_val")
        with c3:
            incluir_barcode = st.checkbox("Código de Barras", value=True, key="crc_bc")
            incluir_qr      = st.checkbox("QR Code (nome + cargo + matrícula)", value=False, key="crc_qr")
            mostrar_equipe  = st.checkbox("Mostrar Setor na frente", value=True, key="crc_show_eq")
            gerar_verso     = st.checkbox("Gerar Verso (RG, CPF, instruções)", value=True, key="crc_verso")
            if incluir_qr and not incluir_barcode:
                st.caption("QR centralizado na área inferior do crachá.")
            elif incluir_qr and incluir_barcode:
                st.caption("Barcode à esquerda, QR à direita.")
    cor_fundo = cor_fundo_cfg  # usado abaixo nas gerações

    tab_ind, tab_lote = st.tabs(["🆔 Individual", "📦 Lote por Equipe"])

    # ── INDIVIDUAL ────────────────────────────────────────────────────────────
    with tab_ind:
        c1, c2 = st.columns([3, 2])
        with c1:
            nome_sel = st.selectbox("Funcionário", df_f["nome"].tolist(),
                                    key="crc_func",
                                    label_visibility="collapsed")
        with c2:
            empresa = st.text_input("Empresa", value=_dados_empresa()["nome"] or "Kitagawa", key="crc_empresa")

        row = df_f[df_f["nome"] == nome_sel].iloc[0]

        # Decifra CPF
        cpf_raw = _decifrar_cpf_safe(str(row.get("cpf", "") or ""))
        rg_raw  = str(row.get("rg", "")  or "")
        nasc    = str(row.get("data_nascimento", "") or "")

        # Preview
        fc1, fc2 = st.columns([1, 3])
        foto = row.get("foto_bytes")
        with fc1:
            if foto and isinstance(foto, bytes):
                try:
                    st.image(foto, width=70, caption="Foto")
                except Exception:
                    st.caption("👤")
            else:
                st.caption("👤 Sem foto")
        with fc2:
            st.caption(f"**Cargo:** {row.get('funcao') or '--'}  |  **Equipe:** {row.get('equipe') or '--'}")
            st.caption(f"**Matrícula:** {row.get('matricula') or '--'}  |  **RG:** {rg_raw or '--'}")
            st.caption(f"**CPF:** {_mascarar_cpf(cpf_raw)}  |  **Nasc.:** {_fmt_data_br(nasc) if nasc else '--'}")

        _chave = f"_crc_{nome_sel}"
        if st.button("🆔 Gerar Crachá", type="primary", key="crc_gerar",
                     width="stretch"):
            with st.spinner("Gerando..."):
                try:
                    pdf = gerar_cracha_pdf(
                        nome=row["nome"],
                        cargo=str(row.get("funcao") or "--"),
                        equipe=str(row.get("equipe") or "--"),
                        matricula=str(row.get("matricula") or "--"),
                        empresa=empresa,
                        foto_bytes=foto if isinstance(foto, bytes) else None,
                        logo_bytes=logo_bytes,
                        cpf=cpf_raw,
                        rg=rg_raw,
                        data_nascimento=nasc,
                        cor_fundo=cor_fundo,
                        incluir_barcode=incluir_barcode,
                        incluir_qr=incluir_qr,
                        gerar_verso=gerar_verso,
                        cnpj_empresa=cnpj_empresa,
                        validade=validade_cfg,
                        mostrar_equipe=mostrar_equipe,
                    )
                    st.session_state[_chave] = pdf
                    st.success(
                        f"✅ Crachá gerado! "
                        f"{'Frente + Verso' if gerar_verso else 'Apenas Frente'} — "
                        f"Tamanho: 54×85,6mm (retrato)"
                    )
                except Exception as e:
                    st.error(f"Erro: {e}")
                    logger.exception("gerar_cracha_pdf: %s", e)

        if _chave in st.session_state:
            _dl_button(
                "⬇️ Baixar PDF do Crachá",
                data=st.session_state[_chave],
                file_name=f"cracha_{nome_sel.replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="crc_dl",
                width="stretch",
            )

    # ── LOTE ─────────────────────────────────────────────────────────────────
    with tab_lote:
        equipes = ["Todas"] + sorted(df_f["equipe"].dropna().unique().tolist())
        c1, c2 = st.columns(2)
        equipe_sel   = c1.selectbox("Equipe", equipes, key="crc_equipe_lote")
        empresa_lote = c2.text_input("Empresa (lote)", value=_dados_empresa()["nome"] or "Kitagawa", key="crc_emp_lote")

        df_lote = df_f if equipe_sel == "Todas" else df_f[df_f["equipe"] == equipe_sel]
        n = len(df_lote)
        paginas = max(1, -(-n // 4))
        st.info(
            f"📦 **{n} crachás** → **{paginas} página(s) A4** "
            f"(2×2 por página, com marcas de corte pontilhadas)"
        )

        _chave_lote = f"_crc_lote_{equipe_sel}"
        if st.button("📦 Gerar Lote", type="primary",
                     key="crc_lote_gerar", width="stretch"):
            with st.spinner(f"Gerando {n} crachás..."):
                try:
                    df_l = df_lote.copy()
                    df_l["cpf"] = df_l["cpf"].apply(
                        lambda x: _decifrar_cpf_safe(str(x)) if x else ""
                    )
                    pdf_lote = gerar_cracha_lote(
                        df_l,
                        empresa=empresa_lote,
                        logo_bytes=logo_bytes,
                        incluir_barcode=incluir_barcode,
                        gerar_verso=gerar_verso,
                        cor_fundo=cor_fundo,
                        incluir_qr=incluir_qr,
                        cnpj_empresa=cnpj_empresa,
                        validade=validade_cfg,
                        mostrar_equipe=mostrar_equipe,
                    )
                    st.session_state[_chave_lote] = pdf_lote
                    st.success(f"✅ {n} crachás em {paginas} página(s) — prontos para cortar e plastificar!")
                except Exception as e:
                    st.error(f"Erro: {e}")

        if _chave_lote in st.session_state:
            _dl_button(
                f"⬇️ Baixar PDF ({n} crachás)",
                data=st.session_state[_chave_lote],
                file_name=f"crachas_{equipe_sel.replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="crc_lote_dl",
                width="stretch",
            )

    with st.expander("💡 Dicas", expanded=False):
        st.markdown("""
**Impressão ideal:**
- Papel fotográfico fosco 200g/m² ou papel PVC
- Plastifique após imprimir (laminação a frio ou a quente)
- Use perfurador de papel de 6 mm no centro do furo marcado
- Presilha tipo jacaré encaixa no furo oval do topo

**Para código de barras real:**
```bash
pip install python-barcode Pillow
```

**Para QR Code:**
```bash
pip install qrcode[pil]
```
""")
