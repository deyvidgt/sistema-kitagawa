# -*- coding: utf-8 -*-
"""
utils/historico_atividades.py
==============================
Timeline de atividades por funcionário — Sistema Kitagawa.

Consolida num único lugar:
  - Admissão e demissão
  - Aumentos / reajustes salariais
  - Ocorrências (advertências, suspensões)
  - Atestados médicos
  - Férias gozadas
  - Alterações de escala/turno/equipe
  - Ocorrências de EPI

Uso:
    from utils.historico_atividades import aba_historico_atividades
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection
from utils.download_utils import download_button as _dl_button


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

# ── Ícones por tipo de evento ─────────────────────────────────────────────────
_ICONES: dict[str, str] = {
    "admissao":          "🟢",
    "demissao":          "🔴",
    "reajuste_salarial": "💰",
    "advertencia":       "⚠️",
    "suspensao":         "🚫",
    "atestado":          "🏥",
    "ferias":            "🏖️",
    "escala":            "📋",
    "epi":               "🦺",
    "ocorrencia":        "📝",
    "aniversario":       "🎂",
}

_CORES: dict[str, str] = {
    "admissao":          "#2e7d32",
    "demissao":          "#c62828",
    "reajuste_salarial": "#1565c0",
    "advertencia":       "#e65100",
    "suspensao":         "#b71c1c",
    "atestado":          "#6a1b9a",
    "ferias":            "#00695c",
    "escala":            "#37474f",
    "epi":               "#f57f17",
    "ocorrencia":        "#4e342e",
    "aniversario":       "#880e4f",
}


# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE DADOS
# ─────────────────────────────────────────────────────────────────────────────

def _coletar_eventos(nome_func: str) -> list[dict]:
    """Coleta todos os eventos do funcionário em ordem cronológica."""
    eventos: list[dict] = []

    try:
        with get_connection() as conn:

            # 1. Admissão e demissão
            row = conn.execute(
                """SELECT nome, data_admissao, data_demissao, status,
                          funcao, equipe, turno, salario_base, data_nascimento
                   FROM funcionarios WHERE nome=? LIMIT 1""",
                (nome_func,),
            ).fetchone()

            if row:
                nome, adm, dem, status, funcao, equipe, turno, sal, nasc = row
                if adm:
                    eventos.append({
                        "data": adm,
                        "tipo": "admissao",
                        "titulo": "Admissão",
                        "descricao": (
                            f"Cargo: {funcao or '—'} | Equipe: {equipe or '—'} | "
                            f"Turno: {turno or '—'} | Salário: {formatar_moeda(sal or 0)}"
                        ),
                    })
                if dem:
                    eventos.append({
                        "data": dem,
                        "tipo": "demissao",
                        "titulo": f"Desligamento ({status or 'Demitido'})",
                        "descricao": f"Data de desligamento: {dem}",
                    })
                if nasc:
                    # Adiciona aniversários dos últimos 3 anos
                    try:
                        ano_nasc = int(nasc[:4])
                        mes_nasc = int(nasc[5:7])
                        dia_nasc = int(nasc[8:10])
                        hoje = date.today()
                        for ano in range(hoje.year - 2, hoje.year + 1):
                            try:
                                d_aniv = date(ano, mes_nasc, dia_nasc)
                                idade = ano - ano_nasc
                                if d_aniv <= hoje:
                                    eventos.append({
                                        "data": d_aniv.strftime("%Y-%m-%d"),
                                        "tipo": "aniversario",
                                        "titulo": f"Aniversário — {idade} anos",
                                        "descricao": f"Data de nascimento: {dia_nasc:02d}/{mes_nasc:02d}/{ano_nasc}",
                                    })
                            except ValueError:
                                pass
                    except Exception:
                        pass

            # 2. Histórico salarial
            try:
                rows_sal = conn.execute(
                    """SELECT data_reajuste, salario_anterior, salario_novo,
                              CASE WHEN salario_anterior > 0
                                   THEN (salario_novo - salario_anterior) / salario_anterior * 100
                              END, motivo, responsavel
                       FROM historico_salarial
                       WHERE nome_funcionario=?
                       ORDER BY data_reajuste""",
                    (nome_func,),
                ).fetchall()
                for r in rows_sal:
                    var = f"+{r[3]:.1f}%" if r[3] and r[3] > 0 else f"{r[3]:.1f}%" if r[3] else ""
                    eventos.append({
                        "data": r[0],
                        "tipo": "reajuste_salarial",
                        "titulo": f"Reajuste Salarial {var}",
                        "descricao": (
                            f"De {formatar_moeda(r[1])} → {formatar_moeda(r[2])} | "
                            f"Motivo: {r[4] or '—'} | Resp.: {r[5] or '—'}"
                        ),
                    })
            except Exception as e:
                logger.debug("historico_atividades salario: %s", e)

            # 3. Ocorrências (advertências, suspensões, outros)
            try:
                rows_oc = conn.execute(
                    """SELECT tipo, data_ocorrencia, descricao, artigo_violado, status
                       FROM ocorrencias
                       WHERE nome_funcionario=?
                       ORDER BY data_ocorrencia""",
                    (nome_func,),
                ).fetchall()
                for r in rows_oc:
                    tipo_oc = r[0].lower() if r[0] else "ocorrencia"
                    tipo_ev = "suspensao" if "suspensao" in tipo_oc or "suspensão" in tipo_oc else (
                        "advertencia" if "advertencia" in tipo_oc or "advertência" in tipo_oc else "ocorrencia"
                    )
                    eventos.append({
                        "data": r[1],
                        "tipo": tipo_ev,
                        "titulo": r[0] or "Ocorrência",
                        "descricao": (
                            f"{r[2] or ''}"
                            + (f" | Art.: {r[3]}" if r[3] else "")
                            + (f" | Status: {r[4]}" if r[4] else "")
                        ).strip(" |"),
                    })
            except Exception as e:
                logger.debug("historico_atividades ocorrencias: %s", e)

            # 4. Atestados médicos
            try:
                rows_at = conn.execute(
                    """SELECT data_inicio, data_fim, dias, tipo, cid, medico
                       FROM atestados
                       WHERE nome_funcionario=?
                       ORDER BY data_inicio""",
                    (nome_func,),
                ).fetchall()
                for r in rows_at:
                    eventos.append({
                        "data": r[0],
                        "tipo": "atestado",
                        "titulo": f"Atestado — {r[2] or 1} dia(s)",
                        "descricao": (
                            f"Período: {r[0]} a {r[1] or r[0]} | "
                            f"Tipo: {r[3] or '—'}"
                            + (f" | CID: {r[4]}" if r[4] else "")
                            + (f" | Dr(a): {r[5]}" if r[5] else "")
                        ),
                    })
            except Exception as e:
                logger.debug("historico_atividades atestados: %s", e)

            # 5. Férias gozadas
            try:
                rows_fer = conn.execute(
                    """SELECT data_inicio, data_fim,
                              CAST(julianday(data_fim) - julianday(data_inicio) + 1 AS INTEGER),
                              NULL
                       FROM ferias
                       WHERE nome_funcionario=?
                       ORDER BY data_inicio""",
                    (nome_func,),
                ).fetchall()
                for r in rows_fer:
                    eventos.append({
                        "data": r[0],
                        "tipo": "ferias",
                        "titulo": f"Férias — {r[2] or '?'} dias",
                        "descricao": (
                            f"De {r[0]} a {r[1] or '?'} | Status: {r[3] or 'Agendado'}"
                        ),
                    })
            except Exception as e:
                logger.debug("historico_atividades ferias: %s", e)

            # 6. Entregas de EPI
            try:
                rows_epi = conn.execute(
                    """SELECT e.data_entrega, p.nome, e.quantidade, p.ca_numero
                       FROM entrega_epi e LEFT JOIN epis p ON p.id = e.epi_id
                       WHERE e.funcionario=?
                       ORDER BY e.data_entrega""",
                    (nome_func,),
                ).fetchall()
                for r in rows_epi:
                    eventos.append({
                        "data": r[0],
                        "tipo": "epi",
                        "titulo": f"EPI: {r[1]}",
                        "descricao": (
                            f"Qtd: {r[2] or 1}"
                            + (f" | CA: {r[3]}" if r[3] else "")
                        ),
                    })
            except Exception as e:
                logger.debug("historico_atividades epi: %s", e)

    except Exception as e:
        logger.error("_coletar_eventos: %s", e)

    # Ordena por data decrescente
    def _parse_data(ev: dict) -> str:
        return ev.get("data") or "0000-00-00"

    eventos.sort(key=_parse_data, reverse=True)
    return eventos


# ─────────────────────────────────────────────────────────────────────────────
# RENDERIZAÇÃO DA TIMELINE
# ─────────────────────────────────────────────────────────────────────────────

def _card_evento(ev: dict) -> str:
    """Gera HTML de um card de evento para a timeline — tudo inline, sem quebras."""
    tipo   = ev.get("tipo", "ocorrencia")
    icone  = _ICONES.get(tipo, "📌")
    cor    = _CORES.get(tipo, "#546e7a")
    titulo = ev.get("titulo", "Evento")
    desc   = ev.get("descricao", "") or ""
    data   = ev.get("data", "")

    try:
        d = datetime.strptime(data, "%Y-%m-%d")
        data_fmt = d.strftime("%d/%m/%Y")
    except Exception:
        data_fmt = data

    desc_html = (
        f'<div style="font-size:.82rem;color:#555;margin-top:4px">{desc}</div>'
        if desc else ""
    )

    # HTML completamente inline — sem quebras de linha dentro dos atributos style
    return (
        f'<div style="display:flex;gap:12px;margin-bottom:14px;align-items:flex-start">'
        f'<div style="display:flex;flex-direction:column;align-items:center;min-width:36px">'
        f'<div style="width:34px;height:34px;border-radius:50%;background:{cor};color:#fff;'
        f'display:flex;align-items:center;justify-content:center;font-size:.95rem;flex-shrink:0">'
        f'{icone}</div>'
        f'<div style="width:2px;flex:1;background:#e0e0e0;margin-top:3px;min-height:16px"></div>'
        f'</div>'
        f'<div style="flex:1;background:#fff;border:1px solid #e0e0e0;border-radius:8px;'
        f'padding:9px 13px;border-left:3px solid {cor};box-shadow:0 1px 3px rgba(0,0,0,.06)">'
        f'<div style="display:flex;justify-content:space-between;align-items:center">'
        f'<span style="font-weight:700;font-size:.88rem;color:{cor}">{titulo}</span>'
        f'<span style="font-size:.73rem;color:#888;white-space:nowrap">{data_fmt}</span>'
        f'</div>'
        f'{desc_html}'
        f'</div>'
        f'</div>'
    )


def _gerar_pdf_timeline(nome: str, eventos: list[dict]) -> bytes:
    """Gera PDF da timeline do funcionário."""
    from fpdf import FPDF
    import html

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    # Remove caracteres não-latin1 das strings antes de passar ao FPDF
    def _safe(s: str) -> str:
        return s.encode("latin-1", errors="replace").decode("latin-1")

    pdf.set_font("Helvetica", "B", 14)
    # multi_cell (não cell) para o nome longo quebrar em vez de estourar a página
    pdf.multi_cell(0, 10, _safe(f"Timeline de Atividades - {nome}"), align="C")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 6, _safe(f"Gerado em {date.today().strftime('%d/%m/%Y')} | {len(eventos)} evento(s)"), ln=True, align="C")
    pdf.ln(4)

    for ev in eventos:
        tipo   = ev.get("tipo", "ocorrencia")
        titulo = ev.get("titulo", "Evento")
        desc   = ev.get("descricao", "")
        data   = ev.get("data", "")
        # Usa ponto simples em vez de ícone unicode
        tipo_txt = tipo.replace("_", " ").title()

        try:
            d = datetime.strptime(data, "%Y-%m-%d")
            data_fmt = d.strftime("%d/%m/%Y")
        except Exception:
            data_fmt = data

        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(0, 6, _safe(f"[{data_fmt}] [{tipo_txt}] {titulo}"))
        if desc:
            pdf.set_font("Helvetica", "", 8)
            pdf.set_x(15)
            pdf.multi_cell(0, 5, _safe(desc))
        pdf.ln(2)

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────────────────────
# ABA PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def aba_historico_atividades() -> None:
    """Renderiza a timeline de atividades por funcionário."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Histórico de Atividades",
        subtitulo=(
            "Timeline completa de cada colaborador: admissão, aumentos, férias, "
            "atestados, ocorrências, EPI e mais — em ordem cronológica."
        ),
        icone="📜",
    )

    # Seleção do funcionário
    try:
        with get_connection() as conn:
            funcs = conn.execute(
                "SELECT nome FROM funcionarios ORDER BY nome"
            ).fetchall()
        nomes = [r[0] for r in funcs]
    except Exception as e:
        st.error(f"Erro ao carregar funcionários: {e}")
        return

    if not nomes:
        st.info("Nenhum funcionário cadastrado.")
        return

    col_sel, col_filtro = st.columns([3, 2])
    with col_sel:
        nome_sel = st.selectbox(
            "Funcionário", nomes, key="hist_func_sel",
            label_visibility="collapsed",
        )
    with col_filtro:
        filtro_tipo = st.multiselect(
            "Filtrar por tipo",
            options=list(_ICONES.keys()),
            format_func=lambda t: f"{_ICONES[t]} {t.replace('_', ' ').title()}",
            key="hist_tipo_filtro",
            placeholder="Todos os tipos",
            label_visibility="collapsed",
        )

    if not nome_sel:
        return

    # Foto + info rápida
    try:
        with get_connection() as conn:
            info = conn.execute(
                """SELECT funcao, equipe, data_admissao, status,
                          salario_base, foto_bytes
                   FROM funcionarios WHERE nome=?""",
                (nome_sel,),
            ).fetchone()
    except Exception:
        info = None

    if info:
        fc1, fc2, fc3 = st.columns([1, 2, 2])
        with fc1:
            if info[5]:
                try:
                    st.image(info[5], width=90)
                except Exception:
                    st.markdown("👤")
            else:
                st.markdown(
                    "<div style='width:80px;height:90px;background:#e3f2fd;"
                    "border-radius:8px;display:flex;align-items:center;"
                    "justify-content:center;font-size:2.5rem'>👤</div>",
                    unsafe_allow_html=True,
                )
        with fc2:
            st.markdown(f"### {nome_sel}")
            st.caption(f"**Cargo:** {info[0] or '—'} | **Equipe:** {info[1] or '—'}")
            st.caption(f"**Admissão:** {info[2] or '—'} | **Status:** {info[3] or '—'}")
        with fc3:
            try:
                st.metric("Salário Atual", f"R$ {num_br(float(info[4] or 0), ',.2f')}")
            except Exception:
                pass

    st.divider()

    # Coleta eventos
    with st.spinner("Carregando histórico..."):
        eventos = _coletar_eventos(nome_sel)

    # Filtra por tipo se selecionado
    if filtro_tipo:
        eventos = [e for e in eventos if e.get("tipo") in filtro_tipo]

    if not eventos:
        st.info("Nenhum evento encontrado para o período selecionado.")
        return

    # Métricas resumo
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total de Eventos",    len(eventos))
    m2.metric("Ocorrências", sum(1 for e in eventos if e["tipo"] in ("advertencia", "suspensao", "ocorrencia")))
    m3.metric("Atestados",   sum(1 for e in eventos if e["tipo"] == "atestado"))
    m4.metric("Reajustes",   sum(1 for e in eventos if e["tipo"] == "reajuste_salarial"))
    m5.metric("Férias",      sum(1 for e in eventos if e["tipo"] == "ferias"))

    st.write("")

    # Paginação
    por_pagina = 15
    total_pags = max(1, (len(eventos) + por_pagina - 1) // por_pagina)
    pag = st.number_input("Página", min_value=1, max_value=total_pags, value=1,
                          key="hist_pag", label_visibility="collapsed") if total_pags > 1 else 1
    inicio = (pag - 1) * por_pagina
    eventos_pag = eventos[inicio: inicio + por_pagina]

    # Renderiza timeline
    html_cards = "".join(_card_evento(ev) for ev in eventos_pag)
    st.markdown(
        f'<div style="max-height:600px;overflow-y:auto;padding:4px 2px">{html_cards}</div>',
        unsafe_allow_html=True,
    )

    if total_pags > 1:
        st.caption(f"Página {pag}/{total_pags} · {len(eventos)} evento(s) total")

    # Exportar PDF
    st.divider()
    _chave_pdf = f"_hist_pdf_{nome_sel}"
    if st.button("📄 Exportar Timeline PDF", key="hist_export_pdf"):
        with st.spinner("Gerando PDF..."):
            try:
                st.session_state[_chave_pdf] = _gerar_pdf_timeline(nome_sel, eventos)
            except Exception as e:
                st.error(f"Erro ao gerar PDF: {e}")

    if _chave_pdf in st.session_state:
        _dl_button(
            "⬇️ Baixar PDF",
            data=st.session_state[_chave_pdf],
            file_name=f"timeline_{nome_sel.replace(' ', '_')}.pdf",
            mime="application/pdf",
            key="hist_dl_pdf",
        )
