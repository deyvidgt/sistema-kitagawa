"""Fotos das peças: gravação no banco, busca automática (internet simulada) e a ficha/diálogo."""
import io

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest


def _png(cor="red", tamanho=(1200, 800)):
    saida = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(saida, format="PNG")
    return saida.getvalue()


@pytest.fixture
def ip(banco):
    import imagens_pecas

    imagens_pecas._registro.clear()
    return imagens_pecas


@pytest.fixture
def internet(ip, monkeypatch):
    """Internet falsa: a busca devolve 2 candidatas; só a 2ª baixa."""
    buscas = []
    monkeypatch.delenv("KITAGAWA_SEM_BUSCA_IMAGENS", raising=False)
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setattr(ip, "DDGS_AVAILABLE", True)
    monkeypatch.setattr(ip, "DDGS", object())

    def buscar(termo, quantidade=6):
        buscas.append(termo)
        return [{"image": "http://quebrada/x.jpg", "thumbnail": ""},
                {"image": "http://boa/y.png", "thumbnail": "http://boa/t.jpg"}]

    monkeypatch.setattr(ip, "buscar_candidatas", buscar)
    monkeypatch.setattr(ip, "baixar_jpeg", lambda url, timeout=6: ip.para_jpeg(_png()) if "boa" in url else None)
    return buscas


def test_para_jpeg_reduz_para_600px(ip):
    jpeg = ip.para_jpeg(_png())
    imagem = Image.open(io.BytesIO(jpeg))
    assert imagem.format == "JPEG" and max(imagem.size) == 600


def test_para_jpeg_recusa_arquivo_que_nao_e_imagem(ip):
    with pytest.raises(Exception):
        ip.para_jpeg(b"nao sou imagem")


def test_salvar_e_ler_foto(ip):
    jpeg = ip.para_jpeg(_png())
    assert ip.obter_registro("AXE24510") is None
    ip.salvar_imagem("axe24510", jpeg, ip.ENVIADA, confirmada=True)
    reg = ip.obter_registro("AXE24510")
    assert reg["Imagem"] == jpeg and reg["Origem"] == ip.ENVIADA and reg["Confirmada"] == 1


def test_termo_busca_usa_marca_modelo_e_nome(ip):
    assert ip.termo_busca({"Nome": "Filtro de óleo", "Marca": "Donaldson", "Modelo_Medidas": "P550425"}) == \
        "Donaldson P550425 Filtro de óleo"
    assert ip.termo_busca({"Nome": "Correia", "Marca": "", "Modelo_Medidas": None}) == "Correia"


def test_sem_internet_nos_testes_e_no_modo_demo(ip, monkeypatch):
    assert not ip.busca_web_permitida()  # o conftest bloqueia
    monkeypatch.delenv("KITAGAWA_SEM_BUSCA_IMAGENS")
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    assert not ip.busca_web_permitida()
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro"}) is False
    assert ip.obter_registro("AXE24510") is None


def test_busca_automatica_grava_a_primeira_que_baixar(ip, internet):
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro", "Marca": "Donaldson"}) is True
    reg = ip.obter_registro("AXE24510")
    assert reg["Imagem"] and reg["Origem"] == ip.WEB and reg["Url_Fonte"] == "http://boa/y.png"
    assert not reg["Confirmada"]
    assert internet == ["Donaldson Filtro"]
    # já tem registro: não busca de novo
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro"}) is False
    assert len(internet) == 1


def test_sem_foto_encontrada_nao_busca_de_novo(ip, internet, monkeypatch):
    monkeypatch.setattr(ip, "baixar_jpeg", lambda url, timeout=6: None)
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro", "Marca": "X"}) is False
    reg = ip.obter_registro("AXE24510")
    assert reg["Origem"] == ip.NAO_ENCONTRADA and reg["Imagem"] is None
    assert internet == ["X Filtro"]
    ip.buscar_automatica("AXE24510", {"Nome": "Filtro"})
    assert len(internet) == 1


def test_busca_em_segundo_plano(ip, internet):
    import threading

    ip.buscar_em_segundo_plano([{"Codigo": "AXE24510", "Nome": "Filtro"}])
    for t in threading.enumerate():
        if t.name == "fotos_pecas":
            t.join(timeout=30)
    assert ip.obter_registro("AXE24510")["Imagem"]


def test_excluir_peca_apaga_a_foto(ip):
    import database

    database.cadastrar_peca({"Codigo": "FOTO-1", "Nome": "Peça com foto"})
    ip.salvar_imagem("FOTO-1", ip.para_jpeg(_png()), ip.ENVIADA)
    database.excluir_peca_definitivo("FOTO-1")
    ip._registro.clear()
    assert ip.obter_registro("FOTO-1") is None


def _ficha(codigo):
    return AppTest.from_string(
        f"import telas_consulta\ntelas_consulta.ficha_peca({codigo!r})\n", default_timeout=60).run()


def test_ficha_mostra_a_foto(ip):
    ip.salvar_imagem("AXE24510", ip.para_jpeg(_png()), ip.WEB)
    at = _ficha("AXE24510")
    assert not at.exception, [e.value for e in at.exception]
    assert "confira" in str(at.get("image")[0].proto)


def test_ficha_busca_foto_na_primeira_abertura(ip, internet):
    at = _ficha("AXE24510")
    assert not at.exception, [e.value for e in at.exception]
    assert ip.obter_registro("AXE24510")["Imagem"]
    assert at.get("image")


def test_dialogo_foto_abre_sem_internet(ip):
    at = AppTest.from_string(
        "import telas_consulta\ntelas_consulta.dialogo_foto_peca('AXE24510')\n", default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("não está disponível" in i.value for i in at.info)  # sem internet nos testes
    assert at.toggle(key="foto_camera_on_AXE24510").value is False  # câmera só quando pedida


def test_chave_por_nome_ignora_espacos_e_caixa(ip):
    assert ip.chave_por_nome("  filtro   de  Óleo ") == ip.chave_por_nome("FILTRO DE ÓLEO") == "NOME:FILTRO DE ÓLEO"


def _os_com_peca(selecionada=None, nome=None):
    at = AppTest.from_string("import oficina\noficina.pagina_ordens_servico()\n", default_timeout=60).run()
    if selecionada:
        at.selectbox(key="peca_estoque_sel").set_value(selecionada)
    if nome:
        at.text_input(key="nome_peca_input").input(nome)
    next(b for b in at.button if "Adicionar Peça" in b.label).click()
    return at.run()


def test_os_mostra_foto_da_peca_do_estoque(ip):
    ip.salvar_imagem("AXE24510", ip.para_jpeg(_png()), ip.ENVIADA, confirmada=True)
    at = _os_com_peca(selecionada="AXE24510")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Foto enviada" in str(i.proto) for i in at.get("image"))


def test_os_nome_sem_cadastro_guarda_foto_no_banco(ip, internet):
    at = _os_com_peca(nome="Mangueira hidráulica 3/4")
    assert not at.exception, [e.value for e in at.exception]
    reg = ip.obter_registro(ip.chave_por_nome("mangueira hidráulica 3/4"))
    assert reg["Imagem"] and reg["Origem"] == ip.WEB
    assert at.get("image")
    # 2ª vez vem do banco, sem buscar de novo
    buscas = len(internet)
    _os_com_peca(nome="MANGUEIRA  HIDRÁULICA 3/4")
    assert len(internet) == buscas


@pytest.fixture
def ddgs_real(ip, monkeypatch):
    """Usa o buscar_candidatas de verdade com um DDGS falso: `estado['falhar']` simula rede caída/limite."""
    estado = {"falhar": True, "buscas": 0}

    class _DDGS:
        def __enter__(self):
            estado["buscas"] += 1
            if estado["falhar"]:
                raise RuntimeError("202 Ratelimit")
            return self

        def __exit__(self, *a):
            return False

        def images(self, termo, **kw):
            return [{"image": "http://boa/y.png", "thumbnail": ""}]

    monkeypatch.delenv("KITAGAWA_SEM_BUSCA_IMAGENS", raising=False)
    monkeypatch.delenv("KITAGAWA_DEMO", raising=False)
    monkeypatch.setattr(ip, "DDGS_AVAILABLE", True)
    monkeypatch.setattr(ip, "DDGS", _DDGS)
    monkeypatch.setattr(ip, "_ultima_falha", 0.0)
    monkeypatch.setattr(ip, "baixar_jpeg", lambda url, timeout=6: ip.para_jpeg(_png()) if "boa" in url else None)
    return estado


def test_busca_com_falha_nao_marca_sem_foto_e_pausa(ip, ddgs_real, monkeypatch):
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro", "Marca": "X"}) is False
    ip._registro.clear()
    assert ip.obter_registro("AXE24510") is None  # nada gravado: será tentada de novo
    assert ddgs_real["buscas"] == 2  # termo completo + só o nome
    # pausada: a próxima peça nem consulta a internet
    ddgs_real["falhar"] = False
    assert ip.buscar_automatica("BXE1", {"Nome": "Correia"}) is False
    assert ddgs_real["buscas"] == 2
    # passada a pausa, busca e grava
    monkeypatch.setattr(ip, "_ultima_falha", ip._ultima_falha - ip.PAUSA_APOS_FALHA_S - 1)
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro", "Marca": "X"}) is True
    assert ip.obter_registro("AXE24510")["Origem"] == ip.WEB


def test_busca_ok_sem_foto_que_baixe_continua_marcando(ip, ddgs_real, monkeypatch):
    ddgs_real["falhar"] = False
    monkeypatch.setattr(ip, "baixar_jpeg", lambda url, timeout=6: None)
    assert ip.buscar_automatica("AXE24510", {"Nome": "Filtro"}) is False
    assert ip.obter_registro("AXE24510")["Origem"] == ip.NAO_ENCONTRADA


def test_importacao_com_internet_fora_nao_marca_nenhuma(ip, ddgs_real):
    import threading

    pecas = [{"Codigo": f"P{i}", "Nome": f"Peça {i}"} for i in range(3)]
    ip.buscar_em_segundo_plano(pecas)
    for t in threading.enumerate():
        if t.name == "fotos_pecas":
            t.join(timeout=30)
    ip._registro.clear()
    assert all(ip.obter_registro(p["Codigo"]) is None for p in pecas)
    assert ddgs_real["buscas"] == 2  # só a 1ª peça tentou; as outras esperam a pausa
