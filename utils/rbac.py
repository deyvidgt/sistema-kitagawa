# -*- coding: utf-8 -*-
"""
utils/rbac.py
=============
RBAC — Controle de Acesso Baseado em Perfil.

Perfis:
  gestor          → acesso total
  rh_estrategico  → tudo exceto configurações do sistema
  rh_operacional  → ponto, SST, funcionários (sem folha financeira)
  financeiro      → folha, cálculos, obrigações legais
  operador        → leitura básica (compatibilidade legada)
  almoxarifado    → Estoque de Peças (perfil Almoxarifado do módulo)
  mecanico        → Estoque de Peças (perfil Mecânico do módulo)
  insumos         → Insumos Agrícolas e Lavoura (perfil Operador do módulo)
  abastecimento   → Abastecimento (perfil Operador do módulo)
"""
from __future__ import annotations

PERFIS: dict[str, str] = {
    "admin":           "🛡️ Administrador — Sistema completo + usuários",
    "gestor":          "🔐 Gestor — Acesso Total",
    "rh_estrategico":  "🚀 RH Estratégico — Tudo exceto configurações",
    "rh_operacional":  "👤 RH Operacional — Ponto, SST e funcionários",
    "financeiro":      "💰 Financeiro — Folha, cálculos e obrigações",
    "operador":        "🔑 Operador — Leitura básica",
    "almoxarifado":    "📦 Almoxarifado — Estoque de Peças e Oficina",
    "mecanico":        "🔧 Mecânico — Peças, saídas, O.S. e pneus",
    "insumos":         "🌱 Insumos — Controle de insumos agrícolas e lavoura",
    "abastecimento":   "⛽ Abastecimento — Combustível e custos da frota",
}

_ABAS_PUBLICAS: frozenset[str] = frozenset({"Início", "Ajuda"})

# Mapa perfil → abas liberadas.
# "gestor" não tem lista: retorna True para qualquer aba.
_ABAS_POR_PERFIL: dict[str, frozenset[str]] = {

    "rh_estrategico": frozenset({
        "Funcionários", "Ficha do Funcionário", "Uniformes", "Aprovações", "Recrutamento", "Desligamento",
        "Organograma", "Onboarding", "Afastamentos", "Advertências", "Assinaturas gov.br", "Portal do Colaborador",
        "Registrar Ponto", "QR Ponto", "Escala", "Relatórios de Ponto", "Banco de Horas", "Ponto App Móvel",
        "Período Operacional", "Feriados", "Jornada 12x36",
        "Pagamentos e Trabalhistas", "Guia do FGTS", "Fechamento de Mês",
        "Folha Mensal", "Assistente de Folha", "Adiantamentos e Vales", "Pensão Alimentícia", "Calculadora de Rescisão", "Tabelas Legais",
        "Férias", "CAGED", "Benefícios VT/VA", "Comparativo de Folha",
        "Validação de Cadastro",
        "Contrato PDF", "e-Social XML", "DIRF", "GFIP/SEFIP", "CNAB",
        "RAIS", "AFD / AEJ (671/2021)", "EFD-Reinf", "DCTFWeb", "Cotas Sociais",
        "Pesquisa de Clima",
        "Atestados", "EPI", "CNH", "Cursos NR", "Ordem de Serviço",
        "PGRTR / PCMSO / LTCAT", "Ambiental", "CAT", "PPP",
        "Compliance SST", "Agenda de Exames", "Vencimentos",
        "NR-31 Rural", "Ferramentas Rastreáveis", "Monitoramento de Calor", "DDS", "Transporte Rural",
        "Dashboard", "Alertas", "Absenteísmo", "Produtividade",
        "IA Avançada", "Chatbot RH", "Burnout",
        "Ocorrências", "WhatsApp",
        "Crachá", "Importar Funcionários", "Arquivo Digital", "Histórico Salarial",
        "Custo por Equipe", "KPIs de RH", "Retenção Proativa",
        "Simulador de Reajuste", "Provisões Automáticas", "Cargos e Salários",
        "Avaliação 360°", "PDI", "9-Box Matrix", "Gestão de Contratos",
        "Risco de Turnover", "Planejamento de Sucessão",
        "Relatório Executivo", "Previsão de Folha", "Auditoria",
        "Changelog",
    }),

    "rh_operacional": frozenset({
        "Funcionários", "Ficha do Funcionário", "Uniformes", "Aprovações", "Recrutamento", "Desligamento",
        "Organograma", "Onboarding", "Afastamentos", "Advertências", "Assinaturas gov.br", "Portal do Colaborador",
        "Registrar Ponto", "QR Ponto", "Escala", "Relatórios de Ponto", "Banco de Horas", "Ponto App Móvel",
        "Período Operacional", "Feriados", "Jornada 12x36",
        "Férias", "Calculadora de Rescisão", "Tabelas Legais", "CAGED",
        "Comparativo de Folha",
        "Atestados", "EPI", "CNH", "Cursos NR", "Ordem de Serviço",
        "PGRTR / PCMSO / LTCAT", "Ambiental", "CAT", "PPP",
        "Compliance SST", "Agenda de Exames", "Vencimentos",
        "NR-31 Rural", "Ferramentas Rastreáveis", "Monitoramento de Calor", "DDS", "Transporte Rural",
        "Ocorrências", "WhatsApp",
        "Crachá", "Importar Funcionários", "Arquivo Digital",
        "Dashboard", "Alertas", "Absenteísmo", "Chatbot RH",
        "Pesquisa de Clima",
        "Changelog",
    }),

    "financeiro": frozenset({
        "Pagamentos e Trabalhistas", "Guia do FGTS", "Fechamento de Mês",
        "Folha Mensal", "Assistente de Folha", "Adiantamentos e Vales", "Pensão Alimentícia", "Banco de Horas", "Calculadora de Rescisão",
        "Tabelas Legais", "Férias", "CAGED", "Benefícios VT/VA",
        "Simulador de Reajuste", "Provisões Automáticas",
        "Previsão de Folha", "Relatório Executivo", "Comparativo de Folha",
        "Validação de Cadastro",
        "Contrato PDF", "e-Social XML", "DIRF", "GFIP/SEFIP", "CNAB",
        "RAIS", "AFD / AEJ (671/2021)", "EFD-Reinf", "DCTFWeb", "Cotas Sociais",
        "Dashboard", "Alertas", "Funcionários",
        "Custo por Equipe", "KPIs de RH", "Histórico Salarial",
        "Changelog",
    }),

    "operador": frozenset({
        "Início", "Alertas", "Registrar Ponto", "QR Ponto", "Dashboard",
        "Relatórios de Ponto", "Absenteísmo", "Funcionários", "Escala",
        "Banco de Horas", "Férias", "Atestados", "Ocorrências",
        "Feriados", "Ajuda", "Changelog",
    }),

    "almoxarifado": frozenset({"Estoque de Peças"}),
    "mecanico":     frozenset({"Estoque de Peças"}),
    "insumos":      frozenset({"Insumos Agrícolas", "Lavoura"}),
    "abastecimento": frozenset({"Abastecimento"}),
}


def pode_acessar(aba: str, perfil: str) -> bool:
    """Retorna True se o perfil pode acessar a aba."""
    if aba in _ABAS_PUBLICAS:
        return True
    if perfil in ("admin", "gestor"):
        return True
    return aba in _ABAS_POR_PERFIL.get(perfil, frozenset())


def label_perfil(perfil: str) -> str:
    return PERFIS.get(perfil, perfil)


def perfil_efetivo(nivel_legado: str, perfil_rbac: str | None) -> str:
    """Resolve o perfil efetivo: usa perfil_rbac se definido, senão nivel_legado."""
    if perfil_rbac and perfil_rbac in PERFIS:
        return perfil_rbac
    # nivel "gestor" legado → mantém como gestor (acesso total)
    return nivel_legado if nivel_legado in PERFIS else "operador"


def eh_admin(perfil: str) -> bool:
    """True se o perfil tem nível administrativo (admin ou gestor)."""
    return perfil in ("admin", "gestor")
