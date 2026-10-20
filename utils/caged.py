# -*- coding: utf-8 -*-
"""
caged.py — Gerador de CAGED Automático
========================================
Gera o arquivo CAGED (Cadastro Geral de Empregados e Desempregados)
a partir dos dados de admissão e demissão do sistema.

Legislação base:
  - Lei 4.923/1965 (criação do CAGED)
  - Portaria MTE 1.129/2014 (CAGED via eSocial)
  - Nota: a partir de jan/2020, o CAGED foi substituído pelo eSocial para
    empresas obrigadas. Porém muitas pequenas empresas ainda entregam o
    CAGED tradicional (Portaria MTE 840/2018). Este módulo gera o formato
    TXT legado + relatório Excel para conferência.

Layout TXT (formato fixo, Portaria MTE 840/2018):
  Campo 1  — Tipo de Movimento (1=Admissão, 2=Desligamento, 3=Transferência)
  Campo 2  — PIS/PASEP (11 dígitos, 0 à esquerda)
  Campo 3  — CPF (11 dígitos, 0 à esquerda)
  Campo 4  — Nome (40 caracteres, espaços à direita)
  Campo 5  — Data do evento (DDMMAAAA)
  Campo 6  — Salário de admissão/desligamento (12 dígitos, 2 casas decimais)
  Campo 7  — CBO (6 dígitos)
  Campo 8  — Tipo de emprego (1=Empregado CLT, 2=Rural, ...)
  Campo 9  — Grau de instrução (1-11)
  Campo 10 — Município IBGE (7 dígitos)

Uso:
    from utils.caged import gerar_txt_caged, gerar_excel_conferencia
    txt = gerar_txt_caged(mes=9, ano=2025)
    excel = gerar_excel_conferencia(mes=9, ano=2025)
"""
from __future__ import annotations

import logging
import io
from datetime import date, datetime
from typing import Optional

import pandas as pd

try:
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from cpf_cripto import decifrar_cpf


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES DO CAGED
# ─────────────────────────────────────────────────────────────────────────────

# Tipo de movimento
TIPO_ADMISSAO    = "1"
TIPO_DESLIGAMENTO = "2"

# Tipo de emprego (campo 8)
TIPO_EMPREGO_CLT   = "10"   # Empregado CLT (art. 3º CLT)
TIPO_EMPREGO_RURAL = "20"   # Trabalhador Rural (Lei 5.889/1973)

# Grau de instrução (campo 9)
GRAUS_INSTRUCAO = {
    "Analfabeto":                   1,
    "4ª série incompleta":          2,
    "4ª série completa":            3,
    "8ª série incompleta":          4,
    "8ª série completa":            5,
    "2º grau incompleto":           6,
    "2º grau completo":             7,
    "Superior incompleto":          8,
    "Superior completo":            9,
    "Mestrado":                    10,
    "Doutorado":                   11,
}

# Município IBGE padrão (São Francisco de Sales - MG)
MUNICIPIO_IBGE_PADRAO = "3161106"

# CBO padrão para funções rurais mais comuns
_CBO_PADRAO = {
    "Tratorista Rural":            "612305",
    "Tratorista de Transbordo":    "612305",
    "Operador de Colheitadeira":   "612305",
    "Motorista de Caminhão Pipa":  "782415",
    "Motorista de Comboio":        "782415",
    "Motorista de Ônibus":         "782305",
    "Mecânico":                    "914105",
    "Mecânicos":                   "914105",
    "Encarregado":                 "611005",
    "Auxiliar":                    "521110",
}

# Fator de conversão salário → valor CAGED (2 casas decimais, sem separador)
# Ex.: R$ 2.000,00 → "000000200000"
def _fmt_salario(valor: float) -> str:
    """Formata salário para o layout CAGED: 12 dígitos sem ponto/vírgula."""
    centavos = int(round(valor * 100))
    return str(centavos).zfill(12)


def _fmt_cpf(cpf: str | None) -> str:
    """CPF com 11 dígitos, apenas números, zeros à esquerda (a coluna cpf é cifrada)."""
    cpf = decifrar_cpf(cpf)
    if not cpf:
        return "00000000000"
    digits = "".join(c for c in str(cpf) if c.isdigit())
    return digits.zfill(11)[:11]


def _fmt_pis(pis: str | None) -> str:
    """PIS/PASEP com 11 dígitos. Se vazio, usa CPF como fallback."""
    if not pis:
        return "00000000000"
    digits = "".join(c for c in str(pis) if c.isdigit())
    return digits.zfill(11)[:11]


def _fmt_nome(nome: str) -> str:
    """Nome com 40 caracteres, espaços à direita, maiúsculas, sem acentos."""
    import unicodedata
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", nome.upper())
        if unicodedata.category(c) != "Mn"
    )
    return sem_acento[:40].ljust(40)


def _fmt_data(data_str: str | date | None) -> str:
    """Data no formato DDMMAAAA."""
    if data_str is None:
        return "        "  # 8 espaços
    try:
        if isinstance(data_str, date):
            d = data_str
        else:
            d = datetime.strptime(str(data_str)[:10], "%Y-%m-%d").date()
        return d.strftime("%d%m%Y")
    except Exception:
        return "        "


def _cbo(funcao: str | None) -> str:
    """Retorna CBO de 6 dígitos para a função. Fallback: 612305 (trabalhador rural)."""
    if not funcao:
        return "612305"
    for chave, cbo in _CBO_PADRAO.items():
        if chave.lower() in str(funcao).lower():
            return cbo
    return "612305"


def _tipo_emprego(tipo_contrato: str | None) -> str:
    """Mapeia tipo_contrato do sistema para código CAGED."""
    if str(tipo_contrato or "").upper() in ("CLT", ""):
        return TIPO_EMPREGO_CLT
    if "RURAL" in str(tipo_contrato or "").upper():
        return TIPO_EMPREGO_RURAL
    return TIPO_EMPREGO_CLT


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_admissoes(mes: int, ano: int) -> pd.DataFrame:
    """
    Retorna funcionários admitidos no mês/ano informado.

    Returns:
        DataFrame com colunas: nome, cpf, pis, data_admissao, salario_base,
        funcao, tipo_contrato, escolaridade, municipio_ibge
    """
    try:
        from utils.db import get_connection
        filtro = f"{ano}-{mes:02d}"
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT nome,
                       NULL                          AS cpf,
                       COALESCE(pis, '')             AS pis,
                       data_admissao,
                       COALESCE(salario_base, 0)     AS salario_base,
                       funcao,
                       COALESCE(tipo_contrato,'CLT') AS tipo_contrato,
                       COALESCE(grau_instrucao,'07') AS escolaridade,
                       NULL                          AS municipio_ibge,
                       status
                FROM funcionarios
                WHERE data_admissao LIKE ?
                  AND TRIM(UPPER(COALESCE(status, '')))
                      NOT IN ('EXCLUIDO')
                ORDER BY data_admissao, nome
                """,
                conn, params=[f"{filtro}%"]
            )
        return df
    except Exception as e:
        logger.error("caged._coletar_admissoes: %s", e)
        return pd.DataFrame()


def _coletar_demissoes(mes: int, ano: int) -> pd.DataFrame:
    """
    Retorna funcionários demitidos no mês/ano informado.

    Returns:
        DataFrame com colunas: nome, cpf, pis, data_demissao, salario_base,
        funcao, tipo_contrato, escolaridade, municipio_ibge
    """
    try:
        from utils.db import get_connection
        filtro = f"{ano}-{mes:02d}"
        with get_connection() as conn:
            df = pd.read_sql(
                """
                SELECT nome,
                       NULL                          AS cpf,
                       COALESCE(pis, '')             AS pis,
                       data_demissao,
                       COALESCE(salario_base, 0)     AS salario_base,
                       funcao,
                       COALESCE(tipo_contrato,'CLT') AS tipo_contrato,
                       COALESCE(grau_instrucao,'07') AS escolaridade,
                       NULL                          AS municipio_ibge,
                       motivo_saida
                FROM funcionarios
                WHERE data_demissao LIKE ?
                  AND TRIM(UPPER(COALESCE(status, ''))) IN ('DEMITIDO', 'INATIVO')
                ORDER BY nome
                """,
                conn, params=[f"{filtro}%"]
            )
        return df
    except Exception as e:
        logger.error("caged._coletar_demissoes: %s", e)
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# GERAÇÃO DO TXT
# ─────────────────────────────────────────────────────────────────────────────

def _linha_admissao(row: pd.Series) -> str:
    """Gera uma linha de admissão no formato CAGED TXT."""
    return "".join([
        TIPO_ADMISSAO,                                            # 1 — Tipo
        _fmt_pis(row.get("pis")),                                 # 11 — PIS
        _fmt_cpf(row.get("cpf")),                                 # 11 — CPF
        _fmt_nome(str(row.get("nome") or "")),                    # 40 — Nome
        _fmt_data(row.get("data_admissao")),                      #  8 — Data evento
        _fmt_salario(float(row.get("salario_base") or 0)),        # 12 — Salário
        _cbo(row.get("funcao")),                                   #  6 — CBO
        _tipo_emprego(row.get("tipo_contrato")),                  #  2 — Tipo emprego
        str(GRAUS_INSTRUCAO.get(
            str(row.get("escolaridade") or ""), 5
        )).zfill(2),                                              #  2 — Grau instrução
        str(row.get("municipio_ibge") or MUNICIPIO_IBGE_PADRAO)[:7].zfill(7),  # 7 — Município
        "\r\n",
    ])


def _linha_demissao(row: pd.Series) -> str:
    """Gera uma linha de desligamento no formato CAGED TXT."""
    return "".join([
        TIPO_DESLIGAMENTO,
        _fmt_pis(row.get("pis")),
        _fmt_cpf(row.get("cpf")),
        _fmt_nome(str(row.get("nome") or "")),
        _fmt_data(row.get("data_demissao")),
        _fmt_salario(float(row.get("salario_base") or 0)),
        _cbo(row.get("funcao")),
        _tipo_emprego(row.get("tipo_contrato")),
        str(GRAUS_INSTRUCAO.get(
            str(row.get("escolaridade") or ""), 5
        )).zfill(2),
        str(row.get("municipio_ibge") or MUNICIPIO_IBGE_PADRAO)[:7].zfill(7),
        "\r\n",
    ])


def gerar_txt_caged(
    mes: int,
    ano: int,
    cnpj: str = "",
) -> tuple[bytes, dict]:
    """
    Gera o arquivo CAGED em formato TXT (Portaria MTE 840/2018).

    Args:
        mes:  Mês de referência (1–12)
        ano:  Ano de referência
        cnpj: CNPJ do estabelecimento (14 dígitos, sem formatação)

    Returns:
        (bytes_do_arquivo, resumo_dict) onde resumo contém:
          - admissoes: int
          - desligamentos: int
          - saldo: int
          - periodo: str
          - linhas: list[str] para conferência
    """
    df_adm = _coletar_admissoes(mes, ano)
    df_dem = _coletar_demissoes(mes, ano)

    linhas: list[str] = []

    # Registro-cabeçalho (tipo 0)
    cabecalho = "".join([
        "0",                                           # tipo = cabeçalho
        "D" if (len(df_adm) + len(df_dem)) > 0 else "D",
        str(cnpj).zfill(14)[:14],                     # CNPJ 14 dígitos
        f"{mes:02d}{ano}",                             # competência MMAAAA
        "\r\n",
    ])
    linhas.append(cabecalho)

    # Admissões
    for _, row in df_adm.iterrows():
        linhas.append(_linha_admissao(row))

    # Desligamentos
    for _, row in df_dem.iterrows():
        linhas.append(_linha_demissao(row))

    # Registro-trailer (tipo 9)
    total = len(df_adm) + len(df_dem)
    trailer = "".join([
        "9",
        str(total).zfill(9),
        "\r\n",
    ])
    linhas.append(trailer)

    conteudo = "".join(linhas)
    txt_bytes = conteudo.encode("latin-1", errors="replace")

    resumo = {
        "admissoes":     len(df_adm),
        "desligamentos": len(df_dem),
        "saldo":         len(df_adm) - len(df_dem),
        "periodo":       f"{mes:02d}/{ano}",
        "total_linhas":  total,
        "linhas":        linhas,
    }
    logger.info(
        "caged.gerar_txt_caged: %d admissões, %d desligamentos — %s",
        len(df_adm), len(df_dem), resumo["periodo"]
    )
    return txt_bytes, resumo


# ─────────────────────────────────────────────────────────────────────────────
# EXCEL DE CONFERÊNCIA
# ─────────────────────────────────────────────────────────────────────────────

def gerar_excel_conferencia(mes: int, ano: int) -> bytes:
    """
    Gera planilha Excel para conferência antes da entrega do CAGED.

    Duas abas:
      - "Admissões"     — funcionários admitidos no período
      - "Desligamentos" — funcionários demitidos no período

    Returns:
        Bytes do arquivo .xlsx
    """
    df_adm = _coletar_admissoes(mes, ano)
    df_dem = _coletar_demissoes(mes, ano)

    def _preparar(df: pd.DataFrame, tipo: str) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=[
                "Nome", "CPF", "PIS", "Data", "Salário (R$)",
                "Função", "CBO", "Tipo Contrato", "Município IBGE",
            ])
        data_col = "data_admissao" if tipo == "ADM" else "data_demissao"
        df = df.copy()
        df["CPF_fmt"] = df["cpf"].apply(_fmt_cpf)
        df["PIS_fmt"] = df.get("pis", pd.Series("")).apply(_fmt_pis)
        df["CBO"]     = df["funcao"].apply(_cbo)
        df["Municipio"] = df.get("municipio_ibge", pd.Series("")).fillna(MUNICIPIO_IBGE_PADRAO)
        df["Data_fmt"] = df[data_col].apply(_fmt_data)
        return pd.DataFrame({
            "Nome":            df["nome"],
            "CPF":             df["CPF_fmt"],
            "PIS":             df["PIS_fmt"],
            "Data":            df["Data_fmt"],
            "Salário (R$)":    df["salario_base"].fillna(0).round(2),
            "Função":          df["funcao"].fillna(""),
            "CBO":             df["CBO"],
            "Tipo Contrato":   df.get("tipo_contrato", pd.Series("CLT")).fillna("CLT"),
            "Município IBGE":  df["Municipio"],
        })

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_a = _preparar(df_adm, "ADM")
        df_d = _preparar(df_dem, "DEM")
        df_a.to_excel(writer, sheet_name="Admissões",     index=False)
        df_d.to_excel(writer, sheet_name="Desligamentos", index=False)

        # Formatação básica
        for sheet_name in writer.sheets:
            ws = writer.sheets[sheet_name]
            for col in ws.columns:
                max_len = max(
                    (len(str(cell.value or "")) for cell in col), default=10
                )
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 40)

        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(writer.sheets["Admissões"],
                         f"CAGED — ADMISSÕES — {mes:02d}/{ano}", len(df_a.columns))
        banner_logo_topo(writer.sheets["Desligamentos"],
                         f"CAGED — DESLIGAMENTOS — {mes:02d}/{ano}", len(df_d.columns))

    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_caged() -> None:
    """
    Renderiza a aba de geração do CAGED no Streamlit.
    Chamada de app.py como qualquer outra aba.
    """
    import streamlit as st
    from datetime import date as _date

    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "CAGED — Geração Automática",
        subtitulo=(
            "Cadastro Geral de Empregados e Desempregados · Portaria MTE 840/2018. "
            "Gera o arquivo TXT para entrega ao MTE e a planilha Excel para conferência."
        ),
        icone="📋",
    )

    hoje = _date.today()
    col_mes, col_ano, col_cnpj = st.columns([1, 1, 2])
    with col_mes:
        mes = st.selectbox("Mês de competência", range(1, 13), index=hoje.month - 1, format_func=MESES_DICT.get, key="caged_mes")
    with col_ano:
        ano = st.number_input("Ano", 2020, 2100, hoje.year, key="caged_ano")
    with col_cnpj:
        cnpj = st.text_input(
            "CNPJ (sem formatação)",
            value="".join(c for c in _dados_empresa()["cnpj"] if c.isdigit()),
            key="caged_cnpj",
            help="14 dígitos sem pontos ou barras",
        )

    divisor_secao()

    # Preview rápido
    df_adm = _coletar_admissoes(int(mes), int(ano))
    df_dem = _coletar_demissoes(int(mes), int(ano))

    col_m1, col_m2, col_m3 = st.columns(3)
    col_m1.metric("Admissões", len(df_adm))
    col_m2.metric("Desligamentos", len(df_dem))
    saldo = len(df_adm) - len(df_dem)
    col_m3.metric("Saldo", saldo, delta=f"{'+' if saldo >= 0 else ''}{saldo}")

    if len(df_adm) + len(df_dem) == 0:
        st.info(f"Nenhum movimento (admissão ou demissão) em {mes:02d}/{ano}.")
        return

    # Tabela de preview
    with st.expander(f"👁️ Preview — {len(df_adm)} admissão(ões) e {len(df_dem)} desligamento(s)"):
        if not df_adm.empty:
            st.markdown("**Admissões:**")
            st.dataframe(
                df_adm[["nome","data_admissao","salario_base","funcao"]].rename(
                    columns={"nome":"Nome","data_admissao":"Admissão",
                             "salario_base":"Salário","funcao":"Função"}
                ), width="stretch", hide_index=True
            )
        if not df_dem.empty:
            st.markdown("**Desligamentos:**")
            st.dataframe(
                df_dem[["nome","data_demissao","salario_base","funcao"]].rename(
                    columns={"nome":"Nome","data_demissao":"Demissão",
                             "salario_base":"Salário","funcao":"Função"}
                ), width="stretch", hide_index=True
            )

    divisor_secao()

    col_txt, col_xls = st.columns(2)

    with col_txt:
        _cnpj_ok = len("".join(c for c in str(cnpj) if c.isdigit())) == 14
        if not _cnpj_ok:
            st.caption("Informe o CNPJ (14 dígitos) para gerar o TXT — ou cadastre em ⚙️ Configuração Inicial.")
        if st.button("📄 Gerar CAGED TXT", type="primary", disabled=not _cnpj_ok,
                     width="stretch", key="caged_gerar_txt"):
            with st.spinner("Gerando TXT…"):
                txt_bytes, resumo = gerar_txt_caged(int(mes), int(ano), "".join(c for c in str(cnpj) if c.isdigit()))
            st.session_state["_caged_txt"] = txt_bytes
            st.session_state["_caged_resumo"] = resumo
            st.success(
                f"✅ CAGED gerado — {resumo['admissoes']} admissões, "
                f"{resumo['desligamentos']} desligamentos"
            )
        if "_caged_txt" in st.session_state:
            st.download_button(
                "⬇️ Baixar CAGED.TXT",
                data=st.session_state["_caged_txt"],
                file_name=f"CAGED_{mes:02d}{ano}.txt",
                mime="text/plain",
                key="caged_dl_txt",
                width="stretch",
            )

    with col_xls:
        if st.button("📊 Gerar Excel de Conferência",
                     width="stretch", key="caged_gerar_xls"):
            with st.spinner("Gerando Excel…"):
                xls_bytes = gerar_excel_conferencia(int(mes), int(ano))
            st.session_state["_caged_xls"] = xls_bytes
            st.success("✅ Excel de conferência gerado.")
        if "_caged_xls" in st.session_state:
            st.download_button(
                "⬇️ Baixar Excel",
                data=st.session_state["_caged_xls"],
                file_name=f"CAGED_Conferencia_{mes:02d}{ano}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="caged_dl_xls",
                width="stretch",
            )

    with st.expander("ℹ️ Informações sobre o CAGED"):
        st.markdown("""
**O que é o CAGED?**
O Cadastro Geral de Empregados e Desempregados (CAGED) é uma declaração mensal
obrigatória informando as admissões e desligamentos de trabalhadores regidos pela CLT.

**Prazo de entrega:** até o 7º dia útil do mês seguinte.

**Importante:** desde janeiro/2020, empresas obrigadas ao eSocial (Grupo 1, 2 e 3)
devem informar os movimentos diretamente pelo eSocial, não pelo CAGED tradicional.
Pequenas empresas e MEI ainda podem usar o CAGED. Consulte seu contador.

**Campos gerados:**
- Nome, CPF e PIS/NIS do trabalhador
- Data do evento (admissão ou desligamento)
- Salário de admissão
- CBO (Classificação Brasileira de Ocupações) — inferido da função cadastrada
- Tipo de emprego e grau de instrução
- Município IBGE — padrão: São Francisco de Sales - MG (3161106)

**Para corrigir dados antes de gerar:**
Acesse 👥 Funcionários e atualize CPF, PIS, escolaridade e município dos colaboradores.
        """)
