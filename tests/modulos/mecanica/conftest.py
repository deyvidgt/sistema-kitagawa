import os
import sys

import pytest
import streamlit as st

import importlib
import pkgutil

# O módulo agora é o pacote modulos.mecanica dentro do sistema RH. Os testes (e os scripts do AppTest)
# continuam escrevendo "import database", "import estoque"...: os nomes antigos viram apelidos do pacote.
# Por isso esta suíte roda num pytest separado do RH (o apelido "utils" esconderia o utils do RH).
PROGRAMA = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if PROGRAMA not in sys.path:
    sys.path.insert(0, PROGRAMA)
import modulos.mecanica as _pacote  # noqa: E402

# Fotos das peças: os testes nunca buscam na internet.
os.environ["KITAGAWA_SEM_BUSCA_IMAGENS"] = "1"

for _info in pkgutil.iter_modules(_pacote.__path__):
    if not _info.ispkg:
        sys.modules[_info.name] = importlib.import_module(f"modulos.mecanica.{_info.name}")


@pytest.fixture
def banco(tmp_path, monkeypatch):
    """Banco SQLite novo (com dados de demonstração) isolado para cada teste."""
    caminho = tmp_path / "teste.db"
    monkeypatch.setenv("KITAGAWA_DB_LOCAL", str(caminho))
    monkeypatch.chdir(tmp_path)
    st.cache_resource.clear()
    import database

    database.inicializar_banco_dados()
    yield database
    st.cache_resource.clear()
