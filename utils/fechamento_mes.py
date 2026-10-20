# -*- coding: utf-8 -*-
"""
utils/fechamento_mes.py — Fechamento de Mês com Um Clique
==========================================================
Executa em sequência todas as etapas do fechamento mensal:
  1. Importar extras do ponto → banco de horas (todos os funcionários)
  2. Gerar Excel consolidado (resumo + por equipe + individuais)
  3. Gerar PDF consolidado (holerites / espelhos de ponto)
  4. Criar backup automático com nome datado

Uso em app.py ou relatorios.py:
    from utils.fechamento_mes import aba_fechamento_mes
    aba_fechamento_mes()
"""
from __future__ import annotations
from utils.download_utils import download_button as _st_download_button

import io
import logging
from datetime import date, datetime
from typing import Optional

import streamlit as st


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
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _mes_anterior() -> tuple[int, int]:
    """Retorna (mes, ano) do mês anterior ao atual."""
    hoje = date.today()
    if hoje.month == 1:
        return 12, hoje.year - 1
    return hoje.month - 1, hoje.year


def _nome_mes(mes: int) -> str:
    # ✅ FIX BUG: mes=0 retornava "Dezembro" (índice [-1] em Python)
    # e mes=13 levantava IndexError. Adicionada validação de range.
    if not (1 <= mes <= 12):
        return str(mes)
    try:
        from config import Config
        return Config.ui.MESES_PT[mes - 1]
    except Exception:
        return ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"][mes - 1]


# ─────────────────────────────────────────────────────────────────────────────
# ETAPAS DO FECHAMENTO
# ─────────────────────────────────────────────────────────────────────────────

def _etapa_banco_horas(mes: int, ano: int) -> tuple[bool, str]:
    """Etapa 1: importa extras do ponto para o banco de horas de todos os funcionários."""
    try:
        from utils.banco_horas import importar_extras_todos_funcionarios
        resultado = importar_extras_todos_funcionarios(mes, ano)
        n = resultado["total_lancamentos"]
        com = len(resultado["funcionarios_com_extras"])
        return True, f"{n} lançamento(s) para {com} funcionário(s)"
    except Exception as e:
        logger.error("fechamento.banco_horas: %s", e)
        return False, str(e)


def _etapa_excel_consolidado(mes: int, ano: int) -> tuple[bool, str, Optional[bytes]]:
    """Etapa 2: gera Excel consolidado com resumo + equipes + individuais."""
    try:
        from utils.exportacao_consolidada import gerar_excel_consolidado
        buf = gerar_excel_consolidado(mes=mes, ano=ano, incluir_individuais=True)
        return True, f"Excel gerado ({len(buf):,} bytes)", buf
    except Exception as e:
        logger.error("fechamento.excel: %s", e)
        return False, str(e), None


def _etapa_pdf_consolidado(mes: int, ano: int) -> tuple[bool, str, Optional[bytes]]:
    """Etapa 3: gera PDF consolidado com resumo financeiro."""
    try:
        from utils.exportacao_consolidada import gerar_pdf_consolidado
        buf = gerar_pdf_consolidado(mes=mes, ano=ano)
        return True, f"PDF gerado ({len(buf):,} bytes)", buf
    except Exception as e:
        logger.error("fechamento.pdf: %s", e)
        return False, str(e), None


def _etapa_backup(mes: int, ano: int) -> tuple[bool, str]:
    """Etapa 4: cria backup do banco de dados com nome datado."""
    try:
        from utils.backup import BackupManager  # ✅ FIX: caminho correto (utils/)
        mgr = BackupManager()
        caminho = mgr.realizar_backup(
            nome_customizado=f"fechamento_{ano}_{mes:02d}"
        )
        if caminho:
            return True, f"Backup salvo: {caminho.name}"
        return False, "Backup não foi criado."
    except Exception as e:
        logger.error("fechamento.backup: %s", e)
        return False, str(e)


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_fechamento_mes() -> None:
    """
    Renderiza a aba de fechamento de mês com duas sub-abas:
      • Fechamento Completo — executa banco de horas + Excel + PDF + backup em um clique
      • Exportação Avulsa   — gera Excel/PDF consolidado pontualmente (sem fechamento)

    A Exportação Avulsa foi integrada aqui (antes em Relatórios de Ponto) para centralizar
    tudo que envolve geração de consolidados mensais em um único lugar.
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Fechamento de Mês",
        subtitulo=(
            "Execute todas as etapas do fechamento em sequência com um único clique: "
            "banco de horas, Excel consolidado, PDF de resumo e backup automático."
        ),
        icone="🗓️",
    )

    _tab_fech, _tab_exp, _tab_cnab = st.tabs([
        "🚀 Fechamento Completo", "📦 Exportação Avulsa", "🏦 CNAB 240",
    ])

    with _tab_fech:

        # ── Seletor de período ────────────────────────────────────────────────────
        mes_ant, ano_ant = _mes_anterior()

        c1, c2, c3 = st.columns([1, 1, 2])
        with c1:
            mes_sel = st.selectbox(
                "Mês", range(1, 13), index=mes_ant - 1,
                format_func=MESES_DICT.get, key="fech_mes"
            )
        with c2:
            ano_sel = st.number_input(
                "Ano", min_value=2020, max_value=date.today().year + 1,  # ✅ FIX: permite fechar dezembro em janv. seguinte
                value=ano_ant, key="fech_ano"
            )
        with c3:
            st.write("")
            st.info(
                f"📅 Fechando: **{_nome_mes(int(mes_sel))} / {int(ano_sel)}**",
                icon=None
            )

        mes_sel = int(mes_sel)
        ano_sel = int(ano_sel)

        st.divider()

        # ── Prévia das etapas ────────────────────────────────────────────────────
        st.markdown("#### O que será feito:")
        col_e1, col_e2 = st.columns(2)
        with col_e1:
            st.markdown("""
            **1️⃣ Banco de Horas**
            Importa automaticamente todas as horas extras do ponto para o banco de horas
            de todos os funcionários ativos.

            **2️⃣ Excel Consolidado**
            Gera planilha com resumo geral, agrupamento por equipe e espelho
            individual de cada colaborador.
            """)
        with col_e2:
            st.markdown("""
            **3️⃣ PDF Consolidado**
            Gera relatório financeiro em PDF com totais de cada funcionário —
            pronto para arquivar ou enviar ao contador.

            **4️⃣ Backup Automático**
            Cria cópia de segurança do banco de dados com nome datado antes
            de qualquer alteração.
            """)

        st.divider()

        # ── Botão de execução ────────────────────────────────────────────────────
        if st.button(
            f"🚀 Fechar {_nome_mes(mes_sel)} / {ano_sel}",
            type="primary", width="stretch",
            key="btn_fechar_mes",
        ):
            st.session_state["fech_resultado"] = None
            st.session_state["fech_excel"]     = None
            st.session_state["fech_pdf"]       = None

            resultados = {}
            excel_bytes = None
            pdf_bytes   = None

            barra = st.progress(0, text="Iniciando fechamento...")

            # Etapa 1 — Banco de horas
            barra.progress(0.10, text="1/4 — Importando banco de horas...")
            ok1, msg1 = _etapa_banco_horas(mes_sel, ano_sel)
            resultados["banco_horas"] = (ok1, msg1)

            # Etapa 2 — Excel
            barra.progress(0.35, text="2/4 — Gerando Excel consolidado...")
            ok2, msg2, excel_bytes = _etapa_excel_consolidado(mes_sel, ano_sel)
            resultados["excel"] = (ok2, msg2)

            # Etapa 3 — PDF
            barra.progress(0.65, text="3/4 — Gerando PDF consolidado...")
            ok3, msg3, pdf_bytes = _etapa_pdf_consolidado(mes_sel, ano_sel)
            resultados["pdf"] = (ok3, msg3)

            # Etapa 4 — Backup
            barra.progress(0.90, text="4/4 — Criando backup...")
            ok4, msg4 = _etapa_backup(mes_sel, ano_sel)
            resultados["backup"] = (ok4, msg4)

            barra.progress(1.0, text="✅ Concluído!")
            barra.empty()

            # Salva resultados na sessão para exibir os downloads
            st.session_state["fech_resultado"] = resultados
            st.session_state["fech_excel"]     = excel_bytes
            st.session_state["fech_pdf"]       = pdf_bytes
            st.session_state["fech_periodo"]   = (mes_sel, ano_sel)
            st.rerun()

        # ── Resultados e downloads ───────────────────────────────────────────────
        resultado = st.session_state.get("fech_resultado")
        if resultado:
            mes_r, ano_r = st.session_state.get("fech_periodo", (mes_sel, ano_sel))
            nome_per = f"{_nome_mes(mes_r)}_{ano_r}"

            st.markdown(f"### ✅ Fechamento de {_nome_mes(mes_r)} / {ano_r}")

            # Status de cada etapa
            ICONES = {True: "✅", False: "❌"}
            NOMES  = {
                "banco_horas": "Banco de Horas",
                "excel":       "Excel Consolidado",
                "pdf":         "PDF Consolidado",
                "backup":      "Backup",
            }
            for chave, (ok, msg) in resultado.items():
                icone = ICONES[ok]
                # ✅ FIX: variável `cor` ("normal"/"inverse") era código morto — removida
                st.markdown(
                    f"{icone} **{NOMES.get(chave, chave)}** — "
                    f"{'✔ ' + msg if ok else '✖ ' + msg}"
                )

            # Erros
            erros = [NOMES[k] for k, (ok, _) in resultado.items() if not ok]
            if erros:
                st.warning(f"⚠️ {len(erros)} etapa(s) com erro: {', '.join(erros)}. "
                           "Verifique os logs para detalhes.")
            else:
                st.success("🎉 Todas as etapas concluídas com sucesso!")

            st.divider()

            # Botões de download
            st.markdown("#### 📥 Baixar Arquivos Gerados")
            dl_col1, dl_col2 = st.columns(2)

            excel_bytes = st.session_state.get("fech_excel")
            pdf_bytes   = st.session_state.get("fech_pdf")

            with dl_col1:
                if excel_bytes:
                    _st_download_button(
                        "📊 Baixar Excel Consolidado",
                        data=excel_bytes,
                        file_name=f"Fechamento_{nome_per}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                        key="dl_fech_excel",
                    )
                else:
                    st.button("📊 Excel não disponível", disabled=True, width="stretch", key="dl_fech_excel_off")

            with dl_col2:
                if pdf_bytes:
                    _st_download_button(
                        "📄 Baixar PDF Consolidado",
                        data=pdf_bytes,
                        file_name=f"Fechamento_{nome_per}.pdf",
                        mime="application/pdf", width="stretch",
                        key="dl_fech_pdf",
                    )
                else:
                    st.button("📄 PDF não disponível", disabled=True, width="stretch", key="dl_fech_pdf_off")

            # Limpar resultados
            st.divider()

            # ── Notificação WhatsApp ────────────────────────────────────────────
            st.markdown("#### 📲 Notificar Funcionários via WhatsApp")
            st.caption(
                "Envia uma mensagem automática para todos os funcionários com telefone cadastrado "
                "informando que o espelho de ponto do mês está disponível."
            )
            try:
                from utils.db import get_connection as _gc_wpp
                import pandas as _pd_wpp
                with _gc_wpp() as _conn_wpp:
                    _df_wpp = _pd_wpp.read_sql(
                        "SELECT nome, telefone FROM funcionarios "
                        "WHERE UPPER(TRIM(COALESCE(status,''))) = 'ATIVO' "
                        "AND telefone IS NOT NULL AND TRIM(telefone) != ''",
                        _conn_wpp,
                    )
                _total_wpp = len(_df_wpp)
            except Exception as _e_wpp_load:
                _df_wpp = None
                _total_wpp = 0
                logger.debug("fechamento: carregar telefones — %s", _e_wpp_load)

            if _total_wpp == 0:
                st.info("Nenhum funcionário com telefone cadastrado para notificar.")
            else:
                _msg_padrao = (
                    f"Olá, {{nome}}! 👋\n"
                    f"O espelho de ponto referente a *{_nome_mes(mes_r)}/{ano_r}* "
                    f"já está disponível para consulta no sistema Kitagawa.\n"
                    f"Qualquer dúvida, fale com o RH."
                )
                _msg_custom = st.text_area(
                    f"Mensagem ({_total_wpp} destinatário(s))",
                    value=_msg_padrao,
                    height=130,
                    key="fech_wpp_msg",
                    help="{nome} será substituído pelo nome de cada funcionário.",
                )

                _wpp_col1, _wpp_col2 = st.columns([2, 1])
                with _wpp_col1:
                    with st.expander(f"👥 Ver {_total_wpp} destinatário(s)"):
                        if _df_wpp is not None:
                            st.dataframe(_df_wpp[["nome", "telefone"]], width="stretch", hide_index=True)
                with _wpp_col2:
                    if st.button(
                        f"📲 Enviar para {_total_wpp} funcionário(s)",
                        type="primary", width="stretch",
                        key="btn_fech_wpp",
                    ):
                        try:
                            from abas.whatsapp import _link_wa_me, _salvar_mensagem
                            _enviados = 0
                            _erros_wpp = []
                            for _, _dest in (_df_wpp or _pd_wpp.DataFrame()).iterrows():
                                try:
                                    _nome_d = str(_dest["nome"])
                                    _tel_d  = str(_dest["telefone"])
                                    _txt_d  = _msg_custom.replace("{nome}", _nome_d.split()[0].capitalize())
                                    # Tenta envio via API; fallback silencioso para link
                                    try:
                                        from abas.whatsapp import _enviar_via_api, _ler_config
                                        _tok = _ler_config("wpp_token", "")
                                        if _tok:
                                            _enviar_via_api(_tel_d, _txt_d)
                                        else:
                                            _link_wa_me(_tel_d, _txt_d)
                                    except Exception as _ewpp:
                                        # ✅ FIX: registrar falha de envio WhatsApp
                                        logger.warning(
                                            "fechamento_mes: falha ao enviar WhatsApp "
                                            "para %s — %s", _nome_d, _ewpp
                                        )
                                    _salvar_mensagem(_nome_d, _tel_d, _txt_d, "enviado",
                                                     f"Fechamento {mes_r:02d}/{ano_r}")
                                    _enviados += 1
                                except Exception as _ew:
                                    _erros_wpp.append(str(_dest.get("nome", "?")))
                                    logger.debug("fechamento wpp: %s — %s", _dest.get("nome"), _ew)
                            if _enviados > 0:
                                st.success(f"✅ {_enviados} mensagem(ns) registrada(s) no histórico!")
                            if _erros_wpp:
                                st.warning(f"⚠️ Erro em: {', '.join(_erros_wpp)}")
                            st.caption("💡 Se a API não estiver configurada, use a aba WhatsApp para "
                                       "envio manual com link direto.")
                        except Exception as _e_wpp_env:
                            st.error(f"❌ Erro ao enviar: {_e_wpp_env}")

            st.divider()
            if st.button("🗑️ Limpar resultados", key="btn_fech_limpar"):
                for k in ("fech_resultado", "fech_excel", "fech_pdf", "fech_periodo"):
                    st.session_state.pop(k, None)
                st.rerun()


    with _tab_exp:
        st.subheader("📦 Exportação Consolidada Mensal")
        st.caption(
            "Gere Excel ou PDF consolidado de qualquer mês sem executar o fechamento completo. "
            "Útil para reprocessar um mês já fechado ou gerar relatório parcial."
        )
        try:
            from utils.exportacao_consolidada import (
                gerar_excel_consolidado,
                gerar_pdf_consolidado,
            )

            _meses_pt = [
                "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
            ]
            _hoje = date.today()

            _col1, _col2, _col3 = st.columns([2, 2, 3])
            with _col1:
                _mes_exp = st.selectbox(
                    "📅 Mês", _meses_pt,
                    index=_hoje.month - 1,
                    key="avul_mes",
                )
            with _col2:
                _ano_exp = st.number_input(
                    "Ano", min_value=2020, max_value=_hoje.year + 1,
                    value=_hoje.year, key="avul_ano",
                )
            with _col3:
                _incl_ind = st.checkbox(
                    "Incluir aba individual por funcionário",
                    value=True,
                    key="avul_individual",
                    help="Para equipes grandes (>30 func.), desmarque para gerar mais rápido.",
                )

            _mes_num_exp = _meses_pt.index(_mes_exp) + 1
            _nome_arq    = f"kitagawa_{_mes_exp.lower()}_{int(_ano_exp)}"

            # Chaves de session_state únicas por mês/ano — trocar período invalida cache
            _chave_xl  = f"_avul_xlsx_{_mes_num_exp}_{int(_ano_exp)}"
            _chave_pdf = f"_avul_pdf_{_mes_num_exp}_{int(_ano_exp)}"

            _cx, _cp = st.columns(2)
            with _cx:
                if st.button(
                    "📊 Gerar Excel Consolidado",
                    type="primary", width="stretch",
                    key="btn_avul_xlsx",
                ):
                    _barra_x = st.progress(0, text="Iniciando...")
                    try:
                        with st.spinner("Gerando planilha..."):
                            _xbytes = gerar_excel_consolidado(
                                mes=_mes_num_exp,
                                ano=int(_ano_exp),
                                incluir_individuais=_incl_ind,
                                progresso_callback=lambda v: _barra_x.progress(
                                    v, text=f"Calculando... {int(v * 100)}%"
                                ),
                            )
                        _barra_x.progress(1.0, text="Concluído!")
                        st.session_state[_chave_xl] = _xbytes
                        st.success(f"✅ Excel gerado — {_mes_exp}/{int(_ano_exp)}")
                    except Exception as _ex:
                        _barra_x.empty()
                        st.error(f"❌ Erro ao gerar Excel: {_ex}")
                        logger.exception("Exportação avulsa Excel: %s", _ex)

                # Botão de download fora do if → persiste no rerun causado pelo clique
                if _chave_xl in st.session_state:
                    _st_download_button(
                        "⬇️ Baixar Excel",
                        data=st.session_state[_chave_xl],
                        file_name=f"{_nome_arq}_consolidado.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                        key="dl_avul_xlsx",
                    )

            with _cp:
                if st.button(
                    "📕 Gerar PDF Consolidado", width="stretch",
                    key="btn_avul_pdf",
                ):
                    try:
                        with st.spinner("Gerando PDF..."):
                            _pbytes = gerar_pdf_consolidado(
                                mes=_mes_num_exp,
                                ano=int(_ano_exp),
                            )
                        st.session_state[_chave_pdf] = _pbytes
                        st.success(f"✅ PDF gerado — {_mes_exp}/{int(_ano_exp)}")
                    except Exception as _ep:
                        st.error(f"❌ Erro ao gerar PDF: {_ep}")
                        logger.exception("Exportação avulsa PDF: %s", _ep)

                # Botão de download fora do if → persiste no rerun causado pelo clique
                if _chave_pdf in st.session_state:
                    _st_download_button(
                        "⬇️ Baixar PDF",
                        data=st.session_state[_chave_pdf],
                        file_name=f"{_nome_arq}_consolidado.pdf",
                        mime="application/pdf", width="stretch",
                        key="dl_avul_pdf",
                    )

            with st.expander("ℹ️ O que cada aba do Excel contém?"):
                st.markdown("""
| Aba | Conteúdo |
|---|---|
| **Índice** | Legenda de cores, lista de abas e data de geração |
| **Resumo Geral** | Uma linha por funcionário com todos os totais: horas normais, extras 50%/100%, noturno, DSR, 1/3 férias e **total bruto** |
| **Por Equipe** | Agrupamento financeiro consolidado por equipe/setor, com alertas de extras excessivas |
| **[Nome do funcionário]** | Espelho de ponto diário completo + resumo financeiro individual |
                """)

        except Exception as _e_avul:
            st.error(f"❌ Módulo de exportação indisponível: {_e_avul}")

    with _tab_cnab:
        st.markdown("### 🏦 Gerar Arquivo CNAB 240 — Pagamento de Salários")
        st.caption(
            "Gera arquivo de remessa bancária para crédito em conta de todos os funcionários ativos. "
            "Compatível com BB, CEF, Bradesco e Itaú."
        )
        try:
            from utils.cnab import gerar_cnab240, _BANCOS
        except ImportError:
            try:
                from cnab import gerar_cnab240, _BANCOS
            except ImportError:
                st.error("❌ Módulo CNAB não encontrado.")
                _BANCOS = {}
                gerar_cnab240 = None  # type: ignore

        if gerar_cnab240 is not None:
            c1, c2 = st.columns(2)
            with c1:
                _mes_c, _ano_c = _mes_anterior()
                _mes_cnab = st.selectbox("Mês de competência", range(1, 13), index=_mes_c - 1, format_func=MESES_DICT.get, key="fech_cnab_mes")
                _ano_cnab = st.number_input("Ano", 2020, date.today().year + 1, _ano_c, key="fech_cnab_ano")
                _banco = st.selectbox(
                    "Banco",
                    list(_BANCOS.keys()),
                    format_func=lambda k: f"{k} — {_BANCOS[k]}",
                    key="fech_cnab_banco",
                )
            with c2:
                _cnpj_emp = st.text_input("CNPJ da empresa", value=_dados_empresa()["cnpj"], placeholder="00.000.000/0001-00", key="fech_cnab_cnpj")
                _nome_emp = st.text_input("Nome da empresa", value=_dados_empresa()["nome"], key="fech_cnab_nome")
                _agencia  = st.text_input("Agência", placeholder="0001", key="fech_cnab_ag")
                _conta    = st.text_input("Conta corrente", placeholder="123456", key="fech_cnab_cc")

            if st.button("⚙️ Gerar CNAB 240", type="primary", width="stretch", key="fech_cnab_gerar"):
                if not _cnpj_emp.strip():
                    st.error("Informe o CNPJ da empresa.")
                else:
                    try:
                        import pandas as _pd
                        from utils.db import get_connection as _gc
                    except ImportError:
                        from db import get_connection as _gc
                        import pandas as _pd
                    try:
                        with _gc() as _conn:
                            _df = _pd.read_sql(
                                """SELECT nome,
                                          COALESCE(salario_base, 0) AS salario_base,
                                          COALESCE(agencia_banco, '') AS agencia_banco,
                                          COALESCE(conta_banco, '') AS conta_banco,
                                          COALESCE(banco_codigo, ?) AS banco_codigo
                                   FROM funcionarios
                                   WHERE status = 'Ativo'
                                   ORDER BY nome""",
                                _conn,
                                params=(_banco,),
                            )
                        if _df.empty:
                            st.warning("Nenhum funcionário ativo encontrado.")
                        else:
                            _cnab_txt = gerar_cnab240(
                                funcionarios=_df,
                                banco=_banco,
                                agencia_empresa=_agencia,
                                conta_empresa=_conta,
                                cnpj_empresa=_cnpj_emp,
                                nome_empresa=_nome_emp or "KITAGAWA",
                                mes=int(_mes_cnab),
                                ano=int(_ano_cnab),
                            )
                            _nome_arq = f"CNAB240_{_banco}_{int(_ano_cnab)}{int(_mes_cnab):02d}.rem"
                            st.session_state["_fech_cnab_bytes"] = _cnab_txt.encode("utf-8")
                            st.session_state["_fech_cnab_nome"]  = _nome_arq
                            st.success(f"✅ CNAB gerado — {len(_df)} funcionários | {len(_cnab_txt)} chars")
                    except Exception as _e_cnab:
                        st.error(f"❌ Erro ao gerar CNAB: {_e_cnab}")

            if "_fech_cnab_bytes" in st.session_state:
                _st_download_button(
                    "⬇️ Baixar arquivo CNAB 240",
                    data=st.session_state["_fech_cnab_bytes"],
                    file_name=st.session_state.get("_fech_cnab_nome", "CNAB240.rem"),
                    mime="application/octet-stream",
                    width="stretch",
                    key="fech_cnab_dl",
                )
