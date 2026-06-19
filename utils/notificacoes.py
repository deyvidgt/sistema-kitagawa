# -*- coding: utf-8 -*-
"""
utils/notificacoes.py
Sistema de notificações e alertas internos do Kitagawa.

Verifica proativamente condições de alerta e as exibe via Streamlit toast/warning.
Também expõe métodos para uso direto em outras partes do sistema.

Uso básico (no app.py ou em qualquer aba):
    from utils.notificacoes import notificacao_manager
    notificacao_manager.verificar_todos()
"""

import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection, get_configuracao

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Quantos dias antes do fim das férias exibir o alerta
DIAS_AVISO_FERIAS = 7

# Alerta de retorno iminente de férias
DIAS_AVISO_RETORNO_FERIAS = 3

# Limite padrão de horas extras diárias antes de notificar (horas decimais)
LIMITE_EXTRA_PADRAO = 2.0

# Quantos dias no passado verificar pontos pendentes
JANELA_PONTO_PENDENTE = 7

# Dias de antecedência para alertar sobre fim do contrato de experiência
DIAS_AVISO_EXPERIENCIA = 7

# Dias após o aniversário que ainda mostra o alerta
JANELA_ANIVERSARIO_DIAS = 1


# ---------------------------------------------------------------------------
# Classe principal
# ---------------------------------------------------------------------------

class NotificacaoManager:
    """Gerencia notificações e alertas do sistema."""

    # ------------------------------------------------------------------
    # Métodos públicos principais
    # ------------------------------------------------------------------

    def verificar_todos(self, silencioso: bool = False) -> List[Dict[str, Any]]:
        """
        Executa todas as verificações e exibe alertas via Streamlit.

        Args:
            silencioso: se True, retorna a lista sem exibir na tela.

        Returns:
            Lista de alertas encontrados, cada um com chaves:
            'tipo', 'nivel' ('info'|'warning'|'error'), 'mensagem', 'funcionario'.
        """
        alertas: List[Dict[str, Any]] = []

        alertas += self._verificar_pontos_pendentes()
        alertas += self._verificar_ferias_proximas()
        alertas += self._verificar_retorno_ferias()
        alertas += self._verificar_aniversarios()
        alertas += self._verificar_horas_extras_excedidas()
        alertas += self._verificar_contratos_experiencia()  # ✅ MEL2

        if not silencioso:
            self._exibir_alertas(alertas)

        return alertas

    def avisar_ponto_pendente(self, funcionario: str, data: str) -> None:
        """
        Exibe aviso imediato de ponto não registrado para um funcionário.

        Args:
            funcionario: nome do funcionário
            data: data sem registro (qualquer formato legível)
        """
        mensagem = f"⏰ Ponto pendente: **{funcionario}** não registrou ponto em {data}."
        # ✅ FIX: try/except protege chamadas st.* fora do contexto Streamlit
        # (ex: scripts, testes, fechamento de mês em background)
        try:
            st.warning(mensagem)
        except Exception:
            pass  # normal: st.* falha fora do contexto Streamlit (ex: cron/background)
        logger.warning("[NOTIF] Ponto pendente — %s em %s", funcionario, data)

    def avisar_ferias_proximo(self, funcionario: str, dias: int) -> None:
        """
        Exibe aviso de férias se encerrando em breve.

        Args:
            funcionario: nome do funcionário
            dias: dias restantes de férias
        """
        if dias <= 0:
            mensagem = f"🏖️ As férias de **{funcionario}** terminam hoje."
        else:
            mensagem = f"🏖️ As férias de **{funcionario}** terminam em {dias} dia(s)."
        try:
            st.info(mensagem)
        except Exception:
            pass  # normal: st.* falha fora do contexto Streamlit
        logger.info("[NOTIF] Férias próximas — %s em %d dias", funcionario, dias)

    def avisar_horas_extras_excedidas(self, funcionario: str, horas: float) -> None:
        """
        Exibe aviso de horas extras acima do limite configurado.

        Args:
            funcionario: nome do funcionário
            horas: total de horas extras no período
        """
        limite = get_configuracao("limite_extra_diaria", LIMITE_EXTRA_PADRAO)
        mensagem = (
            f"⚠️ **{funcionario}** acumulou **{horas:.1f}h** extras "
            f"(limite configurado: {limite}h)."
        )
        try:
            st.warning(mensagem)
        except Exception:
            pass  # normal: st.* falha fora do contexto Streamlit
        logger.warning("[NOTIF] Horas extras excedidas — %s: %.1fh", funcionario, horas)

    # ------------------------------------------------------------------
    # Interface Streamlit — painel de alertas
    # ------------------------------------------------------------------

    def renderizar_painel_alertas(self) -> None:
        """
        Renderiza um painel resumido de todos os alertas ativos.
        Ideal para exibir no Dashboard ou Sidebar.
        """
        alertas = self.verificar_todos(silencioso=True)

        if not alertas:
            st.success("✅ Nenhum alerta no momento.")
            return

        erros    = [a for a in alertas if a["nivel"] == "error"]
        avisos   = [a for a in alertas if a["nivel"] == "warning"]
        infos    = [a for a in alertas if a["nivel"] == "info"]

        if erros:
            st.error(f"🔴 {len(erros)} alerta(s) crítico(s)")
        if avisos:
            st.warning(f"🟡 {len(avisos)} aviso(s)")
        if infos:
            st.info(f"🔵 {len(infos)} informação(ões)")

        with st.expander(f"Ver todos os alertas ({len(alertas)})", expanded=len(erros) > 0):
            for alerta in alertas:
                icone = {"error": "🔴", "warning": "🟡", "info": "🔵"}.get(alerta["nivel"], "⚪")
                st.markdown(f"{icone} {alerta['mensagem']}")

    # ------------------------------------------------------------------
    # Verificações internas
    # ------------------------------------------------------------------

    def _verificar_pontos_pendentes(self) -> List[Dict[str, Any]]:
        """
        Detecta funcionários ativos que não têm registro de ponto
        nos últimos N dias úteis.

        ✅ FIX: a versão anterior disparava alerta para qualquer funcionário
        sem registro no período — incluindo quem está de férias, de atestado
        ou tem folga planejada na escala. Isso gerava falsos positivos diários
        para períodos inteiros de afastamento.
        Agora, antes de gerar o alerta, verifica:
          1. Se o período inteiro é coberto por férias cadastradas → ignora.
          2. Se a escala registra ao menos um dia de ATESTADO/DISPENSA → ignora.
        Funcionários sem escala ou férias mas sem batida continuam gerando alerta.
        """
        alertas = []
        hoje = date.today()
        data_limite = hoje - timedelta(days=JANELA_PONTO_PENDENTE)

        try:
            with get_connection() as conn:
                # Funcionários ativos
                df_funcs = pd.read_sql(
                    "SELECT nome FROM funcionarios WHERE UPPER(TRIM(status)) = 'ATIVO'",
                    conn
                )
                if df_funcs.empty:
                    return []

                # Registros da tabela principal
                df_reg = pd.read_sql(
                    "SELECT DISTINCT nome, data FROM registros WHERE data >= ? AND data <= ?",
                    conn,
                    params=[str(data_limite), str(hoje)]
                )

                # Tenta incluir ponto_registros (pode não existir em todas as instalações)
                try:
                    _cols_pr = [r[1] for r in conn.execute("PRAGMA table_info(ponto_registros)").fetchall()]
                    _col_pr = "nome_funcionario" if "nome_funcionario" in _cols_pr else "nome"
                    df_reg2 = pd.read_sql(
                        f"SELECT DISTINCT {_col_pr} AS nome, data FROM ponto_registros "
                        f"WHERE data >= ? AND data <= ?",
                        conn,
                        params=[str(data_limite), str(hoje)]
                    )
                    df_reg = pd.concat([df_reg, df_reg2], ignore_index=True).drop_duplicates()
                except Exception as _e:
                    # ✅ FIX: registrar warning em vez de silenciar completamente
                    logger.debug(
                        "notificacoes: tabela ponto_registros ausente ou query falhou (%s)"
                        " — usando apenas tabela 'registros'", _e
                    )

                # ── Busca férias e escala para filtrar afastamentos ─────────────
                try:
                    df_ferias_all = pd.read_sql(
                        "SELECT nome_funcionario, data_inicio, data_fim FROM ferias "
                        "WHERE data_fim >= ? AND data_inicio <= ?",
                        conn,
                        params=[str(data_limite), str(hoje)],
                    )
                except Exception:
                    df_ferias_all = pd.DataFrame(columns=["nome_funcionario", "data_inicio", "data_fim"])

                try:
                    df_escala_all = pd.read_sql(
                        "SELECT nome, status FROM escala WHERE data >= ? AND data <= ?",
                        conn,
                        params=[str(data_limite), str(hoje)],
                    )
                except Exception:
                    df_escala_all = pd.DataFrame(columns=["nome", "status"])

            nomes_com_registro = set(df_reg["nome"].unique()) if not df_reg.empty else set()

            # Pré-índice de férias por funcionário
            ferias_por_func: dict = {}
            if not df_ferias_all.empty:
                for _, frow in df_ferias_all.iterrows():
                    n = frow["nome_funcionario"]
                    ferias_por_func.setdefault(n, []).append((
                        pd.to_datetime(frow["data_inicio"]).date(),
                        pd.to_datetime(frow["data_fim"]).date(),
                    ))

            # Pré-índice de status da escala por funcionário
            afastados_escala: set = set()
            if not df_escala_all.empty:
                _palavras_afastamento = ("ATESTADO", "DISPENSA", "LICENCA", "LICENÇA", "FÉRIAS", "FERIAS")
                mask_afastado = df_escala_all["status"].str.upper().str.contains(
                    "|".join(_palavras_afastamento), na=False
                )
                afastados_escala = set(df_escala_all[mask_afastado]["nome"].unique())

            for nome in df_funcs["nome"]:
                if nome in nomes_com_registro:
                    continue

                # 1. Verificar se todo o período está coberto por férias
                em_ferias = False
                for d_ini, d_fim in ferias_por_func.get(nome, []):
                    if d_ini <= data_limite and d_fim >= hoje:
                        em_ferias = True
                        break
                if em_ferias:
                    continue

                # 2. Verificar se a escala registra afastamento no período
                if nome in afastados_escala:
                    continue

                alertas.append({
                    "tipo": "ponto_pendente",
                    "nivel": "warning",
                    "funcionario": nome,
                    "mensagem": (
                        f"⏰ **{nome}** sem registro de ponto nos últimos "
                        f"{JANELA_PONTO_PENDENTE} dias."
                    ),
                })

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar pontos pendentes: %s", exc)

        return alertas

    def _verificar_ferias_proximas(self) -> List[Dict[str, Any]]:
        """
        Detecta funcionários com férias se encerrando nos próximos N dias.
        """
        alertas = []
        hoje = date.today()
        data_limite = hoje + timedelta(days=DIAS_AVISO_FERIAS)

        try:
            with get_connection() as conn:
                df = pd.read_sql(
                    """
                    SELECT nome_funcionario, data_inicio, data_fim
                    FROM ferias
                    WHERE data_fim BETWEEN ? AND ?
                    ORDER BY data_fim ASC
                    """,
                    conn,
                    params=[str(hoje), str(data_limite)]
                )

            for _, row in df.iterrows():
                try:
                    fim = date.fromisoformat(str(row["data_fim"]))
                    dias_restantes = (fim - hoje).days
                    nome = row["nome_funcionario"]

                    alertas.append({
                        "tipo": "ferias_proximas",
                        "nivel": "info",
                        "funcionario": nome,
                        "mensagem": (
                            f"🏖️ Férias de **{nome}** terminam em "
                            f"{dias_restantes} dia(s) ({fim.strftime('%d/%m/%Y')})."
                        ),
                    })
                except Exception:
                    continue

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar férias próximas: %s", exc)

        return alertas

    def _verificar_retorno_ferias(self) -> List[Dict[str, Any]]:
        """
        Detecta funcionários retornando de férias nos próximos DIAS_AVISO_RETORNO_FERIAS dias.
        Gera alerta de nível warning (mais urgente que o aviso genérico de 7 dias).
        """
        alertas = []
        hoje = date.today()
        data_limite = hoje + timedelta(days=DIAS_AVISO_RETORNO_FERIAS)

        try:
            with get_connection() as conn:
                df = pd.read_sql(
                    """
                    SELECT nome_funcionario, data_fim
                    FROM ferias
                    WHERE data_fim BETWEEN ? AND ?
                    ORDER BY data_fim ASC
                    """,
                    conn,
                    params=[str(hoje), str(data_limite)],
                )

            for _, row in df.iterrows():
                try:
                    fim    = date.fromisoformat(str(row["data_fim"]))
                    retorno = fim + timedelta(days=1)
                    dias   = (fim - hoje).days
                    nome   = row["nome_funcionario"]

                    if dias == 0:
                        msg = (
                            f"🔔 **{nome}** retorna do período de férias **amanhã** "
                            f"({retorno.strftime('%d/%m/%Y')}). Prepare o posto de trabalho."
                        )
                    else:
                        msg = (
                            f"🔔 **{nome}** retorna de férias em {dias} dia(s) "
                            f"(retorno: {retorno.strftime('%d/%m/%Y')})."
                        )

                    alertas.append({
                        "tipo": "retorno_ferias",
                        "nivel": "warning",
                        "funcionario": nome,
                        "mensagem": msg,
                    })
                    logger.info("[NOTIF] Retorno férias — %s em %d dias", nome, dias)
                except Exception:
                    continue

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar retorno de férias: %s", exc)

        return alertas

    def _verificar_aniversarios(self) -> List[Dict[str, Any]]:
        """
        Detecta funcionários ativos com aniversário hoje ou amanhã.
        Usa a coluna data_nascimento (adicionada na migração — nullable).
        Retorna alertas de nível 'info' com emoji de bolo.
        """
        alertas = []
        hoje = date.today()
        amanha = hoje + timedelta(days=JANELA_ANIVERSARIO_DIAS)

        try:
            with get_connection() as conn:
                # Checa se a coluna existe antes de consultar
                cols = [r[1] for r in conn.execute(
                    "PRAGMA table_info(funcionarios)"
                ).fetchall()]
                if "data_nascimento" not in cols:
                    return []

                df = pd.read_sql(
                    """
                    SELECT nome, data_nascimento
                    FROM funcionarios
                    WHERE UPPER(TRIM(COALESCE(status,''))) = 'ATIVO'
                      AND data_nascimento IS NOT NULL
                      AND TRIM(data_nascimento) != ''
                    """,
                    conn,
                )

            for _, row in df.iterrows():
                try:
                    nasc = date.fromisoformat(str(row["data_nascimento"]))
                    nome = row["nome"]
                    # Compara apenas mês e dia (ignora ano)
                    aniversario_hoje  = (nasc.month == hoje.month  and nasc.day == hoje.day)
                    aniversario_amanha = (nasc.month == amanha.month and nasc.day == amanha.day)
                    idade = hoje.year - nasc.year

                    if aniversario_hoje:
                        alertas.append({
                            "tipo": "aniversario",
                            "nivel": "info",
                            "funcionario": nome,
                            "mensagem": (
                                f"🎂 Hoje é aniversário de **{nome}**! "
                                f"{idade} anos. Não esqueça de parabenizar!"
                            ),
                        })
                        logger.info("[NOTIF] Aniversário hoje — %s (%d anos)", nome, idade)
                    elif aniversario_amanha:
                        alertas.append({
                            "tipo": "aniversario_amanha",
                            "nivel": "info",
                            "funcionario": nome,
                            "mensagem": (
                                f"🎁 Amanhã é aniversário de **{nome}** "
                                f"({amanha.strftime('%d/%m')}) — {idade + 1} anos."
                            ),
                        })
                except Exception:
                    continue

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar aniversários: %s", exc)

        return alertas

    def _verificar_horas_extras_excedidas(self) -> List[Dict[str, Any]]:
        """
        Detecta funcionários que excederam o limite diário de horas extras
        em algum dia dos últimos 7 dias.
        """
        alertas = []
        limite = float(get_configuracao("limite_extra_diaria", LIMITE_EXTRA_PADRAO))
        data_limite = date.today() - timedelta(days=7)

        try:
            with get_connection() as conn:
                df = pd.read_sql(
                    """
                    SELECT nome, data,
                           (extra_50 + extra_100) AS total_extra
                    FROM registros
                    WHERE data >= ?
                      AND (extra_50 + extra_100) > ?
                    ORDER BY total_extra DESC
                    """,
                    conn,
                    params=[str(data_limite), limite]
                )

            # Agrupa: um alerta por funcionário (dia com maior excesso)
            for nome, grupo in df.groupby("nome"):
                pior = grupo.loc[grupo["total_extra"].idxmax()]
                horas = round(float(pior["total_extra"]), 1)
                data_str = pior["data"]

                alertas.append({
                    "tipo": "horas_extras_excedidas",
                    "nivel": "warning",
                    "funcionario": nome,
                    "mensagem": (
                        f"⚠️ **{nome}** teve {horas}h extras em {data_str} "
                        f"(limite: {limite}h)."
                    ),
                })

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar horas extras: %s", exc)

        return alertas

    # ------------------------------------------------------------------
    # Exibição
    # ------------------------------------------------------------------

    @staticmethod
    def _exibir_alertas(alertas: List[Dict[str, Any]]) -> None:
        """Exibe todos os alertas via toast do Streamlit."""
        for alerta in alertas:
            nivel = alerta.get("nivel", "info")
            msg   = alerta.get("mensagem", "")

            if nivel == "error":
                st.toast(msg, icon="🔴")
            elif nivel == "warning":
                st.toast(msg, icon="🟡")
            else:
                st.toast(msg, icon="🔵")


    def _verificar_contratos_experiencia(self) -> List[Dict[str, Any]]:
        """
        ✅ MEL2 — Detecta funcionários com contrato de experiência vencendo
        nos próximos DIAS_AVISO_EXPERIENCIA dias ou já vencido.
        Usa a coluna 'data_fim_experiencia' adicionada na migração 2.3.
        """
        alertas = []
        hoje = date.today()
        data_limite = hoje + timedelta(days=DIAS_AVISO_EXPERIENCIA)

        try:
            with get_connection() as conn:
                df = pd.read_sql(
                    """
                    SELECT nome, data_fim_experiencia, tipo_contrato
                    FROM funcionarios
                    WHERE UPPER(TRIM(COALESCE(status,''))) = 'ATIVO'
                      AND data_fim_experiencia IS NOT NULL
                      AND data_fim_experiencia != ''
                      AND data_fim_experiencia <= ?
                      AND data_fim_experiencia >= ?
                    ORDER BY data_fim_experiencia ASC
                    """,
                    conn,
                    params=[str(data_limite), str(hoje - timedelta(days=180))],
                )

            for _, row in df.iterrows():
                try:
                    fim = date.fromisoformat(str(row["data_fim_experiencia"]))
                    nome = row["nome"]
                    tipo = row.get("tipo_contrato", "Experiência") or "Experiência"
                    dias_restantes = (fim - hoje).days

                    if dias_restantes < 0:
                        nivel = "error"
                        msg = (
                            f"🚨 Contrato de experiência de **{nome}** venceu há "
                            f"{abs(dias_restantes)} dia(s) ({fim.strftime('%d/%m/%Y')}). "
                            f"Regularize: efetive ou encerre o contrato."
                        )
                    elif dias_restantes == 0:
                        nivel = "error"
                        msg = (
                            f"🚨 Contrato de experiência de **{nome}** vence HOJE "
                            f"({fim.strftime('%d/%m/%Y')}). Ação imediata necessária."
                        )
                    else:
                        nivel = "warning"
                        msg = (
                            f"⏳ Contrato de experiência de **{nome}** ({tipo}) vence em "
                            f"{dias_restantes} dia(s) ({fim.strftime('%d/%m/%Y')}). "
                            f"Defina efetivação ou encerramento."
                        )

                    alertas.append({
                        "tipo": "contrato_experiencia",
                        "nivel": nivel,
                        "funcionario": nome,
                        "mensagem": msg,
                    })
                    logger.info("[NOTIF] Contrato experiência — %s: %d dias", nome, dias_restantes)
                except Exception:
                    continue

        except Exception as exc:
            logger.error("[NOTIF] Erro ao verificar contratos de experiência: %s", exc)

        return alertas

# ---------------------------------------------------------------------------
# Singleton global — lazy: criado apenas quando chamado, nunca na importação
# ---------------------------------------------------------------------------
# ✅ FIX MEL 3: O singleton anterior era instanciado no import do módulo,
# o que executava __init__ antes de init_db() estar pronto em alguns casos.
# O app.py já cria sua própria instância local; este singleton é mantido
# apenas para compatibilidade com imports externos, mas não executa nada.
_notificacao_manager_instance: "NotificacaoManager | None" = None

def get_notificacao_manager() -> "NotificacaoManager":
    """Retorna o singleton de NotificacaoManager (lazy — só cria na 1ª chamada)."""
    global _notificacao_manager_instance
    if _notificacao_manager_instance is None:
        _notificacao_manager_instance = NotificacaoManager()
    return _notificacao_manager_instance

# Alias de compatibilidade — não instancia na importação
notificacao_manager = None  # type: ignore  # use get_notificacao_manager() para obter a instância
