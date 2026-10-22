# -*- coding: utf-8 -*-
"""
abas/relatorios_extra.py
=========================
Seções avançadas do módulo de relatórios — Sistema Kitagawa.
Extraído de relatorios.py para reduzir tamanho e melhorar responsividade.
Contém:
  • pagina_dashboard_pessoal      — visão individual por funcionário
  • secao_produtividade_equipe    — ranking e gráficos de produtividade
  • secao_custo_por_setor         — custo de folha por setor com export
  • secao_qr_dashboard_pessoal   — QR Code para acesso pessoal do funcionário
"""
from html import escape as _esc_html
import logging
import streamlit as st
import pandas as pd
from datetime import date, datetime
from typing import Optional

try:
    from utils.download_utils import plotly_chart as _plotly_chart, reset_plotly_counter as _reset_plotly_counter
    from utils.db import get_connection
    from utils.formatadores import formatar_moeda, MESES_PT
    from utils.cache import get_funcionarios_cached
except ImportError:
    from download_utils import plotly_chart as _plotly_chart, reset_plotly_counter as _reset_plotly_counter
    from db import get_connection
    from formatadores import formatar_moeda, MESES_PT
    from cache import get_funcionarios_cached


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

def pagina_dashboard_pessoal(nome_func: str) -> None:
    """
    Página pública mobile-friendly para o funcionário ver seus dados.
    Acesso via QR ou link direto — sem necessidade de login.
    Mostra: ponto do mês, saldo banco de horas, próxima folga, férias disponíveis.
    """
    from datetime import date
    import pandas as pd

    st.markdown(
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        unsafe_allow_html=True,
    )

    hoje = date.today()
    mes_str = f"{hoje.year}-{hoje.month:02d}"

    st.markdown(f"""
    <div style='background:#1F4E79;color:white;padding:1.25rem;
                font-family:sans-serif;border-radius:0 0 14px 14px;margin-bottom:1rem'>
      <h2 style='margin:0;font-size:1.3rem'>👤 {_esc_html(str(nome_func.title()))}</h2>
      <p style='margin:.25rem 0 0;font-size:.85rem;opacity:.8'>
        Meu Ponto — {MESES_PT[hoje.month - 1]}/{hoje.year}
      </p>
    </div>
    """, unsafe_allow_html=True)

    try:
        from utils.db import get_connection

        with get_connection() as conn:
            # Dados do funcionário
            func_row = conn.execute(
                "SELECT COALESCE(salario_base, 0) AS salario_base, tipo_escala, equipe, funcao, turno "
                "FROM funcionarios WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) LIMIT 1",
                (nome_func,)
            ).fetchone()

            # Registros do mês
            import pandas as _pd
            df_ponto = _pd.read_sql(
                """SELECT data, entrada, almoco_ida, almoco_retorno, saida,
                          total_horas, extra_50, extra_100, observacao
                   FROM registros
                   WHERE nome=? AND strftime('%Y-%m', data)=?
                   ORDER BY data ASC""",
                conn, params=[nome_func, mes_str]
            )

            # Próxima folga
            df_esc = _pd.read_sql(
                """SELECT data, status FROM escala
                   WHERE nome=? AND data >= ? AND UPPER(status) LIKE '%FOLGA%'
                   ORDER BY data ASC LIMIT 1""",
                conn, params=[nome_func, hoje.isoformat()]
            )

            # Saldo banco de horas
            bh_row = conn.execute(
                """SELECT
                     COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END),0)
                   - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END),0)
                   FROM banco_horas WHERE nome_funcionario=?""",
                (nome_func,)
            ).fetchone()

            # Férias disponíveis
            ferias_row = conn.execute(
                """SELECT COUNT(*) FROM ferias
                   WHERE nome_funcionario=?
                     AND data_inicio >= ?""",
                (nome_func, hoje.isoformat())
            ).fetchone()

        # ── KPIs ──────────────────────────────────────────────────────────
        total_h    = df_ponto["total_horas"].sum() if not df_ponto.empty else 0
        total_ext  = (df_ponto["extra_50"].sum() + df_ponto["extra_100"].sum()) if not df_ponto.empty else 0
        dias_reg   = len(df_ponto) if not df_ponto.empty else 0
        saldo_bh   = round(bh_row[0] if bh_row else 0, 2)
        tem_ferias = (ferias_row[0] if ferias_row else 0) > 0
        proxima_folga = df_esc.iloc[0]["data"] if not df_esc.empty else None

        c1, c2 = st.columns(2)
        c1.metric("📅 Dias registrados", dias_reg)
        c2.metric("⏱️ Horas trabalhadas", f"{num_br(total_h, '.1f')}h")
        c3, c4 = st.columns(2)
        c3.metric("⚡ Horas extras", f"{num_br(total_ext, '.1f')}h")
        c4.metric("🏦 Banco de horas", f"{num_br(saldo_bh, '+.1f')}h",
                  delta_color="normal" if saldo_bh >= 0 else "inverse")

        # Próxima folga e férias
        if proxima_folga:
            _d = _pd.to_datetime(proxima_folga).date()
            _dias_ate = (_d - hoje).days
            st.info(f"🏖️ Próxima folga: **{_d.strftime('%d/%m/%Y')}** "
                    f"({'hoje' if _dias_ate == 0 else f'em {_dias_ate} dia(s)'})")
        if tem_ferias:
            st.success("🌴 Você tem férias agendadas!")

        # ── Tabela do mês ─────────────────────────────────────────────────
        if not df_ponto.empty:
            st.divider()
            st.markdown("**📋 Registros do mês**")
            _df_exib = df_ponto.rename(columns={
                "data": "Data", "entrada": "Entrada", "saida": "Saída",
                "total_horas": "Total (h)"
            })[["Data", "Entrada", "Saída", "Total (h)"]].copy()
            _df_exib["Data"] = _pd.to_datetime(_df_exib["Data"]).dt.strftime("%d/%m")
            st.dataframe(_df_exib, width="stretch", hide_index=True,
                         column_config={"Total (h)": st.column_config.NumberColumn(format="%.1f h")})
        else:
            st.info("Nenhum registro este mês.")

        st.caption("Sistema Kitagawa — dados pessoais de leitura exclusiva.")

    except Exception as e:
        st.error(f"Não foi possível carregar os dados: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE 6 — Relatório de produtividade por equipe
# ─────────────────────────────────────────────────────────────────────────────


def secao_produtividade_equipe() -> None:
    """
    Painel de produtividade por equipe: horas trabalhadas, extras, faltas e
    atestados agrupados por equipe — com evolução mensal nos últimos 3 meses.
    """
    # Reseta o contador de chaves dos botões "📷 Baixar PNG" — necessário para
    # que a chave seja a mesma em cada render e o clique seja reconhecido.
    _reset_plotly_counter()

    import pandas as pd
    from datetime import date, timedelta

    st.subheader("📊 Produtividade por Equipe")
    st.caption("Comparativo de horas trabalhadas, extras, faltas e atestados por equipe.")

    hoje = date.today()
    # Últimos 3 meses
    meses = []
    for i in range(2, -1, -1):
        m = hoje.month - i
        a = hoje.year
        while m <= 0:
            m += 12
            a -= 1
        meses.append((m, a))

    try:
        from utils.db import get_connection
        with get_connection() as conn:
            df_funcs = pd.read_sql(
                """SELECT nome, equipe, funcao
                   FROM funcionarios
                   WHERE TRIM(UPPER(COALESCE(status,''))) = 'ATIVO'""",
                conn
            )

            registros = []
            for mes, ano in meses:
                mes_str = f"{ano}-{mes:02d}"
                df_m = pd.read_sql(
                    """SELECT r.nome,
                              SUM(r.total_horas)    AS total_h,
                              SUM(r.extra_50)       AS ext_50,
                              SUM(r.extra_100)      AS ext_100,
                              COUNT(*)              AS dias_reg,
                              SUM(CASE WHEN UPPER(COALESCE(r.observacao,'')) LIKE '%FALTA%' THEN 1 ELSE 0 END) AS faltas,
                              SUM(CASE WHEN UPPER(COALESCE(r.observacao,'')) LIKE '%ATESTADO%' THEN 1 ELSE 0 END) AS atestados
                       FROM registros r
                       WHERE strftime('%Y-%m', r.data) = ?
                       GROUP BY r.nome""",
                    conn, params=[mes_str]
                )
                df_m["mes"] = f"{mes:02d}/{ano}"
                registros.append(df_m)

        if not registros:
            st.info("Sem dados para exibir.")
            return

        # ✅ FIX: FutureWarning do pd.concat — filtra DFs sem linhas e garante tipos
        # numéricos explícitos antes do concat para evitar colunas all-NA que mudam
        # o dtype do resultado (comportamento depreciado no pandas >= 2.0).
        _cols_num = ["total_h", "ext_50", "ext_100", "dias_reg", "faltas", "atestados"]
        registros_validos = []
        for _df in registros:
            if _df.empty:
                continue
            for _col in _cols_num:
                if _col in _df.columns:
                    _df[_col] = pd.to_numeric(_df[_col], errors="coerce").fillna(0.0)
            registros_validos.append(_df)

        if not registros_validos:
            st.info("Sem dados para exibir.")
            return

        df_all = pd.concat(registros_validos, ignore_index=True)
        df_all = df_all.merge(df_funcs, on="nome", how="left")
        df_all["equipe"] = df_all["equipe"].fillna("Sem equipe")

        # Seletor de equipe
        equipes = ["Todas"] + sorted(df_all["equipe"].unique().tolist())
        eq_sel  = st.selectbox("🏭 Equipe", equipes, key="prod_eq_sel")

        if eq_sel != "Todas":
            df_all = df_all[df_all["equipe"] == eq_sel]

        # Agrupamento por equipe × mês
        df_grp = df_all.groupby(["equipe", "mes"]).agg(
            total_h=("total_h", "sum"),
            extras=("ext_50", "sum"),
            faltas=("faltas", "sum"),
            atestados=("atestados", "sum"),
            funcionarios=("nome", "nunique"),
        ).reset_index()

        # Tabela resumo
        st.dataframe(
            df_grp.rename(columns={
                "equipe": "Equipe", "mes": "Mês",
                "total_h": "Horas Trab.", "extras": "H. Extras",
                "faltas": "Faltas", "atestados": "Atestados",
                "funcionarios": "Funcionários",
            }),
            width="stretch", hide_index=True,
            column_config={
                "Horas Trab.": st.column_config.NumberColumn(format="%.1f h"),
                "H. Extras":   st.column_config.NumberColumn(format="%.1f h"),
            }
        )

        # Gráfico de barras por equipe
        try:
            import plotly.express as px
            fig = px.bar(
                df_grp, x="mes", y="total_h", color="equipe",
                barmode="group",
                labels={"mes": "Mês", "total_h": "Horas trabalhadas", "equipe": "Equipe"},
                title="Horas Trabalhadas por Equipe — Últimos 3 Meses",
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                font=dict(family="sans-serif", size=12),
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
            )
            _plotly_chart(fig, width="stretch")

            # Gráfico de extras
            fig2 = px.bar(
                df_grp, x="mes", y="extras", color="equipe",
                barmode="group",
                labels={"mes": "Mês", "extras": "H. Extras", "equipe": "Equipe"},
                title="Horas Extras por Equipe",
                color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            fig2.update_layout(plot_bgcolor="white", paper_bgcolor="white")
            _plotly_chart(fig2, width="stretch")

        except Exception as _ep:
            st.caption(f"Gráfico indisponível: {_ep}")

        # Ranking de produtividade individual
        st.divider()
        st.markdown("**🏆 Ranking Individual — Horas Trabalhadas no Período**")
        df_rank = df_all.groupby("nome").agg(
            total_h=("total_h", "sum"),
            extras=("ext_50", "sum"),
            equipe=("equipe", "first"),
        ).reset_index().sort_values("total_h", ascending=False)

        df_rank_exib = df_rank.rename(columns={
            "nome": "Funcionário", "total_h": "Total Horas",
            "extras": "H. Extras", "equipe": "Equipe",
        })
        st.dataframe(
            df_rank_exib,
            width="stretch", hide_index=True,
            column_config={
                "Total Horas": st.column_config.ProgressColumn(
                    format="%.1f h", min_value=0,
                    max_value=float(df_rank["total_h"].max()) if not df_rank.empty else 100,
                ),
            }
        )

        try:
            from utils.export_utils import botoes_exportar as _botoes_exportar
        except ImportError:
            from export_utils import botoes_exportar as _botoes_exportar
        _botoes_exportar(
            df_rank_exib,
            nome="produtividade_equipe",
            key_prefix="prod_exp",
            titulo_pdf="Produtividade por Equipe",
            subtitulo_pdf=f"Últimos 3 meses — gerado em {date.today().strftime('%d/%m/%Y')}",
        )

    except Exception as e:
        st.error(f"Não foi possível carregar os dados de produtividade: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# CUSTO POR SETOR
# ─────────────────────────────────────────────────────────────────────────────

def secao_custo_por_setor() -> None:
    """Custo estimado de folha por setor (soma de salários base dos ativos)."""
    _reset_plotly_counter()

    st.subheader("💰 Custo por Setor")
    st.caption("Soma dos salários base dos funcionários ativos agrupada por setor.")

    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT COALESCE(NULLIF(TRIM(setor),''), 'Sem setor') AS setor,
                          COUNT(*) AS funcionarios,
                          SUM(COALESCE(salario_base, 0)) AS custo_folha
                   FROM funcionarios
                   WHERE TRIM(UPPER(COALESCE(status,''))) = 'ATIVO'
                   GROUP BY 1
                   ORDER BY custo_folha DESC""",
                conn,
            )
    except Exception as e:
        st.error(f"Não foi possível carregar os dados: {e}")
        return

    if df.empty:
        st.info("Nenhum funcionário ativo com setor cadastrado.")
        return

    total_folha = df["custo_folha"].sum()
    total_funcs = int(df["funcionarios"].sum())
    media = total_folha / total_funcs if total_funcs else 0.0

    c1, c2, c3 = st.columns(3)
    c1.metric("Folha total", formatar_moeda(total_folha))
    c2.metric("Funcionários ativos", total_funcs)
    c3.metric("Custo médio/funcionário", formatar_moeda(media))

    try:
        import plotly.express as px
        fig = px.bar(
            df, x="setor", y="custo_folha", color="setor",
            text="funcionarios",
            labels={"setor": "Setor", "custo_folha": "Custo folha (R$)", "funcionarios": "Qtd."},
            title="Custo de Folha por Setor",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig.update_traces(texttemplate="%{text} func.", textposition="outside")
        fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
        fig.update_layout(
            plot_bgcolor="white", paper_bgcolor="white",
            showlegend=False, font=dict(family="sans-serif", size=12),
        )
        _plotly_chart(fig, width="stretch")
    except Exception:
        pass

    st.divider()
    df_exib = df.copy()
    df_exib["% do Total"] = (df["custo_folha"] / total_folha * 100).round(1).astype(str) + "%"
    df_exib["custo_folha"] = df_exib["custo_folha"].apply(formatar_moeda)
    st.dataframe(
        df_exib.rename(columns={
            "setor": "Setor", "funcionarios": "Funcionários", "custo_folha": "Custo Folha",
        }),
        width="stretch", hide_index=True,
    )

    try:
        from utils.export_utils import botoes_exportar as _botoes_exportar
    except ImportError:
        from export_utils import botoes_exportar as _botoes_exportar

    df_export = df.rename(columns={
        "setor": "Setor", "funcionarios": "Funcionários", "custo_folha": "Custo Folha (R$)",
    })
    _botoes_exportar(
        df_export,
        nome="custo_por_setor",
        key_prefix="cst_setor",
        titulo_pdf="Custo de Folha por Setor",
        subtitulo_pdf=f"Gerado em {date.today().strftime('%d/%m/%Y')}",
        colunas_moeda=["Custo Folha (R$)"],
    )


# ─────────────────────────────────────────────────────────────────────────────
# QR CODE — ACESSO PESSOAL DO FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def secao_qr_dashboard_pessoal() -> None:
    """Gera QR Code para o funcionário acessar seu histórico de ponto pelo celular."""
    st.subheader("📱 QR Code — Acesso Pessoal")
    st.caption(
        "Gere um QR Code para que o funcionário acesse seus dados de ponto, "
        "banco de horas e folgas pelo celular — sem precisar fazer login."
    )

    df = get_funcionarios_cached()
    if df.empty:
        st.info("Nenhum funcionário cadastrado.")
        return

    nomes = sorted(df["nome"].dropna().tolist())
    nome_sel = st.selectbox("Selecione o funcionário", nomes, key="qr_dash_pessoal_func")
    if not nome_sel:
        return

    try:
        from utils.qrponto import _ip_local, PORTA_STREAMLIT, _qr_html, links_do_funcionario
    except ImportError:
        from qrponto import _ip_local, PORTA_STREAMLIT, _qr_html, links_do_funcionario

    ip = _ip_local()
    url, _ = links_do_funcionario(nome_sel, base=f"http://{ip}:{PORTA_STREAMLIT}")

    col1, col2 = st.columns([1, 1])
    with col1:
        st.iframe(_qr_html(url, cor="#1F4E79", tamanho=220), height="content")
    with col2:
        st.markdown(f"**Funcionário:** {nome_sel.title()}")
        st.markdown(f"**Link:** `{url}`")
        st.info(
            "O funcionário escaneia o QR com o celular para ver os registros do mês, "
            "saldo do banco de horas e próximas folgas — sem login.",
        )
