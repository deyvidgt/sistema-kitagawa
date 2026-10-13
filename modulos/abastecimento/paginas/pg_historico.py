# =================================================================
# PAGES/PG_HISTORICO.PY — Quem lançou, editou ou excluiu, e quando
# =================================================================
import pandas as pd
import streamlit as st

from .. import db
from ..export_utils import botoes_download, fmt_brl, numero_br, numero_compacto
from ..periodo import filtro_periodo
from ..theme_web import get_theme, cabecalho, kpis

ONDE = {"registros": "Lançamento", "veiculos": "Veículo", "condutores": "Condutor",
        "usuarios": "Usuário", "backup": "Backup"}
CAMPOS = {"data": "Data", "placa": "Placa", "produto": "Produto", "responsavel": "Condutor",
          "valor": "Valor", "quantidade": "Litros", "horimetro": "Horímetro",
          "categoria": "Categoria", "modelo": "Modelo", "tipo": "Tipo", "status": "Status",
          "perfil": "Perfil", "usuario": "Usuário", "nome": "Nome"}


def _valor(campo, v) -> str:
    if v is None or v == "":
        return "—"
    try:
        if campo == "valor":
            return fmt_brl(float(v))
        if campo == "quantidade":
            return f"{numero_br(float(v), 2)} L"
        if campo == "horimetro":
            return numero_compacto(v)
        if campo == "data":
            return pd.to_datetime(v).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        pass
    return str(v)


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


def _mudancas(antes: dict, depois: dict) -> list:
    """[(campo, valor antes, valor depois)] só dos campos exibíveis que mudaram."""
    return [(c, antes.get(c), depois.get(c)) for c in CAMPOS
            if (c in antes or c in depois)
            and _valor(c, antes.get(c)) != _valor(c, depois.get(c))]


def _resumo(linha) -> str:
    antes, depois = _dict(linha.get("antes")), _dict(linha.get("depois"))
    acao = linha["acao"]
    if acao == "editou":
        mud = _mudancas(antes, depois)
        if mud:
            return "; ".join(f"{CAMPOS[c]}: {_valor(c, a)} → {_valor(c, d)}"
                             for c, a, d in mud)
        return "sem mudança visível"
    dados = depois or antes
    if linha["tabela"] == "registros" and dados:
        return " · ".join(_valor(c, dados.get(c)) for c in ("data", "placa", "produto", "valor"))
    if linha.get("detalhe"):
        return linha["detalhe"]
    return ""


SQL_HISTORICO = """CREATE TABLE IF NOT EXISTS historico (
    id       BIGSERIAL PRIMARY KEY,
    quando   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    usuario  TEXT,
    acao     TEXT NOT NULL,
    tabela   TEXT NOT NULL,
    chave    TEXT,
    antes    JSONB,
    depois   JSONB,
    detalhe  TEXT
);
CREATE INDEX IF NOT EXISTS historico_quando_idx ON historico (quando DESC);
CREATE INDEX IF NOT EXISTS historico_item_idx   ON historico (tabela, chave);"""


def _tabela_faltando():
    st.warning("O histórico ainda não foi ativado: falta criar a tabela **historico** "
               "no banco de dados. Enquanto isso, o sistema funciona normalmente, "
               "mas as alterações não ficam registradas.", icon=":material/construction:")
    st.markdown("**Como ativar (uma vez só):** no site do Supabase, abra o projeto → "
                "**SQL Editor** → **New query**, cole o código abaixo e clique em **Run**. "
                "Depois recarregue esta página.")
    st.code(SQL_HISTORICO, language="sql")


def render():
    t = get_theme()
    cabecalho("Histórico de alterações",
              "Quem lançou, editou ou excluiu cada item, e quando", icon="history")

    if st.session_state.get("usuario", {}).get("perfil") != "admin":
        st.warning("Somente administradores podem ver o histórico.", icon=":material/lock:")
        return

    data_ini, data_fim, barra = filtro_periodo(
        "hist", {"Hoje": 0, "7d": 7, "30d": 30, "Tudo": None}, [1.3, 1.3, .6, .55, .55, .6], exportar=True)

    try:
        df = db.get_historico(data_ini=str(data_ini), data_fim=str(data_fim))
    except Exception as e:
        if "historico" in str(e) and ("PGRST205" in str(e) or "does not exist" in str(e)):
            _tabela_faltando()
            return
        raise
    if df.empty:
        st.info("Nenhuma alteração registrada no período.", icon=":material/info:")
        return

    c1, c2, c3 = st.columns(3)
    f_usuario = c1.selectbox("Usuário", ["Todos"] + sorted(df["usuario"].unique()))
    f_acao    = c2.selectbox("Ação", ["Todas"] + sorted(df["acao"].unique()))
    f_onde    = c3.selectbox("Onde", ["Todos"] + sorted(
        df["tabela"].unique(), key=lambda x: ONDE.get(x, x)),
        format_func=lambda x: ONDE.get(x, x))
    if f_usuario != "Todos": df = df[df["usuario"] == f_usuario]
    if f_acao != "Todas":    df = df[df["acao"] == f_acao]
    if f_onde != "Todos":    df = df[df["tabela"] == f_onde]
    if df.empty:
        st.info("Nenhuma alteração com esses filtros.", icon=":material/info:")
        return
    df = df.reset_index(drop=True)

    kpis([
        (":material/history: Alterações", numero_br(len(df), 0), "no período", t["C_ACCENT"]),
        (":material/group: Usuários", str(df["usuario"].nunique()), "fizeram alterações",
         t["C_SUCCESS"]),
        (":material/edit: Edições", numero_br((df["acao"] == "editou").sum(), 0), "",
         t["C_WARNING"]),
        (":material/delete: Exclusões", numero_br((df["acao"] == "excluiu").sum(), 0), "",
         t["C_DANGER"]),
    ])

    tabela = pd.DataFrame({
        "Quando":  df["quando"].dt.tz_localize(None),
        "Usuário": df["usuario"],
        "Ação":    df["acao"].str.capitalize(),
        "Onde":    df["tabela"].map(lambda x: ONDE.get(x, x)),
        "Item":    df["chave"].replace("", "—"),
        "Resumo":  [_resumo(l) for l in df.to_dict("records")],
    })

    botoes_download(barra, tabela, "historico", "HISTÓRICO DE ALTERAÇÕES", compacto=True,
                    colunas_pdf=["Quando", "Usuário", "Ação", "Onde", "Item", "Resumo"],
                    sheets_excel={"Histórico": tabela})

    st.caption("Clique em uma linha para ver todos os campos antes e depois.",
               help="Lançamentos importados por planilha aparecem como uma única "
                    "linha por importação.")
    evento = st.dataframe(tabela, width="stretch", hide_index=True, height=440,
                          on_select="rerun", selection_mode="single-row",
                          key="tab_historico",
                          column_config={
                              "Quando": st.column_config.DatetimeColumn(
                                  "Quando", format="DD/MM/YYYY HH:mm"),
                              "Resumo": st.column_config.TextColumn(width="large")})

    linhas = evento.selection.rows if evento and evento.selection else []
    if not linhas:
        return
    l = df.iloc[linhas[0]]
    antes, depois = _dict(l["antes"]), _dict(l["depois"])
    st.markdown(f"#### {l['acao'].capitalize()} · {ONDE.get(l['tabela'], l['tabela'])} "
                f"{l['chave']} · por **{l['usuario']}** em "
                f"{l['quando'].strftime('%d/%m/%Y às %H:%M')}")
    if l.get("detalhe"):
        st.caption(l["detalhe"])
    campos = [c for c in CAMPOS if c in antes or c in depois]
    if not campos:
        return
    st.dataframe(pd.DataFrame({
        "Campo":  [CAMPOS[c] for c in campos],
        "Antes":  [_valor(c, antes.get(c)) if antes else "—" for c in campos],
        "Depois": [_valor(c, depois.get(c)) if depois else "—" for c in campos],
        "":       ["alterado" if antes and depois and
                   _valor(c, antes.get(c)) != _valor(c, depois.get(c)) else ""
                   for c in campos],
    }), width="stretch", hide_index=True)
