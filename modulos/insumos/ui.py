"""Componentes de tela reaproveitados pelas páginas."""
from __future__ import annotations

import io
from datetime import date

import pandas as pd
import streamlit as st

from . import db
from .utils import fmt_qtd

NOVO = "➕ Cadastrar novo..."

COR_CLASSE = {  # tons médios: contraste >= 3:1 tanto no fundo branco quanto no escuro
    "Herbicida": "#43a047",
    "Inseticida": "#e53935",
    "Fungicida": "#ab47bc",
    "Acaricida": "#d81b60",
    "Nematicida": "#8d6e63",
    "Biológico": "#00897b",
    "Fertilizante / Foliar": "#b8860b",
    "Adjuvante": "#1e88e5",
    "Regulador / Hormônio": "#f4511e",
    "Atendimento Especial": "#5c6bc0",
    "Outros": "#8a8a8a",
    "Sem classe": "#78909c",
}


def rotulo_produto(linha) -> str:
    extra = f" · {linha['classe']}" if linha.get("classe") else ""
    return f"{linha['nome']} ({linha['unidade']}){extra}"


def mapa_produtos(apenas_ativos: bool = True) -> dict[int, str]:
    df = db.produtos(apenas_ativos)
    return {int(r["id"]): rotulo_produto(r) for _, r in df.iterrows()}


def escolher_produto(label: str, key: str, apenas_ativos: bool = True, index=None) -> int | None:
    mapa = mapa_produtos(apenas_ativos)
    return st.selectbox(label, list(mapa), format_func=mapa.get, index=index, key=key,
                        placeholder="Digite para buscar o produto...")


def escolher_local(label: str, key: str, excluir: int | None = None, padrao_primeiro: bool = True) -> int | None:
    df = db.locais()
    if excluir is not None:
        df = df[df["id"] != excluir]
    mapa = dict(zip(df["id"].astype(int), df["nome"]))
    return st.selectbox(label, list(mapa), format_func=mapa.get, key=key,
                        index=0 if (padrao_primeiro and mapa) else None, placeholder="Escolha o local")


def escolher_com_cadastro(label: str, tabela: str, key: str, obrigatorio: bool = False) -> tuple[int | None, str | None]:
    """Selectbox de fazenda/funcionário com opção de digitar um novo nome.

    Retorna (id existente, nome novo) — no máximo um dos dois preenchido.
    """
    df = db.fazendas() if tabela == "fazendas" else db.funcionarios()
    mapa = dict(zip(df["id"].astype(int), df["nome"]))
    opcoes = list(mapa) + [NOVO]
    escolha = st.selectbox(label + (" *" if obrigatorio else ""), opcoes, index=None, key=key,
                           format_func=lambda v: v if v == NOVO else mapa[v], placeholder="Escolha ou cadastre")
    if escolha == NOVO:
        nome = st.text_input(f"Nome do novo cadastro ({label.lower()})", key=key + "_novo")
        return None, (nome.strip() or None)
    return escolha, None


def resolver_cadastro(con, tabela: str, existente: int | None, novo: str | None) -> int | None:
    if existente is not None:
        return existente
    if novo:
        if tabela == "fazendas":
            return db.obter_ou_criar_fazenda(con, novo)
        return db.obter_ou_criar_funcionario(con, novo)
    return None


def para_excel(abas: dict[str, pd.DataFrame]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for nome, df in abas.items():
            df = df.copy()
            for c in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[c]):
                    df[c] = df[c].dt.date
            df.to_excel(writer, sheet_name=nome[:31], index=False)
            ws = writer.sheets[nome[:31]]
            for i, col in enumerate(df.columns, 1):
                nome_col = str(col).lower()
                if "valor" in nome_col and pd.api.types.is_numeric_dtype(df[col]):
                    formato = '"R$" #,##0.00'
                elif pd.api.types.is_float_dtype(df[col]):
                    formato = "#,##0.###"
                elif pd.api.types.is_integer_dtype(df[col]) and nome_col not in ("id", "nº"):
                    formato = "#,##0"
                elif df[col].map(lambda v: isinstance(v, date)).any():
                    formato = "DD/MM/YYYY"
                else:
                    continue
                for celula in ws.iter_cols(min_col=i, max_col=i, min_row=2):
                    for c in celula:
                        c.number_format = formato
            for i, col in enumerate(df.columns, 1):
                largura = max([len(str(col))] + [len(str(v)) for v in df[col].head(300)]) + 2
                ws.column_dimensions[ws.cell(1, i).column_letter].width = min(largura, 50)
            ws.freeze_panes = "A2"
    return buffer.getvalue()


def botao_excel(abas: dict[str, pd.DataFrame], nome_arquivo: str, label: str = "⬇️ Baixar Excel", key=None,
                titulo: str | None = None):
    """Exportação em Excel (na hora) e em PDF / Word (gerados ao clicar, pois demoram mais)."""
    from . import relatorio

    k = key or f"exp_{nome_arquivo}"
    titulo = titulo or (list(abas)[0] if len(abas) == 1 else nome_arquivo.replace("_", " ").title())
    arquivo = f"{nome_arquivo}_{date.today():%Y-%m-%d}"
    usuario = (st.session_state.get("usuario") or {}).get("nome")
    c1, c2, c3, _ = st.columns([1.2, 1, 1, 2])
    c1.download_button(label, para_excel(abas), file_name=f"{arquivo}.xlsx", key=k,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    for col, fmt, rotulo, gerar, mime in (
        (c2, "pdf", "📄 PDF", relatorio.para_pdf, "application/pdf"),
        (c3, "docx", "📝 Word", relatorio.para_docx,
         "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ):
        chave_bytes = f"{k}_{fmt}_bytes"
        if col.button(f"{rotulo} — gerar", key=f"{k}_{fmt}_gerar", width="stretch"):
            with st.spinner(f"Gerando {fmt.upper()}..."):
                st.session_state[chave_bytes] = gerar(abas, titulo, usuario)
        if chave_bytes in st.session_state:
            col.download_button(f"⬇️ Baixar {fmt.upper()}", st.session_state.pop(chave_bytes),
                                file_name=f"{arquivo}.{fmt}", mime=mime, key=f"{k}_{fmt}_baixar",
                                width="stretch", type="primary")


def cartao(coluna, titulo: str, valor, ajuda: str | None = None):
    coluna.metric(titulo, valor, help=ajuda)


def mensagem_pendente():
    """Mostra mensagem de sucesso guardada antes de um st.rerun()."""
    msg = st.session_state.pop("_msg_ok", None)
    if msg:
        st.success(msg, icon="✅")


def ok_e_recarregar(msg: str):
    # sem st.cache_data.clear(): ele apagava os caches do sistema RH inteiro a cada salvar/excluir. Os avisos
    # e contadores do Insumos são guardados junto com a geração do banco (db.geracao), que muda a cada gravação.
    st.session_state["_msg_ok"] = msg
    st.rerun()


def tabela_selecionavel(df: pd.DataFrame, key: str, colunas: list, config: dict, altura: int = 460,
                        multiplo: bool = False):
    """Tabela em que o usuário clica numa linha; devolve a linha escolhida (ou None).
    Com multiplo=True marca várias linhas (caixinhas) e devolve um DataFrame com as marcadas (pode ser vazio)."""
    ev = st.dataframe(df[colunas], hide_index=True, width="stretch", height=altura, column_config=config,
                      on_select="rerun", selection_mode="multi-row" if multiplo else "single-row", key=key)
    linhas = [i for i in (ev.selection.rows if ev and ev.selection else []) if i < len(df)]
    if multiplo:
        return df.iloc[linhas]
    return df.iloc[linhas[0]] if linhas else None


def barra_acoes(prefixo: str, selecionado, rotulo_novo: str | None = None, pode_editar: bool = True):
    """Botões ➕ Novo / ✏️ Editar / 🗑️ Excluir. Editar e Excluir agem sobre a linha selecionada.
    pode_editar=False desativa só o Editar (ex.: várias linhas marcadas)."""
    cols = st.columns([1.3, 1, 1, 3] if rotulo_novo else [1, 1, 3])
    novo = False
    if rotulo_novo:
        novo = cols[0].button(f"➕ {rotulo_novo}", key=f"{prefixo}_novo", type="primary", width="stretch")
        cols = cols[1:]
    editar = cols[0].button("✏️ Editar", key=f"{prefixo}_editar", disabled=selecionado is None or not pode_editar,
                            width="stretch", help=None if pode_editar else "Marque só 1 linha para editar.")
    excluir = cols[1].button("🗑️ Excluir", key=f"{prefixo}_excluir", disabled=selecionado is None,
                             width="stretch")
    cols[2].caption("👆 Clique numa linha da tabela para editar ou excluir." if selecionado is None
                    else f"Selecionado: **{selecionado}**")
    return novo, editar, excluir


def status_validade(validade, obs=None) -> str:
    if pd.isna(validade):
        return "🔴 Vencido" if obs and "VENCID" in str(obs).upper() else "⚪ Sem data"
    dias = (pd.Timestamp(validade).date() - date.today()).days
    if dias < 0:
        return "🔴 Vencido"
    if dias <= 30:
        return "🟠 Vence em até 30 dias"
    if dias <= 60:
        return "🟡 Vence em até 60 dias"
    if dias <= 90:
        return "🔵 Vence em até 90 dias"
    return "🟢 No prazo"


__all__ = ["fmt_qtd"]
