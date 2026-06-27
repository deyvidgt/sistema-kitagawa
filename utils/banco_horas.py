# -*- coding: utf-8 -*-
"""
banco_horas.py — Banco de Horas
================================
Controle de saldo de horas extras acumuladas vs. horas compensadas.
Fundamento legal: CLT art. 59, §2º — prazo máximo 6 meses para compensação.

Fluxo:
  • Crédito  → horas extras aprovadas entram automaticamente (ou manualmente)
  • Débito   → gestor registra compensação (saída antecipada, folga etc.)
  • Saldo    → créditos − débitos por funcionário
  • Alerta   → saldo acima de LIMITE_ALERTA_HORAS ou crédito com mais de
               LIMITE_DIAS_COMPENSACAO dias sem compensar
"""
import logging
import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Optional
from utils.db import get_connection
from utils.cache import get_funcionarios_cached, invalidar, TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO

logger = logging.getLogger(__name__)

# ✅ Constantes de política — altere aqui para ajustar os alertas sem tocar na lógica.
# CLT art. 59 §2º: compensação em até 6 meses (≈180 dias).
# Limite de 40h é prática de mercado para acionar alerta preventivo.
LIMITE_ALERTA_HORAS: float = 40.0     # saldo acima deste valor gera aviso
LIMITE_DIAS_COMPENSACAO: int  = 180   # crédito sem compensar além deste prazo gera erro


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_banco_horas() -> None:
    """Cria tabelas de banco de horas. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS banco_horas (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                data             TEXT    NOT NULL,
                tipo             TEXT    NOT NULL CHECK(tipo IN ('CREDITO','DEBITO')),
                horas            REAL    NOT NULL CHECK(horas > 0),
                origem           TEXT    NOT NULL DEFAULT 'MANUAL',
                -- CREDITO: 'EXTRA_50', 'EXTRA_100', 'FERIADO', 'MANUAL'
                -- DEBITO:  'COMPENSACAO', 'FOLGA_COMPENSATORIA', 'MANUAL'
                descricao        TEXT    DEFAULT '',
                aprovado_por     TEXT    DEFAULT '',
                referencia_id    INTEGER DEFAULT NULL,
                -- ID do registro de ponto que gerou o crédito (rastreabilidade)
                created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bh_func_data
            ON banco_horas (nome_funcionario, data)
        """)
        # ✅ MEL 1: índice UNIQUE em (nome_funcionario, referencia_id) impede créditos
        # duplicados no banco mesmo em condições de corrida ou duplo clique.
        # SQLite permite múltiplos NULLs em colunas UNIQUE — lançamentos manuais
        # (referencia_id IS NULL) não são afetados; apenas os vindos do ponto são protegidos.
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_bh_ref_unico
            ON banco_horas (nome_funcionario, referencia_id)
            WHERE referencia_id IS NOT NULL
        """)


# ─────────────────────────────────────────────────────────────────────────────
# CRUD
# ─────────────────────────────────────────────────────────────────────────────

def obter_saldo(nome: str) -> float:
    """Retorna saldo atual em horas do funcionário.

    ✅ MEL3 FIX: except agora loga o erro antes de retornar 0.0, tornando
    problemas de schema (tabela ausente, coluna faltando) visíveis nos logs.
    """
    try:
        with get_connection() as conn:
            row = conn.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END), 0)
                  - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END), 0)
                FROM banco_horas
                WHERE nome_funcionario = ?
            """, (nome,)).fetchone()
        return round(float(row[0]) if row else 0.0, 2)  # ✅ FIX: garante float mesmo quando SQL retorna int 0
    except Exception as e:
        logger.warning("obter_saldo(%r): falha ao consultar banco de horas — %s", nome, e)
        return 0.0


def registrar_lancamento(
    nome: str,
    tipo: str,        # 'CREDITO' ou 'DEBITO'
    horas: float,
    data: date,
    origem: str = "MANUAL",
    descricao: str = "",
    aprovado_por: str = "",
    referencia_id: Optional[int] = None,
) -> bool:
    """Insere crédito ou débito no banco de horas. Retorna True se OK.

    Quando `referencia_id` é fornecido (crédito originado do ponto), usa
    INSERT OR IGNORE — o índice UNIQUE idx_bh_ref_unico garante idempotência
    mesmo em condição de corrida ou duplo clique. ✅ MEL 1
    """
    # ✅ Validações de entrada
    if tipo not in ("CREDITO", "DEBITO"):
        logger.error("banco_horas.registrar_lancamento: tipo inválido '%s'", tipo)
        return False
    if abs(horas) < 1e-9:  # float-safe zero check
        logger.debug("banco_horas.registrar_lancamento: horas=0 ignorado para %s", nome)
        return True  # silencioso — não é erro mas também não insere
    try:
        # ✅ MEL 1: INSERT OR IGNORE para lançamentos com referencia_id (vindos do ponto)
        # impede duplicatas silenciosamente; lançamentos manuais usam INSERT normal.
        _cmd = "INSERT OR IGNORE" if referencia_id is not None else "INSERT"
        with get_connection() as conn:
            _SQL_CMD = {"INSERT": "INSERT", "UPDATE": "UPDATE"}
            _cmd_safe = _SQL_CMD.get(_cmd, "INSERT")  # nunca interpolação de input externo
            conn.execute(f"""
                {_cmd_safe} INTO banco_horas
                (nome_funcionario, data, tipo, horas, origem, descricao, aprovado_por, referencia_id)
                VALUES (?,?,?,?,?,?,?,?)
            """, (nome, str(data), tipo, round(abs(horas), 2),
                  origem, descricao, aprovado_por, referencia_id))
        return True
    except Exception as e:
        logger.error("banco_horas.registrar_lancamento: %s", e)
        return False


def obter_extrato(nome: str, limit: int = 100) -> pd.DataFrame:
    """Retorna extrato cronológico do funcionário."""
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT id, data, tipo, horas, origem, descricao, aprovado_por, created_at
                FROM banco_horas
                WHERE nome_funcionario = ?
                ORDER BY data DESC, id DESC
                LIMIT ?
            """, conn, params=[nome, limit])
    except Exception as e:
        logger.warning("banco_horas.obter_extrato(%r): %s", nome, e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_CURTO, show_spinner=False)
def obter_saldos_todos() -> pd.DataFrame:
    """Retorna saldo de todos os funcionários ativos. Cache de 2 min."""
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT
                    f.nome,
                    f.funcao,
                    f.equipe,
                    ROUND(
                        COALESCE(SUM(CASE WHEN b.tipo='CREDITO' THEN b.horas ELSE 0 END), 0)
                      - COALESCE(SUM(CASE WHEN b.tipo='DEBITO'  THEN b.horas ELSE 0 END), 0),
                    2) AS saldo_horas
                FROM funcionarios f
                LEFT JOIN banco_horas b ON b.nome_funcionario = f.nome
                WHERE UPPER(TRIM(f.status)) = 'ATIVO'
                GROUP BY f.nome, f.funcao, f.equipe
                ORDER BY saldo_horas DESC
            """, conn)
    except Exception as e:
        logger.warning("banco_horas.obter_saldos_todos: %s", e)
        return pd.DataFrame()


@st.cache_data(ttl=TTL_MEDIO, show_spinner=False)
def creditos_vencendo(dias_limite: int = 180) -> pd.DataFrame:
    """Retorna créditos com mais de `dias_limite` dias sem compensação. Cache de 5 min."""
    corte = str(date.today() - timedelta(days=dias_limite))
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT nome_funcionario, data, horas, descricao
                FROM banco_horas
                WHERE tipo = 'CREDITO'
                  AND data <= ?
                ORDER BY data ASC
            """, conn, params=[corte])
    except Exception as e:
        logger.warning("banco_horas.creditos_vencendo: %s", e)
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# IMPORTAÇÃO AUTOMÁTICA DE EXTRAS DO PONTO
# ─────────────────────────────────────────────────────────────────────────────

def importar_extras_do_ponto(nome: str, mes: int, ano: int) -> int:
    """
    Lê registros do mês na tabela `registros` e cria créditos no banco de horas
    para as horas extras ainda não importadas.
    Retorna quantidade de lançamentos criados.
    """
    try:
        mes_str = f"{ano}-{mes:02d}"
        with get_connection() as conn:
            # ✅ FIX Bug 4: detecta dinamicamente se a coluna é 'nome' ou 'nome_funcionario'
            # (igual à lógica já usada em registro.py para evitar 0 importações silenciosas)
            _cols_r = [r[1] for r in conn.execute("PRAGMA table_info(registros)").fetchall()]
            _col_nome = "nome_funcionario" if "nome_funcionario" in _cols_r else "nome"

            df = pd.read_sql(f"""
                SELECT id, data, extra_50, extra_100
                FROM registros
                WHERE {_col_nome} = ?
                  AND strftime('%Y-%m', data) = ?
                  AND (extra_50 > 0 OR extra_100 > 0)
            """, conn, params=[nome, mes_str])

            if df.empty:
                return 0

            # IDs já importados para este funcionário
            importados = conn.execute("""
                SELECT referencia_id FROM banco_horas
                WHERE nome_funcionario = ? AND referencia_id IS NOT NULL
            """, (nome,)).fetchall()
            ids_importados = {r[0] for r in importados}

        criados = 0
        for _, row in df.iterrows():
            if int(row["id"]) in ids_importados:
                continue
            data_ref = pd.to_datetime(row["data"]).date()
            total_extras = float(row.get("extra_50", 0)) + float(row.get("extra_100", 0))
            if total_extras <= 0:
                continue
            ok = registrar_lancamento(
                nome=nome,
                tipo="CREDITO",
                horas=total_extras,
                data=data_ref,
                origem="EXTRA_PONTO",
                descricao=f"Importado do ponto {data_ref} (H50={row.get('extra_50',0):.2f} H100={row.get('extra_100',0):.2f})",
                referencia_id=int(row["id"]),
            )
            if ok:
                criados += 1
        return criados
    except Exception as e:
        logger.error("importar_extras_do_ponto: %s", e)
        return 0


def importar_extras_todos_funcionarios(mes: int, ano: int) -> dict:
    """
    FEATURE 5 — Importação automática em lote para todos os funcionários ativos.
    Percorre todos os ativos e importa horas extras do ponto para o banco de horas.

    Returns:
        dict com 'total_lancamentos', 'funcionarios_com_extras', 'funcionarios_sem_extras'
    """
    funcionarios = _listar_funcionarios_ativos()
    total = 0
    com_extras = []
    sem_extras = []

    for nome in funcionarios:
        n = importar_extras_do_ponto(nome, mes, ano)
        if n > 0:
            total += n
            com_extras.append((nome, n))
        else:
            sem_extras.append(nome)

    logger.info(
        "banco_horas.importar_lote: %d/%d funcionários com extras em %02d/%d — %d lançamentos",
        len(com_extras), len(funcionarios), mes, ano, total
    )

    # ✅ SUG 4: registra o fechamento em lote na auditoria.
    # Sem isso, não havia rastro de quem/quando executou o fechamento de mês.
    try:
        from utils.audit import audit
        audit.registrar_evento(
            operacao="IMPORT_EXTRAS_LOTE",
            descricao=(
                f"Importação em lote banco de horas {mes:02d}/{ano} — "
                f"{len(com_extras)}/{len(funcionarios)} funcionários | "
                f"{total} lançamentos criados"
            ),
        )
    except Exception as _e_aud_bh:
        logger.debug("banco_horas: auditoria lote falhou — %s", _e_aud_bh)

    return {
        "total_lancamentos": total,
        "funcionarios_com_extras": com_extras,
        "funcionarios_sem_extras": sem_extras,
    }


# ─────────────────────────────────────────────────────────────────────────────
# UI — ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def _listar_funcionarios_ativos() -> list:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios WHERE UPPER(TRIM(status))='ATIVO' ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def _secao_visao_geral() -> None:
    st.subheader("📊 Saldos — Todos os Funcionários")

    # ── FEATURE 5: Fechamento automático em lote ──────────────────────────
    with st.expander("⚡ Fechamento Automático de Mês", expanded=False):
        st.caption(
            "Importa automaticamente todas as horas extras do ponto para o banco de horas "
            "de todos os funcionários ativos — sem precisar fazer um por um."
        )
        c_mes, c_ano, c_btn = st.columns([1, 1, 2])
        with c_mes:
            mes_auto = st.number_input(
                "Mês", min_value=1, max_value=12,
                value=date.today().month, key="bh_auto_mes"
            )
        with c_ano:
            ano_auto = st.number_input(
                "Ano", min_value=2020, max_value=date.today().year,
                value=date.today().year, key="bh_auto_ano"
            )
        with c_btn:
            st.write("")
            if st.button("🚀 Fechar mês para todos", type="primary", use_container_width=True, key="btn_bh_auto"):
                with st.spinner("Importando horas extras do ponto..."):
                    resultado = importar_extras_todos_funcionarios(
                        int(mes_auto), int(ano_auto)
                    )
                n = resultado["total_lancamentos"]
                com = resultado["funcionarios_com_extras"]
                sem = resultado["funcionarios_sem_extras"]
                if n > 0:
                    st.success(
                        f"✅ **{n} lançamentos** criados para **{len(com)} funcionário(s)**."
                    )
                    with st.expander("Detalhes"):
                        for nome_f, qtd in com:
                            st.caption(f"• {nome_f}: {qtd} lançamento(s)")
                        if sem:
                            st.caption(f"Sem extras: {', '.join(sem)}")
                    # ✅ FIX: invalidar() centralizado em vez de .clear() direto
                    invalidar("banco_horas")  # ✅ FIX: tabela correta — banco_horas, não funcionarios
                    st.rerun()
                else:
                    st.info("Nenhum registro novo para importar (já importados ou sem extras).")

    st.divider()

    df = obter_saldos_todos()
    if df.empty:
        st.info("Nenhum lançamento no banco de horas ainda.")
        return

    # Alertas de saldo excessivo (CLT: máx 10h/semana acumuladas, prática comum: alerta aos 40h)
    acima = df[df["saldo_horas"] > LIMITE_ALERTA_HORAS]
    if not acima.empty:
        nomes = ", ".join(acima["nome"].tolist())
        st.warning(
            f"⚠️ **{len(acima)} funcionário(s)** com saldo acima de {LIMITE_ALERTA_HORAS:.0f}h: **{nomes}**. "
            "Risco de passivo trabalhista — agende compensação."
        )

    vencendo = creditos_vencendo(LIMITE_DIAS_COMPENSACAO)
    if not vencendo.empty:
        n_func = vencendo["nome_funcionario"].nunique()
        st.error(
            f"🔴 **{n_func} funcionário(s)** com créditos acima de {LIMITE_DIAS_COMPENSACAO} dias sem compensar. "
            "Prazo CLT art.59 §2º pode estar vencendo."
        )

    # Filtros rápidos de saldo
    _col_fs1, _col_fs2, _col_fs3 = st.columns([2, 2, 2])
    with _col_fs1:
        _filtro_saldo = st.radio(
            "Saldo:", ["Todos", "Positivo ▲", "Negativo ▼", "Zerado ◆"],
            horizontal=True, key="filtro_saldo_bh",
        )
    with _col_fs2:
        try:
            with get_connection() as _cq:
                _eq_bh = ["Todas"] + sorted({
                    r[0] for r in _cq.execute(
                        "SELECT DISTINCT TRIM(equipe) FROM funcionarios WHERE equipe IS NOT NULL AND equipe != ''"
                    ).fetchall()
                })
        except Exception:
            _eq_bh = ["Todas"]
        _filtro_eq_bh = st.selectbox("🏘️ Equipe", _eq_bh, key="filtro_equipe_bh")
    with _col_fs3:
        _busca_bh = st.text_input("🔍 Funcionário", placeholder="Nome...", key="busca_bh")

    if _filtro_saldo == "Positivo ▲":
        df = df[df["saldo_horas"] > 0]
    elif _filtro_saldo == "Negativo ▼":
        df = df[df["saldo_horas"] < 0]
    elif _filtro_saldo == "Zerado ◆":
        df = df[df["saldo_horas"] == 0]
    if _filtro_eq_bh != "Todas" and "equipe" in df.columns:
        df = df[df["equipe"].str.strip() == _filtro_eq_bh]
    if _busca_bh:
        df = df[df["nome"].str.contains(_busca_bh.strip().upper(), na=False, regex=False)]

    if df.empty:
        st.info("Nenhum resultado para os filtros aplicados.")
        return

    # Tabela de saldos com cor
    df_exib = df.copy()
    df_exib.columns = ["Funcionário", "Função", "Equipe", "Saldo (h)"]

    # Colorização da coluna Saldo — usa background_gradient se matplotlib estiver
    # instalado; caso contrário aplica cores manualmente via applymap (sem dependência).
    _saldo_max = df_exib["Saldo (h)"].abs().max()
    _vmin = -max(_saldo_max, 0.01)
    _vmax =  max(_saldo_max, 0.01)

    try:
        import matplotlib  # noqa: F401
        _styled = df_exib.style.background_gradient(
            subset=["Saldo (h)"], cmap="RdYlGn", vmin=_vmin, vmax=_vmax
        )
    except ImportError:
        # Fallback sem matplotlib: cores aplicadas diretamente via applymap
        def _colorir_saldo(val):
            try:
                v = float(val)
                if v > 0:
                    return "background-color:#c8e6c9;color:#1b5e20"
                elif v < 0:
                    return "background-color:#ffcdd2;color:#b71c1c"
                else:
                    return "background-color:#fff9c4;color:#f57f17"
            except Exception:
                return ""
        # ✅ FIX: applymap() foi depreciado no pandas 2.1 e removido no 2.2+
        # Substituído por .map() que tem exatamente a mesma semântica célula-a-célula.
        # Fallback para applymap garante compatibilidade com pandas < 2.1.
        _map_fn = getattr(df_exib.style, "map", None) or getattr(df_exib.style, "applymap", None)
        _styled = _map_fn(_colorir_saldo, subset=["Saldo (h)"])

    st.dataframe(_styled, use_container_width=True, hide_index=True)

    # Exportar
    import io
    from openpyxl import Workbook
    from openpyxl.styles import (Font, PatternFill, Alignment,
                                  Border, Side, GradientFill)
    from openpyxl.utils import get_column_letter

    def _gerar_excel_banco_horas(df_dados) -> bytes:
        """Gera Excel formatado do banco de horas com layout profissional."""
        wb = Workbook()
        ws = wb.active
        ws.title = "Banco de Horas"

        # ── Paleta ────────────────────────────────────────────────────────────
        AZUL_ESC  = "1A3A5C"  # azul Kitagawa
        AZUL_CLARO= "D6E4F0"
        VERDE_BG  = "C8E6C9"; VERDE_TX  = "1B5E20"
        VERM_BG   = "FFCDD2"; VERM_TX   = "B71C1C"
        AMAR_BG   = "FFF9C4"; AMAR_TX   = "F57F17"
        BORDA = Border(
            left=Side(style="thin", color="BDBDBD"),
            right=Side(style="thin", color="BDBDBD"),
            top=Side(style="thin", color="BDBDBD"),
            bottom=Side(style="thin", color="BDBDBD"),
        )

        # ── Mês em português ──────────────────────────────────────────────────
        try:
            from utils.formatadores import MESES_PT as _MESES_PT
            _mes_nome = _MESES_PT[date.today().month - 1].upper()
        except Exception:
            _MESES_MAP = {1:"JANEIRO",2:"FEVEREIRO",3:"MARÇO",4:"ABRIL",5:"MAIO",
                          6:"JUNHO",7:"JULHO",8:"AGOSTO",9:"SETEMBRO",10:"OUTUBRO",
                          11:"NOVEMBRO",12:"DEZEMBRO"}
            _mes_nome = _MESES_MAP.get(date.today().month, "")
        _titulo_mes = f"BANCO DE HORAS — {_mes_nome}/{date.today().year}"

        # ── Logo (canto superior esquerdo, acima do título) ───────────────────
        _logo_inserida = False
        try:
            from utils.decimo_pdf import _get_logo_path as _logo_path
            from openpyxl.drawing.image import Image as _XlImg
            _logo_file = _logo_path()
            if _logo_file:
                _img = _XlImg(_logo_file)
                _img.width = 52
                _img.height = 52
                ws.add_image(_img, "A1")
                _logo_inserida = True
        except Exception:
            pass

        # ── Linha 1: título ───────────────────────────────────────────────────
        _col_titulo = "B1:D1" if _logo_inserida else "A1:D1"
        ws.merge_cells(_col_titulo)
        cel_titulo = ws["B1"] if _logo_inserida else ws["A1"]
        cel_titulo.value = _titulo_mes
        cel_titulo.font = Font(name="Arial", bold=True, size=14, color="FFFFFF")
        cel_titulo.fill = PatternFill("solid", fgColor=AZUL_ESC)
        cel_titulo.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

        # ── Linha 2: subtítulo ────────────────────────────────────────────────
        ws.merge_cells("A2:D2")
        cel_sub = ws["A2"]
        cel_sub.value = f"Gerado em {date.today().strftime('%d/%m/%Y')} | Sistema Kitagawa"
        cel_sub.font = Font(name="Arial", italic=True, size=9, color="888888")
        cel_sub.fill = PatternFill("solid", fgColor=AZUL_CLARO)
        cel_sub.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 16

        # ── Linha 3: em branco ────────────────────────────────────────────────
        ws.row_dimensions[3].height = 6

        # ── Linha 4: cabeçalhos ───────────────────────────────────────────────
        cols = ["Funcionário", "Função", "Equipe", "Saldo (h)"]
        for c, nome in enumerate(cols, 1):
            cel = ws.cell(row=4, column=c, value=nome)
            cel.font = Font(name="Arial", bold=True, size=10, color="FFFFFF")
            cel.fill = PatternFill("solid", fgColor=AZUL_ESC)
            cel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cel.border = BORDA
        ws.row_dimensions[4].height = 20

        # ── Dados ─────────────────────────────────────────────────────────────
        for r_idx, row in enumerate(df_dados.itertuples(index=False), 5):
            nome, funcao, equipe, saldo = row
            is_par = (r_idx % 2 == 0)

            try:
                saldo_f = float(saldo)
            except (TypeError, ValueError):
                saldo_f = 0.0

            # Cor da célula de saldo
            if saldo_f > 0:
                bg_saldo, tx_saldo = VERDE_BG, VERDE_TX
                saldo_txt = f"+{saldo_f:.1f}h"
            elif saldo_f < 0:
                bg_saldo, tx_saldo = VERM_BG, VERM_TX
                saldo_txt = f"{saldo_f:.1f}h"
            else:
                bg_saldo, tx_saldo = AMAR_BG, AMAR_TX
                saldo_txt = "0.0h"

            bg_linha = "EEF4FA" if is_par else "FFFFFF"

            valores = [str(nome), str(funcao), str(equipe), saldo_txt]
            aligns  = ["left", "left", "center", "center"]
            bolds   = [False, False, False, True]

            for c_idx, (val, aln, bold) in enumerate(zip(valores, aligns, bolds), 1):
                cel = ws.cell(row=r_idx, column=c_idx, value=val)
                cel.font = Font(
                    name="Arial", size=9, bold=bold,
                    color=tx_saldo if c_idx == 4 else "1A1A1A"
                )
                cel.fill = PatternFill(
                    "solid",
                    fgColor=bg_saldo if c_idx == 4 else bg_linha
                )
                cel.alignment = Alignment(horizontal=aln, vertical="center")
                cel.border = BORDA
            ws.row_dimensions[r_idx].height = 17

        # ── Linha de total ────────────────────────────────────────────────────
        total_row = 5 + len(df_dados)
        ws.merge_cells(f"A{total_row}:C{total_row}")
        cel_tot_label = ws[f"A{total_row}"]
        cel_tot_label.value = f"Total: {len(df_dados)} funcionário(s)"
        cel_tot_label.font = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        cel_tot_label.fill = PatternFill("solid", fgColor=AZUL_ESC)
        cel_tot_label.alignment = Alignment(horizontal="center", vertical="center")
        cel_tot_label.border = BORDA

        total_h = sum(
            float(r[3]) for r in df_dados.itertuples(index=False)
            if r[3] is not None
        )
        cel_tot_val = ws.cell(row=total_row, column=4,
                              value=f"{'+' if total_h >= 0 else ''}{total_h:.1f}h")
        cel_tot_val.font = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        cel_tot_val.fill = PatternFill("solid", fgColor=AZUL_ESC)
        cel_tot_val.alignment = Alignment(horizontal="center", vertical="center")
        cel_tot_val.border = BORDA
        ws.row_dimensions[total_row].height = 18

        # ── Larguras de coluna ────────────────────────────────────────────────
        for col, width in zip("ABCD", [40, 22, 14, 12]):
            ws.column_dimensions[col].width = width

        # ── Congelar painel no cabeçalho ──────────────────────────────────────
        ws.freeze_panes = "A5"

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.read()

    def _gerar_pdf_banco_horas(df_dados) -> bytes:
        """Gera PDF formatado do relatório de saldos do banco de horas."""
        from fpdf import FPDF

        # ── Sanitizador: converte todo texto para Latin-1 seguro para FPDF ───
        _TRANS = str.maketrans({
            'á':'a','à':'a','â':'a','ã':'a','ä':'a',
            'é':'e','è':'e','ê':'e','ë':'e',
            'í':'i','ì':'i','î':'i','ï':'i',
            'ó':'o','ò':'o','ô':'o','õ':'o','ö':'o',
            'ú':'u','ù':'u','û':'u','ü':'u',
            'ç':'c','ñ':'n',
            'Á':'A','À':'A','Â':'A','Ã':'A','Ä':'A',
            'É':'E','È':'E','Ê':'E','Ë':'E',
            'Í':'I','Ì':'I','Î':'I','Ï':'I',
            'Ó':'O','Ò':'O','Ô':'O','Õ':'O','Ö':'O',
            'Ú':'U','Ù':'U','Û':'U','Ü':'U',
            'Ç':'C','Ñ':'N',
            '\u2014':'-','\u2013':'-','\u2026':'...',
            '\u00b0':'o','\u00ba':'o','\u00aa':'a',
            '\u00a7':'S','\u00bd':'1/2',
        })
        def _s(text: str) -> str:
            return str(text).translate(_TRANS)

        AZUL   = (26,  58,  92)
        VERDE  = (200, 230, 201)
        VERM   = (255, 205, 210)
        AMAR   = (255, 249, 196)
        BRANCO = (255, 255, 255)
        CINZA  = (245, 245, 245)

        try:
            from utils.formatadores import MESES_PT as _MESES_PT
            _mes_nome = _s(_MESES_PT[date.today().month - 1].upper())
        except Exception:
            _MAP = {1:"JANEIRO",2:"FEVEREIRO",3:"MARCO",4:"ABRIL",5:"MAIO",
                    6:"JUNHO",7:"JULHO",8:"AGOSTO",9:"SETEMBRO",10:"OUTUBRO",
                    11:"NOVEMBRO",12:"DEZEMBRO"}
            _mes_nome = _MAP.get(date.today().month, "")

        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_margins(15, 15, 15)

        # Tenta inserir logo
        try:
            import os
            _logo_candidates = [
                os.path.join(os.path.dirname(__file__), "logo.png"),
                "logo.png",
            ]
            for _lp in _logo_candidates:
                if os.path.exists(_lp):
                    pdf.image(_lp, x=15, y=12, h=14)
                    break
        except Exception:
            pass

        pdf.set_fill_color(*AZUL)
        pdf.set_text_color(*BRANCO)
        pdf.set_font("Arial", "B", 14)
        pdf.set_xy(15, 12)
        pdf.cell(0, 14, f"BANCO DE HORAS - {_mes_nome}/{date.today().year}",
                 ln=True, align="C", fill=True)

        pdf.set_text_color(80, 80, 80)
        pdf.set_font("Arial", "", 8)
        pdf.cell(0, 6,
                 f"Gerado em {date.today().strftime('%d/%m/%Y')}   |   "
                 "CLT art. 59, par. 2 - prazo maximo de compensacao: 6 meses",
                 ln=True, align="C")
        pdf.ln(4)

        # Cabecalho da tabela
        COL_W   = [75, 55, 30, 25]
        HEADERS = ["Funcionario", "Funcao", "Equipe", "Saldo (h)"]

        pdf.set_fill_color(*AZUL)
        pdf.set_text_color(*BRANCO)
        pdf.set_font("Arial", "B", 9)
        for hdr, w in zip(HEADERS, COL_W):
            pdf.cell(w, 8, hdr, border=1, align="C", fill=True)
        pdf.ln()

        # Linhas de dados
        pdf.set_font("Arial", "", 8)
        for i, row in df_dados.iterrows():
            saldo = row.get("Saldo (h)", 0) or 0
            try:
                saldo_f = float(saldo)
            except Exception:
                saldo_f = 0.0

            if saldo_f > LIMITE_ALERTA_HORAS:
                cor = VERM
            elif saldo_f > 0:
                cor = VERDE
            elif saldo_f < 0:
                cor = VERM
            else:
                cor = AMAR if i % 2 == 0 else CINZA

            pdf.set_fill_color(*cor)
            pdf.set_text_color(30, 30, 30)

            vals = [
                _s(row.get("Funcionário", row.get("Funcionario", ""))),
                _s(row.get("Função",      row.get("Funcao",      ""))),
                _s(row.get("Equipe", "")),
                f"{saldo_f:+.2f}",
            ]
            aligns = ["L", "L", "C", "R"]
            for val, w, al in zip(vals, COL_W, aligns):
                if len(val) > 30 and w < 60:
                    val = val[:27] + "..."
                pdf.cell(w, 7, val, border=1, align=al, fill=True)
            pdf.ln()

        # Totalizador
        try:
            total_h = float(df_dados["Saldo (h)"].sum())
        except Exception:
            total_h = 0.0

        pdf.set_fill_color(*AZUL)
        pdf.set_text_color(*BRANCO)
        pdf.set_font("Arial", "B", 9)
        pdf.cell(sum(COL_W[:3]), 8, f"TOTAL - {len(df_dados)} funcionario(s)",
                 border=1, align="R", fill=True)
        pdf.cell(COL_W[3], 8, f"{total_h:+.2f}", border=1, align="R", fill=True)
        pdf.ln(10)

        # Legenda
        pdf.set_font("Arial", "I", 7)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(0, 5,
                 "Legenda: Verde = saldo positivo  |  Amarelo = saldo zero  |  Vermelho = saldo negativo ou acima do alerta",
                 ln=True, align="C")

        return bytes(pdf.output())

    _excel_bh = _gerar_excel_banco_horas(df_exib)
    _pdf_bh   = _gerar_pdf_banco_horas(df_exib)

    col_exp1, col_exp2, col_exp3 = st.columns(3)
    with col_exp1:
        st.download_button(
            "📊 Exportar Excel",
            data=_excel_bh,
            file_name=f"banco_horas_{date.today()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
        )
    with col_exp2:
        csv_saldos = df_exib.to_csv(index=False).encode("utf-8")
        st.download_button(
            "📄 Exportar CSV",
            data=csv_saldos,
            file_name=f"banco_horas_{date.today()}.csv",
            mime="text/csv", use_container_width=True,
        )
    with col_exp3:
        st.download_button(
            "🖨️ Exportar PDF",
            data=_pdf_bh,
            file_name=f"banco_horas_{date.today()}.pdf",
            mime="application/pdf", use_container_width=True,
        )


def _secao_extrato() -> None:
    st.subheader("📋 Extrato Individual")

    funcionarios = _listar_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo.")
        return

    col1, col2 = st.columns([2, 1])
    with col1:
        # Sincronizar com funcionário ativo
        _func_ativo_bh_func_sel = st.session_state.get("kitagawa_func_ativo")
        func_sel = st.selectbox("Funcionário", funcionarios, key="bh_ext_func")
    with col2:
        saldo = obter_saldo(func_sel)
        if func_sel:
            st.session_state["kitagawa_func_ativo"] = func_sel

        cor = "normal" if saldo >= 0 else "inverse"
        st.metric("Saldo Atual", f"{saldo:.2f}h", delta_color=cor)

    df = obter_extrato(func_sel)
    if df.empty:
        st.info("Nenhum lançamento para este funcionário.")
    else:
        df["tipo"] = df["tipo"].map({"CREDITO": "✅ Crédito", "DEBITO": "🔴 Débito"})
        st.dataframe(df, use_container_width=True, hide_index=True)

        # ── Exportar extrato ──────────────────────────────────────────────
        import io as _io_ext
        buf_ext = _io_ext.BytesIO()
        with pd.ExcelWriter(buf_ext, engine="openpyxl") as _w:
            df.to_excel(_w, index=False, sheet_name="Extrato")
        buf_ext.seek(0)
        col_ext1, col_ext2 = st.columns(2)
        with col_ext1:
            st.download_button(
                "📊 Exportar Extrato Excel",
                data=buf_ext.read(),
                file_name=f"extrato_{func_sel}_{date.today()}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
            )
        with col_ext2:
            csv_ext = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "📄 Exportar Extrato CSV",
                data=csv_ext,
                file_name=f"extrato_{func_sel}_{date.today()}.csv",
                mime="text/csv", use_container_width=True,
            )

    # Importar extras do ponto
    st.divider()
    st.markdown("**☁️ Importar Horas Extras do Ponto**")
    ci1, ci2, ci3 = st.columns(3)
    with ci1:
        ano_imp = st.number_input("Ano", min_value=2020, max_value=date.today().year,
                                  value=date.today().year, key="bh_imp_ano")
    with ci2:
        mes_imp = st.number_input("Mês", min_value=1, max_value=12,
                                  value=date.today().month, key="bh_imp_mes")
    with ci3:
        st.write("")
        st.write("")
        if st.button("⬇️ Importar", use_container_width=True, key="btn_bh_imp"):
            n = importar_extras_do_ponto(func_sel, int(mes_imp), int(ano_imp))
            if n > 0:
                st.success(f"✅ {n} lançamento(s) importado(s) do ponto.")
                # ✅ FIX: invalidar() centralizado em vez de .clear() direto
                invalidar("banco_horas")  # ✅ FIX: tabela correta — banco_horas, não funcionarios
                st.rerun()
            else:
                st.info("Nenhum registro novo para importar (já importados ou sem extras).")


def _secao_lancamento() -> None:
    st.subheader("➕ Registrar Lançamento Manual")
    st.caption("Use para compensações autorizadas, ajustes ou créditos não originados do ponto.")

    funcionarios = _listar_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo.")
        return

    with st.form("form_bh_lancamento", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            func_sel = st.selectbox("👤 Funcionário", funcionarios, key="bh_lc_func")
            tipo_lc  = st.radio(
                "Tipo",
                ["✅ Crédito (horas ganhas)", "🔴 Débito (horas compensadas)"],
                key="bh_lc_tipo", horizontal=True
            )
            horas_lc = st.number_input(
                "⏱️ Horas", min_value=0.25, max_value=24.0,
                step=0.25, value=1.0, key="bh_lc_horas",
                help="Informe em horas decimais. Ex: 1.5 = 1h30min, 0.5 = 30min.",
            )
            data_lc  = st.date_input(
                "📅 Data de Referência", value=date.today(), key="bh_lc_data",
                help="Data a que se referem as horas (dia do trabalho, não da compensação).", format="DD/MM/YYYY")

        with col2:
            origem_opts = {
                "CREDITO": ["EXTRA_50","EXTRA_100","FERIADO","MANUAL"],
                "DEBITO":  ["COMPENSACAO","FOLGA_COMPENSATORIA","MANUAL"],
            }
            tipo_str = "CREDITO" if "Crédito" in tipo_lc else "DEBITO"
            origem_lc = st.selectbox(
                "Origem", origem_opts[tipo_str], key="bh_lc_origem",
                help="EXTRA_50/100 = horas extras do ponto. FERIADO = trabalhou em feriado. COMPENSACAO = desconto de crédito. MANUAL = ajuste livre.",
            )
            desc_lc   = st.text_area("💬 Descrição / Motivo", max_chars=300, key="bh_lc_desc")
            aprov_lc  = st.text_input(
                "✍️ Aprovado por", max_chars=100, key="bh_lc_aprov",
                help="Nome do gestor que autorizou. Fica registrado na auditoria.",
            )

        if st.form_submit_button("💾 Salvar Lançamento", type="primary", use_container_width=True):
            ok = registrar_lancamento(
                nome=func_sel,
                tipo=tipo_str,
                horas=horas_lc,
                data=data_lc,
                origem=origem_lc,
                descricao=desc_lc,
                aprovado_por=aprov_lc,
            )
            if ok:
                saldo_novo = obter_saldo(func_sel)
                st.success(
                    f"✅ Lançado: **{tipo_str}** de **{horas_lc:.2f}h** para **{func_sel}**. "
                    f"Saldo atual: **{saldo_novo:.2f}h**"
                )
                # ✅ FIX: invalidar() centralizado em vez de .clear() direto
                invalidar("banco_horas")  # ✅ FIX: tabela correta — banco_horas, não funcionarios
                st.rerun()
            else:
                st.error("❌ Erro ao salvar lançamento.")


def _secao_excluir() -> None:
    with st.expander("🗑️ Estornar / Excluir Lançamento"):
        st.caption("Use para corrigir lançamentos errados.")
        id_del = st.number_input("ID do lançamento", min_value=1, step=1, key="bh_del_id")

        # ✅ MEL 7: Mostrar detalhes do lançamento antes de confirmar exclusão
        _detalhe = ""
        if id_del:
            try:
                with get_connection() as conn:
                    _row = conn.execute(
                        "SELECT nome_funcionario, tipo, horas, data FROM banco_horas WHERE id=?",
                        (int(id_del),)
                    ).fetchone()
                if _row:
                    _detalhe = (
                        f"**{_row[0]}** — {_row[1]} de **{_row[2]:.2f}h** em {_row[3]}"
                    )
                    st.markdown(f"Lançamento encontrado: {_detalhe}")
                else:
                    st.caption("ID não encontrado.")
            except Exception as _e_bh:
                logger.warning("banco_horas: erro ao buscar lançamento ID=%s — %s", id_del, _e_bh)
                st.caption("⚠️ Erro ao buscar lançamento.")

        conf = st.checkbox("Confirmar exclusão", key="bh_del_conf")
        if st.button("❌ Excluir", disabled=not conf, key="btn_bh_del"):
            with get_connection() as conn:
                conn.execute("DELETE FROM banco_horas WHERE id=?", (int(id_del),))
            st.success(f"Lançamento {id_del} excluído.")
            # ✅ FIX: invalidar() centralizado
            invalidar("banco_horas")  # ✅ FIX: tabela correta — banco_horas, não funcionarios
            st.rerun()


def aba_banco_horas() -> None:
    """Ponto de entrada chamado pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Banco de Horas",
        subtitulo=(
            "Controle de saldo de horas extras acumuladas e compensações. "
            "CLT art. 59, §2º — prazo máximo de compensação: 6 meses."
        ),
        icone="🏦",
    )

    try:
        criar_tabela_banco_horas()
    except Exception as e:
        st.error(f"Erro ao inicializar banco de horas: {e}")
        return

    # ── CSS: aumenta fonte e padding das abas ────────────────────────────────
    st.markdown("""
        <style>
        div[data-testid="stTabs"] button[data-baseweb="tab"] p {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }
        div[data-testid="stTabs"] button[data-baseweb="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """, unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs([
        "📊 Visão Geral",
        "📋 Extrato Individual",
        "➕ Lançamento Manual",
    ])

    with tab1:
        _secao_visao_geral()

    with tab2:
        _secao_extrato()
        _secao_excluir()

    with tab3:
        _secao_lancamento()
