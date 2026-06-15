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
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_btn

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
                VALUES (?,?,?,?,?,?,?,?,?,?,?,date('now'),?,?)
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

    for col, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = aln_c
        cell.border = border
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[1].height = 30

    # Dados
    alt_fill = PatternFill("solid", fgColor="E3F2FD")
    row_idx = 2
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

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:N{row_idx - 1}"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÕES DA INTERFACE
# ─────────────────────────────────────────────────────────────────────────────

def _secao_painel_vigencia() -> None:
    """Cards de status de vigência dos 3 documentos."""
    docs = _listar_documentos()
    # Pega o mais recente de cada tipo
    mais_recentes: dict[str, dict] = {}
    for d in docs:
        if d["tipo"] not in mais_recentes:
            mais_recentes[d["tipo"]] = d

    cols = st.columns(3)
    for i, tipo in enumerate(_DOCS):
        info = _DOC_INFO[tipo]
        doc = mais_recentes.get(tipo)
        with cols[i]:
            status, dias, cor = _calcular_status_vigencia(
                doc["data_fim"] if doc else None
            )
            st.markdown(
                f"""
                <div style="border:2px solid {cor};border-radius:10px;padding:14px 12px;
                            background:{'#fff8f8' if status in ('vencido','critico') else '#f8fff8'};
                            margin-bottom:6px;">
                  <div style="font-size:26px;text-align:center">{info['icone']}</div>
                  <div style="font-weight:700;font-size:14px;text-align:center">{tipo}</div>
                  <div style="font-size:11px;color:#666;text-align:center;margin-bottom:8px">
                      {info['nome_completo'][:38]}…</div>
                  <div style="text-align:center;font-size:12px;font-weight:600;color:{cor}">
                      {_badge_vigencia(doc['data_fim'] if doc else None)}
                  </div>
                  {'<div style="font-size:11px;text-align:center;color:#666;margin-top:4px">Vigência: '
                   + (doc['data_inicio'] or '—') + ' → ' + (doc['data_fim'] or '—') + '</div>'
                   if doc else '<div style="font-size:11px;text-align:center;color:#aaa">Nenhum documento cadastrado</div>'}
                </div>
                """,
                unsafe_allow_html=True,
            )


def _secao_upload(tipo: str) -> None:
    """Formulário de upload de um documento SST."""
    info = _DOC_INFO[tipo]
    st.markdown(f"#### {info['icone']} Novo documento — {tipo}")
    st.caption(f"**{info['nome_completo']}** · {info['base_legal']}")

    with st.form(key=f"form_upload_{tipo}", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            ano_base = st.number_input(
                "Ano base", min_value=2020, max_value=2035,
                value=date.today().year, step=1, key=f"ano_{tipo}"
            )
            data_inicio = st.date_input(
                "Início da vigência", value=date.today(), key=f"inicio_{tipo}"
            )
        with col2:
            data_fim = st.date_input(
                "Fim da vigência",
                value=date.today() + timedelta(days=365),
                key=f"fim_{tipo}"
            )
            resp_nome = st.text_input(
                "Responsável técnico (nome)",
                placeholder="Ex.: Dr. Denilson Barbosa de Paula" if tipo == "PCMSO"
                            else "Ex.: Eng. Bárbara R. Menezes",
                key=f"resp_nome_{tipo}"
            )

        resp_reg = st.text_input(
            "Registro profissional (CRM / CREA)",
            placeholder="Ex.: CRM 32861 MG" if tipo == "PCMSO" else "CREA 5069952796 SP",
            key=f"resp_reg_{tipo}"
        )
        obs = st.text_area("Observações", height=68, key=f"obs_{tipo}")

        arquivo = st.file_uploader(
            f"📎 Arquivo PDF do {tipo}",
            type=["pdf"],
            key=f"arq_{tipo}",
        )

        salvar = st.form_submit_button(f"💾 Salvar {tipo}", type="primary",
                                       use_container_width=True)

    if salvar:
        if not arquivo:
            st.error("Selecione um arquivo PDF antes de salvar.")
            return
        usuario = st.session_state.get("usuario_logado", "sistema")
        doc_id = _salvar_documento(
            tipo=tipo,
            ano_base=int(ano_base),
            data_inicio=data_inicio.isoformat(),
            data_fim=data_fim.isoformat(),
            responsavel_nome=resp_nome,
            responsavel_registro=resp_reg,
            arquivo_nome=arquivo.name,
            arquivo_bytes=arquivo.read(),
            arquivo_mime=arquivo.type or "application/pdf",
            usuario=usuario,
            observacoes=obs,
        )
        if doc_id:
            st.success(f"✅ {tipo} salvo com sucesso! (ID {doc_id})")
            st.rerun()
        else:
            st.error(f"❌ Não foi possível salvar o documento {tipo}. Verifique os logs do sistema.")


def _secao_lista_documentos(tipo: str) -> None:
    """Lista os documentos de um tipo com opções de download e remoção."""
    docs = _listar_documentos(tipo)
    if not docs:
        st.info(f"Nenhum documento {tipo} cadastrado ainda.")
        return

    for doc in docs:
        status, dias, cor = _calcular_status_vigencia(doc["data_fim"])
        with st.expander(
            f"{_badge_vigencia(doc['data_fim'])}  ·  Ano {doc['ano_base'] or '—'}  "
            f"·  {doc['arquivo_nome'] or 'sem arquivo'}  "
            f"·  {doc['tamanho_kb'] or 0:.0f} KB",
            expanded=(status in ("vencido", "critico")),
        ):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(f"**Vigência:** {doc['data_inicio']} → {doc['data_fim']}")
                st.markdown(f"**Responsável:** {doc['responsavel_nome'] or '—'} "
                            f"({doc['responsavel_registro'] or '—'})")
                st.markdown(f"**Upload:** {doc['data_upload']} por {doc['usuario_upload'] or '—'}")
                if doc["observacoes"]:
                    st.caption(f"📝 {doc['observacoes']}")
            with c2:
                # Download
                arq_bytes = _get_bytes_documento(doc["id"])
                if arq_bytes:
                    _dl_btn(
                        f"⬇️ Baixar {doc['arquivo_nome']}",
                        data=arq_bytes,
                        file_name=doc["arquivo_nome"],
                        mime="application/pdf",
                        use_container_width=True,
                    )
                # Botão médico (só PCMSO)
                if tipo == "PCMSO":
                    if st.button("🩺 Editar Médico", key=f"btn_med_{doc['id']}",
                                 use_container_width=True):
                        st.session_state[f"_editar_medico_{doc['id']}"] = True
                # Remoção
                if st.button("🗑️ Remover", key=f"rem_{doc['id']}",
                             use_container_width=True):
                    st.session_state[f"_confirmar_rem_{doc['id']}"] = True

            # Confirmação de remoção
            if st.session_state.get(f"_confirmar_rem_{doc['id']}"):
                st.warning("⚠️ Confirmar remoção? Esta ação não pode ser desfeita.")
                cc1, cc2 = st.columns(2)
                with cc1:
                    if st.button("✅ Confirmar", key=f"conf_rem_{doc['id']}",
                                 type="primary"):
                        _remover_documento(doc["id"])
                        st.session_state.pop(f"_confirmar_rem_{doc['id']}", None)
                        st.rerun()
                with cc2:
                    if st.button("❌ Cancelar", key=f"canc_rem_{doc['id']}"):
                        st.session_state.pop(f"_confirmar_rem_{doc['id']}", None)
                        st.rerun()

            # Edição de médico (PCMSO)
            if tipo == "PCMSO" and st.session_state.get(f"_editar_medico_{doc['id']}"):
                _form_medico(doc["id"])


def _form_medico(doc_id: int) -> None:
    """Formulário inline de cadastro do médico responsável pelo PCMSO."""
    med = _get_medico(doc_id) or {}
    st.markdown("---")
    st.markdown("##### 🩺 Médico Responsável pelo PCMSO")
    with st.form(key=f"form_medico_{doc_id}", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            nome = st.text_input("Nome", value=med.get("nome_medico", ""),
                                 placeholder="Dr. Denilson Barbosa de Paula")
            crm  = st.text_input("CRM", value=med.get("crm", ""),
                                 placeholder="32861 MG")
        with c2:
            tel  = st.text_input("Telefone", value=med.get("telefone", ""),
                                 placeholder="(34) 3413-1459")
            email = st.text_input("E-mail", value=med.get("email", ""))
        vi = st.text_input("Vigência início (YYYY-MM-DD)",
                           value=med.get("vigencia_inicio", ""))
        vf = st.text_input("Vigência fim (YYYY-MM-DD)",
                           value=med.get("vigencia_fim", ""))
        ok = st.form_submit_button("💾 Salvar Médico", type="primary")
    if ok:
        if _salvar_medico(doc_id, nome, crm, tel, email, vi, vf):
            st.success("✅ Médico salvo.")
            st.session_state.pop(f"_editar_medico_{doc_id}", None)
            st.rerun()
        else:
            st.error("❌ Não foi possível salvar o médico responsável. Verifique os logs do sistema.")


def _secao_funcoes_pcmso() -> None:
    """Gerencia as funções/cargos cobertos pelo PCMSO mais recente."""
    import json as _json

    docs_pcmso = _listar_documentos("PCMSO")
    if not docs_pcmso:
        st.info("Cadastre um documento PCMSO primeiro.")
        return

    doc_opts = {
        f"PCMSO {d['ano_base']} — {d['data_inicio']} → {d['data_fim']}": d["id"]
        for d in docs_pcmso
    }
    sel = st.selectbox("Selecionar PCMSO", list(doc_opts.keys()),
                       key="pcmso_sel_doc_func")
    doc_id = doc_opts[sel]

    # Médico responsável (readonly)
    med = _get_medico(doc_id)
    if med:
        st.info(
            f"🩺 **Médico:** {med['nome_medico']} · CRM {med['crm']} · "
            f"☎️ {med['telefone'] or '—'}"
        )

    funcoes = _listar_funcoes(doc_id)

    # Tabela de funções existentes
    if funcoes:
        st.markdown(f"**{len(funcoes)} função(ões) cadastrada(s):**")
        df_view = pd.DataFrame([{
            "Função":         f["funcao"],
            "CBO":            f.get("cbo", ""),
            "Setor":          f.get("setor", ""),
            "Masc.":          f["total_masc"],
            "Fem.":           f["total_fem"],
            "Total":          f["total_masc"] + f["total_fem"],
            "Exames":         len(f["exames"]),
            "Freq. (m)":      f["frequencia_meses"],
            "Apos. Especial": f.get("aposentadoria_especial", "")[:35],
        } for f in funcoes])
        st.dataframe(df_view, use_container_width=True, hide_index=True)

        # Exportação
        xls_bytes = _exportar_periodicidade_excel(funcoes)
        _dl_btn(
            "📥 Exportar Planilha de Periodicidade (.xlsx)",
            data=xls_bytes,
            file_name=f"periodicidade_exames_{date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    else:
        st.info("Nenhuma função cadastrada para este PCMSO ainda.")

    st.markdown("---")
    st.markdown("##### ➕ Adicionar / atualizar função")

    # Atalho: importar cargos do PGRTR vigente
    with st.expander("⚡ Importar cargos padrão do PGRTR Kitagawa"):
        st.caption(
            "Pré-carrega os 8 cargos identificados no PGRTR 2025/2026 "
            "(Tratoristas, Operadores, Motoristas, Mecânicos)."
        )
        if st.button("📋 Importar todos os cargos do PGRTR", use_container_width=True):
            cargos_importados = []
            for cargo in _FUNCOES_PADRAO_PGRTR:
                cargos_importados.append({
                    "funcao": cargo["funcao"],
                    "cbo": cargo["cbo"],
                    "setor": "Rural / Agricultura",
                    "total_masc": cargo["qtd"],
                    "total_fem": 0,
                    "riscos": [
                        "Ruído contínuo ou intermitente",
                        "Vibração de corpo inteiro (VCI — aren)",
                        "Radiação Ultravioleta",
                        "Intempéries (sol / chuva)",
                        "Mecânicos / acidentes em geral",
                        "Animais Peçonhentos",
                        "Risco ergonômico",
                    ],
                    "exames": _EXAMES_PADRAO,
                    "frequencia_meses": 12,
                    "tipos_exame": _TIPOS_EXAME,
                    "aposentadoria_especial": "Não ensejador de aposentadoria especial",
                })
            existentes = {f["funcao"] for f in funcoes}
            novos = [c for c in cargos_importados if c["funcao"] not in existentes]
            if novos:
                if _salvar_funcoes(doc_id, funcoes + novos):
                    st.success(f"✅ {len(novos)} cargo(s) importado(s) do PGRTR.")
                    st.rerun()
            else:
                st.info("Todos os cargos do PGRTR já estão cadastrados.")

    with st.form("form_funcao_pcmso", clear_on_submit=True):
        c1, c2, c3 = st.columns([3, 2, 2])
        with c1:
            funcao = st.text_input("Função / Cargo *",
                                   placeholder="Ex.: Tratorista")
            setor  = st.text_input("Setor / Ambiente",
                                   placeholder="Ex.: Ambiente Externo (Cana)")
        with c2:
            cbo = st.text_input("CBO",
                                placeholder="Ex.: 641015",
                                help="Código Brasileiro de Ocupações")
            total_masc = st.number_input("Qtd. Masc.", min_value=0, value=0, step=1)
        with c3:
            total_fem  = st.number_input("Qtd. Fem.",  min_value=0, value=0, step=1)

        exames_sel = st.multiselect(
            "Exames complementares obrigatórios",
            options=_EXAMES_PADRAO,
            default=_EXAMES_PADRAO,
        )
        riscos_sel = st.multiselect(
            "Riscos ocupacionais",
            options=_RISCOS_PADRAO,
            default=["Ruído contínuo ou intermitente",
                     "Mecânicos / acidentes em geral",
                     "Radiação Ultravioleta", "Intempéries (sol / chuva)"],
        )
        enquadramento = st.selectbox(
            "Enquadramento — Aposentadoria Especial (LTCAT / IN INSS 77/2015)",
            options=_ENQUADRAMENTO_OPTS,
            index=0,
            help="Resultado do LTCAT para esta função",
        )
        freq = st.selectbox("Frequência dos periódicos",
                            [6, 12, 24, 36], index=1,
                            format_func=lambda x: f"{x} meses")
        tipos = st.multiselect("Tipos de exame", _TIPOS_EXAME,
                               default=_TIPOS_EXAME,
                               format_func=lambda x: f"{x} — {_TIPOS_EXAME_LABEL[x]}")
        salvar_f = st.form_submit_button("💾 Salvar Função", type="primary",
                                         use_container_width=True)

    if salvar_f:
        if not funcao.strip():
            st.error("Informe o nome da função.")
            return
        nova = [{
            "funcao": funcao.strip(),
            "cbo": cbo.strip(),
            "setor": setor.strip(),
            "total_masc": int(total_masc),
            "total_fem": int(total_fem),
            "riscos": riscos_sel,
            "exames": exames_sel,
            "frequencia_meses": freq,
            "tipos_exame": tipos,
            "aposentadoria_especial": enquadramento,
        }]
        # Mescla com as existentes (substitui se mesmo nome)
        existentes = [f for f in funcoes if f["funcao"] != funcao.strip()]
        if _salvar_funcoes(doc_id, existentes + nova):
            st.success(f"✅ Função '{funcao}' salva.")
            st.rerun()
        else:
            st.error(f"❌ Não foi possível salvar a função '{funcao}'. Verifique os logs do sistema.")


def _secao_planilha_periodicidade() -> None:
    """Exibe e exporta a planilha de periodicidade de exames."""
    docs_pcmso = _listar_documentos("PCMSO")
    if not docs_pcmso:
        st.info("Cadastre um PCMSO com funções para gerar a planilha.")
        return

    doc_opts = {
        f"PCMSO {d['ano_base']} — {d['data_inicio']} → {d['data_fim']}": d["id"]
        for d in docs_pcmso
    }
    sel = st.selectbox("Selecionar PCMSO", list(doc_opts.keys()),
                       key="pcmso_sel_planilha")
    doc_id = doc_opts[sel]
    funcoes = _listar_funcoes(doc_id)

    if not funcoes:
        st.info("Nenhuma função cadastrada para este PCMSO.")
        return

    # Renderiza tabela estilo PCMSO
    st.markdown("### 📋 Planilha de Periodicidade dos Exames")

    for f in funcoes:
        total = f["total_masc"] + f["total_fem"]
        riscos_txt = ", ".join(f["riscos"]) if f["riscos"] else "—"
        exames = f["exames"] or ["—"]
        tipos  = f["tipos_exame"]

        st.markdown(
            f"<div style='background:#1565C0;color:#fff;padding:7px 12px;"
            f"border-radius:6px 6px 0 0;font-weight:700;font-size:13px'>"
            f"{f['funcao'].upper()}"
            f"{(' — ' + f['setor']) if f.get('setor') else ''}"
            f"</div>",
            unsafe_allow_html=True,
        )

        # Cabeçalho da mini-tabela
        cols_h = st.columns([1, 1, 1, 3, 6, 2, 1, 1, 1, 1, 1])
        for lbl, col in zip(
            ["Masc.", "Fem.", "Total", "Riscos", "Exame",
             "Freq.", "AD", "PR", "RT", "MR", "DM"],
            cols_h
        ):
            col.markdown(f"<small><b>{lbl}</b></small>", unsafe_allow_html=True)

        for i, ex in enumerate(exames):
            cols_r = st.columns([1, 1, 1, 3, 6, 2, 1, 1, 1, 1, 1])
            vals = [
                f["total_masc"] if i == 0 else "",
                f["total_fem"]  if i == 0 else "",
                total           if i == 0 else "",
                riscos_txt      if i == 0 else "",
                ex,
                f"{f['frequencia_meses']}m",
                "✓" if "AD" in tipos else "",
                "✓" if "PR" in tipos else "",
                "✓" if "RT" in tipos else "",
                "✓" if "MR" in tipos else "",
                "✓" if "DM" in tipos else "",
            ]
            for col, v in zip(cols_r, vals):
                col.markdown(f"<small>{v}</small>", unsafe_allow_html=True)

        st.markdown("<div style='margin-bottom:14px'></div>", unsafe_allow_html=True)

    # Legenda
    st.caption(
        "**AD** = Admissional · **PR** = Periódico · **RT** = Retorno ao Trabalho · "
        "**MR** = Mudança de Risco · **DM** = Demissional"
    )

    xls_bytes = _exportar_periodicidade_excel(funcoes)
    _dl_btn(
        "📥 Exportar Planilha (.xlsx)",
        data=xls_bytes,
        file_name=f"periodicidade_exames_{date.today()}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_pcmso() -> None:
    """Aba principal de gestão de PGRTR, PCMSO e LTCAT."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "PGRTR · PCMSO · LTCAT — Programas de SST",
        subtitulo=(
            "Gestão dos Programas Técnicos de Segurança e Saúde no Trabalho  ·  "
            "NR-07 · NR-09 · Art. 58 Lei 8.213/91"
        ),
        icone="🩺",
    )

    # ── Painel de vigência ──────────────────────────────────────────────────
    _secao_painel_vigencia()
    st.markdown("---")

    # ── Tabs principais ─────────────────────────────────────────────────────
    tab_docs, tab_pcmso, tab_planilha = st.tabs([
        "📁 Documentos",
        "🩺 Dados do PCMSO",
        "📋 Planilha de Periodicidade",
    ])

    # ── Tab 1: Documentos ───────────────────────────────────────────────────
    with tab_docs:
        for tipo in _DOCS:
            info = _DOC_INFO[tipo]
            st.markdown(
                f"### {info['icone']} {tipo} — {info['nome_completo']}"
            )
            st.caption(f"📋 {info['base_legal']}  ·  {info['descricao']}")

            sub_lista, sub_upload = st.tabs(
                [f"📂 Documentos cadastrados", f"➕ Novo {tipo}"]
            )
            with sub_lista:
                _secao_lista_documentos(tipo)
            with sub_upload:
                _secao_upload(tipo)

            st.markdown("---")

    # ── Tab 2: Dados PCMSO ──────────────────────────────────────────────────
    with tab_pcmso:
        st.markdown(
            "Registre as **funções cobertas pelo PCMSO**, os exames obrigatórios "
            "por cargo, os riscos ocupacionais identificados e o médico responsável."
        )
        _secao_funcoes_pcmso()

    # ── Tab 3: Planilha ─────────────────────────────────────────────────────
    with tab_planilha:
        _secao_planilha_periodicidade()
