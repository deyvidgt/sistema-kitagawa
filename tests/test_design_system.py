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
