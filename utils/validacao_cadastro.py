"""Validação de cadastro pré-obrigações legais.

Verifica quais funcionários estão com campos obrigatórios em falta para gerar
as obrigações legais (AFD, RAIS, GFIP, eSocial, DIRF, CAGED). Sem esses campos,
os módulos de geração produzem arquivos parciais ou inválidos.

Também sinaliza se os dados cadastrais da empresa (CNPJ, razão social) estão
configurados — pré-requisito para todos os arquivos legais.
"""

from __future__ import annotations

import pandas as pd

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.db_config import dados_empresa, empresa_configurada
except ImportError:
    from db_config import dados_empresa, empresa_configurada


# (coluna, coluna_alternativa, rótulo, obrigações que exigem o campo)
CAMPOS_LEGAIS = [
    ("cpf",               None,        "CPF",            ("AFD", "RAIS", "eSocial", "DIRF", "CAGED")),
    ("pis",               "pis_pasep", "PIS/PASEP",      ("RAIS", "GFIP", "eSocial", "CAGED")),
    ("cbo",               None,        "CBO",            ("RAIS", "eSocial", "CAGED")),
    ("data_nascimento",   None,        "Nascimento",     ("eSocial", "DIRF")),
    ("data_admissao",     None,        "Admissão",       ("RAIS", "eSocial", "CAGED")),
    ("ctps",              None,        "CTPS",           ("eSocial",)),
    ("categoria_esocial", None,        "Cat. eSocial",   ("eSocial",)),
]

OBRIGACOES = ("AFD", "RAIS", "GFIP", "eSocial", "DIRF", "CAGED")

_STATUS_INATIVOS = ("Demitido", "Inativo", "Desligado")


def _tem(valor) -> bool:
    return valor is not None and str(valor).strip() != ""


def avaliar_linha(dados: dict) -> tuple[list, set]:
    """Retorna (campos_faltando, obrigações_afetadas) para um funcionário.

    Função pura — recebe um dict de campos e não toca no banco.
    """
    faltando = []
    obrig_afetadas: set = set()
    for col, col_alt, rotulo, obrigacoes in CAMPOS_LEGAIS:
        ok = _tem(dados.get(col)) or (col_alt is not None and _tem(dados.get(col_alt)))
        if not ok:
            faltando.append(rotulo)
            obrig_afetadas.update(obrigacoes)
    return faltando, obrig_afetadas


def carregar_funcionarios(incluir_inativos: bool = False) -> pd.DataFrame:
    """Carrega funcionários com as colunas usadas na validação."""
    colunas = ["nome", "matricula", "status"] + [
        c for c, _, _, _ in CAMPOS_LEGAIS
    ] + ["pis_pasep"]
    colunas = list(dict.fromkeys(colunas))  # remove duplicatas preservando ordem
    with get_connection() as conn:
        df = pd.read_sql_query(
            f"SELECT {', '.join(colunas)} FROM funcionarios", conn
        )
    if not incluir_inativos and not df.empty:
        df = df[~df["status"].isin(_STATUS_INATIVOS)].reset_index(drop=True)
    return df


def validar_cadastros(incluir_inativos: bool = False) -> pd.DataFrame:
    """Retorna um DataFrame de pendências, uma linha por funcionário incompleto.

    Colunas: nome, matricula, campos_faltando, qtd_faltando, obrigacoes_afetadas.
    Funcionários com cadastro completo são omitidos.
    """
    df = carregar_funcionarios(incluir_inativos)
    linhas = []
    for _, r in df.iterrows():
        faltando, obrig_afetadas = avaliar_linha(r.to_dict())
        if faltando:
            linhas.append({
                "nome": r.get("nome"),
                "matricula": r.get("matricula") or "",
                "campos_faltando": ", ".join(faltando),
                "qtd_faltando": len(faltando),
                "obrigacoes_afetadas": ", ".join(sorted(obrig_afetadas)),
            })
    cols = ["nome", "matricula", "campos_faltando", "qtd_faltando", "obrigacoes_afetadas"]
    if not linhas:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(linhas, columns=cols).sort_values(
        "qtd_faltando", ascending=False
    ).reset_index(drop=True)


def resumo_por_obrigacao(incluir_inativos: bool = False) -> pd.DataFrame:
    """Para cada obrigação: total de funcionários, prontos e pendentes."""
    df = carregar_funcionarios(incluir_inativos)
    total = len(df)
    # campos exigidos por obrigação
    exigidos: dict = {o: [] for o in OBRIGACOES}
    for col, col_alt, _, obrigacoes in CAMPOS_LEGAIS:
        for o in obrigacoes:
            exigidos[o].append((col, col_alt))

    linhas = []
    for obrig in OBRIGACOES:
        prontos = 0
        for _, r in df.iterrows():
            if all(_tem(r.get(c)) or (ca is not None and _tem(r.get(ca)))
                   for c, ca in exigidos[obrig]):
                prontos += 1
        linhas.append({
            "obrigacao": obrig,
            "total": total,
            "prontos": prontos,
            "pendentes": total - prontos,
            "pct_pronto": round(100 * prontos / total) if total else 0,
        })
    return pd.DataFrame(linhas)


# ── UI (Streamlit) ───────────────────────────────────────────────────────────

def aba_validacao_cadastro() -> None:
    import streamlit as st

    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Validação de Cadastro — Pré-Obrigações Legais",
        subtitulo="Aponta os campos em falta que impedem gerar AFD, RAIS, GFIP, eSocial, DIRF e CAGED.",
        icone="✅",
    )

    # ── Empresa configurada? (pré-requisito de todos os arquivos) ──
    if not empresa_configurada():
        st.error(
            "🏢 **Dados da empresa não configurados** (CNPJ / razão social). "
            "Todos os arquivos legais exigem essa informação."
        )
        if st.button("⚙️ Concluir Configuração da Empresa", key="valcad_wizard"):
            st.session_state["_menu_escolha"] = "Configuração Inicial"
            st.rerun()
    else:
        emp = dados_empresa()
        st.success(f"🏢 Empresa: **{emp['nome']}** — CNPJ {emp['cnpj']}")

    st.divider()

    incluir_inativos = st.checkbox("Incluir funcionários inativos/demitidos",
                                   value=False, key="valcad_inativos")

    resumo = resumo_por_obrigacao(incluir_inativos)
    total = int(resumo["total"].iloc[0]) if not resumo.empty else 0
    if total == 0:
        st.info("Nenhum funcionário para validar.")
        return

    pend = validar_cadastros(incluir_inativos)
    completos = total - len(pend)

    c1, c2, c3 = st.columns(3)
    c1.metric("Funcionários", total)
    c2.metric("Cadastro completo", f"{completos}",
              delta=f"{round(100*completos/total)}%")
    c3.metric("Com pendências", f"{len(pend)}",
              delta=f"-{len(pend)}" if len(pend) else "0",
              delta_color="inverse")

    st.divider()
    st.subheader("Prontidão por obrigação")
    for _, r in resumo.iterrows():
        st.progress(
            r["pct_pronto"] / 100,
            text=f"**{r['obrigacao']}** — {r['prontos']}/{r['total']} prontos "
                 f"({r['pct_pronto']}%) · {r['pendentes']} pendente(s)",
        )

    st.divider()
    st.subheader("Pendências por funcionário")
    if pend.empty:
        st.success("🎉 Todos os funcionários estão com o cadastro completo para as obrigações legais.")
        return

    obrig_filtro = st.selectbox("Filtrar por obrigação afetada",
                                ["Todas"] + list(OBRIGACOES), key="valcad_filtro")
    vis = pend
    if obrig_filtro != "Todas":
        vis = pend[pend["obrigacoes_afetadas"].str.contains(obrig_filtro)]

    st.dataframe(
        vis.rename(columns={
            "nome": "Funcionário",
            "matricula": "Matrícula",
            "campos_faltando": "Campos em falta",
            "qtd_faltando": "Qtd",
            "obrigacoes_afetadas": "Obrigações afetadas",
        }),
        use_container_width=True, hide_index=True,
    )

    st.download_button(
        "⬇️ Baixar pendências (CSV)",
        data=vis.to_csv(index=False).encode("utf-8-sig"),
        file_name="pendencias_cadastro.csv",
        mime="text/csv",
        key="valcad_csv",
    )
    st.caption("💡 Corrija os campos na **Ficha do Funcionário** e revalide antes de "
               "gerar os arquivos legais.")
