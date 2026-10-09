"""Usuários, login, permissões, configurações/tema e PDF."""
import os

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest


def _sem_erros(at):
    assert not at.exception, [e.value for e in at.exception]


def _id(banco, login):
    usuarios = banco.obter_usuarios()
    return usuarios.loc[usuarios["Usuario"] == login, "ID"].iloc[0]


# ---------------------------------------------------------------------------
# Banco: usuários e senhas
# ---------------------------------------------------------------------------

def test_admin_padrao_criado_com_troca_obrigatoria(banco):
    usuarios = banco.obter_usuarios()
    assert usuarios["Usuario"].tolist() == ["admin"]
    assert usuarios.iloc[0]["Perfil"] == "admin" and usuarios.iloc[0]["Trocar_Senha"] == 1
    assert banco.admin_padrao_pendente()
    dados, erro = banco.autenticar("ADMIN ", "admin")
    assert dados is not None and erro == ""


def test_senha_guardada_com_hash(banco):
    banco.criar_usuario("joao", "João", "SenhaForte9", "mecanico", confirmacao="SenhaForte9")
    conn = banco.get_db_connection()
    try:
        senha_hash, salt = conn.execute("SELECT Senha_Hash, Salt FROM usuarios WHERE Usuario = 'joao'").fetchone()
    finally:
        conn.close()
    assert "SenhaForte9" not in senha_hash and len(senha_hash) == 64 and len(salt) == 32


def test_validacoes_ao_criar_usuario(banco):
    with pytest.raises(ValueError, match="pelo menos"):
        banco.criar_usuario("maria", "Maria", "123", "consulta")
    with pytest.raises(ValueError, match="confirmação"):
        banco.criar_usuario("maria", "Maria", "SenhaForte9", "consulta", confirmacao="Outra")
    with pytest.raises(ValueError, match="fácil"):
        banco.criar_usuario("maria", "Maria", "123456", "consulta")
    with pytest.raises(ValueError, match="3 a 30"):
        banco.criar_usuario("Maria Silva", "Maria", "SenhaForte9", "consulta")
    with pytest.raises(ValueError, match="Perfil"):
        banco.criar_usuario("maria", "Maria", "SenhaForte9", "chefe")
    banco.criar_usuario("Maria.S", "Maria", "SenhaForte9", "consulta")
    assert "maria.s" in banco.obter_usuarios()["Usuario"].tolist()
    with pytest.raises(ValueError, match="já existe"):
        banco.criar_usuario("maria.s", "Outra", "SenhaForte9", "consulta")


def test_login_errado_bloqueia_depois_de_5_tentativas(banco):
    banco.criar_usuario("ana", "Ana", "SenhaForte9", "almoxarife", trocar_senha=False)
    for tentativa in range(4):
        dados, erro = banco.autenticar("ana", "errada")
        assert dados is None and "incorretos" in erro
    dados, erro = banco.autenticar("ana", "errada")
    assert dados is None and "bloqueado" in erro
    dados, erro = banco.autenticar("ana", "SenhaForte9")  # mesmo com a senha certa
    assert dados is None and "bloqueado" in erro.lower()
    banco.desbloquear_usuario(_id(banco, "ana"))
    dados, erro = banco.autenticar("ana", "SenhaForte9")
    assert dados is not None
    eventos = banco.obter_log_acessos()["Evento"].tolist()
    assert "Usuário bloqueado" in eventos and "Login" in eventos


def test_usuario_inexistente_e_desativado(banco):
    assert banco.autenticar("ninguem", "x")[0] is None
    assert banco.autenticar("", "")[1] == "Informe o usuário e a senha."
    banco.criar_usuario("pedro", "Pedro", "SenhaForte9", "consulta")
    banco.atualizar_usuario(_id(banco, "pedro"), "Pedro", "consulta", ativo=False)
    dados, erro = banco.autenticar("pedro", "SenhaForte9")
    assert dados is None and "desativado" in erro


def test_trocar_e_redefinir_senha(banco):
    banco.criar_usuario("lucas", "Lucas", "SenhaForte9", "mecanico")
    id_lucas = _id(banco, "lucas")
    with pytest.raises(ValueError, match="atual está errada"):
        banco.alterar_propria_senha(id_lucas, "errada", "OutraSenha9", "OutraSenha9")
    with pytest.raises(ValueError, match="diferente"):
        banco.alterar_propria_senha(id_lucas, "SenhaForte9", "SenhaForte9", "SenhaForte9")
    banco.alterar_propria_senha(id_lucas, "SenhaForte9", "OutraSenha9", "OutraSenha9")
    assert banco.obter_usuario(id_lucas)["Trocar_Senha"] == 0
    assert banco.autenticar("lucas", "OutraSenha9")[0] is not None
    banco.redefinir_senha(id_lucas, "Provisoria9", trocar_no_proximo_login=True)
    assert banco.obter_usuario(id_lucas)["Trocar_Senha"] == 1
    assert banco.autenticar("lucas", "Provisoria9")[0] is not None


def test_protecao_do_ultimo_administrador(banco):
    id_admin = _id(banco, "admin")
    with pytest.raises(ValueError, match="único administrador"):
        banco.atualizar_usuario(id_admin, "Administrador", "consulta", ativo=True)
    with pytest.raises(ValueError, match="único administrador"):
        banco.atualizar_usuario(id_admin, "Administrador", "admin", ativo=False)
    with pytest.raises(ValueError, match="único administrador"):
        banco.excluir_usuario(id_admin)
    banco.criar_usuario("chefe", "Chefe", "SenhaForte9", "admin")
    with pytest.raises(ValueError, match="próprio"):
        banco.excluir_usuario(id_admin, id_quem_exclui=id_admin)
    banco.excluir_usuario(id_admin, id_quem_exclui=_id(banco, "chefe"))
    assert "admin" not in banco.obter_usuarios()["Usuario"].tolist()


def test_movimentacao_registra_quem_lancou(banco):
    import streamlit as st

    st.session_state["usuario"] = {"Usuario": "ana", "Perfil": "almoxarife", "Nome": "Ana"}
    try:
        banco.movimentar_estoque("AXE24510", banco.ENTRADA, 1)
    finally:
        del st.session_state["usuario"]
    assert banco.obter_movimentacoes(codigo="AXE24510", limite=1).iloc[0]["Usuario"] == "ana"


# ---------------------------------------------------------------------------
# Configurações
# ---------------------------------------------------------------------------

def test_configuracoes_padrao_salvar_e_restaurar(banco):
    cfg = banco.obter_configuracoes()
    assert cfg["tema"] == "auto" and cfg["dias_consumo"] == 90 and cfg["exigir_responsavel_saida"] is True
    banco.salvar_configuracoes({"tema": "escuro", "dias_consumo": 30, "exigir_responsavel_saida": False, "nome_empresa": " Oficina X "})
    cfg = banco.obter_configuracoes()
    assert cfg["tema"] == "escuro" and cfg["dias_consumo"] == 30 and cfg["exigir_responsavel_saida"] is False
    assert cfg["nome_empresa"] == "Oficina X"
    with pytest.raises(ValueError):
        banco.salvar_configuracoes({"nao_existe": 1})
    with pytest.raises(ValueError):
        banco.salvar_configuracoes({"dias_consumo": -1})
    banco.restaurar_configuracoes_padrao()
    assert banco.obter_configuracoes()["tema"] == "auto"


def test_opcoes_de_tema():
    from configuracoes import CORES_DESTAQUE, opcoes_tema

    assert opcoes_tema({"tema": "auto"}) == {"theme.base": None, "theme.primaryColor": None}
    escuro = opcoes_tema({"tema": "escuro", "cor_destaque": "Azul"})
    assert escuro == {"theme.base": "dark", "theme.primaryColor": CORES_DESTAQUE["Azul"][1]}
    claro = opcoes_tema({"tema": "claro", "cor_destaque": "inexistente"})
    assert claro == {"theme.base": "light", "theme.primaryColor": CORES_DESTAQUE["Verde Kitagawa"][0]}


def test_regra_sem_responsavel_libera_saida(banco):
    banco.salvar_configuracoes({"exigir_responsavel_saida": False})
    at = AppTest.from_string("import estoque\nestoque.pagina_movimentar()\n", default_timeout=60)
    at.session_state["mov_tipo"] = banco.SAIDA
    at.session_state["mov_codigo"] = "AXE24510"
    at.run()
    _sem_erros(at)
    assert not at.button(key="mov_ok_0").disabled


# ---------------------------------------------------------------------------
# Telas de usuários e permissões
# ---------------------------------------------------------------------------

def test_consulta_nao_pode_movimentar(banco):
    import streamlit as st

    at = AppTest.from_string("import estoque\nestoque.pagina_movimentar()\n", default_timeout=60)
    at.session_state["usuario"] = {"ID": "x", "Usuario": "c", "Nome": "C", "Perfil": "consulta"}
    at.run()
    _sem_erros(at)
    assert any("só pode consultar" in i.value for i in at.info)
    st.session_state.clear()


@pytest.mark.parametrize("funcao", ["pagina_usuarios", "pagina_minha_conta"])
def test_telas_de_usuario_abrem(banco, funcao):
    at = AppTest.from_string(f"import auth\nauth.{funcao}()\n", default_timeout=60)
    at.session_state["usuario"] = banco.obter_usuario(_id(banco, "admin"))
    at.run()
    _sem_erros(at)


def test_dialogo_novo_usuario(banco):
    at = AppTest.from_string("import auth\nauth.dialogo_novo_usuario.__wrapped__()\n", default_timeout=60).run()
    _sem_erros(at)
    campos = {t.label: t for t in at.text_input}
    campos["Nome da pessoa *"].input("Carlos Campo")
    campos["Usuário para entrar *"].input("carlos")
    [t for t in at.text_input if t.label.startswith("Senha provisória")][0].input("Campo2026")
    campos["Repita a senha *"].input("Campo2026")
    [b for b in at.button if "Criar usuário" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert "carlos" in banco.obter_usuarios()["Usuario"].tolist()


def test_minha_conta_troca_senha(banco):
    banco.criar_usuario("bia", "Bia", "SenhaForte9", "consulta", trocar_senha=False)
    at = AppTest.from_string("import auth\nauth.pagina_minha_conta()\n", default_timeout=60)
    at.session_state["usuario"] = banco.obter_usuario(_id(banco, "bia"))
    at.run()
    at.text_input(key="conta_atual").input("SenhaForte9")
    at.text_input(key="conta_nova").input("NovaSenha7")
    at.text_input(key="conta_confirmar").input("NovaSenha7")
    [b for b in at.button if "Trocar senha" in b.label][0].click()
    at.run()
    _sem_erros(at)
    assert banco.autenticar("bia", "NovaSenha7")[0] is not None


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def test_pdf_aceita_emoji_e_acento():
    from utils import gerar_pdf_completo, texto_pdf

    df = pd.DataFrame([{
        "Data_Hora": "03/10/2026 10:00:00", "Maquina": "Colhedora CH 1", "Mecanico": "João (Oficina)",
        "Tipo": "Corretiva", "Status": "⚠️ Parado por Falta de Peça", "Horimetro": 1200,
    }])
    assert gerar_pdf_completo(df)[:5] == b"%PDF-"
    assert texto_pdf("🔧 Em Manutenção") == "Em Manutenção"
    assert texto_pdf(None) == ""


# ---------------------------------------------------------------------------
# Manter conectado (sessões lembradas)
# ---------------------------------------------------------------------------

def test_sessao_lembrada_valida_e_encerra(banco):
    id_admin = _id(banco, "admin")
    token = banco.criar_sessao(id_admin, 30, "Mozilla/5.0 (Windows NT 10.0) Chrome/120")
    assert banco.validar_sessao(token)["Usuario"] == "admin"
    assert banco.validar_sessao("token-falso") is None
    assert banco.validar_sessao("") is None
    conn = banco.get_db_connection()
    try:
        guardado = conn.execute("SELECT Token_Hash FROM sessoes").fetchone()[0]
    finally:
        conn.close()
    assert guardado != token  # só o hash fica no banco
    banco.encerrar_sessao(token)
    assert banco.validar_sessao(token) is None


def test_sessao_vencida_nao_vale(banco):
    token = banco.criar_sessao(_id(banco, "admin"), 1)
    banco.executar_sql_escrita("UPDATE sessoes SET Expira_Em = '2000-01-01 00:00:00'")
    assert banco.validar_sessao(token) is None


def test_trocar_senha_ou_desativar_desconecta_aparelhos(banco):
    banco.criar_usuario("rui", "Rui", "SenhaForte9", "consulta", trocar_senha=False)
    id_rui = _id(banco, "rui")
    este = banco.criar_sessao(id_rui, 30)
    outro = banco.criar_sessao(id_rui, 30)
    banco.alterar_propria_senha(id_rui, "SenhaForte9", "OutraSenha9", "OutraSenha9", token_atual=este)
    assert banco.validar_sessao(este) is not None and banco.validar_sessao(outro) is None
    banco.redefinir_senha(id_rui, "Provisoria9")
    assert banco.validar_sessao(este) is None
    novo = banco.criar_sessao(id_rui, 30)
    banco.atualizar_usuario(id_rui, "Rui", "consulta", ativo=False)
    assert banco.validar_sessao(novo) is None


def test_descrever_aparelho():
    from auth import descrever_aparelho

    assert descrever_aparelho("Mozilla/5.0 (Linux; Android 14) Chrome/126 Mobile Safari/537") == "Chrome no Android"
    assert descrever_aparelho("Mozilla/5.0 (Windows NT 10.0; Win64) Chrome/126 Edg/126") == "Edge no Windows"
    assert descrever_aparelho("") == "navegador no Aparelho"


def test_cookie_so_vale_no_mesmo_tipo_de_aparelho(banco):
    chrome_win = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
    chrome_win_novo = chrome_win.replace("Chrome/126.0", "Chrome/131.0")  # navegador atualizado continua valendo
    firefox_linux = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
    token = banco.criar_sessao(_id(banco, "admin"), 30, chrome_win)
    assert banco.validar_sessao(token, aparelho=chrome_win_novo) is not None
    assert banco.validar_sessao(token, aparelho=firefox_linux) is None
    assert banco.validar_sessao(token, aparelho=chrome_win) is None  # recusado = sessão encerrada
    assert "Sessão recusada" in banco.obter_log_acessos()["Evento"].tolist()


def test_renovar_sessao_troca_o_codigo(banco):
    id_admin = _id(banco, "admin")
    token = banco.criar_sessao(id_admin, 30, "UA")
    novo = banco.renovar_sessao(token, "UA")
    assert novo and novo != token
    assert banco.validar_sessao(novo)["Usuario"] == "admin"
    # F5 antes do código novo chegar ao navegador: o antigo ainda vale por alguns minutos
    assert banco.validar_sessao(token)["Usuario"] == "admin"
    assert len(banco.obter_sessoes_usuario(id_admin)) == 1, "o código antigo não aparece como outro aparelho"
    banco.executar_sql_escrita("UPDATE sessoes SET Expira_Em = '2000-01-01 00:00:00' WHERE Substituida = 1")
    assert banco.validar_sessao(token) is None and banco.validar_sessao(novo) is not None
    assert banco.renovar_sessao("nao-existe") is None


def test_renovar_sessao_varias_vezes_sem_o_navegador_receber(banco):
    """F5 seguidos com o mesmo cookie: cada troca vale, e as que ficaram para trás são limpas depois."""
    id_admin = _id(banco, "admin")
    token = banco.criar_sessao(id_admin, 30, "UA")
    perdido = banco.renovar_sessao(token, "UA")      # nunca chegou ao navegador
    recebido = banco.renovar_sessao(token, "UA")     # este chegou
    assert banco.validar_sessao(perdido) is not None and banco.validar_sessao(recebido) is not None
    banco.executar_sql_escrita("UPDATE sessoes SET Ultimo_Uso = '2000-01-01 00:00:00'")
    seguinte = banco.renovar_sessao(recebido, "UA")
    assert banco.validar_sessao(perdido) is None, "código que o navegador nunca recebeu é apagado"
    assert banco.validar_sessao(seguinte) is not None
    assert len(banco.obter_sessoes_usuario(id_admin)) == 1


def test_sair_encerra_tambem_o_codigo_anterior(banco):
    id_admin = _id(banco, "admin")
    token = banco.criar_sessao(id_admin, 30, "UA")
    outro_aparelho = banco.criar_sessao(id_admin, 30, "UA")
    novo = banco.renovar_sessao(token, "UA")
    banco.encerrar_sessao(novo)
    assert banco.validar_sessao(token) is None and banco.validar_sessao(novo) is None
    assert banco.validar_sessao(outro_aparelho) is not None
    # "desconectar os outros aparelhos" mantém a entrada atual inteira
    atual = banco.renovar_sessao(outro_aparelho, "UA")
    terceiro = banco.criar_sessao(id_admin, 30, "UA")
    banco.encerrar_sessoes_usuario(id_admin, exceto_token=atual)
    assert banco.validar_sessao(atual) is not None and banco.validar_sessao(outro_aparelho) is not None
    assert banco.validar_sessao(terceiro) is None


def test_cookie_marcado_strict_e_secure_em_https():
    from auth import _script_cookie

    script = _script_cookie("abc", 60)
    assert "SameSite=Strict" in script and "https:" in script and "Secure" in script and "Max-Age=60" in script
