"""Banco: usuários, senhas, registro de acessos e sessões lembradas ("manter conectado")."""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from .banco_conexao import agora_iso, executar_sql_escrita, get_db_connection, ler_df
from .banco_configuracoes import obter_configuracoes
from .utils import agora_brasilia


# ---------------------------------------------------------------------------
# Usuários, senhas e registro de acessos
# ---------------------------------------------------------------------------

PERFIS = {
    "admin": "👑 Administrador",
    "almoxarife": "📦 Almoxarifado",
    "mecanico": "🔧 Mecânico",
    "consulta": "👁️ Somente consulta",
}
USUARIO_PADRAO, SENHA_PADRAO = "admin", "admin"
TAMANHO_MINIMO_SENHA = 6
_ITERACOES_SENHA = 200_000
_FORMATO_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")
_SENHAS_FRACAS = {SENHA_PADRAO, "123456", "1234567", "12345678", "123456789", "senha123", "abcdef", "abc123", "kitagawa"}


def usuario_logado_login():
    """Login de quem está usando o sistema nesta sessão ('' fora do app)."""
    try:
        return str((st.session_state.get("usuario") or {}).get("Usuario", ""))
    except Exception:
        return ""


def _hash_senha(senha, salt_hex=None):
    salt_hex = salt_hex or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", str(senha).encode("utf-8"), bytes.fromhex(salt_hex), _ITERACOES_SENHA)
    return digest.hex(), salt_hex


def _senha_confere(senha, hash_hex, salt_hex):
    calculado, _ = _hash_senha(senha, salt_hex)
    return hmac.compare_digest(calculado, str(hash_hex))


def validar_nova_senha(senha, confirmacao=None):
    if len(str(senha or "")) < TAMANHO_MINIMO_SENHA:
        raise ValueError(f"A senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
    if confirmacao is not None and senha != confirmacao:
        raise ValueError("A confirmação não é igual à senha.")
    if str(senha).strip().lower() in _SENHAS_FRACAS:
        raise ValueError("Essa senha é fácil demais de adivinhar. Escolha outra.")


def _normalizar_login(usuario):
    login = str(usuario or "").strip().lower()
    if not _FORMATO_USUARIO.match(login):
        raise ValueError(
            "O usuário deve ter de 3 a 30 caracteres: letras minúsculas, números, ponto, hífen ou _ (sem espaços)."
        )
    return login


def _garantir_admin_padrao(cursor):
    if cursor.execute("SELECT COUNT(1) FROM usuarios").fetchone()[0] == 0:
        senha_hash, salt = _hash_senha(SENHA_PADRAO)
        cursor.execute(
            "INSERT INTO usuarios (ID, Usuario, Nome, Perfil, Senha_Hash, Salt, Ativo, Trocar_Senha, Criado_Em) "
            "VALUES (?, ?, 'Administrador', 'admin', ?, ?, 1, 1, ?)",
            (uuid.uuid4().hex, USUARIO_PADRAO, senha_hash, salt, agora_iso()),
        )


def registrar_log(evento, detalhe="", usuario=None):
    try:
        executar_sql_escrita(
            "INSERT INTO log_acessos (ID, Data_Hora, Usuario, Evento, Detalhe) VALUES (?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, agora_iso(), usuario if usuario is not None else usuario_logado_login(), evento, str(detalhe)),
        )
    except Exception:
        pass  # o registro de acesso nunca pode impedir o uso do sistema


def obter_log_acessos(limite=500):
    return ler_df(
        f"SELECT Data_Hora, Usuario, Evento, Detalhe FROM log_acessos ORDER BY Data_Hora DESC, rowid DESC LIMIT {int(limite)}"
    )


_COLUNAS_USUARIO_PUBLICAS = (
    "ID, Usuario, Nome, Perfil, COALESCE(Ativo, 1) AS Ativo, COALESCE(Trocar_Senha, 0) AS Trocar_Senha, "
    "COALESCE(Tentativas_Falhas, 0) AS Tentativas_Falhas, COALESCE(Bloqueado_Ate, '') AS Bloqueado_Ate, "
    "COALESCE(Criado_Em, '') AS Criado_Em, COALESCE(Ultimo_Acesso, '') AS Ultimo_Acesso"
)


def obter_usuarios():
    df = ler_df(f"SELECT {_COLUNAS_USUARIO_PUBLICAS} FROM usuarios ORDER BY Nome")
    for coluna in ("Ativo", "Trocar_Senha", "Tentativas_Falhas"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0).astype(int)
    return df


def obter_usuario(id_usuario):
    df = ler_df(f"SELECT {_COLUNAS_USUARIO_PUBLICAS} FROM usuarios WHERE ID = ?", (id_usuario,))
    if df.empty:
        return None
    dados = df.iloc[0].to_dict()
    for coluna in ("Ativo", "Trocar_Senha", "Tentativas_Falhas"):
        dados[coluna] = int(dados[coluna] or 0)
    return dados


def admin_padrao_pendente():
    """True enquanto o usuário 'admin' ainda usa a senha de fábrica (mostra a dica no login)."""
    conn = get_db_connection()
    try:
        linha = conn.execute(
            "SELECT Senha_Hash, Salt FROM usuarios WHERE Usuario = ? AND COALESCE(Ativo, 1) = 1", (USUARIO_PADRAO,)
        ).fetchone()
    finally:
        conn.close()
    return bool(linha) and _senha_confere(SENHA_PADRAO, linha[0], linha[1])


def autenticar(usuario, senha):
    """Confere usuário e senha. Retorna (dados_do_usuario | None, mensagem_de_erro)."""
    cfg = obter_configuracoes()
    login = str(usuario or "").strip().lower()
    if not login or not senha:
        return None, "Informe o usuário e a senha."
    conn = get_db_connection()
    try:
        linha = conn.execute(
            "SELECT ID, Senha_Hash, Salt, COALESCE(Ativo, 1), COALESCE(Tentativas_Falhas, 0), COALESCE(Bloqueado_Ate, '') "
            "FROM usuarios WHERE Usuario = ?",
            (login,),
        ).fetchone()
        if linha is None:
            registrar_log("Login recusado", "usuário inexistente", usuario=login)
            return None, "Usuário ou senha incorretos."
        id_usuario, senha_hash, salt, ativo, tentativas, bloqueado_ate = linha
        agora = agora_iso()
        if not int(ativo):
            registrar_log("Login recusado", "usuário desativado", usuario=login)
            return None, "Este usuário está desativado. Fale com o administrador."
        if bloqueado_ate and bloqueado_ate > agora:
            falta = datetime.strptime(bloqueado_ate, "%Y-%m-%d %H:%M:%S") - datetime.strptime(agora, "%Y-%m-%d %H:%M:%S")
            minutos = max(1, int(falta.total_seconds() // 60) + 1)
            return None, (
                f"Usuário bloqueado por excesso de tentativas. Tente de novo em {minutos} minuto(s) "
                "ou peça ao administrador para desbloquear."
            )
        if not _senha_confere(senha, senha_hash, salt):
            # soma no próprio banco: tentativas ao mesmo tempo (outra aba, outro aparelho) não se perdem
            conn.execute("UPDATE usuarios SET Tentativas_Falhas = COALESCE(Tentativas_Falhas, 0) + 1 WHERE ID = ?",
                         (id_usuario,))
            tentativas = int(conn.execute("SELECT Tentativas_Falhas FROM usuarios WHERE ID = ?",
                                          (id_usuario,)).fetchall()[0][0] or 0)
            limite = int(cfg["tentativas_bloqueio"])
            if limite and tentativas >= limite:
                ate = (agora_brasilia() + timedelta(minutes=int(cfg["minutos_bloqueio"]))).strftime("%Y-%m-%d %H:%M:%S")
                conn.execute("UPDATE usuarios SET Tentativas_Falhas = 0, Bloqueado_Ate = ? WHERE ID = ?", (ate, id_usuario))
                conn.commit()
                registrar_log("Usuário bloqueado", f"{limite} tentativas erradas", usuario=login)
                return None, f"Senha errada {limite} vezes: usuário bloqueado por {cfg['minutos_bloqueio']} minuto(s)."
            conn.commit()
            registrar_log("Login recusado", "senha incorreta", usuario=login)
            restantes = f" Restam {limite - tentativas} tentativa(s) antes do bloqueio." if limite else ""
            return None, "Usuário ou senha incorretos." + restantes
        conn.execute(
            "UPDATE usuarios SET Tentativas_Falhas = 0, Bloqueado_Ate = '', Ultimo_Acesso = ? WHERE ID = ?", (agora, id_usuario)
        )
        conn.commit()
    finally:
        conn.close()
    registrar_log("Login", "", usuario=login)
    return obter_usuario(id_usuario), ""


def _contar_admins_ativos(conn, exceto_id=None):
    return conn.execute(
        "SELECT COUNT(1) FROM usuarios WHERE Perfil = 'admin' AND COALESCE(Ativo, 1) = 1 AND ID <> ?", (exceto_id or "",)
    ).fetchone()[0]


def criar_usuario(usuario, nome, senha, perfil, trocar_senha=True, confirmacao=None):
    login = _normalizar_login(usuario)
    if not str(nome or "").strip():
        raise ValueError("Informe o nome da pessoa.")
    if perfil not in PERFIS:
        raise ValueError("Perfil inválido.")
    validar_nova_senha(senha, confirmacao)
    conn = get_db_connection()
    try:
        if conn.execute("SELECT 1 FROM usuarios WHERE Usuario = ?", (login,)).fetchone():
            raise ValueError(f"O usuário '{login}' já existe.")
        senha_hash, salt = _hash_senha(senha)
        id_usuario = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO usuarios (ID, Usuario, Nome, Perfil, Senha_Hash, Salt, Ativo, Trocar_Senha, Criado_Em) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (id_usuario, login, str(nome).strip(), perfil, senha_hash, salt, 1 if trocar_senha else 0, agora_iso()),
        )
        conn.commit()
    finally:
        conn.close()
    registrar_log("Usuário criado", f"{login} ({PERFIS[perfil]})")
    return id_usuario


def atualizar_usuario(id_usuario, nome, perfil, ativo):
    if not str(nome or "").strip():
        raise ValueError("Informe o nome da pessoa.")
    if perfil not in PERFIS:
        raise ValueError("Perfil inválido.")
    conn = get_db_connection()
    try:
        atual = conn.execute("SELECT Usuario, Perfil, COALESCE(Ativo, 1) FROM usuarios WHERE ID = ?", (id_usuario,)).fetchone()
        if atual is None:
            raise ValueError("Usuário não encontrado.")
        era_admin_ativo = atual[1] == "admin" and int(atual[2])
        if era_admin_ativo and (perfil != "admin" or not ativo) and _contar_admins_ativos(conn, exceto_id=id_usuario) == 0:
            raise ValueError("Este é o único administrador ativo: ele não pode perder o perfil nem ser desativado.")
        conn.execute(
            "UPDATE usuarios SET Nome = ?, Perfil = ?, Ativo = ? WHERE ID = ?",
            (str(nome).strip(), perfil, 1 if ativo else 0, id_usuario),
        )
        if not ativo:
            conn.execute("DELETE FROM sessoes WHERE ID_Usuario = ?", (id_usuario,))
        conn.commit()
    finally:
        conn.close()
    registrar_log("Usuário alterado", f"{atual[0]}: {PERFIS[perfil]}, {'ativo' if ativo else 'desativado'}")


def redefinir_senha(id_usuario, nova_senha, trocar_no_proximo_login=True, confirmacao=None):
    """Usado pelo administrador para definir uma senha nova para alguém."""
    validar_nova_senha(nova_senha, confirmacao)
    senha_hash, salt = _hash_senha(nova_senha)
    conn = get_db_connection()
    try:
        login = conn.execute("SELECT Usuario FROM usuarios WHERE ID = ?", (id_usuario,)).fetchone()
        if login is None:
            raise ValueError("Usuário não encontrado.")
        conn.execute(
            "UPDATE usuarios SET Senha_Hash = ?, Salt = ?, Trocar_Senha = ?, Tentativas_Falhas = 0, Bloqueado_Ate = '' "
            "WHERE ID = ?",
            (senha_hash, salt, 1 if trocar_no_proximo_login else 0, id_usuario),
        )
        conn.execute("DELETE FROM sessoes WHERE ID_Usuario = ?", (id_usuario,))
        conn.commit()
    finally:
        conn.close()
    registrar_log("Senha redefinida", login[0])


def alterar_propria_senha(id_usuario, senha_atual, nova_senha, confirmacao, token_atual=None):
    conn = get_db_connection()
    try:
        linha = conn.execute("SELECT Usuario, Senha_Hash, Salt FROM usuarios WHERE ID = ?", (id_usuario,)).fetchone()
    finally:
        conn.close()
    if linha is None:
        raise ValueError("Usuário não encontrado.")
    if not _senha_confere(senha_atual, linha[1], linha[2]):
        raise ValueError("A senha atual está errada.")
    if senha_atual == nova_senha:
        raise ValueError("A nova senha precisa ser diferente da atual.")
    validar_nova_senha(nova_senha, confirmacao)
    senha_hash, salt = _hash_senha(nova_senha)
    executar_sql_escrita(
        "UPDATE usuarios SET Senha_Hash = ?, Salt = ?, Trocar_Senha = 0 WHERE ID = ?", (senha_hash, salt, id_usuario)
    )
    encerrar_sessoes_usuario(id_usuario, exceto_token=token_atual)
    registrar_log("Senha alterada", "pelo próprio usuário", usuario=linha[0])


def desbloquear_usuario(id_usuario):
    executar_sql_escrita("UPDATE usuarios SET Tentativas_Falhas = 0, Bloqueado_Ate = '' WHERE ID = ?", (id_usuario,))
    registrar_log("Usuário desbloqueado", id_usuario)


def excluir_usuario(id_usuario, id_quem_exclui=None):
    if id_quem_exclui and id_usuario == id_quem_exclui:
        raise ValueError("Você não pode excluir o seu próprio usuário.")
    conn = get_db_connection()
    try:
        atual = conn.execute("SELECT Usuario, Perfil, COALESCE(Ativo, 1) FROM usuarios WHERE ID = ?", (id_usuario,)).fetchone()
        if atual is None:
            raise ValueError("Usuário não encontrado.")
        if atual[1] == "admin" and int(atual[2]) and _contar_admins_ativos(conn, exceto_id=id_usuario) == 0:
            raise ValueError("Este é o único administrador ativo e não pode ser excluído.")
        conn.execute("DELETE FROM sessoes WHERE ID_Usuario = ?", (id_usuario,))
        conn.execute("DELETE FROM usuarios WHERE ID = ?", (id_usuario,))
        conn.commit()
    finally:
        conn.close()
    registrar_log("Usuário excluído", atual[0])


# ---------------------------------------------------------------------------
# Sessões lembradas ("manter conectado")
# ---------------------------------------------------------------------------

TOLERANCIA_TROCA_MINUTOS = 10  # o código anterior do cookie ainda vale por este tempo depois de trocado


def _hash_token(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def familia_aparelho(agente):
    """Navegador + sistema (ex.: 'Chrome no Android'). Não muda quando o navegador se atualiza."""
    agente = str(agente or "")
    sistema = next((n for chave, n in (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"),
                                        ("Windows", "Windows"), ("Mac OS", "Mac"), ("Linux", "Linux")) if chave in agente), "Aparelho")
    navegador = next((n for chave, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Chrome/", "Chrome"),
                                          ("Firefox/", "Firefox"), ("Safari/", "Safari")) if chave in agente), "navegador")
    return f"{navegador} no {sistema}"


def criar_sessao(id_usuario, dias, aparelho=""):
    """Cria uma sessão lembrada e devolve o token (só o hash fica no banco)."""
    token = secrets.token_urlsafe(32)
    agora = agora_brasilia()
    executar_sql_escrita(
        "INSERT INTO sessoes (Token_Hash, ID_Usuario, Criado_Em, Expira_Em, Ultimo_Uso, Aparelho, Entrada) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            _hash_token(token),
            id_usuario,
            agora.strftime("%Y-%m-%d %H:%M:%S"),
            (agora + timedelta(days=max(int(dias), 1))).strftime("%Y-%m-%d %H:%M:%S"),
            agora.strftime("%Y-%m-%d %H:%M:%S"),
            str(aparelho or "")[:300],
            uuid.uuid4().hex,
        ),
    )
    return token


def validar_sessao(token, aparelho=None):
    """Usuário dono do token, se a sessão ainda vale e o usuário está ativo. Senão None.

    Com `aparelho` (User-Agent), o token só vale no mesmo tipo de navegador/sistema em que foi criado:
    um cookie copiado para outro aparelho é recusado e a sessão é encerrada.
    """
    if not token:
        return None
    agora = agora_iso()
    conn = get_db_connection()
    try:
        linha = conn.execute(
            "SELECT s.ID_Usuario, COALESCE(s.Aparelho, '') FROM sessoes s JOIN usuarios u ON u.ID = s.ID_Usuario "
            "WHERE s.Token_Hash = ? AND s.Expira_Em > ? AND COALESCE(u.Ativo, 1) = 1",
            (_hash_token(token), agora),
        ).fetchone()
        if linha is None:
            return None
        if aparelho is not None and linha[1] and familia_aparelho(linha[1]) != familia_aparelho(aparelho):
            conn.execute("DELETE FROM sessoes WHERE Token_Hash = ?", (_hash_token(token),))
            conn.commit()
            registrar_log("Sessão recusada", f"cookie usado em {familia_aparelho(aparelho)}, criado em {familia_aparelho(linha[1])}")
            return None
        conn.execute("UPDATE sessoes SET Ultimo_Uso = ? WHERE Token_Hash = ?", (agora, _hash_token(token)))
        conn.execute("UPDATE usuarios SET Ultimo_Acesso = ? WHERE ID = ?", (agora, linha[0]))
        conn.execute("DELETE FROM sessoes WHERE Expira_Em <= ?", (agora,))  # limpeza das vencidas
        conn.commit()
    finally:
        conn.close()
    return obter_usuario(linha[0])


def renovar_sessao(token, aparelho=""):
    """Troca o token por um novo (mesma validade). Devolve o novo token, ou None se o antigo não vale.

    O antigo continua valendo por TOLERANCIA_TROCA_MINUTOS: o código novo só chega ao navegador quando
    a página termina de carregar, e um F5 antes disso ainda manda o antigo (sem a tolerância, volta ao login).
    Códigos da mesma entrada que o navegador nunca recebeu (F5 seguidos) são apagados aqui.
    """
    if not token:
        return None
    agora = agora_brasilia()
    agora_txt = agora.strftime("%Y-%m-%d %H:%M:%S")
    tolerancia = (agora + timedelta(minutes=TOLERANCIA_TROCA_MINUTOS)).strftime("%Y-%m-%d %H:%M:%S")
    recente = (agora - timedelta(minutes=TOLERANCIA_TROCA_MINUTOS)).strftime("%Y-%m-%d %H:%M:%S")
    hash_antigo = _hash_token(token)
    conn = get_db_connection()
    try:
        linha = conn.execute(
            "SELECT ID_Usuario, Criado_Em, Expira_Em, COALESCE(NULLIF(Entrada, ''), Token_Hash) FROM sessoes "
            "WHERE Token_Hash = ? AND Expira_Em > ?",
            (hash_antigo, agora_txt),
        ).fetchone()
        if linha is None:
            return None
        entrada = linha[3]
        novo = secrets.token_urlsafe(32)
        # O navegador guarda um só código: os outros desta entrada que não são o atual nem recém-criados
        # (gravação ainda a caminho) ficaram para trás.
        conn.execute(
            "DELETE FROM sessoes WHERE Entrada = ? AND Token_Hash <> ? AND Ultimo_Uso < ?",
            (entrada, hash_antigo, recente),
        )
        conn.execute(
            "UPDATE sessoes SET Substituida = 1, Entrada = ?, "
            "Expira_Em = CASE WHEN Expira_Em < ? THEN Expira_Em ELSE ? END WHERE Token_Hash = ?",
            (entrada, tolerancia, tolerancia, hash_antigo),
        )
        conn.execute(
            "INSERT INTO sessoes (Token_Hash, ID_Usuario, Criado_Em, Expira_Em, Ultimo_Uso, Aparelho, Substituida, Entrada) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (_hash_token(novo), linha[0], linha[1], linha[2], agora_txt, str(aparelho or "")[:300], entrada),
        )
        conn.commit()
    finally:
        conn.close()
    return novo


def encerrar_sessao(token):
    """Encerra a sessão do token e os outros códigos da mesma entrada (trocados a cada F5)."""
    if not token:
        return
    hash_token = _hash_token(token)
    executar_sql_escrita(
        "DELETE FROM sessoes WHERE Token_Hash = ? OR Entrada IN "
        "(SELECT Entrada FROM sessoes WHERE Token_Hash = ? AND Entrada <> '')",
        (hash_token, hash_token),
    )


def encerrar_sessoes_usuario(id_usuario, exceto_token=None):
    """Desconecta o usuário de todos os aparelhos (menos, opcionalmente, o atual)."""
    hash_atual = _hash_token(exceto_token) if exceto_token else ""
    # mantém a entrada atual inteira (o código anterior pode estar na tolerância da troca)
    executar_sql_escrita(
        "DELETE FROM sessoes WHERE ID_Usuario = ? AND Token_Hash <> ? AND COALESCE(Entrada, '') NOT IN "
        "(SELECT Entrada FROM sessoes WHERE Token_Hash = ? AND Entrada <> '')",
        (id_usuario, hash_atual, hash_atual),
    )


def obter_sessoes_usuario(id_usuario):
    return ler_df(
        "SELECT Token_Hash, Criado_Em, Ultimo_Uso, Expira_Em, Aparelho FROM sessoes "
        "WHERE ID_Usuario = ? AND Expira_Em > ? AND COALESCE(Substituida, 0) = 0 ORDER BY Ultimo_Uso DESC",
        (id_usuario, agora_iso()),
    )
