# =================================================================
# DB.PY — Camada de acesso ao Supabase
# =================================================================
import base64
import hashlib
import hmac
from datetime import datetime, timezone

import bcrypt
import streamlit as st
from supabase import create_client, Client
import pandas as pd


# ── Senhas ────────────────────────────────────────────────────────
# Senhas novas usam bcrypt ("$2b$..."). As antigas (SHA-256 sem sal) continuam
# funcionando e são convertidas para bcrypt no primeiro login de cada usuário.
def _bytes_senha(senha: str) -> bytes:
    # O bcrypt só considera 72 bytes (e a versão 5 dá erro acima disso)
    return senha.encode("utf-8")[:72]


def _hash(senha: str) -> str:
    return bcrypt.hashpw(_bytes_senha(senha), bcrypt.gensalt()).decode()


def _hash_antigo(senha: str) -> str:
    return hashlib.sha256(senha.encode()).hexdigest()


def senha_antiga(guardado: str) -> bool:
    return not str(guardado or "").startswith("$2")


def _senha_confere(senha: str, guardado: str) -> bool:
    guardado = str(guardado or "")
    if not guardado:
        return False
    if senha_antiga(guardado):
        return hmac.compare_digest(guardado, _hash_antigo(senha))
    try:
        return bcrypt.checkpw(_bytes_senha(senha), guardado.encode())
    except ValueError:
        return False


@st.cache_resource
def get_client() -> Client:
    url = st.secrets["supabase"]["url"]
    key = st.secrets["supabase"]["key"]
    return create_client(url, key)


def _tabela(dados, colunas_texto=()) -> pd.DataFrame:
    """DataFrame a partir do Supabase com campos de texto vazios como "".
    (No pandas 3 o vazio vira NaN, que aparecia como "nan" e quebrava telas.)"""
    df = pd.DataFrame(dados) if dados else pd.DataFrame()
    for c in colunas_texto:
        if c in df.columns:
            df[c] = df[c].fillna("").astype(str)
        else:
            df[c] = ""
    return df


def _formatar_datas(df: pd.DataFrame) -> pd.DataFrame:
    """Converte coluna 'data' para datetime e cria 'data_fmt' em dd/mm/aaaa."""
    if "data" in df.columns:
        df["data"] = pd.to_datetime(df["data"], errors="coerce")
        df["data_fmt"] = df["data"].dt.strftime("%d/%m/%Y")
    return df


# ── Autenticação ──────────────────────────────────────────────────
def verificar_login(usuario: str, senha: str) -> dict | None:
    """Confere usuário e senha. Devolve os dados do usuário (sem a senha)."""
    sb = get_client()
    res = sb.table("usuarios").select("*").eq(
        "usuario", usuario.strip()).eq("ativo", True).execute()
    if not res.data: return None
    u = res.data[0]
    if not _senha_confere(senha, u.get("senha_hash")):
        return None
    if senha_antiga(u.get("senha_hash")):
        # Converte a senha antiga para bcrypt sem o usuário perceber
        try:
            sb.table("usuarios").update({"senha_hash": _hash(senha)}).eq(
                "id", u["id"]).execute()
            registrar_historico("senha convertida", "usuarios", u["usuario"],
                                detalhe="Senha convertida para bcrypt no login",
                                por=u["usuario"])
        except Exception:
            pass
    return {k: v for k, v in u.items() if k != "senha_hash"}


# ── "Lembrar neste dispositivo" ───────────────────────────────────
# O navegador guarda um token assinado (cookie) com o usuário e a validade.
# A assinatura inclui a senha atual: trocar a senha invalida os tokens antigos.
DIAS_LEMBRAR = 30


def _segredo_token() -> bytes:
    sec = st.secrets.get("auth", {}).get("cookie_secret") or st.secrets["supabase"]["key"]
    return str(sec).encode()


def _assinar(usuario: str, validade: int, senha_hash: str) -> str:
    msg = f"{usuario}|{validade}|{senha_hash}".encode()
    return hmac.new(_segredo_token(), msg, hashlib.sha256).hexdigest()


def criar_token_lembrar(usuario: str) -> str | None:
    """Token para o cookie "lembrar neste dispositivo" (None se falhar)."""
    try:
        res = get_client().table("usuarios").select("senha_hash").eq(
            "usuario", usuario).eq("ativo", True).execute()
        if not res.data:
            return None
        validade = int(datetime.now(timezone.utc).timestamp()) + DIAS_LEMBRAR * 86400
        assinatura = _assinar(usuario, validade, res.data[0]["senha_hash"])
        usuario_b64 = base64.urlsafe_b64encode(usuario.encode()).decode()
        return f"{usuario_b64}.{validade}.{assinatura}"
    except Exception:
        return None


def usuario_por_token(token: str) -> dict | None:
    """Confere o token do cookie. Devolve os dados do usuário ou None
    (token inválido, vencido, senha trocada ou usuário desativado)."""
    try:
        usuario_b64, validade, assinatura = str(token).split(".")
        usuario = base64.urlsafe_b64decode(usuario_b64.encode()).decode()
        if int(validade) < datetime.now(timezone.utc).timestamp():
            return None
        res = get_client().table("usuarios").select("*").eq(
            "usuario", usuario).eq("ativo", True).execute()
        if not res.data:
            return None
        u = res.data[0]
        if not hmac.compare_digest(assinatura, _assinar(usuario, int(validade),
                                                         u.get("senha_hash") or "")):
            return None
        return {k: v for k, v in u.items() if k != "senha_hash"}
    except Exception:
        return None


def alterar_senha(usuario: str, nova_senha: str) -> bool:
    sb = get_client()
    res = sb.table("usuarios").update(
        {"senha_hash": _hash(nova_senha)}
    ).eq("usuario", usuario.strip()).execute()
    if res.data:
        # Na tela de login ninguém está logado: quem trocou foi o próprio usuário
        quem = _quem()
        registrar_historico("alterou senha", "usuarios", usuario.strip(),
                            por=usuario.strip() if quem == "sistema" else quem)
    return bool(res.data)


def listar_usuarios() -> pd.DataFrame:
    sb = get_client()
    res = sb.table("usuarios").select(
        "id,usuario,perfil,ativo,criado_em").order("usuario").execute()
    return pd.DataFrame(res.data) if res.data else pd.DataFrame()


def criar_usuario(usuario: str, senha: str, perfil: str = "operador") -> bool:
    sb = get_client()
    try:
        sb.table("usuarios").insert({
            "usuario":    usuario.strip(),
            "senha_hash": _hash(senha),
            "perfil":     perfil,
            "ativo":      True,
        }).execute()
        registrar_historico("criou", "usuarios", usuario.strip(),
                            depois={"usuario": usuario.strip(), "perfil": perfil})
        return True
    except Exception:
        return False


def definir_ativo(usuario: str, ativo: bool) -> bool:
    sb = get_client()
    res = sb.table("usuarios").update({"ativo": ativo}).eq(
        "usuario", usuario.strip()).execute()
    if res.data:
        registrar_historico("reativou" if ativo else "desativou", "usuarios",
                            usuario.strip())
    return bool(res.data)


def alterar_perfil(usuario: str, perfil: str) -> bool:
    sb = get_client()
    antes = _buscar("usuarios", "usuario", usuario.strip())
    res = sb.table("usuarios").update({"perfil": perfil}).eq(
        "usuario", usuario.strip()).execute()
    if res.data:
        registrar_historico("editou", "usuarios", usuario.strip(),
                            antes={"perfil": (antes or {}).get("perfil")},
                            depois={"perfil": perfil})
    return bool(res.data)


# ── Preferências por usuário ──────────────────────────────────────
def salvar_preferencia_usuario(usuario: str, chave: str, valor: str):
    sb = get_client()
    try:
        res = sb.table("preferencias_usuario").select("id").eq(
            "usuario", usuario).eq("chave", chave).execute()
        if res.data:
            sb.table("preferencias_usuario").update(
                {"valor": valor}
            ).eq("usuario", usuario).eq("chave", chave).execute()
        else:
            sb.table("preferencias_usuario").insert({
                "usuario": usuario, "chave": chave, "valor": valor
            }).execute()
    except Exception:
        pass


def get_preferencia_usuario(usuario: str, chave: str,
                              default: str = None) -> str | None:
    sb = get_client()
    try:
        res = sb.table("preferencias_usuario").select("valor").eq(
            "usuario", usuario).eq("chave", chave).execute()
        if res.data:
            return res.data[0]["valor"]
    except Exception:
        pass
    return default


# ── Veículos ──────────────────────────────────────────────────────
def get_veiculos() -> pd.DataFrame:
    sb = get_client()
    res = sb.table("veiculos").select("*").order("placa").execute()
    return _tabela(res.data, ("placa", "modelo", "tipo", "status", "combustivel", "frota"))


def inserir_veiculo(placa, modelo, tipo, status="Ativo", frota="") -> bool:
    sb = get_client()
    try:
        novo = {"placa": placa.upper().strip(), "modelo": modelo.upper().strip(),
                "tipo": tipo, "status": status, "frota": frota.upper().strip()}
        sb.table("veiculos").insert(novo).execute()
        registrar_historico("criou", "veiculos", novo["placa"], depois=novo)
        return True
    except Exception:
        return False


def atualizar_veiculo(placa_antiga, placa_nova, modelo, tipo, status, frota="") -> bool:
    sb = get_client()
    try:
        antes = _buscar("veiculos", "placa", placa_antiga)
        depois = {"placa": placa_nova, "modelo": modelo, "tipo": tipo, "status": status, "frota": frota.upper().strip()}
        # Atualiza o veículo primeiro: se a placa nova já existir, falha aqui
        # sem mover os registros para outra placa
        sb.table("veiculos").update(depois).eq("placa", placa_antiga).execute()
        if placa_nova != placa_antiga:
            sb.table("registros").update(
                {"placa": placa_nova}).eq("placa", placa_antiga).execute()
        registrar_historico("editou", "veiculos", placa_nova, antes=antes, depois=depois)
        return True
    except Exception:
        return False


def excluir_veiculo(placa: str) -> bool:
    sb = get_client()
    try:
        antes = _buscar("veiculos", "placa", placa)
        sb.table("veiculos").delete().eq("placa", placa).execute()
        registrar_historico("excluiu", "veiculos", placa, antes=antes)
        return True
    except Exception:
        return False


# ── Condutores ────────────────────────────────────────────────────
def get_condutores() -> pd.DataFrame:
    sb = get_client()
    res = sb.table("condutores").select("*").order("nome").execute()
    return _tabela(res.data, ("nome", "status"))


def inserir_condutor(nome: str, status: str = "Ativo") -> bool:
    sb = get_client()
    try:
        novo = {"nome": nome.upper().strip(), "status": status}
        sb.table("condutores").insert(novo).execute()
        registrar_historico("criou", "condutores", novo["nome"], depois=novo)
        return True
    except Exception:
        return False


def atualizar_status_condutor(nome: str, status: str) -> bool:
    sb = get_client()
    try:
        antes = _buscar("condutores", "nome", nome)
        res = sb.table("condutores").update({"status": status}).eq("nome", nome).execute()
        registrar_historico("editou", "condutores", nome, antes=antes, depois={"status": status})
        return bool(res.data)
    except Exception:
        return False


def contar_registros_condutor(nome: str) -> int:
    """Quantos lançamentos têm este condutor."""
    try:
        res = (get_client().table("registros").select("id", count="exact")
               .eq("responsavel", nome).limit(1).execute())
        return int(res.count or 0)
    except Exception:
        return 0


def atualizar_condutor(nome_antigo: str, nome_novo: str) -> bool:
    """Renomeia o condutor e leva o nome novo para os lançamentos dele.
    Falha (sem mexer nos lançamentos) se o nome novo já existir."""
    sb = get_client()
    nome_novo = nome_novo.upper().strip()
    try:
        res = sb.table("condutores").update({"nome": nome_novo}).eq(
            "nome", nome_antigo).execute()
        if not res.data:
            return False
        if nome_novo != nome_antigo:
            sb.table("registros").update({"responsavel": nome_novo}).eq(
                "responsavel", nome_antigo).execute()
        registrar_historico("editou", "condutores", nome_novo,
                            antes={"nome": nome_antigo}, depois={"nome": nome_novo})
        return True
    except Exception:
        return False


def excluir_condutor(nome: str) -> bool:
    """Remove do cadastro. Os lançamentos antigos continuam com o nome."""
    sb = get_client()
    try:
        sb.table("condutores").delete().eq("nome", nome).execute()
        registrar_historico("excluiu", "condutores", nome, antes={"nome": nome})
        return True
    except Exception:
        return False


# ── Registros ─────────────────────────────────────────────────────
# O Supabase devolve no máximo 1000 linhas por consulta, mesmo com limit maior
_LOTE_SUPABASE = 1000
# Teto de lançamentos lidos pelos relatórios (Dashboard, Frota, Custos)
LIMITE_RELATORIOS = 100_000


def get_registros(data_ini=None, data_fim=None,
                  placa=None, produto=None, limit=500) -> pd.DataFrame:
    sb = get_client()
    linhas, inicio = [], 0
    while inicio < limit:
        q = sb.table("registros").select("*")
        if data_ini: q = q.gte("data", data_ini)
        if data_fim: q = q.lte("data", data_fim)
        if placa:    q = q.ilike("placa", f"%{placa}%")
        if produto:  q = q.ilike("produto", f"%{produto}%")
        fim = min(inicio + _LOTE_SUPABASE, limit) - 1
        res = q.order("data", desc=True).order("id", desc=True).range(inicio, fim).execute()
        linhas.extend(res.data or [])
        if not res.data or len(res.data) < fim - inicio + 1:
            break
        inicio = fim + 1
    if not linhas: return pd.DataFrame()
    df = _tabela(linhas, ("produto", "responsavel", "placa", "frota",
                            "categoria", "arquivo_origem"))
    for col in ["valor","quantidade","horimetro"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    df = _formatar_datas(df)
    return df


def get_todos_registros() -> pd.DataFrame:
    return get_registros(limit=LIMITE_RELATORIOS)



def inserir_registro(data, produto, responsavel, placa, frota,
                     valor, quantidade, horimetro,
                     categoria, arquivo_origem, hash_v, historico=True) -> bool:
    """historico=False na importação de planilhas: lá entra um único
    registro no histórico para o lote inteiro."""
    sb = get_client()
    try:
        res = sb.table("registros").insert({
            "data": data, "produto": produto, "responsavel": responsavel,
            "placa": placa, "frota": frota, "valor": valor,
            "quantidade": quantidade, "horimetro": horimetro,
            "categoria": categoria, "arquivo_origem": arquivo_origem,
            "hash_verificacao": hash_v,
        }).execute()
        if historico and res.data:
            registrar_historico("criou", "registros", res.data[0].get("id"),
                                depois=res.data[0])
        return True
    except Exception:
        return False


def atualizar_registro(reg_id, data, produto, responsavel, placa,
                        valor, quantidade, horimetro, categoria) -> bool:
    hv = f"{data}-{placa}-{valor:.2f}-{horimetro:.1f}-{quantidade:.2f}-EDIT{reg_id}"
    sb = get_client()
    try:
        antes = _buscar("registros", "id", reg_id)
        res = sb.table("registros").update({
            "data": data, "produto": produto, "responsavel": responsavel,
            "placa": placa, "valor": valor, "quantidade": quantidade,
            "horimetro": horimetro, "categoria": categoria,
            "hash_verificacao": hv,
        }).eq("id", reg_id).execute()
        registrar_historico("editou", "registros", reg_id, antes=antes,
                            depois=res.data[0] if res.data else None)
        return True
    except Exception:
        return False


def excluir_registro(reg_id: int) -> bool:
    sb = get_client()
    try:
        antes = _buscar("registros", "id", reg_id)
        sb.table("registros").delete().eq("id", reg_id).execute()
        registrar_historico("excluiu", "registros", reg_id, antes=antes)
        return True
    except Exception:
        return False


# ── Import log ────────────────────────────────────────────────────
def get_import_log() -> pd.DataFrame:
    sb = get_client()
    res = sb.table("import_log").select("*").order(
        "id", desc=True).limit(60).execute()
    return pd.DataFrame(res.data) if res.data else pd.DataFrame()


def inserir_import_log(arquivo, inseridos, duplicados, erros, detalhes):
    sb = get_client()
    from datetime import datetime
    sb.table("import_log").insert({
        "arquivo": arquivo,
        "data_import": datetime.now().isoformat(),
        "inseridos": inseridos, "duplicados": duplicados,
        "erros": erros, "detalhes": detalhes,
    }).execute()


# ── Backup / restauração ──────────────────────────────────────────
# Tabela → coluna única usada para mesclar (upsert) na restauração.
# O "id" automático não é restaurado: o banco gera ids novos, assim a
# numeração continua certa para os próximos lançamentos.
TABELAS_BACKUP = {
    "veiculos":             "placa",
    "condutores":           "nome",
    "registros":            "hash_verificacao",
    "usuarios":             "usuario",
    "preferencias_usuario": "usuario,chave",
    "import_log":           None,   # históricos: só acrescenta o que falta
    "historico":            None,
}
# Colunas que identificam uma linha já existente nas tabelas só-acrescenta
_IDENTIDADE = {"import_log": ("arquivo", "data_import"),
               "historico":  ("quando", "usuario", "acao", "chave")}


def exportar_tabela(tabela: str) -> list:
    """Todas as linhas da tabela (o Supabase entrega no máximo 1000 por vez)."""
    sb = get_client()
    linhas, inicio, lote = [], 0, 1000
    while True:
        res = sb.table(tabela).select("*").range(inicio, inicio + lote - 1).execute()
        linhas.extend(res.data or [])
        if not res.data or len(res.data) < lote:
            return linhas
        inicio += lote


def restaurar_tabela(tabela: str, linhas: list) -> int:
    """Mescla as linhas do backup na tabela. Devolve quantas foram enviadas."""
    if not linhas:
        return 0
    sb = get_client()
    chave = TABELAS_BACKUP[tabela]
    linhas = [{k: v for k, v in l.items() if k != "id"} for l in linhas]
    if chave is None:
        # import_log / historico: acrescenta só os que ainda não existem
        cols = _IDENTIDADE[tabela]
        ident = lambda l: tuple(str(l.get(c)) for c in cols)
        existentes = {ident(l) for l in exportar_tabela(tabela)}
        linhas = [l for l in linhas if ident(l) not in existentes]
        for i in range(0, len(linhas), 500):
            sb.table(tabela).insert(linhas[i:i + 500]).execute()
        return len(linhas)
    for i in range(0, len(linhas), 500):
        sb.table(tabela).upsert(linhas[i:i + 500], on_conflict=chave).execute()
    return len(linhas)


# ── Histórico de alterações ───────────────────────────────────────
def _quem() -> str:
    try:
        return st.session_state.get("usuario", {}).get("usuario") or "sistema"
    except Exception:
        return "sistema"


def _buscar(tabela: str, coluna: str, valor) -> dict | None:
    """Linha atual (para guardar o "antes" no histórico)."""
    try:
        res = get_client().table(tabela).select("*").eq(coluna, valor).limit(1).execute()
        return res.data[0] if res.data else None
    except Exception:
        return None


def _limpo(dados):
    if not dados:
        return None
    return {k: v for k, v in dict(dados).items() if k != "senha_hash"}


def gerar_notificacoes() -> list:
    """Gera lista de notificações ativas do sistema (manutenção, anomalias, etc.)."""
    notifs = []
    try:
        df_v = get_veiculos()
        if not df_v.empty and "horimetro_atual" in df_v.columns:
            alt = df_v[df_v["horimetro_atual"] > 1000]
            for _, r in alt.iterrows():
                notifs.append({
                    "tipo": "manutencao",
                    "prioridade": "alta",
                    "titulo": f"Manutenção Preventiva — {r['placa']}",
                    "mensagem": f"Veículo atingiu horímetro/km elevado ({r['horimetro_atual']}). Requer inspeção."
                })
        
        df_r = get_registros(limit=200)
        if not df_r.empty:
            from etl_web import detectar_anomalias_consumo, detectar_anomalias_horimetro
            anom_c = detectar_anomalias_consumo(df_r)
            for _, r in anom_c.head(5).iterrows():
                notifs.append({
                    "tipo": "consumo",
                    "prioridade": "media",
                    "titulo": f"Anomalia de Custo — {r['placa']}",
                    "mensagem": f"Lançamento em {r.get('data_fmt', '')} de R$ {r['valor']:,.2f} acima da média."
                })
            
            anom_h = detectar_anomalias_horimetro(df_r)
            for _, r in anom_h.head(5).iterrows():
                notifs.append({
                    "tipo": "horimetro",
                    "prioridade": "alta",
                    "titulo": f"Horímetro Inconsistente — {r['placa']}",
                    "mensagem": f"Leitura de horímetro regressiva ou salto irreal em {r.get('data_fmt', '')}."
                })
    except Exception:
        pass
    return notifs


# Campos internos que mudam sozinhos numa edição e não contam como alteração
_CAMPOS_INTERNOS = {"id", "hash_verificacao", "criado_em"}


def sem_mudanca(antes, depois) -> bool:
    """True quando uma "edição" foi salva sem mudar nenhum campo."""
    if not antes or not depois:
        return False
    for k in set(antes) | set(depois):
        if k in _CAMPOS_INTERNOS:
            continue
        a, d = antes.get(k), depois.get(k)
        try:
            if float(a) == float(d):
                continue
        except (TypeError, ValueError):
            pass
        if str(a if a is not None else "") != str(d if d is not None else ""):
            return False
    return True


def registrar_historico(acao: str, tabela: str, chave=None, antes=None, depois=None,
                        detalhe: str = "", por: str | None = None):
    """Grava quem fez o quê. Uma falha aqui nunca impede a operação principal."""
    if acao == "editou" and sem_mudanca(antes, depois):
        return
    try:
        get_client().table("historico").insert({
            "quando":  datetime.now(timezone.utc).isoformat(),
            "usuario": por or _quem(),
            "acao":    acao,
            "tabela":  tabela,
            "chave":   None if chave is None else str(chave),
            "antes":   _limpo(antes),
            "depois":  _limpo(depois),
            "detalhe": detalhe or None,
        }).execute()
    except Exception:
        pass


def _para_horario_local(df: pd.DataFrame) -> pd.DataFrame:
    if not df.empty and "quando" in df.columns:
        df["quando"] = (pd.to_datetime(df["quando"], utc=True, errors="coerce")
                        .dt.tz_convert("America/Sao_Paulo"))
    return df


def get_historico(data_ini=None, data_fim=None, usuario=None, acao=None,
                  tabela=None, limit=2000) -> pd.DataFrame:
    sb = get_client()
    q = sb.table("historico").select("*")
    if data_ini: q = q.gte("quando", f"{data_ini}T00:00:00-03:00")
    if data_fim: q = q.lte("quando", f"{data_fim}T23:59:59-03:00")
    if usuario:  q = q.eq("usuario", usuario)
    if acao:     q = q.eq("acao", acao)
    if tabela:   q = q.eq("tabela", tabela)
    res = q.order("quando", desc=True).limit(limit).execute()
    return _para_horario_local(
        _tabela(res.data, ("usuario", "acao", "tabela", "chave", "detalhe")))


def get_historico_item(tabela: str, chave) -> pd.DataFrame:
    """Eventos de um item (ex.: um lançamento), do mais antigo ao mais novo."""
    try:
        res = (get_client().table("historico").select("quando,usuario,acao")
               .eq("tabela", tabela).eq("chave", str(chave))
               .order("quando").execute())
    except Exception:
        return pd.DataFrame()
    return _para_horario_local(_tabela(res.data, ("usuario", "acao")))


def corrigir_data_registro(hash_antigo: str, nova_data: str, hash_novo: str) -> str:
    """Corrige a data de um lançamento importado com dia/mês trocados.
    Devolve "corrigido", "nao_encontrado" ou a mensagem do erro."""
    sb = get_client()
    try:
        atual = _buscar("registros", "hash_verificacao", hash_antigo)
        if not atual:
            return "nao_encontrado"
        if _buscar("registros", "hash_verificacao", hash_novo):
            return "já existe um lançamento igual com a data certa (duplicado)"
        res = sb.table("registros").update(
            {"data": nova_data, "hash_verificacao": hash_novo}
        ).eq("id", atual["id"]).execute()
        registrar_historico("corrigiu data", "registros", atual["id"],
                            antes={"data": atual.get("data")}, depois={"data": nova_data},
                            detalhe="Data trocada (dia/mês) na importação antiga")
        return "corrigido" if res.data else "nao_encontrado"
    except Exception as e:
        return str(e)


def get_horimetro_anterior(placa: str, data: str, excluir_id=None) -> dict | None:
    """Lançamento anterior do veículo (até a data informada) com horímetro.
    No mesmo dia, considera o lançado por último. excluir_id: o próprio
    lançamento, quando é uma edição."""
    if not placa or not data:
        return None
    try:
        q = (get_client().table("registros")
             .select("id,data,horimetro,produto,responsavel")
             .eq("placa", placa).lte("data", data).gt("horimetro", 0))
        if excluir_id is not None:
            q = q.neq("id", excluir_id)
        res = q.order("data", desc=True).order("id", desc=True).limit(1).execute()
        return res.data[0] if res.data else None
    except Exception:
        return None
