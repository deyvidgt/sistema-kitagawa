"""Peças de tela usadas em vários módulos: avisos, campos, seletor de peça, tabelas e planilhas."""
import html
import io

import pandas as pd
import streamlit as st

from . import database as db
from .estoque_logica import (
    calcular_reposicao,
    fmt_qtd,
    nivel_percentual,
    numero_qtd,
    situacao,
    unidade_fracionada,
)
from .navegacao import ir_para
from .permissoes import pode_abrir
from .utils import scanner_botao


AZUL, VERDE, LARANJA, VERMELHO, AMARELO, CINZA = "#1e88e5", "#2e7d32", "#ef6c00", "#e53935", "#f9a825", "#78909c"


def cartoes(itens: list[tuple], cor: str = AZUL):
    """Fileira de cartões (valor grande + rótulo), o mesmo visual do Insumos/Lavoura (cópia: os módulos não se
    importam entre si). Cada item: (valor, rótulo[, cor[, ajuda ao passar o mouse]])."""
    html_cartoes = ""
    for item in itens:
        valor, rotulo, c, ajuda = (*item, None, None)[:4]
        c = c or cor
        dica = f" title='{html.escape(ajuda, quote=True)}'" if ajuda else ""
        html_cartoes += (
            f"<div{dica} style='flex:1;min-width:160px;padding:14px 10px;text-align:center;border-radius:10px;"
            f"border:1px solid rgba(128,128,128,.25);border-top:4px solid {c};background:{c}0f'>"
            f"<div style='font-family:Georgia,serif;font-size:1.6rem;font-weight:700;color:{c}'>"
            f"{html.escape(str(valor))}</div>"
            f"<div style='font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;opacity:.75'>"
            f"{html.escape(rotulo)}</div></div>")
    st.markdown(f"<div style='display:flex;flex-wrap:wrap;gap:12px;margin:8px 0 14px'>{html_cartoes}</div>",
                unsafe_allow_html=True)


ROTULOS_MOVIMENTO = {
    "📥 Entrada": db.ENTRADA,
    "📤 Saída": db.SAIDA,
    "⚖️ Ajuste de inventário": db.AJUSTE,
}
EMOJI_TIPO = {
    db.ENTRADA: "📥 Entrada",
    db.SAIDA: "📤 Saída",
    db.SAIDA_OS: "🔧 Saída O.S.",
    db.AJUSTE: "⚖️ Ajuste",
    db.ESTORNO: "↩️ Estorno",
    db.TRANSFERENCIA: "🔁 Transferência",
}
ROTULO_TRANSFERENCIA = "🔁 Transferência"
OUTRO_DESTINO = "➕ Outro…"
MOTIVOS_AJUSTE = ["Contagem física (inventário)", "Avaria / perda", "Correção de lançamento", "Devolução ao estoque", "Outro"]
SEM_VALOR = ""


# ---------------------------------------------------------------------------
# Utilidades de tela
# ---------------------------------------------------------------------------

def avisar(tipo, mensagem):
    """Mensagem que sobrevive ao st.rerun() e aparece no topo da próxima tela."""
    st.session_state["_aviso"] = (tipo, mensagem)


def mostrar_aviso():
    aviso = st.session_state.pop("_aviso", None)
    if not aviso:
        return
    tipo, mensagem = aviso
    getattr(st, tipo, st.info)(mensagem)
    if tipo == "success":
        st.toast(mensagem, icon="✅")


def formatar_data(valor, com_hora=True):
    data = pd.to_datetime(valor, errors="coerce")
    if pd.isna(data):
        return "—"
    return data.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")


def rotulo_peca(linha):
    return f"{linha['Nome']}  ·  {linha['Codigo']}  (saldo {fmt_qtd(linha['Quantidade_Atual'], linha['Unidade'])})"


def fmt_delta(valor):
    """Variação com sinal: +2,5 · -3 · 0."""
    valor = numero_qtd(valor)
    return ("+" if valor > 0 else "") + fmt_qtd(valor)


def campo_qtd(alvo, rotulo, unidade, valor=1, minimo=0, key=None, help=None):
    """Caixa de quantidade: aceita vírgula só nas unidades a granel (L, kg, m); peças contadas são inteiras."""
    if unidade_fracionada(unidade):
        return alvo.number_input(rotulo, min_value=float(minimo), value=max(float(valor), float(minimo)), step=0.5,
                                 format="%.2f", key=key, help=help)
    return alvo.number_input(rotulo, min_value=int(minimo), value=max(int(round(float(valor))), int(minimo)), step=1,
                             key=key, help=help)


def seletor_peca(chave, df_pecas, rotulo="Peça", chave_preenchimento=None):
    """Caixa de seleção com busca por digitação + leitura por câmera."""
    codigos = df_pecas["Codigo"].astype(str).tolist()
    por_codigo = {str(c).upper(): c for c in codigos}
    rotulos = {str(l["Codigo"]): rotulo_peca(l) for _, l in df_pecas.iterrows()}

    if chave_preenchimento and st.session_state.get(chave_preenchimento):
        codigo = por_codigo.get(str(st.session_state.pop(chave_preenchimento)).upper())
        if codigo:
            st.session_state[chave] = codigo

    chave_scan = f"{chave}_scan"
    chave_desconhecido = f"{chave}_nao_encontrado"
    scanner_botao(chave_scan, rotulo="📷 Ler código de barras com a câmera")
    lido = st.session_state.pop(chave_scan, None)
    if lido:
        codigo = por_codigo.get(str(lido).strip().upper())
        if codigo:
            st.session_state[chave] = codigo
            st.session_state.pop(chave_desconhecido, None)
        else:
            st.session_state[chave_desconhecido] = str(lido).strip().upper()
    if st.session_state.get(chave):
        st.session_state.pop(chave_desconhecido, None)  # escolheu uma peça: some o aviso
    if st.session_state.get(chave_desconhecido):
        atalho_cadastrar(st.session_state[chave_desconhecido], chave, voltar_para=chave_preenchimento and "movimentar")

    return st.selectbox(
        rotulo,
        codigos,
        index=None,
        key=chave,
        format_func=lambda c: rotulos.get(c, c),
        placeholder="Digite parte do nome ou do código para procurar…",
    )


def calcular_reposicao_configurada(df_pecas, fornecedores, cfg):
    dias = max(int(cfg["dias_consumo"]), 1)
    return calcular_reposicao(
        df_pecas, db.consumo_por_peca(dias), fornecedores, dias_consumo=dias,
        margem_dias=int(cfg["margem_seguranca_dias"]), prazo_padrao=int(cfg["prazo_padrao_dias"]),
        em_pedido=db.em_pedido_por_peca(),
    )


def atalho_cadastrar(codigo, chave, voltar_para=None):
    """Aviso de código não cadastrado com botão que abre o cadastro já com o código preenchido."""
    aviso, botao = st.columns([3, 1.3], vertical_alignment="center")
    aviso.warning(f"O código **{codigo}** não está cadastrado.")
    if pode_abrir("cadastro"):
        if botao.button("➕ Cadastrar esta peça", key=f"{chave}_cadastrar", type="primary", width="stretch"):
            st.session_state.pop(f"{chave}_nao_encontrado", None)
            if voltar_para:
                st.session_state["cad_voltar"] = voltar_para
            else:
                st.session_state.pop("cad_voltar", None)
            ir_para("cadastro", cad_codigo_prefill=codigo)
    else:
        botao.caption("Peça ao almoxarifado para cadastrar esta peça.")


def campo_almoxarifado(chave, rotulo="Em qual almoxarifado?", alvo=st):
    """Onde o lançamento acontece. None sem almoxarifados; a cidade escolhida no topo; ou pergunta (topo em 'Todos')."""
    locais = db.obter_almoxarifados()
    if not locais:
        return None
    atual = db.almoxarifado_atual()
    if atual in locais:
        alvo.caption(f"📍 Lançamento em **{atual}** (para mudar, troque no topo da tela).")
        return atual
    return alvo.selectbox(rotulo, locais, key=chave, format_func=lambda l: f"📍 {l}")


def campo_destino(alvo, chave):
    """Fazenda / setor que recebeu a peça (lista de Configurações, ou digita um novo)."""
    destinos = db.obter_lista("destinos")
    if not destinos:
        return alvo.text_input("Fazenda / setor de destino (opcional)", key=chave, placeholder="Ex.: COLHEITA, MECÂNICA").strip().upper()
    escolha = alvo.selectbox("Fazenda / setor de destino", [SEM_VALOR] + destinos + [OUTRO_DESTINO], key=chave,
                             format_func=lambda x: x or "— não informado —")
    if escolha == OUTRO_DESTINO:
        return alvo.text_input("Qual fazenda / setor?", key=f"{chave}_novo").strip().upper()
    return escolha


def mapa_maquinas_por_peca():
    compat = db.obter_compatibilidade()
    if compat.empty:
        return {}
    compat["Codigo"] = compat["Codigo"].astype(str).str.upper()
    return compat.groupby("Codigo")["Maquina"].apply(list).to_dict()


def baixar_excel(abas):
    """`abas`: {nome_aba: DataFrame} -> bytes de um .xlsx."""
    saida = io.BytesIO()
    with pd.ExcelWriter(saida, engine="openpyxl") as escritor:
        for nome, df in abas.items():
            df.to_excel(escritor, sheet_name=nome[:31], index=False)
    return saida.getvalue()


def tabela_pecas_para_exibir(df):
    tabela = pd.DataFrame(
        {
            "Situação": [situacao(a, m) for a, m in zip(df["Quantidade_Atual"], df["Quantidade_Minima"])],
            "Código": df["Codigo"],
            "Peça": df["Nome"],
            "Marca": df["Marca"],
            "Categoria": df["Categoria"],
            "Local": df["Localizacao"],
            "Saldo": df["Quantidade_Atual"],
            "Mínimo": df["Quantidade_Minima"],
            "Un.": df["Unidade"],
            "Nível": [nivel_percentual(a, mi, ma) for a, mi, ma in zip(df["Quantidade_Atual"], df["Quantidade_Minima"], df["Estoque_Maximo"])],
            "Custo médio": df["Custo_Unitario"],
            "Valor em estoque": df["Valor_Total"],
        }
    )
    if "Por_Almoxarifado" in df.columns:
        tabela.insert(tabela.columns.get_loc("Un.") + 1, "Por almoxarifado", df["Por_Almoxarifado"].values)
    return tabela


CONFIG_TABELA_PECAS = {
    "Nível": st.column_config.ProgressColumn("Nível", help="Quanto do estoque ideal está ocupado", min_value=0, max_value=100, format="%d%%"),
    "Custo médio": st.column_config.NumberColumn("Custo médio", format="R$ %.2f"),
    "Valor em estoque": st.column_config.NumberColumn("Valor em estoque", format="R$ %.2f"),
    "Saldo": st.column_config.NumberColumn("Saldo", format="%g"),
    "Mínimo": st.column_config.NumberColumn("Mínimo", format="%g"),
}
