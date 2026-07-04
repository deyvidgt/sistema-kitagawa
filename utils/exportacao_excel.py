# -*- coding: utf-8 -*-
"""
utils/exportacao_excel.py
==========================
Geração do Excel consolidado mensal — Sistema Kitagawa.
Extraído de exportacao_consolidada.py para reduzir tamanho e melhorar responsividade.
Contém helpers de estilo, queries de dados, abas individuais e gerar_excel_consolidado().
"""
from __future__ import annotations
import io, logging, calendar
from datetime import date, datetime
from typing import Optional

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ── Utilitários compartilhados de excel_helpers ─────────────────────────────
try:
    # Estrutura real: utils/excel_helpers.py (mesmo pacote)
    from utils.excel_helpers import (
        _fill, _font, _border_thin, _border_medium, _alinhar, _moeda_fmt,
        _aplicar_cabecalho, _autofit,
        _buscar_funcionarios_ativos, _buscar_registros_mes,
        _buscar_ferias_mes, _buscar_escala_mes,
    )
except ImportError:
    try:
        from excel_helpers import (
            _fill, _font, _border_thin, _border_medium, _alinhar, _moeda_fmt,
            _aplicar_cabecalho, _autofit,
            _buscar_funcionarios_ativos, _buscar_registros_mes,
            _buscar_ferias_mes, _buscar_escala_mes,
        )
    except ImportError:
        # excel_helpers ainda não disponível — usar stubs mínimos
        import logging as _log
        _log.getLogger(__name__).warning("excel_helpers não encontrado — exportação Excel desabilitada")
        def _fill(*a, **k): return None
        def _font(*a, **k): return None
        def _border_thin(*a, **k): return None
        def _border_medium(*a, **k): return None
        def _alinhar(*a, **k): return None
        def _moeda_fmt(*a, **k): return None
        def _aplicar_cabecalho(*a, **k): return None
        def _autofit(*a, **k): return None
        def _buscar_funcionarios_ativos(*a, **k): return []
        def _buscar_registros_mes(*a, **k): return []
        def _buscar_ferias_mes(*a, **k): return []
        def _buscar_escala_mes(*a, **k): return []

from openpyxl.styles.numbers import FORMAT_NUMBER_COMMA_SEPARATED1

from utils.db import get_connection
from utils.calculos import calcular_pagamento, calcular_horas_trabalhadas, JORNADA_MENSAL
from utils.formatadores import formatar_moeda, MESES_PT

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# PALETA DE CORES (azul Kitagawa)
# ─────────────────────────────────────────────────────────────────────────────
COR_CABECALHO     = "1F4E79"   # azul escuro
COR_SUBHEADER     = "2E75B6"   # azul médio
COR_EQUIPE        = "D6E4F0"   # azul muito claro (agrupador de equipe)
COR_TOTAL         = "1F4E79"   # azul escuro (linha de total)
COR_LINHAS_PAR    = "EBF3FB"   # zebra clara
COR_LINHAS_IMPAR  = "FFFFFF"   # branco
COR_ALERTA        = "FCE4D6"   # laranja claro (horas extras altas)
COR_FERIAS        = "E2EFDA"   # verde claro (dias de férias)
COR_TEXTO_BRANCO  = "FFFFFF"
COR_TEXTO_ESCURO  = "1A1A1A"
COR_TEXTO_TOTAL   = "FFFFFF"
COR_BORDA         = "BFBFBF"

LIMITE_EXTRAS_ALERTA = 40.0   # horas extras acima deste valor → cor de alerta

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE ESTILO
# ─────────────────────────────────────────────────────────────────────────────

def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)


def _font(bold=False, color=COR_TEXTO_ESCURO, size=10, name="Arial") -> Font:
    return Font(bold=bold, color=color, size=size, name=name)


def _border_thin() -> Border:
    s = Side(style="thin", color=COR_BORDA)
    return Border(left=s, right=s, top=s, bottom=s)


def _border_medium() -> Border:
    m = Side(style="medium", color=COR_CABECALHO)
    return Border(left=m, right=m, top=m, bottom=m)


def _alinhar(horizontal="left", vertical="center", wrap=False) -> Alignment:
    return Alignment(horizontal=horizontal, vertical=vertical, wrap_text=wrap)


def _moeda_fmt(ws, cell):
    """Aplica formato de moeda BR à célula."""
    cell.number_format = '#,##0.00'


def _aplicar_cabecalho(ws, linha: int, colunas: list[str],
                        fill_hex=COR_CABECALHO, font_size=10):
    """Escreve e formata uma linha de cabeçalho."""
    for col_idx, texto in enumerate(colunas, start=1):
        cel = ws.cell(row=linha, column=col_idx, value=texto)
        cel.fill = _fill(fill_hex)
        cel.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=font_size)
        cel.alignment = _alinhar("center")
        cel.border = _border_thin()


def _autofit(ws, min_width=8, max_width=40):
    """Ajusta largura de colunas aproximadamente."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            try:
                v = str(cell.value) if cell.value is not None else ""
                max_len = max(max_len, len(v))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 2, max_width))


# ─────────────────────────────────────────────────────────────────────────────
# BUSCA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _buscar_funcionarios_ativos() -> pd.DataFrame:
    """Retorna todos os funcionários ativos com dados básicos."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT id, nome, funcao, equipe, turno, tipo_escala,
                       salario_base, data_admissao, matricula
                FROM funcionarios
                WHERE TRIM(UPPER(COALESCE(status, ''))) NOT IN ('DEMITIDO', 'INATIVO', 'DEMISSÃO')
                ORDER BY equipe, nome
                """,
                conn,
            )
    except Exception as e:
        logger.error("_buscar_funcionarios_ativos: %s", e)
        raise ValueError(f"Erro ao buscar funcionários: {e}") from e


def _buscar_registros_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna todos os registros de ponto do mês para todos os funcionários."""
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            # ✅ FIX: detecta dinamicamente se a coluna é 'nome' ou 'nome_funcionario'
            # e normaliza para 'nome' no resultado — _calcular_resumo_funcionario
            # espera sempre a coluna 'nome'.
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col = "nome_funcionario" if "nome_funcionario" in _cols else "nome"
            return pd.read_sql(
                f"""
                SELECT {_col} AS nome, data, entrada, saida, almoco_ida, almoco_retorno,
                       normal, extra_50, extra_100, adicional_noturno,
                       total_horas, observacao
                FROM registros
                WHERE strftime('%Y-%m', data) = ?
                ORDER BY {_col}, data
                """,
                conn,
                params=[filtro],
            )
    except Exception as e:
        logger.error("_buscar_registros_mes(%s/%s): %s", mes, ano, e)
        raise ValueError(f"Erro ao buscar registros do mês: {e}") from e


def _buscar_ferias_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna períodos de férias que se sobrepõem ao mês."""
    primeiro = f"{ano}-{mes:02d}-01"
    _, ultimo_d = calendar.monthrange(ano, mes)
    ultimo = f"{ano}-{mes:02d}-{ultimo_d:02d}"
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """
                SELECT nome_funcionario, data_inicio, data_fim
                FROM ferias
                WHERE data_inicio <= ? AND data_fim >= ?
                """,
                conn,
                params=[ultimo, primeiro],
            )
    except Exception:
        return pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])


def _buscar_escala_mes(mes: int, ano: int) -> pd.DataFrame:
    """Retorna escala (status por dia) do mês."""
    filtro = f"{ano}-{mes:02d}"
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT nome, data, status FROM escala WHERE data LIKE ?",
                conn,
                params=[f"{filtro}%"],
            )
    except Exception:
        return pd.DataFrame(columns=["nome", "data", "status"])


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO RESUMIDO POR FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _calcular_resumo_funcionario(
    nome: str,
    salario_base: float,
    df_registros_mes: pd.DataFrame,
    df_ferias: pd.DataFrame,
    df_escala: pd.DataFrame,
    mes: int,
    ano: int,
) -> dict:
    """
    Retorna dicionário com resumo financeiro/presença do funcionário no mês.
    Reutiliza calcular_pagamento() de calculos.py — nenhum cálculo duplicado.
    """
    # Registros do mês deste funcionário
    # Guard: DataFrame vazio ou sem coluna 'nome' → sem registros para o funcionário
    if df_registros_mes.empty or "nome" not in df_registros_mes.columns:
        df_func = pd.DataFrame(columns=[
            "nome", "data", "entrada", "saida", "normal",
            "extra_50", "extra_100", "adicional_noturno", "total_horas", "observacao"
        ])
    else:
        df_func = df_registros_mes[df_registros_mes["nome"] == nome].copy().reset_index(drop=True)

    # Dias de férias no mês
    dias_ferias = 0
    df_fer_func = df_ferias[df_ferias["nome_funcionario"] == nome]
    if not df_fer_func.empty:
        _, ultimo_d = calendar.monthrange(ano, mes)
        ini_mes = date(ano, mes, 1)
        fim_mes = date(ano, mes, ultimo_d)
        for _, fer in df_fer_func.iterrows():
            try:
                d_ini = pd.to_datetime(fer["data_inicio"]).date()
                d_fim = pd.to_datetime(fer["data_fim"]).date()
                # Interseção com o mês
                sobreposicao_ini = max(d_ini, ini_mes)
                sobreposicao_fim = min(d_fim, fim_mes)
                if sobreposicao_fim >= sobreposicao_ini:
                    dias_ferias += (sobreposicao_fim - sobreposicao_ini).days + 1
            except Exception:
                pass

    # Dias de atestado/dispensa/falta na escala
    df_esc_func = df_escala[df_escala["nome"] == nome]
    dias_atestado = df_esc_func[
        df_esc_func["status"].str.upper().str.contains("ATESTADO", na=False)
    ].shape[0]
    dias_falta = df_esc_func[
        df_esc_func["status"].str.upper().str.contains("FALTA", na=False)
    ].shape[0]
    dias_dispensa = df_esc_func[
        df_esc_func["status"].str.upper().str.contains("DISPENSA", na=False)
    ].shape[0]

    dias_trabalhados = int(df_func.shape[0])
    total_h = float(pd.to_numeric(df_func.get("total_horas", 0), errors="coerce").fillna(0).sum())
    h_normal = float(pd.to_numeric(df_func.get("normal", 0), errors="coerce").fillna(0).sum())
    h_e50    = float(pd.to_numeric(df_func.get("extra_50", 0), errors="coerce").fillna(0).sum())
    h_e100   = float(pd.to_numeric(df_func.get("extra_100", 0), errors="coerce").fillna(0).sum())
    h_not    = float(pd.to_numeric(df_func.get("adicional_noturno", 0), errors="coerce").fillna(0).sum())

    # ── FIX: Fallback — recalcula a partir dos dados brutos de entrada/saída
    # quando as colunas computadas (total_horas, normal, extra_50, extra_100)
    # estão zeradas no banco (registros importados sem recálculo posterior).
    # IMPORTANTE: esse bloco roda ANTES de calcular_pagamento para que os
    # valores financeiros (v_extra_50, v_bruto etc.) também reflitam as horas reais.
    _tem_entrada = (
        "entrada" in df_func.columns
        and "saida" in df_func.columns
        and df_func["entrada"].notna().any()
    )
    _df_patched = df_func.copy()   # cópia que será passada ao calcular_pagamento
    if total_h == 0 and not df_func.empty and _tem_entrada:
        try:
            # ✅ FIX: substituído cálculo simplista (tudo H1, extra_100=0) por
            # calcular_detalhes_kitagawa, que classifica corretamente H1/H2/H3.
            # O fallback anterior subvalorizava trabalhadores em domingos/feriados
            # no Excel consolidado (extra 100% virava extra 50%).
            from utils.calculos import calcular_detalhes_kitagawa as _cdk

            def _parse_t(v):
                s = str(v or "").strip()
                if s in ("", "None", "nan"):
                    return None
                try:
                    return datetime.strptime(s[:5], "%H:%M").time()
                except Exception:
                    return None

            # Busca tipo_escala e data_inicio_escala do funcionário para H1/H2/H3
            _tipo_escala_fb   = "5x2"
            _inicio_escala_fb = None
            try:
                with get_connection() as _conn_fb:
                    _row_fb = _conn_fb.execute(
                        "SELECT tipo_escala, data_inicio_escala FROM funcionarios WHERE nome = ?",
                        (nome,),
                    ).fetchone()
                if _row_fb:
                    _tipo_escala_fb = _row_fb[0] or "5x2"
                    if _row_fb[1]:
                        _inicio_escala_fb = datetime.strptime(str(_row_fb[1])[:10], "%Y-%m-%d").date()
            except Exception:
                pass

            for idx2, _row in df_func.iterrows():
                _t_ent = _parse_t(_row.get("entrada"))
                _t_sai = _parse_t(_row.get("saida"))
                if not _t_ent or not _t_sai:
                    continue
                try:
                    _data   = pd.to_datetime(_row["data"]).date()
                    _t_alms = _parse_t(_row.get("almoco_ida"))
                    _t_almr = _parse_t(_row.get("almoco_retorno"))

                    det = _cdk(
                        data=_data,
                        h_ent=_t_ent,
                        h_sai=_t_sai,
                        h_alm_sai=_t_alms,
                        h_alm_ret=_t_almr,
                        tipo_escala=_tipo_escala_fb,
                        data_inicio_escala=_inicio_escala_fb,
                    )
                    _liq  = det["total_liquido"]
                    _ne50  = det["h_extra_50"]
                    _ne100 = det["h_extra_100"]

                    total_h  += _liq
                    h_normal += det["h_normal"]
                    h_e50    += _ne50
                    h_e100   += _ne100

                    # Patch no df para que calcular_pagamento receba valores corretos
                    _df_patched.at[idx2, "total_horas"] = round(_liq,  2)
                    _df_patched.at[idx2, "normal"]      = round(det["h_normal"], 2)
                    _df_patched.at[idx2, "extra_50"]    = round(_ne50,  2)
                    _df_patched.at[idx2, "extra_100"]   = round(_ne100, 2)
                except Exception as _e_patch:
                    logger.debug("exportacao_excel: patch dia: %s", _e_patch)
        except Exception as _e_fb:
            logger.debug("_calcular_resumo fallback horas: %s", _e_fb)

    # Financeiro via calcular_pagamento — usa df_patched (com horas corrigidas)
    pag = calcular_pagamento(_df_patched, salario_base)

    # ── Observações relevantes (exclui FOLGA/TRABALHO que são status padrão)
    _obs_series = df_func.get("observacao", pd.Series(dtype=str))
    _obs_unique = (
        _obs_series.dropna()
        .astype(str)
        .str.strip()
        .pipe(lambda s: s[~s.str.upper().isin(["FOLGA", "TRABALHO", "", "NONE", "NAN"])])
        .unique()
        .tolist()[:3]
    )
    _observacoes = "; ".join(_obs_unique) if _obs_unique else ""

    return {
        "nome":             nome,
        "salario_base":     salario_base,
        "dias_trabalhados": dias_trabalhados,
        "dias_ferias":      dias_ferias,
        "dias_atestado":    dias_atestado,
        "dias_falta":       dias_falta,
        "dias_dispensa":    dias_dispensa,
        "h_total":          round(total_h, 2),
        "total_horas":      round(total_h, 2),   # alias esperado pelos testes
        "h_normal":         round(h_normal, 2),
        "h_extra_50":       round(h_e50, 2),
        "h_extra_100":      round(h_e100, 2),
        "h_noturno":        round(h_not, 2),
        "h_extras_total":   round(h_e50 + h_e100, 2),
        "v_hora":           pag.get("valor_hora", 0.0),
        "v_extra_50":       pag.get("total_50", 0.0),
        "v_extra_100":      pag.get("total_100", 0.0),
        "v_noturno":        pag.get("total_adic_noturno", 0.0),
        "v_dsr":            pag.get("valor_dsr", 0.0),
        "v_um_terco":       pag.get("valor_um_terco", 0.0),
        "v_extras_total":   pag.get("total_extras", 0.0),
        "v_bruto":          pag.get("salario_bruto", salario_base),
        "observacoes":      _observacoes,
        "df_ponto":         df_func,   # guardamos para a aba individual
    }


# ─────────────────────────────────────────────────────────────────────────────
# ABA: RESUMO GERAL
# ─────────────────────────────────────────────────────────────────────────────

def _aba_resumo_geral(wb: Workbook, resumos: list[dict], mes: int, ano: int,
                      df_funcionarios: pd.DataFrame):
    ws = wb.create_sheet("Resumo Geral")
    ws.freeze_panes = "A4"

    nome_mes = MESES_PT[mes - 1]

    # ── Título ──────────────────────────────────────────────────────────────
    ws.merge_cells("A1:T1")
    cel_titulo = ws["A1"]
    cel_titulo.value = f"SISTEMA KITAGAWA — FECHAMENTO MENSAL — {nome_mes.upper()} / {ano}"
    cel_titulo.fill = _fill(COR_CABECALHO)
    cel_titulo.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=13)
    cel_titulo.alignment = _alinhar("center")
    ws.row_dimensions[1].height = 22
    try:
        from utils.excel_helpers import inserir_logo as _ins_logo
    except ImportError:
        from excel_helpers import inserir_logo as _ins_logo
    _ins_logo(ws, "A1", size=20)

    ws.merge_cells("A2:T2")
    cel_sub = ws["A2"]
    cel_sub.value = (
        f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}  ·  "
        f"Total colaboradores: {len(resumos)}"
    )
    cel_sub.fill = _fill(COR_SUBHEADER)
    cel_sub.font = _font(color=COR_TEXTO_BRANCO, size=9)
    cel_sub.alignment = _alinhar("center")
    ws.row_dimensions[2].height = 16

    # ── Cabeçalho ────────────────────────────────────────────────────────────
    cabecalhos = [
        "Nº", "Nome", "Função", "Equipe", "Turno",
        "Salário Base", "Dias Trab.", "Dias Férias", "Atestados", "Faltas",
        "H. Total", "H. Normal", "H. Extra 50%", "H. Extra 100%", "H. Extra Total", "H. Noturno",
        "Vlr. Extra 50%", "Vlr. Extra 100%", "Vlr. Extra Total", "Vlr. Noturno", "DSR", "TOTAL BRUTO",
    ]
    _aplicar_cabecalho(ws, 3, cabecalhos, fill_hex=COR_CABECALHO, font_size=9)
    ws.row_dimensions[3].height = 18

    # ── Dados ─────────────────────────────────────────────────────────────────
    # Prepara mapa equipe → info (função, turno) do df_funcionarios
    info_map = {}
    for _, row in df_funcionarios.iterrows():
        info_map[row["nome"]] = {
            "funcao": str(row.get("funcao", "") or ""),
            "equipe": str(row.get("equipe", "") or ""),
            "turno":  str(row.get("turno", "") or ""),
        }

    linha = 4
    equipe_atual = None
    totais = {k: 0.0 for k in [
        "dias_trabalhados", "dias_ferias", "dias_atestado", "dias_falta",
        "h_total", "h_normal", "h_extra_50", "h_extra_100", "h_extras_total", "h_noturno",
        "v_extra_50", "v_extra_100", "v_extras_total", "v_noturno", "v_dsr", "v_bruto",
        "salario_base",
    ]}
    seq = 1

    for r in resumos:
        info = info_map.get(r["nome"], {"funcao": "", "equipe": "", "turno": ""})
        equipe = info["equipe"] or "—"

        # Separador de equipe
        if equipe != equipe_atual:
            if equipe_atual is not None:
                ws.merge_cells(f"A{linha}:V{linha}")
                ws.row_dimensions[linha].height = 6
                linha += 1
            ws.merge_cells(f"A{linha}:V{linha}")
            cel_eq = ws.cell(row=linha, column=1, value=f"  📋 EQUIPE / SETOR: {equipe.upper()}")
            cel_eq.fill = _fill(COR_EQUIPE)
            cel_eq.font = _font(bold=True, color=COR_CABECALHO, size=9)
            cel_eq.alignment = _alinhar("left")
            ws.row_dimensions[linha].height = 16
            linha += 1
            equipe_atual = equipe

        # Cor zebra e alerta de extras
        h_extras = r["h_extras_total"]
        if h_extras >= LIMITE_EXTRAS_ALERTA:
            fill_linha = _fill(COR_ALERTA)
        elif linha % 2 == 0:
            fill_linha = _fill(COR_LINHAS_PAR)
        else:
            fill_linha = _fill(COR_LINHAS_IMPAR)

        valores = [
            seq,
            r["nome"],
            info["funcao"],
            equipe,
            info["turno"],
            r["salario_base"],
            r["dias_trabalhados"],
            r["dias_ferias"],
            r["dias_atestado"],
            r["dias_falta"],
            r["h_total"],
            r["h_normal"],
            r["h_extra_50"],
            r["h_extra_100"],
            r.get("h_extras_total", round(r["h_extra_50"] + r["h_extra_100"], 2)),  # H. Extra Total
            r["h_noturno"],
            r["v_extra_50"],
            r["v_extra_100"],
            r.get("v_extras_total", round(r["v_extra_50"] + r["v_extra_100"], 2)),  # Vlr. Extra Total
            r["v_noturno"],
            r["v_dsr"],
            r["v_bruto"],
        ]

        for col_idx, val in enumerate(valores, start=1):
            cel = ws.cell(row=linha, column=col_idx, value=val)
            cel.fill = fill_linha
            cel.font = _font(size=9)
            cel.border = _border_thin()
            cel.alignment = _alinhar(
                "right" if isinstance(val, (int, float)) else "left"
            )
            # col 6=Salário Base; 17,18,19,20=Vlr.Extra*; 21=DSR; 22=TOTAL BRUTO
            if col_idx in (6, 17, 18, 19, 20, 21, 22):
                cel.number_format = 'R$ #,##0.00'
            # col 11=H.Total; 12=H.Normal; 13=H.Ex50; 14=H.Ex100; 15=H.ExTot; 16=H.Noturno
            elif col_idx in (11, 12, 13, 14, 15, 16):
                cel.number_format = '0.00'

        ws.row_dimensions[linha].height = 15
        linha += 1
        seq += 1

        # Acumula totais
        for k in totais:
            totais[k] += r.get(k, 0)

    # ── Linha de total ────────────────────────────────────────────────────────
    linha += 1
    total_vals = [
        "TOTAL", "", "", "", "",
        totais["salario_base"],
        int(totais["dias_trabalhados"]),
        int(totais["dias_ferias"]),
        int(totais["dias_atestado"]),
        int(totais["dias_falta"]),
        totais["h_total"],
        totais["h_normal"],
        totais["h_extra_50"],
        totais["h_extra_100"],
        totais["h_extras_total"],   # H. Extra Total
        totais["h_noturno"],
        totais["v_extra_50"],
        totais["v_extra_100"],
        totais["v_extras_total"],   # Vlr. Extra Total
        totais["v_noturno"],
        totais["v_dsr"],
        totais["v_bruto"],
    ]
    for col_idx, val in enumerate(total_vals, start=1):
        cel = ws.cell(row=linha, column=col_idx, value=val)
        cel.fill = _fill(COR_TOTAL)
        cel.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=9)
        cel.border = _border_thin()
        cel.alignment = _alinhar("right" if isinstance(val, (int, float)) else "center")
        if col_idx in (6, 17, 18, 19, 20, 21, 22):
            cel.number_format = 'R$ #,##0.00'
        elif col_idx in (11, 12, 13, 14, 15, 16):
            cel.number_format = '0.00'
    ws.row_dimensions[linha].height = 18

    # ── Larguras ─────────────────────────────────────────────────────────────
    larguras = [4, 30, 18, 12, 8, 14, 8, 8, 8, 6,
                8, 8, 10, 10, 11, 8, 14, 14, 14, 12, 10, 14]
    for i, w in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.sheet_view.showGridLines = False


# ─────────────────────────────────────────────────────────────────────────────
# ABA: POR EQUIPE
# ─────────────────────────────────────────────────────────────────────────────

def _aba_por_equipe(wb: Workbook, resumos: list[dict],
                    df_funcionarios: pd.DataFrame, mes: int, ano: int):
    ws = wb.create_sheet("Por Equipe")
    ws.freeze_panes = "A4"

    nome_mes = MESES_PT[mes - 1]
    ws.merge_cells("A1:L1")
    cel_t = ws["A1"]
    cel_t.value = f"CONSOLIDADO POR EQUIPE — {nome_mes.upper()} / {ano}"
    cel_t.fill = _fill(COR_CABECALHO)
    cel_t.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=12)
    cel_t.alignment = _alinhar("center")
    ws.row_dimensions[1].height = 20

    # Cabeçalho
    cab = [
        "Equipe", "Qtd. Func.", "Folha Base Total",
        "H. Extras Total", "Vlr. Extras Total", "DSR Total",
        "1/3 Férias", "TOTAL BRUTO", "Média Salário", "Maior Extra (h)",
        "% Extras / Folha", "Alertas"
    ]
    _aplicar_cabecalho(ws, 3, cab, fill_hex=COR_SUBHEADER, font_size=9)
    ws.row_dimensions[3].height = 18

    # Agrupa por equipe
    info_map = {row["nome"]: str(row.get("equipe", "") or "SEM EQUIPE")
                for _, row in df_funcionarios.iterrows()}

    grupos: dict[str, list] = {}
    for r in resumos:
        eq = info_map.get(r["nome"], "SEM EQUIPE") or "SEM EQUIPE"
        grupos.setdefault(eq, []).append(r)

    linha = 4
    total_geral_bruto = 0.0
    total_geral_folha = 0.0

    for eq in sorted(grupos.keys()):
        membros = grupos[eq]
        n = len(membros)
        folha_base = sum(m["salario_base"] for m in membros)
        h_extras   = sum(m["h_extras_total"] for m in membros)
        v_extras   = sum(m["v_extra_50"] + m["v_extra_100"] for m in membros)
        v_dsr      = sum(m["v_dsr"] for m in membros)
        v_um_terco = sum(m["v_um_terco"] for m in membros)
        v_bruto    = sum(m["v_bruto"] for m in membros)
        media_sal  = folha_base / n if n else 0
        maior_ext  = max((m["h_extras_total"] for m in membros), default=0)
        pct_ext    = (v_extras / folha_base * 100) if folha_base > 0 else 0
        alertas    = sum(1 for m in membros if m["h_extras_total"] >= LIMITE_EXTRAS_ALERTA)

        fill_linha = _fill(COR_LINHAS_PAR) if linha % 2 == 0 else _fill(COR_LINHAS_IMPAR)
        alerta_txt = f"⚠️ {alertas} func. c/ extras ≥ {LIMITE_EXTRAS_ALERTA:.0f}h" if alertas else "✅ OK"

        vals = [eq, n, folha_base, round(h_extras, 2), round(v_extras, 2),
                round(v_dsr, 2), round(v_um_terco, 2), round(v_bruto, 2),
                round(media_sal, 2), round(maior_ext, 2),
                round(pct_ext, 2), alerta_txt]

        for col_idx, val in enumerate(vals, start=1):
            cel = ws.cell(row=linha, column=col_idx, value=val)
            cel.fill = fill_linha
            cel.font = _font(size=9)
            cel.border = _border_thin()
            cel.alignment = _alinhar("right" if isinstance(val, (int, float)) else "left")
            if col_idx in (3, 5, 6, 7, 8, 9):
                cel.number_format = 'R$ #,##0.00'
            elif col_idx in (4, 10):
                cel.number_format = '0.00'
            elif col_idx == 11:
                cel.number_format = '0.00'
                cel.value = round(pct_ext, 2)

        ws.row_dimensions[linha].height = 16
        linha += 1
        total_geral_bruto += v_bruto
        total_geral_folha += folha_base

    # Total geral
    linha += 1
    total_row = ["TOTAL GERAL", len(resumos), total_geral_folha,
                 "", "", "", "", total_geral_bruto, "", "", "", ""]
    for col_idx, val in enumerate(total_row, start=1):
        cel = ws.cell(row=linha, column=col_idx, value=val)
        cel.fill = _fill(COR_TOTAL)
        cel.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=9)
        cel.border = _border_thin()
        cel.alignment = _alinhar("right" if isinstance(val, (int, float)) else "center")
        if col_idx in (3, 8):
            cel.number_format = 'R$ #,##0.00'

    ws.row_dimensions[linha].height = 18
    larguras_eq = [18, 8, 16, 12, 14, 12, 12, 14, 14, 12, 14, 24]
    for i, w in enumerate(larguras_eq, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.sheet_view.showGridLines = False


# ─────────────────────────────────────────────────────────────────────────────
# ABA INDIVIDUAL: ESPELHO DE PONTO
# ─────────────────────────────────────────────────────────────────────────────

def _aba_individual(wb: Workbook, resumo: dict, info_func: dict,
                    mes: int, ano: int, df_ferias: pd.DataFrame,
                    nomes_usados: set | None = None):
    """Cria aba de espelho de ponto individual para um funcionário."""
    if nomes_usados is None:
        nomes_usados = set()
    # ✅ FIX MEL 4: Evita nomes de aba duplicados — dois funcionários com nomes
    # iguais nos primeiros 28 caracteres causavam InvalidFileException no openpyxl.
    nome_base = resumo["nome"][:28].strip()
    nome_aba = nome_base
    sufixo = 2
    while nome_aba in nomes_usados:
        nome_aba = f"{nome_base[:25]}_{sufixo}"
        sufixo += 1
    nomes_usados.add(nome_aba)
    ws = wb.create_sheet(nome_aba)
    ws.freeze_panes = "A6"

    nome_mes = MESES_PT[mes - 1]
    sal = resumo["salario_base"]
    v_hora = sal / JORNADA_MENSAL if sal > 0 else 0

    # ── Cabeçalho da ficha ──────────────────────────────────────────────────
    ws.merge_cells("A1:L1")
    t = ws["A1"]
    t.value = "ESPELHO DE PONTO — SISTEMA KITAGAWA"
    t.fill = _fill(COR_CABECALHO)
    t.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=12)
    t.alignment = _alinhar("center")
    ws.row_dimensions[1].height = 20

    # Informações do funcionário
    def info_row(row_num, label, value, col_start=1):
        cel_l = ws.cell(row=row_num, column=col_start, value=label)
        cel_l.font = _font(bold=True, size=9, color=COR_CABECALHO)
        cel_l.fill = _fill("EBF3FB")
        cel_l.border = _border_thin()
        cel_l.alignment = _alinhar("right")
        cel_v = ws.cell(row=row_num, column=col_start + 1, value=value)
        cel_v.font = _font(size=9)
        cel_v.border = _border_thin()
        cel_v.alignment = _alinhar("left")

    ws.row_dimensions[2].height = 15
    ws.row_dimensions[3].height = 15
    ws.row_dimensions[4].height = 15

    info_row(2, "Nome:", resumo["nome"])
    info_row(2, "Mês/Ano:", f"{nome_mes} / {ano}", col_start=4)
    info_row(2, "Equipe:", info_func.get("equipe", ""), col_start=7)
    info_row(3, "Função:", info_func.get("funcao", ""))
    info_row(3, "Turno:", info_func.get("turno", ""), col_start=4)
    info_row(3, "Salário Base:", formatar_moeda(sal), col_start=7)
    info_row(4, "Escala:", info_func.get("tipo_escala", ""), col_start=1)
    info_row(4, "Matrícula:", info_func.get("matricula", "—"), col_start=4)
    info_row(4, "Valor/Hora:", formatar_moeda(v_hora), col_start=7)

    ws.merge_cells("A5:L5")
    ws.row_dimensions[5].height = 8

    # ── Cabeçalho da tabela de ponto ─────────────────────────────────────────
    cab_ponto = [
        "Data", "Dia", "Status", "Entrada", "Alm. Ida", "Alm. Ret.",
        "Saída", "H. Normal", "H. Extra 50%", "H. Extra 100%",
        "H. Noturno", "H. Total"
    ]
    _aplicar_cabecalho(ws, 6, cab_ponto, fill_hex=COR_SUBHEADER, font_size=9)
    ws.row_dimensions[6].height = 16

    # ── Dias do mês ──────────────────────────────────────────────────────────
    _, ultimo_dia = calendar.monthrange(ano, mes)
    datas_mes = [date(ano, mes, d) for d in range(1, ultimo_dia + 1)]
    dias_semana_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

    df_ponto = resumo["df_ponto"].copy()
    if not df_ponto.empty:
        df_ponto["data"] = df_ponto["data"].astype(str)
        df_ponto_idx = df_ponto.set_index("data")
    else:
        df_ponto_idx = pd.DataFrame()

    # Períodos de férias do funcionário
    ferias_func = df_ferias[df_ferias["nome_funcionario"] == resumo["nome"]]
    def _is_ferias(d: date) -> bool:
        for _, fer in ferias_func.iterrows():
            try:
                if pd.to_datetime(fer["data_inicio"]).date() <= d <= pd.to_datetime(fer["data_fim"]).date():
                    return True
            except Exception as _e_fer_v:
                logger.debug("exportacao_excel: verificar férias: %s", _e_fer_v)
        return False

    linha = 7
    totais_col = {k: 0.0 for k in ["normal", "extra_50", "extra_100", "adicional_noturno", "total_horas"]}

    for dt in datas_mes:
        data_str = str(dt)
        dia_semana = dias_semana_pt[dt.weekday()]
        is_fds = dt.weekday() >= 5
        is_fer = _is_ferias(dt)

        if is_fer:
            status = "Férias"
            fill_d = _fill(COR_FERIAS)
        elif is_fds:
            status = "Folga"
            fill_d = _fill("F2F2F2")
        else:
            status = "Trabalho"
            fill_d = _fill(COR_LINHAS_IMPAR) if linha % 2 != 0 else _fill(COR_LINHAS_PAR)

        # Dados de ponto
        tem_reg = (not df_ponto_idx.empty) and (data_str in df_ponto_idx.index)
        if tem_reg:
            reg = df_ponto_idx.loc[data_str]
            if isinstance(reg, pd.DataFrame):
                reg = reg.iloc[0]
            entrada  = str(reg.get("entrada", "") or "")
            alm_ida  = str(reg.get("almoco_ida", "") or "")
            alm_ret  = str(reg.get("almoco_retorno", "") or "")
            saida    = str(reg.get("saida", "") or "")
            h_nor    = float(reg.get("normal", 0) or 0)
            h_e50    = float(reg.get("extra_50", 0) or 0)
            h_e100   = float(reg.get("extra_100", 0) or 0)
            h_not    = float(reg.get("adicional_noturno", 0) or 0)
            h_tot    = float(reg.get("total_horas", 0) or 0)
            if status not in ("Férias",):
                status = "Trabalho" if h_tot > 0 else status
        else:
            entrada = alm_ida = alm_ret = saida = ""
            h_nor = h_e50 = h_e100 = h_not = h_tot = 0.0

        vals = [
            dt.strftime("%d/%m/%Y"), dia_semana, status,
            entrada, alm_ida, alm_ret, saida,
            h_nor if h_nor else None,
            h_e50 if h_e50 else None,
            h_e100 if h_e100 else None,
            h_not if h_not else None,
            h_tot if h_tot else None,
        ]

        for col_idx, val in enumerate(vals, start=1):
            cel = ws.cell(row=linha, column=col_idx, value=val)
            cel.fill = fill_d
            cel.font = _font(size=9, bold=(col_idx == 3 and status == "Férias"))
            cel.border = _border_thin()
            cel.alignment = _alinhar(
                "center" if col_idx in (1, 2, 3, 4, 5, 6, 7) else "right"
            )
            if col_idx in (8, 9, 10, 11, 12):
                cel.number_format = '0.00'

        ws.row_dimensions[linha].height = 14
        linha += 1

        totais_col["normal"] += h_nor
        totais_col["extra_50"] += h_e50
        totais_col["extra_100"] += h_e100
        totais_col["adicional_noturno"] += h_not
        totais_col["total_horas"] += h_tot

    # ── Linha de totais ───────────────────────────────────────────────────────
    linha += 1
    tot_vals = [
        "TOTAIS", "", f"{resumo['dias_trabalhados']} dias", "", "", "", "",
        round(totais_col["normal"], 2),
        round(totais_col["extra_50"], 2),
        round(totais_col["extra_100"], 2),
        round(totais_col["adicional_noturno"], 2),
        round(totais_col["total_horas"], 2),
    ]
    for col_idx, val in enumerate(tot_vals, start=1):
        cel = ws.cell(row=linha, column=col_idx, value=val)
        cel.fill = _fill(COR_SUBHEADER)
        cel.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=9)
        cel.border = _border_thin()
        cel.alignment = _alinhar("center" if col_idx <= 7 else "right")
        if col_idx in (8, 9, 10, 11, 12):
            cel.number_format = '0.00'
    ws.row_dimensions[linha].height = 16
    linha += 2

    # ── Resumo financeiro ─────────────────────────────────────────────────────
    r = resumo
    fin_items = [
        ("Salário Base",          sal),
        ("Horas Extras 50%",      r["v_extra_50"]),
        ("Horas Extras 100%",     r["v_extra_100"]),
        ("Adicional Noturno",     r["v_noturno"]),
        ("DSR (Súm. 172 TST)",    r["v_dsr"]),
        ("1/3 Férias (proporc.)", r["v_um_terco"]),
        ("TOTAL BRUTO",           r["v_bruto"]),
    ]
    ws.cell(row=linha, column=1, value="RESUMO FINANCEIRO").font = _font(
        bold=True, color=COR_CABECALHO, size=10)
    ws.row_dimensions[linha].height = 16
    linha += 1

    for descricao, valor in fin_items:
        is_total = descricao == "TOTAL BRUTO"
        fill_fin = _fill(COR_TOTAL if is_total else "F5F5F5")
        font_fin = _font(bold=is_total, color=COR_TEXTO_BRANCO if is_total else COR_TEXTO_ESCURO, size=9)

        cel_d = ws.cell(row=linha, column=1, value=descricao)
        cel_d.fill = fill_fin
        cel_d.font = font_fin
        cel_d.border = _border_thin()
        cel_d.alignment = _alinhar("left")
        ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=4)

        cel_v = ws.cell(row=linha, column=5, value=valor)
        cel_v.fill = fill_fin
        cel_v.font = font_fin
        cel_v.border = _border_thin()
        cel_v.alignment = _alinhar("right")
        cel_v.number_format = 'R$ #,##0.00'
        ws.row_dimensions[linha].height = 15
        linha += 1

    # Larguras
    larg_ind = [12, 5, 10, 8, 8, 8, 8, 9, 10, 10, 9, 9]
    for i, w in enumerate(larg_ind, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.sheet_view.showGridLines = False


# ─────────────────────────────────────────────────────────────────────────────
# ABA INTRO / ÍNDICE
# ─────────────────────────────────────────────────────────────────────────────

def _aba_indice(wb: Workbook, resumos: list[dict], mes: int, ano: int):
    ws = wb.create_sheet("Índice", 0)  # primeira aba

    nome_mes = MESES_PT[mes - 1]
    ws.merge_cells("A1:F1")
    t = ws["A1"]
    t.value = "SISTEMA KITAGAWA — EXPORTAÇÃO CONSOLIDADA"
    t.fill = _fill(COR_CABECALHO)
    t.font = _font(bold=True, color=COR_TEXTO_BRANCO, size=14)
    t.alignment = _alinhar("center")
    ws.row_dimensions[1].height = 24
    try:
        from utils.excel_helpers import inserir_logo as _ins_logo
    except ImportError:
        from excel_helpers import inserir_logo as _ins_logo
    _ins_logo(ws, "A1", size=22)

    info_items = [
        ("Período:", f"{nome_mes} / {ano}"),
        ("Gerado em:", datetime.now().strftime("%d/%m/%Y às %H:%M")),
        ("Total de colaboradores:", str(len(resumos))),
        ("", ""),
        ("Abas disponíveis:", ""),
        ("  → Índice", "Esta aba — visão geral das abas"),
        ("  → Resumo Geral", "Uma linha por funcionário, todos os totais do mês"),
        ("  → Por Equipe", "Agrupamento financeiro consolidado por equipe"),
        ("  → [Nome]", "Espelho de ponto individual + resumo financeiro"),
    ]

    for i, (lbl, val) in enumerate(info_items, start=3):
        cel_l = ws.cell(row=i, column=1, value=lbl)
        cel_l.font = _font(bold=bool(lbl), size=10)
        cel_v = ws.cell(row=i, column=2, value=val)
        cel_v.font = _font(size=10)
        ws.row_dimensions[i].height = 16

    # Legenda de cores
    linha_leg = len(info_items) + 5
    ws.cell(row=linha_leg, column=1, value="Legenda de cores:").font = _font(bold=True, size=9)
    leg = [
        (COR_ALERTA,  "⚠️ Funcionário com horas extras acima de 40h"),
        (COR_FERIAS,  "🏖️ Dias de férias"),
        ("F2F2F2",    "🏠 Final de semana / folga"),
        (COR_LINHAS_PAR, "Linha alternada (zebra)"),
    ]
    for j, (cor, desc) in enumerate(leg, start=1):
        cel = ws.cell(row=linha_leg + j, column=1, value="   " + desc)
        cel.fill = _fill(cor)
        cel.font = _font(size=9)
        cel.border = _border_thin()
        ws.row_dimensions[linha_leg + j].height = 15

    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 30
    ws.sheet_view.showGridLines = False


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÃO PRINCIPAL: GERAR EXCEL CONSOLIDADO
# ─────────────────────────────────────────────────────────────────────────────

def gerar_excel_consolidado(mes: int, ano: int,
                             incluir_individuais: bool = True,
                             progresso_callback=None) -> bytes:
    """
    Gera o Excel consolidado mensal e retorna os bytes prontos para download.

    Args:
        mes: Número do mês (1–12)
        ano: Ano de referência
        incluir_individuais: Se True, gera uma aba por funcionário
        progresso_callback: Função opcional (st.progress) para feedback visual

    Returns:
        bytes — conteúdo do arquivo .xlsx
    """
    # 1. Busca de dados
    df_func = _buscar_funcionarios_ativos()
    if df_func.empty:
        raise ValueError("Nenhum funcionário ativo encontrado no banco de dados.")

    df_registros = _buscar_registros_mes(mes, ano)
    df_ferias    = _buscar_ferias_mes(mes, ano)
    df_escala    = _buscar_escala_mes(mes, ano)

    total = len(df_func)
    resumos = []

    # 2. Calcula resumo de cada funcionário
    for i, (_, func_row) in enumerate(df_func.iterrows()):
        nome     = func_row["nome"]
        sal_base = float(func_row.get("salario_base") or 0)

        res = _calcular_resumo_funcionario(
            nome=nome,
            salario_base=sal_base,
            df_registros_mes=df_registros,
            df_ferias=df_ferias,
            df_escala=df_escala,
            mes=mes,
            ano=ano,
        )
        # Enriquece com info extra do df_func
        res["funcao"]      = str(func_row.get("funcao", "") or "")
        res["equipe"]      = str(func_row.get("equipe", "") or "")
        res["turno"]       = str(func_row.get("turno", "") or "")
        res["tipo_escala"] = str(func_row.get("tipo_escala", "") or "")
        res["matricula"]   = str(func_row.get("matricula", "") or "")
        resumos.append(res)

        if progresso_callback:
            progresso_callback((i + 1) / total)

    # 3. Monta o workbook
    wb = Workbook()
    # Remove a aba padrão
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]

    _aba_indice(wb, resumos, mes, ano)
    _aba_resumo_geral(wb, resumos, mes, ano, df_func)
    _aba_por_equipe(wb, resumos, df_func, mes, ano)

    if incluir_individuais:
        _nomes_abas: set = set()
        for res in resumos:
            info_func = {
                "funcao":      res["funcao"],
                "equipe":      res["equipe"],
                "turno":       res["turno"],
                "tipo_escala": res["tipo_escala"],
                "matricula":   res["matricula"],
            }
            try:
                _aba_individual(wb, res, info_func, mes, ano, df_ferias, _nomes_abas)
            except Exception as e:
                logger.warning("Erro na aba individual de %s: %s", res['nome'], e)

    # 4. Serializa para bytes
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÃO PRINCIPAL: GERAR PDF CONSOLIDADO (fpdf2)
# ─────────────────────────────────────────────────────────────────────────────

