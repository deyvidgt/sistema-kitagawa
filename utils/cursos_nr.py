# -*- coding: utf-8 -*-
"""
utils/cursos_nr.py
==================
Gestão de Cursos e Treinamentos — Sistema Kitagawa v2026.5

Cobre dois tipos de treinamento:
  1. NRs obrigatórias: NR-01, 06, 07, 11, 12, 17, 23, 26, 31, 35
  2. Outros treinamentos: Direção Defensiva, MOPP, Primeiros Socorros, etc.

Funcionalidades:
  • Cadastro unificado com validade automática por curso
  • Alertas de vencimento (30 / 60 dias)
  • Exportação Excel e PDF por funcionário
  • Dashboard de conformidade por NR
  • Certificado em BLOB (PDF/imagem)

Ponto de entrada: aba_cursos_nr()
"""
from __future__ import annotations


import io
import logging
from datetime import date, datetime
from typing import Any, Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


class _CursosNrHistoricoPDF(_FPDF_BASE):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            try:
                from utils.pdf_base import get_logo_path
            except ImportError:
                from pdf_base import get_logo_path
            self._logo_path = get_logo_path()
        except Exception:
            self._logo_path = None

    def header(self):
        self.set_fill_color(20, 70, 120)
        self.rect(0, 0, 210, 20, "F")
        if self._logo_path:
            try:
                self.image(self._logo_path, x=6, y=3, w=15, h=15)
            except Exception:
                pass
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.set_y(6)
        self.cell(0, 8, "SISTEMA KITAGAWA - HISTORICO DE CURSOS E TREINAMENTOS", align="C")
        self.ln(22)
        self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(140, 140, 140)
        self.cell(
            0, 5,
            f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}  |  "
            "Sistema Kitagawa · Gestao de Seguranca do Trabalho",
            align="C",
        )

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

# NRs obrigatórias: (código, nome completo, validade padrão em meses)
NRS: list[tuple[str, str, int]] = [
    ("NR-01", "Disposições Gerais e Gerenciamento de Riscos Ocupacionais", 24),
    ("NR-06", "Equipamentos de Proteção Individual (EPI)",                  12),
    ("NR-07", "Programa de Controle Médico de Saúde Ocupacional (PCMSO)",  12),
    ("NR-11", "Transporte, Movimentação e Manuseio de Materiais",          36),
    ("NR-12", "Segurança no Trabalho em Máquinas e Equipamentos",          12),
    ("NR-17", "Ergonomia",                                                  24),
    ("NR-23", "Proteção Contra Incêndios",                                  12),
    ("NR-26", "Sinalização de Segurança",                                   24),
    ("NR-31", "Segurança e Saúde no Trabalho na Agricultura e Pecuária",   36),
    ("NR-35", "Trabalho em Altura",                                         24),
]

_NR_MAP: dict[str, tuple[str, int]] = {cod: (nome, val) for cod, nome, val in NRS}
NR_CODIGOS = [cod for cod, _, _ in NRS]

# Outros treinamentos: (nome exibido, código interno, validade padrão em meses)
OUTROS_TREINAMENTOS: list[tuple[str, str, int]] = [
    ("Direção Defensiva",                   "DD",    24),
    ("MOPP — Transporte de Produtos Perigosos", "MOPP",  60),
    ("Primeiros Socorros",                  "PS",    24),
    ("Combate a Incêndio Prático",          "CI",    12),
    ("Operação de Empilhadeira",            "EMP",   12),
    ("Operação de Máquinas Agrícolas",      "MA",    36),
    ("Integração / Admissional",            "INT",    0),  # 0 = sem vencimento
    ("Reciclagem Operacional",              "REC",   12),
    ("Brigada de Emergência",               "BE",    12),
    ("PCMAT / PPRA",                        "PPRA",  12),
    ("Personalizado",                       "OUTRO", 12),
]

_OUTRO_MAP: dict[str, tuple[str, int]] = {cod: (nome, val) for nome, cod, val in OUTROS_TREINAMENTOS}
OUTRO_NOMES = [nome for nome, _, _ in OUTROS_TREINAMENTOS]
_OUTRO_NOME_MAP: dict[str, tuple[str, int]] = {nome: (cod, val) for nome, cod, val in OUTROS_TREINAMENTOS}

# Alerta
ALERTA_CRITICO = 30
ALERTA_ATENCAO = 60

# Sentinel: treinamentos sem vencimento (validade = 0)
_SEM_VENCIMENTO = 0


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabelas() -> None:
    """
    Garante que a tabela cursos_nr e seus índices existem no banco.

    Executada automaticamente na primeira chamada de listar_treinamentos().
    Inclui migração automática: adiciona coluna tipo_treinamento se ausente.
    Falha silenciosamente com log de erro para não interromper o fluxo.
    """
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cursos_nr (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome_funcionario  TEXT    NOT NULL,
                    nr_codigo         TEXT    NOT NULL,
                    nr_nome           TEXT    NOT NULL,
                    tipo_treinamento  TEXT    NOT NULL DEFAULT 'NR',
                    data_realizacao   TEXT    NOT NULL,
                    data_vencimento   TEXT,
                    validade_meses    INTEGER NOT NULL DEFAULT 24,
                    instrutor         TEXT,
                    carga_horaria     INTEGER,
                    certificado_num   TEXT,
                    instituicao       TEXT,
                    observacao        TEXT,
                    certificado_blob  BLOB,
                    certificado_mime  TEXT,
                    certificado_nome  TEXT,
                    usuario_registro  TEXT,
                    data_registro     TEXT    DEFAULT (date('now')),
                    ativo             INTEGER NOT NULL DEFAULT 1
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cnr_func "
                "ON cursos_nr(nome_funcionario)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cnr_venc "
                "ON cursos_nr(data_vencimento)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cnr_nr "
                "ON cursos_nr(nr_codigo)"
            )
            # Migração: adiciona coluna tipo_treinamento se não existir (banco antigo)
            try:
                conn.execute(
                    "ALTER TABLE cursos_nr ADD COLUMN tipo_treinamento TEXT NOT NULL DEFAULT 'NR'"
                )
            except Exception:
                pass  # já existe
            # Migração: data_vencimento pode ser NULL (treinamentos sem vencimento)
            # SQLite permite isso nativamente — sem ação necessária
    except Exception as exc:
        logger.error("cursos_nr._criar_tabelas: %s", exc)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DE BANCO
# ─────────────────────────────────────────────────────────────────────────────

def _listar_funcionarios() -> list[str]:
    """
    Retorna nomes de funcionários ativos para uso nos formulários de NR.

    Returns:
        Lista de nomes ordenados alfabeticamente. Lista vazia em caso de erro.
    """
    try:
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        from cache import listar_nomes_funcionarios_ativos
    return listar_nomes_funcionarios_ativos()


@st.cache_data(ttl=120, show_spinner=False)
def listar_treinamentos(
    nome_func: Optional[str] = None,
    nr_codigo: Optional[str] = None,
    tipo: Optional[str] = None,
    apenas_ativos: bool = True,
) -> pd.DataFrame:
    """
    Consulta treinamentos com filtros opcionais. Resultado cacheado por 2 min.

    Args:
        nome_func: Filtrar por nome exato do funcionário.
        nr_codigo: Filtrar por código de NR (ex: 'NR-35').
        tipo: Filtrar por tipo ('NR' ou 'OUTRO').
        apenas_ativos: Se True, exclui registros com ativo=0.

    Returns:
        DataFrame com colunas id, nome_funcionario, nr_codigo, nr_nome,
        tipo_treinamento, data_realizacao, data_vencimento, validade_meses,
        instrutor, carga_horaria, certificado_num, instituicao, observacao,
        usuario_registro, data_registro. Vazio em caso de erro.

    Example:
        >>> df = listar_treinamentos(nome_func='João', nr_codigo='NR-35')
        >>> isinstance(df, pd.DataFrame)
        True
    """
    _criar_tabelas()
    filtros = ["1=1"]
    params: list = []
    if apenas_ativos:
        filtros.append("ativo = 1")
    if nome_func:
        filtros.append("nome_funcionario = ?")
        params.append(nome_func)
    if nr_codigo:
        filtros.append("nr_codigo = ?")
        params.append(nr_codigo)
    if tipo:
        filtros.append("tipo_treinamento = ?")
        params.append(tipo)
    where = " AND ".join(filtros)
    try:
        with get_connection() as conn:
            return pd.read_sql(
                f"""
                SELECT id, nome_funcionario, nr_codigo, nr_nome,
                       tipo_treinamento,
                       data_realizacao, data_vencimento, validade_meses,
                       instrutor, carga_horaria, certificado_num,
                       instituicao, observacao, usuario_registro, data_registro
                FROM cursos_nr
                WHERE {where}
                ORDER BY data_vencimento ASC
                """,
                conn,
                params=params,
            )
    except Exception as exc:
        logger.error("listar_treinamentos: %s", exc)
        return pd.DataFrame()


def _status_vencimento(data_venc_str: Optional[str]) -> tuple[str, str, str]:
    """
    Retorna tupla de exibição para o status de vencimento do curso.

    Args:
        data_venc_str: Data de vencimento no formato ISO (YYYY-MM-DD), ou None.

    Returns:
        Tupla (emoji, descricao, cor_hex) onde:
        - emoji: '🔴', '🟠', '🟡', '🟢' ou '⬜'
        - descricao: texto legível sobre o status (ex: 'Vencido há 5 dias')
        - cor_hex: cor HTML correspondente ao status

    Example:
        >>> _status_vencimento('2020-01-01')
        ('🔴', 'Vencido há ... dias', '#C62828')
        >>> _status_vencimento(None)
        ('⬜', 'Sem vencimento', '#90A4AE')
    """
    if not data_venc_str or str(data_venc_str).strip() in ("", "None", "nan"):
        return "⬜", "Sem vencimento", "#90A4AE"
    try:
        venc = date.fromisoformat(str(data_venc_str))
    except Exception:
        pass
        return "⚪", "Desconhecido", "#B0BEC5"
    delta = (venc - date.today()).days
    if delta < 0:
        return "🔴", f"Vencido há {abs(delta)} dias", "#C62828"
    if delta <= ALERTA_CRITICO:
        return "🟠", f"Vence em {delta} dias", "#E65100"
    if delta <= ALERTA_ATENCAO:
        return "🟡", f"Vence em {delta} dias", "#F9A825"
    return "🟢", f"Valido - {delta} dias restantes", "#2E7D32"


def _fmt(d: Optional[str]) -> str:
    """
    Formata data ISO (YYYY-MM-DD) para o padrão brasileiro (DD/MM/YYYY).

    Args:
        d: String de data no formato ISO, ou None/vazio.

    Returns:
        Data formatada como 'DD/MM/YYYY', '-' se vazio/None,
        ou a string original se não for uma data válida.

    Example:
        >>> _fmt('2025-09-05')
        '05/09/2025'
        >>> _fmt(None)
        '-'
    """
    if not d or str(d).strip() in ("", "None", "nan"):
        return "-"
    try:
        return date.fromisoformat(str(d)).strftime("%d/%m/%Y")
    except Exception:
        pass
        return str(d)


def _calcular_vencimento(data_realizacao: date, validade_meses: int) -> Optional[date]:
    """
    Calcula a data de vencimento adicionando meses à data de realização.

    Args:
        data_realizacao: Data em que o treinamento foi realizado.
        validade_meses: Número de meses de validade. 0 ou negativo indica sem vencimento.

    Returns:
        Data de vencimento calculada, ou None se validade_meses <= 0.

    Example:
        >>> _calcular_vencimento(date(2025, 1, 15), 12)
        date(2026, 1, 15)
        >>> _calcular_vencimento(date(2025, 1, 1), 0)
        None
    """
    if validade_meses <= _SEM_VENCIMENTO:
        return None
    import calendar
    m = data_realizacao.month + validade_meses
    ano = data_realizacao.year + (m - 1) // 12
    mes = (m - 1) % 12 + 1
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    dia = min(data_realizacao.day, ultimo_dia)
    return date(ano, mes, dia)


def _dias_ate_vencer(v_str: Optional[str]) -> Optional[int]:
    """
    Calcula quantos dias faltam até o vencimento do treinamento.

    Args:
        v_str: Data de vencimento no formato ISO (YYYY-MM-DD), ou None.

    Returns:
        Número inteiro de dias (negativo se já vencido), ou None para
        treinamentos sem data de vencimento.
    """
    if not v_str or str(v_str).strip() in ("", "None", "nan"):
        return None  # sem vencimento — não entra nos alertas
    try:
        return (date.fromisoformat(str(v_str)) - date.today()).days
    except Exception:
        pass
        return None


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO
# ─────────────────────────────────────────────────────────────────────────────

def _exportar_excel(df: pd.DataFrame) -> bytes:
    """
    Exporta DataFrame de treinamentos para bytes XLSX formatado.

    Converte datas para o padrão brasileiro, renomeia colunas para Title Case
    e ajusta largura das colunas automaticamente.

    Args:
        df: DataFrame retornado por listar_treinamentos().

    Returns:
        Bytes do arquivo .xlsx pronto para download (assinatura b'PK').

    Example:
        >>> data = _exportar_excel(pd.DataFrame())
        >>> data[:2]
        b'PK'
    """
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_exp = df.copy()
        for col in ("data_realizacao", "data_vencimento", "data_registro"):
            if col in df_exp.columns:
                df_exp[col] = df_exp[col].apply(_fmt)
        df_exp.columns = [c.replace("_", " ").title() for c in df_exp.columns]
        df_exp.to_excel(writer, index=False, sheet_name="Treinamentos")
        ws = writer.sheets["Treinamentos"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(
                len(str(col[0].value or "")), 14
            )
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(ws, "TREINAMENTOS NR — KITAGAWA", len(df_exp.columns))
    return buf.getvalue()


class _KitagawaPDF:
    """Classe PDF com cabeçalho e rodapé padrão do Sistema Kitagawa."""

    _instance: "Any | None" = None

    @staticmethod
    def criar() -> "Any":
        """Instancia o PDF com fpdf2. Levanta RuntimeError se fpdf2 não instalado."""
        try:
            from fpdf import FPDF  # noqa: F401 — verifica disponibilidade
        except ImportError:
            raise RuntimeError("fpdf2 não instalado — pip install fpdf2")
        return _CursosNrHistoricoPDF(unit="mm", format="A4")


def _gerar_pdf_funcionario(nome_func: str, df: pd.DataFrame) -> bytes:
    """
    Gera PDF com histórico de cursos e treinamentos do funcionário.

    Args:
        nome_func: Nome completo do funcionário.
        df: DataFrame retornado por listar_treinamentos(nome_func=nome_func).

    Returns:
        Bytes do arquivo .pdf pronto para download (assinatura b'%PDF').

    Raises:
        RuntimeError: Se a biblioteca fpdf2 não estiver instalada.

    Example:
        >>> pdf = _gerar_pdf_funcionario('João', pd.DataFrame())
        >>> pdf[:4]
        b'%PDF'
    """
    pdf = _KitagawaPDF.criar()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Cabeçalho do funcionário
    pdf.set_fill_color(220, 235, 248)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 8, "  DADOS DO COLABORADOR", fill=True)
    pdf.ln(10)

    def _campo_pdf(lbl, val, lw=40):
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(lw, 6, lbl, border="B")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 6, str(val or ""), border="B")
        pdf.ln(7)

    _campo_pdf("Funcionario:", nome_func)
    _campo_pdf("Data de emissao:", datetime.now().strftime("%d/%m/%Y"))
    pdf.ln(5)

    if df.empty:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 8, "Nenhum treinamento registrado.", align="C")
    else:
        hoje = date.today()

        # Separa NRs e Outros para seções distintas no PDF
        for tipo_label, tipo_key in [
            ("NORMAS REGULAMENTADORAS (NR)", "NR"),
            ("OUTROS TREINAMENTOS",          "OUTRO"),
        ]:
            df_sec = df[df.get("tipo_treinamento", pd.Series(["NR"] * len(df))) == tipo_key] \
                if "tipo_treinamento" in df.columns \
                else (df if tipo_key == "NR" else pd.DataFrame())
            if df_sec.empty:
                continue

            pdf.set_fill_color(50, 100, 160)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 7, f"  {tipo_label}", fill=True)
            pdf.ln(8)

            # Cabeçalho da tabela
            pdf.set_fill_color(20, 70, 120)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 8)
            cols   = ["Codigo", "Treinamento", "Realizacao", "Vencimento", "C.H.", "Status"]
            widths = [18,       72,             25,           25,           14,     36]
            for c, w in zip(cols, widths):
                pdf.cell(w, 7, c, fill=True, border=1)
            pdf.ln()

            for _, row in df_sec.iterrows():
                dias = _dias_ate_vencer(row.get("data_vencimento"))
                if dias is None:
                    status = "SEM VENC."
                    pdf.set_fill_color(230, 230, 230)
                elif dias < 0:
                    status = "VENCIDO"
                    pdf.set_fill_color(255, 200, 200)
                elif dias <= ALERTA_CRITICO:
                    status = f"Vence {dias}d"
                    pdf.set_fill_color(255, 230, 180)
                elif dias <= ALERTA_ATENCAO:
                    status = f"Vence {dias}d"
                    pdf.set_fill_color(255, 255, 200)
                else:
                    status = "VALIDO"
                    pdf.set_fill_color(220, 255, 220)

                pdf.set_text_color(0, 0, 0)
                pdf.set_font("Helvetica", "", 7)
                vals = [
                    str(row.get("nr_codigo", "")),
                    str(row.get("nr_nome", ""))[:50],
                    _fmt(str(row.get("data_realizacao", ""))),
                    _fmt(str(row.get("data_vencimento", ""))) if row.get("data_vencimento") else "—",
                    f"{int(row['carga_horaria'])}h" if row.get("carga_horaria") else "—",
                    status,
                ]
                for v, w in zip(vals, widths):
                    pdf.cell(w, 6, v, fill=True, border=1)
                pdf.ln()
            pdf.ln(4)

    # Assinatura
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(90, 5, "_" * 40, align="C")
    pdf.cell(10, 5, "")
    pdf.cell(90, 5, "_" * 40, align="C")
    pdf.ln(5)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(90, 5, "Assinatura do Colaborador", align="C")
    pdf.cell(10, 5, "")
    pdf.cell(90, 5, "Responsavel de SESMT / RH", align="C")

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES DA UI
# ─────────────────────────────────────────────────────────────────────────────


def _garantir_tabela(conn) -> None:
    """Garante que a tabela cursos_nr existe no banco."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS cursos_nr (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            nr_codigo TEXT NOT NULL,
            nr_nome TEXT NOT NULL,
            tipo_treinamento TEXT NOT NULL DEFAULT 'NR',
            data_realizacao TEXT NOT NULL,
            data_vencimento TEXT,
            validade_meses INTEGER NOT NULL DEFAULT 24,
            instrutor TEXT,
            carga_horaria INTEGER,
            certificado_num TEXT,
            instituicao TEXT,
            observacao TEXT,
            certificado_blob BLOB,
            certificado_mime TEXT,
            certificado_nome TEXT,
            usuario_registro TEXT,
            data_registro TEXT DEFAULT (date('now')),
            ativo INTEGER NOT NULL DEFAULT 1
        );
        CREATE INDEX IF NOT EXISTS idx_cnr_func ON cursos_nr(nome_funcionario);
        CREATE INDEX IF NOT EXISTS idx_cnr_venc ON cursos_nr(data_vencimento);
    """)


def alertas_cursos_nr(dias_alerta: int = 90, dias_critico: int = 30) -> list[dict]:
    """
    Retorna lista de alertas para cursos NR com vencimento próximo ou vencido.
    Integrado ao GeradorAlertasRH em dashboard_alertas.py.
    """
    from datetime import date, timedelta
    alertas = []
    hoje = date.today()
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            rows = conn.execute(
                """SELECT nome_funcionario, nr_codigo, nr_nome, data_vencimento
                   FROM cursos_nr
                   WHERE data_vencimento IS NOT NULL AND data_vencimento != ''
                     AND ativo = 1
                   ORDER BY data_vencimento"""
            ).fetchall()
    except Exception as _e:
        logger.debug("alertas_cursos_nr: %s", _e)
        return []

    for row in rows:
        nome, nr_cod, nr_nome, venc_str = row
        try:
            d_venc = date.fromisoformat(str(venc_str)[:10])
            dias = (d_venc - hoje).days
        except Exception:
            continue

        if dias > dias_alerta:
            continue

        nivel = "critico" if dias <= dias_critico else "atencao"
        if dias < 0:
            msg = f"Curso {nr_cod} ({nr_nome}) VENCIDO há {abs(dias)}d — {nome}"
        else:
            msg = f"Curso {nr_cod} ({nr_nome}) vence em {dias}d — {nome}"

        alertas.append({
            "funcionario": nome,
            "nr_codigo":   nr_cod,
            "nr_nome":     nr_nome,
            "vencimento":  str(venc_str)[:10],
            "dias":        dias,
            "nivel":       nivel,
            "mensagem":    msg,
        })

    return alertas


def aba_cursos_nr() -> None:
    """Facade — implementação em utils/cursos_nr_ui.py."""
    try:
        from utils.cursos_nr_ui import aba_cursos_nr as _fn
    except ImportError:
        from cursos_nr_ui import aba_cursos_nr as _fn
    _fn()
