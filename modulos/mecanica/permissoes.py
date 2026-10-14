"""O que cada perfil de usuário pode abrir e fazer."""
import streamlit as st

# Páginas que cada perfil pode abrir (as chaves são as do app.py). None = todas.
PAGINAS_POR_PERFIL = {
    "admin": None,
    "almoxarife": {
        "inicio", "movimentar", "consultar", "reposicao", "historico", "cadastro", "fornecedores", "pedidos", "relatorios",
        "os", "pneus", "revisoes", "indicadores", "cadastros", "exportar", "minha_conta",
    },
    "mecanico": {"inicio", "movimentar", "consultar", "os", "pneus", "revisoes", "minha_conta"},
    "consulta": {"inicio", "consultar", "historico", "relatorios", "indicadores", "minha_conta"},
}

# Ações dentro das telas
ACOES_POR_PERFIL = {
    "admin": {"editar_pecas", "estornar", "entrada", "saida", "ajuste", "editar_plano"},
    "almoxarife": {"editar_pecas", "estornar", "entrada", "saida", "ajuste", "editar_plano"},
    "mecanico": {"saida", "editar_plano"},
    "consulta": set(),
}

DESCRICAO_PERFIS = {
    "admin": "Acesso total, inclusive usuários e configurações.",
    "almoxarife": "Tudo do estoque e da oficina, menos usuários e configurações.",
    "mecanico": "Consulta peças, registra saídas, O.S., pneus e o plano de revisões.",
    "consulta": "Só visualiza estoque, histórico e relatórios. Não altera nada.",
}


def usuario_atual():
    return st.session_state.get("usuario")


def perfil_atual():
    usuario = usuario_atual()
    return usuario["Perfil"] if usuario else None


def pode_abrir(chave_pagina):
    perfil = perfil_atual()
    if perfil is None:
        return True  # fora do app (testes chamando a tela direto)
    permitidas = PAGINAS_POR_PERFIL.get(perfil, set())
    return permitidas is None or chave_pagina in permitidas


def pode(acao):
    perfil = perfil_atual()
    if perfil is None:
        return True
    return acao in ACOES_POR_PERFIL.get(perfil, set())
