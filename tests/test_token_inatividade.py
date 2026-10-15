"""O token salvo no navegador respeita o timeout de inatividade (120 min)."""
import time

import pytest

from utils import auth_core


@pytest.fixture
def relogio(monkeypatch):
    agora = {"t": 1_800_000_000.0}
    monkeypatch.setattr(auth_core.time, "time", lambda: agora["t"])
    monkeypatch.setattr(auth_core, "SESSION_TIMEOUT_MINUTES", 120)
    monkeypatch.setattr(auth_core, "_TOKEN_TTL_HORAS", 8)
    return agora


def test_token_parado_alem_do_timeout_nao_restaura(relogio):
    tok = auth_core._gerar_token("maria", "gestor")
    relogio["t"] += 119 * 60
    assert auth_core._validar_token(tok) is not None
    relogio["t"] += 2 * 60          # 121 min sem atividade, ainda dentro das 8 h
    assert auth_core._validar_token(tok) is None


def test_token_antigo_sem_at_usa_hora_da_emissao(relogio):
    import hashlib, hmac, json
    exp = int(relogio["t"]) + 8 * 3600
    payload = json.dumps({"u": "joao", "n": "operador", "exp": exp}, separators=(",", ":")).encode().hex()
    sig = hmac.new(auth_core._secret_key(), payload.encode(), hashlib.sha256).hexdigest()
    tok = f"{payload}.{sig}"
    assert auth_core._validar_token(tok) is not None
    relogio["t"] += 3 * 3600
    assert auth_core._validar_token(tok) is None


def test_uso_renova_o_token(relogio, monkeypatch):
    import streamlit as st
    estado = {"_kit_tok_gravar": "velho", "usuario_logado": "maria", "nivel_acesso": "gestor"}
    monkeypatch.setattr(st, "session_state", estado)
    auth_core._renovar_token_se_antigo()
    tok1 = estado["_kit_tok_gravar"]
    assert tok1 != "velho"
    relogio["t"] += 60               # menos de 5 min: mantém
    auth_core._renovar_token_se_antigo()
    assert estado["_kit_tok_gravar"] == tok1
    relogio["t"] += 5 * 60           # passou de 5 min: renova com a hora nova
    auth_core._renovar_token_se_antigo()
    assert estado["_kit_tok_gravar"] != tok1
    relogio["t"] += 110 * 60         # 110 min após a última renovação → ainda vale
    assert auth_core._validar_token(estado["_kit_tok_gravar"]) is not None


# ── "Lembrar por 30 dias" ────────────────────────────────────────────────────

def test_lembrar_vale_30_dias_sem_cair_por_inatividade(relogio):
    tok = auth_core._gerar_token("maria", "gestor", lembrar=True)
    relogio["t"] += 29 * 86400            # 29 dias sem abrir o sistema
    assert auth_core._validar_token(tok)["u"] == "maria"
    relogio["t"] += 2 * 86400             # passou dos 30 dias
    assert auth_core._validar_token(tok) is None


def test_sem_lembrar_continua_8h_e_120min(relogio):
    tok = auth_core._gerar_token("maria", "gestor")
    relogio["t"] += 121 * 60
    assert auth_core._validar_token(tok) is None


def test_lembrar_nao_renova_nem_expira_a_aba_parada(relogio, monkeypatch):
    import streamlit as st
    from datetime import datetime
    tok = auth_core._gerar_token("maria", "gestor", lembrar=True)
    estado = {"autenticado": True, "usuario_logado": "maria", "nivel_acesso": "gestor",
              "_kit_lembrar": True, "_kit_tok_gravar": tok,
              "_kit_last_active": datetime.now().timestamp() - 5 * 3600}   # aba parada 5 h
    monkeypatch.setattr(st, "session_state", estado)
    assert auth_core.esta_autenticado() is True
    assert estado["_kit_tok_gravar"] == tok   # os 30 dias contam do login


def test_restaurar_lembrado_mantem_o_token_original(relogio, monkeypatch):
    import streamlit as st
    tok = auth_core._gerar_token("maria", "gestor", lembrar=True)
    relogio["t"] += 10 * 86400
    estado = {}
    monkeypatch.setattr(st, "session_state", estado)
    monkeypatch.setattr(st, "query_params", {"_kit_tok": tok})
    assert auth_core._restaurar_sessao_do_token() is True
    assert estado["_kit_lembrar"] is True and estado["_kit_tok_gravar"] == tok


def test_logout_esquece_o_lembrar(monkeypatch):
    import streamlit as st
    estado = {"autenticado": True, "usuario_logado": "maria", "_kit_lembrar": True}
    monkeypatch.setattr(st, "session_state", estado)
    monkeypatch.setattr(st, "query_params", {})
    monkeypatch.setattr(auth_core, "_apagar_cookie", lambda: None)
    monkeypatch.setattr(auth_core, "_registrar_acesso", lambda *a, **k: None)
    auth_core.logout()
    assert "_kit_lembrar" not in estado and "autenticado" not in estado
