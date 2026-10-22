# -*- coding: utf-8 -*-
"""
ajuda.py — Central de Ajuda do Sistema Kitagawa v2026.10

O conteúdo de cada seção está em docs/ajuda/*.md — um arquivo por seção.
Este módulo carrega os arquivos em tempo de importação e monta o dicionário
SECOES. Para editar qualquer seção, edite apenas o .md correspondente —
sem necessidade de reiniciar o servidor ou alterar código Python.
"""

import logging
import os
import re
import streamlit as st
from datetime import date
from pathlib import Path
try:
    from utils.download_utils import download_button as _st_download_button
except ImportError:
    from download_utils import download_button as _st_download_button

# ─────────────────────────────────────────────────────────────────────────────
# LOCALIZAÇÃO DOS ARQUIVOS DE CONTEÚDO
# ─────────────────────────────────────────────────────────────────────────────

# Detecta o caminho dos .md com fallback em múltiplos locais:
#   1. programa/docs/ajuda/      (estrutura Windows do projeto)
#   2. pasta do próprio ajuda.py  (sandbox / testes)
#   3. raiz do projeto           (compatibilidade legada)
def _resolver_docs_dir() -> Path:
    import sys

    # Quando rodando como executável PyInstaller:
    # - sys.frozen = True
    # - sys._MEIPASS = pasta _internal/ com os arquivos empacotados
    # Os .md foram adicionados com --add-data "*.md;." → ficam em _MEIPASS/
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
        candidatos = [
            meipass / "docs" / "ajuda",
            meipass,                          # .md na raiz do _internal/
            Path(sys.executable).parent,      # .md na pasta do exe
        ]
    else:
        aqui = Path(__file__).parent          # .../programa/ (ou .../abas/)
        raiz = aqui.parent if aqui.name == "abas" else aqui
        candidatos = [
            raiz / "docs" / "ajuda",
            aqui,
            raiz,
        ]

    for c in candidatos:
        if c.is_dir() and any(c.glob("*.md")):
            return c
    return candidatos[0]  # fallback

_DOCS_DIR = _resolver_docs_dir()


def _ler_md(filename: str) -> str:
    """Lê um arquivo .md da pasta docs/ajuda/. Retorna string vazia se não existir."""
    path = _DOCS_DIR / filename
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"_Arquivo `docs/ajuda/{filename}` não encontrado._"
    except Exception as e:
        return f"_Erro ao carregar `{filename}`: {e}_"


# ─────────────────────────────────────────────────────────────────────────────
# GRUPOS E SEÇÕES
# ─────────────────────────────────────────────────────────────────────────────

GRUPOS = {
    "🚀 Início Rápido": [
        "🚀 Primeiros Passos",
        "📚 Tutorial Completo",
        "🔑 Login e Usuários",
        "🔎 Modo Fácil",
    ],
    "🕐 Ponto": [
        "✏️ Registrar Ponto",
        "📱 QR Ponto",
        "📲 Ponto App Móvel",
        "📄 Relatórios de Ponto",
    ],
    "👥 Colaboradores": [
        # Funcionários contém sub-abas: Cadastro, Histórico de Atividades, Histórico Salarial
        "👥 Funcionários",
        "📋 Ficha do Funcionário",
        "☑️ Validação de Cadastro",
        "✍️ Assinaturas gov.br",
        "🏷️ Crachá",
        "🔗 Portal do Colaborador",
        "📜 Histórico de Atividades",
        "💰 Histórico Salarial",
        "📁 Arquivo Digital",
        "📋 Escala",
        "🏖️ Férias",
        "📅 Feriados",
        "✅ Aprovações",
        "🔀 Organograma",
        "📥 Importar Funcionários",
        "🚀 Onboarding",
        "🧲 Recrutamento",
        "🚪 Desligamento",
    ],
    "💰 Financeiro": [
        "📅 Fechamento de Mês",
        "💰 Folha Mensal",
        "🤖 Assistente de Folha",
        "💵 Adiantamentos e Vales",
        "⚖️ Pensão Alimentícia",
        "💰 Pagamentos e Trabalhistas",
        "🏦 Guia do FGTS",
        "📊 Comparativo de Folha",
        "🏭 Custo por Equipe",
        "⏱️ Banco de Horas",
        "🎁 Benefícios VT/VA",
        "📈 Previsão de Folha",
        "📊 Relatório Executivo",
        "📋 Tabelas Legais",
        "📋 Calculadora de Rescisão",
    ],
    "🩺 RH": [
        "🩺 Atestados",
        "⚠️ Ocorrências",
        "📋 Advertências",
        "📋 Afastamentos",
        "🦺 EPI",
        "🚗 CNH",
        "📋 Ordem de Serviço",
        "🎓 Cursos NR",
        "📋 PGRTR / PCMSO / LTCAT",
        "🔥 Burnout",
        "🎂 Aniversariantes",
        "💬 Alertas de Férias (WhatsApp)",
        "📅 Agenda de Exames",
        "⏰ Jornada 12x36",
        "📋 CAT",
        "📄 PPP",
        "🛡️ Compliance SST",
        "📅 Vencimentos",
    ],
    "📊 Análise": [
        "🔔 Alertas",
        "📊 Dashboard e Alertas",
        "📉 Absenteísmo",
        "📈 Produtividade",
        # IA Avançada contém sub-abas: Faltas, Turnover, Sazonalidade, CID, Previsão ML
        "🤖 IA Avançada",
        "🤖 Previsão ML",
        "💬 Chatbot RH",
        "📊 KPIs de RH",
        "🗺️ Heatmap de Absenteísmo",
        "🌡️ Pesquisa de Clima",
    ],
    "🌾 Operacional": [
        "🌾 Período Operacional",
        # WhatsApp contém sub-aba: Convocação de Urgência
        "💬 WhatsApp",
        "🚨 Convocação de Urgência",
        "🌿 Ambiental",
        "📦 CAGED",
        "🚐 Transporte Rural",
        # Cana-de-açúcar / SST rural
        "🌾 NR-31 Rural",
        "🔪 Ferramentas Rastreáveis",
        "🌡️ Monitoramento de Calor",
        "💬 DDS",
    ],
    "🚀 RH Estratégico": [
        "🎯 Retenção Proativa",
        "📊 Simulador de Reajuste",
        "🛡️ Provisões Automáticas",
        "🎯 Risco de Turnover",
        "🏆 Cargos e Salários",
        "⭐ Avaliação 360°",
        "📋 PDI",
        "📦 9-Box Matrix",
        "🔮 Planejamento de Sucessão",
        "🔄 Gestão de Contratos",
    ],
    "⚖️ Obrigações Legais": [
        "📝 Contrato PDF",
        "🏛️ e-Social XML",
        "💼 DIRF",
        "🏦 GFIP/SEFIP",
        "💳 CNAB 240",
        "🔁 CNAB Retorno",
        "📋 RAIS",
        "📋 EFD-Reinf",
        "♿ Cotas Sociais",
        "🧾 DCTFWeb",
        "🕓 AFD / AEJ (Portaria 671)",
    ],
    "⚙️ Sistema": [
        # Configurações contém sub-aba: Recuperação de Emergência
        "⚙️ Configurações e Backup",
        "🚀 Configuração Inicial",
        "🚑 Recuperação de Emergência",
        "🔍 Auditoria",
        "🧮 Regras de Cálculo",
        "📋 Tabelas INSS e IRRF",
        "❓ Perguntas Frequentes",
        "💾 Gerenciar Backups",
        "🔐 Usuários & Permissões",
        "❤️ Saúde do Sistema",
        "📋 Changelog",
        "🧪 Modo Demonstração",
    ],
    "📦 Estoque": [
        "🔧 Estoque de Peças",
        "🌱 Insumos Agrícolas",
        "🌾 Lavoura",
        "⛽ Abastecimento",
    ],
}

TODAS_SECOES = [s for grupo in GRUPOS.values() for s in grupo]

# ─────────────────────────────────────────────────────────────────────────────
# MAPA: título da seção → arquivo .md
# ─────────────────────────────────────────────────────────────────────────────

_SECAO_PARA_ARQUIVO = {
    "🚀 Primeiros Passos":          "Primeiros_Passos.md",
    "📚 Tutorial Completo":         "Tutorial_Completo.md",
    "🔑 Login e Usuários":          "Login_e_Usuários.md",
    "✏️ Registrar Ponto":           "Registrar_Ponto.md",
    "📱 QR Ponto":                  "QR_Ponto.md",
    "🔔 Alertas":                    "Alertas.md",
    "📅 Vencimentos":                "Vencimentos.md",
    "☑️ Validação de Cadastro":      "Validacao_Cadastro.md",
    "✍️ Assinaturas gov.br":         "Assinaturas_govbr.md",
    "🧾 DCTFWeb":                    "DCTFWeb.md",
    "🕓 AFD / AEJ (Portaria 671)":   "AFD_AEJ.md",
    "📄 Relatórios de Ponto":       "Relatórios_de_Ponto.md",
    "👥 Funcionários":              "Funcionários.md",
    "🏷️ Crachá":                    "Crachá.md",
    "🔗 Portal do Colaborador":      "Portal_Colaborador.md",
    "📁 Arquivo Digital":           "Arquivo_Digital.md",
    "📋 Escala":                    "Escala.md",
    "🏖️ Férias":                    "Férias.md",
    "📅 Feriados":                  "Feriados.md",
    "📅 Fechamento de Mês":         "Fechamento_de_Mês.md",
    "💰 Pagamentos e Trabalhistas": "Pagamentos_e_Trabalhistas.md",
    "⏱️ Banco de Horas":            "Banco_de_Horas.md",
    "💰 Histórico Salarial":        "Histórico_Salarial.md",
    "📊 Comparativo de Folha":      "Comparativo_Folha.md",
    "🏭 Custo por Equipe":          "Custo_por_Equipe.md",
    "🎂 Aniversariantes":           "Aniversariantes.md",
    "💬 Alertas de Férias (WhatsApp)": "Alertas_WhatsApp.md",
    "🩺 Atestados":                 "Atestados.md",
    "⚠️ Ocorrências":               "Ocorrências.md",
    "🦺 EPI":                       "EPI.md",
    "🎓 Cursos NR":                 "Cursos_NR.md",
    "📋 PGRTR / PCMSO / LTCAT":     "PGRTR_PCMSO_LTCAT.md",
    "🔥 Burnout":                   "Burnout.md",
    "📊 Dashboard e Alertas":       "Dashboard_e_Alertas.md",
    "📉 Absenteísmo":               "Absenteísmo.md",
    "🤖 IA Avançada":               "IA_Avançada.md",
    "📈 Produtividade":             "Produtividade.md",
    "📜 Histórico de Atividades":   "Histórico_de_Atividades.md",
    "🤖 Previsão ML":               "Previsão_ML.md",
    "⚙️ Configurações e Backup":    "Configurações_e_Backup.md",
    "🚑 Recuperação de Emergência": "Recuperação_de_Emergência.md",
    "🔍 Auditoria":                 "Auditoria.md",
    "💬 WhatsApp":                  "WhatsApp.md",
    "🚨 Convocação de Urgência":    "Convocação_de_Urgência.md",
    "🧮 Regras de Cálculo":         "Regras_de_Cálculo.md",
    "📋 Tabelas INSS e IRRF":       "Tabelas_INSS_e_IRRF.md",
    "❓ Perguntas Frequentes":      "Perguntas_Frequentes.md",
    "🌾 Período Operacional":        "Período_Operacional.md",
    # Novos módulos SST
    "🚗 CNH":                        "CNH.md",
    "📋 Ordem de Serviço":           "Ordem_de_Serviço.md",
    "🏦 Guia do FGTS":              "Guia_do_FGTS.md",
    "🌿 Ambiental":                  "Ambiental.md",
    # Colaboradores novos
    "✅ Aprovações":                  "Aprovacoes.md",
    "🔀 Organograma":                "Organograma.md",
    "📥 Importar Funcionários":      "Importar_Funcionarios.md",
    # Financeiro novos
    "🎁 Benefícios VT/VA":           "Beneficios_VT_VA.md",
    "📈 Previsão de Folha":          "Previsao_de_Folha.md",
    "📊 Relatório Executivo":        "Relatorio_Executivo.md",
    # RH novos
    "📅 Agenda de Exames":           "Agenda_Exames.md",
    "⏰ Jornada 12x36":              "Jornada_12x36.md",
    # Análise novos
    "💬 Chatbot RH":                 "Chatbot_RH.md",
    "📊 KPIs de RH":                 "KPIs_de_RH.md",
    "🗺️ Heatmap de Absenteísmo":     "Heatmap_Absenteismo.md",
    # RH Estratégico
    "🎯 Retenção Proativa":          "Retencao_Proativa.md",
    "📊 Simulador de Reajuste":      "Simulador_Reajuste.md",
    "🛡️ Provisões Automáticas":      "Provisoes_Automaticas.md",
    "🎯 Risco de Turnover":          "Risco_de_Turnover.md",
    "🏆 Cargos e Salários":          "Cargos_e_Salarios.md",
    "⭐ Avaliação 360°":             "Avaliacao_360.md",
    "📋 PDI":                        "PDI.md",
    "📦 9-Box Matrix":               "Nine_Box.md",
    "🔮 Planejamento de Sucessão":   "Planejamento_Sucessao.md",
    "🔄 Gestão de Contratos":        "Gestao_de_Contratos.md",
    # Obrigações Legais
    "📝 Contrato PDF":               "Contrato_PDF.md",
    "🏛️ e-Social XML":               "eSocial_XML.md",
    "💼 DIRF":                       "DIRF.md",
    "🏦 GFIP/SEFIP":                 "GFIP_SEFIP.md",
    "💳 CNAB 240":                   "CNAB_240.md",
    "♿ Cotas Sociais":               "Cotas_Sociais.md",
    # Sistema novo
    "💾 Gerenciar Backups":          "Gerenciar_Backups.md",
    "🔐 Usuários & Permissões":            "Permissoes_RBAC.md",
    "❤️ Saúde do Sistema":           "Saude_do_Sistema.md",
    "📋 Changelog":                  "Changelog_Sistema.md",
    "🔎 Modo Fácil":                 "Modo_Facil.md",
    "🧪 Modo Demonstração":          "Modo_Demonstracao.md",
    "🔧 Estoque de Peças":           "Estoque_de_Pecas.md",
    "🌱 Insumos Agrícolas":          "Insumos_Agricolas.md",
    "🌾 Lavoura":                    "Lavoura.md",
    "⛽ Abastecimento":              "Abastecimento.md",
    # Colaboradores novos
    # RH novos
    "📋 Advertências":               "Advertencias.md",
    "📋 Afastamentos":               "Afastamentos.md",
    "📋 CAT":                        "CAT.md",
    "📄 PPP":                        "PPP.md",
    "🛡️ Compliance SST":             "Compliance_SST.md",
    # Financeiro novos
    "💰 Folha Mensal":               "Folha_Mensal.md",
    "📋 Tabelas Legais":             "Tabelas_Legais.md",
    # Operacional / SST rural
    "📦 CAGED":                      "CAGED.md",
    "🌾 NR-31 Rural":                "NR31_Rural.md",
    "🔪 Ferramentas Rastreáveis":    "Ferramentas_Rastreaveis.md",
    "🌡️ Monitoramento de Calor":     "Monitoramento_Calor.md",
    "💬 DDS":                        "DDS.md",
    # Novos módulos (2026.23+)
    "📋 Ficha do Funcionário":       "Ficha_do_Funcionario.md",
    "🚀 Onboarding":                 "Onboarding.md",
    "🚐 Transporte Rural":           "Transporte_Rural.md",
    "🤖 Assistente de Folha":        "Assistente_de_Folha.md",
    "💵 Adiantamentos e Vales":      "Adiantamentos_e_Vales.md",
    "⚖️ Pensão Alimentícia":         "Pensao_Alimenticia.md",
    "🧲 Recrutamento":               "Recrutamento.md",
    "🚪 Desligamento":               "Desligamento.md",
    "📋 Calculadora de Rescisão":    "Calculadora_de_Rescisao.md",
    "📲 Ponto App Móvel":            "Ponto_App_Movel.md",
    "🗺️ Heatmap de Absenteísmo":     "Heatmap_Absenteismo.md",
    "🔁 CNAB Retorno":               "CNAB_Retorno.md",
    "📋 RAIS":                       "RAIS.md",
    "📋 EFD-Reinf":                  "EFD_Reinf.md",
    "🌡️ Pesquisa de Clima":          "Pesquisa_de_Clima.md",
    "🚀 Configuração Inicial":       "Configuracao_Inicial.md",
}

# Carrega todos os conteúdos uma única vez na importação do módulo.
# Em desenvolvimento o Streamlit detecta mudanças nos .md via file watcher
# e faz hot-reload automaticamente sem necessidade de restart.
SECOES: dict[str, str] = {
    titulo: _ler_md(arquivo)
    for titulo, arquivo in _SECAO_PARA_ARQUIVO.items()
}

# Print da tela: docs/ajuda/img/<nome do .md>.jpg (gerado por gerar_prints_ajuda.py
# no modo demonstração — só dados de exemplo). Aparece onde o .md tem a marca abaixo; sem ela, no fim.
# Prints extras: <!-- print: Nome | Sub-aba > Botão --> mostra img/Nome.jpg naquele ponto; o gerador
# abre a aba do artigo e clica, em ordem, nos textos depois do "|" antes de tirar o print.
_IMG_DIR = _DOCS_DIR / "img"
_MARCA_PRINT = "<!-- print -->"
_RE_PRINT_EXTRA = re.compile(r"<!-- print:\s*([^|>]+?)\s*(?:\|\s*(.*?))?\s*-->")


def _imagem_da_secao(secao: str) -> Path | None:
    arquivo = _SECAO_PARA_ARQUIVO.get(secao)
    if not arquivo:
        return None
    img = _IMG_DIR / f"{Path(arquivo).stem}.jpg"
    return img if img.exists() else None


def prints_extras(conteudo: str) -> list[tuple[str, list[str]]]:
    """[(nome da imagem, [textos a clicar])] das marcas <!-- print: ... --> de um artigo."""
    return [(m.group(1), [c.strip() for c in (m.group(2) or "").split(">") if c.strip()])
            for m in _RE_PRINT_EXTRA.finditer(conteudo)]


_LEGENDA_PRINT = "Como a tela aparece no sistema (dados de exemplo)"


def _partes_do_artigo(conteudo: str, secao: str) -> list[tuple[str, object]]:
    """Texto e imagens do artigo em ordem: [("md", texto) | ("img", (Path, legenda))]. Print que falta é pulado."""
    partes: list[tuple[str, object]] = []
    principal = _imagem_da_secao(secao)
    principal = (principal, _LEGENDA_PRINT) if principal else None
    antes, achou, depois = conteudo.partition(_MARCA_PRINT)
    blocos = [(antes, principal), (depois, None)] if achou else [(conteudo, None)]
    for texto, img_depois in blocos:
        pos = 0
        for m in _RE_PRINT_EXTRA.finditer(texto):
            partes.append(("md", texto[pos:m.start()]))
            extra = _IMG_DIR / f"{m.group(1)}.jpg"
            if extra.exists():
                cliques = [c.strip() for c in (m.group(2) or "").split(">") if c.strip()]
                legenda = (f"Aba {' › '.join(cliques)} — dados de exemplo" if cliques else _LEGENDA_PRINT)
                partes.append(("img", (extra, legenda)))
            pos = m.end()
        partes.append(("md", texto[pos:]))
        if img_depois:
            partes.append(("img", img_depois))
    if principal and not achou:
        partes.append(("img", principal))
    return [(t, v) for t, v in partes if t == "img" or str(v).strip()]

# ─────────────────────────────────────────────────────────────────────────────
# NAVEGAÇÃO: seção → aba do app
# ─────────────────────────────────────────────────────────────────────────────

SECAO_PARA_ABA = {
    # Abas diretas no menu
    "🚀 Primeiros Passos":          "Início",
    "📚 Tutorial Completo":         "Início",
    "✏️ Registrar Ponto":           "Registrar Ponto",
    "📱 QR Ponto":                  "QR Ponto",
    "🔔 Alertas":                    "Alertas",
    "📅 Vencimentos":                "Vencimentos",
    "☑️ Validação de Cadastro":      "Validação de Cadastro",
    "✍️ Assinaturas gov.br":         "Assinaturas gov.br",
    "🧾 DCTFWeb":                    "DCTFWeb",
    "🕓 AFD / AEJ (Portaria 671)":   "AFD / AEJ (671/2021)",
    "📄 Relatórios de Ponto":       "Relatórios de Ponto",
    "👥 Funcionários":              "Funcionários",
    "📁 Arquivo Digital":           "Ficha do Funcionário",  # mesma tela (Arquivo Digital não está no menu)
    "📋 Escala":                    "Escala",
    "🏖️ Férias":                    "Férias",
    "📅 Feriados":                  "Feriados",
    "📅 Fechamento de Mês":         "Fechamento de Mês",
    "💰 Pagamentos e Trabalhistas": "Pagamentos e Trabalhistas",
    "⏱️ Banco de Horas":            "Banco de Horas",
    "📊 Comparativo de Folha":      "Comparativo de Folha",
    "🏭 Custo por Equipe":          "Custo por Equipe",
    "🎂 Aniversariantes":           "Início",
    "💬 Alertas de Férias (WhatsApp)": "Férias",
    "🩺 Atestados":                 "Atestados",
    "⚠️ Ocorrências":               "Ocorrências",
    "🦺 EPI":                       "EPI",
    "🎓 Cursos NR":                 "Cursos NR",
    "📋 PGRTR / PCMSO / LTCAT":     "PGRTR / PCMSO / LTCAT",
    "🔥 Burnout":                   "Burnout",
    "📊 Dashboard e Alertas":       "Dashboard",
    "📉 Absenteísmo":               "Absenteísmo",
    "📈 Produtividade":             "Produtividade",
    "🔍 Auditoria":                 "Auditoria",
    "🌾 Período Operacional":        "Período Operacional",

    # Sub-abas dentro de Funcionários
    "🏷️ Crachá":                    "Crachá",
    "🔗 Portal do Colaborador":      "Portal do Colaborador",
    "📜 Histórico de Atividades":   "Funcionários",   # aba 📜 Histórico de Atividades dentro de Funcionários
    "💰 Histórico Salarial":        "Histórico Salarial",

    # Sub-abas dentro de WhatsApp
    "💬 WhatsApp":                  "WhatsApp",
    "🚨 Convocação de Urgência":    "WhatsApp",       # aba 🚨 Convocação de Urgência dentro de WhatsApp

    # Sub-abas dentro de IA Avançada
    "🤖 IA Avançada":               "IA Avançada",
    "🤖 Previsão ML":               "IA Avançada",    # aba 🤖 Previsão ML dentro de IA Avançada

    # Sub-abas dentro de Configurações
    "⚙️ Configurações e Backup":    "Configurações",
    "🚑 Recuperação de Emergência": "Configurações",  # aba 🚑 Recuperação de Emergência dentro de Configurações
    # Novos módulos SST
    "🚗 CNH":                        "CNH",
    "📋 Ordem de Serviço":           "Ordem de Serviço",
    "🏦 Guia do FGTS":              "Guia do FGTS",
    "🌿 Ambiental":                  "Ambiental",
    # RH
    "📋 Advertências":               "Advertências",
    "📋 Afastamentos":               "Afastamentos",
    "📋 CAT":                        "CAT",
    "📄 PPP":                        "PPP",
    "🛡️ Compliance SST":             "Compliance SST",
    # Financeiro
    "💰 Folha Mensal":               "Folha Mensal",
    "📋 Tabelas Legais":             "Tabelas Legais",
    # Operacional / SST rural
    "📦 CAGED":                      "CAGED",
    "🌾 NR-31 Rural":                "NR-31 Rural",
    "🔪 Ferramentas Rastreáveis":    "Ferramentas Rastreáveis",
    "🌡️ Monitoramento de Calor":     "Monitoramento de Calor",
    "💬 DDS":                        "DDS",
    # Sistema
    "🔐 Usuários & Permissões":            "Usuários & Permissões",
    "❤️ Saúde do Sistema":           "Saúde do Sistema",
    "📋 Changelog":                  "Changelog",
    "🔧 Estoque de Peças":           "Estoque de Peças",
    "🌱 Insumos Agrícolas":          "Insumos Agrícolas",
    "🌾 Lavoura":                    "Lavoura",
    "⛽ Abastecimento":              "Abastecimento",
    # Abas do menu que estavam sem o botão "Ir para" (e sem print na Ajuda)
    "✅ Aprovações":                 "Aprovações",
    "🔀 Organograma":                "Organograma",
    "📥 Importar Funcionários":      "Importar Funcionários",
    "🎁 Benefícios VT/VA":           "Benefícios VT/VA",
    "📈 Previsão de Folha":          "Previsão de Folha",
    "📊 Relatório Executivo":        "Relatório Executivo",
    "📅 Agenda de Exames":           "Agenda de Exames",
    "⏰ Jornada 12x36":              "Jornada 12x36",
    "💬 Chatbot RH":                 "Chatbot RH",
    "📊 KPIs de RH":                 "KPIs de RH",
    "🎯 Retenção Proativa":          "Retenção Proativa",
    "📊 Simulador de Reajuste":      "Simulador de Reajuste",
    "🛡️ Provisões Automáticas":      "Provisões Automáticas",
    "🎯 Risco de Turnover":          "Risco de Turnover",
    "🏆 Cargos e Salários":          "Cargos e Salários",
    "⭐ Avaliação 360°":             "Avaliação 360°",
    "📋 PDI":                        "PDI",
    "📦 9-Box Matrix":               "9-Box Matrix",
    "🔮 Planejamento de Sucessão":   "Planejamento de Sucessão",
    "🔄 Gestão de Contratos":        "Gestão de Contratos",
    "📝 Contrato PDF":               "Contrato PDF",
    "🏛️ e-Social XML":               "e-Social XML",
    "💼 DIRF":                       "DIRF",
    "🏦 GFIP/SEFIP":                 "GFIP/SEFIP",
    "💳 CNAB 240":                   "CNAB",
    "♿ Cotas Sociais":              "Cotas Sociais",
    "💾 Gerenciar Backups":          "Gerenciar Backups",
    # Novos módulos (2026.23+)
    "📋 Ficha do Funcionário":       "Ficha do Funcionário",
    "🚀 Onboarding":                 "Onboarding",
    "🚐 Transporte Rural":           "Transporte Rural",
    "🤖 Assistente de Folha":        "Assistente de Folha",
    "💵 Adiantamentos e Vales":      "Adiantamentos e Vales",
    "⚖️ Pensão Alimentícia":         "Pensão Alimentícia",
    "🧲 Recrutamento":               "Recrutamento",
    "🚪 Desligamento":               "Desligamento",
    "📋 Calculadora de Rescisão":    "Calculadora de Rescisão",
    "📲 Ponto App Móvel":            "Ponto App Móvel",
    "🗺️ Heatmap de Absenteísmo":     "Absenteísmo",
    "🔁 CNAB Retorno":               "CNAB",
    "📋 RAIS":                       "RAIS",
    "📋 EFD-Reinf":                  "EFD-Reinf",
    "🌡️ Pesquisa de Clima":          "Pesquisa de Clima",
    "🚀 Configuração Inicial":       "Configuração Inicial",
}

# Dica adicional para seções que ficam dentro de sub-abas
_SECAO_HINT = {
    "🏷️ Crachá":                    "Crachá (menu principal)",
    "🗺️ Heatmap de Absenteísmo":     "Absenteísmo → aba 🔥 Mapa de calor",
    "🔁 CNAB Retorno":               "CNAB → aba 📥 Retorno",
    "🔗 Portal do Colaborador":      "Portal do Colaborador (menu principal)",
    "📁 Arquivo Digital":           "Ficha do Funcionário → aba 📤 Upload de Documentos",
    "📜 Histórico de Atividades":   "Funcionários → aba 📜 Histórico de Atividades",
    "💰 Histórico Salarial":        "Funcionários → 💰 Histórico Salarial (menu)",
    "🚨 Convocação de Urgência":    "WhatsApp → aba 🚨 Convocação de Urgência",
    "🤖 Previsão ML":               "IA Avançada → aba 🤖 Previsão ML",
    "🚑 Recuperação de Emergência": "Configurações → aba 🚑 Recuperação de Emergência",
    "📱 QR Ponto":                   "Ponto & Escala → 📱 QR Ponto (menu)",
    "📊 Comparativo de Folha":        "Folha & Cálculos → 📊 Comparativo de Folha (menu)",
    "🏭 Custo por Equipe":            "Pagamentos e Trabalhistas → Comparativo de Folha → sub-aba 🏭 Por Equipe",
    "🎂 Aniversariantes":             "🏠 Início → coluna da direita, card 🎂 Aniversários do Mês",
    "💬 Alertas de Férias (WhatsApp)":"🏖️ Férias → seção inferior 💬 Alertas de Férias",
    "🔐 Usuários & Permissões":             "Usuários & Permissões (menu principal)",
}



# ─────────────────────────────────────────────────────────────────────────────
# BUSCA NO CONTEÚDO
# ─────────────────────────────────────────────────────────────────────────────

import re as _re
import unicodedata as _unicodedata
logger = logging.getLogger(__name__)


def _normalizar(texto: str) -> str:
    """Remove acentos e caixa para comparação accent-insensitive."""
    return (
        _unicodedata.normalize("NFKD", texto)
        .encode("ASCII", "ignore")
        .decode()
        .lower()
    )


def _highlight(texto: str, termo: str) -> str:
    """
    Marca todas as ocorrências de `termo` no texto com <mark>.
    Blocos de código (entre ```) são preservados sem alteração.
    """
    _MARK = (
        '<mark style="background:#FFF176;color:#111;border-radius:3px;'
        'padding:1px 4px;font-weight:600">{}</mark>'
    )
    partes = _re.split(r"(```.*?```)", texto, flags=_re.DOTALL)
    resultado = []
    for parte in partes:
        if parte.startswith("```"):
            resultado.append(parte)           # bloco de código — não alterar
        else:
            hl = _re.sub(
                _re.escape(termo),
                lambda m: _MARK.format(m.group()),
                parte,
                flags=_re.IGNORECASE,
            )
            resultado.append(hl)
    return "".join(resultado)


def _extrair_trechos(conteudo: str, termo: str, max_trechos: int = 3) -> list:
    """
    Retorna até `max_trechos` trechos de texto contendo o termo.
    A extração respeita parágrafos (separados por linha em branco).
    Parágrafos longos são aparados ao redor da primeira ocorrência.
    """
    termo_lower = termo.lower()
    paragrafos = [p.strip() for p in conteudo.split("\n\n") if p.strip()]
    trechos = []

    for paragrafo in paragrafos:
        if len(trechos) >= max_trechos:
            break
        if termo_lower not in paragrafo.lower():
            continue

        if len(paragrafo) <= 450:
            trechos.append(paragrafo)
        else:
            # Parágrafo grande: retorna linhas ao redor da ocorrência
            linhas = paragrafo.split("\n")
            for i, linha in enumerate(linhas):
                if termo_lower in linha.lower():
                    ini = max(0, i - 1)
                    fim = min(len(linhas), i + 4)
                    trecho = "\n".join(linhas[ini:fim]).strip()
                    if ini > 0:
                        trecho = "…\n" + trecho
                    if fim < len(linhas):
                        trecho = trecho + "\n…"
                    trechos.append(trecho)
                    break   # um trecho por parágrafo longo

    return trechos


def _buscar(termo: str) -> tuple:
    """
    Busca `termo` em todos os SECOES.
    Retorna (resultados, modo) onde:
      resultados = lista de (secao, n_ocorrencias, trechos)
      modo       = 'exato' | 'accent' | 'nenhum'
    """
    termo_lower = termo.lower()
    resultados = []

    for secao, conteudo in SECOES.items():
        n = conteudo.lower().count(termo_lower)
        if n > 0:
            resultados.append((secao, n, _extrair_trechos(conteudo, termo_lower)))

    if resultados:
        resultados.sort(key=lambda x: x[1], reverse=True)
        return resultados, "exato"

    # Fallback accent-insensitive: normaliza termo e conteúdo
    termo_norm = _normalizar(termo)
    for secao, conteudo in SECOES.items():
        conteudo_norm = _normalizar(conteudo)
        n = conteudo_norm.count(termo_norm)
        if n > 0:
            # Extrai trechos do conteúdo original (com acentos)
            trechos = _extrair_trechos(conteudo, termo_norm)
            resultados.append((secao, n, trechos))

    resultados.sort(key=lambda x: x[1], reverse=True)
    return resultados, ("accent" if resultados else "nenhum")


def _exibir_resultados_busca(termo: str) -> None:
    """Exibe os resultados da busca com highlight, contagem e navegação."""

    resultados, modo = _buscar(termo)

    if not resultados:
        st.warning(f"Nenhum resultado para **\"{termo}\"**.")
        st.info(
            "💡 Tente: `horas extras`, `backup`, `feriado`, `holerite`, "
            "`rescisão`, `INSS`, `importar`, `atestado`."
        )
        return

    total_ocorrencias = sum(r[1] for r in resultados)
    total_secoes = len(resultados)
    termo_exibir = termo

    # Cabeçalho de resultados
    col_r1, col_r2 = st.columns([3, 1])
    with col_r1:
        if modo == "accent":
            st.info(
                f"🔍 Busca aproximada (sem acentos): **{total_ocorrencias}** ocorrência(s) "
                f"em **{total_secoes}** seção(ões) para \"{termo}\""
            )
        else:
            st.success(
                f"✅ **{total_ocorrencias}** ocorrência(s) em **{total_secoes}** "
                f"seção(ões) para \"{termo}\""
            )
    with col_r2:
        if st.button("✕ Nova busca", key="ajuda_nova_busca", width="stretch"):
            st.session_state["_ajuda_gen"] = st.session_state.get("_ajuda_gen", 0) + 1
            st.rerun()

    st.markdown("")

    # Exibe cada seção encontrada
    auto_expand = total_secoes <= 3
    for secao, n_ocorrencias, trechos in resultados:
        label_plural = "ocorrência" if n_ocorrencias == 1 else "ocorrências"
        with st.expander(
            f"📌 {secao} — {n_ocorrencias} {label_plural}",
            expanded=auto_expand,
        ):
            if trechos:
                for i, trecho in enumerate(trechos):
                    # Highlight: tenta com o termo original, depois com normalizado
                    hl_termo = termo if modo == "exato" else _normalizar(termo)
                    trecho_hl = _highlight(trecho, hl_termo)
                    st.markdown(trecho_hl, unsafe_allow_html=True)
                    if i < len(trechos) - 1:
                        st.markdown(
                            "<hr style='margin:6px 0;border:none;border-top:"
                            "1px solid var(--border-color,#e0e0e0)'>",
                            unsafe_allow_html=True,
                        )
                if n_ocorrencias > len(trechos) * 1:
                    st.caption(
                        f"↑ mostrando {len(trechos)} de {n_ocorrencias} ocorrência(s) — "
                        "abra a seção completa para ver todas."
                    )
            else:
                st.caption("(trecho não disponível — abra a seção completa)")

            # Botão de navegação para a seção completa
            if st.button(
                f"📖 Abrir seção completa",
                key=f"busca_ir_{secao}",
                width="stretch",
            ):
                st.session_state["ajuda_secao_sel"] = secao
                st.session_state["_ajuda_gen"] = st.session_state.get("_ajuda_gen", 0) + 1
                st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

def aba_ajuda() -> None:
    """Central de Ajuda com navegação por botões — conteúdo carregado de docs/ajuda/."""

    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    try:
        from config import Config as _Cfg
        _versao = _Cfg.VERSAO
    except Exception:
        _versao = "2026.10"
    cabecalho_pagina("Central de Ajuda — Sistema Kitagawa", subtitulo=f"Manual completo · v{_versao} · Suporte: Deyvid Gustavo — (34) 99774-8166", icone="📖")

    # ── Busca ──────────────────────────────────────────────────────────────
    # Padrão oficial Streamlit para resetar text_input:
    # nunca escrever na chave do widget após render — usa geração incremental.
    _gen = st.session_state.get("_ajuda_gen", 0)
    _widget_key = f"ajuda_busca_{_gen}"

    col_inp, col_clr = st.columns([5, 1])
    with col_inp:
        termo = st.text_input(
            "🔍 Buscar no manual",
            placeholder="Ex.: horas extras, férias, backup, rescisão, holerite, INSS…",
            key=_widget_key,
        ).strip().lower()
    with col_clr:
        tem_termo = bool(st.session_state.get(_widget_key, "").strip())
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if tem_termo:
            if st.button("✕ Limpar", key="ajuda_limpar", width="stretch"):
                st.session_state["_ajuda_gen"] = _gen + 1
                st.rerun()

    if termo:
        _exibir_resultados_busca(termo)
        return

    st.markdown("")

    # ── Layout: navegação à esquerda, conteúdo à direita ──────────────────
    col_nav, col_conteudo = st.columns([1, 3], gap="large")

    secao_atual = st.session_state.get("ajuda_secao_sel", TODAS_SECOES[0])

    with col_nav:
        # Painel de nav com altura fixa + scroll — mesma altura que o conteúdo
        with st.container(height=650, border=True):
            st.markdown("#### Seções")
            for grupo, secoes in GRUPOS.items():
                st.markdown(
                    f"<div style='font-size:11px;font-weight:700;text-transform:uppercase;"
                    f"letter-spacing:.06em;color:#6b8aaa;margin:10px 0 3px;'>{grupo}</div>",
                    unsafe_allow_html=True,
                )
                for s in secoes:
                    if st.button(s, key=f"nav_{s}", width="stretch"):
                        st.session_state["ajuda_secao_sel"] = s
                        st.rerun()

        # Botão "Ir para" e download ficam fora do container, abaixo do painel
        aba_real = SECAO_PARA_ABA.get(secao_atual)
        if aba_real:
            hint = _SECAO_HINT.get(secao_atual)
            if hint:
                st.info(f"📍 Dentro de: **{hint}**")
            if st.button(
                f"➡️ Ir para: {hint or aba_real}",
                key="btn_ir_aba",
                width="stretch",
                type="primary",
                help=f"Abre '{aba_real}' no menu lateral",
            ):
                st.session_state["_navegar_para_aba"] = aba_real
                st.rerun()

        try:
            from config import Config as _Cfg
            _guia = _Cfg.paths.ROOT_DIR / "GUIA_RAPIDO.md"
        except Exception:
            _guia = Path(__file__).parent.parent / "GUIA_RAPIDO.md"
        if _guia.exists():
            _st_download_button(
                "📥 Baixar Guia Rápido (.md)",
                data=_guia.read_bytes(),
                file_name=f"Manual_Kitagawa_{date.today().strftime('%Y%m%d')}.md",
                mime="text/markdown",
                width="stretch",
            )

    with col_conteudo:
        conteudo = SECOES.get(secao_atual, "")
        # Painel de conteúdo com mesma altura — scroll interno mantém os dois
        # painéis alinhados; a página não precisa rolar para ler o artigo.
        with st.container(height=650, border=True):
            if conteudo:
                for tipo, valor in _partes_do_artigo(conteudo, secao_atual):
                    if tipo == "img":
                        st.image(str(valor[0]), caption=valor[1], width="stretch")
                    else:
                        st.markdown(valor)
            else:
                st.info("Selecione uma seção no menu à esquerda.")
