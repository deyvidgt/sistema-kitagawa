# -*- coding: utf-8 -*-
"""
test_ambiental.py — Testes para ambiental.py (gestão ambiental da fazenda).
"""
from __future__ import annotations
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


# ── Constantes ─────────────────────────────────────────────────────────────

class TestConstantes:
    def test_subpasta_devolucao_definida(self):
        from ambiental import SUBPASTA_DEVOLUCAO
        assert isinstance(SUBPASTA_DEVOLUCAO, str)
        assert len(SUBPASTA_DEVOLUCAO) > 0

    def test_subpasta_kit_definida(self):
        from ambiental import SUBPASTA_KIT
        assert isinstance(SUBPASTA_KIT, str)
        assert len(SUBPASTA_KIT) > 0

    def test_tipos_imagem_incluem_jpg(self):
        from ambiental import TIPOS_IMAGEM
        assert "jpg" in TIPOS_IMAGEM or "jpeg" in TIPOS_IMAGEM

    def test_tipos_imagem_incluem_png(self):
        from ambiental import TIPOS_IMAGEM
        assert "png" in TIPOS_IMAGEM

    def test_tipos_doc_inclui_pdf(self):
        from ambiental import TIPOS_DOC
        assert "pdf" in TIPOS_DOC


# ── _pasta_ambiental ───────────────────────────────────────────────────────

class TestPastaAmbiental:
    def test_retorna_path(self, tmp_path):
        mock_pasta = tmp_path / "AMBIENTAL"
        with patch("ambiental.pasta_uploads_ambiental", return_value=mock_pasta):
            from ambiental import _pasta_ambiental
            resultado = _pasta_ambiental("DEVOLUÇÃO DE EMBALAGENS")
        assert isinstance(resultado, Path)

    def test_path_contem_subpasta(self, tmp_path):
        base = tmp_path / "AMBIENTAL"
        sub = "DEVOLUÇÃO DE EMBALAGENS"
        with patch("ambiental.pasta_uploads_ambiental", return_value=base / sub):
            from ambiental import _pasta_ambiental, SUBPASTA_DEVOLUCAO
            resultado = _pasta_ambiental(SUBPASTA_DEVOLUCAO)
        assert SUBPASTA_DEVOLUCAO in str(resultado)


# ── salvar_ambiental ───────────────────────────────────────────────────────

class TestSalvarAmbiental:
    def test_salva_arquivo(self, tmp_path):
        pasta_dst = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO DE EMBALAGENS"
        pasta_dst.mkdir(parents=True)
        with patch("ambiental._pasta_ambiental", return_value=pasta_dst), \
             patch("ambiental.garantir_pastas_globais"):
            from ambiental import salvar_ambiental, SUBPASTA_DEVOLUCAO
            caminho = salvar_ambiental(SUBPASTA_DEVOLUCAO, "recibo.pdf", b"CONTEUDO")
        assert caminho.exists()
        assert caminho.read_bytes() == b"CONTEUDO"

    def test_prefixo_data_adicionado(self, tmp_path):
        from datetime import date
        pasta_dst = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO DE EMBALAGENS"
        pasta_dst.mkdir(parents=True)
        with patch("ambiental._pasta_ambiental", return_value=pasta_dst), \
             patch("ambiental.garantir_pastas_globais"):
            from ambiental import salvar_ambiental, SUBPASTA_DEVOLUCAO
            caminho = salvar_ambiental(SUBPASTA_DEVOLUCAO, "recibo.pdf",
                                       b"X", prefixo_data=True)
        hoje = str(date.today())
        assert hoje in caminho.name

    def test_sem_prefixo_data(self, tmp_path):
        pasta_dst = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO DE EMBALAGENS"
        pasta_dst.mkdir(parents=True)
        with patch("ambiental._pasta_ambiental", return_value=pasta_dst), \
             patch("ambiental.garantir_pastas_globais"):
            from ambiental import salvar_ambiental, SUBPASTA_DEVOLUCAO
            caminho = salvar_ambiental(SUBPASTA_DEVOLUCAO, "recibo.pdf",
                                       b"X", prefixo_data=False)
        assert caminho.name == "recibo.pdf"

    def test_nao_sobrescreve_existente(self, tmp_path):
        from datetime import date
        pasta_dst = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO DE EMBALAGENS"
        (pasta_dst / str(date.today().year)).mkdir(parents=True)  # o arquivo fica na pasta do ano
        (pasta_dst / str(date.today().year) / "2026-01-01_recibo.pdf").write_bytes(b"ORIGINAL")
        with patch("ambiental._pasta_ambiental", return_value=pasta_dst), \
             patch("ambiental.garantir_pastas_globais"):
            from ambiental import salvar_ambiental, SUBPASTA_DEVOLUCAO
            caminho = salvar_ambiental(SUBPASTA_DEVOLUCAO, "2026-01-01_recibo.pdf",
                                       b"NOVO", prefixo_data=False)
        # Deve criar arquivo com nome diferente
        assert caminho.name != "2026-01-01_recibo.pdf"
        assert caminho.read_bytes() == b"NOVO"


# ── listar_ambiental ───────────────────────────────────────────────────────

class TestListarAmbiental:
    def test_lista_vazia_sem_pasta(self):
        with patch("ambiental._pasta_ambiental", return_value=Path("/nao/existe")):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        assert resultado == []

    def test_lista_arquivos_existentes(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO"
        pasta.mkdir(parents=True)
        (pasta / "comprovante.pdf").write_bytes(b"PDF")
        (pasta / "foto.jpg").write_bytes(b"IMG")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        assert len(resultado) == 2

    def test_retorna_lista_de_dicts(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO"
        pasta.mkdir(parents=True)
        (pasta / "doc.pdf").write_bytes(b"X")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        assert isinstance(resultado, list)
        assert isinstance(resultado[0], dict)

    def test_dict_tem_campos_obrigatorios(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "DEVOLUÇÃO"
        pasta.mkdir(parents=True)
        (pasta / "doc.pdf").write_bytes(b"X")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        item = resultado[0]
        for campo in ("nome", "tamanho_kb", "data_mod", "caminho", "extensao", "is_imagem"):
            assert campo in item, f"Campo '{campo}' ausente"

    def test_is_imagem_para_jpg(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "FOTOS"
        pasta.mkdir(parents=True)
        (pasta / "foto.jpg").write_bytes(b"IMG")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_KIT
            resultado = listar_ambiental(SUBPASTA_KIT)
        assert resultado[0]["is_imagem"] is True

    def test_is_imagem_false_para_pdf(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "DEVOLUCAO"
        pasta.mkdir(parents=True)
        (pasta / "recibo.pdf").write_bytes(b"PDF")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        assert resultado[0]["is_imagem"] is False

    def test_ignora_arquivos_ocultos(self, tmp_path):
        pasta = tmp_path / "AMBIENTAL" / "DEVOLUCAO"
        pasta.mkdir(parents=True)
        (pasta / ".hidden").write_bytes(b"HIDDEN")
        (pasta / "visivel.pdf").write_bytes(b"OK")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_DEVOLUCAO
            resultado = listar_ambiental(SUBPASTA_DEVOLUCAO)
        nomes = [r["nome"] for r in resultado]
        assert ".hidden" not in nomes
        assert "visivel.pdf" in nomes

    def test_ordem_decrescente(self, tmp_path):
        import time
        pasta = tmp_path / "AMBIENTAL" / "FOTOS"
        pasta.mkdir(parents=True)
        (pasta / "a.jpg").write_bytes(b"A")
        time.sleep(0.01)
        (pasta / "b.jpg").write_bytes(b"B")
        with patch("ambiental._pasta_ambiental", return_value=pasta):
            from ambiental import listar_ambiental, SUBPASTA_KIT
            resultado = listar_ambiental(SUBPASTA_KIT)
        # Mais recente primeiro
        assert resultado[0]["nome"] == "b.jpg"


def test_lista_tambem_o_que_so_esta_no_drive(tmp_path):
    """Na nuvem o disco é apagado a cada reinício: as fotos do Drive aparecem."""
    pasta = tmp_path / "KIT"
    pasta.mkdir()
    (pasta / "20260101_Kit_a.jpg").write_bytes(b"IMG")
    so_drive = {"nome": "20260301_Kit_b.jpg", "caminho": None, "extensao": ".jpg",
                "caminho_logico": "uploads/AMBIENTAL/KIT/2026/20260301_Kit_b.jpg",
                "tamanho_kb": 1.0, "data_mod": ""}
    with patch("ambiental._pasta_ambiental", return_value=pasta), \
         patch("ambiental.juntar_drive", side_effect=lambda itens, p: itens + [dict(so_drive)]):
        from ambiental import listar_ambiental, SUBPASTA_KIT
        r = listar_ambiental(SUBPASTA_KIT)
    assert [a["nome"] for a in r] == ["20260301_Kit_b.jpg", "20260101_Kit_a.jpg"]
    assert r[0]["caminho"] is None and r[0]["is_imagem"] and r[0]["extensao"] == "jpg"
