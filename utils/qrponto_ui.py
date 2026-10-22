# -*- coding: utf-8 -*-
"""
utils/qrponto_ui.py
Camada de apresentação Streamlit — Registro de Ponto via QR Code.
Contém _painel_qr_ativo e aba_qr_ponto.
"""
from __future__ import annotations

from html import escape as _esc_html
import logging
import time
from datetime import datetime, date, timezone, timedelta

import streamlit as st

try:
    from utils.qrponto import CORES_BATIDA, LABELS_BATIDA, PORTA_API, PORTA_STREAMLIT, TIPOS_BATIDA, VALIDADE_SEGUNDOS, _ip_local, _qr_html, _token_consumido, gerar_token, url_batida
except ImportError:
    from qrponto import CORES_BATIDA, LABELS_BATIDA, PORTA_API, PORTA_STREAMLIT, TIPOS_BATIDA, VALIDADE_SEGUNDOS, _ip_local, _qr_html, _token_consumido, gerar_token, url_batida

logger = logging.getLogger(__name__)


@st.fragment(run_every=5)
def _painel_qr_ativo(token: str, nome_exib: str, tipo_exib: str,
                     gerado_em: float, ip_atual: str) -> None:
    """Exibe QR e verifica a cada 5s se foi consumido (scan do celular).

    5s e não menos: cada execução automática é um rerun, e reruns muito seguidos
    disparam uma corrida interna do Streamlit ("dictionary changed size during
    iteration"). O cronômetro na tela é JavaScript e segue contando a cada segundo.
    """
    if _token_consumido(token):
        st.session_state.pop("qr_token_atual", None)
        cor = CORES_BATIDA.get(tipo_exib, "#27ae60")
        st.markdown(
            f"<div style='text-align:center;padding:2rem 0'>"
            f"<div style='font-size:4rem'>✅</div>"
            f"<h3 style='color:{cor};margin:.5rem 0'>"
            f"{LABELS_BATIDA.get(tipo_exib, tipo_exib)} registrada</h3>"
            f"<p style='font-size:1.1rem;font-weight:600'>{_esc_html(str(nome_exib.title()))}</p>"
            f"<p style='color:#aaa;font-size:.85rem'>QR consumido — pode gerar um novo</p>"
            f"</div>",
            unsafe_allow_html=True,
        )
        st.balloons()
        time.sleep(3)
        st.rerun(scope="app")
        return

    cor_exib = CORES_BATIDA[tipo_exib]
    url      = url_batida(token, tipo_exib)
    restam   = max(0, int(VALIDADE_SEGUNDOS - (time.time() - gerado_em)))

    st.divider()
    col_qr, col_info = st.columns([1, 1])

    with col_qr:
        st.iframe(_qr_html(url, cor=cor_exib, tamanho=260), height="content")

    with col_info:
        st.markdown(f"""
        <div style='padding:1rem;border-radius:10px;border:1.5px solid {cor_exib}44;
                    background:{cor_exib}08;margin-bottom:1rem'>
          <p style='margin:0 0 .25rem;font-size:.8rem;color:#888'>Funcionário</p>
          <p style='margin:0 0 .75rem;font-weight:700;font-size:1.1rem'>{_esc_html(str(nome_exib.title()))}</p>
          <p style='margin:0 0 .25rem;font-size:.8rem;color:#888'>Batida</p>
          <p style='margin:0;font-size:1rem;color:{cor_exib};font-weight:600'>
            {LABELS_BATIDA[tipo_exib]}
          </p>
        </div>
        """, unsafe_allow_html=True)

        expira_em_ts = int(gerado_em + VALIDADE_SEGUNDOS)
        st.iframe(f"""
        <div id="qr_timer" style="text-align:center;padding:.5rem 0">
          <p id="qr_t_val" style="font-size:1.5rem;font-weight:700;margin:0;color:#27ae60">⏱️ --:--</p>
          <p style="color:#aaa;font-size:.8rem;margin:.25rem 0 0">Validade restante</p>
          <p id="qr_t_exp" style="color:#c0392b;font-size:.85rem;display:none;margin:.5rem 0 0">
            ⌛ Expirado — gere um novo.
          </p>
        </div>
        <script>
        (function(){{
          var expira = {expira_em_ts};
          var el = document.getElementById("qr_t_val");
          var exp = document.getElementById("qr_t_exp");
          function tick(){{
            var restam = Math.max(0, expira - Math.floor(Date.now()/1000));
            var m = Math.floor(restam/60), s = restam%60;
            var mm = String(m).padStart(2,"0"), ss = String(s).padStart(2,"0");
            if(restam > 60){{
              var pct = restam/{VALIDADE_SEGUNDOS};
              el.style.color = pct>0.5?"#27ae60":(pct>0.25?"#e67e22":"#c0392b");
              el.textContent = "⏱️ "+mm+":"+ss;
            }} else if(restam > 0){{
              el.style.color = "#e67e22";
              el.textContent = "⚠️ Expira em "+restam+"s";
            }} else {{
              el.style.display = "none";
              exp.style.display = "block";
            }}
          }}
          tick();
          setInterval(tick, 1000);
        }})();
        </script>
        """, height=90)

        if restam <= 0:
            st.error("⌛ Expirado — gere um novo.")
            st.session_state.pop("qr_token_atual", None)

        st.caption(f"🌐 `{ip_atual}:{PORTA_API}`")




def aba_qr_ponto() -> None:
    """Painel QR Ponto — individual, equipe completa e histórico do dia."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao

    cabecalho_pagina(
        "QR Ponto",
        subtitulo=(
            "Gere QR Codes para os funcionários registrarem entrada, almoço e saída "
            "pelo celular — sem precisar acessar o computador. "
            "Funciona em qualquer celular com câmera e navegador na mesma rede Wi-Fi."
        ),
        icone="📲",
    )

    try:
        from utils.cache import get_funcionarios_cached
        df_func = get_funcionarios_cached("ativo")
        if df_func.empty:
            st.warning("⚠️ Nenhum funcionário ativo cadastrado.")
            return
        nomes = sorted(df_func["nome"].tolist())
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        return

    ip_atual = _ip_local()

    tab_ind, tab_lote, tab_hist, tab_quiosque = st.tabs([
        "🔑 Individual", "👥 Toda a Equipe", "📜 Histórico do Dia", "📺 Quiosque"
    ])

    # ── TAB 1: Individual ────────────────────────────────────────────────────
    with tab_ind:
        st.subheader("Gerar QR para um funcionário")

        c1, c2 = st.columns([3, 2])
        with c1:
            nome_sel = st.selectbox("👤 Funcionário", nomes, key="qr_nome")
        with c2:
            tipo_sel = st.selectbox(
                "Tipo de batida", TIPOS_BATIDA,
                format_func=lambda t: LABELS_BATIDA[t], key="qr_tipo",
            )

        if st.button(f"🔄 Gerar QR — {LABELS_BATIDA[tipo_sel]}",
                     key="qr_gerar", type="primary", width="stretch"):
            token = gerar_token(nome_sel, tipo_sel)
            st.session_state.update({
                "qr_token_atual": token,
                "qr_nome_atual":  nome_sel,
                "qr_tipo_atual":  tipo_sel,
                "qr_gerado_em":   time.time(),
            })

        if st.session_state.get("qr_token_atual"):
            token     = st.session_state["qr_token_atual"]
            nome_exib = st.session_state.get("qr_nome_atual", nome_sel)
            tipo_exib = st.session_state.get("qr_tipo_atual", tipo_sel)

            if nome_exib != nome_sel or tipo_exib != tipo_sel:
                st.session_state.pop("qr_token_atual", None)
                st.rerun()

            gerado_em = st.session_state.get("qr_gerado_em", time.time())
            _painel_qr_ativo(token, nome_exib, tipo_exib, gerado_em, ip_atual)

    # ── TAB 2: Toda a Equipe ─────────────────────────────────────────────────
    with tab_lote:
        st.subheader("Gerar QR Code para todos os funcionários")

        c_t, c_btn = st.columns([2, 1])
        with c_t:
            tipo_lote = st.selectbox(
                "Tipo de batida", TIPOS_BATIDA,
                format_func=lambda t: LABELS_BATIDA[t], key="qr_tipo_lote",
            )
        with c_btn:
            st.write("")
            if st.button("📋 Gerar para todos", key="qr_gerar_lote",
                         type="primary", width="stretch"):
                with st.spinner("Gerando QR Codes..."):
                    tokens = {n: gerar_token(n, tipo_lote) for n in nomes}
                st.session_state["qr_lote"] = {
                    "tokens": tokens, "tipo": tipo_lote, "gerado_em": time.time()
                }

        lote = st.session_state.get("qr_lote")
        if lote and lote["tipo"] == tipo_lote:
            restam_l = max(0, int(VALIDADE_SEGUNDOS - (time.time() - lote["gerado_em"])))
            ml, sl   = restam_l // 60, restam_l % 60
            cor_l    = CORES_BATIDA[tipo_lote]

            st.divider()
            c1, c2, c3 = st.columns(3)
            c1.metric("QR Codes", len(lote["tokens"]))
            c2.metric("Validade", f"{ml:02d}:{sl:02d}")
            c3.metric("Tipo", LABELS_BATIDA[tipo_lote])

            if restam_l <= 0:
                st.error("⌛ Lote expirado — gere novamente.")
                st.session_state.pop("qr_lote", None)
            else:
                # Filtro por equipe
                equipes = ["Todas"]
                if "equipe" in df_func.columns:
                    equipes += sorted(df_func["equipe"].dropna().unique().tolist())
                filtro_eq = st.selectbox("🏭 Filtrar por equipe", equipes, key="qr_eq")

                nomes_ex = list(lote["tokens"].keys())
                if filtro_eq != "Todas" and "equipe" in df_func.columns:
                    nomes_eq = df_func[df_func["equipe"] == filtro_eq]["nome"].tolist()
                    nomes_ex = [n for n in nomes_ex if n in nomes_eq]

                cols = st.columns(3)
                for i, nome in enumerate(nomes_ex):
                    url = url_batida(lote["tokens"][nome], tipo_lote)
                    with cols[i % 3]:
                        st.markdown(
                            f"<p style='text-align:center;font-weight:600;"
                            f"color:{cor_l};margin-bottom:.25rem'>{_esc_html(str(nome.title()))}</p>",
                            unsafe_allow_html=True
                        )
                        st.iframe(_qr_html(url, cor=cor_l, tamanho=200), height="content")

    # ── TAB 3: Histórico ─────────────────────────────────────────────────────
    with tab_hist:
        st.subheader(f"Batidas via QR hoje — {date.today().strftime('%d/%m/%Y')}")

        if st.button("🔄 Atualizar", key="qr_hist_reload"):
            st.rerun()

        try:
            import pandas as pd
            from utils.db import get_connection
            with get_connection() as conn:
                df_hoje = pd.read_sql(
                    """SELECT nome, entrada, almoco_ida, almoco_retorno,
                              saida, total_horas, observacao
                       FROM registros
                       WHERE data=? AND observacao LIKE '%QR%'
                       ORDER BY nome ASC""",
                    conn, params=[date.today().isoformat()]
                )

            if df_hoje.empty:
                st.info("ℹ️ Nenhuma batida via QR registrada hoje.")
            else:
                c1, c2, c3 = st.columns(3)
                c1.metric("Com QR hoje",      len(df_hoje))
                c2.metric("Com saída",         int(df_hoje["saida"].notna().sum()))
                c3.metric("Aguardando saída",  int(df_hoje["saida"].isna().sum()))

                st.dataframe(
                    df_hoje.rename(columns={
                        "nome": "Funcionário", "entrada": "Entrada",
                        "almoco_ida": "Saída Almoço", "almoco_retorno": "Retorno Almoço",
                        "saida": "Saída", "total_horas": "Total (h)", "observacao": "Via",
                    }),
                    width="stretch", hide_index=True,
                    column_config={"Total (h)": st.column_config.NumberColumn(format="%.2f h")},
                )
        except Exception as e:
            st.warning(f"Não foi possível carregar o histórico: {e}")

        st.divider()
        st.caption(
            f"🌐 Acesso na rede: **http://{ip_atual}:{PORTA_STREAMLIT}**"
        )

    # ── TAB 4: Modo Quiosque ─────────────────────────────────────────────
    with tab_quiosque:
        st.subheader("📺 Modo Quiosque — Tela de Entrada")
        st.caption(
            "Deixe esta aba aberta num tablet ou TV na entrada da empresa. "
            "O QR de Entrada é gerado automaticamente para todos os funcionários "
            "e renovado a cada 25 minutos."
        )

        # Seletor de funcionário
        nome_quiosque = st.selectbox(
            "👤 Funcionário fixo no quiosque (ou 'Rotativo'):",
            ["— Selecione —"] + nomes,
            key="qr_quiosque_nome",
        )

        tipo_quiosque = st.selectbox(
            "Tipo de batida padrão:",
            TIPOS_BATIDA,
            format_func=lambda t: LABELS_BATIDA[t],
            key="qr_quiosque_tipo",
        )

        ativar = st.toggle("🟢 Ativar modo quiosque", key="qr_quiosque_ativo")

        if ativar and nome_quiosque != "— Selecione —":
            cor_q = CORES_BATIDA[tipo_quiosque]

            # Gera token se ainda não existir ou se expirou
            agora_ts = time.time()
            ultimo_token_ts = st.session_state.get("qr_quiosque_gerado_em", 0)
            tempo_decorrido  = agora_ts - ultimo_token_ts
            RENOVAR_A_CADA   = 25 * 60  # 25 minutos

            if tempo_decorrido >= RENOVAR_A_CADA or "qr_quiosque_token" not in st.session_state:
                novo_token = gerar_token(nome_quiosque, tipo_quiosque)
                st.session_state["qr_quiosque_token"]     = novo_token
                st.session_state["qr_quiosque_gerado_em"] = agora_ts

            token_q   = st.session_state["qr_quiosque_token"]
            url_q     = url_batida(token_q, tipo_quiosque)
            restam_q  = max(0, int(RENOVAR_A_CADA - (agora_ts - st.session_state["qr_quiosque_gerado_em"])))
            min_q, seg_q = restam_q // 60, restam_q % 60

            # Visual fullscreen-friendly
            st.markdown(f"""
            <div style='text-align:center;padding:1.5rem;background:white;border-radius:16px;
                        border:3px solid {cor_q}55;margin:1rem 0'>
              <p style='font-size:1rem;color:#888;margin:0 0 .5rem'>
                {LABELS_BATIDA[tipo_quiosque]}
              </p>
              <h2 style='color:{cor_q};margin:0 0 1rem;font-size:1.8rem'>
                {_esc_html(str(nome_quiosque.title()))}
              </h2>
            </div>
            """, unsafe_allow_html=True)

            st.iframe(_qr_html(url_q, cor=cor_q, tamanho=300), height="content")

            # Contador de renovação
            pct_q = restam_q / RENOVAR_A_CADA
            cor_timer_q = "#27ae60" if pct_q > 0.4 else "#e67e22"
            st.markdown(
                f"<p style='text-align:center;color:{cor_timer_q};"
                f"font-size:1.1rem;font-weight:600'>🔄 Renova em {min_q:02d}:{seg_q:02d}</p>",
                unsafe_allow_html=True,
            )
            st.caption(f"🌐 `http://{ip_atual}:{PORTA_STREAMLIT}` — escaneie com qualquer celular")

            # Auto-renovação via rerun quando expirar
            if restam_q <= 5:
                with st.spinner("🔄 Renovando QR Code..."):
                    time.sleep(2)  # breve pausa visual antes do rerun
                st.rerun()

        elif ativar and nome_quiosque == "— Selecione —":
            st.warning("⚠️ Selecione um funcionário para ativar o quiosque.")
        else:
            st.info(
                "Ative o modo quiosque e deixe esta aba aberta no tablet da entrada. "
                "O QR é renovado automaticamente — não precisa de intervenção manual."
            )
