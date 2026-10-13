# -*- coding: utf-8 -*-
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import pytest

import utils.rbac as rbac
from utils.rbac import pode_acessar, label_perfil, perfil_efetivo, eh_admin, PERFIS


class TestEhAdmin:
    def test_admin_true(self):
        assert eh_admin("admin") is True

    def test_gestor_true(self):
        assert eh_admin("gestor") is True

    def test_operador_false(self):
        assert eh_admin("operador") is False

    def test_rh_estrategico_false(self):
        assert eh_admin("rh_estrategico") is False

    def test_financeiro_false(self):
        assert eh_admin("financeiro") is False

    def test_desconhecido_false(self):
        assert eh_admin("desconhecido") is False


class TestPodeAcessar:
    def test_publicas_qualquer_perfil(self):
        for perfil in PERFIS:
            assert pode_acessar("Início", perfil) is True
            assert pode_acessar("Ajuda", perfil) is True

    def test_admin_acessa_tudo(self):
        assert pode_acessar("Configurações do Sistema", "admin") is True
        assert pode_acessar("Usuários", "admin") is True
        assert pode_acessar("Auditoria", "admin") is True

    def test_gestor_acessa_tudo(self):
        assert pode_acessar("Folha Mensal", "gestor") is True
        assert pode_acessar("Configurações", "gestor") is True

    def test_operador_acesso_limitado(self):
        assert pode_acessar("Registrar Ponto", "operador") is True
        assert pode_acessar("Dashboard", "operador") is True
        assert pode_acessar("Folha Mensal", "operador") is False
        assert pode_acessar("DIRF", "operador") is False

    def test_financeiro_acessa_folha(self):
        assert pode_acessar("Folha Mensal", "financeiro") is True
        assert pode_acessar("CNAB", "financeiro") is True
        assert pode_acessar("DIRF", "financeiro") is True

    def test_financeiro_nao_acessa_epi(self):
        assert pode_acessar("EPI", "financeiro") is False

    def test_rh_operacional_acessa_funcionarios(self):
        assert pode_acessar("Funcionários", "rh_operacional") is True
        assert pode_acessar("Registrar Ponto", "rh_operacional") is True

    def test_rh_operacional_nao_acessa_folha(self):
        assert pode_acessar("Folha Mensal", "rh_operacional") is False
        assert pode_acessar("GFIP/SEFIP", "rh_operacional") is False

    def test_rh_estrategico_acessa_simulador(self):
        assert pode_acessar("Simulador de Reajuste", "rh_estrategico") is True
        assert pode_acessar("Avaliação 360°", "rh_estrategico") is True

    def test_perfil_desconhecido_nao_acessa(self):
        assert pode_acessar("Folha Mensal", "hacker") is False


class TestLabelPerfil:
    def test_admin_label(self):
        label = label_perfil("admin")
        assert "Admin" in label or "admin" in label.lower()

    def test_gestor_label(self):
        label = label_perfil("gestor")
        assert "Gestor" in label or "gestor" in label.lower()

    def test_desconhecido_retorna_proprio(self):
        assert label_perfil("xyz") == "xyz"

    def test_todos_perfis_tem_label(self):
        for perfil in PERFIS:
            assert label_perfil(perfil) != ""


class TestPerfilEfetivo:
    def test_rbac_definido_tem_prioridade(self):
        assert perfil_efetivo("operador", "gestor") == "gestor"
        assert perfil_efetivo("operador", "financeiro") == "financeiro"

    def test_fallback_nivel_legado(self):
        assert perfil_efetivo("gestor", None) == "gestor"
        assert perfil_efetivo("operador", None) == "operador"

    def test_rbac_invalido_usa_legado(self):
        assert perfil_efetivo("gestor", "nao_existe") == "gestor"

    def test_legado_invalido_usa_operador(self):
        assert perfil_efetivo("nivel_antigo", None) == "operador"

    def test_admin_rbac(self):
        assert perfil_efetivo("operador", "admin") == "admin"


def test_transporte_rural_nos_perfis_de_rh():
    """As outras telas de Segurança do Trabalho já eram dos perfis de RH; Transporte Rural tinha ficado de fora."""
    try:
        from utils.rbac import pode_acessar
    except ImportError:
        from rbac import pode_acessar
    for perfil in ("rh_estrategico", "rh_operacional"):
        assert pode_acessar("Transporte Rural", perfil)
        assert pode_acessar("NR-31 Rural", perfil)
    assert not pode_acessar("Transporte Rural", "operador")
