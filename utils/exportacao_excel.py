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
from utils.calculos import calcular_pagamento, calcular_horas_trabalhadas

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
# ABAS DO WORKBOOK — em utils/exportacao_excel_abas.py
# Re-exportadas sob demanda (lazy) para compatibilidade retroativa.
# ─────────────────────────────────────────────────────────────────────────────
_NOMES_ABAS = frozenset({"_aba_resumo_geral", "_aba_por_equipe", "_aba_individual", "_aba_indice"})


def __getattr__(nome: str):
    if nome in _NOMES_ABAS:
        try:
            from utils import exportacao_excel_abas as _mod
        except ImportError:
            import exportacao_excel_abas as _mod
        return getattr(_mod, nome)
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")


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
    try:
        from utils.exportacao_excel_abas import (
            _aba_indice, _aba_resumo_geral, _aba_por_equipe, _aba_individual,
        )
    except ImportError:
        from exportacao_excel_abas import (
            _aba_indice, _aba_resumo_geral, _aba_por_equipe, _aba_individual,
        )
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

