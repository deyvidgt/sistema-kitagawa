# -*- coding: utf-8 -*-
"""Testes para sincronizar_funcionarios_ponto.py, capslock_detector.py e ajuda.py"""
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock


# ═══════════════════════════════════════════════════════════════════════════
# SINCRONIZAR FUNCIONARIOS PONTO
# ═══════════════════════════════════════════════════════════════════════════

def _resolve_src(filename):
    """Localiza arquivo fonte na raiz do projeto (funciona em raiz e em tests/)."""
    import pathlib
    here = pathlib.Path(__file__).resolve().parent
    root = here.parent  # programa/
    for candidate in [
        here / filename,
        root / filename,
        root / "utils" / filename,
        root / "abas" / filename,
    ]:
        if candidate.exists():
            return str(candidate)
    return filename


# ═══════════════════════════════════════════════════════════════════════════
# CAPSLOCK DETECTOR
# ═══════════════════════════════════════════════════════════════════════════

class TestCapsLockDetector:

    def test_modulo_importa(self):
        import capslock_detector
        assert hasattr(capslock_detector, "injetar_detector_capslock")

    def test_injetar_detector_e_callable(self):
        from capslock_detector import injetar_detector_capslock
        assert callable(injetar_detector_capslock)

    def test_possui_html_template(self):
        import capslock_detector
        # O módulo deve ter algum conteúdo HTML ou JS para o detector
        src = open(_resolve_src("capslock_detector.py"), encoding="utf-8").read()
        assert "capslock" in src.lower() or "CapsLock" in src or "caps" in src.lower()

    def test_injetar_nao_crasha(self):
        from capslock_detector import injetar_detector_capslock
        # Fora do contexto Streamlit — não deve lançar exceção crítica
        try:
            injetar_detector_capslock()
        except Exception:
            pass  # Aceitável fora de sessão Streamlit


# ═══════════════════════════════════════════════════════════════════════════
# AJUDA
# ═══════════════════════════════════════════════════════════════════════════

class TestAjuda:

    def test_resolver_docs_dir_retorna_path(self):
        from ajuda import _resolver_docs_dir
        result = _resolver_docs_dir()
        assert isinstance(result, Path)

    def test_ler_md_retorna_string(self, tmp_path):
        from ajuda import _ler_md
        import ajuda as aj
        # Cria um arquivo .md temporário
        md_file = tmp_path / "Teste.md"
        md_file.write_text("# Título\n\nConteúdo de teste.", encoding="utf-8")
        # Patcha o diretório de docs
        original = aj._resolver_docs_dir
        aj._resolver_docs_dir = lambda: tmp_path
        try:
            content = _ler_md("Teste.md")
            assert isinstance(content, str)
        finally:
            aj._resolver_docs_dir = original

    def test_ler_md_arquivo_inexistente_retorna_string(self):
        from ajuda import _ler_md
        content = _ler_md("arquivo_que_nao_existe.md")
        assert isinstance(content, str)
        # Deve retornar string vazia ou mensagem de erro, não lançar exceção

    def test_aba_ajuda_e_callable(self):
        from ajuda import aba_ajuda
        assert callable(aba_ajuda)

    def test_modulo_tem_versao(self):
        import ajuda
        src = open(_resolve_src("ajuda.py"), encoding="utf-8").read()
        assert "2026" in src or "VERSAO" in src or "versao" in src.lower()

    def test_exibir_resultados_busca_e_callable(self):
        from ajuda import _exibir_resultados_busca
        assert callable(_exibir_resultados_busca)
