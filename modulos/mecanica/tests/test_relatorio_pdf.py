"""Relatório de estoque em PDF."""
import pytest
from streamlit.testing.v1 import AppTest

import relatorio_pdf
from estoque_logica import calcular_reposicao, curva_abc


def _texto_pdf(dados):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open(stream=dados, filetype="pdf")
    return doc.page_count, "\n".join(p.get_text() for p in doc)


def _completo(banco, **extra):
    pecas = banco.obter_pecas()
    movs = banco.obter_movimentacoes()
    saidas = movs[movs["Tipo"].isin([banco.SAIDA, banco.SAIDA_OS]) & (movs["Estornado"] == 0)]
    return relatorio_pdf.gerar_relatorio_estoque(
        pecas, secoes=list(relatorio_pdf.SECOES), empresa="Oficina Kitagawa", usuario="Ana", gerado_em="03/10/2026 10:00",
        reposicao=calcular_reposicao(pecas, banco.consumo_por_peca(90), banco.obter_fornecedores()),
        movimentacoes=movs, abc=curva_abc(saidas), **extra,
    )


def test_relatorio_completo_tem_todas_as_secoes(banco):
    dados = _completo(banco)
    assert dados[:5] == b"%PDF-"
    paginas, texto = _texto_pdf(dados)
    assert paginas >= 5
    for trecho in ("Resumo geral", "Posição do estoque", "O que comprar (reposição)", "Movimentações dos últimos 90 dias",
                   "Curva ABC", "Folha de inventário", "Oficina Kitagawa", "Gerado por Ana", "R$", "AXE24510",
                   "Filtro de Óleo do Motor", f"Página 1 de {paginas}"):
        assert trecho in texto, trecho
    assert "🔴" not in texto and "🟡" not in texto  # emojis viram cor


def test_inventario_com_e_sem_saldo(banco):
    pecas = banco.obter_pecas()
    sem = relatorio_pdf.gerar_relatorio_estoque(pecas, secoes=["inventario"])
    com = relatorio_pdf.gerar_relatorio_estoque(pecas, secoes=["inventario"], inventario_com_saldo=True)
    _, texto_sem = _texto_pdf(sem)
    _, texto_com = _texto_pdf(com)
    assert "contagem às cegas" in texto_sem and "contagem às cegas" not in texto_com
    saldo_axe = str(int(pecas.set_index("Codigo").loc["PAR-SAP", "Quantidade_Atual"]))
    assert "Contado por" in texto_sem and saldo_axe in texto_com


def test_sem_pecas_e_sem_secoes(banco):
    vazio = banco.obter_pecas().iloc[0:0]
    dados = relatorio_pdf.gerar_relatorio_estoque(vazio, secoes=["resumo", "posicao", "reposicao", "movimentacoes", "abc", "inventario"])
    assert dados[:5] == b"%PDF-"
    with pytest.raises(ValueError):
        relatorio_pdf.gerar_relatorio_estoque(vazio, secoes=[])


def test_funciona_sem_fonte_unicode(banco, monkeypatch):
    monkeypatch.setattr(relatorio_pdf, "_PASTA_FONTES", "nao-existe")
    dados = _completo(banco)
    assert dados[:5] == b"%PDF-"
    _, texto = _texto_pdf(dados)
    assert "Posição do estoque" in texto  # acentos latin-1 continuam


@pytest.mark.parametrize("agrupar", ["categoria", "localizacao", "nenhum"])
def test_agrupamentos(banco, agrupar):
    dados = relatorio_pdf.gerar_relatorio_estoque(banco.obter_pecas(), secoes=["posicao"], agrupar_por=agrupar)
    _, texto = _texto_pdf(dados)
    assert "TOTAL" in texto
    if agrupar == "categoria":
        assert "Filtros  ·" in texto or "Filtros ·" in texto


def test_textos_longos_sao_cortados():
    pdf = relatorio_pdf.RelatorioPDF("Teste")
    pdf.add_page()
    pdf.fonte_(9)
    cortado = pdf.caber("Nome de peça extremamente comprido " * 10, 30)
    assert cortado.endswith("…") and pdf.get_string_width(cortado) <= 30
    assert pdf.t("🔧 Em Manutenção") == "Em Manutenção"


def test_tela_relatorios_gera_pdf(banco):
    at = AppTest.from_string("import estoque\nestoque.pagina_relatorios()\n", default_timeout=60).run()
    assert not at.exception
    at.button(key="pdf_gerar").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["_pdf_estoque"][:5] == b"%PDF-"


def test_consulta_gera_pdf_da_lista(banco):
    at = AppTest.from_string("import estoque\nestoque.pagina_consultar()\n", default_timeout=60).run()
    at.text_input(key="consulta_busca").input("filtro")
    at.run()
    at.button(key="consulta_pdf").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    _, texto = _texto_pdf(at.session_state["_pdf_consulta"])
    assert "busca: filtro" in texto and "Filtro de Óleo do Motor" in texto and "Bateria" not in texto
