# Testes do módulo. Rode na pasta do RH:  pytest tests/modulos/abastecimento
import sys

import pytest


@pytest.fixture(autouse=True)
def _db_original():
    """O modo demonstração troca funções de db ao ser importado: desfaz depois de cada teste."""
    from modulos.abastecimento import db
    antes = dict(vars(db))
    yield
    for nome, valor in antes.items():
        setattr(db, nome, valor)
    sys.modules.pop("modulos.abastecimento.modo_demo", None)
    import modulos.abastecimento as pacote
    if hasattr(pacote, "modo_demo"):
        delattr(pacote, "modo_demo")  # senão "from . import modo_demo" não reaplica as trocas


class ConsultaFalsa:
    """Imita o encadeamento do cliente do Supabase (.select().eq()...execute())
    sobre uma lista de linhas em memória, devolvendo no máximo 1000 por vez
    como o Supabase de verdade."""

    MAX_LINHAS = 1000

    def __init__(self, banco, tabela):
        self.banco, self.tabela = banco, tabela
        self.linhas = list(banco.setdefault(tabela, []))
        self.inicio, self.fim, self.limite = 0, None, None
        self.ordem = []

    def select(self, *a, **k): return self
    def eq(self, c, v):  self.linhas = [l for l in self.linhas if l.get(c) == v]; return self
    def neq(self, c, v): self.linhas = [l for l in self.linhas if l.get(c) != v]; return self
    def gte(self, c, v): self.linhas = [l for l in self.linhas if str(l.get(c)) >= v]; return self
    def lte(self, c, v): self.linhas = [l for l in self.linhas if str(l.get(c)) <= v]; return self
    def gt(self, c, v):  self.linhas = [l for l in self.linhas if (l.get(c) or 0) > v]; return self

    def ilike(self, c, padrao):
        trecho = padrao.strip("%").lower()
        self.linhas = [l for l in self.linhas if trecho in str(l.get(c, "")).lower()]
        return self

    def order(self, c, desc=False):
        self.ordem.append((c, desc)); return self

    def limit(self, n): self.limite = n; return self
    def range(self, a, b): self.inicio, self.fim = a, b; return self

    def execute(self):
        for c, desc in reversed(self.ordem):
            self.linhas.sort(key=lambda l: l.get(c), reverse=desc)
        fim = self.fim + 1 if self.fim is not None else len(self.linhas)
        if self.limite is not None:
            fim = min(fim, self.inicio + self.limite)
        fim = min(fim, self.inicio + self.MAX_LINHAS)
        return type("Res", (), {"data": self.linhas[self.inicio:fim], "count": None})()


class ClienteFalso:
    def __init__(self):
        self.banco = {}
        self.consultas = 0

    def table(self, nome):
        self.consultas += 1
        return ConsultaFalsa(self.banco, nome)


@pytest.fixture
def cliente(monkeypatch):
    from modulos.abastecimento import db
    c = ClienteFalso()
    monkeypatch.setattr(db, "get_client", lambda: c)
    return c
