# -*- coding: utf-8 -*-
"""test_tabelas_auto.py — estrutura de dict corrigida para espelhar tabelas_legais.json real"""
import json, pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def _sem_banco(monkeypatch):
    """Tabelas salvas no banco ficam de fora: estes testes cobrem o arquivo."""
    import utils.db_config as dbc
    monkeypatch.setattr(dbc, "get_json_config", lambda chave, default=None: default)
    monkeypatch.setattr(dbc, "set_json_config", lambda chave, valor: False)


def _tabela_base(ano=2020):
    """Espelha a estrutura real de tabelas_legais.json."""
    return {
        "_meta": {
            "descricao": "Tabelas legais — teste",
            "atualizado_em": f"{ano}-01-09",
            "fonte_inss": f"Portaria {ano}",
        },
        "inss": {
            "ano_referencia": ano,
            "faixas": [
                {"teto": 1_500.0, "aliquota": 0.075, "descricao": "1a faixa"},
                {"teto": 2_500.0, "aliquota": 0.09,  "descricao": "2a faixa"},
                {"teto": 3_500.0, "aliquota": 0.12,  "descricao": "3a faixa"},
                {"teto": 7_786.02,"aliquota": 0.14,  "descricao": "4a faixa"},
            ],
            "teto_contribuicao": 908.86,
        },
        "outros": {
            "salario_minimo": 1_412.0,
            "fgts_aliquota": 0.08,
        },
        "irrf": {
            "faixas": [
                {"teto": 2_259.20, "aliquota": 0.0,   "deducao": 0.0},
                {"teto": 2_826.65, "aliquota": 0.075, "deducao": 169.44},
            ],
            "deducao_por_dependente": 189.59,
        },
    }


class TestCarregarTabelas:
    def test_carrega_json_existente(self, tmp_path):
        dados = _tabela_base(2026)
        arquivo = tmp_path / "tabelas_legais.json"
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=arquivo):
            from utils.tabelas_auto import carregar_tabelas
            r = carregar_tabelas()
        assert r["inss"]["ano_referencia"] == 2026

    def test_arquivo_ausente_retorna_vazio(self, tmp_path):
        with patch("utils.tabelas_auto._path_tabelas", return_value=tmp_path / "nao.json"):
            from utils.tabelas_auto import carregar_tabelas
            assert carregar_tabelas() == {}

    def test_json_invalido_retorna_vazio(self, tmp_path):
        f = tmp_path / "t.json"
        f.write_text("{ invalido }", encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import carregar_tabelas
            assert carregar_tabelas() == {}


class TestSalvarTabelas:
    def test_cria_arquivo(self, tmp_path):
        f = tmp_path / "tabelas_legais.json"
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import salvar_tabelas
            assert salvar_tabelas(_tabela_base(2026)) is True
        assert f.exists()

    def test_backup_anterior(self, tmp_path):
        f = tmp_path / "tabelas_legais.json"
        f.write_text(json.dumps(_tabela_base(2024)), encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import salvar_tabelas
            salvar_tabelas(_tabela_base(2026))
        assert (tmp_path / "tabelas_legais.json.bak").exists()

    def test_caminho_invalido_retorna_false(self):
        from pathlib import Path
        with patch("utils.tabelas_auto._path_tabelas", return_value=Path("/impossivel/t.json")):
            from utils.tabelas_auto import salvar_tabelas
            assert salvar_tabelas(_tabela_base()) is False


class TestVerificarDesatualizacao:
    def test_ano_antigo_detecta(self, tmp_path):
        f = tmp_path / "t.json"
        f.write_text(json.dumps(_tabela_base(2020)), encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import verificar_desatualizacao
            desatualizado, ano_tab, _ = verificar_desatualizacao()
        assert desatualizado is True and ano_tab == 2020

    def test_ano_atual_nao_desatualizado(self, tmp_path):
        ano = datetime.now().year
        f = tmp_path / "t.json"
        f.write_text(json.dumps(_tabela_base(ano)), encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import verificar_desatualizacao
            desatualizado, _, _ = verificar_desatualizacao()
        assert desatualizado is False

    def test_retorna_tupla_tres(self, tmp_path):
        f = tmp_path / "t.json"
        f.write_text(json.dumps(_tabela_base(2025)), encoding="utf-8")
        with patch("utils.tabelas_auto._path_tabelas", return_value=f):
            from utils.tabelas_auto import verificar_desatualizacao
            assert len(verificar_desatualizacao()) == 3


class TestBuscarInpcAnual:
    def _mock_ibge(self, valor_str, ano=2025):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        resp.json.return_value = [{"resultados": [{"series": [{"serie": {f"{ano}12": valor_str}}]}]}]
        return resp

    def test_retorna_float(self):
        with patch("requests.get", return_value=self._mock_ibge("4.77")):
            from utils.tabelas_auto import buscar_inpc_anual
            assert buscar_inpc_anual(2025) == pytest.approx(4.77, abs=0.01)

    def test_virgula_convertida(self):
        with patch("requests.get", return_value=self._mock_ibge("3,89")):
            from utils.tabelas_auto import buscar_inpc_anual
            assert buscar_inpc_anual(2025) == pytest.approx(3.89, abs=0.01)

    def test_vazio_retorna_none(self):
        with patch("requests.get", return_value=self._mock_ibge("")):
            from utils.tabelas_auto import buscar_inpc_anual
            assert buscar_inpc_anual(2025) is None

    def test_excecao_retorna_none(self):
        with patch("requests.get", side_effect=Exception("timeout")):
            from utils.tabelas_auto import buscar_inpc_anual
            assert buscar_inpc_anual(2025) is None


class TestEstimarTabelas:
    def _estimar(self, inpc=5.0, ano=2026, sal=None):
        from utils.tabelas_auto import estimar_tabelas
        return estimar_tabelas(_tabela_base(ano - 1), inpc, ano, sal)

    def test_retorna_dict(self):
        assert isinstance(self._estimar(), dict)

    def test_ano_referencia_atualizado(self):
        r = self._estimar(ano=2026)
        assert r["inss"]["ano_referencia"] == 2026

    def test_faixas_reajustadas_com_inpc_positivo(self):
        base = _tabela_base(2025)
        from utils.tabelas_auto import estimar_tabelas
        r = estimar_tabelas(base, 5.0, 2026)
        for i, faixa in enumerate(r["inss"]["faixas"]):
            assert faixa["teto"] > base["inss"]["faixas"][i]["teto"]

    def test_aliquotas_inalteradas(self):
        base = _tabela_base(2025)
        from utils.tabelas_auto import estimar_tabelas
        r = estimar_tabelas(base, 5.0, 2026)
        for i, f in enumerate(r["inss"]["faixas"]):
            assert f["aliquota"] == base["inss"]["faixas"][i]["aliquota"]

    def test_salario_minimo_customizado(self):
        r = self._estimar(sal=1_500.0)
        assert r["outros"]["salario_minimo"] == 1_500.0

    def test_nao_modifica_original(self):
        """estimar_tabelas deve usar deepcopy internamente."""
        base = _tabela_base(2025)
        sal_orig = base["outros"]["salario_minimo"]
        from utils.tabelas_auto import estimar_tabelas
        estimar_tabelas(base, 10.0, 2026)
        assert base["outros"]["salario_minimo"] == sal_orig

    def test_sem_meta_nao_lanca(self):
        """Tabela sem _meta deve usar setdefault."""
        base = _tabela_base(2025)
        del base["_meta"]
        from utils.tabelas_auto import estimar_tabelas
        try:
            r = estimar_tabelas(base, 5.0, 2026)
            assert isinstance(r, dict)
        except KeyError:
            pytest.fail("estimar_tabelas não deve lançar KeyError sem _meta")
