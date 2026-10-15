# -*- coding: utf-8 -*-
"""
ambiental.py — Gestão de documentos e imagens ambientais
=========================================================
Sistema Kitagawa v2026.5

Gerencia arquivos da pasta exports/AMBIENTAL/ com duas subpastas:
  • DEVOLUÇÃO DE EMBALAGENS  → comprovantes de devolução (PDF, fotos)
  • KIT - MITIGAÇÃO AMBIENTAL (FOTOS) → fotos do kit de mitigação

Contexto legal:
  Agroquímicos usados no plantio geram embalagens vazias sujeitas à
  logística reversa obrigatória (Lei 7.802/1989 — Lei dos Agrotóxicos).
  O comprovante de devolução deve ser arquivado para fiscalização.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import streamlit as st

logger = logging.getLogger(__name__)

try:
    from utils.uploads_manager import (
        pasta_global, salvar_em_pasta_global, listar_pasta_global,
        abrir_pasta_global, garantir_pastas_globais, SUBPASTAS_GLOBAIS,
        pasta_uploads_ambiental, url_drive, juntar_drive, ler_arquivo,
        widget_baixar_arquivo,
    )
    _OK = True
except ImportError:
    try:
        from uploads_manager import (
            pasta_global, salvar_em_pasta_global, listar_pasta_global,
            abrir_pasta_global, garantir_pastas_globais, SUBPASTAS_GLOBAIS,
            pasta_uploads_ambiental, url_drive, juntar_drive, ler_arquivo,
            widget_baixar_arquivo,
        )
        _OK = True
    except ImportError:
        _OK = False

# ── Constantes ────────────────────────────────────────────────────────────────
SUBPASTA_DEVOLUCAO = "DEVOLUÇÃO DE EMBALAGENS"
SUBPASTA_KIT       = "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)"
TIPOS_IMAGEM       = ["jpg", "jpeg", "png", "webp"]
TIPOS_DOC          = ["pdf"] + TIPOS_IMAGEM

# ── Helpers ───────────────────────────────────────────────────────────────────

def _pasta_ambiental(subpasta: str = "") -> Path:
    """
    Retorna Path de uploads/AMBIENTAL/{subpasta}/.
    Arquivos ambientais ficam em uploads/ — são enviados pelo usuário,
    não gerados pelo sistema (que usa exports/).
    """
    return pasta_uploads_ambiental(subpasta)


def salvar_ambiental(
    subpasta: str,
    nome_arquivo: str,
    conteudo: bytes,
    prefixo_data: bool = True,
) -> Path:
    """
    Salva arquivo em uploads/AMBIENTAL/{subpasta}/{ano}/.

    Args:
        subpasta:     SUBPASTA_DEVOLUCAO ou SUBPASTA_KIT
        nome_arquivo: nome com extensão (ex: 'recibo_devolucao.pdf')
        conteudo:     bytes do arquivo
        prefixo_data: se True, prefixa com YYYY-MM-DD_ para ordenação

    Returns:
        Path onde o arquivo foi salvo.
    """
    garantir_pastas_globais()
    if prefixo_data:
        hoje = date.today().isoformat()
        stem = Path(nome_arquivo).stem
        ext  = Path(nome_arquivo).suffix
        nome_arquivo = f"{hoje}_{stem}{ext}"

    pasta = _pasta_ambiental(subpasta) / str(date.today().year)
    pasta.mkdir(parents=True, exist_ok=True)

    dest = pasta / nome_arquivo
    if dest.exists():
        stem = dest.stem
        ext  = dest.suffix
        i = 1
        while dest.exists():
            dest = pasta / f"{stem}_{i}{ext}"; i += 1

    dest.write_bytes(conteudo)
    # Sync para Drive (no-op se Drive não configurado)
    try:
        try:
            from utils.storage_drive import sync_se_disponivel as _ds
            from utils.uploads_paths import _raiz_projeto as _rp
        except ImportError:
            from storage_drive import sync_se_disponivel as _ds
            from uploads_paths import _raiz_projeto as _rp
        _ds(dest, conteudo, _rp())
    except Exception as _e:
        logger.warning("ambiental: drive sync: %s", _e)
    logger.info("ambiental: arquivo salvo em %s/%s: %s", "AMBIENTAL", subpasta, dest.name)
    return dest


def listar_ambiental(subpasta: str) -> list[dict]:
    """Lista arquivos de uma subpasta de AMBIENTAL (todos os anos, disco + Drive),
    mais recentes primeiro. Itens só do Drive: caminho=None (ver _imagem)."""
    pasta = _pasta_ambiental(subpasta)
    if not pasta.exists():
        return []
    arquivos = []
    for arq in pasta.rglob("*"):
        if arq.is_file() and not arq.name.startswith("."):
            arquivos.append({
                "nome":        arq.name,
                "tamanho_kb":  round(arq.stat().st_size / 1024, 1),
                "data_mod":    datetime.fromtimestamp(arq.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
                "caminho":     str(arq),
                "extensao":    arq.suffix.lower(),
            })
    arquivos = juntar_drive(arquivos, pasta)
    for a in arquivos:
        a["extensao"] = a["extensao"].lstrip(".")
        a["is_imagem"] = a["extensao"] in TIPOS_IMAGEM
    return sorted(arquivos, key=lambda a: a["nome"], reverse=True)


@st.cache_data(ttl=1800, show_spinner=False)
def _bytes_drive(caminho_logico: str) -> bytes:
    return ler_arquivo({"caminho": None, "caminho_logico": caminho_logico})


def _imagem(item: dict):
    """Caminho (disco) ou bytes (Drive, guardados 30 min) para st.image/zip."""
    return item["caminho"] or _bytes_drive(item["caminho_logico"])


# ── Interface Streamlit ───────────────────────────────────────────────────────

def aba_ambiental() -> None:
    """Aba de gestão de documentos ambientais."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Gestão Ambiental",
        subtitulo=(
            "Logística reversa de embalagens (Lei 7.802/89) e "
            "registro fotográfico do Kit de Mitigação Ambiental."
        ),
        icone="🌿",
    )

    if not _OK:
        st.error("❌ Módulo de uploads não disponível. Verifique a instalação.")
        return

    tab_dev, tab_kit, tab_geral = st.tabs([
        "📦 Devolução de Embalagens",
        "📸 Kit Mitigação Ambiental",
        "🌿 Visão Geral",
    ])

    # ── DEVOLUÇÃO DE EMBALAGENS ───────────────────────────────────────────────
    with tab_dev:
        st.subheader("📦 Devolução de Embalagens Vazias")
        st.markdown(
            "Arquive aqui os **comprovantes de devolução** de embalagens de "
            "agroquímicos. Obrigatório por lei — guarde por 5 anos."
        )

        with st.form("form_devolucao", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                produto = st.text_input("🧴 Produto / Agroquímico", key="amb_produto",
                                        placeholder="Ex.: Roundup, Tordon, Karate...")
                qtd_emb = st.number_input("📦 Qtd de embalagens devolvidas", min_value=1, value=1, key="amb_qtd")
            with col2:
                local   = st.text_input("📍 Local de devolução", key="amb_local",
                                        placeholder="Ex.: Casa Agropecuária São Francisco")
                dt_dev  = st.date_input("📅 Data de devolução", value=date.today(),
                                        format="DD/MM/YYYY", key="amb_data")

            obs_dev = st.text_input("💬 Observação", key="amb_obs")
            arq_dev = st.file_uploader(
                "📎 Comprovante (PDF ou foto)",
                type=TIPOS_DOC, key="amb_arq_dev",
                help="Recibo de devolução, nota fiscal ou foto do comprovante"
            )

            if st.form_submit_button("💾 Salvar comprovante", type="primary", width="stretch"):
                if not arq_dev:
                    st.error("❌ Selecione o arquivo do comprovante.")
                else:
                    obs_slug = f"_{produto.replace(' ','_')[:20]}" if produto else ""
                    nome_base = f"Devolucao{obs_slug}"
                    nome_arq  = f"{nome_base}{Path(arq_dev.name).suffix}"

                    with st.spinner("💾 Salvando comprovante..."):
                        caminho = salvar_ambiental(SUBPASTA_DEVOLUCAO, nome_arq, arq_dev.read())
                    st.success(
                        f"✅ Comprovante salvo: `{caminho.name}`\n\n"
                        f"**Produto:** {produto} | **Qtd:** {qtd_emb} emb. | "
                        f"**Local:** {local} | **Data:** {dt_dev.strftime('%d/%m/%Y')}"
                    )
                    if obs_dev:
                        st.caption(f"Obs: {obs_dev}")

        # Listar comprovantes existentes
        st.markdown("---")
        _renderizar_galeria(SUBPASTA_DEVOLUCAO, "📦 Comprovantes arquivados")

    # ── KIT MITIGAÇÃO AMBIENTAL ───────────────────────────────────────────────
    with tab_kit:
        st.subheader("📸 Kit de Mitigação Ambiental")
        st.markdown(
            "Registro fotográfico do **Kit de Mitigação Ambiental** — "
            "EPCs e equipamentos para contenção de acidentes ambientais "
            "(derramamento de agroquímicos)."
        )

        arqs_kit = st.file_uploader(
            "📸 Fotos do Kit (JPG, PNG — pode selecionar várias)",
            type=TIPOS_IMAGEM,
            accept_multiple_files=True,
            key="amb_fotos_kit",
        )

        descricao = st.text_input(
            "📝 Descrição / Localização do kit",
            placeholder="Ex.: Trator John Deere 6110J, Fazenda Aldeia",
            key="amb_desc_kit",
        )

        if arqs_kit and st.button("💾 Salvar fotos", key="amb_salvar_kit", type="primary"):
            with st.spinner(f"💾 Salvando {len(arqs_kit)} foto(s)..."):
                salvos = []
                for foto in arqs_kit:
                    desc_slug = f"_{descricao.replace(' ','_')[:20]}" if descricao else ""
                    nome = f"Kit{desc_slug}_{foto.name}"
                    caminho = salvar_ambiental(SUBPASTA_KIT, nome, foto.read(), prefixo_data=True)
                    salvos.append(caminho.name)
            st.success(f"✅ {len(salvos)} foto(s) salva(s) em `exports/AMBIENTAL/{SUBPASTA_KIT}/`")

        # Galeria de fotos
        st.markdown("---")
        _renderizar_galeria(SUBPASTA_KIT, "📸 Fotos do kit registradas", galeria=True)

    # ── VISÃO GERAL ───────────────────────────────────────────────────────────
    with tab_geral:
        st.subheader("🌿 Resumo — Pasta AMBIENTAL")

        garantir_pastas_globais()
        c1, c2 = st.columns(2)

        for subpasta, col, icone in [
            (SUBPASTA_DEVOLUCAO, c1, "📦"),
            (SUBPASTA_KIT,       c2, "📸"),
        ]:
            arqs = listar_ambiental(subpasta)
            with col:
                st.metric(f"{icone} {subpasta}", f"{len(arqs)} arquivo(s)")
                if arqs:
                    ultimo = arqs[0]
                    st.caption(f"Último: {ultimo['nome']} ({ultimo['data_mod']})")

        _url = url_drive(pasta_uploads_ambiental()) if _OK else None
        if _url:
            st.link_button("📂 Abrir AMBIENTAL no Drive", url=_url, width="stretch")


def _renderizar_galeria(subpasta: str, titulo: str, galeria: bool = False) -> None:
    """Renderiza lista ou galeria de imagens de uma subpasta ambiental."""
    arqs = listar_ambiental(subpasta)
    if not arqs:
        st.info(f"Nenhum arquivo em `exports/AMBIENTAL/{subpasta}/` ainda.")
        return

    st.markdown(f"**{titulo}** ({len(arqs)} arquivo(s))")

    if galeria:
        # Grade de imagens
        imgs = [a for a in arqs if a["is_imagem"]]
        docs = [a for a in arqs if not a["is_imagem"]]

        if imgs:
            # ZIP de todas as fotos
            import io, zipfile as _zf
            _buf = io.BytesIO()
            with _zf.ZipFile(_buf, "w", _zf.ZIP_DEFLATED) as _zobj:
                for _a in imgs:
                    try: _zobj.writestr(_a["nome"], ler_arquivo(_a))
                    except Exception as _ez: logger.warning("ambiental: falha ao zipar %s: %s", _a.get("nome"), _ez)
            st.download_button(
                f"⬇️ Exportar {len(imgs)} foto(s) em ZIP",
                data=_buf.getvalue(),
                file_name=f"AMBIENTAL_{subpasta[:10]}.zip",
                mime="application/zip",
                key=f"amb_zip_{subpasta[:8]}",
                help="Baixar todas as fotos para apresentar em fiscalização"
            )
            # Lightbox simples via selectbox
            _nomes = [_a["nome"] for _a in imgs]
            _sel = st.selectbox("🔍 Ampliar foto", ["— clique para ver maior —"] + _nomes,
                               key=f"amb_lb_{subpasta[:8]}")
            if _sel and _sel != "— clique para ver maior —":
                _foto = next((_a for _a in imgs if _a["nome"] == _sel), None)
                if _foto:
                    try:
                        st.image(_imagem(_foto),
                                 caption=f"{_foto['nome']} · {_foto['tamanho_kb']} KB · {_foto['data_mod']}",
                                 width="stretch")
                    except Exception:
                        pass
            # Grade
            cols = st.columns(min(len(imgs), 3))
            for i, img in enumerate(imgs):
                with cols[i % 3]:
                    try:
                        st.image(_imagem(img),
                                 caption=f"{img['nome']}\n{img['tamanho_kb']} KB",
                                 width="stretch")
                    except Exception:
                        st.markdown(f"📸 `{img['nome']}`")
        if docs:
            for d in docs:
                st.markdown(f"📄 `{d['nome']}` — {d['tamanho_kb']} KB — {d['data_mod']}")
    else:
        # Tabela simples
        import pandas as pd
        df = pd.DataFrame(arqs)[["nome","tamanho_kb","data_mod","extensao"]]
        df.columns = ["Arquivo","Tamanho (KB)","Modificado","Tipo"]
        st.dataframe(df, width="stretch", hide_index=True)
    widget_baixar_arquivo(arqs, f"amb_baixar_{subpasta[:8]}")

    if st.button(f"📂 Abrir no Explorer", key=f"amb_abrir_{subpasta[:8]}"):
        try:
            import subprocess
            subprocess.Popen(["explorer", str(_pasta_ambiental(subpasta))])
        except Exception:
            st.info(f"Pasta: `exports/AMBIENTAL/{subpasta}/`")
