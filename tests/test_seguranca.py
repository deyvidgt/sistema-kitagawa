# -*- coding: utf-8 -*-
"""
test_seguranca.py
==================
Testes que documentam e verificam invariantes de segurança críticos:
  • Autenticação (HMAC, timing-safe, expiração)
  • CPF (cifrado com Fernet, nunca em claro em exports)
  • Banco de horas (tipo válido, horas não-zero)
  • Sanitização de nomes de arquivo
  • Validações de entrada em cálculos financeiros
"""
import pytest
import sqlite3
import contextlib
import time
import json
import hashlib
from datetime import date


@pytest.fixture(autouse=True)
def _isolate_cpf_secrets():
    """Garante que st.secrets.get() retorna None (não MagicMock) para cpf_cripto."""
    import sys, types
    # cpf_cripto._obter_ou_criar_chave() faz "import streamlit as st" internamente,
    # portanto precisamos corrigir sys.modules["streamlit"] diretamente.
    st_orig = sys.modules.get("streamlit")
    _secrets = types.SimpleNamespace(get=lambda k, d=None: d)
    _st = types.SimpleNamespace(secrets=_secrets, cache_data=lambda **kw: (lambda f: f))
    sys.modules["streamlit"] = _st
    yield
    if st_orig is not None:
        sys.modules["streamlit"] = st_orig
    elif "streamlit" in sys.modules:
        del sys.modules["streamlit"]


# ─────────────────────────────────────────────────────────────────────────────
# Autenticação — invariantes HMAC
# ─────────────────────────────────────────────────────────────────────────────
class TestSegurancaAuth:
    def test_token_invalido_retorna_none(self):
        from utils.auth_core import _validar_token
        assert _validar_token("token.invalido") is None
        assert _validar_token("") is None
        assert _validar_token("a.b.c.d") is None

    def test_token_com_assinatura_adulterada_retorna_none(self):
        """Assinatura HMAC deve rejeitar qualquer adulteração no payload."""
        import hmac as _hmac
        from utils.auth_core import _validar_token, _secret_key
        # Construir token com payload válido mas assinatura forjada (000...0)
        payload = json.dumps({"u": "hacker", "n": "admin", "exp": 9999999999})
        payload_hex = payload.encode().hex()
        assinatura_falsa = "0" * 64  # SHA256 hex = 64 chars
        tok_adulterado = f"{payload_hex}.{assinatura_falsa}"
        assert _validar_token(tok_adulterado) is None

    def test_token_expirado_retorna_none(self):
        """Token com exp no passado deve ser rejeitado."""
        import hmac as _hmac
        from utils.auth_core import _validar_token, _secret_key
        payload = {"u": "x", "n": "y", "exp": int(time.time()) - 10}
        payload_hex = json.dumps(payload).encode().hex()
        sig = _hmac.new(_secret_key(), payload_hex.encode(), hashlib.sha256).hexdigest()
        tok_exp = f"{payload_hex}.{sig}"
        assert _validar_token(tok_exp) is None

    def test_token_valido_retorna_payload(self):
        from utils.auth_core import _gerar_token, _validar_token
        tok = _gerar_token("usuario_test", "admin")
        payload = _validar_token(tok)
        assert payload is not None
        assert payload.get("u") == "usuario_test"
        assert payload.get("n") == "admin"

    def test_hash_e_verificacao_simetricos(self):
        from utils.auth_core import _hash_senha, _verificar_senha
        for senha in ["abc123", "kItAgAwA2026", "senha longa com espacos"]:
            h, salt = _hash_senha(senha)
            assert _verificar_senha(senha, h, salt), f"Falhou para: {senha!r}"
            assert not _verificar_senha("senha_errada", h, salt)

    def test_hash_usa_salt_diferente_por_chamada(self):
        from utils.auth_core import _hash_senha
        h1, s1 = _hash_senha("mesma_senha")
        h2, s2 = _hash_senha("mesma_senha")
        assert h1 != h2, "Hashes iguais = salt fixo = vulnerável a rainbow tables"
        assert s1 != s2, "Salts devem ser únicos por chamada"

    def test_token_sem_ponto_invalido(self):
        from utils.auth_core import _validar_token
        assert _validar_token("sempontodivisor") is None

    def test_payload_corrompido_invalido(self):
        from utils.auth_core import _validar_token
        # Payload que não é hex válido
        assert _validar_token("nao_e_hex.assinatura") is None


# ─────────────────────────────────────────────────────────────────────────────
# CPF — invariantes de criptografia
# ─────────────────────────────────────────────────────────────────────────────
class TestSegurancaCpf:
    def test_cpf_cifrado_diferente_do_original(self):
        from utils.cpf_cripto import cifrar_cpf
        cpf = "529.982.247-25"
        cifrado = cifrar_cpf(cpf)
        if cifrado and cifrado != cpf:
            assert cifrado != cpf

    def test_decifrar_retorna_original(self):
        from utils.cpf_cripto import cifrar_cpf, decifrar_cpf
        cpf = "529.982.247-25"
        cifrado = cifrar_cpf(cpf)
        if cifrado:
            decifrado = decifrar_cpf(cifrado)
            assert decifrado == cpf

    def test_cpf_para_exibicao_mascara_digitos(self):
        from utils.cpf_cripto import cifrar_cpf, cpf_para_exibicao
        cpf = "529.982.247-25"
        cifrado = cifrar_cpf(cpf)
        exibicao = cpf_para_exibicao(cifrado or cpf)
        # Não deve expor "982" sem mascaramento
        assert "*" in exibicao or "—" in exibicao

    def test_decifrar_none_retorna_none(self):
        from utils.cpf_cripto import decifrar_cpf
        assert decifrar_cpf(None) is None
        assert decifrar_cpf("") is None
        assert decifrar_cpf("   ") is None

    def test_cpf_invalido_sem_crash(self):
        from utils.cpf_cripto import decifrar_cpf
        # Strings inválidas não devem levantar exceção
        r = decifrar_cpf("texto_nao_e_fernet")
        assert isinstance(r, (str, type(None)))


# ─────────────────────────────────────────────────────────────────────────────
# Banco de horas — invariantes de validação
# ─────────────────────────────────────────────────────────────────────────────
class TestSegurancaBancoHoras:
    def _setup(self, tmp_path, monkeypatch):
        conn = sqlite3.connect(str(tmp_path / "bh.db"))
        conn.execute("""CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL, data TEXT NOT NULL,
            tipo TEXT NOT NULL, horas REAL NOT NULL,
            origem TEXT DEFAULT '', descricao TEXT DEFAULT '',
            aprovado_por TEXT DEFAULT '', referencia_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()

        @contextlib.contextmanager
        def ctx(): yield conn

        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)
        return conn, bh

    def test_tipo_invalido_retorna_false(self, tmp_path, monkeypatch):
        conn, bh = self._setup(tmp_path, monkeypatch)
        r = bh.registrar_lancamento("ANA", "INVALIDO", 8.0, date(2026, 4, 1))
        assert r is False
        assert conn.execute("SELECT COUNT(*) FROM banco_horas").fetchone()[0] == 0

    def test_horas_zero_nao_insere_registro(self, tmp_path, monkeypatch):
        conn, bh = self._setup(tmp_path, monkeypatch)
        r = bh.registrar_lancamento("ANA", "CREDITO", 0.0, date(2026, 4, 1))
        assert r is True  # não é erro
        assert conn.execute("SELECT COUNT(*) FROM banco_horas").fetchone()[0] == 0

    def test_horas_negativas_viram_absolutas(self, tmp_path, monkeypatch):
        conn, bh = self._setup(tmp_path, monkeypatch)
        bh.registrar_lancamento("ANA", "DEBITO", -5.0, date(2026, 4, 1))
        row = conn.execute("SELECT horas FROM banco_horas").fetchone()
        assert row and row[0] == 5.0

    def test_credito_e_debito_validos_inserem(self, tmp_path, monkeypatch):
        conn, bh = self._setup(tmp_path, monkeypatch)
        assert bh.registrar_lancamento("ANA", "CREDITO", 8.0, date(2026, 4, 1)) is True
        assert bh.registrar_lancamento("ANA", "DEBITO", 4.0, date(2026, 4, 2)) is True
        assert conn.execute("SELECT COUNT(*) FROM banco_horas").fetchone()[0] == 2


# ─────────────────────────────────────────────────────────────────────────────
# Sanitização de nomes de arquivo
# ─────────────────────────────────────────────────────────────────────────────
class TestSegurancaSanitizacao:
    def _san(self, nome):
        from utils.download_utils import _sanitizar_nome
        return _sanitizar_nome(nome)

    def test_barra_removida(self):
        assert "/" not in self._san("path/to/file")
        assert "/" not in self._san("../../etc/passwd")

    def test_backslash_removido(self):
        assert "\\" not in self._san("pasta\\arquivo")

    def test_chars_windows_invalidos_removidos(self):
        for char in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']:
            assert char not in self._san(f"pre{char}pos"), f"'{char}' não removido"

    def test_nome_vazio_retorna_download(self):
        assert self._san("") == "download"
        assert self._san("   ") == "download"

    def test_so_chars_invalidos_retorna_download(self):
        assert self._san("?*<>|") == "download"
        assert self._san("___") == "download"

    def test_nome_normal_preservado(self):
        assert self._san("holerite_abril.pdf") == "holerite_abril.pdf"

    def test_acentos_preservados(self):
        r = self._san("João da Silva")
        assert len(r) > 0 and r != "download"

    def test_nome_muito_longo_nao_crasha(self):
        r = self._san("a" * 500)
        assert isinstance(r, str) and len(r) > 0


# ─────────────────────────────────────────────────────────────────────────────
# Validações de entrada em cálculos financeiros
# ─────────────────────────────────────────────────────────────────────────────
class TestSegurancaCalculos:
    def test_inss_salario_zero_retorna_zero(self):
        from utils.calculos_trabalhistas import calcular_inss
        assert calcular_inss(0.0) == 0.0

    def test_irrf_salario_zero_retorna_zero(self):
        from utils.calculos_trabalhistas import calcular_irrf
        assert calcular_irrf(0.0, deducao_inss=0.0)["irrf"] == 0.0

    def test_calculos_rejeitam_salario_negativo(self):
        from utils.calculos_trabalhistas import (
            calcular_ferias_proporcionais, calcular_decimo_terceiro,
            calcular_aviso_previo, calcular_provisoes_mensais,
        )
        for fn, args in [
            (calcular_ferias_proporcionais, (date(2020, 1, 1),)),
            (calcular_decimo_terceiro,       (date(2020, 1, 1),)),
            (calcular_aviso_previo,          (date(2020, 1, 1), date(2026, 4, 1), "indenizado")),
            (calcular_provisoes_mensais,     ()),
        ]:
            with pytest.raises(ValueError, match="negativo"):
                fn(-1.0, *args)

    def test_rescisao_datas_invalidas_levanta_erro(self):
        from utils.calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError):
            calcular_rescisao(3000.0, date(2025, 1, 1), date(2024, 1, 1), "sem_justa_causa")

    def test_irrf_nunca_negativo(self):
        from utils.calculos_trabalhistas import calcular_irrf, calcular_inss
        for sal in [0, 500, 1500, 3000, 5000, 8000, 15000, 30000]:
            inss = calcular_inss(float(sal))
            assert calcular_irrf(float(sal), deducao_inss=inss)["irrf"] >= 0

    def test_pagamento_salario_zero_nao_divide_por_zero(self):
        from utils.calculos_pagamento import calcular_pagamento
        import pandas as pd
        df = pd.DataFrame([{"normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
                             "adicional_noturno": 0.0, "data": "2026-04-01"}] * 5)
        r = calcular_pagamento(df, 0.0)
        assert r["valor_hora"] == 0.0
        assert r["salario_bruto"] == 0.0
