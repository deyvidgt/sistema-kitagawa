# -*- coding: utf-8 -*-
"""
escala_mural.py — Geração de mural visual da escala (PNG)
==========================================================
Sistema Kitagawa v2026.5
Extraído de escala.py para separar responsabilidades.
"""
from __future__ import annotations
import logging
import io
import calendar
from datetime import date

import pandas as pd

logger = logging.getLogger(__name__)

try:
    import holidays as _holidays_lib
    _HOLIDAYS_OK = True
except ImportError:
    _holidays_lib = None  # type: ignore
    _HOLIDAYS_OK = False

try:
    from utils.formatadores import MESES_DICT as NOMES_MESES, DIAS_SEMANA_ABREV as NOMES_DIAS_SEMANA
except Exception:
    NOMES_MESES = {1:"Janeiro",2:"Fevereiro",3:"Março",4:"Abril",5:"Maio",
                   6:"Junho",7:"Julho",8:"Agosto",9:"Setembro",10:"Outubro",
                   11:"Novembro",12:"Dezembro"}
    NOMES_DIAS_SEMANA = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]

def _gerar_escala_mural_png(df_escala: "pd.DataFrame", df_funcs: "pd.DataFrame",
                            ano: int, mes: int, feriados_set: set) -> bytes:
    """
    Gera PNG da escala do mês formatado para impressão em mural.
    Retorna os bytes da imagem PNG.
    """
    import calendar
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    import numpy as np

    try:
        from utils.formatadores import MESES_DICT
        nome_mes = MESES_DICT.get(mes, str(mes))
    except Exception:
        nome_mes = str(mes)

    num_dias = calendar.monthrange(ano, mes)[1]
    dias = list(range(1, num_dias + 1))
    nomes = df_funcs["nome"].tolist()
    if not nomes:
        raise ValueError("Nenhum funcionário para gerar o mural.")

    # Paleta de cores por status
    COR = {
        "Trabalho":  "#ffffff",
        "Folga":     "#93c5fd",
        "Férias":    "#c4b5fd",
        "FÉRIAS":    "#c4b5fd",
        "Feriado":   "#fcd34d",
        "Atestado":  "#fca5a5",
        "Falta":     "#f87171",
        "Dispensa":  "#a7f3d0",
        "default":   "#f3f4f6",
    }
    TEXTO_COR = {
        "Trabalho":  "#1f2937",
        "Folga":     "#1e3a5f",
        "Férias":    "#4c1d95",
        "FÉRIAS":    "#4c1d95",
        "Feriado":   "#78350f",
        "Atestado":  "#7f1d1d",
        "Falta":     "#7f1d1d",
        "Dispensa":  "#064e3b",
        "default":   "#6b7280",
    }

    # Monta matriz de status
    status_matrix = {}
    for nome in nomes:
        status_matrix[nome] = {}
        for dia in dias:
            data_str = f"{ano}-{mes:02d}-{dia:02d}"
            rows = df_escala[(df_escala["nome"] == nome) & (df_escala["data"] == data_str)]
            if not rows.empty:
                status_matrix[nome][dia] = str(rows.iloc[0]["status"])
            else:
                data_obj = date(ano, mes, dia)
                if data_str in feriados_set or data_obj in feriados_set:
                    status_matrix[nome][dia] = "Feriado"
                elif data_obj.weekday() >= 5:
                    status_matrix[nome][dia] = "Folga"
                else:
                    status_matrix[nome][dia] = "Trabalho"

    # Tamanho da figura
    n_rows = len(nomes)
    n_cols = num_dias
    fig_w = max(20, n_cols * 0.72)
    fig_h = max(6,  n_rows * 0.52 + 2.5)

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, n_cols)
    ax.set_ylim(0, n_rows)
    ax.axis("off")

    # Título
    fig.suptitle(
        f"ESCALA DE TRABALHO — {nome_mes.upper()} / {ano}",
        fontsize=16, fontweight="bold", color="#1a3a5c", y=0.98,
    )

    # Dias da semana — abreviações
    dias_sem = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]
    for i, dia in enumerate(dias):
        data_obj = date(ano, mes, dia)
        dsem = dias_sem[data_obj.weekday()]
        is_fds = data_obj.weekday() >= 5
        cor_hdr = "#1a3a5c" if not is_fds else "#64748b"
        ax.text(i + 0.5, n_rows + 0.30, str(dia),
                ha="center", va="center", fontsize=8,
                fontweight="bold", color=cor_hdr)
        ax.text(i + 0.5, n_rows + 0.05, dsem,
                ha="center", va="center", fontsize=6, color=cor_hdr)

    # Células
    for r, nome in enumerate(reversed(nomes)):
        row_y = r
        # Nome do funcionário
        ax.text(-0.1, row_y + 0.5, nome.split()[0].capitalize(),
                ha="right", va="center", fontsize=7.5, color="#1f2937", fontweight="500")
        for c, dia in enumerate(dias):
            st_raw = status_matrix[nome][dia]
            # Normaliza
            st = st_raw
            if "FÉRIAS" in st.upper() or "FERIAS" in st.upper():
                st = "Férias"
            bg = COR.get(st, COR["default"])
            tc = TEXTO_COR.get(st, TEXTO_COR["default"])
            rect = mpatches.FancyBboxPatch(
                (c + 0.04, row_y + 0.06), 0.92, 0.88,
                boxstyle="round,pad=0.02",
                facecolor=bg, edgecolor="#d1d5db", linewidth=0.4,
            )
            ax.add_patch(rect)
            # Abreviação
            abrev = {"Trabalho": "T", "Folga": "F", "Férias": "FÉR",
                     "Feriado": "FER", "Atestado": "ATE", "Falta": "FAL",
                     "Dispensa": "DIS"}.get(st, st[:3])
            ax.text(c + 0.5, row_y + 0.5, abrev,
                    ha="center", va="center", fontsize=6.5, color=tc, fontweight="bold")

    # Legenda
    legenda_items = [
        ("T — Trabalho",  COR["Trabalho"],  "#d1d5db"),
        ("F — Folga",     COR["Folga"],     "#93c5fd"),
        ("FÉR — Férias",  COR["Férias"],    "#c4b5fd"),
        ("FER — Feriado", COR["Feriado"],   "#fcd34d"),
        ("ATE — Atestado",COR["Atestado"],  "#fca5a5"),
        ("FAL — Falta",   COR["Falta"],     "#f87171"),
        ("DIS — Dispensa",COR["Dispensa"],  "#a7f3d0"),
    ]
    legend_patches = [
        mpatches.Patch(facecolor=c, edgecolor=e, label=l)
        for l, c, e in legenda_items
    ]
    ax.legend(handles=legend_patches, loc="lower center",
              bbox_to_anchor=(0.5, -0.08), ncol=7,
              fontsize=7, frameon=True, fancybox=True,
              edgecolor="#d1d5db")

    plt.tight_layout(rect=[0.06, 0.04, 1, 0.96])

    import io as _io
    buf = _io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    plt.close(fig)
    buf.seek(0)
    return buf.read()
