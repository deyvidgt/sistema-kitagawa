"""Fotos das peças: guardadas no banco da mecânica (sobrevivem ao reinício da nuvem).

- Busca automática na internet (DuckDuckGo) depois do cadastro/importação e na 1ª abertura da ficha.
- Na O.S., peça digitada só pelo nome (sem cadastro) guarda a foto pela chave "NOME:<nome>".
- Na ficha, "🖼️ Foto" deixa escolher entre opções da internet, enviar um arquivo ou tirar com a câmera.

A foto fica em `imagens_pecas` como JPEG (até 600 px) em base64 — texto funciona igual no SQLite e no Turso.
Uma peça sem foto encontrada ganha um registro vazio ('Nao encontrada') para a busca automática não
repetir a cada tela; o botão "🖼️ Foto" continua podendo buscar de novo. Se a BUSCA falha (rede, limite
do DuckDuckGo), a peça não é marcada: a busca automática pausa alguns minutos e tenta de novo depois.
"""
import base64
import io
import logging
import os
import threading
import time
import urllib.request

import streamlit as st

from .banco_conexao import agora_iso, executar_sql_escrita, get_db_connection, ler_df
from .utils import DDGS_AVAILABLE

try:
    from .utils import DDGS
except ImportError:  # sem a biblioteca de busca: só envio/câmera
    DDGS = None

logger = logging.getLogger(__name__)

WEB = "Internet"
ENVIADA = "Enviada"
NAO_ENCONTRADA = "Nao encontrada"

TAMANHO_MAX_DOWNLOAD = 5 * 1024 * 1024
LADO_MAX = 600

PAUSA_APOS_FALHA_S = 600  # busca automática parada depois de uma falha da busca (rede/limite)

_em_busca = set()
_trava = threading.Lock()
_ultima_falha = 0.0  # time.time() da última busca que deu erro


def busca_web_permitida():
    """Modo demonstração e testes nunca acessam a internet."""
    if os.environ.get("KITAGAWA_DEMO") == "1" or os.environ.get("KITAGAWA_SEM_BUSCA_IMAGENS") == "1":
        return False
    return DDGS_AVAILABLE and DDGS is not None


# ---------------------------------------------------------------------------
# Banco
# ---------------------------------------------------------------------------

def criar_tabela(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS imagens_pecas (
            Codigo TEXT PRIMARY KEY,
            Imagem TEXT DEFAULT '',
            Origem TEXT DEFAULT '',
            Url_Fonte TEXT DEFAULT '',
            Confirmada INTEGER DEFAULT 0,
            Atualizado_Em TEXT DEFAULT ''
        )
        """
    )


@st.cache_data(ttl=300, show_spinner=False)
def _registro(codigo):
    df = ler_df("SELECT Imagem, Origem, Url_Fonte, Confirmada FROM imagens_pecas WHERE Codigo = ?", (codigo,))
    return None if df.empty else df.iloc[0].to_dict()


def obter_registro(codigo):
    """{'Imagem': bytes|None, 'Origem', 'Url_Fonte', 'Confirmada'} ou None se nunca foi buscada."""
    reg = _registro(str(codigo).strip().upper())
    if reg is None:
        return None
    reg = dict(reg)
    reg["Imagem"] = base64.b64decode(reg["Imagem"]) if reg["Imagem"] else None
    return reg


def salvar_imagem(codigo, jpeg, origem, url_fonte="", confirmada=False):
    executar_sql_escrita(
        "INSERT OR REPLACE INTO imagens_pecas (Codigo, Imagem, Origem, Url_Fonte, Confirmada, Atualizado_Em) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (str(codigo).strip().upper(), base64.b64encode(jpeg).decode() if jpeg else "", origem, url_fonte,
         1 if confirmada else 0, agora_iso()),
    )
    _registro.clear()


def _ja_tem_registro(codigo):
    """Sem cache e com conexão própria: é chamada também pela busca em segundo plano (outra thread)."""
    conn = get_db_connection()
    try:
        return bool(conn.execute("SELECT 1 FROM imagens_pecas WHERE Codigo = ?",
                                 (str(codigo).strip().upper(),)).fetchall())
    finally:
        conn.close()


def marcar_sem_foto(codigo):
    salvar_imagem(codigo, None, NAO_ENCONTRADA)


def chave_por_nome(nome):
    """Chave da foto de uma peça sem cadastro (digitada só pelo nome na O.S.)."""
    return "NOME:" + " ".join(str(nome).split()).upper()


_LEGENDA = {ENVIADA: "📷 Foto enviada", WEB: "🌐 Foto da internet"}


def mostrar_foto(chave, peca, largura=220):
    """Mostra a foto; sem registro ainda, busca uma na internet (uma vez só por peça)."""
    registro = obter_registro(chave)
    if registro is None and busca_web_permitida():
        with st.spinner("🔍 Procurando uma foto da peça na internet..."):
            buscar_automatica(chave, peca)
        registro = obter_registro(chave)
    if not registro or not registro["Imagem"]:
        return
    legenda = _LEGENDA.get(registro["Origem"], "Foto")
    if registro["Origem"] == WEB and not registro["Confirmada"]:
        legenda += " (achada automaticamente — confira em 🖼️ Foto)"
    st.image(registro["Imagem"], width=largura, caption=legenda)


# ---------------------------------------------------------------------------
# Imagem e internet
# ---------------------------------------------------------------------------

def para_jpeg(dados):
    """Converte qualquer imagem (png, webp, foto da câmera...) num JPEG de até 600 px. Levanta erro se não for imagem."""
    from PIL import Image

    imagem = Image.open(io.BytesIO(dados)).convert("RGB")
    imagem.thumbnail((LADO_MAX, LADO_MAX), Image.Resampling.LANCZOS)
    saida = io.BytesIO()
    imagem.save(saida, format="JPEG", quality=80)
    return saida.getvalue()


def termo_busca(peca):
    """Marca + modelo/part number + nome: 'Donaldson P550425 Filtro de óleo' acha a peça certa bem mais que só o nome."""
    partes = [str(peca.get(c) or "").strip() for c in ("Marca", "Modelo_Medidas", "Nome")]
    return " ".join(p for p in partes if p)


def buscar_candidatas(termo, quantidade=6):
    """Lista de {'image', 'thumbnail', 'title'} da busca de imagens (vazia se falhar)."""
    if not termo or not busca_web_permitida():
        return []
    try:
        with DDGS() as ddgs:
            return list(ddgs.images(termo, region="br-pt", max_results=quantidade))
    except Exception as erro:  # rede, limite de buscas, mudança na biblioteca
        global _ultima_falha
        _ultima_falha = time.time()
        logger.warning("imagens_pecas: busca de '%s' falhou: %s", termo, erro)
        return []


def baixar_jpeg(url, timeout=6):
    """Baixa a imagem do endereço e devolve o JPEG pronto, ou None."""
    try:
        requisicao = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
            dados = resposta.read(TAMANHO_MAX_DOWNLOAD + 1)
        if not dados or len(dados) > TAMANHO_MAX_DOWNLOAD:
            return None
        return para_jpeg(dados)
    except Exception as erro:
        logger.info("imagens_pecas: não baixou %s: %s", url, erro)
        return None


def buscar_automatica(codigo, peca, tentativas=3):
    """Busca e grava a 1ª foto que baixar. Não faz nada se a peça já tem registro. Retorna True se gravou foto.

    Só marca 'Nao encontrada' se a busca funcionou; com a busca falhando, não grava nada e
    pausa a busca automática por PAUSA_APOS_FALHA_S (a peça é tentada de novo depois)."""
    if not busca_web_permitida() or _ja_tem_registro(codigo):
        return False
    inicio = time.time()
    if inicio < _ultima_falha + PAUSA_APOS_FALHA_S:
        return False
    candidatas = buscar_candidatas(termo_busca(peca))
    if not candidatas and peca.get("Nome"):
        candidatas = buscar_candidatas(str(peca["Nome"]).strip())
    for candidata in candidatas[:tentativas]:
        jpeg = baixar_jpeg(candidata.get("image", "")) or baixar_jpeg(candidata.get("thumbnail", ""))
        if jpeg:
            salvar_imagem(codigo, jpeg, WEB, candidata.get("image", ""))
            return True
    if _ultima_falha >= inicio:
        return False
    marcar_sem_foto(codigo)
    return False


def buscar_em_segundo_plano(pecas):
    """Busca as fotos de várias peças sem travar a tela. `pecas`: lista de dicts com Codigo/Nome/Marca/Modelo_Medidas."""
    if not busca_web_permitida():
        return
    with _trava:
        fila = [p for p in pecas if str(p.get("Codigo", "")).upper() not in _em_busca]
        _em_busca.update(str(p.get("Codigo", "")).upper() for p in fila)
    if not fila:
        return

    def _rodar():
        for i, peca in enumerate(fila):
            codigo = str(peca.get("Codigo", "")).upper()
            try:
                if i:
                    time.sleep(1)  # não estourar o limite de buscas numa importação grande
                buscar_automatica(codigo, peca)
            except Exception as erro:
                logger.warning("imagens_pecas: falha na foto de %s: %s", codigo, erro)
            finally:
                with _trava:
                    _em_busca.discard(codigo)

    threading.Thread(target=_rodar, name="fotos_pecas", daemon=True).start()
