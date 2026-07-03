"""Testes da validação de cadastro pré-obrigações e dos dados da empresa."""

import pandas as pd

import utils.db_config as dc
from utils import validacao_cadastro as vc


# ── avaliar_linha (lógica pura) ──────────────────────────────────────────────

def test_cadastro_completo_sem_pendencias():
    completo = {
        "cpf": "12345678909", "pis": "12345678901", "cbo": "622005",
        "data_nascimento": "1990-01-01", "data_admissao": "2020-01-01",
        "ctps": "1234567", "categoria_esocial": "101",
    }
    faltando, obrig = vc.avaliar_linha(completo)
    assert faltando == []
    assert obrig == set()


def test_falta_cpf_afeta_multiplas_obrigacoes():
    faltando, obrig = vc.avaliar_linha({"pis": "1", "cbo": "1",
                                        "data_nascimento": "x", "data_admissao": "x",
                                        "ctps": "1", "categoria_esocial": "1"})
    assert "CPF" in faltando
    assert {"AFD", "RAIS", "eSocial", "DIRF", "CAGED"}.issubset(obrig)


def test_pis_aceita_coluna_alternativa():
    # pis vazio mas pis_pasep preenchido → não conta como falta
    faltando, _ = vc.avaliar_linha({"cpf": "1", "pis": "", "pis_pasep": "12345678901",
                                    "cbo": "1", "data_nascimento": "x",
                                    "data_admissao": "x", "ctps": "1",
                                    "categoria_esocial": "1"})
    assert "PIS/PASEP" not in faltando


def test_campos_vazios_ou_none_contam_como_falta():
    faltando, _ = vc.avaliar_linha({"cpf": None, "pis": "   ", "cbo": ""})
    assert "CPF" in faltando and "PIS/PASEP" in faltando and "CBO" in faltando


# ── validar_cadastros / resumo (contra o banco, invariantes) ─────────────────

def test_validar_cadastros_colunas_e_tipos():
    df = vc.validar_cadastros()
    assert list(df.columns) == ["nome", "matricula", "campos_faltando",
                                "qtd_faltando", "obrigacoes_afetadas"]


def test_resumo_por_obrigacao_invariantes():
    df = vc.resumo_por_obrigacao()
    assert list(df["obrigacao"]) == list(vc.OBRIGACOES)
    for _, r in df.iterrows():
        assert 0 <= r["prontos"] <= r["total"]
        assert r["pendentes"] == r["total"] - r["prontos"]
        assert 0 <= r["pct_pronto"] <= 100


# ── dados_empresa / empresa_configurada ──────────────────────────────────────

def test_empresa_configurada_true(monkeypatch):
    vals = {"empresa_nome": "FAZENDA KITAGAWA",
            "empresa_cnpj": "12.345.678/0001-99",
            "empresa_endereco": "Zona Rural"}
    monkeypatch.setattr(dc, "get_configuracao", lambda k, d="": vals.get(k, d))
    assert dc.empresa_configurada() is True
    assert dc.dados_empresa()["nome"] == "FAZENDA KITAGAWA"


def test_empresa_nao_configurada_quando_cnpj_vazio(monkeypatch):
    vals = {"empresa_nome": "ACME", "empresa_cnpj": "", "empresa_endereco": ""}
    monkeypatch.setattr(dc, "get_configuracao", lambda k, d="": vals.get(k, d))
    assert dc.empresa_configurada() is False


def test_empresa_nao_configurada_quando_tudo_vazio(monkeypatch):
    monkeypatch.setattr(dc, "get_configuracao", lambda k, d="": d)
    assert dc.empresa_configurada() is False
