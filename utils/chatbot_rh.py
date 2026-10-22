# -*- coding: utf-8 -*-
"""
utils/chatbot_rh.py
====================
Chatbot de autoatendimento RH — Sistema Kitagawa.

Responde perguntas do colaborador sobre seus próprios dados usando
o banco de dados real. Quando configurada a chave ANTHROPIC_API_KEY,
utiliza a API Claude para linguagem natural. Sem a chave, usa respostas
baseadas em regras (fallback robusto).

Dados acessíveis:
  • Banco de horas (saldo atual e extrato)
  • Férias (próximas agendadas e histórico)
  • Escala (dias da semana corrente)
  • Ponto (registros do mês atual)
  • Dados pessoais básicos (cargo, equipe, salário*)
  * Salário exibido apenas se o usuário logado for o próprio funcionário
    OU tiver nível gestor/admin.

Uso em app.py (aba "Chatbot RH"):
    from utils.chatbot_rh import aba_chatbot_rh
    aba_chatbot_rh()
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection
try:
    from utils.formatadores import MESES_PT as _MESES_PT
except ImportError:
    from formatadores import MESES_PT as _MESES_PT
try:
    from utils.calculos_trabalhistas import calcular_inss as _calcular_inss, calcular_irrf as _calcular_irrf
except ImportError:
    def _calcular_inss(s): return s * 0.09
    def _calcular_irrf(s, **kw): return {"irrf": 0.0}


try:
    from utils.formatadores import formatar_moeda  # noqa: F401 — usado por chatbot_rh_regras/_ferramentas (via _cr)
except ImportError:
    from formatadores import formatar_moeda  # noqa: F401

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# COLETA DE CONTEXTO DO BANCO
# ─────────────────────────────────────────────────────────────────────────────

def _saldo_banco_horas(nome: str) -> float:
    """Retorna saldo de banco de horas em horas (positivo = crédito)."""
    try:
        from utils.banco_horas import obter_saldo
        return obter_saldo(nome)
    except Exception:
        pass
    try:
        with get_connection() as conn:
            row = conn.execute(
                """SELECT
                    COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END),0)
                  - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END),0)
                FROM banco_horas WHERE nome_funcionario = ?""",
                (nome,),
            ).fetchone()
        return round(row[0] if row else 0.0, 2)
    except Exception as e:
        logger.warning("chatbot_rh._saldo_banco_horas: %s", e)
        return 0.0


def _ferias_info(nome: str) -> dict:
    """Retorna dict com férias agendadas e dias de descanso do período aquisitivo."""
    info: dict = {"proximas": [], "dias_vencimento": None, "admissao": None}
    try:
        with get_connection() as conn:
            # Férias agendadas futuras
            rows = conn.execute(
                """SELECT data_inicio, data_fim, observacao
                FROM ferias WHERE nome_funcionario = ? AND data_inicio >= ?
                ORDER BY data_inicio""",
                (nome, str(date.today())),
            ).fetchall()
            info["proximas"] = [
                {"inicio": r[0], "fim": r[1], "obs": r[2] or ""} for r in rows
            ]
            # Admissão para cálculo de vencimento
            row_adm = conn.execute(
                "SELECT data_admissao FROM funcionarios WHERE nome = ?", (nome,)
            ).fetchone()
            if row_adm and row_adm[0]:
                info["admissao"] = row_adm[0]
    except Exception as e:
        logger.warning("chatbot_rh._ferias_info: %s", e)
    return info


def _escala_semana(nome: str) -> list[dict]:
    """Retorna registros de escala da semana atual para o funcionário."""
    hoje = date.today()
    seg = hoje - timedelta(days=hoje.weekday())
    dom = seg + timedelta(days=6)
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT data, status, observacao FROM escala
                WHERE nome = ? AND data BETWEEN ? AND ?
                ORDER BY data""",
                (nome, str(seg), str(dom)),
            ).fetchall()
        return [{"data": r[0], "status": r[1], "obs": r[2] or ""} for r in rows]
    except Exception as e:
        logger.warning("chatbot_rh._escala_semana: %s", e)
        return []


def _ponto_mes(nome: str, mes: Optional[int] = None, ano: Optional[int] = None) -> pd.DataFrame:
    """Retorna registros de ponto do mês solicitado (padrão: mês atual).

    Tabela `registros` — onde o Registrar Ponto, a importação e o app gravam
    (a antiga `ponto_registros` não recebe mais nada)."""
    hoje = date.today()
    m = mes or hoje.month
    a = ano or hoje.year
    try:
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT data, entrada, almoco_ida, almoco_retorno, saida, total_horas
                FROM registros WHERE nome = ?
                AND strftime('%Y-%m', data) = ?
                ORDER BY data""",
                conn,
                params=(nome, f"{a:04d}-{m:02d}"),
            )
        return df
    except Exception as e:
        logger.warning("chatbot_rh._ponto_mes: %s", e)
        return pd.DataFrame()


def _cid_agregado(
    equipe: Optional[str] = None,
    meses: int = 12,
    max_cids: int = 10,
) -> dict:
    """
    Agrega dados de CID dos atestados **sem identificar funcionários individualmente**.
    Adequado para incluir no contexto enviado à API — nenhum nome é exposto.

    Args:
        equipe:   Filtrar por equipe específica (None = todas).
        meses:    Janela de tempo em meses a partir de hoje.
        max_cids: Quantidade máxima de CIDs no ranking.

    Returns dict com:
        periodo_meses, equipe, total_atestados, total_dias,
        funcionarios_afetados, top_cids, por_equipe, por_mes
    """
    vazio: dict = {
        "periodo_meses":        meses,
        "equipe":               equipe or "todas",
        "total_atestados":      0,
        "total_dias":           0,
        "funcionarios_afetados": 0,
        "top_cids":             [],
        "por_equipe":           [],
        "por_mes":              [],
    }
    try:
        from datetime import timedelta
        data_corte = (date.today() - timedelta(days=meses * 30)).strftime("%Y-%m-%d")
        # SEGURANÇA: nunca inserir equipe via f-string — usar parâmetro SQL
        equipe_filtro = "AND COALESCE(f.equipe, '') = ?" if equipe else ""

        with get_connection() as conn:
            # ── Totais gerais ────────────────────────────────────────────────
            row_tot = conn.execute(f"""
                SELECT
                    COUNT(*)                        AS total_atestados,
                    COALESCE(SUM(a.dias), 0)        AS total_dias,
                    COUNT(DISTINCT a.nome_funcionario) AS func_afetados
                FROM atestados a
                LEFT JOIN funcionarios f ON f.nome = a.nome_funcionario
                WHERE a.data_inicio >= ?
                {equipe_filtro}
            """, (data_corte, equipe) if equipe else (data_corte,)).fetchone()

            if not row_tot or row_tot[0] == 0:
                return vazio

            vazio["total_atestados"]      = row_tot[0]
            vazio["total_dias"]           = row_tot[1]
            vazio["funcionarios_afetados"] = row_tot[2]

            # ── Top CIDs ─────────────────────────────────────────────────────
            rows_cid = conn.execute(f"""
                SELECT
                    COALESCE(NULLIF(TRIM(a.cid), ''), 'Sem CID')   AS cid,
                    COALESCE(NULLIF(TRIM(a.descricao_cid), ''), '') AS descricao,
                    COUNT(*)                                         AS ocorrencias,
                    COALESCE(SUM(a.dias), 0)                        AS dias_total
                FROM atestados a
                LEFT JOIN funcionarios f ON f.nome = a.nome_funcionario
                WHERE a.data_inicio >= ?
                {equipe_filtro}
                GROUP BY cid, descricao
                ORDER BY ocorrencias DESC, dias_total DESC
                LIMIT ?
            """, (data_corte, max_cids)).fetchall()

            vazio["top_cids"] = [
                {
                    "cid":        r[0],
                    "descricao":  r[1],
                    "ocorrencias": r[2],
                    "dias":       r[3],
                    "pct":        round(r[2] / row_tot[0] * 100, 1),
                }
                for r in rows_cid
            ]

            # ── Por equipe ────────────────────────────────────────────────────
            rows_eq = conn.execute(f"""
                SELECT
                    COALESCE(NULLIF(TRIM(f.equipe), ''), 'Sem equipe') AS equipe,
                    COUNT(*)                                            AS atestados,
                    COALESCE(SUM(a.dias), 0)                           AS dias,
                    COUNT(DISTINCT a.nome_funcionario)                 AS func_afetados
                FROM atestados a
                LEFT JOIN funcionarios f ON f.nome = a.nome_funcionario
                WHERE a.data_inicio >= ?
                GROUP BY equipe
                ORDER BY atestados DESC
            """, (data_corte, equipe) if equipe else (data_corte,)).fetchall()

            vazio["por_equipe"] = [
                {"equipe": r[0], "atestados": r[1], "dias": r[2], "func_afetados": r[3]}
                for r in rows_eq
            ]

            # ── Tendência mensal ──────────────────────────────────────────────
            rows_mes = conn.execute(f"""
                SELECT
                    strftime('%Y-%m', a.data_inicio) AS mes,
                    COUNT(*)                          AS atestados,
                    COALESCE(SUM(a.dias), 0)         AS dias
                FROM atestados a
                LEFT JOIN funcionarios f ON f.nome = a.nome_funcionario
                WHERE a.data_inicio >= ?
                {equipe_filtro}
                GROUP BY mes
                ORDER BY mes DESC
                LIMIT 12
            """, (data_corte, equipe) if equipe else (data_corte,)).fetchall()

            vazio["por_mes"] = [
                {"mes": r[0], "atestados": r[1], "dias": r[2]}
                for r in rows_mes
            ]

    except Exception as e:
        logger.warning("chatbot_rh._cid_agregado: %s", e)

    return vazio


def _meus_cids(nome: str, limit: int = 10) -> list[dict]:
    """
    Retorna os atestados do próprio funcionário com CID.
    Usado no contexto de autoatendimento — só expõe dados do próprio usuário.
    """
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT data_inicio, data_fim, dias,
                       COALESCE(NULLIF(TRIM(cid), ''), 'Sem CID') AS cid,
                       COALESCE(NULLIF(TRIM(descricao_cid), ''), '') AS descricao,
                       tipo
                FROM atestados
                WHERE nome_funcionario = ?
                ORDER BY data_inicio DESC
                LIMIT ?
                """,
                (nome, limit),
            ).fetchall()
        return [
            {
                "data_inicio": r[0], "data_fim": r[1], "dias": r[2],
                "cid": r[3], "descricao": r[4], "tipo": r[5] or "Médico",
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning("chatbot_rh._meus_cids: %s", e)
        return []


def _dados_funcionario(nome: str) -> dict:
    """Retorna dados básicos do funcionário."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                """SELECT cargo, funcao, equipe, turno, tipo_escala,
                          data_admissao, salario_base, matricula, telefone
                FROM funcionarios WHERE nome = ?""",
                (nome,),
            ).fetchone()
        if row:
            return {
                "cargo": row[0] or "", "funcao": row[1] or "",
                "equipe": row[2] or "", "turno": row[3] or "",
                "tipo_escala": row[4] or "", "data_admissao": row[5] or "",
                "salario_base": row[6] or 0.0,
                "matricula": row[7] or "", "telefone": row[8] or "",
            }
    except Exception as e:
        logger.warning("chatbot_rh._dados_funcionario: %s", e)
    return {}


_MESES_NOMES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro"]
_PALAVRAS_NOME_IGNORAR = {"de", "da", "do", "das", "dos", "e"}


def _norm(txt: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(txt).lower())
                   if unicodedata.category(c) != "Mn")


def _achar_funcionario(pergunta: str) -> tuple[Optional[str], list[str]]:
    """Funcionário citado na pergunta ("ponto da cleonice...") → (nome, empatados).

    Conta quantas partes do nome aparecem na pergunta; um vencedor único vira o nome.
    Empate (duas "Maria", por exemplo) devolve os candidatos para o bot perguntar qual."""
    palavras = set(re.findall(r"[a-z]{3,}", _norm(pergunta)))
    if not palavras:
        return None, []
    nomes = [r["nome"] for r in _linhas("SELECT nome FROM funcionarios WHERE nome IS NOT NULL")]
    pontos: dict[str, int] = {}
    for n in nomes:
        partes = {p for p in re.findall(r"[a-z]{3,}", _norm(n)) if p not in _PALAVRAS_NOME_IGNORAR}
        acertos = len(partes & palavras)
        if acertos:
            pontos[n] = acertos
    if not pontos:
        return None, []
    melhor = max(pontos.values())
    topo = sorted(n for n, p in pontos.items() if p == melhor)
    return (topo[0], []) if len(topo) == 1 else (None, topo[:6])


def _achar_meses(pergunta: str) -> list[tuple[int, int]]:
    """Meses citados → [(mês, ano)], até 2. Aceita "07/2026", "2026-07" e nome do mês,
    mesmo com erro de digitação ("junlho" empata entre junho e julho: vão os dois).
    Sem ano: o mês mais recente (julho em outubro = este ano; dezembro em outubro = ano passado)."""
    hoje = date.today()
    p = _norm(pergunta)
    achados: list[tuple[int, int]] = []
    for m, a in re.findall(r"\b(0?[1-9]|1[0-2])\s*/\s*(20\d{2})\b", p):
        achados.append((int(m), int(a)))
    for a, m in re.findall(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", p):
        achados.append((int(m), int(a)))
    if not achados:
        import difflib
        ano_txt = re.search(r"\b(20\d{2})\b", p)
        for palavra in re.findall(r"[a-z]{4,}", p):
            notas = {i: difflib.SequenceMatcher(None, palavra, nome).ratio()
                     for i, nome in enumerate(_MESES_NOMES)}
            melhor = max(notas.values())
            if melhor >= 0.8:
                for i, nota in notas.items():
                    if nota == melhor:
                        mes = i + 1
                        ano = int(ano_txt.group(1)) if ano_txt else (hoje.year if mes <= hoje.month else hoje.year - 1)
                        achados.append((mes, ano))
    vistos: list[tuple[int, int]] = []
    for x in achados:
        if x not in vistos:
            vistos.append(x)
    return vistos[:2]


def _alvo_da_pergunta(pergunta: str, nome: str, nivel: str) -> tuple[str, list[tuple[int, int]], list[str]]:
    """(funcionário, meses, empatados). Só gestor/admin consultam outra pessoa pelo nome."""
    alvo, empatados = (None, [])
    if nivel in ("gestor", "admin"):
        alvo, empatados = _achar_funcionario(pergunta)
    return alvo or nome, _achar_meses(pergunta), empatados


def _linhas(sql: str, params: tuple = ()) -> list[dict]:
    """SELECT → lista de dicts (via cursor.description: libsql não tem row_factory). [] se falhar."""
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, params)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception as e:
        logger.debug("chatbot_rh._linhas: %s", e)
        return []


def _pedidos_do_funcionario(nome: str, limite: int = 8) -> list[dict]:
    """Pedidos (férias, abono, documento, ajuste de ponto...) e a situação de cada um."""
    return _linhas(
        "SELECT tipo, status, criado_em, resolvido_em, observacao FROM solicitacoes_aprovacao "
        "WHERE funcionario = ? ORDER BY criado_em DESC LIMIT ?", (nome, limite))


def _saude_do_funcionario(nome: str) -> dict:
    """Exames (ASO) a fazer, cursos NR com vencimento e EPIs em uso."""
    return {
        "exames_pendentes": _linhas(
            "SELECT tipo_exame, data_prevista FROM agenda_exames "
            "WHERE UPPER(TRIM(funcionario)) = UPPER(TRIM(?)) "
            "AND COALESCE(TRIM(data_realizado), '') = '' ORDER BY data_prevista", (nome,)),
        "cursos_nr": _linhas(
            "SELECT nr_codigo, nr_nome, data_realizacao, data_vencimento FROM cursos_nr "
            "WHERE UPPER(TRIM(nome_funcionario)) = UPPER(TRIM(?)) AND COALESCE(ativo, 1) = 1 "
            "ORDER BY data_vencimento", (nome,)),
        "epis_em_uso": _linhas(
            "SELECT COALESCE(e.nome, 'EPI') AS epi, x.data_entrega, x.data_validade "
            "FROM entrega_epi x LEFT JOIN epis e ON e.id = x.epi_id "
            "WHERE UPPER(TRIM(x.funcionario)) = UPPER(TRIM(?)) AND COALESCE(x.devolvido, 0) = 0 "
            "ORDER BY x.data_validade", (nome,)),
    }


def _alertas_atuais() -> list:
    """Alertas já calculados pelo Início (cache em background); [] enquanto carregam."""
    try:
        from abas.home_v2 import _alertas_estado
        pronto, alertas = _alertas_estado()
        return alertas if pronto else []
    except Exception:
        return []


def _alertas_do_funcionario(nome: str) -> list[dict]:
    alvo = nome.strip().upper()
    return [{"tipo": a.tipo, "gravidade": a.severidade, "mensagem": a.mensagem,
             "acao": a.acao_sugerida or ""}
            for a in _alertas_atuais() if str(a.funcionario).strip().upper() == alvo]


def _resumo_empresa() -> dict:
    """Para gestor/admin: alertas urgentes por tipo (com nomes) e aprovações pendentes."""
    por_tipo: dict[str, dict] = {}
    for a in _alertas_atuais():
        if a.severidade not in ("CRÍTICA", "ALTA"):
            continue
        g = por_tipo.setdefault(a.tipo, {"gravidade": a.severidade, "total": 0, "quem": []})
        g["total"] += 1
        if len(g["quem"]) < 15:
            g["quem"].append(a.funcionario)
    pendentes = _linhas(
        "SELECT tipo, funcionario, criado_em FROM solicitacoes_aprovacao "
        "WHERE status = 'pendente' ORDER BY criado_em LIMIT 20")
    return {"alertas_urgentes_por_tipo": por_tipo, "aprovacoes_pendentes": pendentes}


def _montar_contexto(nome: str, nivel: str = "funcionario",
                     equipe_cid: Optional[str] = None,
                     meses_cid: int = 12,
                     meses_ponto: Optional[list[tuple[int, int]]] = None,
                     empatados: Optional[list[str]] = None) -> str:
    """
    Monta bloco de contexto JSON para a API Claude.

    Para gestor/admin, inclui análise agregada de CID (sem PII individual).
    Para funcionário, inclui apenas os próprios atestados.

    Args:
        nome:       Nome do funcionário consultado.
        nivel:      Nível de acesso do usuário logado.
        equipe_cid: Filtro de equipe para análise de CID (gestor).
        meses_cid:  Janela temporal em meses para análise de CID.
    """
    saldo_bh = _saldo_banco_horas(nome)
    ferias    = _ferias_info(nome)
    escala    = _escala_semana(nome)
    df_ponto  = _ponto_mes(nome)
    func_data = _dados_funcionario(nome)

    # Ponto do mês — resumo
    total_dias  = len(df_ponto)
    # ✅ FIX: df_ponto["total_horas"] levanta KeyError quando a tabela ponto_registros
    # não tem essa coluna (banco legado ou schema desatualizado). Usar .get() seguro.
    total_horas = round(df_ponto["total_horas"].sum(), 2) if (not df_ponto.empty and "total_horas" in df_ponto.columns) else 0.0

    ctx = {
        "funcionario": nome,
        "data_hoje": str(date.today()),
        "cargo": func_data.get("funcao") or func_data.get("cargo", ""),
        "equipe": func_data.get("equipe", ""),
        "turno": func_data.get("turno", ""),
        "tipo_escala": func_data.get("tipo_escala", ""),
        "data_admissao": func_data.get("data_admissao", ""),
        "matricula": func_data.get("matricula", ""),
        "banco_de_horas": {
            "saldo_horas": saldo_bh,
            "situacao": "crédito" if saldo_bh >= 0 else "débito",
        },
        "ferias": {
            "proximas_agendadas": ferias["proximas"],
            "admissao": ferias.get("admissao"),
        },
        "escala_semana_atual": escala,
        "ponto_mes_atual": {
            "mes": f"{_MESES_PT[date.today().month - 1]}/{date.today().year}",
            "dias_registrados": total_dias,
            "total_horas": total_horas,
        },
        # Ponto dia a dia dos meses citados na pergunta ("ponto de julho 2026")
        "ponto_dos_meses_pedidos": [
            {"mes": f"{_MESES_PT[m - 1]}/{a}",
             "registros": json.loads(_ponto_mes(nome, m, a).to_json(orient="records", force_ascii=False))}
            for m, a in (meses_ponto or [])
        ],
        "pedidos_recentes": _pedidos_do_funcionario(nome),
        "saude_e_seguranca": _saude_do_funcionario(nome),
        "alertas_do_funcionario": _alertas_do_funcionario(nome),
    }
    # Salário: exibe só para gestor/admin ou para o próprio em self-service
    if nivel in ("gestor", "admin"):
        ctx["salario_base"] = func_data.get("salario_base", 0.0)
        # Análise agregada de CID — sem nomes individuais
        ctx["analise_cid"] = _cid_agregado(equipe=equipe_cid, meses=meses_cid)
        ctx["resumo_empresa"] = _resumo_empresa()
    if empatados:
        ctx["funcionarios_com_nome_parecido"] = empatados
    else:
        # Funcionário vê apenas seus próprios atestados com CID
        meus = _meus_cids(nome)
        ctx["meus_cids"] = meus[:5]  # limita a 5 para não estourar tokens

    return json.dumps(ctx, ensure_ascii=False, indent=2)


# ─────────────────────────────────────────────────────────────────────────────
# RESPOSTAS BASEADAS EM REGRAS (fallback sem API)
# ─────────────────────────────────────────────────────────────────────────────


# Tela do menu sugerida como atalho depois da resposta, por assunto da pergunta





# ─────────────────────────────────────────────────────────────────────────────
# TOOL CALLING — definições das ferramentas para a API Claude
# ─────────────────────────────────────────────────────────────────────────────





def _chamar_api_tools(pergunta: str, nome: str, nivel: str, historico: list[dict]) -> str:
    """
    Chama a API Claude com tool calling.
    Claude decide quais dados buscar; executamos as ferramentas e retornamos
    os resultados até Claude dar a resposta final.
    Retorna string vazia se a API não estiver disponível ou falhar.
    """
    try:
        import requests
    except ImportError:
        return ""

    try:
        api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key:
        return ""

    system = (
        "Você é o assistente de RH do Sistema Kitagawa. "
        f"O funcionário sendo consultado é: {nome}. "
        f"Nível de acesso do usuário: {nivel}. "
        "Use as ferramentas disponíveis para buscar dados antes de responder. "
        "Seja direto, amigável e use português brasileiro informal. "
        "Formate respostas com markdown simples. Máximo: 400 palavras."
    )

    msgs: list[dict] = []
    for h in historico[-4:]:
        msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": pergunta})

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    try:
        for _ in range(5):  # max 5 turnos de tool calling
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json={
                    "model": "claude-haiku-4-5-20251001",
                    "max_tokens": 900,
                    "system": system,
                    "tools": _chatbot_rh_ferramentas()._TOOLS,
                    "messages": msgs,
                },
                timeout=20,
            )
            if resp.status_code != 200:
                logger.warning("chatbot tools HTTP %s: %.200s", resp.status_code, resp.text)
                return ""

            data = resp.json()
            stop_reason = data.get("stop_reason", "")
            content     = data.get("content", [])

            # Acrescenta resposta do assistente ao histórico local
            msgs.append({"role": "assistant", "content": content})

            if stop_reason == "end_turn":
                # Extrai texto da resposta final
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        return block["text"]
                return ""

            if stop_reason == "tool_use":
                # Executa todas as ferramentas solicitadas
                tool_results = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        resultado = _chatbot_rh_ferramentas()._executar_ferramenta(
                            block["name"], block.get("input", {}), nome, nivel
                        )
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block["id"],
                            "content": resultado,
                        })
                msgs.append({"role": "user", "content": tool_results})
                continue

            # stop_reason inesperado — encerra
            break

    except Exception as e:
        logger.warning("chatbot_rh._chamar_api_tools: %s", e)

    return ""


# ─────────────────────────────────────────────────────────────────────────────
# CHAMADA À API CLAUDE (quando disponível)
# ─────────────────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """Você é o assistente de RH do Sistema Kitagawa.
Responda perguntas do colaborador sobre seus próprios dados de trabalho.
Use APENAS as informações do contexto JSON fornecido — nunca invente dados.
Seja direto, amigável e use português brasileiro informal.
Formate respostas com markdown simples (negrito para valores importantes).
Se a pergunta não puder ser respondida com os dados disponíveis, diga isso claramente
e oriente o colaborador a falar com o RH ou gestor.
Você pode responder sobre: banco de horas, férias, escala, ponto, dados cadastrais,
salário/histórico salarial, atestados médicos, ocorrências/advertências, pedidos feitos
ao RH e a situação de cada um ("pedidos_recentes"), exames, cursos NR e EPIs
("saude_e_seguranca") e os alertas do funcionário ("alertas_do_funcionario").
Nunca invente dados de salário, atestado ou ocorrência que não estejam no contexto.

O campo "funcionario" diz de quem são os dados — pode ser alguém citado na pergunta, e não
o funcionário selecionado na tela. Comece a resposta dizendo de quem está falando.
Se a pergunta citar um mês, o ponto dia a dia dele vem em "ponto_dos_meses_pedidos"
(entrada, almoço, saída e total de horas por dia); se vierem dois meses é porque o mês
foi digitado de forma ambígua — responda sobre o mais provável e diga qual usou.
Se vier "funcionarios_com_nome_parecido", o nome citado combina com mais de uma pessoa:
não escolha — liste os nomes e peça para a pessoa dizer qual.

VISÃO DA EMPRESA (somente para gestores/admin):
Quando o contexto incluir "resumo_empresa", você pode responder perguntas gerais como
"quem está com férias vencidas?", "quantas aprovações estão pendentes?" ou "quais os
problemas mais urgentes?" usando "alertas_urgentes_por_tipo" e "aprovacoes_pendentes".
Se a lista de alertas vier vazia, diga que os alertas ainda estão sendo calculados e
sugira abrir a tela Alertas.

ANÁLISE DE CID (somente para gestores/admin):
Quando o contexto incluir a chave "analise_cid", você pode responder perguntas sobre:
- Quais CIDs são mais frequentes na empresa ou em um setor específico.
- Qual equipe tem mais afastamentos.
- Tendência de atestados por mês.
- Total de dias perdidos por doença em um período.
Ao responder sobre CID, SEMPRE use dados agregados — nunca cite nomes de funcionários
individualmente. Mostre porcentagens e comparações entre equipes quando útil.
Se perguntarem por um CID específico (ex: "o que é J00?"), explique a categoria
médica de forma simples sem fazer diagnósticos ou recomendações médicas.

Máximo: 400 palavras por resposta."""


def _chamar_api(pergunta: str, contexto: str, historico: list[dict]) -> str:
    """Chama a API Claude com contexto do banco. Retorna string vazia se falhar."""
    try:
        import requests
    except ImportError:
        return ""

    try:
        api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    if not api_key:
        return ""

    msgs = []
    # Inclui até as últimas 6 mensagens do histórico
    for h in historico[-6:]:
        msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({
        "role": "user",
        "content": f"CONTEXTO (dados do banco):\n```json\n{contexto}\n```\n\nPERGUNTA: {pergunta}",
    })

    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-haiku-4-5-20251001",  # modelo rápido e barato
                "max_tokens": 900,
                "system": _SYSTEM_PROMPT,
                "messages": msgs,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json()["content"][0]["text"]
        # ✅ FIX: erros HTTP eram silenciados — sem log era impossível diagnosticar
        # falhas de autenticação (401), rate-limit (429) ou quota (529).
        logger.warning(
            "chatbot_rh._chamar_api: API retornou HTTP %s — %.200s",
            resp.status_code,
            resp.text,
        )
    except Exception as e:
        logger.warning("chatbot_rh._chamar_api: %s", e)
    return ""


def _chamar_groq_rh(pergunta: str, nome: str, nivel: str, historico: list[dict]) -> str:
    """
    Groq como 3º tier do chatbot RH.
    Usa o mesmo contexto DB do path Claude + busca web para perguntas gerais.
    """
    try:
        from utils.llm_local import chamar_groq, verificar_groq, buscar_web
    except ImportError:
        from llm_local import chamar_groq, verificar_groq, buscar_web

    if not verificar_groq():
        return ""

    alvo, meses, empatados = _alvo_da_pergunta(pergunta, nome, nivel)
    contexto = _montar_contexto(alvo, nivel, meses_ponto=meses, empatados=empatados)

    # Perguntas gerais (fora do escopo de dados pessoais) buscam na web
    intencao = _chatbot_rh_regras()._detectar_intencao(pergunta)
    web_ctx = ""
    if intencao == "geral":
        resultados = buscar_web(
            f"{pergunta} legislação trabalhista brasil", max_results=3
        )
        if resultados:
            trechos = "\n".join(
                f"- {r.get('title','')}: {r.get('body','')[:200]}"
                for r in resultados
            )
            web_ctx = f"\n\nFONTES WEB (use como referência, resuma em português):\n{trechos}"

    prompt = (
        f"DADOS DO FUNCIONÁRIO (banco interno):\n```json\n{contexto}\n```"
        + web_ctx
        + f"\n\nPERGUNTA: {pergunta}"
    )
    return chamar_groq(prompt, system=_SYSTEM_PROMPT, historico=historico, max_tokens=900)


# ─────────────────────────────────────────────────────────────────────────────
# INTERFACE STREAMLIT — implementação em utils/chatbot_rh_ui.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_chatbot_rh() -> None:
    """Facade — implementação em utils/chatbot_rh_ui.py."""
    try:
        from utils.chatbot_rh_ui import aba_chatbot_rh as _fn
    except ImportError:
        from chatbot_rh_ui import aba_chatbot_rh as _fn
    _fn()


# ─── Movido para utils/chatbot_rh_regras.py ─────────────────────────────────────

def _chatbot_rh_regras():
    try:
        from utils import chatbot_rh_regras as _m
    except ImportError:
        import chatbot_rh_regras as _m
    return _m


_NOMES_CHATBOT_RH_REGRAS = frozenset({'_PALAVRAS', 'ATALHO_POR_INTENCAO', '_detectar_intencao', '_resposta_regra'})


def __getattr__(nome: str):
    """Nomes antigos que agora moram em outros módulos (divisão do arquivo)."""
    if nome in _NOMES_CHATBOT_RH_REGRAS:
        return getattr(_chatbot_rh_regras(), nome)
    if nome in _NOMES_CHATBOT_RH_FERRAMENTAS:
        return getattr(_chatbot_rh_ferramentas(), nome)
    raise AttributeError(nome)


# ─── Movido para utils/chatbot_rh_ferramentas.py ─────────────────────────────────────

def _chatbot_rh_ferramentas():
    try:
        from utils import chatbot_rh_ferramentas as _m
    except ImportError:
        import chatbot_rh_ferramentas as _m
    return _m


_NOMES_CHATBOT_RH_FERRAMENTAS = frozenset({'_TOOLS', '_executar_ferramenta'})
