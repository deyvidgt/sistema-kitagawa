# -*- coding: utf-8 -*-
"""
utils/cnab.py
=============
CNAB 240/150 — arquivo bancário para crédito de salários em lote.
Suporta layout Banco do Brasil (001), Itaú (341), Bradesco (237), Caixa (104).
"""
from __future__ import annotations

import logging
import io
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda
except ImportError:
    from db import get_connection
    from formatadores import formatar_moeda


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

logger = logging.getLogger(__name__)

_BANCOS = {
    "001": "Banco do Brasil",
    "104": "Caixa Econômica Federal",
    "237": "Bradesco",
    "341": "Itaú",
}


def _valor_cnab(valor: float, decimais: int = 2, tamanho: int = 15) -> str:
    cents = int(round(valor * (10 ** decimais)))
    return str(cents).zfill(tamanho)


def _data_cnab(today: Optional[date] = None) -> str:
    d = today or date.today()
    return d.strftime("%d%m%Y")


def _hora_cnab() -> str:
    from datetime import datetime
    return datetime.now().strftime("%H%M%S")


def gerar_cnab240(
    funcionarios: pd.DataFrame,
    banco: str,
    agencia_empresa: str,
    conta_empresa: str,
    cnpj_empresa: str,
    nome_empresa: str,
    mes: int,
    ano: int,
) -> str:
    """
    Gera arquivo CNAB 240 simplificado para crédito em conta.
    Cada linha tem exatamente 240 caracteres.
    """
    linhas: list[str] = []
    hoje = date(ano, mes, 1)
    seq_reg = 1

    # ── Header de arquivo (registro tipo 0) ───────────────────────────────────
    h = (
        f"{banco:>3}"           # banco 001
        f"{'0000':>4}"          # lote (arquivo)
        f"0"                    # tipo 0=header
        f"{' ' * 9}"            # uso FEBRABAN
        f"2"                    # inscrição empresa (2=CNPJ)
        f"{''.join(filter(str.isdigit, cnpj_empresa))[:14]:>14}"
        f"{agencia_empresa[:5]:>5}"
        f"{'0':>1}"             # dígito agência
        f"{conta_empresa[:12]:>12}"
        f"{'0':>1}"             # dígito conta
        f"{'0':>1}"             # dígito ag+conta
        f"{nome_empresa[:30]:<30}"
        f"{'KITAGAWA SISTEMA RH':<30}"
        f"{'':>10}"             # reservado
        f"1"                    # código remessa/retorno
        f"{_data_cnab(hoje):>8}"
        f"{_hora_cnab():>6}"
        f"{'1':>6}"             # nº sequencial
        f"{'080':>3}"           # versão layout
        f"{'01800':>5}"         # densidade gravação
        f"{' ' * 20}"           # reservado banco
        f"{' ' * 20}"           # reservado empresa
        f"{' ' * 29}"           # uso FEBRABAN
    )
    linhas.append(h[:240])

    lote = 1
    seq_det = 1

    # ── Header do lote (registro tipo 1) ─────────────────────────────────────
    hl = (
        f"{banco:>3}"
        f"{lote:04d}"
        f"1"                    # tipo 1=header lote
        f"C"                    # operação C=crédito
        f"20"                   # serviço: 20=pagamento salários
        f"01"                   # forma: 01=crédito em conta
        f"{'040':>3}"           # versão layout lote
        f" "                    # uso FEBRABAN
        f"2"                    # CNPJ empresa
        f"{''.join(filter(str.isdigit, cnpj_empresa))[:14]:>14}"
        f"{agencia_empresa[:5]:>5}"
        f"{'0':>1}"
        f"{conta_empresa[:12]:>12}"
        f"{'0':>1}"
        f"{'0':>1}"
        f"{nome_empresa[:30]:<30}"
        f"{'PAGAMENTO DE SALARIOS':<40}"
        f"{'':>10}"             # rua
        f"{'':>5}"              # número
        f"{'':>15}"             # complemento
        f"{'':>20}"             # cidade
        f"{'':>2}"              # UF
        f"{'':>8}"              # CEP
        f"{_data_cnab(hoje):>8}"
        f"{'0':>8}"             # data crédito
        f"{'0':>8}"             # data débito
        f"{' ' * 33}"
    )
    linhas.append(hl[:240])

    for _, row in funcionarios.iterrows():
        nome_func = str(row.get("nome", ""))[:30]
        salario   = float(row.get("salario_base", 0))
        agencia_f = str(row.get("agencia", "0001"))[:5]
        conta_f   = str(row.get("conta", ""))[:12]
        banco_f   = str(row.get("banco_codigo", banco))[:3]

        # ── Segmento A ────────────────────────────────────────────────────────
        sa = (
            f"{banco:>3}"
            f"{lote:04d}"
            f"3"                    # tipo 3=detalhe
            f"{seq_det:05d}"
            f"A"                    # segmento A
            f"0"                    # mov: 0=inclusão
            f"00"                   # câmara: 00=TED/DOC/CC
            f"{banco_f:>3}"
            f"{agencia_f:>5}"
            f"{'0':>1}"
            f"{conta_f:>12}"
            f"{'0':>1}"
            f"{'0':>1}"
            f"{nome_func:<30}"
            f"{'':>20}"            # documento
            f"{_data_cnab(today=hoje):>8}"
            f"BRL"
            f"{'0':>15}"           # qtd moeda
            f"{_valor_cnab(salario, 2, 15):>15}"
            f"{'0':>20}"           # nº doc empresa
            f"{'0':>8}"            # data confirmação
            f"{'0':>15}"           # tx efetiva
            f"{'0':>15}"           # soma partes
            f"{'0':>1}"            # aviso
            f"{' ' * 10}"
        )
        linhas.append(sa[:240])
        seq_det += 1

        # ── Segmento B ────────────────────────────────────────────────────────
        cpf_dig = "".join(filter(str.isdigit, str(row.get("cpf", ""))))
        sb = (
            f"{banco:>3}"
            f"{lote:04d}"
            f"3"
            f"{seq_det:05d}"
            f"B"
            f"0"
            f"{'0':>2}"             # tipo inscrição: 01=CPF
            f"01"
            f"{cpf_dig[:14]:>14}"
            f"{'':>32}"             # logradouro
            f"{'':>5}"              # número
            f"{'':>15}"             # complemento
            f"{'':>20}"             # bairro
            f"{'':>20}"             # cidade
            f"{'':>8}"              # CEP
            f"{'':>2}"              # UF
            f"{'0':>15}"            # valor imposto
            f"{'0':>15}"            # IR
            f"{'0':>15}"            # ISS
            f"{'0':>15}"            # IOF
            f"{'0':>15}"            # outras deduções
            f"{'':>9}"
        )
        linhas.append(sb[:240])
        seq_det += 1

    # ── Trailer do lote ───────────────────────────────────────────────────────
    qtd_det = seq_det - 1
    qtd_reg  = qtd_det + 2  # header + trailer do lote + detalhes
    tl = (
        f"{banco:>3}"
        f"{lote:04d}"
        f"5"
        f"{' ' * 9}"
        f"{qtd_reg:06d}"
        f"{0:06d}"
        f"{0:017d}"
        f"{0:017d}"
        f"{0:017d}"
        f"{' ' * 8}"
        f"{' ' * 117}"
    )
    linhas.append(tl[:240])

    # ── Trailer do arquivo ───────────────────────────────────────────────────
    qtd_total = len(linhas) + 1
    ta = (
        f"{banco:>3}"
        f"{'9999':>4}"
        f"9"
        f"{' ' * 9}"
        f"{lote:06d}"
        f"{qtd_total:06d}"
        f"{' ' * 205}"
        f"{0:06d}"
    )
    linhas.append(ta[:240])

    return "\r\n".join(linhas)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_cnab() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "CNAB — Pagamento de Salários",
        subtitulo="Gera a remessa para pagar os salários em lote e lê o retorno do banco com o resultado.",
        icone="💳",
    )

    tab_rem, tab_ret = st.tabs(["📤 Remessa — gerar arquivo", "📥 Retorno — resultado do banco"])
    with tab_rem:
        _painel_remessa()
    with tab_ret:  # era a tela separada "CNAB Retorno"
        try:
            from utils.cnab_retorno import painel_retorno
        except ImportError:
            from cnab_retorno import painel_retorno
        painel_retorno()


def _painel_remessa() -> None:
    st.info("ℹ️ Preencha os dados bancários da empresa e verifique as contas dos funcionários antes de gerar o arquivo.")

    c1, c2, c3 = st.columns(3)
    with c1:
        banco = st.selectbox("Banco da empresa", list(_BANCOS.keys()),
                             format_func=lambda k: f"{k} — {_BANCOS[k]}", key="cnab_banco")
    with c2:
        mes = st.selectbox("Competência — Mês", range(1, 13), index=date.today().month - 1,
                           format_func=MESES_DICT.get, key="cnab_mes")
    with c3:
        ano = st.number_input("Ano", value=date.today().year, step=1, key="cnab_ano")

    c4, c5, c6, c7 = st.columns(4)
    with c4:
        agencia = st.text_input("Agência", placeholder="0001", key="cnab_agencia")
    with c5:
        conta = st.text_input("Conta corrente", placeholder="123456", key="cnab_conta")
    with c6:
        cnpj_emp = st.text_input("CNPJ empresa", value=_dados_empresa()["cnpj"], key="cnab_cnpj")
    with c7:
        nome_emp = st.text_input("Nome empresa", value=_dados_empresa()["nome"], key="cnab_nome")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT nome, cpf, COALESCE(salario_base, 0) AS salario_base,
                          agencia_banco AS agencia, conta_banco AS conta,
                          banco_codigo
                   FROM funcionarios WHERE status = 'Ativo' ORDER BY nome""",
                conn,
            )
    except Exception:
        try:
            with get_connection() as conn:
                df = pd.read_sql(
                    "SELECT nome, cpf, COALESCE(salario_base,0) AS salario_base FROM funcionarios WHERE status='Ativo'",
                    conn,
                )
        except Exception:
            df = pd.DataFrame()

    if df.empty:
        st.info("Sem funcionários ativos.")
        return

    st.markdown(f"**{len(df)} funcionários** | Total folha: **{formatar_moeda(df['salario_base'].sum())}**")

    if st.button("⚙️ Gerar Arquivo CNAB 240", type="primary", key="cnab_gerar"):
        if not agencia or not conta or not cnpj_emp or not nome_emp:
            st.error("Preencha todos os dados bancários da empresa.")
        else:
            try:
                conteudo = gerar_cnab240(
                    funcionarios=df, banco=banco,
                    agencia_empresa=agencia, conta_empresa=conta,
                    cnpj_empresa=cnpj_emp, nome_empresa=nome_emp,
                    mes=int(mes), ano=int(ano),
                )
                st.session_state["_cnab_arq"] = conteudo.encode("utf-8")
                st.success(f"✅ Arquivo CNAB 240 gerado — {len(conteudo.splitlines())} linhas")
            except Exception as e:
                st.error(f"❌ Erro: {e}")
                logger.exception("gerar_cnab240: %s", e)

    if "_cnab_arq" in st.session_state:
        try:
            from utils.download_utils import download_button as _dl
        except ImportError:
            from download_utils import download_button as _dl
        _dl(
            "⬇️ Baixar CNAB 240",
            data=st.session_state["_cnab_arq"],
            file_name=f"CNAB240_salarios_{mes:02d}{ano}.rem",
            mime="text/plain",
            key="cnab_dl",
        )
