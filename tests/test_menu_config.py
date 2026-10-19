# -*- coding: utf-8 -*-
"""
test_menu_config.py
===================
Testes unitários para utils/menu_config.py.

Cobre:
  - _normalizar_ordem()        — garante estrutura canônica
  - carregar_ordem_menu()      — leitura e normalização do JSON
  - salvar_ordem_menu()        — persistência com normalização
  - resetar_ordem_menu()       — remoção do arquivo
  - construir_opcoes_e_icones() — separadores e filtragem de acesso

Executar:
    pytest test_menu_config.py -v
"""
import json
import pytest
from pathlib import Path
from unittest.mock import patch, mock_open


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _sem_banco(monkeypatch):
    """Ordem/favoritos salvos no banco ficam de fora: estes testes cobrem o arquivo."""
    import utils.menu_config as mc
    monkeypatch.setattr(mc, "_cfg_get", lambda chave: None)
    monkeypatch.setattr(mc, "_cfg_set", lambda chave, valor: False)


@pytest.fixture
def abas_fixas():
    from utils.menu_config import ABAS_SEMPRE_FINAL, ABAS_FIXAS
    return ABAS_FIXAS, ABAS_SEMPRE_FINAL


@pytest.fixture
def ordem_padrao():
    from utils.menu_config import _ordem_padrao
    return _ordem_padrao()


# ═══════════════════════════════════════════════════════════════════════════════
# _normalizar_ordem
# ═══════════════════════════════════════════════════════════════════════════════

class TestNormalizarOrdem:

    def test_inicio_sempre_primeiro(self):
        from utils.menu_config import _normalizar_ordem
        ordem = ["Configurações", "Início", "Dashboard"]
        resultado = _normalizar_ordem(ordem)
        assert resultado[0] == "Início"

    def test_fixas_final_sempre_no_final(self):
        from utils.menu_config import _normalizar_ordem, ABAS_SEMPRE_FINAL
        # Coloca fixas no meio — devem ir para o final
        ordem = ["Início", "Configurações", "Dashboard", "Auditoria", "Férias", "Ajuda"]
        resultado = _normalizar_ordem(ordem)
        indices_fixas = [resultado.index(n) for n in ABAS_SEMPRE_FINAL if n in resultado]
        indices_moveis = [i for i, n in enumerate(resultado)
                          if n not in ABAS_SEMPRE_FINAL and n != "Início"]
        if indices_fixas and indices_moveis:
            assert min(indices_fixas) > max(indices_moveis)

    def test_absenteismo_preso_no_final_e_corrigido(self):
        """Bug original: Absenteísmo ficava depois dos fixos."""
        from utils.menu_config import _normalizar_ordem, ABAS_SEMPRE_FINAL
        ordem = ["Início", "Dashboard", "Configurações", "Auditoria", "Ajuda", "Absenteísmo"]
        resultado = _normalizar_ordem(ordem)
        idx_abs = resultado.index("Absenteísmo") if "Absenteísmo" in resultado else -1
        idx_conf = resultado.index("Configurações") if "Configurações" in resultado else 999
        assert idx_abs < idx_conf, "Absenteísmo deve vir antes dos fixos"

    def test_nomes_invalidos_sao_removidos(self):
        from utils.menu_config import _normalizar_ordem
        ordem = ["Início", "ModuloInexistente", "Dashboard"]
        resultado = _normalizar_ordem(ordem)
        assert "ModuloInexistente" not in resultado

    def test_novas_abas_inseridas_antes_dos_fixos(self):
        from utils.menu_config import _normalizar_ordem, ABAS_SEMPRE_FINAL
        # Ordem sem Absenteísmo — deve ser inserido antes dos fixos
        from utils.menu_config import ABAS_MENU
        todos = [n for n, _ in ABAS_MENU]
        ordem_sem_abs = [n for n in todos if n != "Absenteísmo"]
        resultado = _normalizar_ordem(ordem_sem_abs)
        if "Absenteísmo" in resultado:
            idx_abs  = resultado.index("Absenteísmo")
            idx_conf = resultado.index("Configurações") if "Configurações" in resultado else 999
            assert idx_abs < idx_conf

    def test_sem_duplicatas(self):
        from utils.menu_config import _normalizar_ordem
        from utils.menu_config import ABAS_MENU
        ordem = [n for n, _ in ABAS_MENU] + ["Início", "Dashboard"]
        resultado = _normalizar_ordem(ordem)
        assert len(resultado) == len(set(resultado))

    def test_ordem_moveis_preservada(self):
        """A sequência dos itens móveis deve ser mantida."""
        from utils.menu_config import _normalizar_ordem, ABAS_SEMPRE_FINAL
        moveis = ["Dashboard", "Férias", "Banco de Horas", "Escala"]
        ordem = ["Início"] + moveis + list(ABAS_SEMPRE_FINAL)
        resultado = _normalizar_ordem(ordem)
        moveis_no_result = [n for n in resultado if n in moveis]
        assert moveis_no_result == moveis


# ═══════════════════════════════════════════════════════════════════════════════
# carregar_ordem_menu
# ═══════════════════════════════════════════════════════════════════════════════

class TestCarregarOrdemMenu:

    def test_sem_arquivo_retorna_padrao(self, tmp_path):
        from utils.menu_config import _ordem_padrao
        with patch("utils.menu_config._MENU_FILE", tmp_path / "inexistente.json"):
            from utils.menu_config import carregar_ordem_menu
            resultado = carregar_ordem_menu()
        assert resultado == _ordem_padrao()

    def test_com_arquivo_valido_normaliza(self, tmp_path):
        from utils.menu_config import ABAS_SEMPRE_FINAL
        arquivo = tmp_path / "menu_ordem.json"
        # Salva com absenteísmo depois dos fixos (bug original)
        dados = {"ordem": ["Início", "Dashboard", "Configurações",
                            "Auditoria", "Ajuda", "Absenteísmo"]}
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
        with patch("utils.menu_config._MENU_FILE", arquivo):
            from utils.menu_config import carregar_ordem_menu
            resultado = carregar_ordem_menu()
        if "Absenteísmo" in resultado and "Configurações" in resultado:
            assert resultado.index("Absenteísmo") < resultado.index("Configurações")

    def test_com_arquivo_corrompido_retorna_padrao(self, tmp_path):
        from utils.menu_config import _ordem_padrao
        arquivo = tmp_path / "menu_ordem.json"
        arquivo.write_text("ISSO NAO E JSON {{{", encoding="utf-8")
        with patch("utils.menu_config._MENU_FILE", arquivo):
            from utils.menu_config import carregar_ordem_menu
            resultado = carregar_ordem_menu()
        assert resultado == _ordem_padrao()

    def test_sempre_contem_inicio(self, tmp_path):
        with patch("utils.menu_config._MENU_FILE", tmp_path / "inexistente.json"):
            from utils.menu_config import carregar_ordem_menu
            resultado = carregar_ordem_menu()
        assert "Início" in resultado

    def test_inicio_e_o_primeiro(self, tmp_path):
        with patch("utils.menu_config._MENU_FILE", tmp_path / "inexistente.json"):
            from utils.menu_config import carregar_ordem_menu
            resultado = carregar_ordem_menu()
        assert resultado[0] == "Início"


# ═══════════════════════════════════════════════════════════════════════════════
# salvar_ordem_menu
# ═══════════════════════════════════════════════════════════════════════════════

class TestSalvarOrdemMenu:

    def test_cria_arquivo_json(self, tmp_path):
        arquivo = tmp_path / "config" / "menu_ordem.json"
        with patch("utils.menu_config._MENU_FILE", arquivo), \
             patch("utils.menu_config._CONFIG_DIR", tmp_path / "config"):
            from utils.menu_config import salvar_ordem_menu
            ok = salvar_ordem_menu(["Início", "Dashboard", "Configurações",
                                     "Auditoria", "Ajuda"])
        assert ok is True
        assert arquivo.exists()

    def test_conteudo_e_json_valido(self, tmp_path):
        arquivo = tmp_path / "config" / "menu_ordem.json"
        with patch("utils.menu_config._MENU_FILE", arquivo), \
             patch("utils.menu_config._CONFIG_DIR", tmp_path / "config"):
            from utils.menu_config import salvar_ordem_menu
            salvar_ordem_menu(["Início", "Dashboard"])
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        assert "ordem" in dados
        assert isinstance(dados["ordem"], list)

    def test_normaliza_antes_de_salvar(self, tmp_path):
        arquivo = tmp_path / "config" / "menu_ordem.json"
        with patch("utils.menu_config._MENU_FILE", arquivo), \
             patch("utils.menu_config._CONFIG_DIR", tmp_path / "config"):
            from utils.menu_config import salvar_ordem_menu
            # Salva com ordem errada
            salvar_ordem_menu(["Início", "Configurações", "Dashboard",
                                "Auditoria", "Ajuda"])
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        ordem = dados["ordem"]
        # Dashboard deve vir antes dos fixos após normalização
        if "Dashboard" in ordem and "Configurações" in ordem:
            assert ordem.index("Dashboard") < ordem.index("Configurações")


# ═══════════════════════════════════════════════════════════════════════════════
# resetar_ordem_menu
# ═══════════════════════════════════════════════════════════════════════════════

class TestResetarOrdemMenu:

    def test_remove_arquivo_existente(self, tmp_path):
        arquivo = tmp_path / "menu_ordem.json"
        arquivo.write_text('{"ordem":[]}', encoding="utf-8")
        with patch("utils.menu_config._MENU_FILE", arquivo):
            from utils.menu_config import resetar_ordem_menu
            ok = resetar_ordem_menu()
        assert ok is True
        assert not arquivo.exists()

    def test_arquivo_inexistente_retorna_true(self, tmp_path):
        with patch("utils.menu_config._MENU_FILE", tmp_path / "inexistente.json"):
            from utils.menu_config import resetar_ordem_menu
            ok = resetar_ordem_menu()
        assert ok is True


# ═══════════════════════════════════════════════════════════════════════════════
# construir_opcoes_e_icones
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstruirOpcoesEIcones:

    def test_inicio_sempre_primeiro(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        opcoes, _ = construir_opcoes_e_icones(ordem_padrao)
        assert opcoes[0] == "Início"

    def test_sem_separador_no_final(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        opcoes, _ = construir_opcoes_e_icones(ordem_padrao)
        assert opcoes[-1] != "---"

    def test_filtragem_de_acesso(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        # Bloqueia Dashboard
        opcoes, _ = construir_opcoes_e_icones(
            ordem_padrao,
            pode_acessar_fn=lambda n: n != "Dashboard"
        )
        assert "Dashboard" not in opcoes

    def test_qtd_icones_igual_qtd_opcoes(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        opcoes, icones = construir_opcoes_e_icones(ordem_padrao)
        assert len(opcoes) == len(icones)

    def test_separador_entre_grupos_diferentes(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        opcoes, _ = construir_opcoes_e_icones(ordem_padrao)
        # Deve haver pelo menos 1 separador entre grupos
        assert "---" in opcoes

    def test_sem_dois_separadores_consecutivos(self, ordem_padrao):
        from utils.menu_config import construir_opcoes_e_icones
        opcoes, _ = construir_opcoes_e_icones(ordem_padrao)
        for i in range(len(opcoes) - 1):
            assert not (opcoes[i] == "---" and opcoes[i+1] == "---"), \
                f"Dois separadores consecutivos na posição {i}"


class TestPersistenciaNoBanco:
    """No Streamlit Cloud o arquivo volta ao original a cada reinício: vale o banco."""

    def _banco(self, monkeypatch):
        import utils.menu_config as mc
        dados = {}
        monkeypatch.setattr(mc, "_cfg_get", lambda chave: dados.get(chave))

        def _set(chave, valor):
            dados[chave] = valor
            return True
        monkeypatch.setattr(mc, "_cfg_set", _set)
        return mc, dados

    def test_ordem_salva_no_banco_vence_o_arquivo(self, monkeypatch, tmp_path):
        mc, dados = self._banco(monkeypatch)
        monkeypatch.setattr(mc, "_MENU_FILE", tmp_path / "x" / "menu_ordem.json")
        monkeypatch.setattr(mc, "_CONFIG_DIR", tmp_path / "x")
        ordem = mc.carregar_ordem_menu()
        nova = [ordem[0], ordem[2], ordem[1]] + ordem[3:]
        assert mc.salvar_ordem_menu(nova) is True
        assert dados["menu_ordem"] == mc._normalizar_ordem(nova)
        (tmp_path / "x" / "menu_ordem.json").unlink()        # "reinício": arquivo some
        assert mc.carregar_ordem_menu() == mc._normalizar_ordem(nova)

    def test_reset_apaga_do_banco(self, monkeypatch, tmp_path):
        mc, dados = self._banco(monkeypatch)
        monkeypatch.setattr(mc, "_MENU_FILE", tmp_path / "menu_ordem.json")
        dados["menu_ordem"] = ["Início"]
        mc.resetar_ordem_menu()
        assert dados["menu_ordem"] is None

    def test_favoritos_no_banco(self, monkeypatch, tmp_path):
        mc, dados = self._banco(monkeypatch)
        monkeypatch.setattr(mc, "_CONFIG_DIR", tmp_path / "ro")
        mc.salvar_favoritos(["Escala", "Férias"], "ana")
        assert mc.carregar_favoritos("ana") == ["Escala", "Férias"]
        assert dados["favoritos_ana"] == ["Escala", "Férias"]


class TestMenuAgrupado:
    def test_importar_funcionarios_fica_no_fim_mesmo_com_ordem_salva(self):
        from utils.menu_config import construir_menu_agrupado
        ordem = ["Funcionários", "Importar Funcionários", "Crachá", "Organograma"]
        grupos = {c: its for c, _, its in construir_menu_agrupado(ordem)}
        assert grupos["Funcionários"] == ["Funcionários", "Crachá", "Organograma", "Importar Funcionários"]

    def test_uniformes_juntado_no_epi(self):
        from utils.menu_config import ABAS_JUNTADAS, ABAS_MENU, _normalizar_ordem
        assert ABAS_JUNTADAS["Uniformes"] == "EPI"
        assert "Uniformes" not in {n for n, _ in ABAS_MENU}
        # ordem salva antiga com "Uniformes" não duplica nem perde o EPI
        assert _normalizar_ordem(["Início", "EPI", "Uniformes"]).count("EPI") == 1

    def test_ia_em_categoria_propria_e_periodo_em_sistema(self):
        from utils.menu_config import construir_menu_agrupado, SECOES_MENU, ICONES_CATEGORIA
        grupos = {c: its for c, _, its in construir_menu_agrupado(
            ["IA Avançada", "Chatbot RH", "Burnout", "Período Operacional", "Dashboard"])}
        assert grupos["Inteligência Artificial"] == ["IA Avançada", "Chatbot RH", "Burnout"]
        assert grupos["Sistema"] == ["Período Operacional"]
        assert grupos["Relatórios & Análises"] == ["Dashboard"]
        assert any("Inteligência Artificial" in cats for _, cats in SECOES_MENU)
        assert "Inteligência Artificial" in ICONES_CATEGORIA

    def test_alertas_fica_fora_das_categorias(self):
        from utils.menu_config import construir_menu_agrupado
        grupos = {c: its for c, _, its in construir_menu_agrupado(["Alertas", "Dashboard"])}
        assert all("Alertas" not in its for its in grupos.values())


class TestTelasJuntadas:
    def test_nome_antigo_sai_do_menu_e_aponta_para_tela_existente(self):
        from utils.menu_config import ABAS_JUNTADAS, ABAS_MENU, ABAS_CATEGORIAS
        nomes = {n for n, _ in ABAS_MENU}
        for antigo, novo in ABAS_JUNTADAS.items():
            assert antigo not in nomes and antigo not in ABAS_CATEGORIAS
            assert novo in nomes

    def test_favorito_antigo_vira_o_novo_sem_repetir(self, monkeypatch):
        import utils.menu_config as mc
        monkeypatch.setattr(mc, "_cfg_get", lambda chave: ["Heatmap Absenteísmo", "Absenteísmo", "Escala"])
        assert mc.carregar_favoritos("ana") == ["Absenteísmo", "Escala"]

    def test_absenteismo_tem_a_aba_do_mapa_de_calor(self):
        src = (Path(__file__).resolve().parent.parent / "utils" / "relatorio_absenteismo.py").read_text(encoding="utf-8")
        assert "Mapa de calor" in src and "painel_heatmap" in src

    def test_cnab_240_tem_a_aba_de_retorno(self):
        src = (Path(__file__).resolve().parent.parent / "utils" / "cnab.py").read_text(encoding="utf-8")
        assert "painel_retorno" in src and "Retorno" in src

    def test_ordem_salva_com_nome_antigo_mantem_a_posicao(self):
        from utils.menu_config import ABAS_MENU, _normalizar_ordem
        padrao = _normalizar_ordem([n for n, _ in ABAS_MENU])
        # Ordem salva (completa) de antes da junção: os dois nomes antigos no lugar do CNAB, que vai
        # para o início da lista para mostrar que a posição salva é que vale.
        salva = [n for n in padrao if n != "CNAB"]
        salva[1:1] = ["CNAB 240", "CNAB Retorno"]
        ordem = _normalizar_ordem(salva)
        assert ordem[1] == "CNAB"
        assert ordem.count("CNAB") == 1 and "CNAB 240" not in ordem and "CNAB Retorno" not in ordem

    def test_aba_nova_entra_ao_lado_da_vizinha_na_ordem_salva(self):
        from utils.menu_config import ABAS_MENU, _normalizar_ordem
        salva = [n for n, _ in ABAS_MENU if n != "Lavoura"]
        salva.remove("Insumos Agrícolas")
        salva.insert(3, "Insumos Agrícolas")  # o usuário levou o Insumos para cima
        ordem = _normalizar_ordem(salva)
        assert ordem.index("Lavoura") == ordem.index("Insumos Agrícolas") + 1

    def test_afd_aej_numa_tela_so(self):
        from utils.menu_config import ABAS_MENU, ABAS_JUNTADAS
        assert "AFD / AEJ (671/2021)" in {n for n, _ in ABAS_MENU}
        assert ABAS_JUNTADAS["AFD Ponto (671/2021)"] == ABAS_JUNTADAS["AEJ Jornada (671/2021)"] == "AFD / AEJ (671/2021)"
        src = (Path(__file__).resolve().parent.parent / "utils" / "afd.py").read_text(encoding="utf-8")
        assert "def aba_afd_aej" in src and "aba_aej(com_cabecalho=False)" in src
