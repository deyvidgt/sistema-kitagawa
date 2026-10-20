# -*- coding: utf-8 -*-
"""
ordem_servico.py — Gestão de Ordens de Serviço de SST
======================================================
Sistema Kitagawa v2026.5

Ordem de Serviço conforme NR-01, item 1.7 letra "b" — Portaria 3214/MTE.
Obrigatória para todo funcionário, devendo ser assinada e arquivada.

Campos rastreados:
  • Funcionário, função, obra/setor
  • Data de emissão e assinatura
  • Renovação (OS deve ser atualizada ao mudar de função)
  • Arquivo PDF assinado
"""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.uploads_manager import (
        salvar_no_funcionario, garantir_pasta_funcionario,
        salvar_em_pasta_global, garantir_pastas_globais,
        gerar_nome_ordem_servico,
    )
    _UPLOADS_OK = True
except ImportError:
    try:
        from uploads_manager import (
            salvar_no_funcionario, garantir_pasta_funcionario,
            salvar_em_pasta_global, garantir_pastas_globais,
            gerar_nome_ordem_servico,
        )
        _UPLOADS_OK = True
    except ImportError:
        _UPLOADS_OK = False

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

_OS_EMPRESA = "MARCELO KITAGAWA E OUTRO"
_OS_CNPJ    = "80.014.078/0001-86"

try:
    from fpdf import FPDF as _FPDF_BASE
except ImportError:
    _FPDF_BASE = object  # type: ignore


_OS_ENDERECO = "AV. 4, Nº 3062"
_OS_CIDADE   = "SÃO FRANCISCO DE SALES - MG, CEP 38260-000"

# Textos fixos do modelo em papel da fazenda (OS NR-01)
_OS_CABE_EMPREGADO = [
    "a) Cumprir as disposições legais e regulamentares sobre segurança e medicina do trabalho, "
    "inclusive as ordens de serviço expedidas pelo empregador;",
    "b) Usar o EPI fornecido pelo empregador;",
    "c) Submeter-se aos exames médicos previstos nas Normas Regulamentadoras - NR;",
    "d) Colaborar com a empresa na aplicação das Normas Regulamentadoras - NR.",
]
_OS_PROIBICOES = [
    "Deixar de usar EPI;",
    "Operar equipamentos sem treinamento e autorização;",
    "Apresentar-se ao trabalho embriagado, ou beber durante a jornada de trabalho;",
    "Operar equipamentos defeituosos;",
    "Fumar no local de trabalho;",
    "Descumprir as Normas de Segurança;",
    "Brincar em serviço;",
    "Correr no local de trabalho;",
    "Executar serviços em instalações elétricas sem que seja habilitado;",
    "Comer fora do refeitório;",
    "Improvisar extensões elétricas e consertar equipamentos defeituosos;",
    "Marcar cartão de ponto sem uniforme;",
    "Apresentar-se ao trabalho sem uniforme ou incompleto;",
    "Permanecer no vestiário durante o horário de trabalho.",
]
OS_RISCOS_PADRAO = [
    "Físicos: Ruído, Radiações não ionizantes;",
    "Químicos: Poeiras;",
    "Ergonômicos: Outras situações causadoras de stress físico e/ou psíquico;",
    "Acidentes: Arranjo físico inadequado, Iluminação inadequada, Queda de material e objeto, "
    "Queda de mesmo nível e altura, Eletricidade.",
]
_OS_MEDIDAS = [
    "Dê o exemplo na utilização de EPI's e no cumprimento das normas de segurança;",
    "Em caso de acidente fatal, isolar o local diretamente relacionado com o acidente, mantendo as "
    "características até sua liberação pela autoridade policial competente e pelo órgão regional "
    "do Ministério do Trabalho;",
    "Responsabilizar-se pelo transporte de funcionário acidentado;",
    "Supervisionar as atividades ligadas à segurança do trabalho, visando assegurar condições que "
    "eliminem e/ou reduzam ao mínimo os riscos de ocorrência de acidentes de trabalho, observando o "
    "cumprimento de toda a legislação pertinente, que regulam a matéria;",
    "Promover inspeções nos locais de trabalho, identificando condições de perigo, tomando todas as "
    "providências necessárias para eliminar as situações de riscos, bem como treinar e conscientizar "
    "os funcionários quanto a atitudes de segurança no trabalho, sempre que possível;",
    "Determinar a utilização pelo trabalhador dos Equipamentos de Proteção Individual (EPI), bem como "
    "indicar e inspecionar os Equipamentos de Proteção Coletiva (EPC);",
    "Conscientizar e indicar, à direção da empresa, da necessidade e obrigatoriedade de EPI e EPC adequados;",
    "Manter ficha de EPI atualizada;",
    "Manter materiais de primeiros socorros em condições de uso imediato;",
    "Participar de cursos e treinamentos de forma a estar atualizado com as Normas de Segurança e "
    "procedimentos de segurança/administrativos;",
    "Faça uso diário do bloqueador solar, fornecido gratuitamente pela empresa.",
]
OS_EPIS_PADRAO = [
    "Capacete de segurança", "Calçado de segurança", "Perneira", "Protetor auricular", "Luva vaqueta",
    "Protetor auricular plug", "Óculos preto", "Máscara PFF1", "Uniforme", "Colete refletivo",
]
_OS_PUNICOES = [
    "01 Advertência verbal;",
    "01 Advertência por escrito;",
    "01 Suspensão do trabalho por 05 dias sequentes;",
    "Dispensa por justa causa;",
    "Descontos em salário ou indenizações em caso de danos propositais ou extravios dos EPI, nos "
    "termos do Artigo 462, parágrafo 1º da CLT.",
]


class _OrdemServicoPDF(_FPDF_BASE):
    def header(self):
        pass  # o cabeçalho (logo + empresa) é desenhado só na 1ª página, em gerar_pdf_os

    def footer(self):
        from datetime import date as _d
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5,
                  f"Sistema Kitagawa · Emitida em {_d.today().strftime('%d/%m/%Y')}",
                  align="C")


# ── Banco ─────────────────────────────────────────────────────────────────────

def _garantir_tabela(conn) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ordens_servico (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT    NOT NULL,
            funcao           TEXT    DEFAULT '',
            obra             TEXT    DEFAULT '',
            data_emissao     TEXT    DEFAULT '',
            data_assinatura  TEXT    DEFAULT '',
            assinado         INTEGER DEFAULT 0,
            numero_os        TEXT    DEFAULT '',
            responsavel      TEXT    DEFAULT '',
            observacao       TEXT    DEFAULT '',
            arquivo_nome     TEXT    DEFAULT '',
            arquivo_bytes    BLOB,
            arquivo_tipo     TEXT    DEFAULT 'application/pdf',
            created_at       TIMESTAMP DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_os_func
            ON ordens_servico (nome_funcionario);
        CREATE INDEX IF NOT EXISTS idx_os_data
            ON ordens_servico (data_emissao);
    """)


def salvar_os(
    nome_funcionario: str,
    funcao: str = "",
    obra: str = "",
    data_emissao: str = "",
    data_assinatura: str = "",
    assinado: bool = True,
    numero_os: str = "",
    responsavel: str = "",
    observacao: str = "",
    arquivo_bytes: Optional[bytes] = None,
    arquivo_nome: str = "",
    arquivo_tipo: str = "application/pdf",
) -> int:
    """
    Insere uma nova OS. Retorna o id inserido ou -1 em caso de erro.
    Permite múltiplas OS por funcionário (ao mudar de função).
    """
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            cur = conn.execute("""
                INSERT INTO ordens_servico
                  (nome_funcionario, funcao, obra, data_emissao, data_assinatura,
                   assinado, numero_os, responsavel, observacao,
                   arquivo_bytes, arquivo_nome, arquivo_tipo)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                nome_funcionario, funcao, obra, data_emissao, data_assinatura,
                1 if assinado else 0, numero_os, responsavel, observacao,
                arquivo_bytes, arquivo_nome, arquivo_tipo,
            ))
            return cur.lastrowid or -1
    except Exception as e:
        logger.exception("ordem_servico: erro ao salvar OS de %s: %s", nome_funcionario, e)
        return -1


def listar_os(nome_funcionario: Optional[str] = None) -> pd.DataFrame:
    """Retorna DataFrame com todas as OS ou filtradas por funcionário."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            if nome_funcionario:
                df = pd.read_sql(
                    "SELECT * FROM ordens_servico WHERE nome_funcionario=? ORDER BY data_emissao DESC",
                    conn, params=(nome_funcionario,)
                )
            else:
                df = pd.read_sql(
                    "SELECT * FROM ordens_servico ORDER BY data_emissao DESC",
                    conn
                )
    except Exception:
        return pd.DataFrame()

    if not df.empty:
        df["Assinado"] = df["assinado"].apply(lambda x: "✅ Sim" if x else "❌ Não")
    return df


def funcionarios_sem_os() -> list[str]:
    """Retorna lista de funcionários ativos que nunca receberam OS."""
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            todos = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
            com_os = {r[0] for r in conn.execute(
                "SELECT DISTINCT nome_funcionario FROM ordens_servico"
            ).fetchall()}
            return [n for n in todos if n not in com_os]
    except Exception:
        return []


def alertas_os() -> list[dict]:
    """
    Retorna alertas para funcionários sem OS ou com OS desatualizada (> 1 ano).
    Integra com dashboard_alertas.py.
    """
    alertas = []
    try:
        with get_connection() as conn:
            _garantir_tabela(conn)
            # Sem OS
            sem = funcionarios_sem_os()
            for nome in sem:
                alertas.append({
                    "funcionario": nome,
                    "nivel": "atencao",
                    "mensagem": f"Sem Ordem de Serviço registrada — emitir OS obrigatória (NR-01)",
                })
            # OS antiga (> 365 dias)
            hoje = date.today()
            rows = conn.execute("""
                SELECT nome_funcionario, MAX(data_emissao) as ultima
                FROM ordens_servico
                GROUP BY nome_funcionario
            """).fetchall()
            for nome, ultima in rows:
                if not ultima:
                    continue
                try:
                    d = date.fromisoformat(ultima)
                    dias = (hoje - d).days
                    if dias > 365:
                        alertas.append({
                            "funcionario": nome,
                            "nivel": "atencao",
                            "mensagem": f"OS com {dias} dias — verificar se houve mudança de função",
                        })
                except ValueError:
                    pass
    except Exception as e:
        logger.debug("ordem_servico: alertas: %s", e)
    return alertas


# ── Interface ─────────────────────────────────────────────────────────────────

def aba_ordem_servico() -> None:
    """Aba de gestão de Ordens de Serviço."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Ordens de Serviço (NR-01)",
        subtitulo=(
            "OS obrigatória por funcionário — NR-01 item 1.7 letra 'b', Portaria 3214/MTE. "
            "Deve ser assinada e renovada ao mudar de função."
        ),
        icone="📋",
    )

    # Alertas
    alertas = alertas_os()
    if alertas:
        sem = [a for a in alertas if "Sem Ordem" in a["mensagem"]]
        ant = [a for a in alertas if "dias" in a["mensagem"]]
        if sem:
            with st.expander(f"⚠️ {len(sem)} funcionário(s) sem OS", expanded=True):
                for a in sem:
                    st.warning(f"**{a['funcionario']}** — {a['mensagem']}")
        if ant:
            with st.expander(f"🕐 {len(ant)} OS com mais de 1 ano"):
                for a in ant:
                    st.info(f"**{a['funcionario']}** — {a['mensagem']}")

    tab_lista, tab_nova, tab_pendentes = st.tabs([
        "📋 Listagem",
        "➕ Registrar OS",
        "⚠️ Pendentes",
    ])

    # ── LISTAGEM ──────────────────────────────────────────────────────────────
    with tab_lista:
        try:
            with get_connection() as conn:
                _garantir_tabela(conn)
                funcs_os = ["Todos"] + sorted({
                    r[0] for r in conn.execute(
                        "SELECT DISTINCT nome_funcionario FROM ordens_servico"
                    ).fetchall()
                })
        except Exception:
            funcs_os = ["Todos"]

        filtro = st.selectbox("👤 Filtrar por funcionário", funcs_os, key="os_filtro")
        nome_f = None if filtro == "Todos" else filtro

        df = listar_os(nome_f)
        if df.empty:
            st.info("Nenhuma OS registrada ainda.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Total OS", len(df))
            c2.metric("✅ Assinadas", int(df["assinado"].sum()))
            c3.metric("Funcionários distintos", df["nome_funcionario"].nunique())

            exibir = df[[
                "nome_funcionario","funcao","obra",
                "data_emissao","Assinado","numero_os"
            ]].rename(columns={
                "nome_funcionario": "Funcionário",
                "funcao":           "Função",
                "obra":             "Obra/Setor",
                "data_emissao":     "Emissão",
                "numero_os":        "Nº OS",
            })
            st.dataframe(exibir, width="stretch", hide_index=True)
            secao_editar_excluir(
                df, "ordens_servico",
                rotulo=lambda r: f"{r['nome_funcionario']} — {r['funcao'] or 'sem função'} — emitida {r['data_emissao']}",
                campos=[
                    Campo("funcao", "Função", obrigatorio=True), Campo("obra", "Obra / Setor"),
                    Campo("data_emissao", "Data de emissão", "data"),
                    Campo("data_assinatura", "Data de assinatura", "data"),
                    Campo("numero_os", "Nº da OS"), Campo("responsavel", "Responsável"),
                    Campo("assinado", "Funcionário assinou", "sim_nao"),
                    Campo("observacao", "Observação", "area"),
                ],
                key="os",
            )

    # ── REGISTRAR ─────────────────────────────────────────────────────────────
    with tab_nova:
        try:
            with get_connection() as conn:
                _garantir_tabela(conn)
                funcs = [r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
                ).fetchall()]
        except Exception:
            funcs = []

        if not funcs:
            st.warning("Nenhum funcionário ativo encontrado.")
        else:
            # sem limpar ao enviar: dá para gerar o PDF e depois salvar com os mesmos dados
            with st.form("form_os", clear_on_submit=False):
                # Sincronizar com funcionário ativo
                _func_ativo_os_func_sel = st.session_state.get("kitagawa_func_ativo")
                func_sel = st.selectbox("👤 Funcionário", funcs, key="os_func")

                col1, col2 = st.columns(2)
                if func_sel:
                    st.session_state["kitagawa_func_ativo"] = func_sel

                with col1:
                    funcao   = st.text_input("💼 Função", key="os_funcao")
                    obra     = st.text_input("🏗️ Obra / Setor", value="Plantio cana de açúcar", key="os_obra")
                    num_os   = st.text_input("🔢 Nº da OS (opcional)", key="os_num")
                with col2:
                    dt_emis  = st.date_input("📅 Data de emissão", value=date.today(), format="DD/MM/YYYY", key="os_emissao")
                    dt_ass   = st.date_input("📅 Data de assinatura", value=date.today(), format="DD/MM/YYYY", key="os_assinatura")
                    assinado = st.checkbox("✅ Funcionário assinou", value=True, key="os_assinado")
                    resp     = st.text_input("👨‍💼 Responsável", value="Marcelo Kitagawa", key="os_resp")

                obs  = st.text_input("💬 Observação", key="os_obs")
                with st.expander("⚠️ Riscos da função e EPIs (vão no PDF)"):
                    c_r, c_e = st.columns(2)
                    riscos_txt = c_r.text_area("Riscos inerentes à função (um por linha)",
                                               "\n".join(OS_RISCOS_PADRAO), height=180, key="os_riscos")
                    epis_txt = c_e.text_area("EPIs (um por linha)",
                                             "\n".join(OS_EPIS_PADRAO), height=180, key="os_epis")
                arq  = st.file_uploader(
                    "📎 PDF da OS assinada — salvo em uploads/ORDEM DE SERVIÇO/{ano}/",
                    type=["pdf", "jpg", "jpeg", "png"], key="os_arq"
                )

                b_salvar, b_pdf = st.columns(2)
                salvar = b_salvar.form_submit_button("💾 Salvar OS", type="primary", width="stretch")
                gerar = b_pdf.form_submit_button("🖨️ Gerar PDF para assinatura", width="stretch")

                if gerar:
                    try:
                        st.session_state["_os_pdf"] = (func_sel, gerar_pdf_os(
                            nome_funcionario=func_sel, funcao=funcao.strip(), obra=obra.strip(),
                            data_emissao=str(dt_emis), responsavel=resp.strip(),
                            numero_os=num_os.strip(), observacao=obs.strip(),
                            riscos=[l.strip() for l in riscos_txt.splitlines() if l.strip()],
                            epis=[l.strip() for l in epis_txt.splitlines() if l.strip()],
                        ))
                    except Exception as e:
                        st.error(f"❌ Não foi possível gerar o PDF. Motivo: {e}")

                if salvar:
                    if not funcao.strip():
                        st.error("❌ Informe a função do funcionário.")
                    else:
                        arq_bytes = arq.read() if arq else None
                        arq_nome  = arq.name  if arq else gerar_nome_ordem_servico(func_sel, num_os) if _UPLOADS_OK else f"OS_{func_sel[:10]}.pdf"
                        arq_tipo  = arq.type  if arq else "application/pdf"

                        with st.spinner("💾 Salvando..."):
                            os_id = salvar_os(
                                nome_funcionario=func_sel,
                                funcao=funcao.strip(),
                                obra=obra.strip(),
                                data_emissao=str(dt_emis),
                                data_assinatura=str(dt_ass) if assinado else "",
                                assinado=assinado,
                                numero_os=num_os.strip(),
                                responsavel=resp.strip(),
                                observacao=obs.strip(),
                                arquivo_bytes=arq_bytes,
                                arquivo_nome=arq_nome,
                                arquivo_tipo=arq_tipo,
                            )

                            if os_id > 0 and arq_bytes and _UPLOADS_OK:
                                try:
                                    garantir_pasta_funcionario(func_sel)
                                    salvar_no_funcionario(func_sel, "ORDEM DE SERVIÇO", arq_nome, arq_bytes)
                                    garantir_pastas_globais()
                                    salvar_em_pasta_global("ORDEM DE SERVIÇO", arq_nome, arq_bytes, subfuncionario=func_sel)
                                except Exception as e_d:
                                    logger.warning("OS: falha ao salvar disco: %s", e_d)

                        if os_id > 0:
                            st.success(
                                f"✅ OS de **{func_sel}** registrada — "
                                f"Função: {funcao} | Obra: {obra} | "
                                f"{'Assinada' if assinado else 'Pendente de assinatura'}"
                            )
                            st.rerun()
                        else:
                            st.error("❌ Erro ao salvar. Verifique os logs.")

            _os_pdf = st.session_state.get("_os_pdf")
            if _os_pdf and _os_pdf[0] == st.session_state.get("os_func"):
                st.download_button(
                    f"📄 Baixar OS de {_os_pdf[0]} (PDF para assinar)",
                    data=_os_pdf[1],
                    file_name=f"OS_{_os_pdf[0].replace(' ', '_')}_{date.today()}.pdf",
                    mime="application/pdf", type="primary", width="stretch", key="os_baixar_pdf",
                )
                botao_imprimir_pdf(_os_pdf[1])

    # ── PENDENTES ─────────────────────────────────────────────────────────────
    with tab_pendentes:
        sem_os = funcionarios_sem_os()
        if not sem_os:
            st.success("✅ Todos os funcionários ativos têm OS registrada.")
        else:
            st.error(f"**{len(sem_os)} funcionário(s) sem OS** — emissão obrigatória pela NR-01:")
            for nome in sem_os:
                st.markdown(f"• {nome}")
            st.info(
                "💡 Emita a OS em papel, colete a assinatura e registre aqui "
                "com o PDF digitalizado — ou gere abaixo e envie para assinatura no gov.br."
            )
            _secao_os_para_assinatura(sem_os)


def _secao_os_para_assinatura(sem_os: list[str]) -> None:
    """Gera a OS de quem está sem e envia para assinatura gov.br (assinaturas.py)."""
    st.markdown("**✍️ Gerar OS e enviar para assinatura gov.br**")
    nome = st.selectbox("Funcionário", sem_os, key="os_ass_func")
    if not nome:
        return
    try:
        with get_connection() as conn:
            rows = conn.execute("SELECT funcao FROM funcionarios WHERE nome=?", (nome,)).fetchall()
        funcao = (rows[0][0] or "") if rows else ""
        pdf = gerar_pdf_os(nome_funcionario=nome, funcao=funcao, data_emissao=str(date.today()))
    except Exception as e:
        st.error(f"❌ Não foi possível gerar a OS. Motivo: {e}")
        return
    try:
        from utils.assinaturas import botao_enviar_assinatura as _assinar
    except ImportError:
        from assinaturas import botao_enviar_assinatura as _assinar
    _assinar("os_nr01", nome, "Ordem de Serviço NR-01", f"OS_{nome.split()[0]}_{date.today()}.pdf",
             pdf, key="os_ass_btn")

# ── Gerador de PDF da Ordem de Serviço ────────────────────────────────────────

def gerar_pdf_os(
    nome_funcionario: str,
    funcao: str = "",
    obra: str = "",
    data_emissao: str = "",
    responsavel: str = "",
    numero_os: str = "",
    observacao: str = "",
    riscos: Optional[list[str]] = None,
    epis: Optional[list[str]] = None,
) -> bytes:
    """
    Gera a Ordem de Serviço (NR-01) no modelo em papel da fazenda, pronta para impressão
    e assinatura. ``riscos``/``epis`` vazios usam os do modelo. Retorna bytes do PDF.
    """
    import io
    from datetime import date as _date
    try:
        from fpdf import FPDF  # noqa: F401 — verifica disponibilidade
    except ImportError:
        raise ImportError("fpdf2 não instalado — pip install fpdf2")
    try:
        from utils.pdf_base import get_logo_path, pdf_safe
    except ImportError:
        from pdf_base import get_logo_path, pdf_safe

    data_fmt = data_emissao or str(_date.today())
    try:
        from datetime import datetime as _dt
        d = _dt.strptime(data_fmt[:10], "%Y-%m-%d")
        data_fmt = d.strftime("%d/%m/%Y")
    except Exception:
        pass

    W, X = 190, 10
    pdf = _OrdemServicoPDF(format="A4")
    pdf.set_margins(X, 10, X)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # ── Cabeçalho: logo | ORDEM DE SERVIÇO kitagawa ───────────────────────────
    y0, h_cab, w_logo = 10, 38, 62
    pdf.rect(X, y0, W, h_cab)
    pdf.line(X + w_logo, y0, X + w_logo, y0 + h_cab)
    logo = get_logo_path()
    if logo:
        try:
            pdf.image(logo, X + (w_logo - 32) / 2, y0 + 3, 32)
        except Exception:
            pass
    pdf.set_xy(X + w_logo, y0 + 6)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(W - w_logo, 10, "ORDEM DE SERVIÇO", align="C")
    pdf.set_xy(X + w_logo, y0 + 17)
    pdf.set_font("Helvetica", "B", 34)
    pdf.set_text_color(58, 125, 44)
    pdf.cell(W - w_logo, 16, "kitagawa", align="C")
    pdf.set_text_color(0, 0, 0)

    # ── Empresa ────────────────────────────────────────────────────────────────
    pdf.set_xy(X, y0 + h_cab)
    pdf.set_font("Helvetica", "B", 9.5)
    for linha in (f"EMPRESA: {_OS_EMPRESA}", f"CNPJ: {_OS_CNPJ}",
                  f"ENDEREÇO: {_OS_ENDERECO}", f"CIDADE: {_OS_CIDADE}"):
        pdf.cell(W, 5.5, linha, border="LR", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(W, 6, "ORDEM DE SERVIÇO - SEGURANÇA E MEDICINA DO TRABALHO", border="LR",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.multi_cell(W, 4.2,
                   "Conforme estabelecido no item 1.7 letra \"b\", NR-01 da Portaria 3214/MTE, cabe ao "
                   "empregador elaborar Ordem de Serviço (OS) sobre Segurança e Medicina do Trabalho, "
                   "dando ciência aos empregados.", border="LRB", new_x="LMARGIN", new_y="NEXT")

    # ── Obra / Data / Nome / Função ────────────────────────────────────────────
    def _rot_valor(rotulo, valor, largura, ultimo=False):
        x, y = pdf.get_x(), pdf.get_y()
        pdf.cell(largura, 8, "", border=1)
        pdf.set_xy(x + 1, y)
        pdf.set_font("Helvetica", "B", 9)
        w_rot = pdf.get_string_width(rotulo) + 2
        pdf.cell(w_rot, 8, rotulo)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(largura - w_rot - 2, 8, pdf_safe(valor).upper()[:60])
        pdf.set_xy(x + largura, y)
        if ultimo:
            pdf.ln(8)

    _rot_valor("OBRA:", obra, 125)
    _rot_valor("DATA:", data_fmt, W - 125, ultimo=True)
    _rot_valor("NOME:", nome_funcionario, 105)
    _rot_valor("FUNÇÃO:", funcao, W - 105, ultimo=True)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(W, 6, "INSTRUÇÃO DE SEGURANÇA:" + (f"   OS Nº {pdf_safe(numero_os)}" if numero_os else ""),
             border=1, new_x="LMARGIN", new_y="NEXT")

    # ── Seções (faixa cinza + texto) ───────────────────────────────────────────
    def _titulo(texto):
        if pdf.get_y() > 265:
            pdf.add_page()
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(225, 225, 225)
        pdf.cell(W, 6, texto, border=1, align="C", fill=True, new_x="LMARGIN", new_y="NEXT")

    def _paragrafo(texto, estilo="", tam=9, alt=4.6):
        pdf.set_font("Helvetica", estilo, tam)
        pdf.multi_cell(W, alt, pdf_safe(texto), border="LR", align="L", new_x="LMARGIN", new_y="NEXT")

    def _itens(itens, marcador="-  "):
        for item in itens:
            _paragrafo(f"{marcador}{item}")

    def _fechar():
        pdf.cell(W, 1.5, "", border="LRB", new_x="LMARGIN", new_y="NEXT")

    _titulo("CABE AO EMPREGADO")
    _itens(_OS_CABE_EMPREGADO, marcador="     ")
    _paragrafo("     Obs.: Constitui ato faltoso a recusa injustificada do empregado ao cumprimento do "
               "disposto no item anterior, podendo gerar demissão por justa causa.", "I")
    _paragrafo("     Em caso de Acidentes, Incidentes ou Condições inseguras, comunicar imediatamente: "
               "Departamento de Segurança, Engenheiro, Administrativo, Mestre de obra e Encarregado.", "BI")
    _fechar()

    _titulo("PROIBIÇÕES")
    _itens(_OS_PROIBICOES)
    _fechar()

    _titulo("RISCOS INERENTES À FUNÇÃO")
    _itens([r for r in (riscos or OS_RISCOS_PADRAO) if str(r).strip()])
    _fechar()

    _titulo("MEDIDAS PREVENTIVAS PARA REALIZAÇÃO DAS ATIVIDADES")
    _itens(_OS_MEDIDAS)
    if observacao:
        _itens([observacao])
    _fechar()

    _titulo("EPI's")
    _itens([e for e in (epis or OS_EPIS_PADRAO) if str(e).strip()])
    _fechar()

    _titulo("PUNIÇÕES")
    _paragrafo("Constitui ato faltoso a recusa injustificada do empregado no cumprimento do disposto "
               "nesta Ordem de Serviço, sujeito a medidas disciplinares, o qual o processo ocorrerá conforme:")
    _itens(_OS_PUNICOES)
    _fechar()

    _titulo("MEDICINA DO TRABALHO")
    _paragrafo("O empregado deverá submeter-se aos exames médicos previstos nas Normas Regulamentadoras; "
               "Fica o Médico do Trabalho da empresa encarregado de comunicar por escrito ao empregado o "
               "resultado dos exames médicos e complementares aos quais os trabalhadores forem submetidos.")
    _fechar()

    _titulo("TERMO DE RECEBIMENTO E COMPROMISSO")
    _paragrafo(f"Recebi da Empresa {_OS_EMPRESA} a Ordem de Serviço, treinamento e orientações de segurança "
               "do trabalho com a carga horária de 06 horas. O não cumprimento de qualquer item desta Ordem "
               "de Serviço implicará em sanções disciplinares de acordo com a legislação trabalhista e "
               "normas da empresa.")
    _fechar()

    # ── Assinaturas ────────────────────────────────────────────────────────────
    if pdf.get_y() > 255:
        pdf.add_page()
    _titulo("ASSINATURAS")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(130, 11, "Assinatura:", border=1)
    pdf.cell(W - 130, 11, f"Data: {data_fmt}", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.cell(130, 11, f"Responsável: {pdf_safe(responsavel)}", border=1)
    pdf.cell(W - 130, 11, "Assinatura:", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 7.5)
    pdf.cell(130, 4, f"   {pdf_safe(nome_funcionario)}")

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()
