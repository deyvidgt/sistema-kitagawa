# -*- coding: utf-8 -*-
"""
utils/aprovacao_ui.py — Telas do Fluxo de Aprovação (aba_aprovacoes)
====================================================================
Separado de utils/aprovacao.py (lógica, banco e formulários usados também pelo Portal).
A tela chama a lógica pelo módulo (`_ap.nome`): monkeypatch em utils.aprovacao continua valendo.
"""
from __future__ import annotations

import json
from datetime import date

import streamlit as st

try:
    from utils import aprovacao as _ap
except ImportError:
    import aprovacao as _ap


def _botao_aviso_whatsapp() -> None:
    """💬 Avisar <funcionário> no WhatsApp — aparece depois de aprovar/recusar."""
    aviso = st.session_state.get("_aviso_wa")
    if not aviso:
        return
    try:
        from utils import portal_recursos as pr
    except ImportError:
        import portal_recursos as pr
    nome = aviso["funcionario"]
    tipo = aviso["tipo"].split(" ", 1)[-1]  # sem o emoji
    texto = pr.texto_resposta(nome, tipo, aviso["status"], aviso["observacao"])
    with st.container(border=True):
        st.markdown(f"**💬 Avisar {nome} no WhatsApp** que o pedido de {tipo.lower()} foi "
                    f"{'aprovado' if aviso['status'] == 'aprovado' else 'recusado'}?")
        c1, c2 = st.columns([3, 1])
        with c1:
            st.link_button("💬 Abrir o WhatsApp com a mensagem pronta",
                           pr.link_whatsapp(pr.telefone(nome), texto), width="stretch")
        with c2:
            if st.button("Dispensar", key="aviso_wa_ok", width="stretch"):
                st.session_state.pop("_aviso_wa", None)
                st.rerun()
        if not pr.telefone(nome):
            st.caption("Sem telefone no cadastro: o WhatsApp abre para você escolher o contato.")


def _secao_nova_solicitacao(usuario: str) -> None:
    with st.container(border=True):
        st.markdown("#### 📝 Nova Solicitação")
        _ap.mostrar_aviso_envio()
        nomes = _ap.listar_nomes_funcionarios_ativos()
        if not nomes:
            st.info("Nenhum funcionário ativo encontrado.")
            return

        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox(
                "Funcionário", nomes,
                index=nomes.index(usuario) if usuario in nomes else 0,
                key="aprov_func",
            )
        with c2:
            tipo_key = st.selectbox(
                "Tipo de solicitação",
                [k for k in _ap._TIPOS if k not in _ap._TIPOS_DO_PORTAL],
                format_func=lambda k: _ap._TIPOS[k],
                key="aprov_tipo",
            )

        dados: dict = {}

        if tipo_key == "ferias":
            c3, c4 = st.columns(2)
            with c3:
                dados["inicio"] = str(st.date_input("Início", value=date.today(), key="aprov_ferias_ini", format="DD/MM/YYYY"))
            with c4:
                dados["fim"] = str(st.date_input("Fim", value=date.today(), key="aprov_ferias_fim", format="DD/MM/YYYY"))
            dados["dias"] = (
                (date.fromisoformat(dados["fim"]) - date.fromisoformat(dados["inicio"])).days + 1
            )

        elif tipo_key == "hora_extra":
            c3, c4 = st.columns(2)
            with c3:
                dados["data"] = str(st.date_input("Data", value=date.today(), key="aprov_he_data", format="DD/MM/YYYY"))
            with c4:
                dados["horas"] = st.number_input("Horas extras", min_value=0.5, max_value=12.0,
                                                  value=1.0, step=0.5, key="aprov_he_h")

        elif tipo_key == "abono_falta":
            dados["data"] = str(st.date_input("Data da falta", value=date.today(), key="aprov_ab_data", format="DD/MM/YYYY"))
            dados["motivo"] = st.text_input("Motivo", key="aprov_ab_motivo")

        elif tipo_key == "troca_escala":
            c3, c4 = st.columns(2)
            with c3:
                dados["data_original"] = str(st.date_input("Data original", key="aprov_te_orig", format="DD/MM/YYYY"))
            with c4:
                dados["data_nova"] = str(st.date_input("Nova data", key="aprov_te_nova", format="DD/MM/YYYY"))
            dados["substituto"] = st.selectbox(
                "Substituto (opcional)", [""] + [n for n in nomes if n != func], key="aprov_te_sub",
                format_func=lambda n: n or "— ninguém —")

        elif tipo_key == "documento":
            dados["documento"] = st.selectbox("Documento desejado", _ap.DOCUMENTOS, key="aprov_doc_tipo")

        elif tipo_key == "correcao_cadastral":
            dados["correcoes"] = _ap.formulario_correcoes(func, "aprov_cc")

        elif tipo_key == "ajuste_ponto":
            dados.update(_ap.formulario_ajuste_ponto(func, "aprov_ap"))

        elif tipo_key == "epi":
            dados.update(_ap.formulario_epi("aprov_epi") or {})

        observacao = st.text_area("Observação (opcional)", height=68, key="aprov_obs")
        if observacao:
            dados["observacao_solicitante"] = observacao

        if st.button("📤 Enviar Solicitação", type="primary", width="stretch",
                     key="aprov_btn_enviar"):
            if tipo_key == "correcao_cadastral" and not dados.get("correcoes"):
                st.error("Informe ao menos um valor correto diferente do atual.")
                return
            if tipo_key == "ajuste_ponto" and _ap.validar_ajuste_ponto(dados):
                st.error(_ap.validar_ajuste_ponto(dados))
                return
            if tipo_key == "epi" and not dados.get("epi_id"):
                st.error("Cadastre o EPI no catálogo antes de pedir.")
                return
            if tipo_key == "ferias" and dados["dias"] < 1:
                st.error("O fim das férias é antes do início.")
                return
            if tipo_key == "troca_escala" and dados["data_original"] == dados["data_nova"]:
                st.error("A data original e a nova são iguais.")
                return
            try:
                novo_id = _ap.criar_solicitacao(tipo_key, func, dados)
            except Exception as e:
                _ap._exibir_erro(e, "enviar a solicitação")
                return
            _ap.limpar_formulario(("aprov_obs", "aprov_ab_motivo", "aprov_te_sub", "aprov_cc_", "aprov_ap_motivo"),
                              f"✅ Solicitação #{novo_id} enviada. Aguardando aprovação do gestor.")


def _secao_pendentes(is_gestor: bool) -> None:
    df = _ap.listar_solicitacoes(status="pendente")
    n = len(df)

    _botao_aviso_whatsapp()
    with st.container(border=True):
        st.markdown(f"#### ⏳ Pendentes ({n})")
        if df.empty:
            st.success("Nenhuma solicitação pendente.")
            return

        for _, row in df.iterrows():
            dados = json.loads(row.get("dados_json") or "{}")
            tipo_label = _ap._TIPOS.get(row["tipo"], row["tipo"])
            with st.expander(
                f"{tipo_label} — **{row['funcionario']}** · {row['criado_em'][:10]}",
                expanded=False,
            ):
                # Detalhes da solicitação
                if row["tipo"] in ("ferias", "abono_falta"):
                    try:
                        _ini, _fim = _ap.periodo_do_pedido(dados)
                        _per = (f"{_ini:%d/%m/%Y}" if _ini == _fim
                                else f"{_ini:%d/%m/%Y} → {_fim:%d/%m/%Y} ({(_fim - _ini).days + 1} dias)")
                    except (TypeError, ValueError):
                        _per = "—"
                    st.write(f"**Período:** {_per}" + (f" · **Motivo:** {dados['motivo']}" if dados.get("motivo") else ""))
                elif row["tipo"] == "hora_extra":
                    st.write(f"**Data:** {dados.get('data')} · **Horas:** {dados.get('horas')}")
                elif row["tipo"] == "troca_escala":
                    st.write(f"**De:** {dados.get('data_original')} → **Para:** {dados.get('data_nova')}")
                    if dados.get("substituto"):
                        st.write(f"**Substituto:** {dados['substituto']}")
                elif row["tipo"] == "documento":
                    st.write(f"**Documento:** {dados.get('documento', '—')}")
                    if dados.get("motivo"):
                        st.write(f"**Observação:** {dados['motivo']}")
                elif row["tipo"] == "ajuste_ponto":
                    _dia = dados.get("data", "")
                    st.write(f"**Dia:** {_dia[8:10]}/{_dia[5:7]}/{_dia[:4]}" if len(_dia) == 10 else f"**Dia:** {_dia}")
                    for _c, _rot in _ap.HORARIOS_PONTO:
                        _a = (dados.get("atual") or {}).get(_c, "") or "—"
                        _n = (dados.get("horarios") or {}).get(_c, "") or "—"
                        st.write(f"{_rot}: {_a} → **{_n}**" if _a != _n else f"{_rot}: {_n}")
                    if dados.get("motivo"):
                        st.write(f"**Motivo:** {dados['motivo']}")
                elif row["tipo"] == "folha_ponto":
                    st.write(_folha_ponto().detalhe(dados))
                elif row["tipo"] == "adiantamento":
                    _v = f"R$ {float(dados.get('valor') or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                    st.write(f"**{'Adiantamento salarial' if dados.get('tipo_vale') == 'adiantamento' else 'Vale'}:**"
                             f" {_v}" + (f" · **Motivo:** {dados['motivo']}" if dados.get("motivo") else ""))
                elif row["tipo"] in ("atestado", "documento_pessoal"):
                    st.write(_documentos_portal().detalhe(row["tipo"], dados))
                elif row["tipo"] == "epi":
                    st.write(f"**EPI:** {dados.get('epi', '—')} · **Tamanho:** {dados.get('tamanho', '—')} · "
                             f"**Quantidade:** {dados.get('quantidade', 1)} · **Motivo:** {dados.get('motivo', '—')}")
                elif row["tipo"] == "correcao_cadastral":
                    _corr = _ap.correcoes_da_solicitacao(dados)
                    for c in _corr:
                        st.write(f"**{c.get('rotulo') or c.get('campo')}:** {c.get('atual') or '(vazio)'} "
                                 f"→ **{c.get('novo')}**")
                    if not _corr:  # pedido antigo (texto livre): corrigir à mão no cadastro
                        st.write(f"**Campo:** {dados.get('campo', '—')} · "
                                 f"**Valor correto:** {dados.get('valor_correto', '—')}")
                        if is_gestor:
                            st.caption("Pedido antigo: aprovar não altera o cadastro — corrija em Funcionários.")
                if dados.get("observacao_solicitante"):
                    st.caption(f"💬 {dados['observacao_solicitante']}")

                if is_gestor and row["tipo"] == "documento":
                    _acoes_documento(row, dados)
                elif is_gestor and row["tipo"] == "correcao_cadastral" and _ap.correcoes_da_solicitacao(dados):
                    _acoes_correcao(row, dados)
                elif is_gestor and row["tipo"] == "ajuste_ponto" and dados.get("horarios"):
                    _acoes_ajuste_ponto(row, dados)
                elif is_gestor and row["tipo"] == "folha_ponto":
                    _folha_ponto().acoes_rh(row, dados)
                elif is_gestor and row["tipo"] in ("atestado", "documento_pessoal"):
                    _documentos_portal().acoes_rh(row, dados, st.session_state.get("usuario_logado", ""))
                elif is_gestor:
                    _efeito = _ap.efeito_da_aprovacao(row["tipo"], dados)
                    if _efeito:
                        st.caption(f"ℹ️ {_efeito}")
                    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{row['id']}")
                    c_ap, c_rej = st.columns(2)
                    with c_ap:
                        if st.button("✅ Aprovar", key=f"aprov_ok_{row['id']}",
                                     type="primary", width="stretch"):
                            _erro = _ap.aprovar_e_aplicar(int(row["id"]), row["tipo"],
                                                      row["funcionario"], dados, obs)
                            if _erro:
                                st.error(f"❌ Não foi possível aprovar: {_erro}")
                            else:
                                st.success("Aprovado.")
                                st.rerun()
                    with c_rej:
                        if st.button("❌ Rejeitar", key=f"aprov_rej_{row['id']}",
                                     width="stretch"):
                            if _ap.resolver_solicitacao(int(row["id"]), "rejeitado", obs):
                                st.warning("Rejeitado.")
                                st.rerun()
                else:
                    st.info("Aguardando decisão do gestor.")


def _acoes_documento(row, dados: dict) -> None:
    """Gestor: confere a prévia do documento gerado (ou anexa um arquivo) e aprova enviando-o."""
    sid = int(row["id"])
    doc = dados.get("documento", "")
    geravel = doc in _ap.GERAVEIS
    ano = None
    if doc == _ap.DOC_RENDIMENTOS:
        ano = int(st.number_input("Ano-calendário", min_value=2000, max_value=date.today().year,
                                  value=date.today().year - 1, step=1, key=f"aprov_doc_ano_{sid}"))

    if geravel:
        st.caption("O documento é gerado já preenchido com o cadastro. Se preferir, anexe uma versão "
                   "assinada — ela substitui a gerada.")
    else:
        st.caption("Este documento não tem modelo: anexe o arquivo para aprovar.")
    arquivo = st.file_uploader(
        "Anexar arquivo (opcional)" if geravel else "Anexar o documento",
        type=["pdf", "png", "jpg", "jpeg"], key=f"aprov_doc_arq_{sid}",
    )

    _chave_prev = f"_aprov_prev_{sid}"
    if geravel and arquivo is None:
        if st.button("👁️ Gerar prévia", key=f"aprov_doc_prev_{sid}"):
            try:
                st.session_state[_chave_prev] = _ap.gerar_documento(doc, row["funcionario"], ano)
            except Exception as e:
                _ap._exibir_erro(e, "gerar o documento")
            if not st.session_state.get(_chave_prev):
                st.warning("Não há dados para gerar este documento. Anexe o arquivo.")
        _prev = st.session_state.get(_chave_prev)
        if _prev:
            st.download_button("⬇️ Baixar prévia", data=_prev[0], file_name=_prev[1],
                               mime="application/pdf", key=f"aprov_doc_baixar_prev_{sid}")

    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e enviar documento", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch", disabled=not (geravel or arquivo is not None)):
            if arquivo is not None:
                if arquivo.size > _ap._ANEXO_MAX_MB * 1024 * 1024:
                    st.error(f"Arquivo maior que {_ap._ANEXO_MAX_MB} MB.")
                    return
                entrega = (arquivo.name, arquivo.getvalue(), arquivo.type or "application/pdf", "anexado")
            else:
                try:
                    gerado = _ap.gerar_documento(doc, row["funcionario"], ano)
                except Exception as e:
                    _ap._exibir_erro(e, "gerar o documento")
                    return
                if not gerado:
                    st.error("Não há dados para gerar este documento. Anexe o arquivo.")
                    return
                entrega = (gerado[1], gerado[0], "application/pdf", "gerado")
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            nome_arq, conteudo, mime, origem = entrega
            if _ap.aprovar_com_documento(sid, nome_arq, conteudo, mime, origem, usuario_logado(), obs):
                st.session_state.pop(_chave_prev, None)
                st.success("Aprovado. O documento já está no Portal do Colaborador.")
                st.rerun()
            else:
                st.error("Não foi possível gravar o documento. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if _ap.resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_ajuste_ponto(row, dados: dict) -> None:
    """Gestor: aprovar grava os horários no ponto do dia e recalcula as horas."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os horários são gravados no ponto do dia e as horas são recalculadas.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e ajustar ponto", key=f"aprov_ok_{sid}", type="primary", width="stretch"):
            if _ap.aprovar_ajuste_ponto(sid, row["funcionario"], dados, obs):
                st.success("Aprovado. O ponto foi ajustado e recalculado.")
                st.rerun()
            else:
                st.error("Não foi possível ajustar o ponto. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if _ap.resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_correcao(row, dados: dict) -> None:
    """Gestor: aprovar grava os valores novos no cadastro; rejeitar não muda nada."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os valores novos são gravados no cadastro do funcionário.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e atualizar cadastro", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch"):
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            if _ap.aprovar_correcao(sid, row["funcionario"], _ap.correcoes_da_solicitacao(dados),
                                usuario_logado(), obs):
                st.success("Aprovado. O cadastro foi atualizado.")
                st.rerun()
            else:
                st.error("Não foi possível atualizar o cadastro. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if _ap.resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _secao_historico(usuario: str, is_gestor: bool) -> None:
    df = _ap.listar_solicitacoes() if is_gestor else _ap.listar_solicitacoes(funcionario=usuario)
    df = df[df["status"] != "pendente"] if not df.empty else df

    with st.container(border=True):
        st.markdown("#### 📜 Histórico")

        if df.empty:
            st.info("Nenhuma solicitação resolvida.")
            return

        # Filtros rápidos
        c1, c2 = st.columns(2)
        with c1:
            filtro_status = st.selectbox(
                "Status", ["Todos", "aprovado", "rejeitado"],
                format_func=lambda s: _ap._STATUS_LABEL.get(s, s.capitalize()),
                key="hist_status_fil",
            )
        with c2:
            filtro_tipo = st.selectbox(
                "Tipo", ["Todos"] + list(_ap._TIPOS.keys()),
                format_func=lambda k: _ap._TIPOS.get(k, k.capitalize()),
                key="hist_tipo_fil",
            )

        if filtro_status != "Todos":
            df = df[df["status"] == filtro_status]
        if filtro_tipo != "Todos":
            df = df[df["tipo"] == filtro_tipo]

        if df.empty:
            st.info("Nenhum resultado para os filtros selecionados.")
            return

        colunas = {
            "id": "ID", "tipo": "Tipo", "funcionario": "Funcionário",
            "status": "Status", "criado_em": "Criado em", "resolvido_em": "Resolvido em",
            "observacao": "Obs. Gestor",
        }
        df_exib = df[[c for c in colunas if c in df.columns]].rename(columns=colunas)
        df_exib["Tipo"] = df_exib["Tipo"].map(lambda k: _ap._TIPOS.get(k, k))
        df_exib["Status"] = df_exib["Status"].map(lambda s: _ap._STATUS_LABEL.get(s, s))
        st.dataframe(df_exib, width="stretch", hide_index=True)

        _com_doc = sorted(_ap.ids_com_anexo(df["id"]), reverse=True)
        if _com_doc:
            _rotulo = {int(r["id"]): f"#{int(r['id'])} — {r['funcionario']} · "
                                     f"{json.loads(r.get('dados_json') or '{}').get('documento', 'Documento')}"
                       for _, r in df.iterrows()}
            c_doc, c_bx = st.columns([3, 1], vertical_alignment="bottom")
            with c_doc:
                _sel = st.selectbox("Documento entregue", _com_doc,
                                    format_func=lambda i: _rotulo.get(i, f"#{i}"), key="aprov_hist_doc")
            _anexo = _ap.obter_anexo(_sel) if _sel else None
            with c_bx:
                if _anexo:
                    st.download_button("⬇️ Baixar", data=_anexo["conteudo"], file_name=_anexo["nome_arquivo"],
                                       mime=_anexo["mime"], width="stretch", key="aprov_hist_doc_baixar")

        # Exportar
        try:
            from utils.export_utils import botoes_exportar
        except ImportError:
            from export_utils import botoes_exportar
        botoes_exportar(
            df_exib, nome="historico_aprovacoes", key_prefix="aprov_hist",
            titulo_pdf="Histórico de Aprovações",
        )


def aba_aprovacoes() -> None:
    """Aba principal do fluxo de aprovação."""
    _ap.cabecalho_pagina(
        "Fluxo de Aprovação",
        subtitulo="Solicitações de férias, hora extra, abono, troca de escala e documentos",
        icone="✅",
    )

    try:
        from utils.auth import usuario_logado, nivel_acesso
    except ImportError:
        try:
            from auth import usuario_logado, nivel_acesso
        except ImportError:
            usuario_logado = lambda: "Usuário"
            nivel_acesso = lambda: "operador"

    usuario = usuario_logado()
    is_gestor = nivel_acesso() == "gestor"

    # Métricas rápidas
    n_pend = _ap._contar_pendentes()
    try:
        df_total = _ap.listar_solicitacoes()
        n_aprov = len(df_total[df_total["status"] == "aprovado"]) if not df_total.empty else 0
        n_rej = len(df_total[df_total["status"] == "rejeitado"]) if not df_total.empty else 0
    except Exception:
        n_aprov = n_rej = 0

    c1, c2, c3 = st.columns(3)
    with c1:
        _ap.card_metrica("Pendentes", str(n_pend), icone="⏳",
                     status="alerta" if n_pend > 0 else "ok")
    with c2:
        _ap.card_metrica("Aprovadas", str(n_aprov), icone="✅", status="ok")
    with c3:
        _ap.card_metrica("Rejeitadas", str(n_rej), icone="❌",
                     status="perigo" if n_rej > 0 else "")

    _ap.divisor_secao()

    tab_nova, tab_pend, tab_papel, tab_hist = st.tabs([
        "📝 Nova Solicitação", "⏳ Pendentes", "📄 Folhas de papel", "📜 Histórico",
    ])
    with tab_nova:
        _secao_nova_solicitacao(usuario)
    with tab_pend:
        _secao_pendentes(is_gestor)
    with tab_papel:
        _folha_ponto().secao_folhas_papel(usuario, is_gestor)
    with tab_hist:
        _secao_historico(usuario, is_gestor)


def _folha_ponto():
    """utils/folha_ponto_foto importa daqui: import tardio para não fazer ciclo."""
    try:
        from utils import folha_ponto_foto
    except ImportError:
        import folha_ponto_foto
    return folha_ponto_foto


def _documentos_portal():
    """utils/documentos_portal importa daqui: import tardio para não fazer ciclo."""
    try:
        from utils import documentos_portal
    except ImportError:
        import documentos_portal
    return documentos_portal
