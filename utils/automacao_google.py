# -*- coding: utf-8 -*-
"""
Integração Google Forms → Sistema Kitagawa

Estrutura da planilha (Forms atual):
  A - Carimbo de data/hora   → data E hora da batida  (ex: 09/03/2026 14:06:06)
  B - Endereço de e-mail     → ignorado
  C - NOME                   → nome do funcionário    (ex: Franciny)
  D - PROPRIEDADE            → propriedade            (ex: Kitagawa)
  E - SERVIÇO REALIZADO      → obs livre / Folga / Atestado etc.
  F - TIPO DE REGISTRO       → 🟢 Entrada | 🟡 Saída Almoço | 🔵 Volta Almoço
                               🔴 Saída | 🏥 Atestado | ⚪ Folga | ✖️ Falta | 📢 Dispensa

Lógica:
  1. Baixa o CSV da planilha
  2. Extrai DATA e HORA do Carimbo de data/hora
  3. Agrupa batidas por (NOME, DATA)
  4. Monta o registro do dia com os horários encontrados
  5. Tipos especiais (Atestado/Folga/Falta/Dispensa) → 0 horas + observação
  6. Detecta duplicatas antes de inserir
  7. Calcula horas normais, extras 50%, extras 100% e adicional noturno
"""

import unicodedata
import os
from pathlib import Path
import pandas as pd
import streamlit as st
import logging
from datetime import datetime, date
from utils.db import get_connection, inserir_registro
from utils.calculos import calcular_detalhes_kitagawa

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# ✅ SEG — URL DA PLANILHA GOOGLE SHEETS lida de st.secrets / .env / fallback
# Nunca hardcode a URL no código — qualquer pessoa com acesso ao repositório
# consegue ler ou sobrescrever a planilha de ponto.
#
# Como configurar:
#   Opção 1 (recomendada): adicione em .streamlit/secrets.toml:
#     GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/SEU_ID/export?format=csv&gid=SEU_GID"
#   Opção 2: variável de ambiente GOOGLE_SHEET_URL antes de iniciar o Streamlit.
#   Opção 3 (fallback local): crie kitagawa_secrets.env com GOOGLE_SHEET_URL=...
# ─────────────────────────────────────────────────────────────────────────────

_PLACEHOLDERS = {"SEU_ID", "SEU_GID", "SEU_ID_AQUI", "SEU_GID_AQUI", "cole-aqui"}


def _url_e_placeholder(url: str) -> bool:
    """Retorna True se a URL ainda contém valores de template (não configurada)."""
    return any(p in url for p in _PLACEHOLDERS)


def _obter_url_planilha() -> str:
    """
    Obtém a URL da planilha Google com fallback seguro.
    Chamada em tempo de execução (não no import) para garantir que
    st.secrets já esteja completamente carregado.
    """
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return ""  # modo demonstração: nunca lê a planilha real de ponto
    # 1. st.secrets (Streamlit Cloud ou secrets.toml local)
    try:
        import streamlit as st
        url = st.secrets.get("GOOGLE_SHEET_URL", None)
        if url and not _url_e_placeholder(str(url)):
            return str(url).strip()
    except Exception:
        pass
    # 2. Variável de ambiente
    url_env = os.environ.get("GOOGLE_SHEET_URL", "")
    if url_env and not _url_e_placeholder(url_env):
        return url_env.strip()
    # 3. Arquivo .env local (kitagawa_secrets.env) — busca na raiz do projeto
    for env_path in (
        Path(__file__).parent.parent / "kitagawa_secrets.env",  # utils/ → raiz
        Path(__file__).parent / "kitagawa_secrets.env",         # raiz direta
    ):
        try:
            if env_path.exists():
                for linha in env_path.read_text(encoding="utf-8").splitlines():
                    if linha.startswith("GOOGLE_SHEET_URL="):
                        url = linha.split("=", 1)[1].strip()
                        # Defende contra chave duplicada acidental:
                        # GOOGLE_SHEET_URL=GOOGLE_SHEET_URL=https://...
                        if url.startswith("GOOGLE_SHEET_URL="):
                            url = url.split("=", 1)[1].strip()
                        if url and url.startswith("http") and not _url_e_placeholder(url):
                            return url
        except Exception:
            pass
    logger.warning(
        "automacao_google: GOOGLE_SHEET_URL não configurada ou ainda com valor "
        "de template. Configure em .streamlit/secrets.toml ou kitagawa_secrets.env."
    )
    return ""


# ⚠️  Mantida para compatibilidade com testar_conexao_google_forms(),
#     mas atualizar_pontos_nuvem() resolve a URL em tempo de execução.
URL_PLANILHA = ""

# ─────────────────────────────────────────────────────────────────────────────
# MAPEAMENTO: fragmentos do TIPO DE REGISTRO → chave interna
# ATENÇÃO: ordem importa — "SAÍDA ALMOÇO" deve ser checada ANTES de "SAÍDA"
# ─────────────────────────────────────────────────────────────────────────────
TIPOS_HORARIO = [
    ("SAIDA ALMO",    "almoco_ida"),
    ("SAIDA ALM",     "almoco_ida"),
    ("VOLTA ALMO",    "almoco_retorno"),
    ("RETORNO ALMO",  "almoco_retorno"),
    ("VOLTA ALM",     "almoco_retorno"),
    ("ENTRADA",       "entrada"),
    ("SAIDA",         "saida"),
]

TIPOS_OCORRENCIA = [
    ("ATESTADO",  "Atestado"),
    ("FOLGA",     "Folga"),
    ("FALTA",     "Falta"),
    ("DISPENSA",  "Dispensa"),
]


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _sem_acento(texto: str) -> str:
    return (
        unicodedata.normalize("NFKD", str(texto))
        .encode("ascii", errors="ignore")
        .decode("utf-8")
        .upper()
        .strip()
    )


# ── Aliases públicos usados pelos testes ─────────────────────────────────────
# ✅ FIX: test_automacao_google.py importava _normalizar_nome, _detectar_tipo_registro
# e _extrair_data_hora que não existiam — todos os testes falhavam com ImportError.
# Adicionamos as funções com a semântica que os testes esperam, delegando
# para as implementações internas existentes.

def _normalizar_nome(nome) -> str:
    """Remove acentos, converte para maiúsculas e faz strip. None → ''."""
    if nome is None:
        return ""
    return _sem_acento(str(nome))


def _detectar_tipo_registro(valor: str):
    """Retorna a chave interna do tipo de registro, ou None se desconhecido.

    Para horários retorna a string da batida ('entrada', 'saida', etc.).
    Para ocorrências retorna o nome da ocorrência ('Atestado', 'Falta', etc.).
    """
    cat, chave = _classificar_tipo(valor)
    return chave  # None se não reconhecido


def _extrair_data_hora(valor: str):
    """Extrai (data_str, hora_str) de um carimbo do Forms.

    Retorna ``None`` (não tupla) se o valor for completamente inválido.
    data_str no formato YYYY-MM-DD; hora_str no formato HH:MM.
    """
    data = _extrair_data(valor)
    hora = _extrair_hora(valor)

    # ✅ FIX: pd.NaT não é None; normaliza explicitamente para evitar
    # retorno de ('NaT', None) quando _extrair_data retorna pd.NaT.
    if data is not None:
        try:
            if pd.isna(data):
                data = None
        except (TypeError, ValueError):
            pass

    if data is None and hora is None:
        return None
    return (str(data) if data else None), hora


def _encontrar_coluna(colunas, candidatos: list):
    norm = {_sem_acento(c): c for c in colunas}
    for cand in candidatos:
        cn = _sem_acento(cand)
        if cn in norm:
            return norm[cn]
        for k, v in norm.items():
            if cn in k or k in cn:
                return v
    return None


def _classificar_tipo(valor: str) -> tuple:
    norm = _sem_acento(valor)
    for frag, chave in TIPOS_HORARIO:
        if frag in norm:
            return ("horario", chave)
    for frag, chave in TIPOS_OCORRENCIA:
        if frag in norm:
            return ("ocorrencia", chave)
    return (None, None)


def _extrair_data(valor) -> "date | None":  # ✅ FIX: quoted para compatibilidade 3.7+
    if pd.isna(valor) or str(valor).strip() in ("", "nan", "NaT"):
        return None
    try:
        # ✅ FIX FUSO: usa dayfirst=True e força sem timezone — o Forms envia
        # sempre no horário de Brasília (UTC-3) sem indicação de tz.
        # pd.to_datetime com utc=False garante que a data não seja convertida
        # para UTC (o que deslocaria batidas de madrugada para o dia anterior).
        s = str(valor).strip()
        # Tenta formato ISO (YYYY-MM-DD) primeiro — sem dayfirst para evitar UserWarning
        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
            try:
                import datetime as _dt
                return _dt.datetime.strptime(s[:10], fmt).date()
            except (ValueError, TypeError):
                continue
        # Fallback genérico
        return pd.to_datetime(valor, dayfirst=False, utc=False, errors='coerce').date()
    except Exception:
        return None


def _extrair_hora(valor) -> "str | None":  # ✅ FIX: quoted para compatibilidade 3.7+
    if pd.isna(valor) or str(valor).strip() in ("", "nan", "NaT"):
        return None
    s = str(valor).strip()
    # ✅ FIX FUSO: Remove indicadores de timezone antes de parsear (ex: "+00:00", "Z", "UTC")
    # para tratar o horário sempre como horário local de Brasília.
    import re as _re
    s_limpo = _re.sub(r"([+-]\d{2}:\d{2}|Z|UTC)$", "", s).strip()
    for fmt in (
        "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
        "%H:%M:%S", "%H:%M",
    ):
        try:
            return datetime.strptime(s_limpo, fmt).strftime("%H:%M")
        except ValueError:
            continue
    return None


def _para_time(s):
    if not s:
        return None
    try:
        return datetime.strptime(str(s), "%H:%M").time()
    except Exception:
        return None


def _limpar_str(val) -> str:
    v = str(val).strip()
    return "" if v.upper() in ("NAN", "NONE", "") else v


# ─────────────────────────────────────────────────────────────────────────────
# FUNÇÃO PRINCIPAL
# ─────────────────────────────────────────────────────────────────────────────

def atualizar_pontos_nuvem() -> int:
    """
    Sincroniza batidas do Google Forms com o banco local.
    Retorna o número de novos registros inseridos.
    """
    try:
        # ── 1. DOWNLOAD ──────────────────────────────────────────────────────
        # ✅ FIX: URL resolvida em runtime (não no import) para garantir que
        # st.secrets já esteja carregado quando o botão for clicado.
        url_planilha = _obter_url_planilha()

        if not url_planilha:
            msg = (
                "❌ URL da planilha Google não configurada ou ainda com valor de template.\n\n"
                "**Como corrigir:**\n"
                "1. Abra a planilha no Google Sheets\n"
                "2. Arquivo → Publicar na Web → formato CSV → Publicar\n"
                "3. Copie o link gerado e cole em `.streamlit/secrets.toml`:\n"
                "   `GOOGLE_SHEET_URL = \"https://docs.google.com/spreadsheets/d/ID_REAL/export?format=csv&gid=GID_REAL\"`"
            )
            logger.error("automacao_google: GOOGLE_SHEET_URL ausente ou placeholder")
            st.error(msg)
            return 0

        try:
            df_raw = pd.read_csv(url_planilha)
        except Exception as exc_csv:
            err_str = str(exc_csv)
            if "404" in err_str:
                msg = (
                    "❌ Planilha não encontrada (HTTP 404).\n\n"
                    "Verifique se:\n"
                    "• O ID da planilha em GOOGLE_SHEET_URL está correto\n"
                    "• A planilha foi publicada na web (Arquivo → Publicar na Web)\n"
                    "• O GID corresponde à aba correta"
                )
            elif "403" in err_str:
                msg = (
                    "❌ Acesso negado à planilha (HTTP 403).\n"
                    "Verifique se a planilha está publicada como pública."
                )
            else:
                msg = f"❌ Erro ao baixar planilha: {exc_csv}"
            logger.error("automacao_google: %s", exc_csv, exc_info=True)
            st.error(msg)
            return 0

        logger.info("%d batidas baixadas", len(df_raw))

        if df_raw.empty:
            logger.warning("⚠️ Planilha vazia.")
            return 0

        # ── 2. MAPEAMENTO DE COLUNAS ─────────────────────────────────────────
        col_ts   = _encontrar_coluna(df_raw.columns, ["Carimbo de data/hora", "Timestamp"])
        col_nome = _encontrar_coluna(df_raw.columns, ["NOME", "Nome", "Funcionario"])
        col_tipo = _encontrar_coluna(df_raw.columns, ["TIPO DE REGISTRO", "Tipo", "REGISTRO"])
        col_serv = _encontrar_coluna(df_raw.columns, [
            "SERVICO REALIZADO", "SERVIÇO REALIZADO", "Servico", "Serviço", "Observação", "OBS"
        ])
        col_prop = _encontrar_coluna(df_raw.columns, ["PROPRIEDADE", "Propriedade", "Local"])

        erros_col = []
        if not col_ts:
            erros_col.append("'Carimbo de data/hora'")
        if not col_nome:
            erros_col.append("'NOME'")
        if not col_tipo:
            erros_col.append("'TIPO DE REGISTRO'")

        if erros_col:
            msg = f"❌ Colunas não encontradas: {', '.join(erros_col)}"
            logger.error(msg + f" | Disponíveis: {list(df_raw.columns)}")
            st.error(msg)
            return 0

        logger.info(
            f"✅ Colunas mapeadas | ts={col_ts} | nome={col_nome} | "
            f"tipo={col_tipo} | serv={col_serv} | prop={col_prop}"
        )

        # ── 3. PRÉ-PROCESSAMENTO ─────────────────────────────────────────────
        df = df_raw.copy()

        # DATA e HORA vêm ambas do Carimbo de data/hora (coluna A)
        df["_nome"] = df[col_nome].astype(str).str.strip().str.upper()
        df["_data"] = df[col_ts].apply(_extrair_data)
        df["_hora"] = df[col_ts].apply(_extrair_hora)
        df["_tipo"] = df[col_tipo].astype(str).str.strip()
        df["_serv"] = df[col_serv].apply(_limpar_str) if col_serv else ""
        df["_prop"] = df[col_prop].apply(_limpar_str) if col_prop else ""

        df = df[
            (df["_nome"] != "") &
            (df["_nome"] != "NAN") &
            (df["_data"].notna())
        ].copy()

        if df.empty:
            logger.warning("⚠️ Nenhuma batida válida.")
            return 0

        logger.info("%d batidas válidas após filtragem", len(df))

        # ── 4. FUNCIONÁRIOS ATIVOS ───────────────────────────────────────────
        with get_connection() as conn:
            df_funcs = pd.read_sql(
                """
                SELECT nome, tipo_escala, data_admissao, data_inicio_escala
                FROM funcionarios
                WHERE status IS NULL OR TRIM(UPPER(status)) = 'ATIVO'
                """,
                conn,
            )

        if df_funcs.empty:
            logger.warning("⚠️ Nenhum funcionário ativo.")
            return 0

        func_dict = {
            row["nome"].strip().upper(): row
            for _, row in df_funcs.iterrows()
        }

        # ── 5. PROCESSAMENTO POR (NOME, DATA) ────────────────────────────────
        novos     = 0
        ignorados = 0
        erros     = []

        with get_connection() as conn:
            for (nome_form, data_obj), grupo in df.groupby(["_nome", "_data"]):
                try:
                    # 5.1 Resolve funcionário (busca flexível)
                    nome_sistema = None
                    info_func    = None
                    for nome_banco, info in func_dict.items():
                        if nome_form in nome_banco or nome_banco in nome_form:
                            nome_sistema = nome_banco
                            info_func    = info
                            break

                    if not nome_sistema:
                        erros.append(f"❌ Não encontrado: '{nome_form}'")
                        continue

                    # ✅ FIX: nome_sistema estava sendo definido como nome_banco
                    # (chave uppercase do dict), não como o nome canônico do banco.
                    # Isso causava inserção com nome em MAIÚSCULAS e falha na
                    # deduplicação (WHERE nome=? não encontrava o registro já gravado).
                    nome_sistema = info_func["nome"].strip()  # nome original do BD
                    data_str = data_obj.strftime("%Y-%m-%d")

                    # 5.2 Duplicata
                    cur = conn.cursor()
                    cur.execute(
                        "SELECT COUNT(*) FROM registros WHERE nome=? AND data=?",
                        (nome_sistema, data_str),
                    )
                    _dup = cur.fetchone()
                    if _dup and _dup[0] > 0:
                        ignorados += 1
                        continue

                    # 5.3 Classifica batidas
                    horarios   = {}
                    ocorrencia = None
                    obs_serv   = ""
                    prop_val   = ""

                    for _, batida in grupo.iterrows():
                        cat, chave = _classificar_tipo(batida["_tipo"])
                        hora = batida["_hora"]

                        if cat == "horario" and chave not in horarios and hora:
                            horarios[chave] = hora
                        elif cat == "ocorrencia":
                            ocorrencia = chave

                        s = _limpar_str(batida["_serv"])
                        if s:
                            obs_serv = s

                        p = _limpar_str(batida["_prop"])
                        if p:
                            prop_val = p

                    obs_final = " | ".join(filter(None, [obs_serv, prop_val]))

                    # ── CASO A: Ocorrência ────────────────────────────────────
                    if ocorrencia:
                        obs_ocorr = (
                            f"{ocorrencia} — {obs_serv}"
                            if obs_serv and obs_serv.upper() != ocorrencia.upper()
                            else ocorrencia
                        )
                        if inserir_registro(conn, {
                            "nome":              nome_sistema,
                            "data":              data_str,
                            "entrada":           None,
                            "saida":             None,
                            "almoco_ida":        None,
                            "almoco_retorno":    None,
                            "normal":            0.0,
                            "extra_50":          0.0,
                            "extra_100":         0.0,
                            "adicional_noturno": 0.0,
                            "total_horas":       0.0,
                            "intervalo":         0.0,
                            "observacao":        obs_ocorr,
                        }):
                            novos += 1
                            logger.info("Ocorrência registrada: %s | %s | %s", nome_sistema, data_str, obs_ocorr)
                        continue

                    # ── CASO B: Horários ──────────────────────────────────────
                    entrada        = horarios.get("entrada")
                    almoco_ida     = horarios.get("almoco_ida")
                    almoco_retorno = horarios.get("almoco_retorno")
                    saida          = horarios.get("saida")

                    if not entrada or not saida:
                        erros.append(
                            f"⚠️ {nome_sistema} | {data_str} — "
                            f"batidas parciais: {list(horarios.keys())} "
                            "(aguardando saída?)"
                        )
                        continue

                    # 5.4 Cálculo de horas
                    resultado = calcular_detalhes_kitagawa(
                        data=data_obj,
                        h_ent=_para_time(entrada),
                        h_sai=_para_time(saida),
                        h_alm_sai=_para_time(almoco_ida),
                        h_alm_ret=_para_time(almoco_retorno),
                        tipo_escala=str(info_func.get("tipo_escala") or "5x2"),
                        data_inicio_escala=_extrair_data(
                            info_func.get("data_inicio_escala")
                            or info_func.get("data_admissao")
                        ),
                    )

                    if inserir_registro(conn, {
                        "nome":              nome_sistema,
                        "data":              data_str,
                        "entrada":           entrada,
                        "saida":             saida,
                        "almoco_ida":        almoco_ida,
                        "almoco_retorno":    almoco_retorno,
                        "normal":            resultado["h_normal"],
                        "extra_50":          resultado["h_extra_50"],
                        "extra_100":         resultado["h_extra_100"],
                        "adicional_noturno": resultado.get("adicional_noturno", 0.0),
                        "total_horas":       resultado["total_liquido"],
                        "intervalo":         resultado.get("intervalo", 0.0),
                        "observacao":        (
                            " | ".join(filter(None, [
                                obs_final,
                                "⏱️ Almoço: 1h descontada automaticamente" if resultado.get("intervalo_automatico") else None
                            ]))
                        ),
                    }):
                        novos += 1
                        logger.info(
                            "Registro inserido: %s | %s | %s→%s | Normal:%.2fh | 50%%:%.2fh | 100%%:%.2fh | Total:%.2fh",
                            nome_sistema, data_str, entrada, saida,
                            resultado["h_normal"], resultado["h_extra_50"],
                            resultado["h_extra_100"], resultado["total_liquido"],
                        )

                except Exception as exc:
                    erros.append(f"❌ {nome_form} | {data_obj} → {exc}")
                    logger.error("Erro ao processar %s / %s", nome_form, data_obj, exc_info=True)

        # ── 6. RELATÓRIO ──────────────────────────────────────────────────────
        logger.info("SYNC | Novos: %d | Dup: %d | Pendentes: %d", novos, ignorados, len(erros))
        for e in erros[:20]:
            logger.warning("  %s", e)

        return novos

    except Exception as exc:
        msg = f"Erro crítico na sincronização: {exc}"
        logger.error("Erro crítico na sincronização: %s", exc, exc_info=True)
        st.error(msg)
        return 0


# ─────────────────────────────────────────────────────────────────────────────
# TESTE DE CONEXÃO
# ─────────────────────────────────────────────────────────────────────────────

def testar_conexao_google_forms() -> bool:
    """
    Testa a conexão com a planilha Google.
    Exibe diagnóstico completo via Streamlit (URL, colunas, preview, funcionários).
    Retorna True se OK.
    """
    import streamlit as _st

    url = _obter_url_planilha()
    if not url:
        _st.error(
            "❌ **URL não configurada.**\n\n"
            "Adicione em `kitagawa_secrets.env`:\n"
            "```\nGOOGLE_SHEET_URL=https://docs.google.com/...\n```"
        )
        return False

    _st.info(f"🔗 URL: `{url[:80]}...`")

    try:
        df = pd.read_csv(url)
    except Exception as exc:
        _st.error(f"❌ Falha ao baixar CSV: `{exc}`")
        return False

    _st.success(f"✅ Planilha acessível — **{len(df)} linhas**, **{len(df.columns)} colunas**")

    # Mostra colunas encontradas
    _st.markdown("**Colunas encontradas na planilha:**")
    _st.code(str(list(df.columns)))

    # Mostra colunas que o sistema procura
    _st.markdown("**Colunas que o sistema precisa:**")
    _st.code(
        "Carimbo de data/hora  (ou Timestamp)\n"
        "NOME                  (ou Nome, Funcionario)\n"
        "TIPO DE REGISTRO      (ou Tipo, REGISTRO)\n"
        "SERVIÇO REALIZADO     (opcional)\n"
        "PROPRIEDADE           (opcional)"
    )

    # Detecta o mapeamento real
    col_ts   = _encontrar_coluna(df.columns, ["Carimbo de data/hora", "Timestamp"])
    col_nome = _encontrar_coluna(df.columns, ["NOME", "Nome", "Funcionario"])
    col_tipo = _encontrar_coluna(df.columns, ["TIPO DE REGISTRO", "Tipo", "REGISTRO"])

    _ok = all([col_ts, col_nome, col_tipo])
    if _ok:
        _st.success(
            f"✅ Mapeamento OK:\n"
            f"  • Timestamp → `{col_ts}`\n"
            f"  • Nome      → `{col_nome}`\n"
            f"  • Tipo      → `{col_tipo}`"
        )
    else:
        faltando = []
        if not col_ts:   faltando.append("'Carimbo de data/hora'")
        if not col_nome: faltando.append("'NOME'")
        if not col_tipo: faltando.append("'TIPO DE REGISTRO'")
        _st.error(f"❌ Colunas não encontradas: {', '.join(faltando)}")

    # Preview das primeiras linhas
    if not df.empty:
        _st.markdown("**Preview (primeiras 3 linhas):**")
        _st.dataframe(df.head(3), width="stretch")

    # Verifica nomes da planilha vs banco
    if col_nome and not df.empty:
        nomes_planilha = set(
            df[col_nome].dropna().astype(str).str.strip().str.upper().unique()
        )
        try:
            with get_connection() as _conn:
                nomes_db = set(
                    row[0].strip().upper()
                    for row in _conn.execute(
                        "SELECT nome FROM funcionarios WHERE status IS NULL OR TRIM(UPPER(status))='ATIVO'"
                    ).fetchall()
                )
        except Exception:
            nomes_db = set()

        match   = nomes_planilha & nomes_db
        sem_cad = nomes_planilha - nomes_db

        if match:
            _st.success(f"✅ {len(match)} nome(s) coincidem com o cadastro: {sorted(match)}")
        if sem_cad:
            _st.warning(
                f"⚠️ {len(sem_cad)} nome(s) da planilha **não estão cadastrados** no sistema:\n"
                f"{sorted(sem_cad)}\n\n"
                "Cadastre-os em 👥 Funcionários para que os registros sejam importados."
            )

    logger.info("testar_conexao: OK — %d linhas | cols: %s", len(df), list(df.columns))
    return _ok


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import logging as _log
    _log.basicConfig(level=_log.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    print("=" * 60)
    testar_conexao_google_forms()
    print("=" * 60)
    r = atualizar_pontos_nuvem()
    print(f"🎯 {r} novos registros importados")
