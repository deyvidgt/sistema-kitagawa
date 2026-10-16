# -*- coding: utf-8 -*-
"""
utils/menu_config.py
=====================
Gerencia a ordem customizada do menu lateral — Sistema Kitagawa.

Persiste em  config/menu_ordem.json  (criado automaticamente).
Se o arquivo não existir, retorna a ordem padrão hardcoded.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── Caminho do arquivo de configuração ────────────────────────────────────────
_BASE_DIR   = Path(os.path.dirname(os.path.abspath(__file__))).parent
_CONFIG_DIR = _BASE_DIR / "config"
_MENU_FILE  = _CONFIG_DIR / "menu_ordem.json"

# ── Definição completa de abas: (nome, ícone bootstrap) ───────────────────────
# Ordem padrão — espelha _TODAS_OPCOES em app.py
ABAS_MENU: list[tuple[str, str]] = [
    # ── Fixas topo ────────────────────────────────────────────────────────────
    ("Início",                   "house"),
    # ── Ponto e operacional ───────────────────────────────────────────────────
    ("Alertas",                  "bell"),
    ("Período Operacional",      "calendar2-range"),
    ("Registrar Ponto",          "pencil-square"),
    ("Escala",                   "clipboard"),
    ("Relatórios de Ponto",      "file-earmark-text"),
    # ── Colaboradores ─────────────────────────────────────────────────────────
    ("Funcionários",             "people"),
    ("Ficha do Funcionário",     "person-vcard"),
    ("Uniformes",                "shirt"),
    ("Aprovações",               "check2-square"),
    ("Organograma",              "diagram-3"),
    ("Portal do Colaborador",    "link-45deg"),
    ("Absenteísmo",              "calendar-x"),
    # ── Financeiro ────────────────────────────────────────────────────────────
    ("Pagamentos e Trabalhistas","cash-coin"),
    ("Guia do FGTS",            "bank"),
    ("Fechamento de Mês",        "calendar-check"),
    ("CAGED",                      "file-export"),
    ("Banco de Horas",           "piggy-bank"),
    ("Calculadora de Rescisão",  "calculator"),
    # ── Gestão ────────────────────────────────────────────────────────────────
    ("Dashboard",                "bar-chart"),
    ("Produtividade",            "graph-up-arrow"),
    # ── SST / RH ──────────────────────────────────────────────────────────────
    ("Atestados",                "heart-pulse"),
    ("Ocorrências",              "exclamation-triangle"),
    ("EPI",                      "shield"),
    ("CNH",                      "car-front"),
    ("Ordem de Serviço",         "file-earmark-check"),
    ("Cursos NR",                "mortarboard"),
    ("PGRTR / PCMSO / LTCAT",   "clipboard2-pulse"),
    ("Compliance SST",           "check-circle"),
    ("Vencimentos",              "calendar-x"),
    ("NR-31 Rural",              "leaf"),
    ("Ferramentas Rastreáveis",  "tools"),
    ("Monitoramento de Calor",   "thermometer-half"),
    ("DDS",                      "chat-square-text"),
    ("Transporte Rural",         "bus-front"),
    # ── Operacional / Ambiental ───────────────────────────────────────────────
    ("Ambiental",                "tree"),
    ("Férias",                   "sun"),
    ("Feriados",                 "calendar3"),
    ("WhatsApp",                 "whatsapp"),
    # ── IA ───────────────────────────────────────────────────────────────────
    ("IA Avançada",              "cpu"),
    ("Chatbot RH",               "chat-dots"),
    ("Burnout",                  "fire"),
    # ── Novos módulos ────────────────────────────────────────────────────────
    ("Onboarding",               "person-check"),
    ("Recrutamento",             "person-plus"),
    ("Desligamento",             "door-open"),
    ("Adiantamentos e Vales",    "cash-coin"),
    ("Pensão Alimentícia",       "people"),
    ("Advertências",             "exclamation-circle"),
    ("Afastamentos",             "person-dash"),
    ("Folha Mensal",             "file-earmark-spreadsheet"),
    ("Assistente de Folha",      "magic"),
    ("CAT",                      "file-earmark-medical"),
    ("PPP",                      "file-earmark-person"),
    ("Tabelas Legais",           "table"),
    # ── RH Estratégico ───────────────────────────────────────────────────────
    ("Simulador de Reajuste",    "percent"),
    ("Provisões Automáticas",    "calculator2"),
    ("Cargos e Salários",        "layers"),
    ("Pesquisa de Clima",        "emoji-smile"),
    ("Avaliação 360°",           "star"),
    ("PDI",                      "journal-bookmark"),
    ("9-Box Matrix",             "grid-3x3"),
    ("Gestão de Contratos",      "file-earmark-lock"),
    ("Risco de Turnover",        "person-x"),
    ("Planejamento de Sucessão", "people-fill"),
    ("Jornada 12x36",            "clock-history"),
    ("Agenda de Exames",         "clipboard-heart"),
    # ── Obrigações Legais ─────────────────────────────────────────────────────
    ("Contrato PDF",             "file-earmark-pdf"),
    ("Assinaturas gov.br",       "pen"),
    ("Validação de Cadastro",    "clipboard-check"),
    ("e-Social XML",             "cloud-upload"),
    ("DIRF",                     "file-earmark-ruled"),
    ("GFIP/SEFIP",               "file-earmark-bar-graph"),
    ("CNAB",                     "bank2"),
    ("RAIS",                     "file-earmark-text"),
    ("AFD / AEJ (671/2021)",     "clock-history"),
    ("EFD-Reinf",                "file-earmark-binary"),
    ("DCTFWeb",                  "receipt"),
    ("Cotas Sociais",            "universal-access"),
    # ── Financeiro Estratégico ───────────────────────────────────────────────
    ("Benefícios VT/VA",         "ticket-perforated"),
    ("Relatório Executivo",      "graph-up"),
    ("Previsão de Folha",        "crystal-ball"),
    ("Comparativo de Folha",     "bar-chart-steps"),
    ("Usuários & Permissões",    "shield-lock"),
    # ── Módulos previamente órfãos ────────────────────────────────────────────
    ("QR Ponto",                 "qr-code"),
    ("Ponto App Móvel",          "phone"),
    ("Retenção Proativa",        "heart-arrow"),
    ("Custo por Equipe",         "currency-dollar"),
    ("KPIs de RH",               "speedometer2"),
    ("Crachá",                   "person-badge"),
    ("Importar Funcionários",    "file-earmark-arrow-up"),
    ("Gerenciar Backups",        "floppy"),
    ("Histórico Salarial",       "graph-up-arrow"),
    # ── Estoque (módulos modulos/mecanica, modulos/insumos e modulos/abastecimento) ──────────────────
    ("Estoque de Peças",         "box-seam"),
    ("Insumos Agrícolas",        "droplet"),
    ("Lavoura",                  "cloud-rain"),
    ("Abastecimento",            "fuel-pump"),
    # ── Sistema (fixas final) ─────────────────────────────────────────────────
    ("Saúde do Sistema",         "hospital"),
    ("Changelog",                "clock-history"),
    ("Configurações",            "gear"),
    ("Auditoria",                "shield-check"),
    ("Ajuda",                    "book"),
]

# Nomes fixos que nunca podem ser movidos nem removidos
ABAS_FIXAS = {"Início", "Configurações", "Ajuda"}

# Abas que sempre ficam no final (separadas da ordem principal)
ABAS_SEMPRE_FINAL = {"Configurações", "Auditoria", "Ajuda"}

# ── Categorias do menu agrupado ───────────────────────────────────────────────
# Fonte de verdade para agrupamento — altere aqui para reorganizar sem mexer em código de renderização.

ABAS_CATEGORIAS: dict[str, str] = {
    # Fixos no topo do menu (fora das categorias)
    "Início":                    "_fixo",
    "Alertas":                   "_fixo",  # abaixo do Início, com o contador
    # Funcionários — cadastro e vida funcional
    "Funcionários":              "Funcionários",
    "Ficha do Funcionário":      "Funcionários",
    "Recrutamento":              "Funcionários",
    "Onboarding":                "Funcionários",
    "Desligamento":              "Funcionários",
    "Organograma":               "Funcionários",
    "Contrato PDF":              "Funcionários",
    "Assinaturas gov.br":        "Funcionários",
    "Validação de Cadastro":     "Funcionários",
    "Gestão de Contratos":       "Funcionários",
    "Histórico Salarial":        "Funcionários",
    "Crachá":                    "Funcionários",
    "Importar Funcionários":     "Funcionários",
    # Acompanhamento — o dia a dia com o colaborador
    "Aprovações":                "Acompanhamento",
    "Portal do Colaborador":     "Acompanhamento",
    "WhatsApp":                  "Acompanhamento",
    "Atestados":                 "Acompanhamento",
    "Afastamentos":              "Acompanhamento",
    "Advertências":              "Acompanhamento",
    "Ocorrências":               "Acompanhamento",
    # Ponto & Escala
    "Registrar Ponto":           "Ponto & Escala",
    "Escala":                    "Ponto & Escala",
    "Relatórios de Ponto":       "Ponto & Escala",
    "Banco de Horas":            "Ponto & Escala",
    "Jornada 12x36":             "Ponto & Escala",
    "Feriados":                  "Ponto & Escala",
    "QR Ponto":                  "Ponto & Escala",
    "Ponto App Móvel":           "Ponto & Escala",
    # Folha & Cálculos
    "Fechamento de Mês":         "Folha & Cálculos",
    "Folha Mensal":              "Folha & Cálculos",
    "Assistente de Folha":       "Folha & Cálculos",
    "Pagamentos e Trabalhistas": "Folha & Cálculos",
    "Férias":                    "Folha & Cálculos",
    "Benefícios VT/VA":          "Folha & Cálculos",
    "Adiantamentos e Vales":     "Folha & Cálculos",
    "Pensão Alimentícia":        "Folha & Cálculos",
    "Calculadora de Rescisão":   "Folha & Cálculos",
    "Guia do FGTS":              "Folha & Cálculos",
    "Comparativo de Folha":      "Folha & Cálculos",
    "Provisões Automáticas":     "Folha & Cálculos",
    "Simulador de Reajuste":     "Folha & Cálculos",
    "Tabelas Legais":            "Folha & Cálculos",
    # Saúde Ocupacional
    "Agenda de Exames":          "Saúde Ocupacional",
    "PGRTR / PCMSO / LTCAT":     "Saúde Ocupacional",
    "CAT":                       "Saúde Ocupacional",
    "PPP":                       "Saúde Ocupacional",
    "Compliance SST":            "Saúde Ocupacional",
    "Vencimentos":               "Saúde Ocupacional",
    # Segurança do Trabalho
    "EPI":                       "Segurança do Trabalho",
    "Uniformes":                 "Segurança do Trabalho",
    "Cursos NR":                 "Segurança do Trabalho",
    "Ordem de Serviço":          "Segurança do Trabalho",
    "DDS":                       "Segurança do Trabalho",
    "NR-31 Rural":               "Segurança do Trabalho",
    "Ferramentas Rastreáveis":   "Segurança do Trabalho",
    "Monitoramento de Calor":    "Segurança do Trabalho",
    "Transporte Rural":          "Segurança do Trabalho",
    "CNH":                       "Segurança do Trabalho",
    "Ambiental":                 "Segurança do Trabalho",
    # RH Estratégico — desenvolvimento de pessoas
    "Cargos e Salários":         "RH Estratégico",
    "Avaliação 360°":            "RH Estratégico",
    "PDI":                       "RH Estratégico",
    "9-Box Matrix":              "RH Estratégico",
    "Planejamento de Sucessão":  "RH Estratégico",
    "Pesquisa de Clima":         "RH Estratégico",
    "Retenção Proativa":         "RH Estratégico",
    "Risco de Turnover":         "RH Estratégico",
    # Relatórios & Análises
    "Dashboard":                 "Relatórios & Análises",
    "KPIs de RH":                "Relatórios & Análises",
    "Relatório Executivo":       "Relatórios & Análises",
    "Absenteísmo":               "Relatórios & Análises",
    "Produtividade":             "Relatórios & Análises",
    "Custo por Equipe":          "Relatórios & Análises",
    "Previsão de Folha":         "Relatórios & Análises",
    # Inteligência Artificial
    "IA Avançada":               "Inteligência Artificial",
    "Chatbot RH":                "Inteligência Artificial",
    "Burnout":                   "Inteligência Artificial",
    # Obrigações Legais — mensais, anuais, Portaria 671 (ponto) e banco
    "e-Social XML":              "Obrigações Legais",
    "DCTFWeb":                   "Obrigações Legais",
    "EFD-Reinf":                 "Obrigações Legais",
    "GFIP/SEFIP":                "Obrigações Legais",
    "CAGED":                     "Obrigações Legais",
    "DIRF":                      "Obrigações Legais",
    "RAIS":                      "Obrigações Legais",
    "Cotas Sociais":             "Obrigações Legais",
    "AFD / AEJ (671/2021)":      "Obrigações Legais",
    "CNAB":                      "Obrigações Legais",
    # Estoque (módulos modulos/mecanica, modulos/insumos e modulos/abastecimento)
    "Estoque de Peças":          "Estoque",
    "Insumos Agrícolas":         "Estoque",
    "Lavoura":                   "Estoque",
    "Abastecimento":             "Estoque",
    # Sistema
    "Usuários & Permissões":     "Sistema",
    "Saúde do Sistema":          "Sistema",
    "Changelog":                 "Sistema",
    "Gerenciar Backups":         "Sistema",
    "Período Operacional":       "Sistema",
    "Configurações":             "Sistema",
    "Auditoria":                 "Sistema",
    "Ajuda":                     "Sistema",
}

# Telas que viraram aba de outra ou mudaram de nome: o nome antigo (favoritos, links, ordem salva) abre a nova
ABAS_JUNTADAS: dict[str, str] = {
    "Heatmap Absenteísmo": "Absenteísmo",  # aba 🔥 Mapa de calor
    "CNAB Retorno":        "CNAB",         # aba 📥 Retorno
    "CNAB 240":            "CNAB",         # renomeada (remessa + retorno)
    "AFD Ponto (671/2021)":   "AFD / AEJ (671/2021)",  # aba 🕓 AFD
    "AEJ Jornada (671/2021)": "AFD / AEJ (671/2021)",  # aba 🗓️ AEJ
}

# Itens de uso raro: sempre no fim da categoria, mesmo com uma ordem salva no banco
ABAS_FIM_DA_CATEGORIA: tuple[str, ...] = ("Importar Funcionários", "Ponto App Móvel", "Tabelas Legais")

# Ordem de exibição das categorias e seus ícones (emoji — usado fora do menu lateral)
CATEGORIAS_MENU: list[tuple[str, str]] = [
    ("Funcionários",            "🧑‍💼"),
    ("Acompanhamento",          "💬"),
    ("Ponto & Escala",          "⏱️"),
    ("Folha & Cálculos",        "💰"),
    ("Saúde Ocupacional",       "🩺"),
    ("Segurança do Trabalho",   "🦺"),
    ("RH Estratégico",          "🚀"),
    ("Relatórios & Análises",   "📊"),
    ("Inteligência Artificial", "🤖"),
    ("Obrigações Legais",       "⚖️"),
    ("Estoque",                 "📦"),
    ("Sistema",                 "⚙️"),
]

# Menu lateral: ícones Material (traço fino, cor do tema) de cada categoria
ICONES_CATEGORIA: dict[str, str] = {
    "Funcionários":            ":material/group:",
    "Acompanhamento":          ":material/forum:",
    "Ponto & Escala":          ":material/schedule:",
    "Folha & Cálculos":        ":material/payments:",
    "Saúde Ocupacional":       ":material/medical_services:",
    "Segurança do Trabalho":   ":material/health_and_safety:",
    "RH Estratégico":          ":material/insights:",
    "Relatórios & Análises":   ":material/analytics:",
    "Inteligência Artificial": ":material/smart_toy:",
    "Obrigações Legais":       ":material/gavel:",
    "Estoque":                 ":material/inventory_2:",
    "Sistema":                 ":material/settings:",
    "Outros":                  ":material/more_horiz:",
}

# Menu lateral: seções que agrupam as categorias (na ordem de CATEGORIAS_MENU).
# "Início" e "Alertas" ficam fixos no topo da primeira seção.
SECOES_MENU: list[tuple[str, list[str]]] = [
    ("Pessoas & RH",        ["Funcionários", "Acompanhamento", "Ponto & Escala", "Folha & Cálculos",
                             "Saúde Ocupacional", "Segurança do Trabalho"]),
    ("Gestão & Estratégia", ["RH Estratégico", "Relatórios & Análises", "Inteligência Artificial",
                             "Obrigações Legais"]),
    ("Operacional",         ["Estoque"]),
    ("Configurações",       ["Sistema", "Outros"]),
]


def categoria_de(nome: str) -> str:
    """Retorna a categoria de um item de menu, ou 'Outros' se desconhecido."""
    return ABAS_CATEGORIAS.get(nome, "Outros")


def construir_menu_agrupado(
    ordem: list[str],
    pode_acessar_fn=None,
) -> list[tuple[str, str, list[str]]]:
    """Retorna [(categoria, icone_emoji, [nomes_itens])] na ordem de CATEGORIAS_MENU.

    Exclui "Início" (fixo) e itens sem acesso. Itens de categoria desconhecida
    ficam em "Outros" no final, se houver.
    """
    pode = pode_acessar_fn or (lambda _: True)
    nomes_validos = {nome for nome, _ in ABAS_MENU}

    grupos: dict[str, list[str]] = {cat: [] for cat, _ in CATEGORIAS_MENU}
    outros: list[str] = []

    for nome in ordem:
        if nome == "Início" or nome not in nomes_validos:
            continue
        if not pode(nome):
            continue
        cat = ABAS_CATEGORIAS.get(nome, "Outros")
        if cat == "_fixo":
            continue
        if cat in grupos:
            grupos[cat].append(nome)
        else:
            outros.append(nome)

    for itens in grupos.values():
        itens.sort(key=lambda n: n in ABAS_FIM_DA_CATEGORIA)  # sort estável: o resto mantém a ordem

    result: list[tuple[str, str, list[str]]] = []
    for cat, icone in CATEGORIAS_MENU:
        if grupos[cat]:
            result.append((cat, icone, grupos[cat]))
    if outros:
        result.append(("Outros", "📁", outros))
    return result


def _ordem_padrao() -> list[str]:
    return [nome for nome, _ in ABAS_MENU]


def _icone_de(nome: str) -> str:
    for n, ico in ABAS_MENU:
        if n == nome:
            return ico
    return "circle"


def _normalizar_ordem(ordem_bruta: list[str]) -> list[str]:
    """
    Garante estrutura canônica da ordem:
      1. "Início" sempre primeiro.
      2. Abas móveis no meio (ordem preservada).
      3. ABAS_SEMPRE_FINAL sempre no final (na sequência de ABAS_MENU).
    Novas abas ausentes são inseridas antes das fixas-final, nunca depois.
    """
    nomes_validos = {nome for nome, _ in ABAS_MENU}
    # Nome antigo (tela juntada ou renomeada) assume o lugar dele na ordem salva
    ordem_bruta   = [ABAS_JUNTADAS.get(n, n) for n in ordem_bruta]
    presentes     = {n for n in ordem_bruta if n in nomes_validos}

    # Início
    inicio = ["Início"] if "Início" in presentes else []

    # Móveis: tudo que não é Início nem ABAS_SEMPRE_FINAL, mantendo a ordem salva.
    # Deduplicação explícita: uma aba pode aparecer várias vezes no input
    # (ordem salva corrompida, ou teste com duplicatas); a saída deve conter
    # cada aba no máximo uma vez — preservando a primeira ocorrência.
    _vistos: set = set()
    moveis = []
    for _n in ordem_bruta:
        if _n in nomes_validos and _n != "Início" and _n not in ABAS_SEMPRE_FINAL:
            if _n not in _vistos:
                moveis.append(_n)
                _vistos.add(_n)

    # Fixas-final: tudo que é ABAS_SEMPRE_FINAL, na ordem de ABAS_MENU
    finais = [nome for nome, _ in ABAS_MENU if nome in ABAS_SEMPRE_FINAL and nome in presentes]

    # Novas abas ainda não presentes na ordem salva
    novas_moveis = [
        n for n, _ in ABAS_MENU
        if n not in presentes and n != "Início" and n not in ABAS_SEMPRE_FINAL
    ]
    novas_finais = [
        n for n, _ in ABAS_MENU
        if n not in presentes and n in ABAS_SEMPRE_FINAL
    ]

    # Aba nova entra logo depois da vizinha anterior do menu padrão (ex.: Lavoura depois de
    # Insumos Agrícolas), não no fim de quem personalizou a ordem.
    padrao = [n for n, _ in ABAS_MENU]
    for nova in novas_moveis:
        anteriores = [n for n in reversed(padrao[:padrao.index(nova)]) if n in moveis]
        moveis.insert(moveis.index(anteriores[0]) + 1 if anteriores else len(moveis), nova)

    return inicio + moveis + finais + novas_finais


def _cfg_get(chave: str):
    """Ajuste salvo no banco (None se não houver). No Streamlit Cloud os arquivos
    de config/ voltam ao original a cada reinício — o banco não."""
    try:
        try:
            from utils.db_config import get_json_config
        except ImportError:
            from db_config import get_json_config
        return get_json_config(chave)
    except Exception as e:
        logger.debug("menu_config: banco indisponível — %s", e)
        return None


def _cfg_set(chave: str, valor) -> bool:
    try:
        try:
            from utils.db_config import set_json_config
        except ImportError:
            from db_config import set_json_config
        return set_json_config(chave, valor)
    except Exception as e:
        logger.debug("menu_config: banco indisponível — %s", e)
        return False


def carregar_ordem_menu() -> list[str]:
    """
    Retorna a ordem salva do menu (banco; senão config/menu_ordem.json), normalizada.
    Se não houver ordem salva, retorna a ordem padrão.
    Novas abas são inseridas ANTES dos itens fixos-final (nunca depois).
    """
    salva = _cfg_get("menu_ordem")
    if isinstance(salva, list) and salva:
        return _normalizar_ordem(salva)
    try:
        if _MENU_FILE.exists():
            with open(_MENU_FILE, encoding="utf-8") as f:
                dados = json.load(f)
            ordem_salva: list[str] = dados.get("ordem", [])
            return _normalizar_ordem(ordem_salva)
    except Exception as e:
        logger.warning("menu_config: falha ao carregar ordem — %s", e)

    return _ordem_padrao()


def salvar_ordem_menu(ordem: list[str]) -> bool:
    """
    Persiste a ordem do menu em JSON, normalizando antes de salvar
    para garantir que ABAS_SEMPRE_FINAL fiquem sempre no final.
    Retorna True em caso de sucesso.
    """
    normalizada = _normalizar_ordem(ordem)
    ok_banco = _cfg_set("menu_ordem", normalizada)
    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(_MENU_FILE, "w", encoding="utf-8") as f:
            json.dump({"ordem": normalizada}, f, ensure_ascii=False, indent=2)
        logger.info("menu_config: ordem do menu salva (%d abas).", len(normalizada))
        return True
    except Exception as e:
        if not ok_banco:
            logger.error("menu_config: falha ao salvar ordem — %s", e)
        return ok_banco


def resetar_ordem_menu() -> bool:
    """Apaga a ordem salva (banco e arquivo), voltando à ordem padrão."""
    _cfg_set("menu_ordem", None)
    try:
        if _MENU_FILE.exists():
            _MENU_FILE.unlink()
        return True
    except Exception as e:
        logger.error("menu_config: falha ao resetar — %s", e)
        return False


def carregar_favoritos(username: str = "default") -> list[str]:
    """Retorna lista de abas favoritadas pelo usuário (máx 5)."""
    salvos = _cfg_get(f"favoritos_{username}")
    if not isinstance(salvos, list):
        salvos = []
        fav_file = _CONFIG_DIR / f"favoritos_{username}.json"
        try:
            if fav_file.exists():
                with open(fav_file, encoding="utf-8") as f:
                    salvos = json.load(f).get("favoritos", [])
        except Exception as e:
            logger.warning("menu_config: falha ao carregar favoritos — %s", e)
    # Favorito de tela que virou aba de outra aparece com o nome novo (sem repetir)
    favs: list[str] = []
    for nome in salvos:
        nome = ABAS_JUNTADAS.get(nome, nome)
        if nome not in favs:
            favs.append(nome)
    return favs


def salvar_favoritos(favoritos: list[str], username: str = "default") -> bool:
    """Persiste a lista de favoritos do usuário (máx 5)."""
    ok_banco = _cfg_set(f"favoritos_{username}", favoritos[:5])
    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        fav_file = _CONFIG_DIR / f"favoritos_{username}.json"
        with open(fav_file, "w", encoding="utf-8") as f:
            json.dump({"favoritos": favoritos[:5]}, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        if not ok_banco:
            logger.error("menu_config: falha ao salvar favoritos — %s", e)
        return ok_banco


def alternar_favorito(nome: str, username: str = "default") -> tuple[bool, list[str]]:
    """Adiciona ou remove uma aba dos favoritos.

    Returns:
        (eh_favorito_agora, lista_atual)
    Limite de 5 favoritos — retorna (False, lista) sem modificar se já no limite.
    """
    favs = carregar_favoritos(username)
    if nome in favs:
        favs.remove(nome)
        salvar_favoritos(favs, username)
        return False, favs
    if len(favs) >= 5:
        return False, favs
    favs.append(nome)
    salvar_favoritos(favs, username)
    return True, favs


def construir_opcoes_e_icones(
    ordem: list[str],
    pode_acessar_fn=None,
) -> tuple[list[str], list[str]]:
    """
    A partir da ordem salva, monta as listas _OPCOES e _ICONS prontas
    para o option_menu, inserindo separadores entre grupos e filtrando
    abas sem acesso.

    Grupos (separadores automáticos entre blocos temáticos):
      Ponto         : Registrar Ponto, QR Ponto
      Pessoas       : Funcionários, Escala, Férias, Feriados, Atestados, EPI
      Análise       : Dashboard, Alertas, Relatórios de Ponto, Produtividade
      Financeiro    : Pagamentos e Trabalhistas, Fechamento de Mês, Banco de Horas
      Operacional   : Ocorrências, Período Operacional, WhatsApp
      Sistema       : Configurações, Auditoria, Ajuda
    """
    _GRUPOS: dict[str, str] = {
        # ── Ponto & Escala ────────────────────────────────────────────────
        "Registrar Ponto":          "ponto",
        "Escala":                   "ponto",
        "Relatórios de Ponto":      "ponto",
        "Período Operacional":      "ponto",
        "Feriados":                 "ponto",
        # ── Funcionários ─────────────────────────────────────────────────
        "Funcionários":             "pessoas",
        "Ficha do Funcionário":     "pessoas",
        "Uniformes":                "pessoas",
        "Aprovações":               "pessoas",
        "Organograma":              "pessoas",
        "Onboarding":               "pessoas",
        "Recrutamento":             "pessoas",
        "Desligamento":             "pessoas",
        # ── Folha & Cálculos ─────────────────────────────────────────────
        "Pagamentos e Trabalhistas": "financeiro",
        "Guia do FGTS":             "financeiro",
        "Fechamento de Mês":        "financeiro",
        "Folha Mensal":             "financeiro",
        "Assistente de Folha":      "financeiro",
        "Banco de Horas":           "financeiro",
        "Calculadora de Rescisão":  "financeiro",
        "Adiantamentos e Vales":    "financeiro",
        "Pensão Alimentícia":       "financeiro",
        "Tabelas Legais":           "financeiro",
        "Férias":                   "financeiro",
        "CAGED":                    "financeiro",
        # ── Gestão ───────────────────────────────────────────────────────
        "Atestados":                "gestao",
        "Ocorrências":              "gestao",
        "WhatsApp":                 "gestao",
        "Advertências":             "gestao",
        "Assinaturas gov.br":       "gestao",
        "Afastamentos":             "gestao",
        "Absenteísmo":              "gestao",
        # ── SST / Compliance ─────────────────────────────────────────────
        "CNH":                      "sst",
        "EPI":                      "sst",
        "Cursos NR":                "sst",
        "Ordem de Serviço":         "sst",
        "PGRTR / PCMSO / LTCAT":   "sst",
        "Ambiental":                "sst",
        "CAT":                      "sst",
        "PPP":                      "sst",
        "Compliance SST":           "sst",
        "Vencimentos":              "sst",
        "NR-31 Rural":              "sst",
        "Ferramentas Rastreáveis":  "sst",
        "Monitoramento de Calor":   "sst",
        "DDS":                      "sst",
        "Transporte Rural":         "sst",
        # ── Análise & IA ─────────────────────────────────────────────────
        "Dashboard":                "analise",
        "Alertas":                  "analise",
        "Produtividade":            "analise",
        "IA Avançada":              "analise",
        "Chatbot RH":               "analise",
        "Burnout":                  "analise",
        # ── Sistema ──────────────────────────────────────────────────────
        "Configurações":            "sistema",
        "Auditoria":                "sistema",
        "Ajuda":                    "sistema",
    }

    pode = pode_acessar_fn or (lambda _: True)
    opcoes: list[str] = ["Início"]
    icones: list[str] = [_icone_de("Início")]
    grupo_anterior = "inicio"

    # Filtra "Início" da ordem pois já foi adicionado
    abas_ordenadas = [n for n in ordem if n != "Início"]

    for nome in abas_ordenadas:
        if not pode(nome):
            continue
        grupo_atual = _GRUPOS.get(nome, "outros")
        # Insere separador ao mudar de grupo
        if grupo_atual != grupo_anterior and grupo_anterior != "inicio":
            if opcoes and opcoes[-1] != "---":
                opcoes.append("---")
                icones.append("")
        opcoes.append(nome)
        icones.append(_icone_de(nome))
        grupo_anterior = grupo_atual

    # Remove separador final
    while opcoes and opcoes[-1] == "---":
        opcoes.pop()
        icones.pop()

    return opcoes, icones
