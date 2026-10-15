"""Assinatura gov.br (fluxo manual): pendente → PDF assinado conferido → arquivado."""
import datetime as dt
import sqlite3
from contextlib import contextmanager

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7
from cryptography.x509.oid import NameOID

from utils import assinaturas as A

CPF_MARIA = "52998224725"
ORIGINAL = b"%PDF-1.4\n1 0 obj <</Type/Catalog>> endobj\ntrailer <</Root 1 0 R>>\n%%EOF\n"


def _certificados(cn: str, emissor: str = "AC Final do Governo Federal do Brasil v1"):
    agora = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    k_ac = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome_ac = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, emissor)])
    ac = (x509.CertificateBuilder().subject_name(nome_ac).issuer_name(nome_ac)
          .public_key(k_ac.public_key()).serial_number(1).not_valid_before(agora)
          .not_valid_after(agora + dt.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .sign(k_ac, hashes.SHA256()))
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    folha = (x509.CertificateBuilder()
             .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
             .issuer_name(nome_ac).public_key(k.public_key()).serial_number(2)
             .not_valid_before(agora).not_valid_after(agora + dt.timedelta(days=365))
             .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
             .sign(k_ac, hashes.SHA256()))
    return folha, k, ac


def assinar(pdf: bytes, cn: str = f"MARIA SILVA:{CPF_MARIA}", adulterar: bool = False) -> bytes:
    """PDF com assinatura PAdES-like em atualização incremental (como o assinador do ITI)."""
    cert, chave, ac = _certificados(cn)
    tam_hex = 16000
    inicio = pdf + b"2 0 obj <</Type/Sig/ByteRange [0000000000 0000000000 0000000000 0000000000] /Contents "
    b = len(inicio)
    fim = b" >> endobj\n%%EOF\n"
    c = b + tam_hex + 2
    d = len(fim)
    faixa = f"[{0:010d} {b:010d} {c:010d} {d:010d}]".encode()
    inicio = inicio.replace(b"[0000000000 0000000000 0000000000 0000000000]", faixa)
    conteudo = inicio + fim
    der = (pkcs7.PKCS7SignatureBuilder().set_data(conteudo)
           .add_signer(cert, chave, hashes.SHA256()).add_certificate(ac)
           .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary]))
    hexa = der.hex().encode().ljust(tam_hex, b"0")
    assinado = inicio + b"<" + hexa + b">" + fim
    if adulterar:
        assinado = assinado.replace(b"/Catalog", b"/Catalgo")
    return assinado


@pytest.fixture
def banco(monkeypatch):
    from utils.migrations import migrar_para_4_17
    c = sqlite3.connect(":memory:", check_same_thread=False)  # AppTest roda em outra thread
    c.executescript(f"""
        CREATE TABLE schema_version (versao TEXT PRIMARY KEY, data_aplicacao TIMESTAMP);
        INSERT INTO schema_version (versao) VALUES ('4.16');
        CREATE TABLE funcionarios (nome TEXT, cpf TEXT, telefone TEXT);
        INSERT INTO funcionarios VALUES ('MARIA SILVA', '{CPF_MARIA}', '(44) 99999-0000');
    """)
    migrar_para_4_17(c)

    @contextmanager
    def _fake():
        yield c

    monkeypatch.setattr(A, "get_connection", _fake)
    import utils.cpf_cripto as cc
    monkeypatch.setattr(cc, "decifrar_cpf", lambda v: v)
    arquivados = []
    monkeypatch.setattr(A, "_arquivar", lambda item, pdf, usuario: arquivados.append(item["tipo"]))
    monkeypatch.setattr(A, "_auditar", lambda *a: None)
    from types import SimpleNamespace
    yield SimpleNamespace(execute=c.execute, arquivados=arquivados)
    c.close()


def test_migracao(banco):
    assert banco.execute("SELECT 1 FROM schema_version WHERE versao='4.17'").fetchone()


def test_pendente_sem_duplicar_e_so_pdf(banco):
    i1 = A.registrar_pendente("contrato", "MARIA SILVA", "Contrato", "c.pdf", ORIGINAL, "rh")
    i2 = A.registrar_pendente("contrato", "MARIA SILVA", "Contrato", "c.pdf", ORIGINAL, "rh")
    assert i1 == i2 > 0
    assert [d["status"] for d in A.listar()] == ["pendente"]
    with pytest.raises(ValueError):
        A.registrar_pendente("contrato", "MARIA SILVA", "x", "x.pdf", b"nao e pdf")
    with pytest.raises(ValueError):
        A.registrar_pendente("xyz", "MARIA SILVA", "x", "x.pdf", ORIGINAL)


def test_le_nome_cpf_e_emissor_govbr():
    an = A.analisar_pdf_assinado(assinar(ORIGINAL))
    assert an["assinado"]
    a = an["assinaturas"][0]
    assert (a["nome"], a["cpf"], a["govbr"]) == ("MARIA SILVA", CPF_MARIA, True)
    assert a["integridade"] and a["cobre_arquivo_todo"]


def test_pdf_sem_assinatura_e_alterado():
    assert not A.analisar_pdf_assinado(ORIGINAL)["assinado"]
    an = A.analisar_pdf_assinado(assinar(ORIGINAL, adulterar=True))
    assert an["assinado"] and not an["assinaturas"][0]["integridade"]


def test_conclui_quando_tudo_confere(banco):
    doc = A.registrar_pendente("os_nr01", "MARIA SILVA", "OS NR-01", "os.pdf", ORIGINAL)
    res = A.conferir(doc, assinar(ORIGINAL))
    assert res["ok"] and res["cpf_confere"] and res["mesmo_documento"]
    r = A.concluir(doc, assinar(ORIGINAL), "rh")
    assert r["ok"]
    d = A.listar()[0]
    assert d["status"] == "assinado" and d["signatario_cpf"] == CPF_MARIA and d["cpf_confere"] == 1
    assert A.obter_pdf(doc, assinado=True).startswith(ORIGINAL)
    assert banco.arquivados == ["os_nr01"]


def test_cpf_de_outra_pessoa_exige_confirmacao(banco):
    doc = A.registrar_pendente("advertencia", "MARIA SILVA", "Advertência", "a.pdf", ORIGINAL)
    assinado = assinar(ORIGINAL, cn="JOAO SOUZA:11144477735")
    r = A.concluir(doc, assinado, "rh")
    assert not r["ok"] and "O CPF do certificado não é o do funcionário." in r["conferencia"]["problemas"]
    assert A.listar()[0]["status"] == "pendente"
    assert A.concluir(doc, assinado, "rh", confirmar_pendencias=True)["ok"]
    assert A.listar()[0]["cpf_confere"] == 0


def test_sem_assinatura_nunca_conclui(banco):
    doc = A.registrar_pendente("recibo_epi", "MARIA SILVA", "EPI", "e.pdf", ORIGINAL)
    r = A.concluir(doc, ORIGINAL, "rh", confirmar_pendencias=True)
    assert not r["ok"] and "Nenhuma assinatura" in r["erro"]


def test_documento_diferente_e_avisado(banco):
    doc = A.registrar_pendente("contrato", "MARIA SILVA", "Contrato", "c.pdf", ORIGINAL)
    outro = ORIGINAL.replace(b"Catalog", b"Catalog/X 1")
    res = A.conferir(doc, assinar(outro))
    assert not res["mesmo_documento"] and not res["ok"]


def test_cancelar(banco):
    doc = A.registrar_pendente("contrato", "MARIA SILVA", "Contrato", "c.pdf", ORIGINAL)
    assert A.cancelar(doc, "rh", "gerado errado")
    assert A.listar()[0]["status"] == "cancelado"


def test_instrucoes_e_telefone(banco):
    txt = A.instrucoes_funcionario("MARIA SILVA", "Contrato de trabalho")
    assert "Maria" in txt and A.URL_ASSINADOR in txt
    assert A.telefone_funcionario("MARIA SILVA") == "44999990000"


def test_botao_registra_mesmo_dentro_de_if_button(banco, monkeypatch):
    """Nas telas o PDF só aparece dentro de `if st.button(...)`: o clique no
    'Enviar para assinatura' precisa funcionar mesmo sem o botão ser redesenhado."""
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    from streamlit.testing.v1 import AppTest

    import utils.assinaturas_ui as ui
    import streamlit as st_real
    monkeypatch.setattr(ui, "st", st_real)
    script = (
        "import streamlit as st\n"
        "from utils.assinaturas import botao_enviar_assinatura\n"
        "if st.button('Gerar', key='gerar'):\n"
        f"    botao_enviar_assinatura('contrato', 'MARIA SILVA', 'Contrato', 'c.pdf', {ORIGINAL!r}, key='assinar')\n"
    )
    at = AppTest.from_string(script, default_timeout=60)
    at.run()
    at.button(key="gerar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="assinar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert [d["funcionario"] for d in A.listar("pendente")] == ["MARIA SILVA"]


def test_tela_abre(banco, monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real
    _streamlit_real(monkeypatch)
    from streamlit.testing.v1 import AppTest
    import utils.assinaturas_ui as ui
    import streamlit as st_real
    monkeypatch.setattr(ui, "st", st_real)
    A.registrar_pendente("contrato", "MARIA SILVA", "Contrato de trabalho", "c.pdf", ORIGINAL)
    at = AppTest.from_string("from utils.assinaturas import aba_assinaturas\naba_assinaturas()\n",
                             default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.get("link_button")[0].proto.url.startswith("https://wa.me/5544999990000?text=")
