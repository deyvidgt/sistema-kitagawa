# -*- coding: utf-8 -*-
"""
abas/tab_holerite.py
====================
Tab "Gerar Holerite PDF" extraída de decimo_terceiro.py.
"""
from __future__ import annotations
import logging

try:
    from utils.constantes_trabalhistas import (
        SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
        ADICIONAL_NOTURNO, ADICIONAL_HORA_EXTRA_50, ADICIONAL_HORA_EXTRA_100,
    )
except ImportError:
    try:
        from constantes_trabalhistas import (
            SALARIO_MINIMO, JORNADA_MENSAL, FGTS_ALIQUOTA,
            ADICIONAL_NOTURNO, ADICIONAL_HORA_EXTRA_50, ADICIONAL_HORA_EXTRA_100,
        )
    except ImportError:
        SALARIO_MINIMO = 1518.00
        JORNADA_MENSAL = 220.0
        FGTS_ALIQUOTA  = 0.08
        ADICIONAL_NOTURNO = 0.20
        ADICIONAL_HORA_EXTRA_50 = 0.50
        ADICIONAL_HORA_EXTRA_100 = 1.00
from utils.download_utils import download_button as _st_download_button

import io
import re
import zipfile
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

from config import Config
from utils.db import get_connection
from utils.calculos import calcular_pagamento
from utils.descontos import criar_tabela_descontos, obter_descontos
from utils.formatadores import formatar_moeda

try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

# Helper local — lê credencial do WhatsApp sem importar o módulo inteiro
def _ler_wpp_config(chave: str) -> str:
    """Lê configuração do WhatsApp do banco. Retorna '' se indisponível."""
    try:
        from utils.db_config import get_configuracao
        return str(get_configuracao(f"whatsapp_{chave}", default="") or "")
    except Exception:
        return ""


def _dados_cadastrais(nome: str) -> dict:
    """Busca o registro completo de um funcionário pelo nome."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM funcionarios WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) LIMIT 1",
                (nome,),
            ).fetchone()
            if row:
                cols = [d[1] for d in conn.execute("PRAGMA table_info(funcionarios)").fetchall()]
                return dict(zip(cols, row))
    except Exception:
        pass
    return {"nome": nome}


def _registros_ponto(nome: str, filtro_mes: str) -> pd.DataFrame:
    """Retorna os registros de ponto do funcionário no mês indicado."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM registros WHERE nome=? AND data LIKE ? ORDER BY data ASC",
                conn, params=[nome, f"{filtro_mes}%"],
            )
    except Exception:
        return pd.DataFrame()


# Re-exportação para compatibilidade com patches de teste
try:
    from utils.pdf_folha import gerar_folha_pagamento  # noqa: F401
except ImportError:
    gerar_folha_pagamento = None  # type: ignore[assignment]


def _gerar_pdf(dados_func: dict, df_ponto: pd.DataFrame,
               mes_num: int, ano: int, descontos: list,
               resultado_pag: dict | None = None) -> bytes:
    """Gera o PDF do holerite e retorna os bytes.

    Args:
        resultado_pag: resultado pré-calculado de calcular_pagamento() — se fornecido,
                       evita recalcular as horas (otimização quando já foi calculado
                       para exibir as métricas na UI).
    """
    from utils.pdf_folha import gerar_folha_pagamento
    try:
        from utils.pdf_base import get_logo_path as _get_logo_path
    except ImportError:
        from pdf_base import get_logo_path as _get_logo_path
    logo = _get_logo_path() or str(Config.paths.LOGO_PATH)
    sal  = float(dados_func.get("salario_base") or 0)
    # ✅ Otimização: reutilizar resultado já calculado para exibição das métricas,
    # evitando calcular_pagamento() duas vezes para o mesmo DataFrame.
    if resultado_pag is None:
        resultado_pag = calcular_pagamento(df_ponto if not df_ponto.empty else pd.DataFrame(), sal)
    return gerar_folha_pagamento(dados_func, resultado_pag, mes_num, ano, logo, df_ponto, descontos=descontos)


def _modo_todos(df_func: pd.DataFrame, mes_label: str, mes_num: int, ano: int,
                filtro_mes: str) -> None:
    """Gera ZIP com holerites de todos os funcionários ativos."""
    nomes_ativos = df_func[df_func["status"].str.strip().str.lower() == "ativo"]["nome"].tolist()

    st.info(
        f"📦 Modo **Todos** — {len(nomes_ativos)} colaborador(es) ativo(s) · "
        f"**{mes_label}/{ano}** · resultado em ZIP."
    )

    chave_zip = f"_tab6_zip_todos_{mes_num}_{ano}"

    if chave_zip not in st.session_state:
        if st.button(f"🗂️ Gerar ZIP — Holerites {mes_label}/{ano}",
                     type="primary", width="stretch", key="tab6_gerar_todos"):
            criar_tabela_descontos()
            logo = str(Config.paths.LOGO_PATH)
            prog = st.progress(0, text="Preparando...")
            buf_zip = io.BytesIO()
            erros: list[str] = []

            with zipfile.ZipFile(buf_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                for i, nome in enumerate(nomes_ativos):
                    prog.progress((i + 1) / max(len(nomes_ativos), 1),
                                  text=f"Gerando: {nome} ({i + 1}/{len(nomes_ativos)})")
                    try:
                        dados  = _dados_cadastrais(nome)
                        ponto  = _registros_ponto(nome, filtro_mes)
                        desc   = obter_descontos(nome, mes_num, ano)
                        sal    = float(dados.get("salario_base") or 0)
                        res    = calcular_pagamento(ponto if not ponto.empty else pd.DataFrame(), sal)

                        from utils.pdf_folha import gerar_folha_pagamento
                        pdf = gerar_folha_pagamento(dados, res, mes_num, ano, logo,
                                                    ponto, descontos=desc)
                        nm_safe = re.sub(r"[^\w\s-]", "", nome).strip().replace(" ", "_")[:50]
                        nm_safe = nm_safe or f"Func_{i+1}"  # fallback para nomes com só especiais
                        zf.writestr(f"Holerite_{nm_safe}_{mes_label}-{ano}.pdf", pdf)
                    except Exception as e:
                        erros.append(f"{nome}: {e}")

            prog.empty()
            buf_zip.seek(0)
            st.session_state[chave_zip] = buf_zip.read()

            if erros:
                with st.expander(f"⚠️ {len(erros)} erro(s) — clique para ver"):
                    for err in erros:
                        st.caption(f"• {err}")
            st.rerun()
    else:
        st.success(f"✅ ZIP gerado com holerites de {len(nomes_ativos)} colaborador(es).")
        _st_download_button(
            f"⬇️ Baixar ZIP — Holerites {mes_label}/{ano}",
            data=st.session_state[chave_zip],
            file_name=f"Holerites_{mes_label}-{ano}.zip",
            mime="application/zip",
            width="stretch",
            type="primary",
            key=f"tab6_dl_zip_{mes_num}_{ano}",
        )
        if st.button("🔄 Regenerar ZIP", key="tab6_reset_zip",
                     width="stretch", help="Regenerar com dados atualizados"):
            del st.session_state[chave_zip]
            st.rerun()


def _modo_individual(nome: str, mes_label: str, mes_num: int, ano: int,
                     filtro_mes: str) -> None:
    """Gera holerite PDF de um único funcionário."""
    dados  = _dados_cadastrais(nome)
    campos_vazios = [k for k in ("funcao", "turno", "salario_base", "data_admissao", "equipe")
                     if not dados.get(k)]
    if campos_vazios:
        st.warning(f"⚠️ Cadastro incompleto: **{', '.join(campos_vazios)}** "
                   f"estão vazios para **{nome}**. Preencha em Funcionários.")

    ponto = _registros_ponto(nome, filtro_mes)
    sal   = float(dados.get("salario_base") or 0)

    if not ponto.empty:
        res = calcular_pagamento(ponto, sal)
        c1, c2, c3 = st.columns(3)
        c1.metric("Dias registrados", len(ponto))
        c2.metric("H. extras", f"{num_br(res.get('total_horas_extras', 0), '.1f')}h")
        c3.metric("Salário base", formatar_moeda(sal))
    else:
        st.info(f"Nenhum registro de ponto para {nome} em {mes_label}/{ano}.")

    if st.button("🧾 Gerar Holerite PDF", type="primary",
                 width="stretch", key="tab6_gerar"):
        try:
            criar_tabela_descontos()
            desc  = obter_descontos(nome, mes_num, ano)
            # Fallback: descontos editados na tab5 mas ainda não salvos no banco
            chave_desc = f"_tab5_desc_{nome}_{mes_num}_{ano}"
            if not desc and chave_desc in st.session_state:
                desc = [d for d in st.session_state[chave_desc]
                        if d.get("descricao") and float(d.get("valor") or 0) > 0]

            pdf = _gerar_pdf(dados, ponto, mes_num, ano, desc,
                             resultado_pag=res if not ponto.empty else None)
            st.session_state[f"_tab6_holerite_{nome}"] = pdf
            st.rerun()
        except Exception as e:
            st.error(f"❌ Erro ao gerar holerite: {e}")

    chave_pdf = f"_tab6_holerite_{nome}"
    if chave_pdf in st.session_state:
        nome_arquivo = f"Holerite_{nome}_{mes_label}-{ano}".replace("/", "-")
        _st_download_button(
            "⬇️ Baixar Holerite PDF",
            data=st.session_state[chave_pdf],
            file_name=f"{nome_arquivo}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"tab6_dl_{nome}_{mes_num}_{ano}",
        )
        botao_imprimir_pdf(st.session_state[chave_pdf])

        # ── Envio por WhatsApp ────────────────────────────────────────────
        st.divider()
        st.markdown("##### 💬 Enviar Holerite por WhatsApp")
        try:
            _tel_func = str(dados.get("telefone") or "").strip()
            _tem_api  = bool(_ler_wpp_config("phone_number_id"))

            if not _tel_func:
                st.warning(
                    "⚠️ Funcionário sem telefone cadastrado. "
                    "Cadastre em 👥 Funcionários para habilitar envio."
                )
            else:
                _msg_padrao = (
                    f"Olá, {nome.split()[0]}! 👋\n"
                    f"Seu holerite de {mes_label}/{ano} foi gerado.\n"
                    f"Qualquer dúvida, fale com o RH. ✅"
                )
                _col_msg, _col_btn = st.columns([3, 1])
                with _col_msg:
                    _msg_wpp = st.text_area(
                        "Mensagem (enviada junto com o holerite)",
                        value=_msg_padrao,
                        height=90,
                        key=f"tab6_msg_wpp_{nome}_{mes_num}_{ano}",
                    )
                with _col_btn:
                    st.write("")
                    st.write("")
                    if _tem_api:
                        if st.button(
                            "📤 Enviar via API",
                            key=f"tab6_wpp_api_{nome}_{mes_num}_{ano}",
                            width="stretch",
                            type="primary",
                            help="Envia automaticamente via Meta WhatsApp Business API",
                        ):
                            with st.spinner("Enviando..."):
                                from abas.whatsapp import _enviar_via_api, _salvar_mensagem
                                _res = _enviar_via_api(_tel_func, _msg_wpp)
                                _status = "enviado" if _res["ok"] else "erro"
                                _salvar_mensagem(
                                    nome, _tel_func, _msg_wpp, "api",
                                    _status, _res.get("detalhe") if not _res["ok"] else None,
                                )
                                if _res["ok"]:
                                    st.success("✅ Holerite notificado com sucesso!")
                                else:
                                    st.error(f"❌ Falha: {_res['detalhe']}")
                    else:
                        # Modo Web: link wa.me
                        import re as _re
                        _digits = _re.sub(r"\D", "", _tel_func)
                        _link = f"https://wa.me/55{_digits}?text={_msg_wpp.replace(' ', '%20')}"
                        st.link_button(
                            "💬 Abrir WhatsApp Web",
                            url=_link,
                            width="stretch",
                            help="Abre o WhatsApp Web com a mensagem pré-preenchida",
                        )
                        st.caption("💡 Configure a API Business em ⚙️ Configurações para envio automático.")
        except Exception as _e_wpp_hol:
            st.caption(f"WhatsApp indisponível: {_e_wpp_hol}")


def render(df_func: pd.DataFrame) -> None:
    """Renderiza a seção de geração de holerite PDF."""
    st.subheader("🧾 Gerar Holerite PDF")
    st.caption(
        "Selecione **um funcionário** para gerar o holerite individual, "
        "ou escolha **Todos** para um ZIP com todos os ativos."
    )

    meses_pt = Config.ui.MESES_PT
    hoje     = date.today()

    col_h1, col_h2, col_h3 = st.columns([2, 1, 1])
    with col_h1:
        nome_h = st.selectbox(
            "👤 Funcionário",
            ["⭐ Todos"] + df_func["nome"].tolist(),
            key="tab6_func",
            help="'Todos' gera ZIP com holerites de toda a equipe ativa",
        )
    with col_h2:
        mes_label = st.selectbox("📅 Mês", meses_pt, index=hoje.month - 1, key="tab6_mes")
    with col_h3:
        ano = st.number_input("Ano", min_value=2020, max_value=2100,
                              value=hoje.year, key="tab6_ano")

    mes_num    = meses_pt.index(mes_label) + 1
    filtro_mes = f"{ano}-{mes_num:02d}"
    st.divider()

    if nome_h == "⭐ Todos":
        _modo_todos(df_func, mes_label, mes_num, int(ano), filtro_mes)
    else:
        _modo_individual(nome_h, mes_label, mes_num, int(ano), filtro_mes)
