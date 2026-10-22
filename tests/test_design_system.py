"""Design system: tema nativo (config.toml) e componentes de utils/ui_estilo.py."""
import tomllib
import types
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parent.parent

# Chaves do design system que o "Salvar como padrão" precisa preservar
_CHAVES_DS = [
    "font", "codeFont", "headingFontSizes", "headingFontWeights", "metricValueFontSize",
    "baseRadius", "buttonRadius", "greenColor", "orangeColor", "redColor", "blueColor",
    "chartCategoricalColors",
]


def _config_versionado() -> dict:
    return tomllib.loads((_RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]


def _tema_salvo(tema: str) -> dict:
    from abas import configuracoes_tema as ct
    base, primary, bg, bg2, text = ct._TEMA_CONFIG_MAP[tema]
    toml = ct._CONFIG_TOML_TEMPLATE.format(
        base=base, primary=primary, bg=bg, bg2=bg2, text=text, **ct._STATUS_NATIVO[base])
    return tomllib.loads(toml)["theme"]


def test_config_toml_usa_inter_e_so_opcoes_validas_do_streamlit():
    from streamlit import config
    tema = _config_versionado()
    assert tema["font"].startswith("Inter:https://fonts.googleapis.com/")
    for chave in tema:
        assert f"theme.{chave}" in config._config_options_template, chave


def test_salvar_tema_claro_reproduz_o_config_versionado():
    """Salvar o tema Claro como padrão não pode apagar nem mudar o design system."""
    versionado, salvo = _config_versionado(), _tema_salvo("🌞 Claro")
    for chave in _CHAVES_DS + ["base", "primaryColor", "backgroundColor",
                               "secondaryBackgroundColor", "textColor"]:
        assert salvo[chave] == versionado[chave], chave


@pytest.mark.parametrize("tema", ["🌙 Escuro", "🌿 Kitagawa Verde", "🌊 Oceano", "🖤 Midnight",
                                  "🏭 Kitagawa Azul", "☕ Solarized", "🌅 Pôr do Sol"])
def test_todos_os_temas_salvos_levam_o_design_system(tema):
    salvo = _tema_salvo(tema)
    assert all(chave in salvo for chave in _CHAVES_DS)
    assert salvo["greenColor"] == ("#22c55e" if salvo["base"] == "dark" else "#16a34a")


@pytest.fixture
def ue(monkeypatch):
    import utils.ui_estilo as modulo
    criados = []

    class _Box:
        def __init__(self, **kw):
            self.kw, self.textos = kw, []
            criados.append(self)

        def markdown(self, texto, **kw):
            self.textos.append(texto)

    markdowns = []
    monkeypatch.setattr(modulo, "st", types.SimpleNamespace(
        session_state={}, container=lambda **kw: _Box(**kw),
        markdown=lambda html, **kw: markdowns.append(html)))
    return types.SimpleNamespace(m=modulo, criados=criados, markdowns=markdowns)


def test_caixa_neutra_com_titulo(ue):
    ue.m.caixa(":material/badge: Dados pessoais")
    box = ue.criados[0]
    assert box.kw == {"border": True, "key": "kitcx_neutra_1"}
    assert box.textos == ["**:material/badge: Dados pessoais**"]


def test_caixa_variante_ganha_chave_unica_na_execucao(ue):
    ue.m.caixa(variante="alerta")
    ue.m.caixa(variante="alerta")
    ue.m.caixa(variante="perigo")
    assert [b.kw["key"] for b in ue.criados] == ["kitcx_alerta_1", "kitcx_alerta_2", "kitcx_perigo_3"]
    assert ue.criados[0].textos == []


def test_caixa_variante_invalida(ue):
    with pytest.raises(ValueError):
        ue.m.caixa(variante="azul")


def test_css_cobre_todas_as_variantes_da_caixa():
    import utils.ui_estilo as modulo
    for v in modulo._VARIANTES_CAIXA:
        assert f'[class*="st-key-kitcx_{v}_"]' in modulo._KIT_COMPONENTS


def test_cabecalho_e_card_aceitam_icone_material_e_emoji(ue):
    ue.m.cabecalho_pagina("Funcionários", icone=":material/badge:")
    ue.m.cabecalho_pagina("Férias", icone="🏖️")
    ue.m.card_metrica("Ativos", "37", icone=":material/group:")
    assert '<span class="kit-icone">badge</span> Funcionários' in ue.markdowns[0]
    assert "<h1>🏖️ Férias</h1>" in ue.markdowns[1]
    assert '<span class="kit-icone">group</span>' in ue.markdowns[2]


def test_caixa_renderiza_no_streamlit_real():
    from streamlit.testing.v1 import AppTest

    def _app():
        import streamlit as st
        from utils.ui_estilo import caixa
        with caixa("Resumo", variante="destaque"):
            st.write("dentro")
        with caixa():
            st.write("neutra")

    at = AppTest.from_function(_app).run()
    assert not at.exception
    assert [m.value for m in at.markdown] == ["**Resumo**", "dentro", "neutra"]


# ── CSS das telas centralizado em ui_estilo (2026.10.30) ─────────────────────
_TELAS_SEM_STYLE = [
    "app.py", "abas/home_v2.py", "abas/escala.py", "abas/whatsapp.py",
    "utils/atestados.py", "utils/auth_ui.py", "utils/banco_horas_ui.py",
    "utils/decimo_terceiro.py", "utils/epi.py", "utils/ficha_funcionario.py",
    "utils/funcionarios_cadastro.py", "utils/ocorrencias_ui.py", "utils/periodo_empresa.py",
]


@pytest.mark.parametrize("arquivo", _TELAS_SEM_STYLE)
def test_telas_migradas_nao_injetam_style_proprio(arquivo):
    """O CSS dessas telas mora em ui_estilo; a única <style> do app.py é a do balão (st.iframe)."""
    texto = (_RAIZ / arquivo).read_text(encoding="utf-8")
    esperado = 1 if arquivo == "app.py" else 0
    assert texto.count("<style") == esperado, arquivo


def test_menu_ordem_saiu_de_configuracoes_tema():
    texto = (_RAIZ / "abas" / "configuracoes_tema.py").read_text(encoding="utf-8")
    assert "_CSS_MENU_ORDEM" not in texto
    assert 'aplicar_css("menu_ordem")' in texto


def test_blocos_css_das_telas_existem():
    from utils import ui_estilo as m
    assert set(m._CSS_TELAS) == {
        "app_layout", "busca_sidebar", "menu_lateral", "home_v2", "menu_ordem", "escala_tabela",
        "abas_grandes", "abas_grandes_epi", "ficha_p360", "cadastro_ficha",
    }
    for nome, css in m._CSS_TELAS.items():
        assert css.strip().startswith("<style>") and css.strip().endswith("</style>"), nome


def test_aplicar_css_injeta_o_bloco_na_pagina_ou_no_container(ue):
    ue.m.aplicar_css("abas_grandes")
    assert ue.markdowns == [ue.m._CSS_TELAS["abas_grandes"]]
    lateral = []
    ue.m.aplicar_css("busca_sidebar", types.SimpleNamespace(markdown=lambda h, **kw: lateral.append(h)))
    assert lateral == [ue.m._CSS_TELAS["busca_sidebar"]]


def test_css_com_valores_da_hora(ue):
    ue.m.aplicar_css_periodo_ativo("#1d74e7", "#0d4fa8")
    ue.m.aplicar_css_periodo_destino({"cor": "#e67e22", "cor_borda": "#a85a12"})
    ue.m.aplicar_css_login_fundo("", "")
    ue.m.aplicar_css_login_botao_tema(True)
    ue.m.aplicar_css_login_botao_tema(False)
    ativo, destino, fundo, claro, escuro = ue.markdowns
    assert 'p[style*="#1d74e7"]' in ativo and "background: #1d74e71f !important;" in ativo
    assert "border-left: 4px solid #a85a12;" in destino
    assert "100% 100% !important;" in fundo
    assert claro == ue.m._CSS_TELA_LOGIN_BTN_TEMA + ue.m._CSS_TELA_LOGIN_CLARO
    assert escuro == ue.m._CSS_TELA_LOGIN_BTN_TEMA
