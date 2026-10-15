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
    _m._local.__dict__.clear()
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


# ══════════════════════════════════════════════════════════════════════════════
# Estrutura única uploads/<TIPO>/<ANO>/<NOME> - <arquivo> no Drive
# ══════════════════════════════════════════════════════════════════════════════

class _ServicoFalso:
    """files().list/execute mínimos: pastas em uploads/ e arquivos do Drive."""

    def __init__(self, pastas, arquivos):
        self.pastas, self.arquivos = pastas, arquivos  # {id: (nome, pai)}, [dict]

    def files(self):
        return self

    def list(self, q, fields=None, pageSize=None, pageToken=None):
        self._q = q
        return self

    def execute(self, **kw):
        if "mimeType='application/vnd.google-apps.folder'" in self._q:
            pai = self._q.split("'")[1]
            return {"files": [{"id": i, "name": n} for i, (n, p) in self.pastas.items() if p == pai]}
        termo = self._q.split("'")[1]
        return {"files": [f for f in self.arquivos if termo in f["name"]]}


class TestEstruturaUnicaNoDrive:
    SECRETS = {"client_id": "c", "client_secret": "", "refresh_token": "r", "folder_id": "RAIZ"}

    @pytest.fixture
    def drive(self, raiz, monkeypatch):
        import storage_drive as _m
        monkeypatch.setattr(_m, "_obter_secrets", lambda: self.SECRETS)
        monkeypatch.setattr(_m, "_modo_drive", lambda: True)
        return _m

    def test_upload_vai_para_tipo_ano_com_nome(self, drive, monkeypatch):
        from datetime import date
        enviados = []
        monkeypatch.setattr(drive, "_salvar_drive", lambda rel, dados: enviados.append(rel) or True)
        assert drive.upload_documento_funcionario("ANA SILVA", "ASO Admissional", "aso.pdf", b"x")
        assert enviados == [f"uploads/ANA SILVA/ASO/{date.today().year}/ANA SILVA - aso.pdf"]

    def test_link_do_funcionario_e_a_busca_pelo_nome(self, drive):
        url = drive.url_pasta_funcionario_drive("ANA SILVA")
        assert url.startswith("https://drive.google.com/drive/search?q=")
        assert "ANA%20SILVA%20-%20" in url

    def test_lista_arquivos_do_funcionario_so_dentro_de_uploads(self, drive, monkeypatch):
        pastas = {"UP": ("uploads", "RAIZ"), "ASO": ("ASO", "UP"), "A25": ("2025", "ASO"),
                  "CNH": ("CNH", "UP"), "C26": ("2026", "CNH")}
        arquivos = [
            {"id": "1", "name": "ANA SILVA - aso.pdf", "parents": ["A25"], "size": "2048",
             "modifiedTime": "2025-03-01T12:00:00Z"},
            {"id": "2", "name": "ANA SILVA - cnh.pdf", "parents": ["C26"], "size": "1024",
             "modifiedTime": "2026-01-01T12:00:00Z"},
            {"id": "3", "name": "ANA SILVANA - outro.pdf", "parents": ["C26"], "size": "1",
             "modifiedTime": "2026-01-01T12:00:00Z"},                    # outra pessoa
            {"id": "4", "name": "ANA SILVA - fora.pdf", "parents": ["OUTRA"], "size": "1",
             "modifiedTime": "2026-01-01T12:00:00Z"},                    # fora de uploads/
        ]
        monkeypatch.setattr(drive, "_get_service", lambda: _ServicoFalso(pastas, arquivos))
        monkeypatch.setattr(drive, "_navegar_pastas", lambda s, partes, root: "UP")
        itens = drive.listar_documentos_funcionario("ANA SILVA - ")
        assert sorted(i["caminho_logico"] for i in itens) == [
            "uploads/ASO/2025/ANA SILVA - aso.pdf", "uploads/CNH/2026/ANA SILVA - cnh.pdf"]
        aso = next(i for i in itens if i["pasta"] == "ASO")
        assert (aso["ano"], aso["caminho"], aso["tamanho_kb"]) == ("2025", None, 2.0)


class _ServicoPasta:
    """files().list devolvendo os filhos de uma pasta: {pai_id: [arquivos]}."""

    def __init__(self, filhos):
        self.filhos, self.chamadas = filhos, 0

    def files(self):
        return self

    def list(self, q, fields=None, pageSize=None, pageToken=None):
        self._pai = q.split("'")[1]
        return self

    def execute(self, **kw):
        self.chamadas += 1
        return {"files": self.filhos.get(self._pai, [])}


class TestListarDocumentosPasta:
    SECRETS = {"client_id": "c", "client_secret": "", "refresh_token": "r", "folder_id": "RAIZ"}
    PASTA = "application/vnd.google-apps.folder"

    @pytest.fixture
    def drive(self, raiz, monkeypatch):
        import storage_drive as _m
        monkeypatch.setattr(_m, "_obter_secrets", lambda: self.SECRETS)
        monkeypatch.setattr(_m, "_modo_drive", lambda: True)
        monkeypatch.setattr(_m, "_navegar_pastas", lambda s, partes, root: "AMB")
        _m._lista_cache.clear()
        return _m

    def _servico(self):
        return _ServicoPasta({
            "AMB": [{"id": "K", "name": "KIT", "mimeType": self.PASTA},
                    {"id": "1", "name": "solto.pdf", "mimeType": "application/pdf", "size": "1024",
                     "modifiedTime": "2026-01-02T10:00:00Z"}],
            "K": [{"id": "A", "name": "2026", "mimeType": self.PASTA}],
            "A": [{"id": "2", "name": "20260105_Kit_foto.jpg", "mimeType": "image/jpeg",
                   "size": "2048", "modifiedTime": "2026-01-05T10:00:00Z"}],
        })

    def test_sem_drive_lista_vazio(self, raiz):
        import storage_drive as _m
        assert _m.listar_documentos_pasta("uploads/ASO") == []

    def test_desce_nas_subpastas_e_monta_o_caminho(self, drive, monkeypatch):
        monkeypatch.setattr(drive, "_get_service", self._servico)
        itens = drive.listar_documentos_pasta("uploads/AMBIENTAL")
        assert sorted(i["caminho_logico"] for i in itens) == [
            "uploads/AMBIENTAL/KIT/2026/20260105_Kit_foto.jpg", "uploads/AMBIENTAL/solto.pdf"]
        foto = next(i for i in itens if i["extensao"] == ".jpg")
        assert (foto["pasta"], foto["ano"], foto["caminho"], foto["tamanho_kb"]) == ("AMBIENTAL", "2026", None, 2.0)

    def test_guarda_a_lista_por_2_minutos(self, drive, monkeypatch):
        servico = self._servico()
        monkeypatch.setattr(drive, "_get_service", lambda: servico)
        drive.listar_documentos_pasta("uploads/AMBIENTAL")
        idas = servico.chamadas
        drive.listar_documentos_pasta("uploads/AMBIENTAL")
        assert servico.chamadas == idas                      # veio do cache
        drive._lista_cache["uploads/AMBIENTAL"] = (0.0, [])  # simula 2 min depois
        drive.listar_documentos_pasta("uploads/AMBIENTAL")
        assert servico.chamadas == 2 * idas


def test_cada_thread_tem_o_seu_servico_drive(raiz, monkeypatch):
    """httplib2 não é thread-safe: sessões e backup não podem dividir a conexão."""
    import threading
    import storage_drive as _m
    import googleapiclient.discovery as disc
    criados = []
    monkeypatch.setattr(_m, "_obter_creds", lambda: object())
    monkeypatch.setattr("google_auth_httplib2.AuthorizedHttp", lambda creds, http: http)
    monkeypatch.setattr(disc, "build", lambda *a, http=None, **k: criados.append(http) or object())
    principal = _m._get_service()
    assert _m._get_service() is principal                    # mesma thread → reaproveita
    outro = []
    t = threading.Thread(target=lambda: outro.append(_m._get_service()))
    t.start(); t.join()
    assert outro[0] is not principal and len(criados) == 2   # outra thread → outro serviço
    assert criados[0].timeout == _m._HTTP_TIMEOUT and 308 not in criados[0].redirect_codes
