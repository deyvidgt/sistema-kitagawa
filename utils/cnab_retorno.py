# -*- coding: utf-8 -*-
"""
utils/cnab_retorno.py
=====================
Processa arquivo de retorno CNAB 240 enviado pelo banco após pagamento.
Lê segmentos A (crédito em conta) e extrai status de cada lançamento.
"""
from __future__ import annotations

import logging
import io
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

# ── Códigos de ocorrência CNAB 240 (padrão Febraban) ─────────────────────────
_OCORRENCIAS = {
    "00": ("✅ Crédito efetuado", "success"),
    "01": ("✅ Crédito efetuado", "success"),
    "02": ("⚠️ Crédito agendado", "warning"),
    "03": ("⚠️ Processado para crédito", "warning"),
    "AA": ("✅ Crédito efetuado", "success"),
    "AB": ("⚠️ Insuficiência de fundos", "error"),
    "AC": ("❌ Conta não encontrada", "error"),
    "AD": ("❌ Agência não encontrada", "error"),
    "AE": ("❌ Tipo de conta incorreto", "error"),
    "AF": ("❌ Conta encerrada", "error"),
    "AG": ("❌ Conta bloqueada", "error"),
    "AH": ("❌ Conta cancelada", "error"),
    "AI": ("⚠️ Cancelado pelo cliente", "warning"),
    "AJ": ("❌ CPF/CNPJ inválido", "error"),
    "BD": ("❌ Dados da ordem incorretos", "error"),
    "BE": ("❌ Tipo de serviço inválido", "error"),
    "BF": ("❌ CNPJ/CPF não cadastrado", "error"),
    "HA": ("✅ Lote encerrado", "success"),
    "HB": ("⚠️ Lote rejeitado — ver detalhe", "warning"),
    "HC": ("✅ Lote em processamento", "warning"),
}


def _val_cnab(raw: str) -> float:
    """Converte campo numérico CNAB (centavos) para float."""
    try:
        return int(raw.strip() or "0") / 100
    except Exception:
        return 0.0


def _nome_banco(codigo: str) -> str:
    bancos = {
        "001": "Banco do Brasil",
        "104": "Caixa Econômica Federal",
        "237": "Bradesco",
        "341": "Itaú",
        "033": "Santander",
        "260": "Nubank",
        "077": "Banco Inter",
    }
    return bancos.get(codigo.strip(), f"Banco {codigo.strip()}")


def processar_retorno(conteudo: bytes) -> dict:
    """
    Parseia arquivo CNAB 240 de retorno.
    Retorna dict com:
      - banco: str
      - data_arquivo: str
      - registros: list[dict] — um por segmento A
      - total_creditos: float
      - total_erros: float
      - total_registros: int
    """
    try:
        texto = conteudo.decode("latin-1", errors="replace")
    except Exception:
        texto = conteudo.decode("utf-8", errors="replace")

    linhas = texto.splitlines()
    if not linhas:
        return {"erro": "Arquivo vazio"}

    # Header do arquivo (linha 0, tipo 0)
    header = linhas[0] if linhas else ""
    banco_cod = header[0:3] if len(header) >= 3 else "000"
    banco_nome = _nome_banco(banco_cod)

    # Data do arquivo: posições 143-150 no header (DDMMAAAA)
    try:
        data_raw = header[143:151] if len(header) >= 151 else ""
        if len(data_raw) == 8 and data_raw.isdigit():
            data_arquivo = f"{data_raw[0:2]}/{data_raw[2:4]}/{data_raw[4:8]}"
        else:
            data_arquivo = date.today().strftime("%d/%m/%Y")
    except Exception:
        data_arquivo = date.today().strftime("%d/%m/%Y")

    registros = []
    total_creditos = 0.0
    total_erros = 0.0

    for linha in linhas:
        if len(linha) < 240:
            continue
        tipo_reg = linha[7:8]   # 0=header arq, 1=header lote, 3=detalhe, 5=trailer lote, 9=trailer arq
        segmento  = linha[13:14] if len(linha) > 13 else ""

        # Segmento A — crédito em conta corrente/poupança
        if tipo_reg == "3" and segmento == "A":
            nome_fav   = linha[73:93].strip()
            nr_doc     = linha[105:120].strip()
            # Valor: posições 119-132 (13 dígitos, centavos)
            valor_raw  = linha[119:132] if len(linha) >= 132 else "0"
            valor      = _val_cnab(valor_raw)
            # Ocorrência: posições 230-240
            ocorrencia = linha[230:232].strip() if len(linha) >= 232 else "??"
            desc_occ, status = _OCORRENCIAS.get(ocorrencia, (f"Código {ocorrencia}", "warning"))
            ok = status == "success"

            if ok:
                total_creditos += valor
            else:
                total_erros += valor

            # Banco/agência/conta destino
            banco_dest = linha[20:23].strip() if len(linha) >= 23 else ""
            agencia_dest = linha[23:28].strip() if len(linha) >= 28 else ""
            conta_dest   = linha[29:41].strip() if len(linha) >= 41 else ""

            registros.append({
                "Favorecido": nome_fav,
                "Nr Documento": nr_doc,
                "Banco": _nome_banco(banco_dest),
                "Agência": agencia_dest,
                "Conta": conta_dest,
                "Valor (R$)": valor,
                "Ocorrência": ocorrencia,
                "Status": desc_occ,
                "_ok": ok,
            })

    return {
        "banco": banco_nome,
        "data_arquivo": data_arquivo,
        "registros": registros,
        "total_creditos": total_creditos,
        "total_erros": total_erros,
        "total_registros": len(registros),
    }


def aba_cnab_retorno() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "CNAB 240 — Arquivo de Retorno",
        subtitulo="Processa o arquivo de retorno enviado pelo banco após o pagamento de salários.",
        icone="🏦",
    )
    painel_retorno()


def painel_retorno() -> None:
    """Conteúdo do retorno — também é a aba 📥 Retorno da tela CNAB."""
    try:
        from utils.download_utils import download_button as _dl
    except ImportError:
        _dl = st.download_button

    arquivo = st.file_uploader(
        "📤 Carregue o arquivo de retorno CNAB 240 enviado pelo banco",
        type=["txt", "ret", "RET", "TXT"],
        help="Arquivo enviado pelo banco confirmando os créditos processados",
        key="cnab_ret_upload",
    )

    if arquivo is None:
        st.info("ℹ️ Após processar a remessa no banco, você receberá um arquivo de retorno (.ret ou .txt). "
                "Carregue-o aqui para ver o status de cada pagamento.")
        return

    with st.spinner("Processando arquivo..."):
        try:
            resultado = processar_retorno(arquivo.read())
        except Exception as e:
            _exibir_erro(e, ctx="processar arquivo CNAB retorno")
            return

    if "erro" in resultado:
        st.error(f"❌ {resultado['erro']}")
        return

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    st.success(f"✅ Arquivo processado — {resultado['banco']} — {resultado['data_arquivo']}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total registros", resultado["total_registros"])
    c2.metric("Créditos efetuados", f"R$ {num_br(resultado['total_creditos'], ',.2f')}")
    c3.metric("Com erro/pendência", f"R$ {num_br(resultado['total_erros'], ',.2f')}")
    ok_count = sum(1 for r in resultado["registros"] if r["_ok"])
    c4.metric("Taxa de sucesso", f"{num_br(ok_count / max(resultado['total_registros'], 1) * 100, '.1f')}%")

    st.divider()

    if not resultado["registros"]:
        st.warning("Nenhum registro de crédito (segmento A) encontrado no arquivo.")
        return

    df = pd.DataFrame(resultado["registros"])

    # Filtro rápido
    filtro = st.radio("Filtrar", ["Todos", "✅ Sucesso", "❌ Erros"],
                      horizontal=True, key="cnab_ret_filtro")
    if filtro == "✅ Sucesso":
        df = df[df["_ok"]]
    elif filtro == "❌ Erros":
        df = df[~df["_ok"]]

    st.dataframe(
        df.drop(columns=["_ok"]).style.apply(
            lambda row: ["background-color: #d4edda" if row["_ok"] else "background-color: #f8d7da"
                         for _ in row] if "_ok" in row.index else [""] * len(row),
            axis=1,
        ) if "_ok" in df.columns else df.drop(columns=["_ok"], errors="ignore"),
        width="stretch",
        hide_index=True,
    )

    # Download Excel do retorno
    out = io.BytesIO()
    df.drop(columns=["_ok"], errors="ignore").to_excel(out, index=False, sheet_name="Retorno")
    _dl(
        "⬇️ Baixar relatório Excel",
        data=out.getvalue(),
        file_name=f"CNAB_Retorno_{date.today().isoformat()}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="cnab_ret_dl",
    )

    # Erros detalhados
    erros = [r for r in resultado["registros"] if not r["_ok"]]
    if erros:
        with st.expander(f"⚠️ {len(erros)} pagamento(s) com erro ou pendência"):
            for r in erros:
                st.warning(f"**{r['Favorecido']}** — {r['Status']} — {formatar_moeda(r['Valor (R$)'])}")
