# -*- coding: utf-8 -*-
"""Abas "Estoque de Peças" (modulos/mecanica) e "Insumos Agrícolas" (modulos/insumos) dentro do RH.

Cada módulo usa o próprio banco; aqui os dois apontam para SQLite temporários — nunca para o Turso
da mecânica nem para o Supabase de insumos que estão no secrets.toml.
"""
import importlib
import sys
from datetime import date, timedelta

import pytest

SCRIPT_MECANICA = "from modulos.mecanica.integracao import aba_estoque_pecas\naba_estoque_pecas()\n"
SCRIPT_INSUMOS = "from modulos.insumos.integracao import aba_insumos\naba_insumos()\n"


_STREAMLIT_REAL = []


def _streamlit_real(monkeypatch):
    """Alguns testes do RH trocam sys.modules["streamlit"] por um mock na coleta; o AppTest precisa do real.
    O monkeypatch devolve o mock no fim do teste."""
    atual = sys.modules.get("streamlit")
    if hasattr(atual, "__path__"):
        _STREAMLIT_REAL[:] = [atual]
        return
    for nome in [n for n in sys.modules if n == "streamlit" or n.startswith("streamlit.")]:
        if not hasattr(sys.modules[nome], "__file__"):
            monkeypatch.delitem(sys.modules, nome)
    if not _STREAMLIT_REAL:  # importa uma vez só (o Streamlit não aceita ser inicializado duas vezes)
        _STREAMLIT_REAL.append(importlib.import_module("streamlit"))
    monkeypatch.setitem(sys.modules, "streamlit", _STREAMLIT_REAL[0])


@pytest.fixture
def bancos_temporarios(tmp_path, monkeypatch):
    _streamlit_real(monkeypatch)
    import streamlit as st

    monkeypatch.setenv("KITAGAWA_DB_LOCAL", str(tmp_path / "mecanica.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from modulos.insumos import conexao
    from modulos.insumos import db as db_insumos
    from modulos.mecanica import database

    monkeypatch.setattr(conexao, "DB_PATH", tmp_path / "insumos.db")
    monkeypatch.setattr(db_insumos, "DB_PATH", tmp_path / "insumos.db")
    monkeypatch.setattr(conexao, "url_postgres", lambda: None)
    if database.configuracao_banco() != ("local", str(tmp_path / "mecanica.db")) or conexao.usa_postgres():
        pytest.fail("Segurança: o teste não está num banco temporário")
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()


def _app(script, login, perfil, estado=None):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string(script, default_timeout=90)
    at.session_state["usuario_logado"] = login
    at.session_state["nivel_acesso"] = "gestor" if perfil == "gestor" else "operador"
    at.session_state["_rbac_perfil_cache"] = {"usuario": login, "perfil": perfil}
    for chave, valor in (estado or {}).items():
        at.session_state[chave] = valor
    return at


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


TELAS_MECANICA = ["inicio", "movimentar", "consultar", "reposicao", "historico", "cadastro", "fornecedores",
                  "pedidos", "relatorios", "os", "pneus", "indicadores", "cadastros", "exportar", "configuracoes"]


@pytest.mark.parametrize("tela", TELAS_MECANICA)
def test_mecanica_todas_as_telas_abrem(bancos_temporarios, tela):
    at = _app(SCRIPT_MECANICA, "gestor.teste", "gestor", {"_mec_pagina": tela}).run()
    _sem_erros(at)
    assert at.session_state["_mec_pagina"] == tela
    assert at.session_state["usuario"]["Perfil"] == "admin"


def test_mecanica_cria_usuario_ligado_ao_login_do_rh(bancos_temporarios):
    from modulos.mecanica import database as db

    _sem_erros(_app(SCRIPT_MECANICA, "Joao Silva", "almoxarifado").run())
    usuarios = db.obter_usuarios()
    linha = usuarios[usuarios["Usuario"] == "joao_silva"]
    assert len(linha) == 1 and int(linha.iloc[0]["Trocar_Senha"]) == 0


def test_mecanica_navegacao_entre_telas(bancos_temporarios):
    at = _app(SCRIPT_MECANICA, "gestor.teste", "gestor").run()
    at.button(key="menu_secao_🔧 Oficina").click().run()
    _sem_erros(at)
    assert at.session_state["_mec_pagina"] == "os"


def test_mecanica_perfil_mecanico_ve_menu_reduzido(bancos_temporarios):
    at = _app(SCRIPT_MECANICA, "mec.teste", "mecanico", {"_mec_pagina": "pedidos"}).run()
    _sem_erros(at)
    assert at.session_state["usuario"]["Perfil"] == "mecanico"
    assert at.session_state["_mec_pagina"] == "inicio"  # Pedidos não é do perfil: volta ao início
    rotulos = [b.label for b in at.button]
    assert "📑 Gestão" not in rotulos and "🔧 Oficina" in rotulos


def test_mecanica_usuario_desativado_no_modulo_nao_entra(bancos_temporarios):
    from modulos.mecanica import database as db

    _sem_erros(_app(SCRIPT_MECANICA, "fulano", "mecanico").run())
    usuarios = db.obter_usuarios()
    db.executar_sql_escrita("UPDATE usuarios SET Ativo = 0 WHERE Usuario = 'fulano'")
    assert len(usuarios[usuarios["Usuario"] == "fulano"]) == 1
    at = _app(SCRIPT_MECANICA, "fulano", "mecanico").run()
    _sem_erros(at)
    assert any("desativado" in e.value for e in at.error)


def _popular_insumos():
    """Cadastros e oito meses de movimentações (os dados do antigo modo demonstração de insumos)."""
    from modulos.insumos import db

    produtos = [  # nome, classe, princípio ativo, unidade, mínimo, dose/ha
        ("ROUNDUP ORIGINAL", "Herbicida", "Glifosato", "L", 200, 3.0),
        ("ENGEO PLENO S", "Inseticida", "Tiametoxam + Lambda-cialotrina", "L", 30, 0.25),
        ("PREMIO", "Inseticida", "Clorantraniliprole", "L", 10, 0.05),
        ("ELATUS", "Fungicida", "Azoxistrobina + Benzovindiflupir", "KG", 10, 0.2),
    ]
    hoje = date.today()
    db.iniciar()
    for nome, desc in (("DEPÓSITO CENTRAL", "Sede"), ("GALPÃO SANTA RITA", "Fazenda Santa Rita")):
        db.salvar_simples("locais", nome, descricao=desc)
    for nome in ("SANTA RITA", "BOA VISTA"):
        db.salvar_simples("fazendas", nome)
    db.salvar_simples("funcionarios", "JOÃO SILVA")
    pids = [db.salvar_produto({"nome": n, "classe": c, "principio_ativo": pa, "unidade": un, "estoque_minimo": m,
                               "dose_ha": d, "dose_unidade": "kg/ha" if un == "KG" else "L/ha"})
            for n, c, pa, un, m, d in produtos]
    with db.conectado() as con:
        loc = [r[0] for r in con.execute("SELECT id FROM locais ORDER BY id").fetchall()]
        faz = [r[0] for r in con.execute("SELECT id FROM fazendas ORDER BY nome").fetchall()]
        fun = con.execute("SELECT id FROM funcionarios").fetchone()[0]
    inicio = hoje - timedelta(days=240)
    with db.transacao() as con:
        for i, pid in enumerate(pids):
            minimo = produtos[i][4]
            # um vencido, um vencendo e um abaixo do mínimo: alimentam Avisos, Validades e o Painel
            validade = hoje - timedelta(days=10) if i == 1 else hoje + timedelta(days=20 if i == 2 else 400)
            db.registrar(con, data=inicio, tipo="INVENTARIO", produto_id=pid, quantidade=minimo,
                         local_id=loc[0], origem="teste", usuario="admin")
            db.registrar(con, data=inicio + timedelta(days=30), tipo="ENTRADA", produto_id=pid,
                         quantidade=minimo * 3, local_id=loc[0], validade=validade, lote=f"L{i:03d}",
                         nota_fiscal=f"{48100 + i}", fornecedor="AGRO EXEMPLO", valor_unitario=25.0 + i,
                         origem="teste", usuario="admin")
            db.registrar(con, data=inicio + timedelta(days=40), tipo="TRANSFERENCIA", produto_id=pid,
                         quantidade=minimo * 0.5, local_id=loc[0], local_destino_id=loc[1], origem="teste",
                         usuario="admin")
            for s in range(6):
                db.registrar(con, data=inicio + timedelta(days=80 + 20 * s), tipo="SAIDA", produto_id=pid,
                             quantidade=minimo * (0.6 if i == 3 else 0.3), local_id=loc[0], fazenda_id=faz[s % 2],
                             funcionario_id=fun, cultura="Soja", talhao=f"T{s + 1:02d}", area_ha=50,
                             origem="teste", usuario="admin")


TELAS_INSUMOS = ["painel", "avisos", "estoque", "validades", "movimentar", "historico", "relatorios",
                 "cadastros", "configuracoes", "auditoria", "dados"]


@pytest.mark.parametrize("tela", TELAS_INSUMOS)
def test_insumos_todas_as_telas_abrem(bancos_temporarios, tela):
    _popular_insumos()
    at = _app(SCRIPT_INSUMOS, "gestor.teste", "gestor", {"_ins_pagina": tela}).run()
    _sem_erros(at)
    assert at.session_state["_ins_pagina"] == tela
    assert at.session_state["usuario"]["perfil"] == "admin"


def test_insumos_avisos_importantes_em_quadro_na_pagina(bancos_temporarios):
    """Os avisos ao entrar ficam num quadro da página (não st.dialog: no 1.40 a janela aberta sozinha perdia
    o fragment e os botões dela davam "Could not find fragment with id")."""
    _popular_insumos()
    at = _app(SCRIPT_INSUMOS, "gestor.teste", "gestor").run()
    _sem_erros(at)
    assert any("Avisos importantes" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Ver todos os avisos"][0].click().run()
    _sem_erros(at)
    assert at.session_state["_ins_pagina"] == "avisos"
    assert not any("Avisos importantes" in m.value for m in at.markdown)  # uma vez por dia

    at = _app(SCRIPT_INSUMOS, "outro.gestor", "gestor").run()
    [b for b in at.button if b.label == "Fechar"][0].click().run()
    _sem_erros(at)
    assert not any("Avisos importantes" in m.value for m in at.markdown)
    at.button(key="abrir_popup").click().run()  # 🔔 Ver alertas importantes reabre o quadro
    _sem_erros(at)
    assert any("Avisos importantes" in m.value for m in at.markdown)


def test_insumos_perfil_insumos_e_operador_sem_telas_de_admin(bancos_temporarios):
    at = _app(SCRIPT_INSUMOS, "op.teste", "insumos", {"_ins_pagina": "auditoria"}).run()
    _sem_erros(at)
    assert at.session_state["usuario"]["perfil"] == "operador"
    assert at.session_state["_ins_pagina"] == "painel"
    assert "auditoria" not in at.radio(key="_ins_pagina").options


def test_insumos_cria_usuario_ligado_ao_login_do_rh(bancos_temporarios):
    from modulos.insumos import db

    _sem_erros(_app(SCRIPT_INSUMOS, "Maria Souza", "insumos").run())
    assert db.escalar("SELECT COUNT(*) FROM usuarios WHERE usuario = 'maria.souza'") == 1


def test_rotas_menu_e_rbac_dos_modulos():
    from utils.menu_config import ABAS_CATEGORIAS, ABAS_MENU
    from utils.rbac import PERFIS, pode_acessar

    nomes = {n for n, _ in ABAS_MENU}
    for aba in ("Estoque de Peças", "Insumos Agrícolas"):
        assert aba in nomes and ABAS_CATEGORIAS[aba] == "Estoque"
        assert pode_acessar(aba, "gestor") and pode_acessar(aba, "admin")
        assert not pode_acessar(aba, "rh_operacional")
    assert {"almoxarifado", "mecanico", "insumos"} <= set(PERFIS)
    assert pode_acessar("Estoque de Peças", "mecanico") and not pode_acessar("Insumos Agrícolas", "mecanico")
    assert pode_acessar("Insumos Agrícolas", "insumos") and not pode_acessar("Funcionários", "insumos")
