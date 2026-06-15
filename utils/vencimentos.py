# -*- coding: utf-8 -*-
"""
vencimentos.py — Dashboard unificado de vencimentos SST
========================================================
Sistema Kitagawa v2026.5

Centraliza CNH, EPI, ASOs periódicos e Cursos NR numa tabela
única ordenada por urgência para uso no início de cada mês.
"""
from __future__ import annotations
import logging
from datetime import date, timedelta

import streamlit as st

logger = logging.getLogger(__name__)

_LIMITE_DIAS = 90  # exibir vencimentos nos próximos N dias


def _coletar_todos() -> list[dict]:
    """Coleta alertas de todas as fontes e unifica em lista de dicts."""
    todos = []

    # CNH
    try:
        try:
            from utils.cnh import alertas_cnh_vencimento
        except ImportError:
            from cnh import alertas_cnh_vencimento
        for a in alertas_cnh_vencimento(dias_alerta=_LIMITE_DIAS):
            todos.append({
                "tipo": "CNH", "funcionario": a["funcionario"],
                "item": f"CNH cat.{a.get('categoria','')}",
                "vencimento": a.get("vencimento","—"),
                "dias": a.get("dias", 9999),
                "nivel": a["nivel"],
                "mensagem": a["mensagem"],
            })
    except Exception as e:
        logger.debug("vencimentos: CNH: %s", e)

    # EPI
    try:
        try:
            from utils.db import get_connection
        except ImportError:
            from db import get_connection
        hoje = date.today()
        with get_connection() as conn:
            rows = conn.execute("""
                SELECT ee.funcionario,
                       COALESCE(ep.nome, ee.epi_id) as nome_epi,
                       ee.data_validade
                FROM entrega_epi ee
                LEFT JOIN epis ep ON ep.id = ee.epi_id
                WHERE ee.devolvido = 0
                  AND ee.data_validade IS NOT NULL
                  AND ee.data_validade != ''
                ORDER BY ee.data_validade
            """).fetchall()
        for func, epi_nome, val_str in rows:
            try:
                d_val = date.fromisoformat(str(val_str)[:10])
                dias = (d_val - hoje).days
                if dias > _LIMITE_DIAS:
                    continue
                nivel = "critico" if dias <= 30 else "atencao"
                todos.append({
                    "tipo": "EPI", "funcionario": func,
                    "item": str(epi_nome),
                    "vencimento": str(val_str)[:10],
                    "dias": dias,
                    "nivel": nivel,
                    "mensagem": f"EPI {'VENCIDO' if dias < 0 else f'vence em {dias}d'}: {epi_nome} — {func}",
                })
            except Exception:
                pass
    except Exception as e:
        logger.debug("vencimentos: EPI: %s", e)

    # ASOs periódicos
    try:
        try:
            from utils.atestados import relatorio_asos_vencimento
        except ImportError:
            from atestados import relatorio_asos_vencimento
        for r in relatorio_asos_vencimento():
            if r["status"] in ("OK",):
                continue
            dias = r["dias_restantes"]
            if dias is not None and dias > _LIMITE_DIAS:
                continue
            todos.append({
                "tipo": "ASO",
                "funcionario": r["funcionario"],
                "item": f"ASO periódico ({r['prazo_meses']}m)",
                "vencimento": r["proximo_aso"] if r["proximo_aso"] != "—" else "—",
                "dias": dias if dias is not None else -9999,
                "nivel": "critico" if r["status"] in ("VENCIDO","SEM_ASO","CRITICO") else "atencao",
                "mensagem": f"ASO {r['status']}: {r['funcionario']}",
            })
    except Exception as e:
        logger.debug("vencimentos: ASO: %s", e)

    # Cursos NR
    try:
        try:
            from utils.cursos_nr import alertas_cursos_nr
        except ImportError:
            from cursos_nr import alertas_cursos_nr
        for a in alertas_cursos_nr(dias_alerta=_LIMITE_DIAS):
            todos.append({
                "tipo": "Curso NR",
                "funcionario": a["funcionario"],
                "item": f"{a['nr_codigo']} — {a.get('nr_nome','')[:30]}",
                "vencimento": a.get("vencimento","—"),
                "dias": a.get("dias", 9999),
                "nivel": a["nivel"],
                "mensagem": a["mensagem"],
            })
    except Exception as e:
        logger.debug("vencimentos: NR: %s", e)

    # Ordenar: negativos (vencidos) primeiro, depois por dias
    todos.sort(key=lambda x: (x["dias"] if x["dias"] is not None else -9999))
    return todos


_TIPO_ICON = {"CNH":"🚗","EPI":"🦺","ASO":"🩺","Curso NR":"🎓"}
_NIVEL_BADGE = {
    "critico": "🔴 Crítico",
    "atencao": "🟡 Atenção",
}


def aba_vencimentos() -> None:
    """Aba de dashboard unificado de vencimentos SST."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Vencimentos — Próximos 90 dias",
        subtitulo=(
            "CNH · EPI · ASO periódico · Cursos NR — ordenados por urgência. "
            "Atualize a página para refletir dados mais recentes."
        ),
        icone="📅",
    )
    st.info(
        "**O que esta tela mostra:** Todos os documentos e equipamentos com vencimento "
        "nos próximos 90 dias, consolidados em uma única tabela. "
        "Use os filtros para focar em um tipo ou funcionário específico. "
        "Clique nos botões no final para ir direto ao módulo responsável."
    )

    with st.spinner("Coletando vencimentos..."):
        todos = _coletar_todos()

    if not todos:
        st.success("✅ Nenhum vencimento crítico ou de atenção nos próximos 90 dias!")
        return

    # Filtros
    col_tipo, col_func, col_nivel = st.columns(3)
    tipos_disp = sorted({r["tipo"] for r in todos})
    funcs_disp = sorted({r["funcionario"] for r in todos})
    niveis_disp = sorted({r["nivel"] for r in todos})

    filtro_tipo  = col_tipo.multiselect("Tipo", tipos_disp, default=tipos_disp, key="venc_tipo",
                                        help="Filtrar por CNH, EPI, ASO ou Curso NR")
    filtro_func  = col_func.multiselect("Funcionário", funcs_disp, default=funcs_disp, key="venc_func",
                                        help="Filtrar por colaborador específico")
    filtro_nivel = col_nivel.multiselect("Nível", niveis_disp, default=niveis_disp, key="venc_nivel",
                                         help="Crítico = vencido/≤30d · Atenção = 31-90d")

    filtrado = [r for r in todos
                if r["tipo"] in filtro_tipo
                and r["funcionario"] in filtro_func
                and r["nivel"] in filtro_nivel]

    # Métricas
    n_crit = sum(1 for r in filtrado if r["nivel"] == "critico")
    n_aten = sum(1 for r in filtrado if r["nivel"] == "atencao")
    n_venc = sum(1 for r in filtrado if r["dias"] < 0)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🔴 Críticos",    n_crit)
    m2.metric("🟡 Atenção",     n_aten)
    m3.metric("⛔ Já vencidos", n_venc)
    m4.metric("📋 Total",       len(filtrado))

    st.divider()

    if not filtrado:
        st.info("Nenhum item com os filtros selecionados.")
        return

    st.caption("🔴 **Crítico** = vencido ou vence em ≤ 30 dias  ·  🟡 **Atenção** = vence em 31–90 dias")

    # Tabela
    import pandas as pd
    df = pd.DataFrame([{
        "Tipo":         _TIPO_ICON.get(r["tipo"], "📄") + " " + r["tipo"],
        "Funcionário":  r["funcionario"],
        "Item":         r["item"],
        "Vencimento":   r["vencimento"],
        "Dias":         f"{'VENCIDO há ' + str(abs(int(r['dias']))) + 'd' if r['dias'] < 0 else str(r['dias']) + 'd'}",
        "Nível":        _NIVEL_BADGE.get(r["nivel"], r["nivel"]),
    } for r in filtrado])

    st.dataframe(df, use_container_width=True, hide_index=True)

    # Botão para navegar
    st.divider()
    st.caption("Clique abaixo para ir ao módulo correspondente:")
    col_b1, col_b2, col_b3, col_b4 = st.columns(4)
    def _nav(aba):
        import streamlit as _st
        _st.session_state["_navegar_para_aba"] = aba
        _st.rerun()
    col_b1.button("🚗 CNH",      key="venc_nav_cnh",   on_click=_nav, args=("CNH",),           use_container_width=True)
    col_b2.button("🦺 EPI",      key="venc_nav_epi",   on_click=_nav, args=("EPI",),           use_container_width=True)
    col_b3.button("🩺 Atestados",key="venc_nav_at",    on_click=_nav, args=("Atestados",),     use_container_width=True)
    col_b4.button("🎓 Cursos NR",key="venc_nav_nr",    on_click=_nav, args=("Cursos NR",),     use_container_width=True)
