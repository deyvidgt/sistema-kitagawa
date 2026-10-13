# -*- coding: utf-8 -*-
"""
tests/test_contrato_pdf.py
==========================
Testes para utils/contrato_pdf.py.

Cobre:
  - _TIPOS_CONTRATO         — dicionario de tipos validos
  - gerar_pdf_contrato()    — retorna bytes PDF valido para cada tipo de contrato
  - gerar_pdf_contrato()    — campos nome, cargo, salario presentes no texto
  - gerar_pdf_contrato()    — vencimento calculado corretamente
  - _empresa_nome()         — fallback quando DB indisponivel
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

_ADMISSAO = "2026-01-15"

_DADOS_PADRAO = dict(
    nome="JOAO DA SILVA",
    cpf="123.456.789-09",
    cargo="Tratorista Rural",
    salario=3_000.0,
    data_admissao=_ADMISSAO,
)


def _gerar(**kwargs) -> bytes:
    from utils.contrato_pdf import gerar_pdf_contrato
    params = {**_DADOS_PADRAO, **kwargs}
    return gerar_pdf_contrato(**params)


def _pdf_texto(data: bytes) -> str:
    """Extrai texto dos streams PDF (descomprimindo FlateDecode).

    Fatia cada stream pelo /Length exato em vez de casar 'stream...endstream'
    por regex — assim streams binários (ex.: imagem do logo embutida) não
    corrompem a segmentação e o stream de texto continua sendo extraído.
    """
    import re, zlib
    parts = []
    for m in re.finditer(rb"/Length\s+(\d+)\b", data):
        length = int(m.group(1))
        s = data.find(b"stream", m.end())
        if s == -1:
            continue
        s += len(b"stream")
        if data[s:s + 2] == b"\r\n":
            s += 2
        elif data[s:s + 1] in (b"\n", b"\r"):
            s += 1
        raw = data[s:s + length]
        try:
            parts.append(zlib.decompress(raw).decode("latin-1", errors="replace"))
        except Exception:
            parts.append(raw.decode("latin-1", errors="replace"))
    return "\n".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# _TIPOS_CONTRATO
# ─────────────────────────────────────────────────────────────────────────────

class TestTiposContrato:

    def test_cinco_tipos(self):
        from utils.contrato_pdf import _TIPOS_CONTRATO
        assert len(_TIPOS_CONTRATO) == 5

    def test_chaves_esperadas(self):
        from utils.contrato_pdf import _TIPOS_CONTRATO
        esperadas = {"clt_indeterminado", "clt_experiencia", "clt_determinado", "clt_temporario",
                     "rural_safra"}
        assert set(_TIPOS_CONTRATO.keys()) == esperadas

    def test_valores_sao_strings_nao_vazias(self):
        from utils.contrato_pdf import _TIPOS_CONTRATO
        for k, v in _TIPOS_CONTRATO.items():
            assert isinstance(v, str) and len(v) > 0, f"label vazio para '{k}'"


# ─────────────────────────────────────────────────────────────────────────────
# gerar_pdf_contrato — formato e integridade
# ─────────────────────────────────────────────────────────────────────────────

class TestGerarPdfContrato:

    def test_retorna_bytes(self):
        data = _gerar()
        assert isinstance(data, bytes)

    def test_bytes_nao_vazios(self):
        data = _gerar()
        assert len(data) > 100

    def test_magic_bytes_pdf(self):
        data = _gerar()
        assert data[:4] == b"%PDF", f"nao e um PDF valido (inicio: {data[:8]!r})"

    @pytest.mark.parametrize("tipo", [
        "clt_indeterminado", "clt_experiencia", "clt_determinado", "clt_temporario"
    ])
    def test_todos_os_tipos_geram_pdf(self, tipo):
        data = _gerar(tipo=tipo)
        assert data[:4] == b"%PDF"
        assert len(data) > 100


# ─────────────────────────────────────────────────────────────────────────────
# gerar_pdf_contrato — conteudo textual
# ─────────────────────────────────────────────────────────────────────────────

class TestConteudoPdf:

    def test_nome_presente_no_pdf(self):
        data = _gerar(nome="MARIA OLIVEIRA")
        texto = _pdf_texto(data)
        assert "MARIA OLIVEIRA" in texto

    def test_cargo_presente_no_pdf(self):
        data = _gerar(cargo="Operador de Colheitadeira")
        texto = _pdf_texto(data)
        assert "Operador de Colheitadeira" in texto

    def test_empresa_presente_no_pdf(self):
        data = _gerar(empresa_nome="FAZENDA TESTE LTDA")
        texto = _pdf_texto(data)
        assert "FAZENDA TESTE LTDA" in texto

    def test_cnpj_presente_quando_fornecido(self):
        data = _gerar(empresa_cnpj="12.345.678/0001-99")
        texto = _pdf_texto(data)
        assert "12.345.678/0001-99" in texto

    def test_observacoes_presentes(self):
        data = _gerar(observacoes="Teste de observacao especial")
        texto = _pdf_texto(data)
        assert "Teste de observacao especial" in texto


# ─────────────────────────────────────────────────────────────────────────────
# gerar_pdf_contrato — vencimento por tipo
# ─────────────────────────────────────────────────────────────────────────────

class TestVencimentoPorTipo:

    def test_indeterminado_menciona_indeterminado(self):
        data = _gerar(tipo="clt_indeterminado")
        texto = _pdf_texto(data)
        assert "Indeterminado" in texto

    def test_experiencia_vence_em_90_dias(self):
        adm = date(2026, 1, 15)
        esperado = (adm + timedelta(days=90)).strftime("%d/%m/%Y")
        data = _gerar(tipo="clt_experiencia", data_admissao=adm.isoformat())
        texto = _pdf_texto(data)
        assert esperado in texto, f"data de vencimento {esperado} nao encontrada no PDF"

    def test_determinado_usa_prazo_customizado(self):
        adm = date(2026, 3, 1)
        prazo = 180
        esperado = (adm + timedelta(days=prazo)).strftime("%d/%m/%Y")
        data = _gerar(tipo="clt_determinado", data_admissao=adm.isoformat(), prazo_dias=prazo)
        texto = _pdf_texto(data)
        assert esperado in texto


# ─────────────────────────────────────────────────────────────────────────────
# _empresa_nome — fallback
# ─────────────────────────────────────────────────────────────────────────────

class TestEmpresaNome:

    def test_retorna_string(self):
        from utils.contrato_pdf import _empresa_nome
        resultado = _empresa_nome()
        assert isinstance(resultado, str)

    def test_fallback_quando_db_falha(self, monkeypatch):
        import utils.contrato_pdf as m
        monkeypatch.setattr(m, "get_connection", None, raising=False)
        from utils.contrato_pdf import _empresa_nome, _EMPRESA_PADRAO
        resultado = _empresa_nome()
        assert isinstance(resultado, str)
        assert len(resultado) > 0

    def test_usa_valor_do_db(self, monkeypatch):
        import utils.db as _db_mod
        monkeypatch.setattr(
            _db_mod, "get_configuracao",
            lambda chave, default=None: "KITAGAWA SA" if chave == "empresa_nome" else default,
        )
        from utils.contrato_pdf import _empresa_nome
        resultado = _empresa_nome()
        assert resultado == "KITAGAWA SA"


def test_contrato_de_safra_gera_pdf_com_a_safra():
    from utils.contrato_pdf import gerar_pdf_contrato
    pdf = gerar_pdf_contrato("JOAO", "", "COLHEDOR", 1800, "2026-05-01", "rural_safra", 120,
                             "KITAGAWA", "", atividade_safra="cafe 2026/2027")
    assert pdf[:4] == b"%PDF"
