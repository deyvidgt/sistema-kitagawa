# -*- coding: utf-8 -*-
"""
test_uploads_manager.py
========================
Testes unitários para uploads_manager.py.

Cobre:
  — gerar_nome_aso()                     pura, sem I/O
  — _sanitizar_nome()                    pura
  — pasta_para_tipo()                    mapeamento tipo→pasta
  — garantir_pasta_funcionario()         criação de árvore
  — salvar_no_funcionario()              escrita + anti-colisão
  — salvar_documento_funcionario()       inferência de categoria
  — listar_pasta_funcionario()           listagem por categoria
  — abrir_pasta_funcionario()            smoke (sem abrir janela)
  — garantir_pastas_todos_funcionarios() batch
  — garantir_pastas()                    estrutura global

Executar:
    pytest test_uploads_manager.py -v
"""
import sys
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch


# ── mock streamlit (não é importado diretamente, mas dependências podem puxar) ──
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ── redirect raiz do projeto para tmp_path ───────────────────────────────────
@pytest.fixture()
def raiz(tmp_path, monkeypatch):
    """Redireciona _raiz_projeto() para tmp_path para isolar testes de disco."""
    monkeypatch.setattr("uploads_manager._raiz_projeto", lambda: tmp_path)
    return tmp_path


# ═══════════════════════════════════════════════════════════════════════════════
# gerar_nome_aso — lógica pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestGerarNomeAso:
    """Testa a função gerar_nome_aso para os 17 funcionários reais do PGRTR."""

    def _gerar(self, nome, tipo="ASO Admissional"):
        from uploads_manager import gerar_nome_aso
        return gerar_nome_aso(nome, tipo)

    # Casos dos ASOs anexados (admissional, setembro/2025)
    def test_vitor_adm(self):
        assert self._gerar("Vitor Manoel Maciel de Jesus Barbosa") == "Vitor_ASO_adm.pdf"

    def test_wilhan_adm(self):
        assert self._gerar("Wilhan Silva da Cunha") == "Wilhan_ASO_adm.pdf"

    def test_abelci_adm(self):
        assert self._gerar("Abelci Vieira de Freitas") == "Abelci_ASO_adm.pdf"

    def test_bruno_adm(self):
        assert self._gerar("Bruno Gomes Machado") == "Bruno_ASO_adm.pdf"

    def test_claudinei_adm(self):
        assert self._gerar("Claudinei da Rocha Lima") == "Claudinei_ASO_adm.pdf"

    def test_eros_adm(self):
        assert self._gerar("Eros de Oliveira Silva") == "Eros_ASO_adm.pdf"

    def test_felipe_adm(self):
        assert self._gerar("Felipe de Sousa Dias") == "Felipe_ASO_adm.pdf"

    def test_gersion_adm(self):
        assert self._gerar("Gersion Pedrosa Ferreira") == "Gersion_ASO_adm.pdf"

    def test_idelfonso_adm(self):
        assert self._gerar("Idelfonso Luciano da Silva") == "Idelfonso_ASO_adm.pdf"

    def test_italo_adm(self):
        assert self._gerar("Italo Mathias da Silva") == "Italo_ASO_adm.pdf"

    def test_reginaldo_periodico(self):
        assert self._gerar("Reginaldo dos Santos", "ASO Periódico") == "Reginaldo_ASO_per.pdf"

    def test_thalis_adm(self):
        assert self._gerar("Thalis Junior Faria dos Santos") == "Thalis_ASO_adm.pdf"

    # Sufixos
    def test_sufixo_adm(self):
        assert self._gerar("Ana Paula", "ASO Admissional").endswith("_ASO_adm.pdf")

    def test_sufixo_per(self):
        assert self._gerar("Ana Paula", "ASO Periódico").endswith("_ASO_per.pdf")

    def test_sufixo_dem(self):
        assert self._gerar("Ana Paula", "ASO Demissional").endswith("_ASO_dem.pdf")

    def test_sufixo_ret(self):
        assert self._gerar("Ana Paula", "ASO Retorno ao Trabalho").endswith("_ASO_ret.pdf")

    def test_sufixo_mdf(self):
        assert self._gerar("Ana Paula", "ASO Mudança de Função").endswith("_ASO_mdf.pdf")

    def test_tipo_desconhecido_usa_adm_como_fallback(self):
        # Tipo não mapeado → sufixo padrão "ASO_adm"
        resultado = self._gerar("Maria", "Tipo Inexistente")
        assert resultado.endswith("_ASO_adm.pdf")

    def test_retorna_string(self):
        assert isinstance(self._gerar("Carlos"), str)

    def test_termina_em_pdf(self):
        assert self._gerar("Jose").endswith(".pdf")

    def test_nome_apenas_preposicoes_nao_crasha(self):
        # Extremo: nome patológico
        resultado = self._gerar("de da do")
        assert isinstance(resultado, str)
        assert resultado.endswith(".pdf")


# ═══════════════════════════════════════════════════════════════════════════════
# _sanitizar_nome — lógica pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestSanitizarNome:
    def _san(self, nome):
        from uploads_manager import _sanitizar_nome
        return _sanitizar_nome(nome)

    def test_remove_caracteres_especiais(self):
        resultado = self._san("João/Silva:Lima")
        assert "/" not in resultado
        assert ":" not in resultado

    def test_mantem_espacos_e_hifens(self):
        resultado = self._san("José-Carlos Silva")
        assert "José" in resultado or "Jos" in resultado
        assert "-" in resultado

    def test_strip_espacos_bordas(self):
        assert self._san("  Ana  ").strip() == self._san("  Ana  ")

    def test_nome_simples_inalterado(self):
        assert self._san("Joao") == "Joao"

    def test_retorna_string(self):
        assert isinstance(self._san("X"), str)


# ═══════════════════════════════════════════════════════════════════════════════
# pasta_para_tipo — mapeamento
# ═══════════════════════════════════════════════════════════════════════════════

class TestPastaParaTipo:
    def _pasta(self, tipo):
        from uploads_manager import pasta_para_tipo
        return pasta_para_tipo(tipo)

    def test_aso_admissional_vai_para_pasta_aso(self):
        p = self._pasta("ASO Admissional")
        assert "ASO" in p.name or "admissional" in p.name.lower()

    def test_ficha_epi_vai_para_pasta_epi(self):
        p = self._pasta("Ficha de EPI")
        assert "EPI" in p.name or "epi" in p.name.lower()

    def test_certificado_vai_para_cursos(self):
        p = self._pasta("Certificado de Treinamento")
        assert "CURSOS" in p.name or "CERTIFICADOS" in p.name

    def test_pgrtr_vai_para_pasta_sst(self):
        p = self._pasta("PGRTR")
        assert "PGRTR" in p.name or "PCMSO" in p.name

    def test_tipo_desconhecido_vai_para_documentos_pessoais(self):
        from uploads_manager import pasta_uploads
        p = self._pasta("Tipo Completamente Inexistente")
        assert p == pasta_uploads() / "DOCUMENTOS PESSOAIS"

    def test_pastas_antigas_viram_as_novas(self):
        assert self._pasta("ASO (admissional)").name == "ASO"
        assert self._pasta("CURSOS, CERTIFICADOS").name == "CURSOS NR"
        assert self._pasta("PCMSO").name == "PGRTR-PCMSO-LTCAT"
        assert self._pasta("Atestado Médico").name == "ATESTADOS MÉDICOS"

    def test_todos_tipos_aso_mapeados(self):
        from uploads_manager import _SUFIXO_ASO, pasta_para_tipo
        for tipo in _SUFIXO_ASO:
            p = pasta_para_tipo(tipo)
            assert "ASO" in str(p) or "admissional" in str(p).lower()


# ═══════════════════════════════════════════════════════════════════════════════
# garantir_pasta_funcionario — criação de árvore
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestGarantirPastaFuncionario:

    def test_cria_pasta_raiz(self, raiz):
        from uploads_manager import garantir_pasta_funcionario
        p = garantir_pasta_funcionario("João Silva")
        assert p.exists()
        assert p.is_dir()

    def test_cria_as_pastas_de_tipo_e_nao_uma_pasta_por_pessoa(self, raiz):
        from uploads_manager import garantir_pasta_funcionario, PASTAS_TIPO, pasta_uploads
        p = garantir_pasta_funcionario("Maria Santos")
        assert p == pasta_uploads()
        criadas = {d.name for d in p.iterdir() if d.is_dir()}
        assert criadas == set(PASTAS_TIPO.values())

    def test_idempotente(self, raiz):
        from uploads_manager import garantir_pasta_funcionario
        garantir_pasta_funcionario("Carlos Lima")
        garantir_pasta_funcionario("Carlos Lima")  # segunda vez não lança

    def test_sanitiza_nome_na_pasta(self, raiz):
        from uploads_manager import garantir_pasta_funcionario, pasta_funcionarios
        garantir_pasta_funcionario("José/Lima:Pereira")
        # Nenhuma pasta com "/" deve existir
        for p in pasta_funcionarios().iterdir():
            assert "/" not in p.name

    def test_retorna_path(self, raiz):
        from uploads_manager import garantir_pasta_funcionario
        resultado = garantir_pasta_funcionario("Teste")
        assert isinstance(resultado, Path)

    def test_toda_categoria_da_ficha_tem_pasta(self):
        from uploads_manager import CATEGORIAS_FUNCIONARIO, PASTAS_TIPO
        assert set(CATEGORIAS_FUNCIONARIO) <= set(PASTAS_TIPO)


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_no_funcionario — escrita e anti-colisão
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestSalvarNoFuncionario:
    NOME = "Vitor Barbosa"
    CAT  = "ASO"
    ARQ  = "Vitor_ASO_adm.pdf"
    CONT = b"%PDF-1.4 teste"

    def test_salva_arquivo(self, raiz):
        from uploads_manager import salvar_no_funcionario
        caminho = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, self.CONT)
        assert caminho is not None
        assert caminho.exists()

    def test_conteudo_integro(self, raiz):
        from uploads_manager import salvar_no_funcionario
        caminho = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, self.CONT)
        assert caminho.read_bytes() == self.CONT

    def test_retorna_path(self, raiz):
        from uploads_manager import salvar_no_funcionario
        resultado = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, self.CONT)
        assert isinstance(resultado, Path)

    def test_vai_para_pasta_do_funcionario_tipo_ano(self, raiz):
        from datetime import date
        from uploads_manager import salvar_no_funcionario, pasta_uploads
        caminho = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, self.CONT)
        assert caminho == (pasta_uploads() / self.NOME / "ASO" / str(date.today().year)
                           / f"{self.NOME} - {self.ARQ}")

    def test_sem_funcionario_continua_na_pasta_do_tipo(self, raiz):
        from datetime import date
        from uploads_manager import salvar_em_pasta_global, pasta_uploads
        caminho = salvar_em_pasta_global("PGRTR,PCMSO,LTCAT", "pgrtr.pdf", b"x")
        assert caminho == pasta_uploads() / "PGRTR-PCMSO-LTCAT" / str(date.today().year) / "pgrtr.pdf"

    def test_mesmo_conteudo_nao_duplica(self, raiz):
        """CNH e OS salvavam na pasta do funcionário E na global: agora cai no mesmo arquivo."""
        from uploads_manager import salvar_no_funcionario, salvar_em_pasta_global
        c1 = salvar_no_funcionario(self.NOME, "CNH", "cnh.pdf", self.CONT)
        c2 = salvar_em_pasta_global("CNH", "cnh.pdf", self.CONT, subfuncionario=self.NOME)
        assert c1 == c2
        assert len(list(c1.parent.iterdir())) == 1

    def test_anticolisao_adiciona_sufixo(self, raiz):
        from uploads_manager import salvar_no_funcionario
        c1 = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"conteudo 1")
        c2 = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"conteudo 2")
        assert c1 != c2
        assert c2.stem.endswith("_1")

    def test_anticolisao_sequencial(self, raiz):
        from uploads_manager import salvar_no_funcionario
        salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"a")
        salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"b")
        c3 = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"c")
        assert c3.stem.endswith("_2")

    def test_sobrescrever_true_mantem_nome(self, raiz):
        from uploads_manager import salvar_no_funcionario
        salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"original")
        c2 = salvar_no_funcionario(self.NOME, self.CAT, self.ARQ, b"novo", sobrescrever=True)
        assert c2.name == f"{self.NOME} - {self.ARQ}"
        assert c2.read_bytes() == b"novo"

    def test_bytes_vazios_cria_arquivo(self, raiz):
        from uploads_manager import salvar_no_funcionario
        c = salvar_no_funcionario(self.NOME, self.CAT, "vazio.pdf", b"")
        assert c is not None
        assert c.exists()

    def test_categoria_inexistente_vai_para_documentos_pessoais(self, raiz):
        from uploads_manager import salvar_no_funcionario
        c = salvar_no_funcionario(self.NOME, "NovaCat", "arq.pdf", b"x")
        assert c.parent.parent.name == "DOCUMENTOS PESSOAIS"


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_documento_funcionario — inferência de categoria
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestSalvarDocumentoFuncionario:

    def test_aso_vai_para_aso(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "ASO Admissional", "Ana_ASO_adm.pdf", b"pdf")
        assert c.parent.parent.name == "ASO"

    def test_atestado_vai_para_atestados_medicos(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "Atestado Médico", "atestado.pdf", b"pdf")
        assert c.parent.parent.name == "ATESTADOS MÉDICOS"

    def test_epi_vai_para_epi(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "Ficha de EPI", "epi.pdf", b"pdf")
        assert c.parent.parent.name == "EPI"

    def test_curso_vai_para_cursos_nr(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "Certificado de Treinamento", "cert.pdf", b"pdf")
        assert c.parent.parent.name == "CURSOS NR"

    def test_advertencia_vai_para_historico(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "Termo de Advertência", "adv.pdf", b"pdf")
        assert c.parent.parent.name == "ADVERTÊNCIAS"

    def test_rg_vai_para_documentos_pessoais(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "RG / Identidade", "rg.pdf", b"pdf")
        assert c.parent.parent.name == "DOCUMENTOS PESSOAIS"

    def test_tipo_desconhecido_vai_para_documentos_pessoais(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        c = salvar_documento_funcionario("Ana", "Tipo Inexistente XYZ", "doc.pdf", b"pdf")
        assert c.parent.parent.name == "DOCUMENTOS PESSOAIS"

    def test_retorna_path(self, raiz):
        from uploads_manager import salvar_documento_funcionario
        r = salvar_documento_funcionario("Ana", "ASO Admissional", "f.pdf", b"b")
        assert isinstance(r, Path)


# ═══════════════════════════════════════════════════════════════════════════════
# listar_pasta_funcionario — leitura agrupada
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestListarPastaFuncionario:
    NOME = "Pedro Alves"

    def test_retorna_dict(self, raiz):
        from uploads_manager import listar_pasta_funcionario
        r = listar_pasta_funcionario(self.NOME)
        assert isinstance(r, dict)

    def test_chaves_sao_categorias(self, raiz):
        from uploads_manager import listar_pasta_funcionario, CATEGORIAS_FUNCIONARIO
        r = listar_pasta_funcionario(self.NOME)
        for cat in CATEGORIAS_FUNCIONARIO:
            assert cat in r

    def test_pasta_inexistente_retorna_vazio(self, raiz):
        from uploads_manager import listar_pasta_funcionario
        r = listar_pasta_funcionario("Funcionario Nao Existe")
        assert all(len(v) == 0 for v in r.values())

    def test_arquivo_salvo_aparece_na_listagem(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        salvar_no_funcionario(self.NOME, "ASO", "aso.pdf", b"pdf")
        r = listar_pasta_funcionario(self.NOME)
        assert len(r["ASO"]) == 1
        assert r["ASO"][0]["nome"] == f"{self.NOME} - aso.pdf"

    def test_nao_mistura_funcionarios_na_mesma_pasta(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        salvar_no_funcionario(self.NOME, "ASO", "aso.pdf", b"1")
        salvar_no_funcionario("Outro Nome", "ASO", "aso.pdf", b"2")
        assert [a["nome"] for a in listar_pasta_funcionario(self.NOME)["ASO"]] == [f"{self.NOME} - aso.pdf"]

    def test_multiplos_arquivos_mesma_categoria(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        salvar_no_funcionario(self.NOME, "Cursos NR", "nr35.pdf", b"a")
        salvar_no_funcionario(self.NOME, "Cursos NR", "nr31.pdf", b"b")
        r = listar_pasta_funcionario(self.NOME)
        assert len(r["Cursos NR"]) == 2

    def test_dict_tem_chaves_esperadas(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        salvar_no_funcionario(self.NOME, "EPI", "ficha.pdf", b"bytes")
        item = listar_pasta_funcionario(self.NOME)["EPI"][0]
        for chave in ("nome", "caminho", "tamanho_kb", "extensao", "modificado"):
            assert chave in item, f"Chave '{chave}' ausente no dict"

    def test_tamanho_kb_correto(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        conteudo = b"x" * 1024  # exatamente 1 KB
        salvar_no_funcionario(self.NOME, "ASO", "med.pdf", conteudo)
        item = listar_pasta_funcionario(self.NOME)["ASO"][0]
        assert abs(item["tamanho_kb"] - 1.0) < 0.1

    def test_extensao_correta(self, raiz):
        from uploads_manager import salvar_no_funcionario, listar_pasta_funcionario
        salvar_no_funcionario(self.NOME, "Histórico", "adv.pdf", b"pdf")
        item = listar_pasta_funcionario(self.NOME)["Histórico"][0]
        assert item["extensao"] == ".pdf"

    def test_gitkeep_nao_listado(self, raiz):
        from uploads_manager import garantir_pasta_funcionario, listar_pasta_funcionario
        p = garantir_pasta_funcionario(self.NOME)
        (p / "ASO" / ".gitkeep").write_bytes(b"")
        r = listar_pasta_funcionario(self.NOME)
        nomes = [a["nome"] for a in r["ASO"]]
        assert ".gitkeep" not in nomes


# ═══════════════════════════════════════════════════════════════════════════════
# garantir_pastas_todos_funcionarios — batch
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestGarantirPastasTodosFuncionarios:

    def test_cria_pastas_para_lista(self, raiz):
        from uploads_manager import garantir_pastas_todos_funcionarios, pasta_funcionario
        nomes = ["Alice", "Bob", "Carlos"]
        garantir_pastas_todos_funcionarios(nomes)
        for nome in nomes:
            assert pasta_funcionario(nome).exists()

    def test_retorna_quantidade(self, raiz):
        from uploads_manager import garantir_pastas_todos_funcionarios
        n = garantir_pastas_todos_funcionarios(["A", "B", "C"])
        assert n == 3

    def test_lista_vazia_retorna_zero(self, raiz):
        from uploads_manager import garantir_pastas_todos_funcionarios
        assert garantir_pastas_todos_funcionarios([]) == 0

    def test_idempotente_com_lista(self, raiz):
        from uploads_manager import garantir_pastas_todos_funcionarios
        nomes = ["Func1", "Func2"]
        garantir_pastas_todos_funcionarios(nomes)
        garantir_pastas_todos_funcionarios(nomes)  # não deve lançar


# ═══════════════════════════════════════════════════════════════════════════════
# garantir_pastas — estrutura global (uploads/)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.integracao
class TestGarantirPastas:

    def test_cria_subpastas_principais(self, raiz):
        from uploads_manager import garantir_pastas, SUBPASTAS, pasta_uploads
        garantir_pastas()
        for sub in SUBPASTAS:
            assert (pasta_uploads() / sub).exists()

    def test_idempotente(self, raiz):
        from uploads_manager import garantir_pastas
        garantir_pastas()
        garantir_pastas()

    def test_cria_subpastas_do_ambiental(self, raiz):
        from uploads_manager import garantir_pastas, SUBPASTAS_GLOBAIS, pasta_uploads
        garantir_pastas()
        for interno in SUBPASTAS_GLOBAIS["AMBIENTAL"]:
            assert (pasta_uploads() / "AMBIENTAL" / interno).exists()


# ═══════════════════════════════════════════════════════════════════════════════
# abrir_pasta_funcionario — smoke (sem abrir janela real)
# ═══════════════════════════════════════════════════════════════════════════════

class TestAbrirPastaFuncionario:

    def test_retorna_bool(self, raiz):
        from uploads_manager import abrir_pasta_funcionario
        with patch("uploads_manager.os.startfile", return_value=None), \
             patch("uploads_manager.sys.platform", "win32"):
            resultado = abrir_pasta_funcionario("Teste")
        assert isinstance(resultado, bool)

    def test_cria_pasta_se_nao_existe(self, raiz):
        from uploads_manager import abrir_pasta_funcionario, pasta_funcionario
        with patch("uploads_manager.os.startfile", return_value=None), \
             patch("uploads_manager.sys.platform", "win32"):
            abrir_pasta_funcionario("NovoFunc")
        assert pasta_funcionario("NovoFunc").exists()

    def test_retorna_false_em_erro(self, raiz):
        from uploads_manager import abrir_pasta_funcionario
        with patch("uploads_manager.os.startfile", side_effect=OSError("sem janela")), \
             patch("uploads_manager.sys.platform", "win32"):
            resultado = abrir_pasta_funcionario("Qualquer")
        assert resultado is False


# ═══════════════════════════════════════════════════════════════════════════════
# Constantes e mapeamentos — integridade
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstantes:

    def test_categorias_funcionario_tem_minimo(self):
        from uploads_manager import CATEGORIAS_FUNCIONARIO
        assert len(CATEGORIAS_FUNCIONARIO) >= 12  # expandido com CNH, Folha de Ponto, FGTS, OS, Periódicos

    def test_categorias_funcionario_contem_aso(self):
        from uploads_manager import CATEGORIAS_FUNCIONARIO
        assert "ASO" in CATEGORIAS_FUNCIONARIO

    def test_sufixo_aso_tem_5_tipos(self):
        from uploads_manager import _SUFIXO_ASO
        assert len(_SUFIXO_ASO) == 5

    def test_icones_categoria_tem_icone_para_todas(self):
        from uploads_manager import CATEGORIAS_FUNCIONARIO, ICONES_CATEGORIA
        for cat in CATEGORIAS_FUNCIONARIO:
            assert cat in ICONES_CATEGORIA, f"Ícone ausente para '{cat}'"

    def test_tipo_para_categoria_sem_chaves_duplicadas(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA
        assert len(_TIPO_PARA_CATEGORIA) == len(set(_TIPO_PARA_CATEGORIA.keys()))

    def test_todos_valores_tipo_para_categoria_sao_categorias_validas(self):
        from uploads_manager import _TIPO_PARA_CATEGORIA, CATEGORIAS_FUNCIONARIO
        categorias_validas = set(CATEGORIAS_FUNCIONARIO)
        for tipo, cat in _TIPO_PARA_CATEGORIA.items():
            assert cat in categorias_validas, \
                f"'{tipo}' → '{cat}' não é uma categoria válida"


# ═══════════════════════════════════════════════════════════════════════════════
# Importação e smoke
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportacao:

    def test_modulo_importa(self):
        import uploads_manager
        simbolos = [
            "gerar_nome_aso",
            "salvar_arquivo_disco",
            "salvar_no_funcionario",
            "salvar_documento_funcionario",
            "listar_pasta_funcionario",
            "garantir_pasta_funcionario",
            "garantir_pastas_todos_funcionarios",
            "abrir_pasta_funcionario",
            "pasta_funcionario",
            "pasta_funcionarios",
            "pasta_uploads",
            "pasta_exports",
            "CATEGORIAS_FUNCIONARIO",
            "ICONES_CATEGORIA",
            "_SUFIXO_ASO",
            "_TIPO_PARA_CATEGORIA",
        ]
        for sym in simbolos:
            assert hasattr(uploads_manager, sym), f"'{sym}' não exportado"


@pytest.mark.integracao
class TestFichaJuntaDiscoEDrive:
    """Na nuvem o disco do servidor é apagado a cada reinício: a ficha também lê do Drive."""
    NOME = "Pedro Alves"

    def test_drive_entra_sem_duplicar_o_que_esta_em_disco(self, raiz, monkeypatch):
        import uploads_manager as um
        from datetime import date
        ano = date.today().year
        local = um.salvar_no_funcionario(self.NOME, "ASO", "aso.pdf", b"pdf")
        rel_local = str(local.relative_to(raiz)).replace("\\", "/")

        class _SD:
            def listar_documentos_funcionario(self, prefixo):
                assert prefixo == f"{TestFichaJuntaDiscoEDrive.NOME} - "
                return [
                    {"nome": local.name, "pasta": "ASO", "caminho": None, "caminho_logico": rel_local},
                    {"nome": f"{prefixo}cnh.pdf", "pasta": "CNH", "caminho": None,
                     "caminho_logico": f"uploads/CNH/{ano}/{prefixo}cnh.pdf"},
                ]
        monkeypatch.setattr(um, "_get_sd", lambda: _SD())
        r = um.listar_pasta_funcionario(self.NOME)
        assert [a["nome"] for a in r["ASO"]] == [local.name]          # não duplicou
        assert r["CNH"][0]["caminho_logico"] == f"uploads/CNH/{ano}/{self.NOME} - cnh.pdf"


def test_ficha_baixa_arquivo_que_so_existe_no_drive(monkeypatch):
    import ficha_funcionario as ff
    import storage_drive
    monkeypatch.setattr(storage_drive, "ler", lambda rel: b"DRIVE" if rel == "uploads/CNH/2026/X - a.pdf" else None)
    assert ff._ler_arquivo({"caminho": None, "caminho_logico": "uploads/CNH/2026/X - a.pdf"}) == b"DRIVE"
    with pytest.raises(FileNotFoundError):
        ff._ler_arquivo({"caminho": None, "caminho_logico": "uploads/nada.pdf"})


class TestTelasJuntamDiscoEDrive:
    """Painel de pastas, pasta global (Arquivo Digital, PGRTR-PCMSO-LTCAT) e
    Ambiental listam também o que só está no Drive."""

    def _sd(self, um, monkeypatch, por_pasta):
        class _SD:
            pedidas = []
            def listar_documentos_pasta(self, rel):
                _SD.pedidas.append(rel)
                return por_pasta.get(rel, [])
            def ler(self, rel):
                return b"DRIVE" if rel.endswith("so_drive.pdf") else None
        monkeypatch.setattr(um, "_get_sd", lambda: _SD())
        return _SD

    @staticmethod
    def _item(rel):
        return {"nome": rel.rsplit("/", 1)[1], "pasta": rel.split("/")[1], "ano": "2025",
                "funcionario": "", "caminho": None, "caminho_logico": rel,
                "tamanho_kb": 1.0, "extensao": ".pdf", "modificado": 0.0, "data_mod": ""}

    def test_pasta_global_soma_drive_sem_duplicar(self, raiz, monkeypatch):
        import uploads_manager as um
        local = um.salvar_em_pasta_global("PGRTR,PCMSO,LTCAT", "pgrtr.pdf", b"x")
        rel_local = str(local.relative_to(raiz)).replace("\\", "/")
        self._sd(um, monkeypatch, {"uploads": [
            self._item(rel_local), self._item("uploads/PGRTR-PCMSO-LTCAT/2025/so_drive.pdf")]})
        r = um.listar_pasta_global("PGRTR,PCMSO,LTCAT")
        assert sorted(a["nome"] for a in r) == ["pgrtr.pdf", "so_drive.pdf"]
        drive = next(a for a in r if a["nome"] == "so_drive.pdf")
        assert drive["caminho"] is None and um.ler_arquivo(drive) == b"DRIVE"
        assert um.ler_arquivo(next(a for a in r if a["nome"] == "pgrtr.pdf")) == b"x"

    def test_painel_lista_tudo_numa_ida_ao_drive(self, raiz, monkeypatch):
        import uploads_manager as um
        sd = self._sd(um, monkeypatch, {"uploads": [
            self._item("uploads/CNH/2025/so_drive.pdf"),
            {**self._item("uploads/solto.pdf"), "pasta": ""}]})   # fora das pastas de tipo
        assert [a["nome"] for a in um.listar_arquivos()] == ["so_drive.pdf"]
        assert sd.pedidas == ["uploads"]

    def test_drive_fora_do_ar_lista_so_o_disco(self, raiz, monkeypatch):
        import uploads_manager as um
        um.salvar_em_pasta_global("CNH", "a.pdf", b"x")

        class _SD:
            def listar_documentos_pasta(self, rel):
                raise RuntimeError("sem rede")
        monkeypatch.setattr(um, "_get_sd", lambda: _SD())
        assert [a["nome"] for a in um.listar_pasta_global("CNH")] == ["a.pdf"]

    def test_arquivo_sumiu_do_drive(self, raiz, monkeypatch):
        import uploads_manager as um
        self._sd(um, monkeypatch, {})
        with pytest.raises(FileNotFoundError):
            um.ler_arquivo({"caminho": None, "caminho_logico": "uploads/CNH/2025/x.pdf"})


class TestPastaPorFuncionarioJuntoComAntigos:
    """Novos documentos vão para uploads/<NOME>/<TIPO>/<ANO>/; os já enviados ficam em
    uploads/<TIPO>/<ANO>/. Ficha, painel e pasta por tipo enxergam os dois."""
    NOME = "Pedro Alves"

    def _antigo(self, raiz, tipo, arq):
        p = raiz / "uploads" / tipo / "2025" / f"{self.NOME} - {arq}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"velho")
        return p

    def test_ficha_lista_antigos_e_novos(self, raiz):
        import uploads_manager as um
        self._antigo(raiz, "ASO", "aso_2025.pdf")
        um.salvar_no_funcionario(self.NOME, "ASO", "aso_2026.pdf", b"novo")
        um.salvar_no_funcionario(self.NOME, "CNH", "cnh.pdf", b"novo")
        r = um.listar_pasta_funcionario(self.NOME)
        assert sorted(a["nome"] for a in r["ASO"]) == [f"{self.NOME} - aso_2025.pdf", f"{self.NOME} - aso_2026.pdf"]
        assert [a["pasta"] for a in r["CNH"]] == ["CNH"]

    def test_pasta_por_tipo_e_painel_incluem_pasta_do_funcionario(self, raiz):
        import uploads_manager as um
        self._antigo(raiz, "CNH", "cnh_velha.pdf")
        um.salvar_no_funcionario(self.NOME, "CNH", "cnh_nova.pdf", b"novo")
        um.salvar_no_funcionario(self.NOME, "ASO", "aso.pdf", b"novo")
        assert sorted(a["nome"] for a in um.listar_pasta_global("CNH")) == [
            f"{self.NOME} - cnh_nova.pdf", f"{self.NOME} - cnh_velha.pdf"]
        todos = um.listar_arquivos()
        assert sorted((a["pasta"], a["funcionario"]) for a in todos) == [
            ("ASO", self.NOME), ("CNH", self.NOME), ("CNH", self.NOME)]

    def test_drive_na_pasta_do_funcionario_cai_no_tipo_certo(self, raiz, monkeypatch):
        import uploads_manager as um
        rel = f"uploads/{self.NOME}/EPI/2026/{self.NOME} - ficha_epi.pdf"

        class _SD:
            def listar_documentos_funcionario(self, prefixo):
                return [{"nome": rel.rsplit("/", 1)[1], "pasta": self_nome(), "caminho": None,
                         "caminho_logico": rel}]
        self_nome = lambda: self.NOME   # storage_drive põe a 1ª pasta após uploads/
        monkeypatch.setattr(um, "_get_sd", lambda: _SD())
        r = um.listar_pasta_funcionario(self.NOME)
        assert [a["caminho_logico"] for a in r["EPI"]] == [rel]
