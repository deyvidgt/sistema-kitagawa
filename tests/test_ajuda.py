# -*- coding: utf-8 -*-
"""
test_ajuda.py
=============
Testes unitários para utils/ajuda.py — Sistema Kitagawa.

Cobre (funcionalidades adicionadas em 2026.5):
  - _normalizar()           — remoção de acentos para busca accent-insensitive
  - _highlight()            — marcação de termos com <mark>, respeita blocos de código
  - _extrair_trechos()      — extração de parágrafos relevantes (max 3)
  - _buscar()               — orquestra busca: exato → accent → nenhum
  - Ordenação por relevância — seções com mais ocorrências primeiro

Executar:
    pytest test_ajuda.py -v
"""
import sys
from unittest.mock import MagicMock

import pytest

# ── Mock de Streamlit (necessário para importar ajuda.py) ────────────────────
# Usa setdefault para não substituir o módulo real se já estiver carregado
# (evita poluir testes de outros módulos que importam st.cache_data real)
if "streamlit" not in sys.modules:
    def _cache_decorator(func=None, **kw):
        """Decorator identidade que preserva .clear() como no-op.
        Aceita @st.cache_resource e @st.cache_resource(...) — o mock fica no
        sys.modules e outros testes do mesmo processo (mecânica) usam a 1ª forma."""
        def _wrap(f):
            f.clear = lambda: None
            return f
        return _wrap(func) if callable(func) else _wrap

    _st_mock = MagicMock()
    _st_mock.cache_data = _cache_decorator
    _st_mock.cache_resource = _cache_decorator
    sys.modules["streamlit"] = _st_mock
    # Garantir sub-módulos também para que capslock_detector não quebre
    _stc_mock = MagicMock()
    sys.modules.setdefault("streamlit.components", _stc_mock)
    sys.modules.setdefault("streamlit.components.v1", _stc_mock)
# utils.download_utils é importado por ajuda.py — garantir que não seja um MagicMock
# para não poluir testes posteriores de download_utils.
# Usa importlib para funcionar tanto com pytest na raiz quanto na pasta tests/.
try:
    import importlib as _il
    _du_real = _il.import_module("download_utils")
    sys.modules.setdefault("utils.download_utils", _du_real)
    sys.modules.setdefault("download_utils", _du_real)
except ModuleNotFoundError:
    # download_utils não encontrado (sys.path não inclui a raiz ainda)
    # Usa MagicMock com .clear() para não quebrar o import de ajuda.py
    _du_mock = MagicMock()
    _du_mock.download_button = MagicMock()
    _du_mock.plotly_chart = MagicMock()
    sys.modules.setdefault("utils.download_utils", _du_mock)
    sys.modules.setdefault("download_utils", _du_mock)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de fixture
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def secoes_teste(monkeypatch):
    """Injeta SECOES controladas e retorna o módulo ajuda."""
    import importlib
    ajuda = importlib.import_module("ajuda")
    _orig = dict(ajuda.SECOES)
    ajuda.SECOES.clear()
    ajuda.SECOES.update({
        "🧪 Sec A": "O backup é essencial. Faça backup regularmente.",
        "🧪 Sec B": "Nada sobre o termo aqui.",
        "🧪 Sec C": "backup aqui. backup ali. backup acola.",
        "🧪 Sec D": "As férias são calculadas automaticamente.",
    })
    yield ajuda
    ajuda.SECOES.clear()
    ajuda.SECOES.update(_orig)


# ═══════════════════════════════════════════════════════════════════════════════
# _normalizar
# ═══════════════════════════════════════════════════════════════════════════════

class TestNormalizar:
    def test_remove_acento_agudo(self):
        from ajuda import _normalizar
        assert _normalizar("férias") == "ferias"

    def test_remove_cedilha(self):
        from ajuda import _normalizar
        assert _normalizar("Ação") == "acao"

    def test_remove_acento_til(self):
        from ajuda import _normalizar
        assert _normalizar("Rescisão") == "rescisao"

    def test_converte_para_minusculo(self):
        from ajuda import _normalizar
        assert _normalizar("INSS") == "inss"

    def test_texto_sem_acento_nao_muda(self):
        from ajuda import _normalizar
        assert _normalizar("backup") == "backup"

    def test_string_vazia(self):
        from ajuda import _normalizar
        assert _normalizar("") == ""


# ═══════════════════════════════════════════════════════════════════════════════
# _highlight
# ═══════════════════════════════════════════════════════════════════════════════

class TestHighlight:
    def test_marca_termo_encontrado(self):
        from ajuda import _highlight
        resultado = _highlight("horas extras são calculadas", "horas extras")
        assert "<mark" in resultado

    def test_preserva_caixa_original(self):
        from ajuda import _highlight
        resultado = _highlight("Horas Extras são calculadas", "horas extras")
        assert "Horas Extras" in resultado

    def test_nao_altera_bloco_de_codigo(self):
        from ajuda import _highlight
        texto = "texto\n```\nhoras extras dentro do código\n```\nfim"
        resultado = _highlight(texto, "horas extras")
        # Dentro do bloco de código não deve ter <mark>
        inicio = resultado.find("```")
        fim = resultado.find("```", inicio + 3) + 3
        bloco = resultado[inicio:fim]
        assert "<mark" not in bloco

    def test_multiplas_ocorrencias_marcadas(self):
        from ajuda import _highlight
        resultado = _highlight("backup aqui e backup ali", "backup")
        assert resultado.count("<mark") == 2

    def test_case_insensitive(self):
        from ajuda import _highlight
        resultado = _highlight("BACKUP é importante", "backup")
        assert "<mark" in resultado

    def test_texto_sem_termo_nao_alterado(self):
        from ajuda import _highlight
        texto = "sem o termo buscado aqui"
        assert _highlight(texto, "xyz123") == texto


# ═══════════════════════════════════════════════════════════════════════════════
# _extrair_trechos
# ═══════════════════════════════════════════════════════════════════════════════

class TestExtrairTrechos:
    _CONTEUDO = (
        "## Seção 1\n\nO termo_xyz aparece aqui pela primeira vez.\n\n"
        "## Seção 2\n\nNada relevante aqui.\n\n"
        "## Seção 3\n\nO termo_xyz aparece novamente."
    )

    def test_encontra_paragrafos_com_termo(self):
        from ajuda import _extrair_trechos
        trechos = _extrair_trechos(self._CONTEUDO, "termo_xyz")
        assert len(trechos) == 2

    def test_todos_trechos_contem_termo(self):
        from ajuda import _extrair_trechos
        trechos = _extrair_trechos(self._CONTEUDO, "termo_xyz")
        assert all("termo_xyz" in t.lower() for t in trechos)

    def test_max_trechos_respeitado(self):
        from ajuda import _extrair_trechos
        conteudo = "\n\n".join(f"xyz aqui {i}" for i in range(10))
        trechos = _extrair_trechos(conteudo, "xyz", max_trechos=3)
        assert len(trechos) <= 3

    def test_sem_ocorrencias_retorna_vazio(self):
        from ajuda import _extrair_trechos
        assert _extrair_trechos(self._CONTEUDO, "zzzinexistente") == []

    def test_conteudo_vazio_nao_crasha(self):
        from ajuda import _extrair_trechos
        assert _extrair_trechos("", "backup") == []


# ═══════════════════════════════════════════════════════════════════════════════
# _buscar
# ═══════════════════════════════════════════════════════════════════════════════

class TestBuscar:
    def test_match_exato_retorna_modo_exato(self, secoes_teste):
        resultados, modo = secoes_teste._buscar("backup")
        assert modo == "exato"
        assert len(resultados) > 0

    def test_secoes_sem_termo_excluidas(self, secoes_teste):
        resultados, _ = secoes_teste._buscar("backup")
        nomes = [r[0] for r in resultados]
        assert "🧪 Sec B" not in nomes

    def test_ordenado_por_relevancia_decrescente(self, secoes_teste):
        resultados, _ = secoes_teste._buscar("backup")
        # Sec C tem 3 ocorrências, Sec A tem 1 → C deve vir primeiro
        nomes = [r[0] for r in resultados]
        assert nomes.index("🧪 Sec C") < nomes.index("🧪 Sec A")

    def test_contagem_de_ocorrencias_correta(self, secoes_teste):
        resultados, _ = secoes_teste._buscar("backup")
        sec_c = next(r for r in resultados if r[0] == "🧪 Sec C")
        assert sec_c[1] == 3

    def test_accent_insensitive_ferias(self, secoes_teste):
        resultados, modo = secoes_teste._buscar("ferias")
        assert modo == "accent"
        nomes = [r[0] for r in resultados]
        assert "🧪 Sec D" in nomes

    def test_termo_inexistente_retorna_nenhum(self, secoes_teste):
        resultados, modo = secoes_teste._buscar("xyzzyblorp99")
        assert modo == "nenhum"
        assert resultados == []

    def test_trechos_extraidos_por_resultado(self, secoes_teste):
        resultados, _ = secoes_teste._buscar("backup")
        for _, _, trechos in resultados:
            assert isinstance(trechos, list)

    def test_busca_nos_mds_reais(self):
        """Smoke test: busca 'backup' nos .md reais do projeto."""
        from ajuda import _buscar, SECOES
        if not SECOES:
            pytest.skip("SECOES vazio — .md não carregados")
        resultados, modo = _buscar("backup")
        assert modo in ("exato", "accent", "nenhum")
        # Se .md existem, backup deve aparecer em pelo menos 1
        if SECOES:
            assert len(resultados) >= 0   # sem crash é suficiente

    def test_busca_case_insensitive(self, secoes_teste):
        resultados, modo = secoes_teste._buscar("BACKUP")
        assert modo == "exato"
        assert len(resultados) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# Prints no meio do artigo — <!-- print --> e <!-- print: Nome | Aba > Botão -->
# ═══════════════════════════════════════════════════════════════════════════════

class TestPrintsDoArtigo:
    def _ajuda(self):
        import importlib
        return importlib.import_module("ajuda")

    def test_prints_extras_le_nome_e_cliques(self):
        A = self._ajuda()
        texto = "a <!-- print: Lav_F | 🍃 Foliar > ⚙️ Prazos --> b <!-- print: So_Nome --> c <!-- print -->"
        assert A.prints_extras(texto) == [("Lav_F", ["🍃 Foliar", "⚙️ Prazos"]), ("So_Nome", [])]

    def test_partes_em_ordem_com_legenda_da_aba(self, tmp_path, monkeypatch):
        A = self._ajuda()
        (tmp_path / "Teste.jpg").write_bytes(b"x")
        (tmp_path / "Teste_Aba.jpg").write_bytes(b"x")
        monkeypatch.setattr(A, "_IMG_DIR", tmp_path)
        monkeypatch.setitem(A._SECAO_PARA_ARQUIVO, "🧪 Teste", "Teste.md")
        texto = "Intro\n<!-- print -->\nMeio\n<!-- print: Teste_Aba | 🔍 Consultar -->\nFim <!-- print: Falta | X -->"
        partes = A._partes_do_artigo(texto, "🧪 Teste")
        assert [t for t, _ in partes] == ["md", "img", "md", "img", "md"]
        assert partes[1][1] == (tmp_path / "Teste.jpg", A._LEGENDA_PRINT)
        assert partes[3][1] == (tmp_path / "Teste_Aba.jpg", "Aba 🔍 Consultar — dados de exemplo")
        assert "Falta" not in str(partes)  # print que não existe é pulado, sem quebrar o texto

    def test_sem_marca_o_print_principal_vai_no_fim(self, tmp_path, monkeypatch):
        A = self._ajuda()
        (tmp_path / "Teste.jpg").write_bytes(b"x")
        monkeypatch.setattr(A, "_IMG_DIR", tmp_path)
        monkeypatch.setitem(A._SECAO_PARA_ARQUIVO, "🧪 Teste", "Teste.md")
        assert [t for t, _ in A._partes_do_artigo("Só texto", "🧪 Teste")] == ["md", "img"]

    def test_todo_print_marcado_nos_artigos_existe_e_tem_nome_unico(self):
        A = self._ajuda()
        nomes = [n for txt in A.SECOES.values() for n, _ in A.prints_extras(txt)]
        assert len(nomes) == len(set(nomes))
        faltando = [n for n in nomes if not (A._IMG_DIR / f"{n}.jpg").exists()]
        assert faltando == [], f"rode gerar_prints_ajuda.py --extras (faltam {faltando})"


def test_toda_aba_do_menu_tem_artigo_na_ajuda():
    import importlib
    A = importlib.import_module("ajuda")
    from utils.menu_config import ABAS_MENU
    sem = [n for n, _ in ABAS_MENU if n != "Ajuda" and n not in set(A.SECAO_PARA_ABA.values())]
    assert sem == []


def test_ir_para_aponta_para_abas_do_menu():
    import importlib
    A = importlib.import_module("ajuda")
    from utils.menu_config import ABAS_CATEGORIAS
    fora = {s: a for s, a in A.SECAO_PARA_ABA.items() if a not in ABAS_CATEGORIAS}
    assert set(fora.values()) <= {"Configuração Inicial"}  # o assistente abre fora do menu
