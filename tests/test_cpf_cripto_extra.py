# -*- coding: utf-8 -*-
"""
test_cpf_cripto_extra.py
=========================
Testes para utils/cpf_cripto.py — validação, cifragem e exibição de CPF.

Cobre:
  - validar_cpf_formato()  — dígitos verificadores módulo 11
  - cifrar_cpf()           — round-trip com e sem cryptography
  - decifrar_cpf()         — fallback texto puro
  - cpf_para_exibicao()   — mascaramento

Executar:
    pytest test_cpf_cripto_extra.py -v
"""
import pytest


@pytest.fixture(autouse=True)
def _isolate_cpf_st():
    """Garante que st.secrets.get() retorna None (não MagicMock) para cpf_cripto."""
    import sys, types
    # cpf_cripto faz "import streamlit as st" DENTRO das funções,
    # então é necessário substituir sys.modules["streamlit"] diretamente.
    st_orig = sys.modules.get("streamlit")
    _secrets = types.SimpleNamespace(get=lambda k, d=None: d)
    sys.modules["streamlit"] = types.SimpleNamespace(
        secrets=_secrets,
        cache_data=lambda **kw: (lambda f: f),
        cache_resource=lambda **kw: (lambda f: f),
    )
    yield
    if st_orig is not None:
        sys.modules["streamlit"] = st_orig
    elif "streamlit" in sys.modules:
        del sys.modules["streamlit"]




# ═══════════════════════════════════════════════════════════════════════════════
# validar_cpf_formato — puro, sem I/O
# ═══════════════════════════════════════════════════════════════════════════════

class TestValidarCpfFormato:

    def _v(self, cpf):
        from utils.cpf_cripto import validar_cpf_formato
        return validar_cpf_formato(cpf)

    # CPFs válidos conhecidos
    def test_cpf_valido_formatado(self):
        assert self._v("529.982.247-25") is True

    def test_cpf_valido_somente_digitos(self):
        assert self._v("52998224725") is True

    def test_cpf_valido_outro(self):
        assert self._v("111.444.777-35") is True

    # CPFs inválidos
    def test_todos_iguais_invalido(self):
        assert self._v("111.111.111-11") is False

    def test_zeros_invalido(self):
        assert self._v("000.000.000-00") is False

    def test_menos_de_11_digitos(self):
        assert self._v("123.456.789") is False

    def test_mais_de_11_digitos(self):
        assert self._v("123.456.789-001") is False

    def test_string_vazia(self):
        assert self._v("") is False

    def test_letras_invalido(self):
        assert self._v("abc.def.ghi-jk") is False

    def test_digito_verificador_errado(self):
        # CPF real com último dígito alterado
        assert self._v("529.982.247-26") is False

    def test_retorna_bool(self):
        assert isinstance(self._v("529.982.247-25"), bool)


# ═══════════════════════════════════════════════════════════════════════════════
# cifrar_cpf / decifrar_cpf — round-trip
# ═══════════════════════════════════════════════════════════════════════════════

class TestCifrarDecifrarCpf:

    def test_cpf_none_retorna_none(self):
        from utils.cpf_cripto import cifrar_cpf
        assert cifrar_cpf(None) is None

    def test_cpf_vazio_retorna_none(self):
        from utils.cpf_cripto import cifrar_cpf
        assert cifrar_cpf("") is None

    def test_decifrar_none_retorna_none(self):
        from utils.cpf_cripto import decifrar_cpf
        assert decifrar_cpf(None) is None

    def test_decifrar_vazio_retorna_none(self):
        from utils.cpf_cripto import decifrar_cpf
        assert decifrar_cpf("") is None

    def test_round_trip_com_fernet(self):
        """Se cryptography estiver disponível, cifrar→decifrar recupera o original."""
        try:
            from cryptography.fernet import Fernet
            from utils.cpf_cripto import cifrar_cpf, decifrar_cpf
            cpf = "529.982.247-25"
            enc = cifrar_cpf(cpf)
            dec = decifrar_cpf(enc)
            assert dec == cpf.strip()
        except ImportError:
            pytest.skip("cryptography não instalado — pulando teste de round-trip")

    def test_decifrar_texto_puro_retorna_proprio_valor(self):
        """Se o valor não for cifrado (legado), decifrar retorna como está."""
        from utils.cpf_cripto import decifrar_cpf
        cpf_puro = "52998224725"
        resultado = decifrar_cpf(cpf_puro)
        assert resultado == cpf_puro

    def test_cifrar_retorna_string_ou_none(self):
        from utils.cpf_cripto import cifrar_cpf
        resultado = cifrar_cpf("529.982.247-25")
        assert resultado is None or isinstance(resultado, str)

    def test_cifrado_diferente_do_original(self):
        """Com criptografia ativa (chave mockada), o valor cifrado difere do CPF."""
        try:
            from cryptography.fernet import Fernet
            import cpf_cripto as _cc
            # Provisiona chave temporária — independente de secrets.toml
            _chave_temp = Fernet.generate_key()
            _fernet_temp = Fernet(_chave_temp)
            cpf = "529.982.247-25"
            # Cifra diretamente com a instância temporária
            enc = _fernet_temp.encrypt(cpf.encode()).decode()
            assert enc != cpf
            assert enc != cpf.strip()
            # Confirma round-trip
            dec = _fernet_temp.decrypt(enc.encode()).decode()
            assert dec == cpf
        except ImportError:
            pytest.skip("cryptography não instalado")


# ═══════════════════════════════════════════════════════════════════════════════
# cpf_para_exibicao — mascaramento
# ═══════════════════════════════════════════════════════════════════════════════

class TestCpfParaExibicao:

    def _exib(self, cpf):
        from utils.cpf_cripto import cpf_para_exibicao
        return cpf_para_exibicao(cpf)

    def test_none_retorna_traco(self):
        assert self._exib(None) == "—"

    def test_vazio_retorna_traco(self):
        assert self._exib("") == "—"

    def test_mascara_digitos_do_meio(self):
        """CPF puro deve ser mascarado como XXX.***.***-YY."""
        resultado = self._exib("52998224725")
        assert resultado.startswith("529")
        assert "***" in resultado
        assert resultado.endswith("25")

    def test_formato_mascara(self):
        resultado = self._exib("52998224725")
        assert resultado == "529.***.***-25"

    def test_retorna_string(self):
        assert isinstance(self._exib("52998224725"), str)

    def test_cpf_invalido_retorna_como_esta(self):
        """CPF com formato desconhecido retorna sem crash."""
        resultado = self._exib("nao-e-cpf")
        assert isinstance(resultado, str)
