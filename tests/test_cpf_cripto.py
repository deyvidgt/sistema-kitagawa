# -*- coding: utf-8 -*-
"""tests/test_cpf_cripto.py — Testes para utils/cpf_cripto.py"""
import os
import pytest
from unittest.mock import patch, MagicMock


class TestValidarCpfFormato:
    def setup_method(self):
        from utils.cpf_cripto import validar_cpf_formato
        self.v = validar_cpf_formato

    def test_cpf_valido(self):
        assert self.v("529.982.247-25") is True

    def test_cpf_valido_sem_mascara(self):
        assert self.v("52998224725") is True

    def test_todos_iguais_invalido(self):
        assert self.v("111.111.111-11") is False

    def test_digitos_errados(self):
        assert self.v("123.456.789-00") is False

    def test_vazio_invalido(self):
        assert self.v("") is False

    def test_none_invalido(self):
        assert self.v(None) is False

    def test_menos_de_11_digitos(self):
        assert self.v("123.456.789") is False

    def test_letras_invalido(self):
        assert self.v("abc.def.ghi-jk") is False


class TestCifrarDecifrar:
    """Testa round-trip: cifrar → decifrar → valor original."""

    def _fernet_fixture(self):
        """Gera uma instância Fernet isolada para testes."""
        from cryptography.fernet import Fernet
        key = Fernet.generate_key()
        return Fernet(key)

    def test_round_trip_com_fernet(self):
        fernet = self._fernet_fixture()
        with patch("utils.cpf_cripto._obter_fernet", return_value=fernet):
            from utils.cpf_cripto import cifrar_cpf, decifrar_cpf
            original = "529.982.247-25"
            cifrado = cifrar_cpf(original)
            assert cifrado != original
            decifrado = decifrar_cpf(cifrado)
            assert decifrado == original.strip()

    def test_cifrar_none_retorna_none(self):
        from utils.cpf_cripto import cifrar_cpf
        assert cifrar_cpf(None) is None

    def test_cifrar_vazio_retorna_none(self):
        from utils.cpf_cripto import cifrar_cpf
        assert cifrar_cpf("") is None

    def test_decifrar_none_retorna_none(self):
        from utils.cpf_cripto import decifrar_cpf
        assert decifrar_cpf(None) is None

    def test_decifrar_texto_puro_retorna_como_esta(self):
        """Valores legados (texto puro) devem ser retornados sem erro."""
        with patch("utils.cpf_cripto._obter_fernet", return_value=None):
            from utils.cpf_cripto import decifrar_cpf
            assert decifrar_cpf("12345678900") == "12345678900"

    def test_fallback_sem_cripto(self):
        """Sem Fernet disponível, cifrar levanta RuntimeError (proteção LGPD)."""
        with patch("utils.cpf_cripto._obter_fernet", return_value=None):
            from utils.cpf_cripto import cifrar_cpf
            with pytest.raises(RuntimeError, match="Criptografia de CPF indisponível"):
                cifrar_cpf("529.982.247-25")


class TestCpfParaExibicao:
    def test_mascara_correta(self):
        fernet = None

        def decifrar_mock(v):
            return "52998224725"

        with patch("utils.cpf_cripto.decifrar_cpf", side_effect=decifrar_mock):
            from utils.cpf_cripto import cpf_para_exibicao
            result = cpf_para_exibicao("qualquer_valor_cifrado")
        assert result.startswith("529")
        assert "***" in result
        assert result.endswith("25")

    def test_none_retorna_traco(self):
        from utils.cpf_cripto import cpf_para_exibicao
        assert cpf_para_exibicao(None) == "—"

    def test_vazio_retorna_traco(self):
        from utils.cpf_cripto import cpf_para_exibicao
        assert cpf_para_exibicao("") == "—"


class TestValidarCpfFormato:
    """Testes para validar_cpf_formato — consolidada em cpf_cripto.py."""

    def _val(self, cpf):
        from utils.cpf_cripto import validar_cpf_formato
        return validar_cpf_formato(cpf)

    def test_cpf_valido_com_mascara(self):
        assert self._val("529.982.247-25") is True

    def test_cpf_valido_so_numeros(self):
        assert self._val("52998224725") is True

    def test_cpf_todos_iguais_invalido(self):
        for seq in ["000", "111", "222", "999"]:
            cpf = f"{seq*3}.{seq*3}.{seq*3}-{seq[:2]}"
            assert self._val(cpf) is False, f"CPF {cpf} deveria ser inválido"

    def test_cpf_digito_verificador_errado(self):
        assert self._val("123.456.789-00") is False

    def test_cpf_valido_sem_pontuacao_parcial(self):
        assert self._val("529982247-25") is True

    def test_cpf_vazio_invalido(self):
        assert self._val("") is False

    def test_cpf_none_invalido(self):
        from utils.cpf_cripto import validar_cpf_formato
        assert validar_cpf_formato(None) is False

    def test_cpf_letras_invalido(self):
        assert self._val("abc.def.ghi-jk") is False

    def test_cpf_curto_invalido(self):
        assert self._val("123.456") is False

    def test_consolidacao_funcionarios_usa_mesma_logica(self):
        """Verificar que funcionarios.py usa a mesma validação de cpf_cripto."""
        from utils.cpf_cripto import validar_cpf_formato
        # ✅ FIX: usar utils.funcionarios para compatibilidade Windows
        import utils.funcionarios as funcionarios
        assert funcionarios._validar_cpf_formato is validar_cpf_formato, \
            "Deveria ser o mesmo objeto (alias via import)"


def test_cpf_cifrado_com_chave_desconhecida_avisa_no_log(monkeypatch, caplog):
    """Token Fernet que nenhuma chave abre = chave trocada: precisa aparecer no log."""
    pytest.importorskip("cryptography")
    from cryptography.fernet import Fernet
    import utils.cpf_cripto as cc
    monkeypatch.setattr(cc, "_obter_fernet", lambda: Fernet(Fernet.generate_key()))
    monkeypatch.setattr(cc, "_coletar_chaves_alternativas", lambda: [])
    monkeypatch.setattr(cc, "_aviso_chave_dado", False)
    token = Fernet(Fernet.generate_key()).encrypt(b"12345678909").decode()
    with caplog.at_level("WARNING"):
        assert cc.decifrar_cpf(token) == token
    assert "chave desconhecida" in caplog.text


def test_cpf_em_texto_puro_nao_avisa(monkeypatch, caplog):
    pytest.importorskip("cryptography")
    from cryptography.fernet import Fernet
    import utils.cpf_cripto as cc
    monkeypatch.setattr(cc, "_obter_fernet", lambda: Fernet(Fernet.generate_key()))
    monkeypatch.setattr(cc, "_coletar_chaves_alternativas", lambda: [])
    monkeypatch.setattr(cc, "_aviso_chave_dado", False)
    with caplog.at_level("WARNING"):
        assert cc.decifrar_cpf("123.456.789-09") == "123.456.789-09"
    assert "chave desconhecida" not in caplog.text
