# -*- coding: utf-8 -*-
"""
config_secoes.py
=================
Seções auxiliares de configuração — Sistema Kitagawa.

Extraído de configuracoes.py para reduzir tamanho e melhorar responsividade.
Contém:
  • aba_visualizar_logs        — exibe kitagawa.log com filtro de nível
  • _TEMAS / _TEMA_CONFIG_MAP  — paletas de cores dos temas
  • _css_para_tema             — gerador de CSS para injeção
  • _aplicar_tema_css          — injeta CSS do tema ativo
  • _secao_aparencia           — seleção de tema na UI
  • _secao_resolucao_janela    — configuração de resolução do launcher
  • _salvar_tema_em_config     — persiste tema no config.toml
  • _secao_recalcular_lote     — recálculo em lote de horas mensais
  • _secao_tabelas_legais      — atualização de INSS / salário mínimo
  • _atualizar_salario_config  — sincroniza salário mínimo em config.py
  • _secao_log_erros           — painel de log embutido na aba de config
"""
import logging
import os
import re
import streamlit as st
import pandas as pd
from datetime import datetime
from config import Config
try:
    from utils.db import get_connection, get_configuracao, set_configuracao
except ImportError:
    from db import get_connection, get_configuracao, set_configuracao
try:
    from utils.cache import invalidar
except ImportError:
    from cache import invalidar

logger = logging.getLogger(__name__)

def aba_visualizar_logs():
    st.subheader("📋 Histórico de Operações (kitagawa.log)")

    if st.button("Atualizar Logs"):
        try:
            # ✅ FIX: caminho relativo "kitagawa.log" falhava quando o CWD não era
            # o diretório do projeto. Usa Config.paths.LOG_FILE (absoluto) como
            # toda a outra lógica de log do sistema.
            from config import Config as _CfgLog
            _log_path = _CfgLog.paths.LOG_FILE
            if not _log_path.exists():
                _log_path = _CfgLog.paths.ROOT_DIR / "kitagawa.log"
            with open(_log_path, "r", encoding="utf-8") as f:
                conteudo = f.readlines()
                # Mostra as últimas 50 linhas para não pesar a tela
                for linha in reversed(conteudo[-50:]):
                    st.text(linha.strip())
        except FileNotFoundError:
            st.error("❌ Arquivo de log ainda não foi criado.")


# ─────────────────────────────────────────────────────────────────────────────
# DARK MODE — CSS injection + config.toml writer
# ─────────────────────────────────────────────────────────────────────────────

# Paletas completas
_TEMAS = {
    "🌞 Claro": {
        "--bg-primary":   "#ffffff",
        "--bg-secondary": "#eaf1fb",
        "--text-primary": "#1a2035",
        "--accent":       "#1a3a5c",
        "--accent2":      "#2e6da4",
        "--border":       "#d0d9e8",
        "--card-bg":      "#f5f8fd",
        "--table-alt":    "#eaf1fb",
        "--metric-bg":    "#f0f4fa",
    },
    "🌙 Escuro": {
        "--bg-primary":   "#0e1117",
        "--bg-secondary": "#1a2035",
        "--text-primary": "#e8eaf0",
        "--accent":       "#4da6ff",
        "--accent2":      "#7ec8ff",
        "--border":       "#2e3a52",
        "--card-bg":      "#151c2e",
        "--table-alt":    "#1a2238",
        "--metric-bg":    "#1e2a42",
    },
    "🏭 Kitagawa Azul": {
        "--bg-primary":   "#f0f4fa",
        "--bg-secondary": "#dce8f5",
        "--text-primary": "#0d2040",
        "--accent":       "#0a2a5e",
        "--accent2":      "#1a5fa8",
        "--border":       "#b0c8e8",
        "--card-bg":      "#e5edf8",
        "--table-alt":    "#d5e5f5",
        "--metric-bg":    "#cfe0f0",
    },
    "🌿 Kitagawa Verde": {
        "--bg-primary":   "#2b2b2b",
        "--bg-secondary": "#3a3a3a",
        "--text-primary": "#f0f4e8",
        "--accent":       "#8dc63f",
        "--accent2":      "#a8d95a",
        "--border":       "#4a5a30",
        "--card-bg":      "#323232",
        "--table-alt":    "#363636",
        "--metric-bg":    "#3d3d2e",
    },
    "☕ Solarized": {
        "--bg-primary":   "#fdf6e3",
        "--bg-secondary": "#eee8d5",
        "--text-primary": "#586e75",
        "--accent":       "#268bd2",
        "--accent2":      "#2aa198",
        "--border":       "#d4c9a8",
        "--card-bg":      "#f5eedb",
        "--table-alt":    "#ece5cf",
        "--metric-bg":    "#f0e8d5",
    },
    "🌊 Oceano": {
        "--bg-primary":   "#0a1628",
        "--bg-secondary": "#0f2040",
        "--text-primary": "#b8cfe8",
        "--accent":       "#00b4d8",
        "--accent2":      "#48cae4",
        "--border":       "#1a3560",
        "--card-bg":      "#0d1e38",
        "--table-alt":    "#0f2244",
        "--metric-bg":    "#0e2040",
        "--btn-bg":       "#122040",
        "--btn-hover":    "#1a2f58",
    },
    "🌅 Pôr do Sol": {
        "--bg-primary":   "#fffbf5",
        "--bg-secondary": "#fef3e2",
        "--text-primary": "#3d2b1f",
        "--accent":       "#c2440c",
        "--accent2":      "#e07a28",
        "--border":       "#f0d5b0",
        "--card-bg":      "#fef8f0",
        "--table-alt":    "#fef0dc",
        "--metric-bg":    "#feecd5",
    },
    "🖤 Midnight": {
        "--bg-primary":   "#030308",
        "--bg-secondary": "#0d0d18",
        "--text-primary": "#e2e8f0",
        "--accent":       "#7c3aed",
        "--accent2":      "#a855f7",
        "--border":       "#2d1b4e",
        "--card-bg":      "#080812",
        "--table-alt":    "#0f0f1c",
        "--metric-bg":    "#100d1f",
        "--btn-bg":       "#12101e",
        "--btn-hover":    "#1e1438",
    },
}

_CONFIG_TOML_TEMPLATE = """
[server]
address = "0.0.0.0"
port = 8501
headless = true
enableCORS = false
enableXsrfProtection = true
maxUploadSize = 50
maxMessageSize = 50

[browser]
gatherUsageStats = false

[theme]
base                     = "{base}"
primaryColor             = "{primary}"
backgroundColor          = "{bg}"
secondaryBackgroundColor = "{bg2}"
textColor                = "{text}"
font                     = "sans serif"

[logger]
level = "warning"
"""

_TEMA_CONFIG_MAP = {
    "🌞 Claro":           ("light",  "#1a3a5c",  "#ffffff",  "#eaf1fb",  "#1a2035"),
    "🌙 Escuro":          ("dark",   "#4da6ff",  "#0e1117",  "#1a2035",  "#e8eaf0"),
    "🏭 Kitagawa Azul":   ("light",  "#0a2a5e",  "#f0f4fa",  "#dce8f5",  "#0d2040"),
    "🌿 Kitagawa Verde":  ("dark",   "#8dc63f",  "#2b2b2b",  "#3a3a3a",  "#f0f4e8"),
    "☕ Solarized":        ("light",  "#268bd2",  "#fdf6e3",  "#eee8d5",  "#586e75"),
    "🌊 Oceano":           ("dark",   "#00b4d8",  "#0a1628",  "#0f2040",  "#b8cfe8"),
    "🌅 Pôr do Sol":       ("light",  "#c2440c",  "#fffbf5",  "#fef3e2",  "#3d2b1f"),
    "🖤 Midnight":         ("dark",   "#7c3aed",  "#030308",  "#0d0d18",  "#e2e8f0"),
}


def _css_para_tema(vars_dict: dict) -> str:
    css_vars = "\n".join(f"    {k}: {v};" for k, v in vars_dict.items())
    return f"""
<style>
:root {{
{css_vars}
}}

/* Fundo principal */
.stApp {{
    background-color: var(--bg-primary) !important;
    color: var(--text-primary) !important;
}}
section[data-testid="stSidebar"] {{
    background-color: var(--bg-secondary) !important;
}}
/* Cards e containers */
[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"],
.element-container div.stContainer {{
    background-color: var(--card-bg) !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px;
}}
/* Métricas */
[data-testid="stMetric"] {{
    background-color: var(--metric-bg) !important;
    border-left: 3px solid var(--accent2) !important;
    border-radius: 4px;
    padding: 6px 10px !important;
}}
/* DataFrames */
.stDataFrame thead tr th {{
    background-color: var(--accent) !important;
    color: white !important;
}}
.stDataFrame tbody tr:nth-child(even) {{
    background-color: var(--table-alt) !important;
}}
/* Inputs */
input, textarea, select, .stSelectbox select {{
    background-color: var(--bg-secondary) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 4px;
}}
/* Buttons primários */
.stButton > button[kind="primary"] {{
    background-color: var(--accent) !important;
    color: white !important;
    border: none !important;
}}
/* Dividers */
hr {{
    border-color: var(--border) !important;
}}
/* Nav pills (streamlit-option-menu) */
.nav-link {{
    color: var(--text-primary) !important;
}}
.nav-link.active {{
    background-color: var(--accent) !important;
    color: white !important;
}}
</style>
"""


def _secao_recalcular_lote() -> None:
    """
    ✅ MEL5 — Painel para recalcular horas de um mês inteiro em lote.
    Útil após correção de jornada, mudança de escala ou ajuste de almoço.
    """
    from utils.calculos import recalcular_mes_lote
    import calendar

    with st.container(border=True):
        st.markdown("### 🔄 Recalcular Horas — Lote Mensal")
        st.caption(
            "Recalcula horas normais, extras e adicional noturno de todos os registros "
            "do mês selecionado. Use após corrigir horários ou mudar jornada de um funcionário."
        )

        col1, col2, col3 = st.columns([1, 1, 1.5])
        with col1:
            ano_rc = st.number_input(
                "Ano", min_value=2020, max_value=2035,
                value=datetime.now().year, step=1, key="cfg_rc_ano",
            )
        with col2:
            meses_opts = [
                "Janeiro","Fevereiro","Março","Abril","Maio","Junho",
                "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"
            ]
            mes_rc_nome = st.selectbox("Mês", meses_opts,
                                       index=datetime.now().month - 1, key="cfg_rc_mes")
            mes_rc = meses_opts.index(mes_rc_nome) + 1

        with col3:
            try:
                with get_connection() as _conn_rc:
                    _funcs_rc = ["Todos os funcionários"] + [
                        r[0] for r in _conn_rc.execute(
                            "SELECT nome FROM funcionarios WHERE UPPER(TRIM(status))='ATIVO' ORDER BY nome"
                        ).fetchall()
                    ]
            except Exception:
                _funcs_rc = ["Todos os funcionários"]
            func_rc = st.selectbox("Funcionário", _funcs_rc, key="cfg_rc_func")

        nome_filtro = None if func_rc == "Todos os funcionários" else func_rc

        if st.button(
            f"🔄 Recalcular {mes_rc_nome}/{ano_rc}" + (f" — {func_rc}" if nome_filtro else " — Todos"),
            type="primary", use_container_width=True, key="cfg_rc_btn"
        ):
            progresso = st.progress(0, text="Iniciando recálculo...")
            status_txt = st.empty()

            def _atualizar_progresso(atual, total):
                pct = int(atual / total * 100) if total > 0 else 100
                progresso.progress(pct, text=f"Processando registro {atual}/{total}...")

            with st.spinner("Recalculando..."):
                resultado = recalcular_mes_lote(
                    mes=mes_rc, ano=int(ano_rc),
                    nome_funcionario=nome_filtro,
                    callback_progresso=_atualizar_progresso,
                )

            progresso.empty()

            col_a, col_b, col_c, col_d = st.columns(4)
            col_a.metric("Total registros", resultado["total"])
            col_b.metric("✅ Atualizados", resultado["atualizados"])
            col_c.metric("⚠️ Ignorados", resultado["ignorados"],
                         help="Registros sem entrada/saída (folga, atestado, etc.)")
            col_d.metric("❌ Erros", resultado["erros"])

            if resultado["erros"] == 0:
                st.success(f"✅ Recálculo concluído! {resultado['atualizados']} registro(s) atualizado(s).")
                try:
                    invalidar("funcionarios")
                    invalidar("todos")
                except Exception as _e_inv_cfg:
                    import logging as _log_inv
                    _log_inv.getLogger(__name__).debug("configuracoes: invalidar após recalculo — %s", _e_inv_cfg)
            else:
                st.warning(
                    f"⚠️ Recálculo com {resultado['erros']} erro(s). "
                    "Verifique o log do sistema para detalhes."
                )


def _secao_tabelas_legais() -> None:
    """
    Seção de atualização de tabelas legais (INSS / salário mínimo).

    Detecta automaticamente quando o ano de referência das tabelas é
    anterior ao ano atual e exibe:
      1. Alerta com botão "Buscar automaticamente" (via IBGE INPC)
      2. Formulário de edição manual (fallback ou preferência do usuário)
      3. Visualização das tabelas vigentes
    """
    from datetime import datetime as _dt
    from utils.tabelas_auto import (
        verificar_desatualizacao, carregar_tabelas, salvar_tabelas,
        buscar_inpc_anual, buscar_salario_minimo_vigente, estimar_tabelas,
    )

    desatualizado, ano_tabela, ano_atual = verificar_desatualizacao()

    with st.container(border=True):
        col_tit, col_badge = st.columns([3, 1])
        with col_tit:
            st.markdown("### 📋 Tabelas Legais — INSS e Salário Mínimo")
        with col_badge:
            if desatualizado:
                st.error(f"⚠️ Tabelas de {ano_tabela}", icon=None)
            else:
                st.success(f"✅ {ano_tabela}", icon=None)

        tabelas = carregar_tabelas()
        inss = tabelas.get("inss", {})
        outros = tabelas.get("outros", {})

        # ── Exibição compacta das tabelas vigentes ────────────────────────
        with st.expander("📊 Ver tabelas vigentes", expanded=False):
            from utils.formatadores import formatar_moeda as _fmt_moeda  # ✅ FIX: evita duplicação do padrão replace
            c1, c2 = st.columns(2)
            with c1:
                st.caption(f"**INSS {inss.get('ano_referencia', '?')}**")
                for fx in inss.get("faixas", []):
                    st.caption(f"• {fx.get('descricao', '')}")
                st.caption(f"Teto: {_fmt_moeda(inss.get('teto_contribuicao', 0))}")
            with c2:
                st.caption("**Outros**")
                sal = outros.get("salario_minimo", 0)
                st.caption(f"• Salário mínimo: {_fmt_moeda(sal)}")
                st.caption(f"• FGTS: {outros.get('fgts_aliquota', 0)*100:.0f}%")

        if not desatualizado:
            st.caption(
                f"Tabelas atualizadas para {ano_atual}. "
                "Em janeiro do próximo ano aparecerá um alerta aqui."
            )
            return

        # ── Alerta e opções de atualização ───────────────────────────────
        st.warning(
            f"As tabelas estão com valores de **{ano_tabela}**. "
            f"Atualize para **{ano_atual}** com os valores da "
            f"Portaria Interministerial MPS/MF de janeiro/{ano_atual}.",
        )

        tab_auto, tab_manual = st.tabs([
            "🌐 Buscar automaticamente",
            "✏️ Editar manualmente",
        ])

        # ── TAB 1: BUSCA AUTOMÁTICA ───────────────────────────────────────
        with tab_auto:
            st.caption(
                "Estima os valores do INSS aplicando o INPC acumulado do ano anterior "
                "(fonte: API IBGE). Os valores gerados são uma **estimativa** — "
                "confirme com a Portaria MPS/MF oficial antes de salvar."
            )

            if st.button(
                f"🔍 Buscar INPC de {ano_tabela} via IBGE",
                key="btn_buscar_inpc",
                type="primary",
                use_container_width=True,
            ):
                with st.spinner("Consultando API do IBGE..."):
                    inpc = buscar_inpc_anual(ano_tabela)
                    sal_min = buscar_salario_minimo_vigente()

                if inpc is not None:
                    st.session_state["_tabelas_inpc"]  = inpc
                    st.session_state["_tabelas_sal"]   = sal_min
                    st.session_state["_tabelas_estimadas"] = estimar_tabelas(
                        tabelas, inpc, ano_atual, sal_min
                    )
                    from utils.formatadores import formatar_moeda as _fmt_moeda2
                    st.success(
                        f"✅ INPC {ano_tabela}: **{inpc:.2f}%** "
                        + (f"| Salário mínimo estimado: {_fmt_moeda2(sal_min)}"
                           if sal_min else "| Salário mínimo: busque na portaria")
                    )
                    st.rerun()
                else:
                    st.error(
                        "❌ Não foi possível conectar à API do IBGE. "
                        "Verifique a conexão com a internet ou use a aba "
                        "**✏️ Editar manualmente**."
                    )

            # Exibe estimativa para confirmação
            est = st.session_state.get("_tabelas_estimadas")
            if est and est.get("inss", {}).get("ano_referencia") == ano_atual:
                inpc_usado  = st.session_state.get("_tabelas_inpc", 0)
                sal_obtido  = st.session_state.get("_tabelas_sal")
                st.divider()
                st.markdown(f"**Estimativa gerada — INPC {inpc_usado:.2f}%**")
                st.caption(
                    "⚠️ Estes são valores *estimados*. "
                    "Confirme com a Portaria MPS/MF oficial antes de salvar."
                )

                # Mostra faixas estimadas editáveis
                faixas_est = est["inss"]["faixas"]
                faixas_edit = []
                col_f1, col_f2 = st.columns(2)
                for i, fx in enumerate(faixas_est):
                    col = col_f1 if i % 2 == 0 else col_f2
                    with col:
                        novo_teto = st.number_input(
                            f"Faixa {i+1} — teto (R$)",
                            value=fx["teto"],
                            min_value=0.0,
                            step=0.01,
                            format="%.2f",
                            key=f"est_teto_{i}",
                        )
                        faixas_edit.append({
                            "teto": novo_teto,
                            "aliquota": fx["aliquota"],
                            "descricao": (
                                # ✅ FIX: formatar_moeda garante padrão BR consistente
                                f"Até R${novo_teto:,.2f} → {fx['aliquota']*100:.1f}%"
                                .replace(",", "X").replace(".", ",").replace("X", ".")
                            ),
                        })

                sal_edit = st.number_input(
                    "Salário mínimo (R$)",
                    value=float(est.get("outros", {}).get("salario_minimo", 1621.0)),
                    min_value=0.0, step=0.01, format="%.2f",
                    key="est_sal_min",
                )

                if st.button(
                    f"💾 Salvar tabelas {ano_atual}",
                    type="primary",
                    use_container_width=True,
                    key="btn_salvar_est",
                ):
                    est["inss"]["faixas"] = faixas_edit
                    est["inss"]["teto_contribuicao"] = faixas_edit[-1]["teto"]
                    if "outros" in est:
                        est["outros"]["salario_minimo"] = sal_edit
                    # Atualiza também config.py com o salário mínimo
                    _atualizar_salario_config(sal_edit)
                    if salvar_tabelas(est):
                        for k in ("_tabelas_inpc", "_tabelas_sal", "_tabelas_estimadas"):
                            st.session_state.pop(k, None)
                        st.success(
                            f"✅ Tabelas {ano_atual} salvas! "
                            "O sistema já usa os novos valores."
                        )
                        st.rerun()
                    else:
                        st.error("❌ Erro ao salvar. Verifique permissões de escrita.")

        # ── TAB 2: EDIÇÃO MANUAL ──────────────────────────────────────────
        with tab_manual:
            st.caption(
                f"Informe manualmente os valores da Portaria MPS/MF de janeiro/{ano_atual}. "
                "Consulte o Diário Oficial ou o site do Ministério da Previdência Social."
            )

            faixas_atuais = inss.get("faixas", [])
            faixas_novas  = []
            nomes_faixas  = ["1ª faixa (7,5%)", "2ª faixa (9%)", "3ª faixa (12%)", "4ª faixa (14%)"]

            for i, (fx, nome) in enumerate(zip(faixas_atuais, nomes_faixas)):
                novo_teto = st.number_input(
                    f"Teto {nome} — R$",
                    value=float(fx.get("teto", 0)),
                    min_value=0.0, step=0.01, format="%.2f",
                    key=f"man_teto_{i}",
                )
                faixas_novas.append({
                    "teto": novo_teto,
                    "aliquota": fx["aliquota"],
                    "descricao": (
                        # ✅ FIX: padrão de formatação BR mantido intencionalmente aqui
                        # (tabelas_legais.json armazena a string; formatar_moeda é para UI)
                        f"Até R${novo_teto:,.2f} → {fx['aliquota']*100:.1f}%"
                        .replace(",", "X").replace(".", ",").replace("X", ".")
                    ),
                })

            sal_manual = st.number_input(
                "Salário mínimo (R$)",
                value=float(outros.get("salario_minimo", 1621.0)),
                min_value=0.0, step=0.01, format="%.2f",
                key="man_sal_min",
            )

            if st.button(
                f"💾 Salvar tabelas {ano_atual} (manual)",
                use_container_width=True,
                type="primary",
                key="btn_salvar_manual",
            ):
                from copy import deepcopy
                novo = deepcopy(tabelas)
                # Preserva histórico
                chave_hist = f"historico_inss_{ano_tabela}"
                if "inss" in novo and chave_hist not in novo:
                    novo[chave_hist] = deepcopy(novo["inss"])
                # Aplica novos valores
                novo["inss"]["ano_referencia"] = ano_atual
                novo["inss"]["faixas"] = faixas_novas
                novo["inss"]["teto_contribuicao"] = faixas_novas[-1]["teto"]
                if "outros" in novo:
                    novo["outros"]["salario_minimo"] = sal_manual
                novo["_meta"]["atualizado_em"] = _dt.now().strftime("%Y-%m-%d")
                novo["_meta"]["fonte_inss"] = (
                    f"Editado manualmente em {_dt.now().strftime('%d/%m/%Y')}"
                )
                _atualizar_salario_config(sal_manual)
                if salvar_tabelas(novo):
                    st.success(f"✅ Tabelas {ano_atual} salvas!")
                    st.rerun()
                else:
                    st.error("❌ Erro ao salvar. Verifique permissões de escrita.")


def _atualizar_salario_config(salario: float) -> None:
    """
    Atualiza SALARIO_MINIMO_BR em config.py para manter sincronia.
    Falha silenciosamente se não conseguir (as tabelas já foram salvas).
    """
    try:
        from config import Config
        config_path = Config.paths.ROOT_DIR / "config.py"
        with open(config_path, "r", encoding="utf-8") as f:
            conteudo = f.read()
        import re
        novo_conteudo = re.sub(
            r"(SALARIO_MINIMO_BR\s*=\s*)[\d.]+",
            f"\\g<1>{salario:.2f}",
            conteudo,
        )
        if novo_conteudo != conteudo:
            with open(config_path, "w", encoding="utf-8") as f:
                f.write(novo_conteudo)
            logger.info("tabelas_auto: SALARIO_MINIMO_BR atualizado para %.2f", salario)
    except Exception as e:
        logger.warning("tabelas_auto._atualizar_salario_config: %s", e)


def _secao_log_erros() -> None:
    """
    ✅ MEL3 — Exibe as últimas linhas do kitagawa.log filtradas por
    WARNING/ERROR diretamente na aba Configurações, sem precisar abrir
    o arquivo manualmente.
    """
    import os
    from config import Config

    with st.container(border=True):
        st.markdown("### 📋 Log do Sistema")
        st.caption("Últimas entradas de nível WARNING e ERROR registradas pelo sistema.")

        col_n, col_lvl, col_btn = st.columns([1, 1, 1])
        with col_n:
            n_linhas = st.number_input(
                "Linhas a exibir", min_value=10, max_value=500,
                value=50, step=10, key="cfg_log_n",
            )
        with col_lvl:
            filtro_nivel = st.selectbox(
                "Nível mínimo",
                ["WARNING + ERROR", "Apenas ERROR", "Todos (INFO+)"],
                key="cfg_log_nivel",
            )
        with col_btn:
            st.write("")
            st.write("")
            atualizar = st.button("🔄 Atualizar", key="cfg_log_refresh", use_container_width=True)

        log_path = Config.paths.LOG_FILE
        if not log_path.exists():
            # Tenta o log na raiz do projeto (fallback)
            log_path = Config.paths.ROOT_DIR / "kitagawa.log"

        if not log_path.exists():
            st.info("ℹ️ Arquivo de log não encontrado ainda. O log é criado na primeira execução.")
            return

        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                todas = f.readlines()

            # Filtro por nível
            if filtro_nivel == "Apenas ERROR":
                filtradas = [l for l in todas if " ERROR " in l or " CRITICAL " in l]
            elif filtro_nivel == "Todos (INFO+)":
                filtradas = todas
            else:  # WARNING + ERROR (padrão)
                filtradas = [l for l in todas if " WARNING " in l or " ERROR " in l or " CRITICAL " in l]

            ultimas = filtradas[-int(n_linhas):]

            if not ultimas:
                st.success("✅ Nenhuma entrada encontrada para o filtro selecionado.")
            else:
                # Conta por nível
                n_err  = sum(1 for l in ultimas if " ERROR " in l or " CRITICAL " in l)
                n_warn = sum(1 for l in ultimas if " WARNING " in l)
                c1, c2, c3 = st.columns(3)
                c1.metric("Erros", n_err, delta=None)
                c2.metric("Avisos", n_warn, delta=None)
                c3.metric("Total exibido", len(ultimas), delta=None)

                st.code("".join(ultimas), language="text")

                # Download do log completo
                with open(log_path, "rb") as f:
                    st.download_button(
                        "⬇️ Baixar log completo",
                        data=f.read(),
                        file_name=log_path.name,
                        mime="text/plain",
                        key="cfg_log_download",
                    )

        except Exception as e:
            st.error(f"❌ Erro ao ler o log: {e}")



def _aplicar_tema_css() -> None:
    """Injeta o CSS do tema selecionado. Chame uma vez por página."""
    tema_atual = st.session_state.get("_tema_kitagawa", "🌞 Claro")
    if tema_atual in _TEMAS:
        st.markdown(_css_para_tema(_TEMAS[tema_atual]), unsafe_allow_html=True)


def _secao_aparencia() -> None:
    """Seção de configuração de tema dentro de aba_configuracoes."""
    with st.container(border=True):
        st.markdown("### 🎨 Aparência e Tema")

        tema_atual = st.session_state.get("_tema_kitagawa", "🌞 Claro")
        opcoes = list(_TEMAS.keys())

        _ROW = 4  # temas por linha
        for _row_start in range(0, len(opcoes), _ROW):
            _row_temas = opcoes[_row_start:_row_start + _ROW]
            cols = st.columns(_ROW)
            for i, (col, tema) in enumerate(zip(cols, _row_temas)):
                _idx = _row_start + i
                with col:
                    vars_t = _TEMAS[tema]
                    bg   = vars_t["--bg-primary"]
                    acc  = vars_t["--accent"]
                    text = vars_t["--text-primary"]
                    ativo = "border: 3px solid #e74c3c;" if tema == tema_atual else "border: 1px solid #ccc;"
                    st.markdown(f"""
                    <div style="{ativo} border-radius:8px; padding:10px; text-align:center;
                        background:{bg}; cursor:pointer; margin-bottom:4px;">
                        <div style="font-size:20px;">{tema.split()[0]}</div>
                        <div style="color:{text}; font-size:10px; font-weight:bold; margin-top:2px;">{tema[2:]}</div>
                        <div style="display:flex; gap:3px; justify-content:center; margin-top:5px;">
                            <div style="width:14px;height:14px;border-radius:50%;background:{bg};border:1px solid #999"></div>
                            <div style="width:14px;height:14px;border-radius:50%;background:{acc}"></div>
                            <div style="width:14px;height:14px;border-radius:50%;background:{vars_t['--bg-secondary']}"></div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button("Selecionar", key=f"btn_tema_{_idx}", use_container_width=True):
                        st.session_state["_tema_kitagawa"] = tema
                        st.rerun()

        st.divider()
        st.caption(
            "💡 O tema é aplicado em tempo real via CSS. "
            "Para tornar permanente (sem precisar selecionar a cada sessão), "
            "use o botão abaixo para salvar no arquivo de configuração."
        )

        col_save, col_info = st.columns([1, 2])
        with col_save:
            if st.button("💾 Salvar tema como padrão", use_container_width=True):
                _salvar_tema_em_config(st.session_state.get("_tema_kitagawa", "🌞 Claro"))
        with col_info:
            st.info(
                "Ao salvar, o arquivo `.streamlit/config.toml` é atualizado. "
                "O Streamlit aplica o novo tema automaticamente no próximo rerun."
            )


def _secao_resolucao_janela() -> None:
    """Seção para configurar a resolução da janela do Launcher."""
    # get_configuracao e set_configuracao importados no topo do módulo

    # Resoluções disponíveis: label → (largura, altura)
    RESOLUCOES = {
        "📱 Compacto  — 1024 × 640":  (1024,  640),
        "🖥️ Padrão    — 1280 × 800":  (1280,  800),
        "🖥️ HD        — 1366 × 768":  (1366,  768),
        "🖥️ HD+       — 1440 × 900":  (1440,  900),
        "🖥️ Full HD   — 1920 × 1080": (1920, 1080),
        "🖥️ Full HD+  — 1920 × 1200": (1920, 1200),
        "🖥️ 2K        — 2560 × 1440": (2560, 1440),
        "⚙️ Personalizado":            None,
    }
    LABELS = list(RESOLUCOES.keys())

    with st.container(border=True):
        st.markdown("### 🖥️ Resolução da Janela")
        st.caption(
            "Define o tamanho inicial da janela ao abrir o sistema pelo `KITAGAWA.exe`. "
            "Só tem efeito ao usar o Launcher — não afeta o acesso pelo navegador."
        )

        # Lê configuração salva com fallback seguro
        try:
            largura_salva = int(get_configuracao("janela_largura", 1280) or 1280)
            altura_salva  = int(get_configuracao("janela_altura",   800) or 800)
        except (TypeError, ValueError):
            largura_salva, altura_salva = 1280, 800

        # Descobre o índice da opção salva (padrão = "Padrão 1280×800")
        idx_atual = 1
        for i, lbl in enumerate(LABELS):
            dims = RESOLUCOES[lbl]
            if dims and dims == (largura_salva, altura_salva):
                idx_atual = i
                break

        opcao = st.selectbox(
            "Resolução da janela",
            LABELS,
            index=idx_atual,
            key="cfg_resolucao_sel",
        )

        dims_sel = RESOLUCOES[opcao]

        # Campos manuais para personalizado
        if dims_sel is None:
            c1, c2 = st.columns(2)
            with c1:
                largura_sel = int(st.number_input(
                    "Largura (px)", min_value=800, max_value=3840,
                    value=largura_salva, step=10, key="cfg_jan_larg"
                ))
            with c2:
                altura_sel = int(st.number_input(
                    "Altura (px)", min_value=600, max_value=2160,
                    value=altura_salva, step=10, key="cfg_jan_alt"
                ))
        else:
            largura_sel, altura_sel = dims_sel
            st.info(f"📐 **{largura_sel} × {altura_sel} px**", icon=None)

        if st.button("💾 Salvar e aplicar agora", use_container_width=True,
                     key="btn_salvar_resolucao", type="primary"):
            ok_l = set_configuracao("janela_largura", str(largura_sel))
            ok_a = set_configuracao("janela_altura",  str(altura_sel))
            if ok_l and ok_a:
                st.success(
                    f"✅ Resolução aplicada: **{largura_sel} × {altura_sel} px**."
                )
                # ── Redimensiona a janela imediatamente ──────────────────────
                # st.markdown injeta o <script> diretamente na página principal
                # (não em iframe) — funciona no pywebview e em janelas abertas
                # via window.open(). Em abas normais do Chrome é ignorado silenciosamente.
                st.markdown(
                    f"""
                    <script>
                        (function() {{
                            try {{
                                var w    = {largura_sel};
                                var h    = {altura_sel};
                                var left = Math.max(0, Math.round((screen.width  - w) / 2));
                                var top  = Math.max(0, Math.round((screen.height - h) / 2));
                                window.resizeTo(w, h);
                                window.moveTo(left, top);
                            }} catch(e) {{ /* silencia erros de permissão */ }}
                        }})();
                    </script>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.error("❌ Erro ao salvar. Verifique os logs.")


def _salvar_tema_em_config(tema: str) -> None:
    """Escreve o config.toml com as cores do tema selecionado."""
    if tema not in _TEMA_CONFIG_MAP:
        st.error(f"Tema '{tema}' não encontrado.")
        return
    base, primary, bg, bg2, text = _TEMA_CONFIG_MAP[tema]
    conteudo = _CONFIG_TOML_TEMPLATE.format(
        base=base, primary=primary, bg=bg, bg2=bg2, text=text
    ).strip()
    try:
        import os
        config_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit")
        os.makedirs(config_dir, exist_ok=True)
        config_path = os.path.join(config_dir, "config.toml")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(conteudo)
        st.success(f"✅ Tema **{tema}** salvo em `{config_path}`. Recarregue a página para ver o efeito completo.")
    except Exception as e:
        st.error(f"❌ Erro ao salvar config: {e}")
