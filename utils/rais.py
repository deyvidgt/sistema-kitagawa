# -*- coding: utf-8 -*-
"""
utils/rais.py
=============
RAIS — Relação Anual de Informações Sociais (MTE / SPPE).
Gera arquivo GDRAIS Genérico (tab-delimitado) + Excel de revisão.
Prazo: até último dia útil de março do ano seguinte.
"""
from __future__ import annotations

import logging
import io
import unicodedata
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.formatadores import formatar_cpf
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from db import get_connection
    from formatadores import formatar_cpf
    from cpf_cripto import decifrar_cpf

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")


try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    from db_config import dados_empresa as _dados_empresa

logger = logging.getLogger(__name__)

# ── Tabelas de referência ─────────────────────────────────────────────────────

_GRAU_INSTRUCAO = {
    "01": "Analfabeto",
    "02": "Até 5ª incompleto",
    "03": "5ª completo fundamental",
    "04": "6ª a 9ª fundamental",
    "05": "Fund. completo",
    "06": "Médio incompleto",
    "07": "Médio completo",
    "08": "Superior incompleto",
    "09": "Superior completo",
    "10": "Mestrado",
    "11": "Doutorado",
}

_RACA_COR = {
    "1": "Indígena",
    "2": "Branca",
    "4": "Preta",
    "6": "Amarela",
    "8": "Parda",
    "9": "Não Informado",
}

_TIPO_VINCULO = {
    "10": "CLT — Prazo Indeterminado",
    "15": "CLT — Prazo Determinado",
    "25": "Contrato de Aprendizagem",
    "35": "Trabalho Temporário",
    "60": "Contrato de Estágio",
    "70": "Contrato de Parceria",
    "90": "Outros",
}

_CAUSA_DESLIGAMENTO = {
    "00": "Não houve desligamento",
    "10": "Demissão sem justa causa",
    "11": "Pedido de demissão",
    "12": "Demissão por justa causa",
    "20": "Término do contrato",
    "21": "Término do contrato p/ rescisão antecipada",
    "30": "Transferência de empregado",
    "40": "Aposentadoria",
    "99": "Outros",
}


def _limpar(txt: str, max_len: int = 40) -> str:
    """Remove acentos, limita tamanho, uppercase para GDRAIS."""
    txt = (txt or "").strip()
    txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode("ascii")
    return txt[:max_len].upper()


def _data_rais(dt: Optional[str]) -> str:
    """Converte 'YYYY-MM-DD' → 'DDMMAAAA' para GDRAIS."""
    if not dt:
        return ""
    try:
        d = date.fromisoformat(str(dt)[:10])
        return d.strftime("%d%m%Y")
    except Exception:
        return ""


def _cpf_limpo(cpf: str) -> str:
    import re
    return re.sub(r"\D", "", cpf or "")


def _cpf_trab(cpf: str) -> str:
    """CPF do trabalhador decifrado e reduzido a dígitos (a coluna cpf é cifrada)."""
    import re
    return re.sub(r"\D", "", decifrar_cpf(cpf) or "")


def _pis_limpo(pis: str) -> str:
    import re
    return re.sub(r"\D", "", pis or "").zfill(11)


def carregar_vinculos(ano_base: int) -> pd.DataFrame:
    """Retorna DataFrame com todos os vínculos ativos no ano_base."""
    try:
        with get_connection() as conn:
            # O cadastro não tem coluna 'sexo' em todo banco — sem ela, cai no padrão 'M'
            _cols = [r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()]
            _sexo = "COALESCE(sexo, 'M')" if "sexo" in _cols else "'M'"
            # Todos que foram admitidos até 31/dez do ano ou não desligados antes
            rows = conn.execute(f"""
                SELECT
                    nome,
                    cpf,
                    COALESCE(pis_pasep, '') AS pis_pasep,
                    COALESCE(data_admissao, '') AS data_admissao,
                    COALESCE(data_demissao, '') AS data_demissao,
                    COALESCE(salario_base, 0) AS salario_base,
                    COALESCE(cbo, '515110') AS cbo,
                    COALESCE(pcd, 0) AS pcd,
                    COALESCE(tipo_cota, '') AS tipo_cota,
                    {_sexo} AS sexo,
                    status
                FROM funcionarios
                WHERE (
                    data_admissao <= ? AND (
                        status = 'Ativo'
                        OR (status = 'Demitido' AND (data_demissao IS NULL OR data_demissao >= ?))
                    )
                )
                ORDER BY nome
            """, (f"{ano_base}-12-31", f"{ano_base}-01-01")).fetchall()
            cols = ["nome", "cpf", "pis_pasep", "data_admissao", "data_demissao",
                    "salario_base", "cbo", "pcd", "tipo_cota", "sexo", "status"]
            return pd.DataFrame(rows, columns=cols)
    except Exception as e:
        logger.error("Erro ao carregar vínculos RAIS: %s", e)
        return pd.DataFrame()


def gerar_rais_excel(df: pd.DataFrame, cnpj_empresa: str, ano_base: int,
                     municipio_ibge: str, grau_instrucao_padrao: str,
                     raca_padrao: str, tipo_vinculo_padrao: str) -> bytes:
    """Gera Excel de revisão com todos os campos RAIS."""
    rows = []
    for _, r in df.iterrows():
        desligado = bool(r["data_demissao"]) and r["status"] == "Demitido"
        sexo_cod = "3" if str(r.get("sexo", "M")).upper() in ("F", "FEMININO") else "1"
        rows.append({
            "CNPJ Estabelecimento": _cpf_limpo(cnpj_empresa)[:14],
            "CPF": _cpf_trab(str(r["cpf"])),
            "PIS/PASEP": _pis_limpo(str(r["pis_pasep"])),
            "Nome": r["nome"],
            "Sexo (1=M 3=F)": sexo_cod,
            "Raça/Cor": raca_padrao,
            "Grau Instrução": grau_instrucao_padrao,
            "CBO": str(r["cbo"])[:6].ljust(6, "0"),
            "Município IBGE": municipio_ibge or "3550308",
            "Data Admissão": _data_rais(r["data_admissao"]),
            "Data Desligamento": _data_rais(r["data_demissao"]) if desligado else "",
            "Causa Desligamento": "10" if desligado else "00",
            "Tipo Vínculo": tipo_vinculo_padrao,
            "Horas Semana": 44,
            "Salário Dez/Ref": round(float(r["salario_base"]), 2),
            "PCD (0=Não 1=Sim)": int(r["pcd"] or 0),
            "Status": r["status"],
        })

    out = io.BytesIO()
    _sheet = f"RAIS {ano_base}"
    _df_rais = pd.DataFrame(rows)
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        _df_rais.to_excel(writer, index=False, sheet_name=_sheet)
        try:
            from utils.excel_helpers import banner_logo_topo
        except ImportError:
            from excel_helpers import banner_logo_topo
        banner_logo_topo(writer.sheets[_sheet], f"RAIS {ano_base} — KITAGAWA",
                         max(len(_df_rais.columns), 1))
    return out.getvalue()


def gerar_rais_txt(df: pd.DataFrame, cnpj_empresa: str, razao_social: str,
                   ano_base: int, municipio_ibge: str,
                   grau_instrucao_padrao: str, raca_padrao: str,
                   tipo_vinculo_padrao: str) -> str:
    """
    Gera arquivo GDRAIS Genérico (tab-delimitado).
    Linha tipo "00" = estabelecimento; tipo "10" = vínculo.
    """
    lines: list[str] = []
    cnpj = _cpf_limpo(cnpj_empresa)[:14]

    # Registro 00 — Estabelecimento
    lines.append("\t".join([
        "00",
        cnpj,
        _limpar(razao_social),
        str(ano_base),
        municipio_ibge or "3550308",
    ]))

    # Registro 10 — Um por vínculo
    for _, r in df.iterrows():
        desligado = bool(r["data_demissao"]) and r["status"] == "Demitido"
        sexo_cod = "3" if str(r.get("sexo", "M")).upper() in ("F", "FEMININO") else "1"
        sal = f"{float(r['salario_base']):.2f}".replace(".", "").zfill(12)
        lines.append("\t".join([
            "10",
            cnpj,
            _cpf_trab(str(r["cpf"])),
            _pis_limpo(str(r["pis_pasep"])),
            _limpar(str(r["nome"])),
            sexo_cod,
            raca_padrao,
            grau_instrucao_padrao,
            municipio_ibge or "3550308",
            str(r["cbo"])[:6].ljust(6, "0"),
            _data_rais(r["data_admissao"]),
            _data_rais(r["data_demissao"]) if desligado else "",
            "10" if desligado else "00",
            tipo_vinculo_padrao,
            "44",
            sal,
            str(int(r["pcd"] or 0)),
        ]))

    # Registro 99 — Trailer
    lines.append(f"99\t{len(df)}\t{cnpj}")

    return "\r\n".join(lines)


def aba_rais() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "RAIS — Relação Anual de Informações Sociais",
        subtitulo="Gera arquivo GDRAIS Genérico (tab-delimitado) + Excel de revisão. Prazo: último dia útil de março.",
        icone="📋",
    )

    try:
        from utils.download_utils import download_button as _dl
    except ImportError:
        _dl = st.download_button

    ano_atual = date.today().year
    c1, c2 = st.columns(2)
    with c1:
        ano_base = int(st.number_input("Ano-base (ano da RAIS)", value=ano_atual - 1,
                                        min_value=2015, max_value=ano_atual, step=1, key="rais_ano"))
    with c2:
        cnpj_emp = st.text_input("CNPJ do estabelecimento", value=_dados_empresa()["cnpj"], placeholder="00.000.000/0001-00",
                                  key="rais_cnpj")

    c3, c4 = st.columns(2)
    with c3:
        razao = st.text_input("Razão social", value=_dados_empresa()["nome"], key="rais_razao")
    with c4:
        municipio = st.text_input("Município IBGE (7 dígitos)",
                                   value="3550308", help="Ex: 3550308 = São Paulo",
                                   key="rais_municipio")

    st.divider()
    c5, c6, c7 = st.columns(3)
    with c5:
        grau = st.selectbox("Grau instrução padrão",
                             list(_GRAU_INSTRUCAO.keys()),
                             index=6,
                             format_func=lambda k: f"{k} — {_GRAU_INSTRUCAO[k]}",
                             key="rais_grau")
    with c6:
        raca = st.selectbox("Raça/cor padrão",
                             list(_RACA_COR.keys()),
                             index=list(_RACA_COR.keys()).index("9"),
                             format_func=lambda k: f"{k} — {_RACA_COR[k]}",
                             key="rais_raca")
    with c7:
        vinculo = st.selectbox("Tipo vínculo padrão",
                                list(_TIPO_VINCULO.keys()),
                                format_func=lambda k: f"{k} — {_TIPO_VINCULO[k]}",
                                key="rais_vinculo")

    st.info("ℹ️ Os campos Grau Instrução, Raça/Cor e Tipo Vínculo usam valor padrão para todos os funcionários. "
            "Ajuste individualmente no Excel antes de importar no GDRAIS.")

    if not cnpj_emp:
        st.warning("⚠️ Informe o CNPJ para gerar os arquivos.")
        return

    df = carregar_vinculos(ano_base)
    if df.empty:
        st.warning(f"Nenhum funcionário com vínculo ativo em {ano_base}.")
        return

    st.success(f"✅ {len(df)} vínculo(s) encontrado(s) para {ano_base}.")

    # Preview
    with st.expander(f"👁️ Prévia dos vínculos ({len(df)} registros)", expanded=False):
        st.dataframe(df[["nome", "data_admissao", "data_demissao", "salario_base", "status"]],
                     width="stretch", hide_index=True)

    col_xl, col_txt = st.columns(2)

    with col_xl:
        if st.button("📊 Gerar Excel de Revisão", width="stretch", key="rais_btn_xl"):
            try:
                xls = gerar_rais_excel(df, cnpj_emp, ano_base, municipio, grau, raca, vinculo)
                _dl("⬇️ Baixar RAIS Excel",
                    data=xls,
                    file_name=f"RAIS_{ano_base}_revisao.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="rais_dl_xl")
            except Exception as e:
                _exibir_erro(e, ctx="gerar Excel RAIS")

    with col_txt:
        if st.button("📄 Gerar Arquivo GDRAIS (.txt)", width="stretch", key="rais_btn_txt"):
            try:
                txt = gerar_rais_txt(df, cnpj_emp, razao, ano_base, municipio, grau, raca, vinculo)
                _dl("⬇️ Baixar GDRAIS.txt",
                    data=txt.encode("latin-1", errors="replace"),
                    file_name=f"RAIS_{ano_base}.txt",
                    mime="text/plain",
                    key="rais_dl_txt")
            except Exception as e:
                _exibir_erro(e, ctx="gerar arquivo GDRAIS")

    st.divider()
    st.caption("💡 Importe o arquivo .txt em **GDRAIS Genérico → Importação → Arquivo Genérico (Tab)**. "
               "Revise e complete os campos no Excel antes da importação final.")
