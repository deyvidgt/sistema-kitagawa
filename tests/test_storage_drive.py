# -*- coding: utf-8 -*-
"""
Testes para utils/storage_drive.py — modo local (sem credenciais Drive).

Todos os testes rodam sem Google Drive nem Turso: streamlit é mockado sem
secrets do Drive, garantindo que o fallback de filesystem local seja ativado.
"""
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# ── mock streamlit sem credenciais Drive ─────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    mock = MagicMock()
    mock.secrets.get.return_value = None   # sem GOOGLE_DRIVE_* → modo local
    monkeypatch.setitem(sys.modules, "streamlit", mock)


# ── fixture: raiz local apontando para tmp_path ───────────────────────────────
@pytest.fixture()
def raiz(tmp_path, monkeypatch):
    """Redireciona _raiz_local() para tmp_path e reseta caches de sessão."""
    monkeypatch.syspath_prepend(str(Path(__file__).parent.parent))
    import storage_drive as _m
    monkeypatch.setattr(_m, "_raiz_local", lambda: tmp_path)
    _m._service_cache = None
    _m._pasta_cache.clear()
    return tmp_path


# ══════════════════════════════════════════════════════════════════════════════
# _modo_drive / _obter_secrets
# ══════════════════════════════════════════════════════════════════════════════

class TestModo:
    def test_sem_secrets_modo_local(self, raiz):
        import storage_drive as _m
        assert _m._modo_drive() is False

    def test_sem_secrets_nenhum(self, raiz):
        import storage_drive as _m
        assert _m._obter_secrets() is None


# ══════════════════════════════════════════════════════════════════════════════
# salvar
# ══════════════════════════════════════════════════════════════════════════════

class TestSalvar:
    def test_salva_bytes(self, raiz):
        import storage_drive as _m
        ok = _m.salvar("uploads/ASO/joao.pdf", b"conteudo")
        assert ok is True
        assert (raiz / "uploads" / "ASO" / "joao.pdf").read_bytes() == b"conteudo"

    def test_cria_hierarquia_de_diretorios(self, raiz):
        import storage_drive as _m
        ok = _m.salvar("uploads/n1/n2/n3/arq.txt", b"x")
        assert ok is True
        assert (raiz / "uploads" / "n1" / "n2" / "n3" / "arq.txt").exists()

    def test_sobrescreve_conteudo(self, raiz):
        import storage_drive as _m
        _m.salvar("exports/relat.pdf", b"v1")
        _m.salvar("exports/relat.pdf", b"v2")
        assert (raiz / "exports" / "relat.pdf").read_bytes() == b"v2"

    def test_retorna_false_em_write_error(self, raiz, monkeypatch):
        import storage_drive as _m
        # simula falha de escrita independente de OS
        def _write_erro(*_a, **_kw):
            raise OSError("disco cheio")
        monkeypatch.setattr("pathlib.Path.write_bytes", _write_erro)
        ok = _m.salvar("uploads/arq.pdf", b"x")
        assert ok is False


# ══════════════════════════════════════════════════════════════════════════════
# ler
# ══════════════════════════════════════════════════════════════════════════════

class TestLer:
    def test_le_arquivo_existente(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/doc.pdf", b"dados123")
        resultado = _m.ler("uploads/doc.pdf")
        assert resultado == b"dados123"

    def test_retorna_none_se_ausente(self, raiz):
        import storage_drive as _m
        assert _m.ler("uploads/fantasma.pdf") is None

    def test_roundtrip_binario(self, raiz):
        import storage_drive as _m
        dados = bytes(range(256)) * 10
        _m.salvar("exports/binario.bin", dados)
        assert _m.ler("exports/binario.bin") == dados


# ══════════════════════════════════════════════════════════════════════════════
# listar
# ══════════════════════════════════════════════════════════════════════════════

class TestListar:
    def test_lista_vazio(self, raiz):
        import storage_drive as _m
        assert _m.listar("uploads") == []

    def test_lista_arquivos_salvos(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/ASO/a.pdf", b"a")
        _m.salvar("uploads/ASO/b.pdf", b"b")
        resultado = _m.listar("uploads")
        nomes = {r["nome"] for r in resultado}
        assert {"a.pdf", "b.pdf"}.issubset(nomes)

    def test_campos_obrigatorios(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/doc.pdf", b"abc")
        r = _m.listar("uploads")[0]
        assert r["nome"] == "doc.pdf"
        assert r["fonte"] == "local"
        assert "caminho_logico" in r
        assert r["tamanho"] == 3

    def test_sem_prefixo_lista_tudo(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/a.pdf", b"1")
        _m.salvar("exports/b.pdf", b"2")
        nomes = {r["nome"] for r in _m.listar()}
        assert "a.pdf" in nomes and "b.pdf" in nomes

    def test_nao_lista_arquivos_ocultos(self, raiz):
        import storage_drive as _m
        (raiz / "uploads").mkdir(parents=True, exist_ok=True)
        (raiz / "uploads" / ".gitkeep").write_bytes(b"")
        _m.salvar("uploads/visivel.pdf", b"v")
        resultado = _m.listar("uploads")
        nomes = {r["nome"] for r in resultado}
        assert ".gitkeep" not in nomes
        assert "visivel.pdf" in nomes

    def test_caminho_logico_usa_barra(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/sub/arq.pdf", b"x")
        r = _m.listar("uploads")[0]
        assert "\\" not in r["caminho_logico"]


# ══════════════════════════════════════════════════════════════════════════════
# existe
# ══════════════════════════════════════════════════════════════════════════════

class TestExiste:
    def test_existe_true(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/existe.pdf", b"x")
        assert _m.existe("uploads/existe.pdf") is True

    def test_existe_false(self, raiz):
        import storage_drive as _m
        assert _m.existe("uploads/nao_existe.pdf") is False

    def test_pasta_nao_e_arquivo(self, raiz):
        import storage_drive as _m
        (raiz / "uploads").mkdir(parents=True, exist_ok=True)
        assert _m.existe("uploads") is False


# ══════════════════════════════════════════════════════════════════════════════
# remover
# ══════════════════════════════════════════════════════════════════════════════

class TestRemover:
    def test_remove_arquivo_existente(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/del.pdf", b"d")
        ok = _m.remover("uploads/del.pdf")
        assert ok is True
        assert _m.existe("uploads/del.pdf") is False

    def test_remover_inexistente_retorna_true(self, raiz):
        import storage_drive as _m
        assert _m.remover("uploads/fantasma.pdf") is True

    def test_nao_remove_outros_arquivos(self, raiz):
        import storage_drive as _m
        _m.salvar("uploads/a.pdf", b"a")
        _m.salvar("uploads/b.pdf", b"b")
        _m.remover("uploads/a.pdf")
        assert _m.existe("uploads/b.pdf") is True


# ══════════════════════════════════════════════════════════════════════════════
# sync_se_disponivel
# ══════════════════════════════════════════════════════════════════════════════

class TestSyncSeDisponivel:
    def test_sem_drive_nao_faz_nada(self, raiz):
        import storage_drive as _m
        caminho = raiz / "uploads" / "x.pdf"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(b"x")
        # não deve lançar exceção e não deve criar arquivos extras
        _m.sync_se_disponivel(caminho, b"x", raiz)

    def test_aceita_raiz_none(self, raiz):
        import storage_drive as _m
        caminho = raiz / "uploads" / "y.pdf"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(b"y")
        _m.sync_se_disponivel(caminho, b"y")   # raiz=None → usa _raiz_local()


# ══════════════════════════════════════════════════════════════════════════════
# _parsear_caminho
# ══════════════════════════════════════════════════════════════════════════════

class TestParsearCaminho:
    def test_um_nivel(self):
        from storage_drive import _parsear_caminho
        pastas, nome = _parsear_caminho("uploads/arq.pdf")
        assert pastas == ["uploads"] and nome == "arq.pdf"

    def test_dois_niveis(self):
        from storage_drive import _parsear_caminho
        pastas, nome = _parsear_caminho("exports/funcionarios/Joao/doc.pdf")
        assert pastas == ["exports", "funcionarios", "Joao"] and nome == "doc.pdf"

    def test_barras_invertidas(self):
        from storage_drive import _parsear_caminho
        pastas, nome = _parsear_caminho("exports\\folha\\jan.pdf")
        assert nome == "jan.pdf" and "exports" in pastas


# ══════════════════════════════════════════════════════════════════════════════
# url_pasta — links "Abrir no Drive" saem da pasta configurada (GDRIVE_FOLDER_ID)
# ══════════════════════════════════════════════════════════════════════════════

class TestUrlPasta:
    SECRETS = {"client_id": "c", "client_secret": "", "refresh_token": "r", "folder_id": "RAIZ_NOVA"}

    def test_sem_drive_nao_ha_link(self, raiz):
        import storage_drive as _m
        assert _m.url_pasta("uploads/AMBIENTAL") is None

    def test_raiz_e_subpasta_dentro_da_pasta_configurada(self, raiz, monkeypatch):
        import storage_drive as _m
        monkeypatch.setattr(_m, "_obter_secrets", lambda: self.SECRETS)
        monkeypatch.setattr(_m, "_get_service", lambda: object())
        caminhos = []

        def _navegar(service, partes, root_id):
            caminhos.append((partes, root_id))
            return "ID_" + "_".join(partes)
        monkeypatch.setattr(_m, "_navegar_pastas", _navegar)

        assert _m.url_pasta("") == "https://drive.google.com/drive/folders/RAIZ_NOVA"
        assert _m.url_pasta_local(raiz / "uploads" / "AMBIENTAL") == \
            "https://drive.google.com/drive/folders/ID_uploads_AMBIENTAL"
        assert caminhos == [(["uploads", "AMBIENTAL"], "RAIZ_NOVA")]

    def test_nenhum_link_fixo_de_pasta_no_codigo(self):
        """Todo 'Abrir no Drive' tem que nascer de GDRIVE_FOLDER_ID: trocar a pasta
        nos Secrets precisa bastar."""
        import re
        raiz_proj = Path(__file__).parent.parent
        fixos = [f"{p.relative_to(raiz_proj)}"
                 for pasta in ("utils", "abas") for p in (raiz_proj / pasta).glob("*.py")
                 if re.search(r"drive\.google\.com/drive/folders/[A-Za-z0-9_-]{20,}",
                              p.read_text(encoding="utf-8"))]
        assert fixos == []
