# -*- coding: utf-8 -*-
"""
pcmso.py — Gestão de PGRTR, PCMSO e LTCAT — Sistema Kitagawa v2026.5
======================================================================
Módulo para gerenciamento dos Programas Técnicos de Segurança e Saúde
no Trabalho obrigatórios pela NR-07, NR-09 e legislação complementar:

  • PGRTR  — Programa de Gerenciamento de Riscos no Trabalho Rural
  • PCMSO  — Programa de Controle Médico e Saúde Ocupacional (NR-07)
  • LTCAT  — Laudo Técnico das Condições Ambientais do Trabalho

Funcionalidades:
  • Upload e armazenamento dos 3 documentos (PDF) no banco SQLite
  • Controle de vigência com alertas de vencimento (30/60/90 dias)
  • Registro dos dados do PCMSO: médico responsável, funções, exames
  • Planilha de periodicidade de exames por função
  • Exportação em Excel e PDF

Ponto de entrada: aba_pcmso()
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES
# ─────────────────────────────────────────────────────────────────────────────

_DOCS = ["PGRTR", "PCMSO", "LTCAT"]

_DOC_INFO = {
    "PGRTR": {
        "icone": "🌾",
        "nome_completo": "Programa de Gerenciamento de Riscos no Trabalho Rural",
        "base_legal": "NR-01 / Portaria SEPRT 6.730/2020",
        "vigencia_meses": 12,
        "descricao": "Identifica e avalia os riscos ocupacionais presentes nas atividades rurais.",
    },
    "PCMSO": {
        "icone": "🩺",
        "nome_completo": "Programa de Controle Médico e Saúde Ocupacional",
        "base_legal": "NR-07 / Portaria 3.214/78",
        "vigencia_meses": 12,
        "descricao": "Define exames médicos obrigatórios por função e controla a saúde dos trabalhadores.",
    },
    "LTCAT": {
        "icone": "🏭",
        "nome_completo": "Laudo Técnico das Condições Ambientais do Trabalho",
        "base_legal": "Art. 58 Lei 8.213/91 / IN INSS/DC 57/2001",
        "vigencia_meses": 12,
        "descricao": "Avalia exposição a agentes nocivos para fins de aposentadoria especial (INSS).",
    },
}

# Tipos de exame do PCMSO
_TIPOS_EXAME = ["AD", "PR", "RT", "MR", "DM"]
_TIPOS_EXAME_LABEL = {
    "AD": "Admissional",
    "PR": "Periódico",
    "RT": "Retorno ao Trabalho",
    "MR": "Mudança de Risco",
    "DM": "Demissional",
}

# Exames complementares padrão (extraídos do PCMSO Kitagawa)
_EXAMES_PADRAO = [
    "Exame Clínico",
    "Acuidade Visual",
    "Audiometria",
    "Espirometria",
    "Eletrocardiograma (ECG)",
    "Eletroencefalograma (EEG)",
    "Glicemia",
    "Hemograma",
    "Chagas RFC (Machado Guerreiro)",
]

# Riscos padrão para atividade rural
_RISCOS_PADRAO = [
    "Ruído contínuo ou intermitente",
    "Vibração de corpo inteiro (VCI — aren)",
    "Vibração de corpo inteiro (VCI — VDVR)",
    "Radiação não ionizante (soldagem)",
    "Radiação Ultravioleta",
    "Intempéries (sol / chuva)",
    "Hidrocarbonetos e compostos de carbono",
    "Mecânicos / acidentes em geral",
    "Animais Peçonhentos",
    "Acidentes de trânsito",
    "Esforço físico intenso",
    "Calor / exposição solar",
    "Agrotóxicos / produtos químicos",
    "Risco ergonômico",
]

# Funções/cargos padrão extraídos do PGRTR Irmãos Kitagawa (Colheita 2025/2026)
_FUNCOES_PADRAO_PGRTR: list[dict] = [
    {"funcao": "Tratorista Rural",                    "cbo": "641015", "qtd": 7},
    {"funcao": "Tratorista de Transbordo",            "cbo": "641015", "qtd": 1},
    {"funcao": "Operador de Colheitadeira",           "cbo": "641010", "qtd": 5},
    {"funcao": "Motorista de Caminhão Pipa",          "cbo": "782510", "qtd": 1},
    {"funcao": "Motorista de Comboio",                "cbo": "782510", "qtd": 1},
    {"funcao": "Motorista de Ônibus",                 "cbo": "7824",   "qtd": 1},
    {"funcao": "Mecânico de Manutenção de Máquinas Agrícolas", "cbo": "913115", "qtd": 1},
    {"funcao": "Mecânico II",                         "cbo": "913115", "qtd": 1},
]
_ENQUADRAMENTO_OPTS = [
    "Não ensejador de aposentadoria especial",
    "Ensejador — 15 anos (mineração subterrânea frente de produção)",
    "Ensejador — 20 anos (amianto)",
    "Ensejador — 20 anos (mineração subterrânea afastado da frente)",
    "Ensejador — 25 anos (demais agentes nocivos)",
]


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA / BANCO DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _criar_tabelas() -> None:
    """Cria as tabelas do módulo. Idempotente."""
    try:
        with get_connection() as conn:
            # Tabela principal: documentos (PGRTR, PCMSO, LTCAT)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sst_documentos (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo            TEXT NOT NULL,          -- PGRTR | PCMSO | LTCAT
                    ano_base        INTEGER,
                    data_inicio     TEXT,                   -- ISO: YYYY-MM-DD
                    data_fim        TEXT,                   -- ISO: YYYY-MM-DD
                    responsavel_nome TEXT,
                    responsavel_registro TEXT,              -- CRM / CREA
                    empresa         TEXT,
                    arquivo_nome    TEXT,
                    arquivo_bytes   BLOB,
                    arquivo_mime    TEXT,
                    tamanho_kb      REAL,
                    data_upload     TEXT DEFAULT (date('now')),
                    usuario_upload  TEXT,
                    observacoes     TEXT
                )
            """)

            # Tabela: dados do PCMSO — médico responsável
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pcmso_medico (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id          INTEGER REFERENCES sst_documentos(id) ON DELETE CASCADE,
                    nome_medico     TEXT,
                    crm             TEXT,
                    especialidade   TEXT DEFAULT 'Medicina do Trabalho',
                    telefone        TEXT,
                    email           TEXT,
                    vigencia_inicio TEXT,
                    vigencia_fim    TEXT
                )
            """)

            # Tabela: funções cobertas pelo PCMSO com exames por função
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pcmso_funcoes (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id          INTEGER REFERENCES sst_documentos(id) ON DELETE CASCADE,
                    funcao          TEXT NOT NULL,
                    setor           TEXT,
                    total_masc      INTEGER DEFAULT 0,
                    total_fem       INTEGER DEFAULT 0,
                    riscos          TEXT,           -- JSON list
                    exames          TEXT,           -- JSON list
                    frequencia_meses INTEGER DEFAULT 12,
                    tipos_exame     TEXT DEFAULT 'AD,PR,RT,MR,DM'
                )
            """)

    except Exception as e:
        logger.error("pcmso._criar_tabelas: %s", e)


try:
    _criar_tabelas()
except Exception as _e_init:
    logger.warning("pcmso: init tabelas: %s", _e_init)

# ── Migration: adiciona colunas novas em bancos já existentes ─────────────────
def _migrar_tabelas() -> None:
    """Adiciona colunas novas sem destruir dados existentes."""
    novas_colunas = [
        ("pcmso_funcoes", "cbo",                   "TEXT"),
        ("pcmso_funcoes", "aposentadoria_especial",
         "TEXT DEFAULT 'Não ensejador de aposentadoria especial'"),
    ]
    try:
        with get_connection() as conn:
            for tabela, coluna, tipo in novas_colunas:
                try:
                    conn.execute(
                        f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"
                    )
                    logger.info("pcmso: coluna '%s.%s' adicionada", tabela, coluna)
                except Exception:
                    pass  # coluna já existe — silencioso
    except Exception as e:
        logger.debug("pcmso._migrar_tabelas: %s", e)

try:
    _migrar_tabelas()
except Exception as _e_mig:
    logger.debug("pcmso: migração: %s", _e_mig)


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÕES DE BANCO
# ─────────────────────────────────────────────────────────────────────────────

def _listar_documentos(tipo: Optional[str] = None) -> list[dict]:
    """Lista documentos SST, opcionalmente filtrados por tipo."""
    try:
        with get_connection() as conn:
            sql = """
                SELECT id, tipo, ano_base, data_inicio, data_fim,
                       responsavel_nome, responsavel_registro,
                       arquivo_nome, tamanho_kb, data_upload, usuario_upload,
                       observacoes
                FROM sst_documentos
            """
            params: tuple = ()
            if tipo:
                sql += " WHERE tipo = ?"
                params = (tipo,)
            sql += " ORDER BY data_upload DESC"
            rows = conn.execute(sql, params).fetchall()
            cols = ["id", "tipo", "ano_base", "data_inicio", "data_fim",
                    "responsavel_nome", "responsavel_registro",
                    "arquivo_nome", "tamanho_kb", "data_upload", "usuario_upload",
                    "observacoes"]
            return [dict(zip(cols, r)) for r in rows]
    except Exception as e:
        logger.error("pcmso._listar_documentos: %s", e)
        return []


def _salvar_documento(
    tipo: str, ano_base: int, data_inicio: str, data_fim: str,
    responsavel_nome: str, responsavel_registro: str,
    arquivo_nome: str, arquivo_bytes: bytes, arquivo_mime: str,
    usuario: str, observacoes: str = "",
    empresa: str = "IRMÃOS KITAGAWA LTDA",
) -> Optional[int]:
    """Salva documento no banco. Retorna o id inserido."""
    try:
        tamanho_kb = round(len(arquivo_bytes) / 1024, 1)
        with get_connection() as conn:
            cur = conn.execute("""
                INSERT INTO sst_documentos
                    (tipo, ano_base, data_inicio, data_fim,
                     responsavel_nome, responsavel_registro,
                     empresa, arquivo_nome, arquivo_bytes, arquivo_mime, tamanho_kb,
                     data_upload, usuario_upload, observacoes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,date('now','localtime'),?,?)
            """, (tipo, ano_base, data_inicio, data_fim,
                  responsavel_nome, responsavel_registro,
                  empresa,
                  arquivo_nome, arquivo_bytes, arquivo_mime, tamanho_kb,
                  usuario, observacoes))
            doc_id = cur.lastrowid

            # Cópia na pasta de uploads em disco (se disponível)
            try:
                from utils.uploads_manager import salvar_arquivo_disco as _salvar_disco
                # BUG FIX: ordem correta é (tipo_doc, nome_arquivo, conteudo)
                _salvar_disco(
                    tipo_doc=tipo,
                    nome_arquivo=arquivo_nome,
                    conteudo=arquivo_bytes,
                )
            except Exception as _e:
                logger.debug("pcmso: cópia disco falhou: %s", _e)

            return doc_id
    except Exception as e:
        logger.error("pcmso._salvar_documento: %s", e)
        return None


def _get_bytes_documento(doc_id: int) -> Optional[bytes]:
    """Retorna os bytes do arquivo de um documento."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT arquivo_bytes FROM sst_documentos WHERE id=?", (doc_id,)
            ).fetchone()
            return row[0] if row else None
    except Exception as e:
        logger.error("pcmso._get_bytes_documento: %s", e)
        return None


def _remover_documento(doc_id: int) -> bool:
    """Remove documento e registros relacionados (deleção explícita em cascata)."""
    try:
        with get_connection() as conn:
            # Deleção explícita das tabelas filhas (não depende de PRAGMA foreign_keys=ON)
            conn.execute("DELETE FROM pcmso_medico  WHERE doc_id=?", (doc_id,))
            conn.execute("DELETE FROM pcmso_funcoes WHERE doc_id=?", (doc_id,))
            rows = conn.execute(
                "DELETE FROM sst_documentos WHERE id=?", (doc_id,)
            ).rowcount
        return rows > 0
    except Exception as e:
        logger.error("pcmso._remover_documento: %s", e)
        return False


def _salvar_medico(doc_id: int, nome: str, crm: str, tel: str, email: str,
                   vigencia_inicio: str, vigencia_fim: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("DELETE FROM pcmso_medico WHERE doc_id=?", (doc_id,))
            conn.execute("""
                INSERT INTO pcmso_medico
                    (doc_id, nome_medico, crm, telefone, email,
                     vigencia_inicio, vigencia_fim)
                VALUES (?,?,?,?,?,?,?)
            """, (doc_id, nome, crm, tel, email, vigencia_inicio, vigencia_fim))
        return True
    except Exception as e:
        logger.error("pcmso._salvar_medico: %s", e)
        return False


def _get_medico(doc_id: int) -> Optional[dict]:
    try:
        with get_connection() as conn:
            row = conn.execute(
                """SELECT nome_medico, crm, telefone, email,
                          vigencia_inicio, vigencia_fim
                   FROM pcmso_medico WHERE doc_id=?""",
                (doc_id,)
            ).fetchone()
            if row:
                return dict(zip(
                    ["nome_medico", "crm", "telefone", "email",
                     "vigencia_inicio", "vigencia_fim"], row
                ))
        return None
    except Exception as e:
        logger.error("pcmso._get_medico: %s", e)
        return None


def _salvar_funcoes(doc_id: int, funcoes: list[dict]) -> bool:
    try:
        import json
        with get_connection() as conn:
            conn.execute("DELETE FROM pcmso_funcoes WHERE doc_id=?", (doc_id,))
            for f in funcoes:
                conn.execute("""
                    INSERT INTO pcmso_funcoes
                        (doc_id, funcao, cbo, setor, total_masc, total_fem,
                         riscos, exames, frequencia_meses, tipos_exame,
                         aposentadoria_especial)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, (
                    doc_id, f.get("funcao", ""), f.get("cbo", ""),
                    f.get("setor", ""),
                    f.get("total_masc", 0), f.get("total_fem", 0),
                    json.dumps(f.get("riscos", []), ensure_ascii=False),
                    json.dumps(f.get("exames", []), ensure_ascii=False),
                    f.get("frequencia_meses", 12),
                    ",".join(f.get("tipos_exame", _TIPOS_EXAME)),
                    f.get("aposentadoria_especial",
                          "Não ensejador de aposentadoria especial"),
                ))
        return True
    except Exception as e:
        logger.error("pcmso._salvar_funcoes: %s", e)
        return False


def _listar_funcoes(doc_id: int) -> list[dict]:
    try:
        import json as _json
        with get_connection() as conn:
            rows = conn.execute("""
                SELECT id, funcao, cbo, setor, total_masc, total_fem,
                       riscos, exames, frequencia_meses, tipos_exame,
                       aposentadoria_especial
                FROM pcmso_funcoes WHERE doc_id=?
                ORDER BY funcao
            """, (doc_id,)).fetchall()
            result = []
            for r in rows:
                d = dict(zip(
                    ["id", "funcao", "cbo", "setor", "total_masc", "total_fem",
                     "riscos", "exames", "frequencia_meses", "tipos_exame",
                     "aposentadoria_especial"], r
                ))
                d["riscos"] = _json.loads(d["riscos"] or "[]")
                d["exames"] = _json.loads(d["exames"] or "[]")
                d["tipos_exame"] = [t for t in (d["tipos_exame"] or "").split(",") if t]
                result.append(d)
            return result
    except Exception as e:
        logger.error("pcmso._listar_funcoes: %s", e)
        return []


# ─────────────────────────────────────────────────────────────────────────────
# ALERTAS DE VIGÊNCIA
# ─────────────────────────────────────────────────────────────────────────────

def _calcular_status_vigencia(data_fim_iso: Optional[str]) -> tuple[str, int, str]:
    """
    Retorna (status, dias_restantes, cor).
    status: 'ok' | 'atencao' | 'critico' | 'vencido' | 'sem_data'
    """
    if not data_fim_iso:
        return "sem_data", 0, "#9e9e9e"
    try:
        fim = date.fromisoformat(data_fim_iso)
        hoje = date.today()
        dias = (fim - hoje).days
        if dias < 0:
            return "vencido", dias, "#c62828"
        elif dias <= 30:
            return "critico", dias, "#e53935"
        elif dias <= 90:
            return "atencao", dias, "#f57c00"
        else:
            return "ok", dias, "#2e7d32"
    except Exception:
        return "sem_data", 0, "#9e9e9e"


def _badge_vigencia(data_fim_iso: Optional[str]) -> str:
    status, dias, cor = _calcular_status_vigencia(data_fim_iso)
    labels = {
        "ok":       f"✅ Válido — {dias} dias",
        "atencao":  f"⚠️ Vence em {dias} dias",
        "critico":  f"🔴 Vence em {dias} dias",
        "vencido":  f"❌ Vencido há {abs(dias)} dias",
        "sem_data": "📅 Sem data de vigência",
    }
    return labels.get(status, "")


# ─────────────────────────────────────────────────────────────────────────────
# EXPORTAÇÃO EXCEL
# ─────────────────────────────────────────────────────────────────────────────

def _exportar_periodicidade_excel(funcoes: list[dict]) -> bytes:
    """Gera planilha Excel de periodicidade de exames por função."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        # Fallback: CSV simples
        rows = []
        for f in funcoes:
            for ex in f["exames"]:
                rows.append({
                    "Função": f["funcao"],
                    "Setor": f.get("setor", ""),
                    "Exame": ex,
                    "Frequência (meses)": f["frequencia_meses"],
                    "Masc.": f["total_masc"],
                    "Fem.": f["total_fem"],
                    "AD": "X" if "AD" in f["tipos_exame"] else "",
                    "PR": "X" if "PR" in f["tipos_exame"] else "",
                    "RT": "X" if "RT" in f["tipos_exame"] else "",
                    "MR": "X" if "MR" in f["tipos_exame"] else "",
                    "DM": "X" if "DM" in f["tipos_exame"] else "",
                })
        df = pd.DataFrame(rows)
        buf = io.BytesIO()
        df.to_csv(buf, index=False, encoding="utf-8-sig")
        return buf.getvalue()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Periodicidade de Exames"

    # Cabeçalho
    hdr_fill  = PatternFill("solid", fgColor="1565C0")
    hdr_font  = Font(bold=True, color="FFFFFF", size=10)
    aln_c     = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin      = Side(style="thin", color="CCCCCC")
    border    = Border(left=thin, right=thin, top=thin, bottom=thin)

    headers = ["Função", "CBO", "Setor", "Masc.", "Fem.", "Total",
               "Exame", "Freq. (meses)", "AD", "PR", "RT", "MR", "DM",
               "Aposentadoria Especial"]
    widths  = [22, 9, 14, 7, 7, 7, 28, 13, 5, 5, 5, 5, 5, 38]

    # Faixa de título com logo (linha 1) — cabeçalho vai para a linha 2
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    _tc = ws.cell(row=1, column=1, value="PERIODICIDADE DE EXAMES (PCMSO) — KITAGAWA")
    _tc.fill = hdr_fill
    _tc.font = Font(bold=True, color="FFFFFF", size=12)
    _tc.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26
    try:
        from utils.excel_helpers import inserir_logo as _ins_logo
    except ImportError:
        from excel_helpers import inserir_logo as _ins_logo
    _ins_logo(ws, "A1", size=22)

    for col, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(row=2, column=col, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = aln_c
        cell.border = border
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[2].height = 30

    # Dados
    alt_fill = PatternFill("solid", fgColor="E3F2FD")
    row_idx = 3
    for i, f in enumerate(funcoes):
        exames = f["exames"] or ["—"]
        fill = alt_fill if i % 2 == 0 else PatternFill()
        for ex in exames:
            valores = [
                f["funcao"], f.get("cbo", ""), f.get("setor", ""),
                f["total_masc"], f["total_fem"],
                f["total_masc"] + f["total_fem"],
                ex, f["frequencia_meses"],
                "X" if "AD" in f["tipos_exame"] else "",
                "X" if "PR" in f["tipos_exame"] else "",
                "X" if "RT" in f["tipos_exame"] else "",
                "X" if "MR" in f["tipos_exame"] else "",
                "X" if "DM" in f["tipos_exame"] else "",
                f.get("aposentadoria_especial", ""),
            ]
            for col, val in enumerate(valores, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.fill = fill
                cell.alignment = aln_c if col >= 3 else Alignment(vertical="center")
                cell.border = border
                cell.font = Font(size=9)
            row_idx += 1

    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:N{row_idx - 1}"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()



def aba_pcmso() -> None:
    """Facade — implementação em utils/pcmso_ui.py."""
    try:
        from utils.pcmso_ui import aba_pcmso as _fn
    except ImportError:
        from pcmso_ui import aba_pcmso as _fn
    _fn()
