try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): pass

# -*- coding: utf-8 -*-
"""
utils/funcionarios_cadastro.py
================================
Formulário de cadastro e adição manual de funcionários.
Extraído de funcionarios.py — responsabilidade única.
"""
import html as _html_mod
import io
import logging
import re
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

logger = logging.getLogger(__name__)
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Optional

from utils.db import get_connection
from utils.download_utils import download_button as _st_download_button
from utils.cpf_cripto import (
    cifrar_cpf, decifrar_cpf, cpf_para_exibicao,
    validar_cpf_formato as _validar_cpf_formato,
    validar_pis as _validar_pis,
)
from utils.funcionarios import (
    _fmt_data_br, _parse_data_iso, _formatar_telefone, _invalidar_cache,
)

try:
    from utils.audit import audit as _audit
except ImportError:
    _audit = None



def secao_cadastro() -> None:
    """Seção 1 — Formulário de cadastro de novo funcionário."""

    # ─────────────────────────────────────────────────────────
    # ════════════════════════════════════════════════════════════
    # SEÇÃO 1 — FORMULÁRIO DE CADASTRO
    # ════════════════════════════════════════════════════════════
    # 1. FORMULÁRIO: ADICIONAR NOVO FUNCIONÁRIO
    # ─────────────────────────────────────────────────────────
    with st.expander("➕ Adicionar Novo Funcionário manualmente"):
        # ── CSS para o layout de ficha ────────────────────────────────────
        st.markdown("""
        <style>
        .ficha-section {
            background: var(--background-color,#f8f9fb);
            border: 1px solid rgba(30,90,180,0.18);
            border-left: 4px solid #1d74e7;
            border-radius: 0 8px 8px 0;
            padding: 8px 14px 4px;
            margin: 6px 0 10px;
        }
        .ficha-section-title {
            font-size: 11px;
            font-weight: 700;
            letter-spacing: .8px;
            text-transform: uppercase;
            color: #1d74e7;
            margin-bottom: 6px;
        }
        </style>
        """, unsafe_allow_html=True)

        st.markdown(
            "<div style='border:1px solid rgba(30,90,180,.2);border-radius:10px;"
            "padding:16px 18px 4px;background:var(--background-color,#fff)'>"
            "<div style='font-size:13px;font-weight:700;color:var(--accent,#1a3a5c);letter-spacing:.5px;"
            "text-align:center;border-bottom:2px solid #1d74e7;padding-bottom:6px;margin-bottom:14px'>"
            "📋 ROTEIRO PARA ADMISSÃO DE EMPREGADOS</div>",
            unsafe_allow_html=True,
        )

        with st.form("form_novo_func_manual", clear_on_submit=True):

            # ── BLOCO 1: IDENTIFICAÇÃO ─────────────────────────────────────
            st.markdown("<div class='ficha-section'><div class='ficha-section-title'>👤 Identificação</div></div>",
                        unsafe_allow_html=True)

            contrat_cad = st.text_input(
                "Proprietário / Contratado por",
                placeholder="Nome do proprietário (opcional)",
            )
            nome_cad = st.text_input("NOME COMPLETO *", placeholder="Nome como na CTPS")

            c1, c2, c3 = st.columns([3, 2, 1.5])
            func_cad      = c1.text_input("CARGO / FUNÇÃO", help="Cargo conforme consta ou constará na CTPS.")
            salario_cad   = c2.number_input(
                "SALÁRIO BASE (R$)", min_value=0.0, step=100.0,
                help="Para Diarista: informe o valor de 1 dia. Para Por Hora: informe o valor de 1 hora.",
            )
            tipo_sal_cad  = c3.selectbox(
                "TIPO", ["Mensal", "Por Hora", "Quinzenal", "Comissão", "Diarista"],
                help="Define como o salário líquido é calculado no holerite.",
            )

            c4, c5, c6 = st.columns([2, 2, 1])
            cpf_cad  = c4.text_input(
                "CPF", placeholder="000.000.000-00",
                help="CPF é criptografado e armazenado com segurança (LGPD art. 11).",
            )
            rg_cad   = c5.text_input("RG", placeholder="00.000.000")
            rg_uf    = c6.text_input("UF do RG", placeholder="SP")

            c7, c8, c9 = st.columns([3, 1.5, 1.5])
            titulo_cad = c7.text_input("TÍTULO DE ELEITOR", placeholder="0000 0000 0000")
            zona_cad   = c8.text_input("ZONA", placeholder="164")
            secao_cad  = c9.text_input("SEÇÃO", placeholder="0039")

            c10, c11 = st.columns(2)
            grau_cad = c10.selectbox("GRAU DE INSTRUÇÃO", [
                "Analfabeto", "Fundamental Incompleto", "Fundamental Completo",
                "Médio Incompleto", "Médio Completo",
                "Superior Incompleto", "Superior Completo", "Pós-Graduação",
            ])
            estado_civil_cad = c11.selectbox("ESTADO CIVIL", [
                "Solteiro(a)", "Casado(a)", "Divorciado(a)", "Viúvo(a)", "União Estável",
            ])

            # ── BLOCO 2: CTPS / PIS ────────────────────────────────────────
            st.markdown("<div class='ficha-section'><div class='ficha-section-title'>📄 CTPS / PIS</div></div>",
                        unsafe_allow_html=True)

            c12, c13, c14, c15 = st.columns([2, 1.5, 1, 2])
            ctps_cad      = c12.text_input(
                "CTPS Nº",
                help="Número da Carteira de Trabalho e Previdência Social. Obrigatório para registro em CLT.",
            )
            ctps_serie_cad= c13.text_input(
                "Série",
                help="Série da CTPS, geralmente 3 dígitos impressos abaixo do número.",
            )
            ctps_uf_cad   = c14.text_input("UF", placeholder="SP")
            pis_cad       = c15.text_input(
                "PIS / NIT",
                placeholder="000.00000.00-0",
                help="PIS (trabalhador CLT) ou NIT (contribuinte individual). 11 dígitos no cartão do trabalhador ou extrato do CAGED.",
            )

            # ── BLOCO 3: CONTATO / ENDEREÇO ────────────────────────────────
            st.markdown("<div class='ficha-section'><div class='ficha-section-title'>📍 Contato e Endereço</div></div>",
                        unsafe_allow_html=True)

            tel_cad      = st.text_input("📱 TELEFONE PARA CONTATO / WHATSAPP", placeholder="(17) 99820-7322")
            email_cad    = st.text_input("✉️ E-MAIL (opcional)", placeholder="nome@exemplo.com",
                                         help="Para enviar aviso e recibo de férias, contrato e outros documentos.")
            endereco_cad = st.text_input("ENDEREÇO PARA CORRESPONDÊNCIA / CAIXA ECONÔMICA FEDERAL",
                                         placeholder="Rua, número, bairro, cidade")

            # ── BLOCO 4: DADOS OPERACIONAIS ────────────────────────────────
            st.markdown("<div class='ficha-section'><div class='ficha-section-title'>⚙️ Dados Operacionais</div></div>",
                        unsafe_allow_html=True)

            c16, c17, c18, c19 = st.columns([1.5, 1, 1, 1.5])
            matr_cad      = c16.text_input(
                "MATRÍCULA CBO",
                help="Código Brasileiro de Ocupações. Usado no eSocial e RAIS. Ex: 6220-10 (Trabalhador Agropecuário).",
            )
            turn_cad      = c17.selectbox(
                "TURNO", ["T.A", "T.B", "ADM"],
                help="T.A = Turno da manhã, T.B = Turno da tarde/noite, ADM = Administrativo.",
            )
            eq_cad        = c18.text_input(
                "EQUIPE",
                help="Equipe ou setor do colaborador. Usado para filtros nos relatórios.",
            )
            try:
                from config import Config as _CfgEsc
                _opcoes_esc_cad = _CfgEsc.schedule.ESCALAS_DISPONIVEIS + ["ADM", "DIARISTA"]
            except Exception:
                _opcoes_esc_cad = ["4x2","5x1","5x2","6x1","12x36","24x48","3x3","2x2","4x3","ADM","DIARISTA"]
            _opcoes_esc_cad = list(dict.fromkeys(_opcoes_esc_cad))
            escala_cad    = c19.selectbox(
                "ESCALA", _opcoes_esc_cad,
                help="Define o ciclo de trabalho e folgas. Impacta cálculo de horas extras, banco de horas e adicional noturno.",
            )
            if escala_cad == "DIARISTA":
                st.caption(
                    "💡 **Diarista:** informe no Salário Base o valor de **1 dia** de trabalho "
                    "(ex: R$ 150,00). O sistema calcula automaticamente "
                    "o total pelos dias registrados no mês."
                )

            c20, c21 = st.columns(2)
            admissao_cad      = c20.date_input(
                "DATA DE ADMISSÃO", value=date.today(),
                help="Data de início do vínculo empregatício. Usada para cálculo de férias, 13º e tempo de serviço.", format="DD/MM/YYYY")
            inicio_escala_cad = c21.date_input(
                "📅 INÍCIO DA ESCALA",
                value=date.today(),
                help="Data de referência para o ciclo. Obrigatório para 6x1, 4x2 e 12x36.", format="DD/MM/YYYY")

            c_nasc1, c_nasc2 = st.columns(2)
            nasc_cad = c_nasc1.text_input(
                "🎂 DATA DE NASCIMENTO (DD-MM-AAAA)",
                placeholder="DD-MM-AAAA",
                help="Ex: 15-05-1990. Usado para alertas de aniversário e ficha do colaborador.",
                key="cad_nascimento",
            )

            horario_cad = c_nasc2.text_input(
                "HORÁRIO DE TRABALHO", placeholder="Ex: 06h00 às 14h00",
                help="Horário padrão que aparece no holerite e nos relatórios. Não afeta o cálculo automático do ponto.",
            )

            c22, c23 = st.columns(2)
            tipo_contrato_cad = c22.selectbox(
                "📋 TIPO DE CONTRATO",
                ["CLT", "Experiência 45 dias", "Experiência 90 dias", "Temporário", "Estágio"],
                key="cad_tipo_contrato",
                help="CLT = contrato por prazo indeterminado. Experiência = prazo determinado renovável uma vez (CLT art. 445).",
            )
            _dias_exp = 45 if "45" in tipo_contrato_cad else (90 if "90" in tipo_contrato_cad else 0)
            _default_fim_exp = (
                admissao_cad + timedelta(days=_dias_exp)
                if _dias_exp else admissao_cad
            )
            fim_exp_cad = c23.date_input(
                "📅 FIM DO CONTRATO DE EXPERIÊNCIA",
                value=_default_fim_exp,
                help="Preencha apenas para contratos de experiência.",
                disabled=(
                    _dias_exp == 0
                    and "Experiência" not in tipo_contrato_cad
                    and "Temporário" not in tipo_contrato_cad
                ), format="DD/MM/YYYY") if (_dias_exp > 0 or "Temporário" in tipo_contrato_cad) else None

            # ── BLOCO 5: INFORMAÇÕES COMPLEMENTARES ────────────────────────
            st.markdown("<div class='ficha-section'><div class='ficha-section-title'>📝 Informações Complementares</div></div>",
                        unsafe_allow_html=True)

            c24, c25 = st.columns([1, 2])
            agente_nocivo_cad = c24.selectbox(
                "EXPOSTO A AGENTE NOCIVO", ["Não", "Sim"],
                help="Exposição a agentes físicos, químicos ou biológicos que exijam PPP/LTCAT. Impacta aposentadoria especial.",
            )
            agente_qual_cad   = c25.text_input(
                "QUAL agente nocivo",
                placeholder="Descreva o agente nocivo...",
                disabled=(agente_nocivo_cad == "Não"),
                help="Ex: Ruído acima de 85 dB, calor, agrotóxico. Conforme laudo PPRA/PGR.",
            )

            c26, c27, c28 = st.columns([1, 2, 1])
            reside_cad    = c26.selectbox(
                "RESIDE NA PROPRIEDADE", ["Não", "Sim"],
                help="Colaborador que mora no local de trabalho pode ter desconto de até 25% do salário pelo fornecimento de moradia (CLT art. 82).",
            )
            sindicato_cad = c27.text_input(
                "SINDICATO DA CATEGORIA",
                help="Nome do sindicato representativo. Usado no cabeçalho da rescisão e para calcular contribuição sindical.",
            )
            dep_cad       = c28.number_input(
                "DEPENDENTES (Sal. Família)",
                min_value=0, max_value=20, step=1,
                help="Número de filhos até 14 anos (ou inválidos de qualquer idade) com direito ao Salário Família. Impacta o benefício no holerite.",
            )

            st.markdown("</div>", unsafe_allow_html=True)
            st.markdown("")
            submitted = st.form_submit_button(
                "✅ Salvar Ficha de Admissão",
                type="primary",
                width="stretch",
            )

            if submitted:
                if not nome_cad or not nome_cad.strip():
                    st.warning("⚠️ O nome é obrigatório.")
                elif cpf_cad and cpf_cad.strip() and not _validar_cpf_formato(cpf_cad):
                    st.warning("⚠️ CPF inválido. Verifique os dígitos verificadores.")
                elif pis_cad and pis_cad.strip() and not _validar_pis(pis_cad):
                    st.warning("⚠️ PIS/NIT inválido. Verifique os 11 dígitos.")
                else:
                    _cpf_limpo    = cpf_cad.strip() if cpf_cad and cpf_cad.strip() else None
                    _cpf_duplicado = False

                    if _cpf_limpo:
                        try:
                            from utils.cpf_cripto import buscar_por_cpf_cifrado
                            with get_connection() as _conn_cpf:
                                _existentes = buscar_por_cpf_cifrado(_conn_cpf, _cpf_limpo)
                                if _existentes:
                                    st.error(
                                        f"⚠️ CPF já cadastrado para: **{_existentes[0]}**. "
                                        "Verifique os dados."
                                    )
                                    _cpf_duplicado = True
                        except Exception as _e_cpf:
                            logger.debug("Verificação de CPF duplicado indisponível: %s", _e_cpf)

                    if not _cpf_duplicado:
                        _erro_cadastro = None
                        _cpf_cifrado = None
                        if _cpf_limpo:
                            try:
                                _cpf_cifrado = cifrar_cpf(_cpf_limpo)
                            except RuntimeError as _e_cripto:
                                st.error(f"❌ {_e_cripto}")
                                _cpf_duplicado = True  # bloqueia o INSERT
                        if not _cpf_duplicado:
                            with st.spinner("⏳ Cadastrando funcionário..."):
                                with get_connection() as conn:
                                    try:
                                        conn.execute(
                                            """
                                            INSERT INTO funcionarios
                                            (nome, matricula, funcao, turno, tipo_escala, equipe,
                                             salario_base, data_admissao, data_inicio_escala,
                                             cpf, contratado_proprietario, telefone,
                                             tipo_contrato, data_fim_experiencia,
                                             rg, rg_uf, titulo_eleitor, zona_eleitoral, secao_eleitoral,
                                             grau_instrucao, estado_civil,
                                             ctps, ctps_serie, ctps_uf, pis,
                                             endereco, agente_nocivo, agente_nocivo_qual,
                                             reside_propriedade, horario_trabalho,
                                             sindicato, dependentes_salario_familia, tipo_salario,
                                             data_nascimento, status)
                                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                            """,
                                            (
                                                nome_cad.upper().strip(),
                                                matr_cad.strip() if matr_cad else None,
                                                func_cad.upper().strip(),
                                                turn_cad,
                                                escala_cad,
                                                eq_cad.upper().strip(),
                                                salario_cad,
                                                admissao_cad.strftime("%Y-%m-%d"),
                                                inicio_escala_cad.strftime("%Y-%m-%d"),
                                                _cpf_cifrado,
                                                contrat_cad.strip().upper() if contrat_cad else None,
                                                re.sub(r"\D", "", tel_cad) if tel_cad else None,
                                                tipo_contrato_cad,
                                                fim_exp_cad.strftime("%Y-%m-%d") if fim_exp_cad else None,
                                                rg_cad.strip() if rg_cad else None,
                                                rg_uf.strip().upper() if rg_uf else None,
                                                titulo_cad.strip() if titulo_cad else None,
                                                zona_cad.strip() if zona_cad else None,
                                                secao_cad.strip() if secao_cad else None,
                                                grau_cad,
                                                estado_civil_cad,
                                                ctps_cad.strip() if ctps_cad else None,
                                                ctps_serie_cad.strip() if ctps_serie_cad else None,
                                                ctps_uf_cad.strip().upper() if ctps_uf_cad else None,
                                                pis_cad.strip() if pis_cad else None,
                                                endereco_cad.strip() if endereco_cad else None,
                                                agente_nocivo_cad,
                                                agente_qual_cad.strip() if agente_qual_cad else None,
                                                reside_cad,
                                                horario_cad.strip() if horario_cad else None,
                                                sindicato_cad.strip() if sindicato_cad else None,
                                                int(dep_cad) if dep_cad else 0,
                                                tipo_sal_cad,
                                                _parse_data_iso(nasc_cad) if nasc_cad and nasc_cad.strip() else None,
                                                'Ativo',
                                            ),
                                        )
                                    except Exception as e:
                                        _erro_cadastro = e
                            if _erro_cadastro:
                                _exibir_erro(_erro_cadastro, "Funcionarios Cadastro")
                            else:
                                st.success(
                                    f"✅ Funcionário **{nome_cad.upper().strip()}** cadastrado com sucesso!"
                                )
                                try:
                                    if _audit:
                                        _audit.registrar_criacao(
                                            "funcionarios", 0,
                                            {"nome": nome_cad.upper().strip(), "funcao": func_cad, "status": "Ativo"},
                                        )
                                except Exception:
                                    pass
                                # Oferecer geração de OS imediata
                                st.info("📋 **NR-01**: Gere a Ordem de Serviço agora e colha a assinatura antes de iniciar as atividades.", icon="⚠️")
                                try:
                                    try:
                                        from utils.ordem_servico import gerar_pdf_os
                                    except ImportError:
                                        from ordem_servico import gerar_pdf_os
                                    _pdf_os = gerar_pdf_os(
                                        nome_funcionario=nome_cad.upper().strip(),
                                        funcao=(func_cad or "").upper().strip(),
                                        data_emissao=str(__import__("datetime").date.today()),
                                    )
                                    st.download_button(
                                        "📄 Baixar OS para impressão e assinatura",
                                        data=_pdf_os,
                                        file_name=f"OS_{nome_cad.split()[0]}_{__import__('datetime').date.today()}.pdf",
                                        mime="application/pdf",
                                        key=f"os_adm_{nome_cad}",
                                        type="primary",
                                        width="stretch",
                                    )
                                    botao_imprimir_pdf(_pdf_os)
                                    try:
                                        from utils.assinaturas import botao_enviar_assinatura as _assinar
                                    except ImportError:
                                        from assinaturas import botao_enviar_assinatura as _assinar
                                    _assinar("os_nr01", nome_cad.upper().strip(), "Ordem de Serviço NR-01",
                                             f"OS_{nome_cad.split()[0]}_{__import__('datetime').date.today()}.pdf",
                                             _pdf_os, key=f"os_assinar_{nome_cad}")
                                except Exception as _e_os_adm:
                                    pass  # PDF opcional — não bloqueia o cadastro
                                _invalidar_cache()
                                try:
                                    from utils.onboarding import criar_checklist as _criar_onboarding
                                    _n_ob = _criar_onboarding(nome_cad.upper().strip())
                                    if _n_ob:
                                        st.toast(
                                            f"🧭 Onboarding: {_n_ob} tarefas criadas para {nome_cad.upper().strip()}",
                                            icon="🧭",
                                        )
                                except Exception as _e_ob:
                                    logger.debug("onboarding auto-trigger: %s", _e_ob)
                                if email_cad and email_cad.strip():
                                    try:
                                        with get_connection() as _conn_em:
                                            _conn_em.execute("UPDATE funcionarios SET email=? WHERE nome=?",
                                                             (email_cad.strip().lower(), nome_cad.upper().strip()))
                                    except Exception as _e_em:
                                        logger.warning("cadastro: e-mail não gravado: %s", _e_em)
                                try:
                                    from utils.webhooks import disparar as _disparar_wh
                                except ImportError:
                                    from webhooks import disparar as _disparar_wh
                                _disparar_wh("funcionario.admitido", {
                                    "nome": nome_cad.upper().strip(), "funcao": func_cad.upper().strip(),
                                    "equipe": eq_cad.upper().strip(),
                                    "data_admissao": admissao_cad.strftime("%Y-%m-%d"),
                                })
                            st.rerun()
