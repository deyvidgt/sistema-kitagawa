# -*- coding: utf-8 -*-
"""UI Streamlit do Recrutamento (lógica em utils/recrutamento.py)."""
from __future__ import annotations

from datetime import date

import streamlit as st

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils import recrutamento as rec
except ImportError:
    import recrutamento as rec


try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir


def _secao_nova_vaga() -> None:
    with st.expander("➕ Nova vaga", expanded=False):
        with st.form("form_rec_vaga", clear_on_submit=True):
            c1, c2 = st.columns(2)
            titulo = c1.text_input("Título", placeholder="Ex.: Colheita de café 2026/27")
            funcao = c2.text_input("Função", placeholder="Ex.: COLHEDOR")
            c3, c4, c5 = st.columns(3)
            equipe = c3.text_input("Equipe")
            qtd = c4.number_input("Vagas", min_value=1, value=1, step=1)
            salario = c5.number_input("Salário (R$)", min_value=0.0, step=100.0)
            c6, c7 = st.columns(2)
            tipo = c6.selectbox("Contrato", list(rec.TIPOS_CONTRATO), format_func=lambda t: rec.TIPOS_CONTRATO[t])
            safra = c7.text_input("Safra (se for contrato de safra)", placeholder="Ex.: café 2026/2027")
            obs = st.text_area("Observações", height=68)
            if st.form_submit_button("💾 Abrir vaga", type="primary"):
                try:
                    st.session_state["rec_vaga_sel"] = rec.criar_vaga(titulo, funcao, equipe, qtd, tipo,
                                                                      safra, salario, obs)
                    st.toast("✅ Vaga aberta.")
                    st.rerun()
                except ValueError as e:
                    st.error(f"❌ {e}")
                except Exception as e:
                    _exibir_erro(e, ctx="abrir a vaga")


def _secao_candidatos(vaga: dict) -> None:
    vid = int(vaga["id"])
    usuario = str(st.session_state.get("usuario_logado") or "")
    st.markdown(f"#### 👥 Candidatos — {vaga['titulo']}")
    st.caption(f"{vaga['funcao']} · {rec.TIPOS_CONTRATO.get(vaga['tipo_contrato'], vaga['tipo_contrato'])}"
               + (f" · safra {vaga['safra']}" if vaga.get("safra") else "")
               + f" · {int(vaga['contratados'])}/{int(vaga['quantidade'])} contratado(s)")

    if vaga["status"] == "aberta":
        with st.form(f"form_rec_cand_{vid}", clear_on_submit=True):
            c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
            nome = c1.text_input("Nome")
            cpf = c2.text_input("CPF (opcional)")
            tel = c3.text_input("Telefone")
            cidade = c4.text_input("Cidade")
            if st.form_submit_button("➕ Adicionar candidato"):
                try:
                    rec.adicionar_candidato(vid, nome, cpf, tel, cidade)
                    st.rerun()
                except ValueError as e:
                    st.error(f"❌ {e}")
                except Exception as e:
                    _exibir_erro(e, ctx="adicionar o candidato")

    try:
        df = rec.listar_candidatos(vid)
    except Exception as e:
        _exibir_erro(e, ctx="ler os candidatos")
        return
    if df.empty:
        st.info("Nenhum candidato nesta vaga.")
        return

    contagem = df["etapa"].value_counts()
    cols = st.columns(len(rec.ETAPAS))
    for col, (k, rot) in zip(cols, rec.ETAPAS.items()):
        col.metric(rot, int(contagem.get(k, 0)))

    for r in df.itertuples():
        c1, c2, c3 = st.columns([4, 3, 2])
        c1.markdown(f"**{r.nome}**  \n{r.cidade or ''} {('· 📞 ' + r.telefone) if r.telefone else ''}")
        if r.etapa == "contratado":
            c2.markdown(f"{rec.ETAPAS['contratado']} em {r.contratado_em}")
            continue
        etapas = [e for e in rec.ETAPAS if e != "contratado"]
        nova = c2.selectbox("Etapa", etapas, index=etapas.index(r.etapa), key=f"rec_etapa_{r.id}",
                            format_func=lambda e: rec.ETAPAS[e], label_visibility="collapsed")
        if nova != r.etapa:
            rec.mudar_etapa(int(r.id), nova)
            st.rerun()
        if r.etapa == "aprovado" and c3.button("🤝 Contratar", key=f"rec_contr_{r.id}", width="stretch"):
            st.session_state["_rec_contratar"] = int(r.id)
        if st.session_state.get("_rec_contratar") == int(r.id):
            with st.container(border=True):
                adm = st.date_input("Data de admissão", value=date.today(), format="DD/MM/YYYY",
                                    key=f"rec_adm_{r.id}")
                st.caption("Cria o funcionário no cadastro com a função, equipe, salário e contrato da vaga, "
                           "e gera o checklist de onboarding. Complete os documentos em Funcionários.")
                if st.button("✅ Confirmar contratação", key=f"rec_conf_{r.id}", type="primary"):
                    try:
                        nome_c = rec.contratar(int(r.id), adm, usuario)
                        st.session_state.pop("_rec_contratar", None)
                        st.toast(f"🤝 {nome_c} contratado(a).")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"❌ {e}")
                    except Exception as e:
                        _exibir_erro(e, ctx="contratar")

    aprovados = int(contagem.get("aprovado", 0))
    if aprovados > 1:
        st.divider()
        st.markdown(f"**Contratar os {aprovados} aprovados de uma vez** (ex.: turma de safra)")
        l1, l2 = st.columns([2, 2])
        adm_l = l1.date_input("Data de admissão", value=date.today(), format="DD/MM/YYYY", key=f"rec_adm_lote_{vid}")
        conf = l2.checkbox(f"Confirmar contratação de {aprovados} pessoas", key=f"rec_lote_conf_{vid}")
        if st.button("🤝 Contratar aprovados", key=f"rec_lote_{vid}", type="primary", disabled=not conf):
            ok, erros = rec.contratar_aprovados(vid, adm_l, usuario)
            if ok:
                st.success(f"✅ {len(ok)} contratado(s): {', '.join(ok)}")
            for e in erros:
                st.error(f"❌ {e}")

    st.divider()
    pend = df[df["etapa"] != "contratado"]
    if not pend.empty:
        opcoes = dict(zip(pend["nome"], pend["id"]))
        d1, d2 = st.columns([3, 1])
        alvo = d1.selectbox("Remover candidato", list(opcoes), key=f"rec_del_sel_{vid}")
        conf_del = d1.checkbox("Confirmar remoção do candidato", key=f"rec_del_conf_{vid}")
        if d2.button("🗑️ Remover", key=f"rec_del_{vid}", type="secondary", disabled=not conf_del):
            rec.excluir_candidato(int(opcoes[alvo]))
            st.rerun()

    # O CPF fica cifrado no banco: não entra no formulário (corrigir = remover e adicionar de novo)
    secao_editar_excluir(
        df, "recrutamento_candidatos",
        rotulo=lambda r: f"{r['nome']} — {rec.ETAPAS.get(r['etapa'], r['etapa'])}",
        campos=[
            Campo("nome", "Nome", obrigatorio=True), Campo("telefone", "Telefone"),
            Campo("cidade", "Cidade"), Campo("observacao", "Observação", "area"),
        ],
        key=f"rec_cand_{vid}", permitir_excluir=False,
        titulo="✏️ Corrigir dados de um candidato",
    )


def aba_recrutamento() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("Recrutamento", icone="🧲",
                     subtitulo="Vagas, candidatos e contratação — inclusive a turma da safra, em lote.")
    _secao_nova_vaga()

    so_abertas = st.toggle("Só vagas abertas", value=True, key="rec_so_abertas")
    try:
        vagas = rec.listar_vagas(apenas_abertas=so_abertas)
    except Exception as e:
        _exibir_erro(e, ctx="ler as vagas")
        return
    if vagas.empty:
        st.info("Nenhuma vaga. Abra uma em **➕ Nova vaga**.")
        return

    # O valor do seletor é o id da vaga (estável): quando o rótulo era o valor e trazia o número
    # de candidatos, a seleção pulava para outra vaga ao adicionar alguém.
    por_id = {int(v.id): v._asdict() for v in vagas.itertuples(index=False)}
    if st.session_state.get("rec_vaga_sel") not in por_id:
        st.session_state.pop("rec_vaga_sel", None)
    sel = st.selectbox("Vaga", list(por_id), key="rec_vaga_sel",
                       format_func=lambda i: f"#{i} — {por_id[i]['titulo']}"
                       + ("" if por_id[i]["status"] == "aberta" else " · encerrada"))
    vaga = por_id[sel]
    _secao_candidatos(vaga)

    st.divider()
    secao_editar_excluir(
        vagas[vagas["id"] == sel], "recrutamento_vagas",
        rotulo=lambda r: f"#{r['id']} — {r['titulo']}",
        campos=[
            Campo("titulo", "Título", obrigatorio=True), Campo("funcao", "Função", obrigatorio=True),
            Campo("equipe", "Equipe"), Campo("quantidade", "Vagas", "inteiro"),
            Campo("salario", "Salário (R$)", "numero"),
            Campo("tipo_contrato", "Contrato", "opcoes", list(rec.TIPOS_CONTRATO), rotulos=rec.TIPOS_CONTRATO),
            Campo("safra", "Safra"), Campo("observacao", "Observações", "area"),
        ],
        key=f"rec_vaga_{sel}",
        pode_excluir=lambda r: (f"a vaga tem {int(r['candidatos'])} candidato(s). Remova-os antes, ou só encerre a vaga."
                                if int(r.get("candidatos") or 0) else None),
        titulo="✏️ Corrigir ou excluir esta vaga",
    )
    if vaga["status"] == "aberta":
        if st.button("🔒 Encerrar vaga", key=f"rec_enc_{vaga['id']}"):
            rec.encerrar_vaga(int(vaga["id"]))
            st.rerun()
    elif st.button("🔓 Reabrir vaga", key=f"rec_reab_{vaga['id']}"):
        rec.encerrar_vaga(int(vaga["id"]), reabrir=True)
        st.rerun()
