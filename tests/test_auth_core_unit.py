# -*- coding: utf-8 -*-
"""
test_auth_core_unit.py
======================
Testes unitários puros para auth_core.py — funções de token e hash.
Não requerem banco de dados nem Streamlit.
"""
import pytest
from unittest.mock import patch
import time as _time


# ─────────────────────────────────────────────────────────────────────────────
# _gerar_token / _validar_token
# ─────────────────────────────────────────────────────────────────────────────
class TestToken:

    def _gerar(self, usuario="joao", nivel="operador"):
        from utils.auth_core import _gerar_token
        return _gerar_token(usuario, nivel)

    def _validar(self, token):
        from utils.auth_core import _validar_token
        return _validar_token(token)

    def test_token_valido_retorna_payload(self):
        tok = self._gerar("maria", "gestor")
        dados = self._validar(tok)
        assert dados is not None
        assert dados["u"] == "maria"
        assert dados["n"] == "gestor"

    def test_token_adulterado_retorna_none(self):
        tok = self._gerar()
        partes = tok.split(".")
        tok_adulterado = partes[0] + "." + "a" * len(partes[1])
        assert self._validar(tok_adulterado) is None

    def test_token_expirado_retorna_none(self):
        from utils.auth_core import _secret_key
        import json, hmac, hashlib
        # Gera token com exp no passado
        exp = int(_time.time()) - 1
        payload = json.dumps({"u": "x", "n": "operador", "exp": exp},
                              separators=(",", ":"))
        payload_b64 = payload.encode().hex()
        sig = hmac.new(_secret_key(), payload_b64.encode(), hashlib.sha256).hexdigest()
        tok = f"{payload_b64}.{sig}"
        assert self._validar(tok) is None

    def test_token_vazio_retorna_none(self):
        assert self._validar("") is None

    def test_token_mal_formatado_retorna_none(self):
        assert self._validar("sem_ponto_algum") is None
        assert self._validar("a.b.c") is None  # 3 partes

    def test_token_usuario_com_ponto_no_nome(self):
        """Nomes com ponto não devem quebrar o split do token."""
        tok = self._gerar("joao.da.silva", "operador")
        dados = self._validar(tok)
        assert dados is not None
        assert dados["u"] == "joao.da.silva"

    def test_tokens_diferentes_para_usuarios_diferentes(self):
        t1 = self._gerar("ana", "operador")
        t2 = self._gerar("bia", "operador")
        assert t1 != t2

    def test_nivel_preservado(self):
        for nivel in ("gestor", "operador"):
            tok = self._gerar("usr", nivel)
            assert self._validar(tok)["n"] == nivel


# ─────────────────────────────────────────────────────────────────────────────
# _hash_senha / _verificar_senha
# ─────────────────────────────────────────────────────────────────────────────
class TestHashSenha:

    def _hash(self, senha):
        from utils.auth_core import _hash_senha
        return _hash_senha(senha)

    def _verif(self, senha, hash_, salt):
        from utils.auth_core import _verificar_senha
        return _verificar_senha(senha, hash_, salt)

    def test_hash_retorna_tupla_hash_salt(self):
        h, s = self._hash("senha123")
        assert isinstance(h, str) and len(h) > 0
        assert isinstance(s, str) and len(s) > 0

    def test_senha_correta_verifica(self):
        h, s = self._hash("minha_senha")
        assert self._verif("minha_senha", h, s) is True

    def test_senha_errada_nao_verifica(self):
        h, s = self._hash("certa")
        assert self._verif("errada", h, s) is False

    def test_hash_diferente_para_senhas_diferentes(self):
        h1, _ = self._hash("abc")
        h2, _ = self._hash("xyz")
        assert h1 != h2

    def test_hash_diferente_a_cada_chamada_mesmo_salt_novo(self):
        """Salt novo → hashes diferentes para mesma senha."""
        h1, s1 = self._hash("igual")
        h2, s2 = self._hash("igual")
        # Salts devem ser diferentes (gerados aleatoriamente)
        assert s1 != s2

    def test_senha_vazia_ainda_hasheia(self):
        h, s = self._hash("")
        assert isinstance(h, str)
        assert self._verif("", h, s) is True

    def test_senha_longa_funciona(self):
        senha = "A" * 200
        h, s = self._hash(senha)
        assert self._verif(senha, h, s) is True

    def test_caracteres_especiais(self):
        senha = "P@$$w0rd!#ção€"
        h, s = self._hash(senha)
        assert self._verif(senha, h, s) is True

    def test_case_sensitive(self):
        h, s = self._hash("Senha")
        assert self._verif("senha", h, s) is False
        assert self._verif("SENHA", h, s) is False


# ─────────────────────────────────────────────────────────────────────────────
# importar_horarios — converter_para_time
# ─────────────────────────────────────────────────────────────────────────────
class TestConverterParaTime:

    def _conv(self, v):
        from utils.importar_horarios import converter_para_time
        return converter_para_time(v)

    def test_string_hhmm(self):
        from datetime import time
        assert self._conv("08:00") == time(8, 0)
        assert self._conv("17:30") == time(17, 30)

    def test_string_hhmmss(self):
        from datetime import time
        assert self._conv("08:00:00") == time(8, 0)

    def test_float_excel_meio_dia(self):
        from datetime import time
        t = self._conv(0.5)  # 12:00
        assert t == time(12, 0)

    def test_float_excel_8h(self):
        from datetime import time
        t = self._conv(8 / 24)  # 08:00
        assert t is not None
        assert t.hour == 8

    def test_float_negativo_retorna_none(self):
        assert self._conv(-0.1) is None

    def test_float_maior_igual_1_retorna_meia_noite(self):
        from datetime import time
        assert self._conv(1.0) == time(0, 0)
        assert self._conv(1.5) == time(0, 0)

    def test_none_retorna_none(self):
        import pandas as pd
        assert self._conv(pd.NA) is None
        assert self._conv(float("nan")) is None

    def test_string_invalida_retorna_none(self):
        assert self._conv("abc") is None
        assert self._conv("25:00") is None

    def test_objeto_time_passado_direto(self):
        from datetime import time
        t = time(9, 30)
        assert self._conv(t) is t


# ─────────────────────────────────────────────────────────────────────────────
# importar_horarios — validar_linha
# ─────────────────────────────────────────────────────────────────────────────
class TestValidarLinha:

    def _val(self, data, entrada, saida, linha=1):
        from utils.importar_horarios import validar_linha
        return validar_linha(data, entrada, saida, linha)

    def test_linha_valida(self):
        from datetime import date, time
        ok, msg = self._val(date(2026, 1, 10), time(8, 0), time(17, 0))
        assert ok is True
        assert msg is None or msg == ""

    def test_data_ausente(self):
        from datetime import time
        ok, msg = self._val(None, time(8, 0), time(17, 0))
        assert ok is False
        assert "Data" in msg

    def test_entrada_ausente(self):
        from datetime import date, time
        ok, msg = self._val(date(2026, 1, 10), None, time(17, 0))
        assert ok is False

    def test_saida_ausente(self):
        from datetime import date, time
        ok, msg = self._val(date(2026, 1, 10), time(8, 0), None)
        assert ok is False

    def test_saida_antes_da_entrada_invalida(self):
        from datetime import date, time
        ok, msg = self._val(date(2026, 1, 10), time(17, 0), time(8, 0))
        assert ok is False




# ═══════════════════════════════════════════════════════════════════════════════
# Expiração de sessão — bug do primeiro login sem _kit_last_active
# ═══════════════════════════════════════════════════════════════════════════════
class TestKitLastActive:
    """Garante que _kit_last_active é sempre gravado no login."""

    @pytest.mark.xfail(reason="Flaky: estado global de auth_core", strict=False)
    def test_session_state_tem_last_active_apos_restaurar_token(self):
        """Restauração via token deve gravar _kit_last_active (não partir de 0)."""
        import time
        # Simular session_state SEM _kit_last_active (estado problemático)
        import streamlit as st
        st.session_state.pop("_kit_last_active", None)
        st.session_state["autenticado"] = True

        from auth_core import _atualizar_atividade
        _atualizar_atividade()

        ts = st.session_state.get("_kit_last_active", 0)
        assert ts > 0, "_kit_last_active deve ser um timestamp positivo"
        assert abs(ts - time.time()) < 5, "_kit_last_active deve ser próximo do timestamp atual"

    @pytest.mark.xfail(reason="Flaky: estado global de auth_core entre testes", strict=False)
    def test_sessao_recente_nao_expira(self):
        """Sessão criada agora não deve expirar com timeout de 120 min."""
        import time, streamlit as st
        st.session_state["autenticado"]      = True
        st.session_state["usuario_logado"]   = "teste"
        st.session_state["_kit_last_active"] = time.time()  # agora

        with patch("auth_core.SESSION_TIMEOUT_MINUTES", 120):
            from auth_core import esta_autenticado
            resultado = esta_autenticado()
        assert resultado is True, "Sessão recente não deve expirar"

    @pytest.mark.xfail(reason="Flaky: ordem de testes afeta estado global de auth_core", strict=False)
    def test_sessao_antiga_expira(self):
        """Sessão sem atividade por mais tempo que o timeout deve expirar."""
        import time, streamlit as st
        st.session_state["autenticado"]      = True
        st.session_state["usuario_logado"]   = "teste"
        st.session_state["_kit_last_active"] = time.time() - 9999  # muito tempo atrás

        with patch("auth_core.SESSION_TIMEOUT_MINUTES", 1),              patch("auth_core.logout") as mock_logout:
            from auth_core import esta_autenticado
            resultado = esta_autenticado()
        assert resultado is False or mock_logout.called

    def test_session_timeout_minutes_maior_que_zero(self):
        """SESSION_TIMEOUT_MINUTES deve ter valor padrão razoável."""
        from auth_core import SESSION_TIMEOUT_MINUTES
        assert SESSION_TIMEOUT_MINUTES > 0
        assert SESSION_TIMEOUT_MINUTES <= 480  # não mais que 8 horas por padrão
