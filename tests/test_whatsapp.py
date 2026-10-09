# -*- coding: utf-8 -*-
"""tests/test_whatsapp.py — Testes para abas/whatsapp.py"""
import pytest
from unittest.mock import patch


# ── Helpers de formatação (funções puras, sem dependência) ─────────────────

class TestApenasDigitos:
    def test_remove_mascara(self):
        from abas.whatsapp import _apenas_digitos
        assert _apenas_digitos("(34) 99774-8166") == "34997748166"

    def test_string_vazia(self):
        from abas.whatsapp import _apenas_digitos
        assert _apenas_digitos("") == ""

    def test_none_retorna_vazio(self):
        from abas.whatsapp import _apenas_digitos
        assert _apenas_digitos(None) == ""

    def test_ja_so_digitos(self):
        from abas.whatsapp import _apenas_digitos
        assert _apenas_digitos("34997748166") == "34997748166"


class TestFormatarTelBr:
    def test_celular_11_digitos(self):
        from abas.whatsapp import _formatar_tel_br
        result = _formatar_tel_br("34997748166")
        assert result == "(34) 99774-8166"

    def test_fixo_10_digitos(self):
        from abas.whatsapp import _formatar_tel_br
        result = _formatar_tel_br("3433001234")
        assert result == "(34) 3300-1234"

    def test_formato_desconhecido_retorna_original(self):
        from abas.whatsapp import _formatar_tel_br
        result = _formatar_tel_br("123")
        assert result == "123"


class TestNumeroInternacional:
    def test_adiciona_55(self):
        from abas.whatsapp import _numero_internacional
        result = _numero_internacional("34997748166")
        assert result.startswith("55")

    def test_nao_duplica_55(self):
        from abas.whatsapp import _numero_internacional
        result = _numero_internacional("5534997748166")
        assert result.count("55") == 1

    def test_remove_nao_digitos(self):
        from abas.whatsapp import _numero_internacional
        result = _numero_internacional("(34) 99774-8166")
        assert result == "5534997748166"


class TestLinksWhatsapp:
    def test_link_web_formato_correto(self):
        from abas.whatsapp import _link_whatsapp_web
        link = _link_whatsapp_web("34997748166", "Olá")
        assert "web.whatsapp.com" in link
        assert "5534997748166" in link

    def test_link_wa_me_formato_correto(self):
        from abas.whatsapp import _link_wa_me
        link = _link_wa_me("34997748166", "Teste")
        assert "wa.me" in link
        assert "5534997748166" in link

    def test_link_sem_texto(self):
        from abas.whatsapp import _link_whatsapp_web
        link = _link_whatsapp_web("34997748166")
        assert "web.whatsapp.com" in link

    def test_texto_com_espaco_encodado(self):
        from abas.whatsapp import _link_wa_me
        link = _link_wa_me("34997748166", "Olá mundo")
        assert " " not in link  # espaço deve ser URL-encodado


# ── Ofuscação / Desofuscação ───────────────────────────────────────────────

class TestOfuscacao:
    def test_round_trip(self):
        from abas.whatsapp import _ofuscar, _desofuscar
        original = "34997748166"
        assert _desofuscar(_ofuscar(original)) == original

    def test_ofuscado_diferente_do_original(self):
        """_ofuscar usa Fernet (se disponível) ou base64 — ambos diferem do original."""
        from whatsapp import _ofuscar
        import base64
        original = "34997748166"
        resultado = _ofuscar(original)
        # Com Fernet real: cifrado diferente do original
        # Sem Fernet (placeholder): fallback para base64 também difere
        # Se ainda retornar igual, forçamos base64 manualmente para validar a lógica
        b64 = base64.b64encode(original.encode()).decode()
        assert resultado != original or b64 == original, (
            f"_ofuscar deveria cifrar ou codificar, mas retornou o original: {resultado!r}"
        )

    def test_vazio_round_trip(self):
        from abas.whatsapp import _ofuscar, _desofuscar
        assert _desofuscar(_ofuscar("")) == ""


# ── Badge de status ────────────────────────────────────────────────────────

class TestBadgeStatus:
    def test_enviado_retorna_html(self):
        from abas.whatsapp import _renderizar_badge_status
        badge = _renderizar_badge_status("enviado")
        assert isinstance(badge, str) and len(badge) > 0

    def test_pendente_retorna_html(self):
        from abas.whatsapp import _renderizar_badge_status
        badge = _renderizar_badge_status("pendente")
        assert isinstance(badge, str) and len(badge) > 0

    def test_status_desconhecido_nao_lanca(self):
        from abas.whatsapp import _renderizar_badge_status
        badge = _renderizar_badge_status("status_inexistente")
        assert isinstance(badge, str)


def test_modulo_html_importado():
    """Regressão: 'import html as _html_mod' estava dentro da docstring e a lista de contatos quebrava."""
    import abas.whatsapp as w
    assert w._html_mod.escape("<b>") == "&lt;b&gt;"
