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
SCRIPT_LAVOURA = "from modulos.insumos.integracao import aba_lavoura\naba_lavoura()\n"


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
    monkeypatch.setenv("KITAGAWA_SEM_BUSCA_IMAGENS", "1")  # fotos das peças: sem internet
    monkeypatch.setenv("KITAGAWA_SEM_BUSCA_WEB", "1")  # bula dos insumos: sem internet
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
                  "pedidos", "relatorios", "os", "pneus", "revisoes", "indicadores", "cadastros", "exportar"]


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
                 "cadastros", "auditoria", "dados"]


@pytest.mark.parametrize("tela", TELAS_INSUMOS)
def test_insumos_todas_as_telas_abrem(bancos_temporarios, tela):
    _popular_insumos()
    at = _app(SCRIPT_INSUMOS, "gestor.teste", "gestor", {"_ins_pagina": tela}).run()
    _sem_erros(at)
    assert at.session_state["_ins_pagina"] == tela
    assert at.session_state["usuario"]["perfil"] == "admin"


@pytest.mark.parametrize("perfil, ve_importar", [("gestor", True), ("insumos", False)])
def test_lavoura_aba_propria_no_rh(bancos_temporarios, perfil, ve_importar):
    """🌾 Lavoura é uma aba do RH (Operacional, ao lado do Insumos), no banco do Insumos;
    só o administrador do módulo vê a importação do histórico."""
    from utils.rbac import pode_acessar
    _popular_insumos()
    at = _app(SCRIPT_LAVOURA, f"{perfil}.teste", perfil).run()
    _sem_erros(at)
    assert at.title[0].value == "🌾 Lavoura"
    assert pode_acessar("Lavoura", "insumos") and not pode_acessar("Lavoura", "mecanico")
    assert ("Importar histórico" in at.button_group[0].options) == ve_importar  # o emoji vira ícone
    if ve_importar:
        at.session_state["_ins_lavoura"] = "importar"
        at.run()
        _sem_erros(at)
        assert any("Importar histórico" in s.value for s in at.subheader)


def test_lavoura_nova_fazenda_e_atalho_para_cadastros(bancos_temporarios):
    from modulos.insumos import db
    _popular_insumos()
    at = _app(SCRIPT_LAVOURA, "insumos.teste", "insumos").run()
    _sem_erros(at)
    for prefixo, nome in (("lav_topo", "Fazenda Topo Teste"), ("lav_chuva", "Fazenda Chuva Teste")):
        at.text_input(key=f"{prefixo}_nova_faz").input(nome)
        at.button(key=f"{prefixo}_nova_faz_ok").click().run()
        _sem_erros(at)
        assert nome.upper() in set(db.fazendas()["nome"]), prefixo  # os dois botões cadastram
    at.button(key="lav_chuva_ger_faz").click().run()
    assert at.session_state["_navegar_para_aba"] == "Insumos Agrícolas"
    assert at.session_state["_ins_pagina"] == "cadastros"


def _abrir_edicao(tipo, registro):
    from modulos.insumos.paginas import lavoura as pg
    {"chuvas": pg._editar_chuva, "colheitas": pg._editar_colheita, "aplicacoes_aereas": pg._editar_aerea}[tipo](registro)


@pytest.mark.parametrize("tipo, campo, novo", [("chuvas", "mm", 21.5), ("colheitas", "Toneladas colhidas", 777.0),
                                               ("aplicacoes_aereas", "Área (ha)", 33.0)])
def test_lavoura_editar_pela_janela(bancos_temporarios, tipo, campo, novo):
    from streamlit.testing.v1 import AppTest
    from modulos.insumos import db, lavoura
    _popular_insumos()
    db.iniciar()
    with db.transacao() as con:
        faz = db.obter_ou_criar_fazenda(con, "SANTAL")
        lavoura.gravar_chuva(con, date.today(), faz, 10)
        lavoura.gravar_colheita(con, date.today(), faz, 500, "FRENTE 1", 160, 0.5)
        lavoura.gravar_aplicacao(con, date.today(), faz, "Drone", "Maturador", 40)
    registro = getattr(lavoura, {"chuvas": "chuvas", "colheitas": "colheitas",
                                 "aplicacoes_aereas": "aplicacoes"}[tipo])().iloc[0].to_dict()
    at = AppTest.from_function(_abrir_edicao, args=(tipo, registro), default_timeout=60)
    at.session_state["usuario"] = {"id": 1, "nome": "Teste", "perfil": "admin"}
    at.run()
    _sem_erros(at)
    next(n for n in at.number_input if n.label == campo).set_value(novo)
    next(b for b in at.button if "Salvar correção" in b.label).click().run()
    _sem_erros(at)
    coluna = {"chuvas": "milimetros", "colheitas": "toneladas", "aplicacoes_aereas": "area_ha"}[tipo]
    assert float(db.escalar(f"SELECT {coluna} FROM {tipo} WHERE id = ?", (int(registro["id"]),))) == novo


def _quadro_avisos_aberto(at) -> bool:
    """Os cartões de contagem só são desenhados com o quadro "Avisos importantes" aberto."""
    return any("Estoque crítico / acabou" in m.label for m in at.metric)


def _banner_avisos(at) -> bool:
    """O antigo bloco fixo "🔔 Avisos — N produto(s)..." acima do menu (removido: a aba Avisos já mostra)."""
    return any(e.label.startswith("🔔 Avisos") for e in at.expander)


def test_insumos_avisos_so_na_aba_e_no_quadro_do_dia(bancos_temporarios):
    """Sem banner fixo no topo. O quadro "Avisos importantes" abre sozinho na 1ª entrada do dia
    (na página, não st.dialog: no 1.40 a janela aberta sozinha perdia o fragment) e some ao fechar."""
    _popular_insumos()
    at = _app(SCRIPT_INSUMOS, "gestor.teste", "gestor").run()
    _sem_erros(at)
    assert not _banner_avisos(at)
    assert _quadro_avisos_aberto(at)
    [b for b in at.button if b.label == "Ver todos os avisos"][0].click().run()
    _sem_erros(at)
    assert at.session_state["_ins_pagina"] == "avisos"
    assert not _quadro_avisos_aberto(at)  # uma vez por dia

    at = _app(SCRIPT_INSUMOS, "outro.gestor", "gestor").run()
    [b for b in at.button if b.label == "Fechar"][0].click().run()
    _sem_erros(at)
    assert not _quadro_avisos_aberto(at)
    at.run()
    assert not _banner_avisos(at) and not _quadro_avisos_aberto(at)


def test_insumos_perfil_insumos_e_operador_sem_telas_de_admin(bancos_temporarios):
    at = _app(SCRIPT_INSUMOS, "op.teste", "insumos", {"_ins_pagina": "auditoria"}).run()
    _sem_erros(at)
    assert at.session_state["usuario"]["perfil"] == "operador"
    assert at.session_state["_ins_pagina"] == "painel"
    assert not any("Auditoria" in o for o in at.button_group(key="_ins_pagina").options)


def test_insumos_cria_usuario_ligado_ao_login_do_rh(bancos_temporarios):
    from modulos.insumos import db

    _sem_erros(_app(SCRIPT_INSUMOS, "Maria Souza", "insumos").run())
    assert db.escalar("SELECT COUNT(*) FROM usuarios WHERE usuario = 'maria.souza'") == 1


def test_rotas_menu_e_rbac_dos_modulos():
    from utils.menu_config import ABAS_CATEGORIAS, ABAS_MENU
    from utils.rbac import PERFIS, pode_acessar

    nomes = {n for n, _ in ABAS_MENU}
    for aba in ("Estoque de Peças", "Insumos Agrícolas", "Abastecimento"):
        assert aba in nomes and ABAS_CATEGORIAS[aba] == "Estoque"
        assert pode_acessar(aba, "gestor") and pode_acessar(aba, "admin")
        assert not pode_acessar(aba, "rh_operacional")
    assert {"almoxarifado", "mecanico", "insumos", "abastecimento"} <= set(PERFIS)
    assert pode_acessar("Estoque de Peças", "mecanico") and not pode_acessar("Insumos Agrícolas", "mecanico")
    assert pode_acessar("Insumos Agrícolas", "insumos") and not pode_acessar("Funcionários", "insumos")
    assert pode_acessar("Abastecimento", "abastecimento") and not pode_acessar("Insumos Agrícolas", "abastecimento")


def test_abastecimento_abre_no_rh_com_dados_de_exemplo(monkeypatch):
    """Modo demonstração: nunca o Supabase do abastecimento (as telas têm suíte própria em
    tests/modulos/abastecimento)."""
    _streamlit_real(monkeypatch)
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    script = "from modulos.abastecimento.integracao import aba_abastecimento\naba_abastecimento()\n"
    at = _app(script, "gestor.teste", "gestor", {"_abs_pagina": "registros"}).run()
    _sem_erros(at)
    assert at.session_state["usuario"] == {"usuario": "gestor.teste", "perfil": "admin"}
    at = _app(script, "frota.teste", "abastecimento").run()
    _sem_erros(at)
    assert at.session_state["usuario"]["perfil"] == "operador" and not any("Histórico" in o for o in at.button_group(key="_abs_pagina").options)


# ── Pessoas do RH nos módulos, NR-31 do aplicador e avisos no Início ──────────────────────────

RH_TESTE = {"ativos": ["JOÃO SILVA", "MARIA SOUZA"], "demitidos": ["PEDRO LIMA"]}


@pytest.fixture
def rh_falso(monkeypatch):
    """Fonte do RH fixa: os testes nunca leem o banco do RH."""
    import utils.pessoas_rh as prh
    monkeypatch.setattr(prh, "pessoas_rh", lambda: RH_TESTE)
    venc = {"MARIASOUZA": (date.today() + timedelta(days=200)).isoformat(),
            "JOAOSILVA": (date.today() - timedelta(days=5)).isoformat()}
    monkeypatch.setattr(prh, "_vencimentos_nr31", lambda: venc)
    return prh


def test_mecanica_mescla_rh_com_terceiros():
    from modulos.mecanica.banco_pedidos import mesclar_pessoas
    extras = ["joão silva", "CARLOS (CONCESSIONÁRIA)", "Pedro Lima"]
    assert mesclar_pessoas(RH_TESTE, extras) == ["CARLOS (CONCESSIONÁRIA)", "JOÃO SILVA", "MARIA SOUZA"]


def test_mecanica_lista_de_pessoas_vem_do_rh(bancos_temporarios, rh_falso):
    from modulos.mecanica import banco_pedidos, database, integracao
    database.inicializar_banco_dados()
    database.executar_sql_escrita("INSERT OR IGNORE INTO lista_mecanicos (Nome) VALUES (?)", ("Pedro Lima",))
    integracao._ligar_pessoas_rh()
    try:
        lista = banco_pedidos.obter_lista("mecanicos")
    finally:
        banco_pedidos.fonte_pessoas_rh = None
    assert "JOÃO SILVA" in lista and "MARIA SOUZA" in lista and "PEDRO LIMA" not in lista


def _funcs_insumos():
    from modulos.insumos import db
    return {r["nome"]: (int(r["id"]), int(r["ativo"])) for _, r in db.funcionarios(False).iterrows()}


def test_insumos_plano_liga_parecidos_cria_e_inativa(bancos_temporarios):
    from modulos.insumos import db, sincronia_rh
    db.iniciar()
    for nome in ("JOAO DA SILVA", "TERCEIRO X", "PEDRO LIMA"):
        db.salvar_simples("funcionarios", nome)
    antes = _funcs_insumos()
    p = sincronia_rh.plano(RH_TESTE, sincronia_rh._funcionarios(), sincronia_rh._apelidos())
    assert [n["rh"] for n in p["novos"]] == ["JOÃO SILVA", "MARIA SOUZA"]
    assert p["novos"][0]["sugestoes"][0]["nome"] == "JOAO DA SILVA"
    assert [f["nome"] for f in p["demitir"]] == ["PEDRO LIMA"]
    assert {f["nome"] for f in p["terceiros"]} == {"JOAO DA SILVA", "TERCEIRO X"}

    feitos = sincronia_rh.aplicar(p, {"JOÃO SILVA": antes["JOAO DA SILVA"][0]})
    assert feitos == {"ligados": 1, "criados": 1, "reativados": 0, "inativados": 1}
    depois = _funcs_insumos()
    assert depois["JOÃO SILVA"] == (antes["JOAO DA SILVA"][0], 1)  # mesmo cadastro (histórico junto)
    assert depois["PEDRO LIMA"][1] == 0 and depois["TERCEIRO X"][1] == 1 and "MARIA SOUZA" in depois
    with db.conectado() as con:  # o nome antigo continua reconhecido nas importações
        assert db.obter_ou_criar_funcionario(con, "João da Silva") == antes["JOAO DA SILVA"][0]


def test_insumos_sincronia_automatica_so_depois_de_confirmar(bancos_temporarios, rh_falso):
    from modulos.insumos import db, sincronia_rh
    db.iniciar()
    sincronia_rh.fonte_pessoas = rh_falso.pessoas_rh
    try:
        sincronia_rh.sincronizar_automatico()
        assert "MARIA SOUZA" not in _funcs_insumos()  # sem confirmação, nada muda
        db.salvar_config(sincronia_rh.CHAVE_CONFIRMADO, "1")
        import streamlit as st
        st.session_state.pop("_ins_rh_sync_ts", None)
        sincronia_rh.sincronizar_automatico()
        assert {"JOÃO SILVA", "MARIA SOUZA"} <= set(_funcs_insumos())
    finally:
        sincronia_rh.fonte_pessoas = None


def test_situacao_nr31_e_aviso_do_aplicador(rh_falso):
    from modulos.insumos import sincronia_rh
    assert rh_falso.situacao_nr31("Maria Souza")[0] == "ok"
    assert rh_falso.situacao_nr31("JOÃO SILVA")[0] == "vencido"
    assert rh_falso.situacao_nr31("ALGUÉM")[0] == "sem"
    sincronia_rh.fonte_nr31 = rh_falso.situacao_nr31
    try:
        assert sincronia_rh.aviso_nr31("MARIA SOUZA") is None
        assert "venceu" in sincronia_rh.aviso_nr31("JOÃO SILVA")
        assert "não tem curso" in sincronia_rh.aviso_nr31("ALGUÉM")
    finally:
        sincronia_rh.fonte_nr31 = None


def test_insumos_tela_cadastros_confirma_ligacao_com_rh(bancos_temporarios, rh_falso):
    _popular_insumos()
    # Cadastros só monta a aba aberta; a ligação com o RH fica na aba Funcionários
    at = _app(SCRIPT_INSUMOS, "gestor.teste", "gestor",
              {"_ins_pagina": "cadastros", "aba_cadastros_ativa": "👷 Funcionários"}).run()
    _sem_erros(at)
    assert any("conferir e ligar" in e.label for e in at.expander)
    at.button(key="ins_rh_confirmar").click().run()
    _sem_erros(at)
    from modulos.insumos import db, sincronia_rh
    assert db.config(sincronia_rh.CHAVE_CONFIRMADO) == "1"
    assert {"JOÃO SILVA", "MARIA SOUZA"} <= set(_funcs_insumos())


def test_inicio_do_rh_mostra_avisos_dos_modulos(bancos_temporarios):
    _popular_insumos()
    script = ("from abas.home_v2 import _faixa_estoque\n"
              "_faixa_estoque(lambda aba: True)\n")
    at = _app(script, "gestor.teste", "gestor").run()
    _sem_erros(at)
    texto = " ".join(m.value for m in at.markdown)
    assert "Estoque de Peças" in texto and "Insumos Agrícolas" in texto
    assert any(b.label == "Abrir Estoque de Peças" for b in at.button)


# ---------------------------------------------------------------- Insumos: editar/excluir/mesclar em lote

def test_insumos_excluir_em_lote_numa_transacao(bancos_temporarios):
    from modulos.insumos import db, lavoura

    _popular_insumos()
    livres = [db.salvar_simples("fazendas", f"FAZ LOTE {i}") or
              int(db.escalar("SELECT id FROM fazendas WHERE nome = ?", (f"FAZ LOTE {i}",))) for i in range(3)]
    com_chuva = int(db.escalar("SELECT id FROM fazendas WHERE nome = 'FAZ LOTE 2'"))
    lavoura.salvar_chuva(date.today(), com_chuva, 10)
    usada = int(db.escalar("SELECT id FROM fazendas WHERE nome = 'SANTA RITA'"))
    excluidos, erros = db.excluir_cadastros("fazendas", livres + [usada])
    assert sorted(excluidos) == sorted(livres[:2])
    assert set(erros) == {com_chuva, usada}
    assert "chuva" in erros[com_chuva] and "movimentação" in erros[usada]
    assert db.escalar("SELECT COUNT(*) FROM fazendas WHERE nome IN ('FAZ LOTE 0', 'FAZ LOTE 1')") == 0
    assert db.verificar_auditoria() == (True, None)
    with pytest.raises(ValueError, match="movimenta"):
        db.excluir_cadastro("fazendas", usada)


def test_insumos_desativar_em_lote(bancos_temporarios):
    from modulos.insumos import db

    _popular_insumos()
    ids = [int(i) for i in db.fazendas()["id"]]
    assert db.desativar_cadastros("fazendas", ids) == len(ids)
    assert db.fazendas().empty and len(db.fazendas(False)) == len(ids)  # a lista guardada se atualiza
    assert db.desativar_cadastros("fazendas", ids) == 0
    assert db.verificar_auditoria() == (True, None)


def test_insumos_mesclar_varios_igual_a_um_por_um(bancos_temporarios):
    """A mesclagem em lote dá o mesmo resultado de mesclar um por vez (chuvas do mesmo dia inclusive)."""
    from modulos.insumos import db, lavoura

    _popular_insumos()
    hoje, ontem = date.today(), date.today() - timedelta(days=1)
    ids = {}
    for nome in ("FAZ A", "FAZ A2", "FAZ A3"):
        db.salvar_simples("fazendas", nome)
        ids[nome] = int(db.escalar("SELECT id FROM fazendas WHERE nome = ?", (nome,)))
    lavoura.salvar_chuva(hoje, ids["FAZ A"], 5)    # o mantido tem o dia: as outras do dia saem
    lavoura.salvar_chuva(hoje, ids["FAZ A2"], 7)
    lavoura.salvar_chuva(ontem, ids["FAZ A2"], 8)  # duas removidas no mesmo dia: vale a 1ª da lista
    lavoura.salvar_chuva(ontem, ids["FAZ A3"], 9)
    santa = int(db.escalar("SELECT id FROM fazendas WHERE nome = 'SANTA RITA'"))
    n_santa = int(db.escalar("SELECT COUNT(*) FROM movimentos WHERE fazenda_id = ?", (santa,)))
    db.mesclar("fazendas", ids["FAZ A"], [ids["FAZ A2"], ids["FAZ A3"], santa, santa])
    chuvas = dict(db.consulta("SELECT data, milimetros FROM chuvas WHERE fazenda_id = ?",
                              (ids["FAZ A"],)).itertuples(index=False, name=None))
    assert chuvas == {hoje.isoformat(): 5, ontem.isoformat(): 8}
    assert db.escalar("SELECT COUNT(*) FROM movimentos WHERE fazenda_id = ?", (ids["FAZ A"],)) == n_santa
    assert db.escalar("SELECT COUNT(*) FROM fazendas WHERE id IN (?, ?, ?)",
                      (ids["FAZ A2"], ids["FAZ A3"], santa)) == 0
    # os nomes removidos viram apelidos (a importação os reconhece)
    with db.transacao() as con:
        assert db.obter_ou_criar_fazenda(con, "faz a2") == ids["FAZ A"]
        assert db.obter_ou_criar_fazenda(con, "Santa Rita") == ids["FAZ A"]
    aud = db.consulta("SELECT descricao FROM auditoria WHERE acao = 'MESCLAR' ORDER BY id")["descricao"].tolist()
    assert len(aud) == 3 and "lançamento(s)" in aud[-1]
    assert db.verificar_auditoria() == (True, None)


def test_insumos_mesclar_produtos_completa_dados_do_primeiro_removido(bancos_temporarios):
    from modulos.insumos import db

    db.iniciar()
    a = db.salvar_produto({"nome": "PROD A"})
    b = db.salvar_produto({"nome": "PROD B", "classe": "Herbicida"})
    c = db.salvar_produto({"nome": "PROD C", "classe": "Inseticida", "principio_ativo": "X"})
    db.mesclar("produtos", a, [b, c])
    p = db.consulta("SELECT classe, principio_ativo FROM produtos WHERE id = ?", (a,)).iloc[0]
    assert (p["classe"], p["principio_ativo"]) == ("Herbicida", "X")


def test_insumos_importacao_le_so_as_abas_de_saida_de_produtos(tmp_path):
    import openpyxl
    from modulos.insumos import importar

    wb = openpyxl.Workbook()
    wb.active.title = "Geral"
    linhas = {"CONTROLE DE SAÍDAS DE PRODUTOS ": ("ROUNDUP", "10 L"),
              "CONTROLE DE SAIDA DE PEÇAS SFS": ("FILTRO DE AR", "2"),
              "CONTROLE DE DIESEL": ("DIESEL S10", "300")}
    for titulo, (produto, qtd) in linhas.items():
        ws = wb.create_sheet(titulo)
        ws.append(["DATA", "PRODUTO", "QTD", "FAZENDA", "FUNCIONÁRIO"])
        ws.append([date(2026, 3, 1), produto, qtd, "SANTA RITA", "JOÃO"])
    wb.save(tmp_path / "p.xlsx")
    dados = importar.ler_planilha(tmp_path / "p.xlsx")
    assert [s["chave"] for s in dados["saidas"]] == ["ROUNDUP"]
    assert "FILTRODEAR" not in dados["catalogo"] and "DIESELS10" not in dados["catalogo"]


def test_insumos_salvar_nao_limpa_os_caches_do_rh(bancos_temporarios, monkeypatch):
    """ok_e_recarregar limpava st.cache_data inteiro (todos os caches do RH) a cada salvar/excluir."""
    import streamlit as st
    from modulos.insumos import avisos, db, ui

    _popular_insumos()
    chamadas = []

    @st.cache_data
    def cache_do_rh():
        chamadas.append(1)
        return 1

    cache_do_rh()
    antes = avisos.resumo_cache()
    db.salvar_simples("fazendas", "FAZ NOVA")  # muda a geração do banco
    monkeypatch.setattr(st, "rerun", lambda *a, **k: None)
    ui.ok_e_recarregar("ok")
    cache_do_rh()
    assert len(chamadas) == 1
    assert avisos.resumo_cache() == antes  # recalculado (geração nova), mesmo resultado
