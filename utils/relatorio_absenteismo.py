# -*- coding: utf-8 -*-
"""
utils/relatorio_absenteismo.py
===============================
Relatório de Absenteísmo — Sistema Kitagawa

Duas visões unificadas em abas:
  📅 Por Período  — consolida faltas, atestados e atrasos por funcionário/equipe
                    em qualquer intervalo de datas. KPIs + tabela colorida + Excel.
  📊 Por Atestados — agrupa atestados do ano por Funcionário / CID / Mês / Tipo.
                     Igual ao painel da aba Atestados, mas acessível aqui também.
"""
from __future__ import annotations

import io
import logging
from datetime import date

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _tabela_existe(conn, nome: str) -> bool:
    r = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?", (nome,)
    ).fetchone()
    return bool(r and r[0])


def _contar_dias_uteis(data_ini: date, data_fim: date) -> int:
    """
    Conta dias úteis (segunda a sexta) no período.

    ✅ FIX BUG #8: antes usava-se o total de dias corridos como denominador
    de faltas e taxa de absenteísmo. Isso fazia fins de semana serem contados
    como 'faltas injustificadas' para funcionários 5x2 (maioria), distorcendo
    a taxa. Ex.: numa semana com 5 presenças, a fórmula antiga dava 2 faltas
    (sáb/dom) e taxa de 28,6% em vez de 0%.

    Nota: escalas cíclicas (12x36, 6x1, etc.) têm calendários de trabalho
    diferentes. Esta função usa o modelo 5x2 como padrão conservador — a
    maioria dos funcionários. O denominador pode ser refinado por funcionário
    se `tipo_escala` for incluído na query de _coletar_dados_periodo.
    """
    from datetime import timedelta as _td
    total = 0
    d = data_ini
    while d <= data_fim:
        if d.weekday() < 5:   # 0 = Segunda … 4 = Sexta
            total += 1
        d += _td(days=1)
    return total  # pode retornar 0 — o chamador deve tratar divisão por zero


def _coletar_dados_periodo(data_ini: date, data_fim: date) -> dict:
    ini_str = data_ini.strftime("%Y-%m-%d")
    fim_str = data_fim.strftime("%Y-%m-%d")

    with get_connection() as conn:
        df_reg = pd.read_sql(
            """
            SELECT r.nome, r.data,
                   COALESCE(r.normal,    0) AS horas_normal,
                   COALESCE(r.extra_50,  0) AS extra50,
                   COALESCE(r.extra_100, 0) AS extra100,
                   COALESCE(r.observacao,'') AS observacao
            FROM registros r
            WHERE r.data BETWEEN ? AND ?
            ORDER BY r.nome, r.data
            """,
            conn, params=[ini_str, fim_str],
        )

        df_at = pd.read_sql(
            """
            SELECT nome_funcionario AS nome, data_inicio, data_fim,
                   COALESCE(dias, 0) AS dias,
                   COALESCE(cid, '') AS cid
            FROM atestados
            WHERE data_inicio <= ? AND data_fim >= ?
            """,
            conn, params=[fim_str, ini_str],
        ) if _tabela_existe(conn, "atestados") else pd.DataFrame()

        df_func = pd.read_sql(
            """
            SELECT nome, COALESCE(equipe,'SEM EQUIPE') AS equipe,
                   COALESCE(funcao,'') AS funcao
            FROM funcionarios
            WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')
            ORDER BY nome
            """,
            conn,
        )

    return {"registros": df_reg, "atestados": df_at, "funcionarios": df_func}


def _calcular_absenteismo(dados: dict, data_ini: date, data_fim: date) -> pd.DataFrame:
    df_reg  = dados["registros"]
    df_at   = dados["atestados"]
    df_func = dados["funcionarios"]
    # ✅ FIX BUG #8: usar dias úteis (seg–sex) em vez de dias corridos.
    # Fins de semana eram contados como faltas injustificadas para 5x2.
    total_dias = _contar_dias_uteis(data_ini, data_fim)
    # Proteção: período de fim de semana ou intervalo inválido → sem dados
    if total_dias <= 0:
        return pd.DataFrame(columns=[
            "nome", "equipe", "funcao", "dias_uteis", "dias_presenca",
            "faltas", "atestados_dias", "taxa_absenteismo",
        ])

    rows = []
    for _, func in df_func.iterrows():
        nome   = func["nome"]
        equipe = func["equipe"]
        funcao = func["funcao"]

        reg_func = df_reg[df_reg["nome"] == nome] if not df_reg.empty else pd.DataFrame()
        # ✅ FIX BUG #8 (complemento): filtrar para dias úteis (seg–sex) para
        # consistência com total_dias. Registros em fins de semana existem
        # (12x36 ou trabalho eventual), mas não devem inflar dias_presenca
        # acima de total_dias — o que gerava taxa negativa.
        _datas_registro = set(reg_func["data"].tolist()) if not reg_func.empty else set()
        from datetime import datetime as _dt
        dias_com_registro = {
            d for d in _datas_registro
            if _dt.strptime(d, "%Y-%m-%d").weekday() < 5
        }

        atrasos = horas_extras_total = horas_trabalhadas_total = 0.0
        faltas_just = folgas_extras = dispensas = 0

        if not reg_func.empty:
            for _, r in reg_func.iterrows():
                hn = float(r.get("horas_normal") or 0)
                he = float(r.get("extra50") or 0) + float(r.get("extra100") or 0)
                horas_trabalhadas_total += hn + he
                horas_extras_total += he
                if 0 < hn < 8.0:
                    atrasos += 1
            for obs in reg_func["observacao"].fillna("").str.upper():
                if "FALTA" in obs:
                    faltas_just += 1
                elif "FOLGA" in obs:
                    folgas_extras += 1
                elif "DISPENSA" in obs:
                    dispensas += 1

        at_func = df_at[df_at["nome"] == nome] if not df_at.empty else pd.DataFrame()
        dias_atestado = 0
        if not at_func.empty:
            for _, a in at_func.iterrows():
                try:
                    d0 = max(pd.to_datetime(a["data_inicio"]).date(), data_ini)
                    d1 = min(pd.to_datetime(a["data_fim"]).date(), data_fim)
                    dias_atestado += max(0, (d1 - d0).days + 1)
                except Exception as _e:
                    # ✅ FIX: registrar data inválida no atestado em vez de silenciar
                    logger.warning(
                        "relatorio_absenteismo: data inválida no atestado de %s "
                        "(inicio=%s, fim=%s) — %s",
                        nome, a.get("data_inicio"), a.get("data_fim"), _e
                    )

        dias_presenca = len(dias_com_registro)
        faltas_inj = max(0, total_dias - dias_presenca - dias_atestado - folgas_extras - dispensas)
        # ✅ FIX BUG: taxa usava (total - presença) sem descontar atestados e dispensas,
        # fazendo funcionários com atestado aparecerem com absenteísmo alto mesmo sem
        # nenhuma falta injustificada. Correto: usar apenas faltas injustificadas no numerador.
        taxa = round(faltas_inj / total_dias * 100, 1) if total_dias > 0 else 0.0

        rows.append({
            "Funcionário":        nome,
            "Equipe":             equipe,
            "Função":             funcao,
            "Dias no Período":    total_dias,
            "Dias com Registro":  dias_presenca,
            "Faltas s/ Justif.":  faltas_inj,
            "Atestados (dias)":   dias_atestado,
            "Atrasos":            int(atrasos),
            "Dispensas":          dispensas,
            "H. Trabalhadas":     round(horas_trabalhadas_total, 1),
            "H. Extras":          round(horas_extras_total, 1),
            "Taxa Absenteísmo %": taxa,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("Taxa Absenteísmo %", ascending=False).reset_index(drop=True)


def _adicionar_graficos(
    ws_graf,
    ws_dados,
    df: pd.DataFrame,
    cols: list,
    data_ini: date,
    data_fim: date,
) -> None:
    """
    Preenche a aba 'Graficos' com:
      • Cabeçalho azul com período
      • Tabela de resumo por equipe (colunas N–R)
      • Gráfico 1 — Taxa de Absenteísmo % por funcionário (barras horizontais)
      • Gráfico 2 — Faltas s/ Justif. + Atestados empilhados por funcionário
    Os gráficos referenciam os dados da aba 'Absenteismo' (ws_dados).
    """
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    thin  = Side(style="thin", color="B0BEC5")
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    ws_graf.merge_cells("A1:M1")
    h = ws_graf["A1"]
    h.value = (
        f"GRAFICOS DE ABSENTEISMO — KITAGAWA  |  "
        f"{data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}  |  "
        f"Gerado em {date.today().strftime('%d/%m/%Y')}"
    )
    h.font      = Font(name="Arial", bold=True, size=11, color="FFFFFF")
    h.fill      = PatternFill("solid", fgColor="1B3A6B")
    h.alignment = Alignment(horizontal="center", vertical="center")
    ws_graf.row_dimensions[1].height = 26

    # ── Tabela resumo por equipe (coluna N = 14 em diante) ───────────────────
    _COL_RESUMO = 14  # coluna N
    cab_resumo = ["Equipe", "Funcionários", "Taxa Média %", "Faltas", "Atestados (d)"]
    for ci, txt in enumerate(cab_resumo, _COL_RESUMO):
        c = ws_graf.cell(row=3, column=ci, value=txt)
        c.font      = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        c.fill      = PatternFill("solid", fgColor="2E5FA3")
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border    = borda
    ws_graf.row_dimensions[3].height = 18

    resumo = (
        df.groupby("Equipe", sort=False)
        .agg(
            n_func    = ("Funcionário",        "count"),
            taxa_med  = ("Taxa Absenteísmo %", "mean"),
            faltas    = ("Faltas s/ Justif.",  "sum"),
            atestados = ("Atestados (dias)",   "sum"),
        )
        .reset_index()
        .sort_values("taxa_med", ascending=False)
    )

    for ri, (_, row) in enumerate(resumo.iterrows(), 4):
        vals = [
            row["Equipe"],
            int(row["n_func"]),
            round(float(row["taxa_med"]), 1),
            int(row["faltas"]),
            int(row["atestados"]),
        ]
        for ci, val in enumerate(vals, _COL_RESUMO):
            c = ws_graf.cell(row=ri, column=ci, value=val)
            c.font      = Font(name="Arial", size=9)
            c.alignment = Alignment(
                horizontal="left" if ci == _COL_RESUMO else "center",
                vertical="center",
            )
            c.border = borda
        ws_graf.row_dimensions[ri].height = 15

    # Larguras da tabela resumo
    for ci, larg in zip(range(_COL_RESUMO, _COL_RESUMO + 5), [20, 13, 13, 10, 13]):
        ws_graf.column_dimensions[get_column_letter(ci)].width = larg

    # Legenda de cores abaixo do resumo
    lin_leg = 4 + len(resumo) + 1
    leg_items = [
        ("FDECEA", "≥ 15% — Crítico"),
        ("FFF9C4", "6–14% — Atenção"),
        ("EAF4EC", "≤ 5%  — OK"),
    ]
    for i, (cor, txt) in enumerate(leg_items):
        ri_leg = lin_leg + i
        c_cor = ws_graf.cell(row=ri_leg, column=_COL_RESUMO, value="  ")
        c_cor.fill = PatternFill("solid", fgColor=cor)
        c_cor.border = borda
        c_txt = ws_graf.cell(row=ri_leg, column=_COL_RESUMO + 1, value=txt)
        c_txt.font = Font(name="Arial", size=8)
        ws_graf.row_dimensions[ri_leg].height = 13

    # ── Calcula limites das séries nos dados ──────────────────────────────────
    MAX_BARRAS   = min(len(df), 20)   # até 20 funcionários por gráfico
    LINHA_CABEC  = 2                   # linha dos cabeçalhos na aba Absenteismo
    LINHA_FIM    = LINHA_CABEC + MAX_BARRAS  # última linha de dados a usar

    def _col(nome_col: str) -> int:
        """Retorna índice 1-based da coluna pelo nome."""
        return cols.index(nome_col) + 1 if nome_col in cols else None

    # ── Gráfico 1 — Taxa de Absenteísmo % (barras horizontais, azul) ─────────
    col_taxa = _col("Taxa Absenteísmo %")
    if col_taxa and MAX_BARRAS > 0:
        g1 = BarChart()
        g1.type      = "bar"          # horizontal
        g1.grouping  = "clustered"
        g1.title     = f"Taxa de Absenteísmo por Funcionário — top {MAX_BARRAS} (%)"
        g1.y_axis.title = "Funcionário"
        g1.x_axis.title = "Taxa (%)"
        g1.style     = 10
        g1.width     = 22             # cm
        g1.height    = max(10.0, min(MAX_BARRAS * 0.75, 18.0))

        # Série: cabeçalho na linha 2, dados nas linhas 3..LINHA_FIM
        ref_taxa = Reference(ws_dados, min_col=col_taxa,
                             min_row=LINHA_CABEC, max_row=LINHA_FIM)
        g1.add_data(ref_taxa, titles_from_data=True)

        cats1 = Reference(ws_dados, min_col=_col("Funcionário"),
                          min_row=LINHA_CABEC + 1, max_row=LINHA_FIM)
        g1.set_categories(cats1)

        g1.series[0].graphicalProperties.solidFill     = "2E5FA3"
        g1.series[0].graphicalProperties.line.solidFill = "1B3A6B"

        ws_graf.add_chart(g1, "A3")

    # ── Gráfico 2 — Faltas + Atestados empilhados (barras horizontais) ───────
    col_faltas = _col("Faltas s/ Justif.")
    col_atest  = _col("Atestados (dias)")
    if col_faltas and col_atest and MAX_BARRAS > 0:
        g2 = BarChart()
        g2.type      = "bar"
        g2.grouping  = "stacked"
        g2.title     = f"Faltas e Atestados por Funcionário — top {MAX_BARRAS} (dias)"
        g2.y_axis.title = "Funcionário"
        g2.x_axis.title = "Dias"
        g2.style     = 10
        g2.width     = 22
        g2.height    = max(10.0, min(MAX_BARRAS * 0.75, 18.0))

        ref_faltas = Reference(ws_dados, min_col=col_faltas,
                               min_row=LINHA_CABEC, max_row=LINHA_FIM)
        g2.add_data(ref_faltas, titles_from_data=True)

        ref_atest = Reference(ws_dados, min_col=col_atest,
                              min_row=LINHA_CABEC, max_row=LINHA_FIM)
        g2.add_data(ref_atest, titles_from_data=True)

        cats2 = Reference(ws_dados, min_col=_col("Funcionário"),
                          min_row=LINHA_CABEC + 1, max_row=LINHA_FIM)
        g2.set_categories(cats2)

        # Faltas = vermelho, Atestados = laranja
        g2.series[0].graphicalProperties.solidFill     = "C0392B"
        g2.series[0].graphicalProperties.line.solidFill = "922B21"
        g2.series[1].graphicalProperties.solidFill     = "F39C12"
        g2.series[1].graphicalProperties.line.solidFill = "B7770D"

        # Posiciona abaixo do gráfico 1 (linha ≈ 3 + altura_g1_em_linhas)
        # openpyxl usa ~15pt/linha padrão; 1 cm ≈ 2.83 linhas
        _offset_linhas = 3 + int(g1.height * 2.9) + 2 if col_taxa and MAX_BARRAS > 0 else 3
        ws_graf.add_chart(g2, f"A{_offset_linhas}")


def _exportar_excel_periodo(df: pd.DataFrame, data_ini: date, data_fim: date) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError as e:
        raise RuntimeError("openpyxl nao instalado.") from e

    wb = Workbook()
    ws = wb.active
    ws.title = "Absenteismo"

    thin  = Side(style="thin", color="B0BEC5")
    borda = Border(left=thin, right=thin, top=thin, bottom=thin)
    cols  = list(df.columns)

    # ✅ FIX: DataFrame vazio tem 0 colunas → get_column_letter(0) levanta ValueError.
    # Garante pelo menos 1 coluna virtual para o cabeçalho não quebrar.
    n_cols = max(len(cols), 1)
    ws.merge_cells(f"A1:{get_column_letter(n_cols)}1")
    tc = ws["A1"]
    tc.value = (
        f"RELATORIO DE ABSENTEISMO - KITAGAWA  |  "
        f"{data_ini.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}  |  "
        f"Gerado em {date.today().strftime('%d/%m/%Y')}"
    )
    tc.font      = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    tc.fill      = PatternFill("solid", fgColor="1B3A6B")
    tc.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26
    try:
        from utils.excel_helpers import inserir_logo
    except ImportError:
        from excel_helpers import inserir_logo
    inserir_logo(ws, "A1", size=24)

    for ci, col in enumerate(cols, 1):
        c = ws.cell(row=2, column=ci, value=col)
        c.font      = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        c.fill      = PatternFill("solid", fgColor="2E5FA3")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border    = borda
    ws.row_dimensions[2].height = 22

    for ri, (_, row) in enumerate(df.iterrows(), 3):
        # ✅ FIX: coluna sempre criada como "Taxa Absenteísmo %" — fallback sem-acento removido
        taxa = float(row.get("Taxa Absenteísmo %", 0))
        bg = "FDECEA" if taxa >= 15 else ("EAF4EC" if taxa <= 5 else None)
        for ci, col in enumerate(cols, 1):
            c = ws.cell(row=ri, column=ci, value=row[col])
            c.font      = Font(name="Arial", size=9)
            c.alignment = Alignment(horizontal="left" if ci <= 2 else "center", vertical="center")
            c.border    = borda
            if bg:
                c.fill = PatternFill("solid", fgColor=bg)
        ws.row_dimensions[ri].height = 15

    larguras = {
        "Funcionário": 28, "Equipe": 16, "Função": 18,
        "Dias no Período": 12, "Dias com Registro": 14,
        "Faltas s/ Justif.": 14, "Atestados (dias)": 14,
        "Atrasos": 10, "Dispensas": 11,
        "H. Trabalhadas": 13, "H. Extras": 10, "Taxa Absenteísmo %": 16,
    }
    for ci, col in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(ci)].width = larguras.get(col, 12)

    ws.freeze_panes = "A3"
    # ✅ FIX: DataFrame vazio tem 0 colunas → guard idêntico ao merge_cells acima
    if cols:
        ws.auto_filter.ref = f"A2:{get_column_letter(len(cols))}2"

    # ── Aba de gráficos (apenas quando há dados) ──────────────────────────────
    if not df.empty:
        ws_graf = wb.create_sheet("Graficos")
        _adicionar_graficos(ws_graf, ws, df, cols, data_ini, data_fim)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def _exportar_excel_atestados(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Atestados")
    buf.seek(0)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# PAINEL 1 — POR PERÍODO
# ─────────────────────────────────────────────────────────────────────────────

def _painel_periodo() -> None:
    st.caption(
        "Consolida faltas, atestados, atrasos e taxa de absenteísmo por "
        "funcionário e equipe em qualquer intervalo de datas."
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns([1.5, 1.5, 1])
        hoje = date.today()
        data_ini = c1.date_input(
            "Data inicial", value=date(hoje.year, hoje.month, 1),
            format="DD/MM/YYYY", key="abs_data_ini",
        )
        data_fim = c2.date_input(
            "Data final", value=hoje,
            format="DD/MM/YYYY", key="abs_data_fim",
        )
        with c3:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            gerar = st.button(
                "🔍 Gerar Relatório", type="primary", width="stretch", key="abs_gerar",
            )

    if not gerar and "abs_df" not in st.session_state:
        st.info("Defina o período e clique em **Gerar Relatório**.")
        return

    if gerar:
        if data_ini > data_fim:
            st.error("A data inicial não pode ser maior que a final.")
            return
        with st.spinner("Calculando absenteísmo..."):
            try:
                dados = _coletar_dados_periodo(data_ini, data_fim)
                df    = _calcular_absenteismo(dados, data_ini, data_fim)
                st.session_state["abs_df"]  = df
                st.session_state["abs_ini"] = data_ini
                st.session_state["abs_fim"] = data_fim
            except Exception as e:
                st.error(f"Erro ao gerar relatório: {e}")
                logger.exception("absenteismo periodo")
                return

    df       = st.session_state.get("abs_df", pd.DataFrame())
    data_ini = st.session_state.get("abs_ini", data_ini)
    data_fim = st.session_state.get("abs_fim", data_fim)

    if df.empty:
        st.warning("Nenhum registro encontrado no período selecionado.")
        return

    # KPIs
    total_func   = len(df)
    media_taxa   = round(df["Taxa Absenteísmo %"].mean(), 1)
    criticos     = len(df[df["Taxa Absenteísmo %"] >= 15])
    total_faltas = int(df["Faltas s/ Justif."].sum())
    total_at_d   = int(df["Atestados (dias)"].sum())

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("👥 Funcionários", total_func)
    k2.metric("📊 Taxa Média", f"{media_taxa}%",
              delta="acima da meta" if media_taxa > 3 else "dentro da meta",
              delta_color="inverse" if media_taxa > 3 else "normal")
    k3.metric("🔴 Críticos ≥15%", criticos)
    k4.metric("❌ Faltas s/ Justif.", total_faltas)
    k5.metric("🏥 Dias de Atestado", total_at_d)

    # Filtro equipe
    equipes = ["Todas"] + sorted(df["Equipe"].dropna().unique().tolist())
    eq_sel  = st.selectbox("Filtrar por equipe", equipes, key="abs_eq_sel")
    df_view = df if eq_sel == "Todas" else df[df["Equipe"] == eq_sel]

    # Tabela colorida
    def _colorir(row):
        taxa = float(row.get("Taxa Absenteísmo %", 0))
        if taxa >= 15:
            return ["background-color: #fdecea"] * len(row)
        if taxa <= 5:
            return ["background-color: #eaf4ec"] * len(row)
        return [""] * len(row)

    st.dataframe(
        df_view.style.apply(_colorir, axis=1), width="stretch", hide_index=True,
    )
    st.caption("🔴 ≥15% — urgente  |  🟡 6–14%  |  🟢 ≤5% — dentro do esperado")

    try:
        xlsx = _exportar_excel_periodo(df_view, data_ini, data_fim)
        _dl_button(
            "📥 Exportar Excel Formatado", data=xlsx,
            file_name=(
                f"absenteismo_{data_ini.strftime('%Y%m%d')}"
                f"_{data_fim.strftime('%Y%m%d')}.xlsx"
            ),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary", key="abs_dl_periodo", width="stretch",
        )
    except Exception as e:
        st.warning(f"Exportação Excel indisponível: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# PAINEL 2 — POR ATESTADOS
# ─────────────────────────────────────────────────────────────────────────────

def _painel_atestados() -> None:
    st.caption(
        "Análise de dias perdidos por doença, distribuição por CID "
        "e histórico por funcionário — agrupável por ano."
    )

    col_a1, col_a2 = st.columns([1, 2])
    with col_a1:
        ano_abs = st.number_input(
            "Ano", min_value=2020, max_value=date.today().year + 1,
            value=date.today().year, key="abs2_ano",
        )
    with col_a2:
        agrupar_por = st.radio(
            "Agrupar por", ["Funcionário", "CID", "Mês", "Tipo"],
            horizontal=True, key="abs2_grupo",
        )

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                "SELECT * FROM atestados WHERE strftime('%Y', data_inicio) = ?",
                conn, params=[str(ano_abs)],
            )
    except Exception as e:
        st.error(f"Erro ao carregar atestados: {e}")
        return

    if df.empty:
        st.info(f"Nenhum atestado registrado em {ano_abs}.")
        return

    df["dias"] = pd.to_numeric(df["dias"], errors="coerce").fillna(0).infer_objects(copy=False).astype(int)
    df["mes"]  = pd.to_datetime(df["data_inicio"], errors="coerce").dt.month

    MESES = {1:"Jan",2:"Fev",3:"Mar",4:"Abr",5:"Mai",6:"Jun",
              7:"Jul",8:"Ago",9:"Set",10:"Out",11:"Nov",12:"Dez"}

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📋 Total atestados",     len(df))
    k2.metric("📅 Dias afastamento",    int(df["dias"].sum()))
    k3.metric("👥 Funcionários afetados", df["nome_funcionario"].nunique())
    _cids = df[df["cid"].notna() & (df["cid"].str.strip() != "")]
    k4.metric("🩺 CIDs distintos", _cids["cid"].nunique() if not _cids.empty else 0)

    st.divider()

    if agrupar_por == "Funcionário":
        resumo = (
            df.groupby("nome_funcionario")
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index().sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["Funcionário","Atestados","Dias de Afastamento"]

    elif agrupar_por == "CID":
        df_cid = df[df["cid"].notna() & (df["cid"].str.strip() != "")].copy()
        if df_cid.empty:
            st.info("Nenhum atestado com CID preenchido.")
            return
        resumo = (
            df_cid.groupby(["cid","descricao_cid"])
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index().sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["CID","Descrição","Atestados","Dias"]

    elif agrupar_por == "Mês":
        resumo = (
            df.groupby("mes")
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index()
        )
        resumo["mes"] = resumo["mes"].map(MESES)
        resumo.columns = ["Mês","Atestados","Dias de Afastamento"]

    else:  # Tipo
        col_tipo = "tipo" if "tipo" in df.columns else "observacao"
        resumo = (
            df.groupby(col_tipo)
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index().sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["Tipo","Atestados","Dias de Afastamento"]

    st.dataframe(resumo, width="stretch", hide_index=True)

    st.info(
        f"📌 **Resumo {ano_abs}:** "
        f"{len(df)} atestados | {int(df['dias'].sum())} dias totais"
    )

    try:
        xlsx = _exportar_excel_atestados(resumo)
        _dl_button(
            f"📊 Exportar Excel — por {agrupar_por}",
            data=xlsx,
            file_name=f"atestados_{agrupar_por.lower()}_{ano_abs}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="abs2_dl", width="stretch",
        )
    except Exception as e:
        st.warning(f"Exportação indisponível: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_absenteismo() -> None:
    """Aba unificada de Absenteísmo."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Absenteísmo",
        subtitulo=(
            "Análise completa de faltas, atestados e taxas de absenteísmo. "
            "Use Por Período para relatórios operacionais, "
            "Por Atestados para análise médica por CID, mês ou tipo e "
            "Mapa de calor para ver em que dias e semanas as faltas se concentram."
        ),
        icone="📉",
    )

    # ── Navegação cruzada ────────────────────────────────────────────────────
    with st.container():
        _c1, _c2, _c3 = st.columns(3)
        with _c1:
            if st.button("📊 Ver KPI no Dashboard →", key="abs_goto_dash", width="stretch",
                         help="Volta ao Dashboard — KPI de Absenteísmo (últimos 30 dias)"):
                st.session_state["_navegar_para_aba"] = "Dashboard"
                st.rerun()
        with _c2:
            if st.button("🩺 Ver por Atestados / CID →", key="abs_goto_atest", width="stretch",
                         help="Abre Atestados → aba Absenteísmo (por Funcionário/CID/Mês/Tipo)"):
                st.session_state["_navegar_para_aba"] = "Atestados"
                st.rerun()
        with _c3:
            if st.button("🤖 Análise preditiva com IA →", key="abs_goto_ia", width="stretch",
                         help="Abre IA Avançada → Absenteísmo por CID (diagnóstico e prevenção)"):
                st.session_state["_navegar_para_aba"] = "IA Avançada"
                st.rerun()
    st.divider()

    tab1, tab2, tab3 = st.tabs([
        "📅 Por Período — faltas, atrasos e taxa",
        "📊 Por Atestados — CID, mês e tipo",
        "🔥 Mapa de calor — dia × semana",
    ])

    with tab1:
        _painel_periodo()

    with tab2:
        _painel_atestados()

    with tab3:  # era a tela separada "Heatmap Absenteísmo"
        try:
            from utils.heatmap_absenteismo import painel_heatmap
        except ImportError:
            from heatmap_absenteismo import painel_heatmap
        painel_heatmap()


# ── Alias público para compatibilidade com testes ────────────────────────────
# test_relatorio_absenteismo.py importa _exportar_excel(df, data_ini, data_fim).
# A função interna _exportar_excel_periodo tem exatamente essa assinatura.
_exportar_excel = _exportar_excel_periodo
