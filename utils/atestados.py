# -*- coding: utf-8 -*-
"""
atestados.py — Controle de Atestados Médicos
=============================================
Módulo completo para registro, consulta e gestão de atestados médicos.
Atende à exigência legal de guarda de documentos trabalhistas por 5 anos.

Funcionalidades:
  • Registro de atestado com CID, dias e médico
  • Upload do documento digitalizado (PDF ou imagem)
  • Relatório de absenteísmo por CID, funcionário e período
  • Alertas de frequência elevada de atestados
  • Exportação para Excel

✅ FIX BUG #10: import movido para depois da docstring — antes, o import
`from utils.download_utils import ...` ficava na linha 2, tornando __doc__ = None.
A docstring do módulo deve ser o PRIMEIRO statement após o encoding declaration.
"""
# ── imports ──────────────────────────────────────────────────────────────────
from utils.download_utils import download_button as _st_download_button
import logging
import streamlit as st
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
import pandas as pd
from datetime import date, datetime, timedelta
from utils.db import get_connection
from utils.cache import get_funcionarios_cached, invalidar, TTL_CURTO, TTL_MEDIO, TTL_LONGO, TTL_DIARIO
try:
    from utils.tooltips import tip
except ImportError:
    from tooltips import tip

try:
    from utils.uploads_manager import (
        gerar_nome_aso,
        salvar_arquivo_disco,
        salvar_no_funcionario as _salvar_no_func,
        pasta_funcionario as _pasta_func,
    )
    _UPLOADS_OK = True
except Exception:
    _UPLOADS_OK = False
    def gerar_nome_aso(nome, tipo="ASO Admissional"): return f"{nome.split()[0]}_{tipo}.pdf"  # type: ignore
    def _salvar_no_func(*a, **k): return None  # type: ignore

# Tipos de atestado/afastamento (não-ASO)
_TIPOS_AFASTAMENTO = [
    "Médico",
    "Odontológico",
    "Psicológico",
    "Acidente de Trabalho",
    "Maternidade/Paternidade",
    "Acompanhamento Familiar",
    "Outro",
]

# Tipos de ASO reconhecidos pelo sistema (NR-7 / PCMSO)
_TIPOS_ASO = [
    "ASO Admissional",
    "ASO Periódico",
    "ASO Demissional",
    "ASO Retorno ao Trabalho",
    "ASO Mudança de Função",
]

# Todos os tipos combinados — a ordem define o agrupamento visual no selectbox
_TODOS_TIPOS = _TIPOS_AFASTAMENTO + ["─── ASO / Saúde Ocupacional ───"] + _TIPOS_ASO

def _e_tipo_aso(tipo: str) -> bool:
    """Retorna True se o tipo é um ASO (não um atestado de afastamento comum)."""
    return tipo in _TIPOS_ASO

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir


def _recalcular_dias(atestado_id: int) -> None:
    """Depois de corrigir as datas, refaz a contagem de dias como no cadastro."""
    with get_connection() as conn:
        row = conn.execute("SELECT data_inicio, data_fim FROM atestados WHERE id=?", (atestado_id,)).fetchone()
        if row and row[0] and row[1]:
            dias = _calcular_dias(date.fromisoformat(str(row[0])[:10]), date.fromisoformat(str(row[1])[:10]))
            conn.execute("UPDATE atestados SET dias=? WHERE id=?", (dias, atestado_id))


# ─────────────────────────────────────────────────────────────────────────────
# CRIAÇÃO DA TABELA (chamada no init_db / migração)
# ─────────────────────────────────────────────────────────────────────────────

def criar_tabela_atestados() -> None:
    """Cria a tabela atestados se não existir. Idempotente."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS atestados (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT    NOT NULL,
                data_inicio      TEXT    NOT NULL,
                data_fim         TEXT    NOT NULL,
                dias             INTEGER NOT NULL DEFAULT 1,
                cid              TEXT    DEFAULT '',
                descricao_cid    TEXT    DEFAULT '',
                medico           TEXT    DEFAULT '',
                crm              TEXT    DEFAULT '',
                tipo             TEXT    DEFAULT 'Médico',
                observacao       TEXT    DEFAULT '',
                arquivo_bytes    BLOB,
                arquivo_nome     TEXT    DEFAULT '',
                arquivo_tipo     TEXT    DEFAULT '',
                created_at       TEXT    DEFAULT (datetime('now','localtime'))
            )
        """)
        # Índice para consultas por funcionário e data
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_atestados_func_data
            ON atestados (nome_funcionario, data_inicio)
        """)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _listar_funcionarios_ativos() -> "list[str]":  # ✅ FIX: quoted para compatibilidade Python 3.7/3.8
    """Retorna lista de nomes de funcionários ativos."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios WHERE UPPER(TRIM(status))='ATIVO' ORDER BY nome"
            ).fetchall()
        return [r[0] for r in rows]
    except Exception as e:
        logger.warning("atestados._listar_funcionarios_ativos: %s", e)
        return []


def _calcular_dias(d_ini: date, d_fim: date) -> int:
    return max(1, (d_fim - d_ini).days + 1)


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: REGISTRAR NOVO ATESTADO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_novo_atestado() -> None:
    st.subheader("➕ Registrar Novo Atestado")

    funcionarios = _listar_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo encontrado. Cadastre funcionários primeiro.")
        return


    # Funcionário e botão da ficha FORA do form: dentro do form a troca de funcionário só chega ao
    # código no envio, e o botão "Ver ficha de" ficava com o nome anterior.
    _col_func, _col_ficha = st.columns([3, 2])
    with _col_func:
        _kfa = st.session_state.get("kitagawa_func_ativo")
        func_sel = st.selectbox("👤 Funcionário", funcionarios, index=(funcionarios.index(_kfa) if _kfa and _kfa in funcionarios else 0), key="at_func")
        if func_sel:
            st.session_state["kitagawa_func_ativo"] = func_sel
    with _col_ficha:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if func_sel and st.button(f"📁 Ver ficha de {func_sel}", key="ficha_btn_at",
                                  type="secondary", width="stretch"):
            st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
            st.rerun()

    with st.form("form_novo_atestado", clear_on_submit=True):
        col1, col2 = st.columns(2)

        with col1:
            tipo_at  = st.selectbox(
                "📋 Tipo de Atestado / ASO",
                [t for t in _TODOS_TIPOS if not t.startswith("─")],
                format_func=lambda t: (
                    f"🏥 {t}" if t in _TIPOS_ASO else f"💊 {t}"
                ),
                key="at_tipo",
                help=tip("tipo_aso"),
            )
            data_ini = st.date_input("📅 Data de Início", value=date.today(), format="DD/MM/YYYY", key="at_ini")
            data_fim = st.date_input("📅 Data de Fim",    value=date.today(), format="DD/MM/YYYY", key="at_fim")

        with col2:
            cid        = st.text_input("🏥 CID-10 (ex: J11.1)", max_chars=10,  key="at_cid").upper().strip()
            desc_cid   = st.text_input("📝 Descrição do CID",   max_chars=200, key="at_desc_cid")
            medico     = st.text_input("👨‍⚕️ Nome do Médico",    max_chars=100, key="at_medico")
            crm        = st.text_input("📋 CRM do Médico",      max_chars=20,  key="at_crm").strip()
            observacao = st.text_area("💬 Observações",         max_chars=500, key="at_obs", height=80)

        # Upload do documento — nome pré-sugerido para ASOs
        tipo_e_aso = tipo_at in _TIPOS_ASO
        label_upload = (
            f"📎 PDF do {tipo_at} (salvo automaticamente na pasta do funcionário)"
            if tipo_e_aso else
            "📎 Anexar documento (PDF, PNG, JPG — máx 10 MB)"
        )
        arquivo = st.file_uploader(
            label_upload,
            type=["pdf", "png", "jpg", "jpeg"],
            key="at_arquivo",
            help=(
                "Para ASOs: o arquivo será salvo em "
                "uploads/{NOME}/ASO/{ano}/{NOME} - {Nome}_ASO_xxx.pdf"
            ) if tipo_e_aso else None,
        )

        if st.form_submit_button("💾 Salvar Atestado", type="primary", width="stretch"):
            if data_fim < data_ini:
                st.error("❌ Data de fim não pode ser anterior à data de início.")
            else:
                dias      = _calcular_dias(data_ini, data_fim)
                arq_bytes = arquivo.read() if arquivo else None
                arq_nome  = arquivo.name   if arquivo else ""
                arq_tipo  = arquivo.type   if arquivo else ""

                _err = None
                with get_connection() as conn:
                    try:
                        conn.execute("""
                            INSERT INTO atestados
                            (nome_funcionario, data_inicio, data_fim, dias, cid,
                             descricao_cid, medico, crm, tipo, observacao,
                             arquivo_bytes, arquivo_nome, arquivo_tipo)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """, (
                            func_sel,
                            str(data_ini), str(data_fim), dias, cid,
                            desc_cid, medico, crm, tipo_at, observacao,
                            arq_bytes, arq_nome, arq_tipo,
                        ))
                    except Exception as e:
                        _err = e

                if _err:
                    _exibir_erro(_err, "Atestados")
                else:
                    msg_ok = (
                        f"✅ **{tipo_at}** de **{func_sel}** registrado: "
                        f"{dias} dia(s) — {str(data_ini)} a {str(data_fim)}"
                        + (f" | CID: {cid}" if cid else "")
                    )

                    # ── Salvar arquivo em disco ─────────────────────────────
                    caminho_disco = None
                    if arq_bytes and _UPLOADS_OK:
                        try:
                            if tipo_e_aso:
                                # ASO → pasta ASO/ com nome padronizado
                                ext = "." + arq_nome.rsplit(".", 1)[-1].lower() if "." in arq_nome else ".pdf"
                                base = gerar_nome_aso(func_sel, tipo_at)
                                # gerar_nome_aso já inclui .pdf — trocar extensão se necessário
                                nome_no_disco = base.replace(".pdf", ext)
                                caminho_disco = _salvar_no_func(
                                    func_sel, "ASO", nome_no_disco, arq_bytes,
                                )
                            else:
                                # Atestado comum → pasta Atestados Médicos/
                                data_str = str(data_ini)
                                ext = "." + arq_nome.rsplit(".", 1)[-1].lower() if "." in arq_nome else ".pdf"
                                primeiro = func_sel.split()[0]
                                tipo_slug = tipo_at.lower().replace(" ", "_").replace("/", "-")
                                nome_no_disco = f"{primeiro}_{tipo_slug}_{data_str}{ext}"
                                caminho_disco = _salvar_no_func(
                                    func_sel, "Atestados Médicos", nome_no_disco, arq_bytes,
                                )
                        except Exception as e_disk:
                            logger.warning("atestados: falha ao salvar em disco — %s", e_disk)

                    if caminho_disco:
                        msg_ok += f"\n📂 Arquivo salvo: `{caminho_disco.name}`"

                    st.success(msg_ok)
                    if arq_bytes and not caminho_disco:
                        st.info(
                            "ℹ️ Arquivo salvo apenas no banco. "
                            "Para salvar também em disco, certifique-se de que "
                            "a pasta `uploads/` pode ser criada."
                        )

                    invalidar("atestados")
                    st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: CONSULTA E GESTÃO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_consultar_atestados() -> None:
    st.subheader("🔍 Consultar Atestados")

    col_f1, col_f2, col_f3 = st.columns([2, 1, 1])
    funcionarios = ["Todos"] + _listar_funcionarios_ativos()

    with col_f1:
        filtro_func = st.selectbox("Funcionário", funcionarios, key="cons_func")
    with col_f2:
        ano_filtro = st.number_input("Ano", min_value=2020,
                                     max_value=date.today().year + 1,
                                     value=date.today().year, key="cons_ano")
    with col_f3:
        mes_filtro = st.selectbox(
            "Mês", ["Todos", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                    "Jul", "Ago", "Set", "Out", "Nov", "Dez"],
            key="cons_mes"
        )

    # Monta query
    where_clauses = ["strftime('%Y', data_inicio) = ?"]
    params: list = [str(ano_filtro)]

    if filtro_func != "Todos":
        where_clauses.append("nome_funcionario = ?")
        params.append(filtro_func)

    meses_map = {"Jan":"01","Fev":"02","Mar":"03","Abr":"04","Mai":"05","Jun":"06",
                 "Jul":"07","Ago":"08","Set":"09","Out":"10","Nov":"11","Dez":"12"}
    if mes_filtro != "Todos":
        where_clauses.append("strftime('%m', data_inicio) = ?")
        params.append(meses_map[mes_filtro])

    sql = f"""
        SELECT id, nome_funcionario, data_inicio, data_fim, dias,
               cid, descricao_cid, medico, crm, tipo, observacao,
               arquivo_nome, arquivo_tipo, created_at
        FROM atestados
        WHERE {' AND '.join(where_clauses)}
        ORDER BY data_inicio DESC
    """

    try:
        with get_connection() as conn:
            df = pd.read_sql(sql, conn, params=params)
    except Exception as e:
        _exibir_erro(e, "Atestados")
        return

    if df.empty:
        st.info("Nenhum atestado encontrado para os filtros selecionados.")
        return

    # Métricas resumo
    total_dias = int(df["dias"].sum())
    total_atestados = len(df)
    funcs_com_atestado = df["nome_funcionario"].nunique()
    cid_mais_freq = df["cid"].replace("", pd.NA).dropna()
    cid_top = cid_mais_freq.value_counts().index[0] if not cid_mais_freq.empty else "—"

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("📄 Total de Atestados", total_atestados)
    m2.metric("📅 Dias de Afastamento", total_dias)
    m3.metric("👥 Funcionários Afastados", funcs_com_atestado)
    m4.metric("🏥 CID mais frequente", cid_top)

    # Alerta de frequência elevada
    atestados_por_func = df.groupby("nome_funcionario").size()
    frequentes = atestados_por_func[atestados_por_func >= 3]
    if not frequentes.empty:
        nomes = ", ".join(frequentes.index.tolist())
        st.warning(
            f"⚠️ **Atenção:** Os seguintes funcionários têm 3 ou mais atestados no período: **{nomes}**. "
            "Considere acompanhamento médico."
        )

    # Tabela
    colunas_exibir = ["id", "nome_funcionario", "data_inicio", "data_fim",
                      "dias", "cid", "descricao_cid", "tipo", "medico", "arquivo_nome"]
    st.dataframe(
        df[[c for c in colunas_exibir if c in df.columns]], width="stretch",
        hide_index=True
    )

    # Exportar
    col_exp1, col_exp2 = st.columns(2)
    with col_exp1:
        with st.spinner("📊 Preparando planilha..."):
            _excel_tmp = df.drop(columns=["arquivo_nome", "arquivo_tipo"], errors="ignore")
            excel_buf = _df_to_excel(_excel_tmp)
        _st_download_button(
            "📊 Exportar Excel",
            data=excel_buf,
            file_name=f"atestados_{ano_filtro}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch"
        )

    # Visualizar/baixar documento anexado
    st.divider()
    st.markdown("**📎 Visualizar Documento Anexado**")
    # ✅ FIX: df["arquivo_nome"] != "" não filtra NULL/None (None != "" é True em pandas).
    # Adicionada verificação .notna() para excluir registros sem arquivo real anexado.
    ids_com_doc = df[
        df["arquivo_nome"].notna() & (df["arquivo_nome"].astype(str).str.strip() != "")
    ]["id"].tolist()
    if not ids_com_doc:
        st.caption("Nenhum documento anexado nos atestados filtrados.")
    else:
        id_sel = st.selectbox(
            "Selecione o ID do atestado",
            options=ids_com_doc,
            format_func=lambda i: f"ID {i} — " + df[df["id"]==i]["nome_funcionario"].iloc[0]
                                  + " (" + df[df["id"]==i]["data_inicio"].iloc[0] + ")",
            key="at_doc_sel"
        )
        _chave_at_doc = f"_doc_at_{id_sel}"
        if st.button("📄 Baixar Documento", key="btn_baixar_doc"):
            try:
                with get_connection() as conn:
                    row = conn.execute(
                        "SELECT arquivo_bytes, arquivo_nome, arquivo_tipo FROM atestados WHERE id=?",
                        (int(id_sel),)
                    ).fetchone()
                if row and row[0]:
                    st.session_state[_chave_at_doc] = (row[0], row[1], row[2] or "application/octet-stream")
                else:
                    st.warning("Documento não encontrado ou vazio.")
            except Exception as e:
                _exibir_erro(e, "Atestados")
        if _chave_at_doc in st.session_state:
            _b, _n, _m = st.session_state[_chave_at_doc]
            _st_download_button(label=f"⬇️ {_n}", data=_b, file_name=_n, mime=_m)

    # Corrigir ou excluir (escolhe pela lista — antes era digitando o ID)
    secao_editar_excluir(
        df, "atestados",
        rotulo=lambda r: f"ID {r['id']} — {r['nome_funcionario']} — {r['tipo']} — "
                         f"{r['data_inicio']} a {r['data_fim']} ({r['dias']}d)",
        campos=[
            Campo("tipo", "Tipo", "opcoes", _TIPOS_AFASTAMENTO + _TIPOS_ASO),
            Campo("data_inicio", "Data de início", "data", obrigatorio=True),
            Campo("data_fim", "Data de fim", "data", obrigatorio=True),
            Campo("cid", "CID-10"), Campo("descricao_cid", "Descrição do CID"),
            Campo("medico", "Nome do médico"), Campo("crm", "CRM"),
            Campo("observacao", "Observação", "area"),
        ],
        key="at", ao_salvar=_recalcular_dias, ao_mudar=lambda: invalidar("atestados"),
        titulo="✏️ Corrigir ou excluir um atestado",
    )


# ─────────────────────────────────────────────────────────────────────────────
# SEÇÃO: RELATÓRIO DE ABSENTEÍSMO
# ─────────────────────────────────────────────────────────────────────────────

def _secao_absenteismo() -> None:
    st.subheader("📊 Relatório de Absenteísmo")
    st.caption(
        "Análise de dias perdidos por doença, distribuição por CID e histórico por funcionário."
    )

    col_a1, col_a2 = st.columns(2)
    with col_a1:
        ano_abs = st.number_input("Ano", min_value=2020,
                                  max_value=date.today().year + 1,
                                  value=date.today().year, key="abs_ano")
    with col_a2:
        agrupar_por = st.radio(
            "Agrupar por", ["Funcionário", "CID", "Mês", "Tipo"],
            horizontal=True, key="abs_grupo"
        )

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                "SELECT * FROM atestados WHERE strftime('%Y', data_inicio) = ?",
                conn, params=[str(ano_abs)]
            )
    except Exception as e:
        _exibir_erro(e, "Atestados")
        return

    if df.empty:
        st.info(f"Nenhum atestado registrado em {ano_abs}.")
        return

    df["dias"] = pd.to_numeric(df["dias"], errors="coerce").fillna(0).infer_objects(copy=False).astype(int)
    df["mes"]  = pd.to_datetime(df["data_inicio"], errors="coerce").dt.month

    meses_nome = {1:"Jan",2:"Fev",3:"Mar",4:"Abr",5:"Mai",6:"Jun",
                  7:"Jul",8:"Ago",9:"Set",10:"Out",11:"Nov",12:"Dez"}

    if agrupar_por == "Funcionário":
        resumo = (
            df.groupby("nome_funcionario")
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index()
            .sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["Funcionário", "Atestados", "Dias de Afastamento"]

    elif agrupar_por == "CID":
        # ✅ FIX BUG 1: .notna() adicionado — sem ele, NaN != "" é True e registros
        # sem CID entravam no agrupamento, causando dados incorretos no relatório.
        df_cid = df[df["cid"].notna() & (df["cid"].str.strip() != "")].copy()
        if df_cid.empty:
            st.info("Nenhum atestado com CID preenchido.")
            return
        resumo = (
            df_cid.groupby(["cid", "descricao_cid"])
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index()
            .sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["CID", "Descrição", "Atestados", "Dias"]

    elif agrupar_por == "Mês":
        resumo = (
            df.groupby("mes")
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index()
        )
        resumo["mes"] = resumo["mes"].map(meses_nome)
        resumo.columns = ["Mês", "Atestados", "Dias de Afastamento"]

    else:  # Tipo
        resumo = (
            df.groupby("tipo")
            .agg(total_atestados=("id","count"), total_dias=("dias","sum"))
            .reset_index()
            .sort_values("total_dias", ascending=False)
        )
        resumo.columns = ["Tipo", "Atestados", "Dias de Afastamento"]

    st.dataframe(resumo, width="stretch", hide_index=True)

    total_geral_dias = int(df["dias"].sum())
    total_geral_at   = len(df)
    st.info(
        f"📌 **Resumo do Ano {ano_abs}:** "
        f"{total_geral_at} atestados | {total_geral_dias} dias de afastamento total"
    )

    excel_buf = _df_to_excel(resumo)
    _st_download_button(
        "📊 Exportar Relatório Excel",
        data=excel_buf,
        file_name=f"absenteismo_{ano_abs}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


# ─────────────────────────────────────────────────────────────────────────────
# UTILITÁRIOS
# ─────────────────────────────────────────────────────────────────────────────

def _df_to_excel(df: pd.DataFrame) -> bytes:
    import io
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Atestados")
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(writer.sheets["Atestados"], "ATESTADOS — KITAGAWA", len(df.columns))
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA — chamado pelo app.py
# ─────────────────────────────────────────────────────────────────────────────


@st.cache_data(ttl=TTL_CURTO, show_spinner=False)
def _dados_atestados_cache(ano: int) -> "pd.DataFrame":
    """Query cacheada de atestados — evita re-execução a cada rerun."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT id, nome_funcionario, data_inicio, data_fim, dias,
                          cid, descricao_cid, medico, crm, tipo, observacao,
                          arquivo_nome, arquivo_tipo, created_at
                   FROM atestados
                   WHERE strftime('%Y', data_inicio) = ?
                   ORDER BY data_inicio DESC""",
                conn, params=[str(ano)]
            )
    except Exception as e:
        logger.warning("_dados_atestados_cache: %s", e)
        return pd.DataFrame()


def aba_atestados() -> None:
    """Aba principal de Controle de Atestados. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Controle de Atestados Médicos",
        subtitulo=(
            "Registro, consulta e análise de afastamentos. "
            "Documentos guardados por 5 anos conforme legislação trabalhista."
        ),
        icone="🏥",
    )

    # Garante que a tabela existe
    try:
        criar_tabela_atestados()
    except Exception as e:
        _exibir_erro(e, "Atestados")
        return

    # ── CSS: aumenta fonte e padding das abas ────────────────────────────────
    st.markdown("""
        <style>
        div[data-testid="stTabs"] [role="tab"] p {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }
        div[data-testid="stTabs"] [role="tab"] {
            padding: 10px 20px !important;
        }
        </style>
    """, unsafe_allow_html=True)

    tab_novo, tab_cons, tab_abs, tab_venc, tab_lote = st.tabs([
        "➕ Novo Atestado",
        "🔍 Consultar / Gerenciar",
        "📊 Absenteísmo",
        "🩺 Vencimentos ASO",
        "📦 Importar em Lote",
    ])

    with tab_novo:
        _secao_novo_atestado()

    with tab_cons:
        _secao_consultar_atestados()

    with tab_abs:
        # ── Navegação cruzada ─────────────────────────────────────────────
        _nc1, _nc2, _nc3 = st.columns(3)
        with _nc1:
            if st.button("📊 KPI no Dashboard →", key="atest_abs_goto_dash", width="stretch",
                         help="Dashboard → Absenteísmo (últimos 30 dias)"):
                st.session_state["_navegar_para_aba"] = "Dashboard"
                st.rerun()
        with _nc2:
            if st.button("📉 Relatório completo →", key="atest_abs_goto_rel", width="stretch",
                         help="Abre 📉 Absenteísmo com filtros por período e equipe"):
                st.session_state["_navegar_para_aba"] = "Absenteísmo"
                st.rerun()
        with _nc3:
            if st.button("🤖 Diagnóstico IA →", key="atest_abs_goto_ia", width="stretch",
                         help="IA Avançada → Absenteísmo por CID (padrões e prevenção)"):
                st.session_state["_navegar_para_aba"] = "IA Avançada"
                st.rerun()
        st.divider()

        try:
            from utils.relatorio_absenteismo import _painel_periodo, _painel_atestados
            sub1, sub2 = st.tabs([
                "📅 Por Período — faltas, atrasos e taxa",
                "📊 Por Atestados — CID, mês e tipo",
            ])
            with sub1:
                _painel_periodo()
            with sub2:
                _painel_atestados()
        except ImportError:
            # Fallback: versão embutida simples
            _secao_absenteismo()


    with tab_venc:
        st.subheader("🩺 Vencimentos de ASO — NR-7")
        st.caption("Prazo padrão: 12 meses para funções expostas a risco · 24 meses para administrativos")
        try:
            with st.spinner("Calculando vencimentos..."):
                dados_venc = relatorio_asos_vencimento()
            if not dados_venc:
                st.info("Nenhum funcionário ativo ou dados de ASO insuficientes.")
            else:
                import pandas as _pd
                df_venc = _pd.DataFrame(dados_venc)
                STATUS_EMOJI = {
                    "OK":"✅ Em dia","ATENCAO":"🟡 Atenção","CRITICO":"🔴 Crítico",
                    "VENCIDO":"⛔ Vencido","SEM_ASO":"❌ Sem ASO","ERRO":"⚠️ Erro",
                }
                df_venc["Status"]      = df_venc["status"].map(STATUS_EMOJI).fillna(df_venc["status"])
                df_venc["Funcionário"] = df_venc["funcionario"]
                df_venc["Função"]      = df_venc["funcao"]
                df_venc["Último ASO"]  = df_venc["ultimo_aso"]
                df_venc["Próximo ASO"] = df_venc["proximo_aso"]
                df_venc["Dias"]        = df_venc["dias_restantes"].apply(
                    lambda v: f"{int(v)}d" if v is not None and str(v) != "None" else "—"
                )
                df_venc["Prazo (m)"]   = df_venc["prazo_meses"]
                ordem_status = {"VENCIDO":0,"SEM_ASO":1,"CRITICO":2,"ATENCAO":3,"OK":4,"ERRO":5}
                df_venc["_ord"] = df_venc["status"].map(ordem_status).fillna(9)
                df_venc = df_venc.sort_values("_ord")
                c1,c2,c3,c4 = st.columns(4)
                c1.metric("⛔ Vencidos",  int((df_venc["status"]=="VENCIDO").sum()))
                c2.metric("🔴 Críticos",  int((df_venc["status"]=="CRITICO").sum()))
                c3.metric("❌ Sem ASO",   int((df_venc["status"]=="SEM_ASO").sum()))
                c4.metric("✅ Em dia",    int((df_venc["status"]=="OK").sum()))
                cols_show = ["Status","Funcionário","Função","Último ASO","Próximo ASO","Dias","Prazo (m)"]
                st.dataframe(df_venc[cols_show], width="stretch", hide_index=True)
        except Exception as _e_venc:
            _exibir_erro(_e_venc, "Vencimentos ASO")

    with tab_lote:
        try:
            try:
                from utils.atestados_importacao_lote import secao_importacao_lote_atestados
            except ImportError:
                from atestados_importacao_lote import secao_importacao_lote_atestados
            secao_importacao_lote_atestados()
        except Exception as _e_at_lote:
            _exibir_erro(_e_at_lote, "Importação Lote Atestados")


def relatorio_asos_vencimento(df_funcs=None) -> list[dict]:
    """
    Cruza data do último ASO periódico de cada funcionário com o prazo NR-7.
    Retorna lista de dicts com status de cada colaborador.

    Prazos NR-7 por default: 12 meses para funções expostas a risco,
    24 meses para funções administrativas sem risco especial.
    """
    from datetime import date, timedelta
    hoje = date.today()

    # Prazo padrão por função (customizável no PCMSO)
    PRAZO_PADRAO_MESES = 12  # mais conservador — cobre a maioria das funções rurais
    PRAZO_ADMIN_MESES  = 24

    FUNCOES_ADMIN = {"administrativo", "secretária", "auxiliar administrativo", "rh"}

    resultado = []
    try:
        from utils.db import get_connection
    except ImportError:
        from db import get_connection

    try:
        with get_connection() as conn:
            # Buscar último ASO periódico de cada funcionário
            rows = conn.execute("""
                SELECT f.nome, f.funcao,
                       MAX(a.data_inicio) as ultimo_aso
                FROM funcionarios f
                LEFT JOIN atestados a ON a.nome_funcionario = f.nome
                    AND UPPER(TRIM(a.tipo)) IN ('ASO', 'PERIÓDICO', 'PERIODICO',
                                                'ASO PERIÓDICO', 'PERIODICO - ASO')
                WHERE f.status = 'Ativo'
                GROUP BY f.nome, f.funcao
                ORDER BY f.nome
            """).fetchall()
    except Exception as _e:
        return []

    for nome, funcao, ultimo_aso_str in rows:
        funcao_lower = (funcao or "").lower().strip()
        prazo_meses = PRAZO_ADMIN_MESES if funcao_lower in FUNCOES_ADMIN else PRAZO_PADRAO_MESES

        if not ultimo_aso_str:
            status = "SEM_ASO"
            proximo = None
            dias = None
        else:
            try:
                d_aso = date.fromisoformat(str(ultimo_aso_str)[:10])
                import calendar
                # Calcular próxima data de ASO
                mes = d_aso.month + prazo_meses
                ano = d_aso.year + mes // 12
                mes = mes % 12 or 12
                dia = min(d_aso.day, calendar.monthrange(ano, mes)[1])
                proximo = date(ano, mes, dia)
                dias = (proximo - hoje).days
                if dias < 0:
                    status = "VENCIDO"
                elif dias <= 30:
                    status = "CRITICO"
                elif dias <= 90:
                    status = "ATENCAO"
                else:
                    status = "OK"
            except Exception:
                status = "ERRO"
                proximo = None
                dias = None

        resultado.append({
            "funcionario":  nome,
            "funcao":       funcao or "—",
            "ultimo_aso":   str(ultimo_aso_str)[:10] if ultimo_aso_str else "—",
            "proximo_aso":  str(proximo) if proximo else "—",
            "dias_restantes": dias,
            "prazo_meses":  prazo_meses,
            "status":       status,
        })

    return resultado
