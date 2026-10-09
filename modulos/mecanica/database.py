"""Camada de banco de dados do Sistema Kitagawa (estoque de peças + oficina).

Este arquivo só reúne as partes, para o resto do sistema continuar usando `import database as db`:
- banco_conexao: constantes, conexão (Turso ou SQLite local)
- banco_estrutura: tabelas, migrações e dados de demonstração
- banco_estoque: movimentações (kardex), peças e almoxarifados
- banco_configuracoes: configurações do sistema
- banco_usuarios: usuários, senhas, log de acessos e sessões lembradas
- banco_pedidos: pedidos de compra, fornecedores e oficina
"""
from . import banco_configuracoes
from . import banco_conexao
from . import banco_estoque
from . import banco_estrutura
from . import banco_pedidos
from . import banco_usuarios

# Tudo o que as partes definem fica acessível como db.<nome> (inclusive os auxiliares com "_").
for _parte in (banco_conexao, banco_estrutura, banco_estoque, banco_configuracoes, banco_usuarios, banco_pedidos):
    globals().update({nome: valor for nome, valor in vars(_parte).items() if not nome.startswith("__")})
del _parte
