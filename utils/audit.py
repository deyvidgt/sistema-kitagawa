# -*- coding: utf-8 -*-
"""
utils/audit.py
Sistema de Auditoria — registra todas as alterações realizadas no sistema,
com suporte a diff automático, consulta filtrada e interface Streamlit.

Integração: usa a tabela `historico_alteracoes` já existente no banco.
Uso básico:
    from utils.audit import audit
    audit.registrar_edicao("funcionarios", 5, dados_antes, dados_depois)
    audit.registrar_criacao("registros", 12, dados_novos)
    audit.registrar_exclusao("feriados", 3, dados_antigos)
"""

import json
import logging
import sqlite3
import socket
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

from utils.db import get_connection

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rótulos amigáveis para tabelas e operações
# ---------------------------------------------------------------------------
_TABELAS_LABEL: Dict[str, str] = {
    "funcionarios":        "👤 Funcionários",
    "registros":           "🕐 Registros de Ponto",
    "ponto_registros":     "🕐 Ponto (OCR)",
    "feriados":            "📅 Feriados",
    "ferias":              "🏖️ Férias",
    "escala":              "📋 Escala",
    "configuracoes":       "⚙️ Configurações",
    "historico_alteracoes":"📜 Auditoria",
}

_OPERACOES_LABEL: Dict[str, str] = {
    "INSERT": "➕ Criação",
    "UPDATE": "✏️ Edição",
    "DELETE": "🗑️ Exclusão",
    "LOGIN":  "🔑 Login",
    "EXPORT": "📤 Exportação",
    "IMPORT": "📥 Importação",
}

_OPERACOES_COR: Dict[str, str] = {
    "INSERT": "🟢",
    "UPDATE": "🟡",
    "DELETE": "🔴",
    "LOGIN":  "🔵",
    "EXPORT": "🟣",
    "IMPORT": "🟠",
}


# ---------------------------------------------------------------------------
# Classe principal
# ---------------------------------------------------------------------------

class AuditLog:
    """
    Registra e consulta todas as alterações realizadas no sistema.

    A classe persiste os registros na tabela `historico_alteracoes` do banco
    SQLite já existente. O usuário ativo é obtido automaticamente via
    `st.session_state` quando disponível.
    """

    # ------------------------------------------------------------------
    # Métodos de escrita
    # ------------------------------------------------------------------

    def registrar_alteracao(
        self,
        tabela: str,
        registro_id: int,
        operacao: str,
        usuario: Optional[str] = None,
        dados_antes: Optional[Dict[str, Any]] = None,
        dados_depois: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Salva uma alteração no histórico de auditoria.

        Args:
            tabela:       Nome da tabela afetada (ex: 'funcionarios').
            registro_id:  PK do registro alterado.
            operacao:     Tipo de operação: 'INSERT', 'UPDATE', 'DELETE', etc.
            usuario:      Nome/login do usuário. Usa session_state se omitido.
            dados_antes:  Estado anterior do registro (dict). Ignorado em INSERT.
            dados_depois: Estado novo do registro (dict). Ignorado em DELETE.

        Returns:
            True se gravado com sucesso, False em caso de erro.
        """
        usuario = usuario or self._get_usuario_ativo()
        maquina = self._get_hostname()

        dados_antigos_str = self._serializar(dados_antes)
        dados_novos_str   = self._serializar(dados_depois)

        # Gera diff resumido para facilitar leitura futura
        diff = self._gerar_diff(dados_antes, dados_depois)

        try:
            with get_connection() as conn:
                # Garante que a tabela possui a coluna `maquina` (adicionada neste módulo)
                self._garantir_coluna_maquina(conn)

                conn.execute(
                    """
                    INSERT INTO historico_alteracoes
                        (tabela, registro_id, acao, usuario, dados_antigos,
                         dados_novos, timestamp, maquina)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tabela,
                        registro_id,
                        operacao.upper(),
                        f"{usuario} [{maquina}]",
                        dados_antigos_str,
                        dados_novos_str if not diff else json.dumps(
                            {"diff": diff, "dados": json.loads(dados_novos_str or "{}")},
                            ensure_ascii=False
                        ),
                        datetime.now().isoformat(timespec="seconds"),
                        maquina,
                    ),
                )

            logger.info(
                "[AUDIT] %s | tabela=%s | id=%s | op=%s | user=%s",
                datetime.now().isoformat(), tabela, registro_id, operacao, usuario
            )
            return True

        except Exception as exc:
            logger.error("[AUDIT] Falha ao registrar auditoria: %s", exc)
            return False

    # Atalhos semânticos ---------------------------------------------------

    def registrar_criacao(
        self,
        tabela: str,
        registro_id: int,
        dados_novos: Dict[str, Any],
        usuario: Optional[str] = None,
    ) -> bool:
        """Atalho para registrar criação de registro."""
        return self.registrar_alteracao(
            tabela, registro_id, "INSERT",
            usuario=usuario, dados_depois=dados_novos
        )

    def registrar_edicao(
        self,
        tabela: str,
        registro_id: int,
        dados_antes: Dict[str, Any],
        dados_depois: Dict[str, Any],
        usuario: Optional[str] = None,
    ) -> bool:
        """Atalho para registrar edição de registro. Só salva se houver mudança real."""
        if dados_antes == dados_depois:
            return True  # Nada mudou, não polui o log
        return self.registrar_alteracao(
            tabela, registro_id, "UPDATE",
            usuario=usuario, dados_antes=dados_antes, dados_depois=dados_depois
        )

    def registrar_exclusao(
        self,
        tabela: str,
        registro_id: int,
        dados_antigos: Dict[str, Any],
        usuario: Optional[str] = None,
    ) -> bool:
        """Atalho para registrar exclusão de registro."""
        return self.registrar_alteracao(
            tabela, registro_id, "DELETE",
            usuario=usuario, dados_antes=dados_antigos
        )

    def registrar_evento(
        self,
        operacao: str,
        descricao: str,
        usuario: Optional[str] = None,
    ) -> bool:
        """
        Registra evento sem tabela específica (ex: login, exportação).

        Args:
            operacao:   Tipo do evento ('LOGIN', 'EXPORT', 'IMPORT', etc.)
            descricao:  Texto livre descrevendo o evento.
        """
        return self.registrar_alteracao(
            tabela="sistema",
            registro_id=0,
            operacao=operacao,
            usuario=usuario,
            dados_depois={"descricao": descricao},
        )

    # ------------------------------------------------------------------
    # Métodos de leitura / consulta
    # ------------------------------------------------------------------

    def consultar(
        self,
        tabela: Optional[str] = None,
        operacao: Optional[str] = None,
        usuario: Optional[str] = None,
        data_inicio: Optional[str] = None,
        data_fim: Optional[str] = None,
        limite: int = 200,
    ) -> pd.DataFrame:
        """
        Retorna histórico filtrado como DataFrame.

        Args:
            tabela:       Filtra por tabela específica.
            operacao:     Filtra por tipo de operação.
            usuario:      Filtra por usuário (busca parcial).
            data_inicio:  Data mínima no formato 'YYYY-MM-DD'.
            data_fim:     Data máxima no formato 'YYYY-MM-DD'.
            limite:       Número máximo de registros.

        Returns:
            DataFrame com as colunas do histórico.
        """
        query = "SELECT * FROM historico_alteracoes WHERE 1=1"
        params: List[Any] = []

        if tabela:
            query += " AND tabela = ?"
            params.append(tabela)

        if operacao:
            query += " AND acao = ?"
            params.append(operacao.upper())

        if usuario:
            query += " AND usuario LIKE ?"
            params.append(f"%{usuario}%")

        if data_inicio:
            query += " AND timestamp >= ?"
            params.append(data_inicio)

        if data_fim:
            query += " AND timestamp <= ?"
            params.append(data_fim + "T23:59:59")

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(int(limite))

        try:
            with get_connection() as conn:
                df = pd.read_sql_query(query, conn, params=params)
            return df
        except Exception as exc:
            logger.error("[AUDIT] Falha na consulta: %s", exc)
            return pd.DataFrame()

    def consultar_registro(
        self, tabela: str, registro_id: int
    ) -> pd.DataFrame:
        """Retorna todo o histórico de um registro específico."""
        # Filtro adicional por registro_id (era ignorado antes — bug corrigido)
        query = (
            "SELECT * FROM historico_alteracoes "
            "WHERE tabela = ? AND registro_id = ? "
            "ORDER BY timestamp DESC LIMIT 500"
        )
        try:
            with get_connection() as conn:
                return pd.read_sql_query(query, conn, params=[tabela, registro_id])
        except Exception as exc:
            logger.error("[AUDIT] Falha em consultar_registro: %s", exc)
            return pd.DataFrame()

    def estatisticas(self) -> Dict[str, Any]:
        """
        Retorna estatísticas gerais de auditoria.

        Returns:
            Dict com total de eventos, operações por tipo e tabelas mais acessadas.
        """
        try:
            with get_connection() as conn:
                df = pd.read_sql_query(
                    "SELECT acao, tabela, usuario, timestamp FROM historico_alteracoes",
                    conn
                )

            if df.empty:
                return {"total": 0, "por_operacao": {}, "por_tabela": {}, "por_usuario": {}}

            return {
                "total": len(df),
                "por_operacao": df["acao"].value_counts().to_dict(),
                "por_tabela":   df["tabela"].value_counts().head(10).to_dict(),
                "por_usuario":  df["usuario"].value_counts().head(10).to_dict(),
                "ultimo_evento": df["timestamp"].max(),
            }
        except Exception as exc:
            logger.error("[AUDIT] Falha nas estatísticas: %s", exc)
            return {}

    # ------------------------------------------------------------------
    # Interface Streamlit
    # ------------------------------------------------------------------

    def renderizar_aba_auditoria(self) -> None:
        """
        Renderiza a aba completa de auditoria dentro de uma página Streamlit.
        Inclui filtros, tabela paginada e estatísticas resumidas.
        """
        st.write("### 📜 Auditoria do Sistema")
        st.markdown(
            "Visualize todas as alterações realizadas no sistema com detalhes completos."
        )
        st.divider()

        # --- Estatísticas rápidas ---
        stats = self.estatisticas()
        if stats.get("total", 0) > 0:
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total de Eventos", f"{stats['total']:,}")
            col2.metric(
                "Cria\u00e7\u00f5es",
                stats["por_operacao"].get("INSERT", 0)
            )
            col3.metric(
                "Edi\u00e7\u00f5es",
                stats["por_operacao"].get("UPDATE", 0)
            )
            col4.metric(
                "Exclus\u00f5es",
                stats["por_operacao"].get("DELETE", 0)
            )
            st.divider()

        # --- Filtros ---
        with st.expander("🔍 Filtros de Pesquisa", expanded=False):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                tabela_filtro = st.selectbox(
                    "Tabela",
                    options=["Todas"] + list(_TABELAS_LABEL.keys()),
                    format_func=lambda t: _TABELAS_LABEL.get(t, t) if t != "Todas" else "Todas",
                )
                op_filtro = st.selectbox(
                    "Opera\u00e7\u00e3o",
                    options=["Todas"] + list(_OPERACOES_LABEL.keys()),
                    format_func=lambda o: _OPERACOES_LABEL.get(o, o) if o != "Todas" else "Todas",
                )
            with col_f2:
                usuario_filtro = st.text_input(
                    "Usu\u00e1rio (busca parcial)", placeholder="Ex: admin"
                )
                col_d1, col_d2 = st.columns(2)
                data_ini = col_d1.date_input("De", value=None, key="audit_data_ini", format="DD/MM/YYYY")
                data_fim = col_d2.date_input("At\u00e9", value=None, key="audit_data_fim", format="DD/MM/YYYY")
            limite = st.slider("N\u00famero m\u00e1ximo de registros", 10, 500, 100, step=10)

        # --- Busca ---
        df = self.consultar(
            tabela    = None if tabela_filtro == "Todas" else tabela_filtro,
            operacao  = None if op_filtro == "Todas" else op_filtro,
            usuario   = usuario_filtro or None,
            data_inicio = str(data_ini) if data_ini else None,
            data_fim    = str(data_fim) if data_fim else None,
            limite    = limite,
        )

        if df.empty:
            # Sem return: o log de acessos e o log do sistema (abaixo) continuam visíveis.
            st.info("📭 Nenhum evento encontrado com os filtros selecionados.")
        else:
            self._renderizar_eventos(df)

        self._renderizar_logs()

    def _renderizar_eventos(self, df: pd.DataFrame) -> None:
        st.caption(f"Exibindo {len(df)} evento(s)")

        # --- Tabela formatada ---
        df_exibir = df.copy()

        # Coluna de ícone de operação
        df_exibir["Op."] = df_exibir["acao"].map(
            lambda op: _OPERACOES_COR.get(op, "⚪") + " " + _OPERACOES_LABEL.get(op, op)
        )

        # Tabela amigável
        df_exibir["Tabela"] = df_exibir["tabela"].map(
            lambda t: _TABELAS_LABEL.get(t, t)
        )

        # Timestamp formatado
        df_exibir["Data/Hora"] = pd.to_datetime(
            df_exibir["timestamp"], errors="coerce"
        ).dt.strftime("%d/%m/%Y %H:%M:%S")

        colunas_visiveis = ["Data/Hora", "Op.", "Tabela", "registro_id", "usuario"]
        colunas_visiveis = [c for c in colunas_visiveis if c in df_exibir.columns]

        st.dataframe(
            df_exibir[colunas_visiveis],
            width="stretch",
            hide_index=True,
            column_config={
                "registro_id": st.column_config.NumberColumn("ID Registro", width="small"),
                "usuario":     st.column_config.TextColumn("Usu\u00e1rio"),
                "Data/Hora":   st.column_config.TextColumn("Data/Hora", width="medium"),
            }
        )

        # --- Detalhes de um evento selecionado ---
        st.divider()
        st.write("#### 🔎 Detalhes do Evento")

        ids_disponiveis = df["id"].tolist()
        evento_id = st.selectbox(
            "Selecione um ID para ver os detalhes completos:",
            options=ids_disponiveis,
            format_func=lambda i: f"ID {i}"
        )

        if evento_id:
            evento = df[df["id"] == evento_id].iloc[0]
            self._renderizar_detalhes_evento(evento)

        # --- Exportar ---
        st.divider()
        csv = df.to_csv(index=False, encoding="utf-8-sig")
        st.download_button(
            label="📥 Exportar Auditoria para CSV",
            data=csv,
            file_name=f"auditoria_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
            width="stretch",
        )

    def _renderizar_logs(self) -> None:
        # ── FEATURE 9 — Log de acessos (logins/logouts) ───────────────────────
        st.divider()
        st.write("#### 🔑 Log de Acessos ao Sistema")
        st.caption("Registra cada login, logout e tentativa falha com IP, host e horário.")
        try:
            from utils.auth import obter_log_acessos
            df_log = obter_log_acessos(limit=200)
            if df_log.empty:
                st.info("Nenhum acesso registrado ainda. O log começa a partir do próximo login.")
            else:
                # Métricas
                _lc1, _lc2, _lc3 = st.columns(3)
                _lc1.metric("Total de eventos", len(df_log))
                _lc2.metric("Logins bem-sucedidos",
                            int((df_log["acao"] == "LOGIN_OK").sum()))
                _lc3.metric("Tentativas falhas",
                            int((df_log["acao"] == "LOGIN_FALHA").sum()))

                # Mapa de ícones
                df_log["Evento"] = df_log["acao"].map({
                    "LOGIN_OK":    "✅ Login",
                    "LOGIN_FALHA": "❌ Falha",
                    "LOGOUT":      "🚪 Logout",
                }).fillna(df_log["acao"])

                st.dataframe(
                    df_log[["timestamp", "Evento", "usuario", "nivel", "ip", "host", "detalhes"]]
                    .rename(columns={
                        "timestamp": "Data/Hora",
                        "usuario": "Usuário",
                        "nivel": "Nível",
                        "ip": "IP",
                        "host": "Máquina",
                        "detalhes": "Detalhes",
                    }),
                    width="stretch",
                    hide_index=True,
                )

                csv_log = df_log.to_csv(index=False, encoding="utf-8-sig")
                st.download_button(
                    "📥 Exportar Log de Acessos CSV",
                    data=csv_log,
                    file_name=f"log_acessos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                )
        except Exception as _e_log:
            st.caption(f"Log de acessos indisponível: {_e_log}")

        # ── Importações de planilhas do Abastecimento (era a tela "Log de Importações" do módulo) ──
        st.divider()
        with st.expander("📥 Importações de planilhas — Abastecimento"):
            try:
                from modulos.abastecimento.integracao import log_importacoes
                _df_imp = log_importacoes()
                if _df_imp is None:
                    st.caption("Módulo de abastecimento sem banco configurado.")
                elif _df_imp.empty:
                    st.caption("Nenhuma planilha importada ainda.")
                else:
                    _cols_imp = [c for c in ("data_import", "arquivo", "inseridos", "duplicados", "erros", "detalhes")
                                 if c in _df_imp.columns]
                    if "data_import" in _df_imp.columns:
                        _df_imp = _df_imp.assign(data_import=pd.to_datetime(_df_imp["data_import"], errors="coerce")
                                                 .dt.strftime("%d/%m/%Y %H:%M").fillna(_df_imp["data_import"]))
                    st.dataframe(_df_imp[_cols_imp].rename(columns={
                        "data_import": "Quando", "arquivo": "Arquivo", "inseridos": "Inseridos",
                        "duplicados": "Duplicados", "erros": "Erros", "detalhes": "Detalhes"}),
                        hide_index=True, width="stretch")
            except Exception as _e_imp:
                st.caption(f"Importações do abastecimento indisponíveis: {_e_imp}")

        # ── Log do Sistema (kitagawa.log) — movido de Configurações ──────────
        st.divider()
        st.write("#### 📋 Log do Sistema")
        st.caption("Últimas entradas de nível WARNING e ERROR registradas pelo sistema.")

        try:
            import os as _os
            from config import Config as _CfgAudit

            _col_n, _col_lvl, _col_btn = st.columns([1, 1, 1])
            with _col_n:
                _n_linhas = st.number_input(
                    "Linhas a exibir", min_value=10, max_value=500,
                    value=50, step=10, key="aud_log_n",
                )
            with _col_lvl:
                _filtro_nivel = st.selectbox(
                    "Nível mínimo",
                    ["WARNING + ERROR", "Apenas ERROR", "Todos (INFO+)"],
                    key="aud_log_nivel",
                )
            with _col_btn:
                st.write("")
                st.write("")
                st.button("🔄 Atualizar", key="aud_log_refresh", width="stretch")

            _log_path = _CfgAudit.paths.LOG_FILE
            if not _log_path.exists():
                _log_path = _CfgAudit.paths.ROOT_DIR / "kitagawa.log"

            if not _log_path.exists():
                st.info("ℹ️ Arquivo de log não encontrado ainda.")
            else:
                with open(_log_path, "r", encoding="utf-8", errors="replace") as _flog:
                    _todas = _flog.readlines()

                if _filtro_nivel == "Apenas ERROR":
                    _filtradas = [l for l in _todas if " ERROR " in l or " CRITICAL " in l]
                elif _filtro_nivel == "Todos (INFO+)":
                    _filtradas = _todas
                else:
                    _filtradas = [l for l in _todas if " WARNING " in l or " ERROR " in l or " CRITICAL " in l]

                _ultimas = _filtradas[-int(_n_linhas):]

                if not _ultimas:
                    st.success("✅ Nenhuma entrada encontrada para o filtro selecionado.")
                else:
                    _n_err  = sum(1 for l in _ultimas if " ERROR " in l or " CRITICAL " in l)
                    _n_warn = sum(1 for l in _ultimas if " WARNING " in l)
                    _lc1, _lc2, _lc3 = st.columns(3)
                    _lc1.metric("Erros", _n_err)
                    _lc2.metric("Avisos", _n_warn)
                    _lc3.metric("Total exibido", len(_ultimas))
                    st.code("".join(_ultimas), language="text")
                    with open(_log_path, "rb") as _flog_dl:
                        st.download_button(
                            "⬇️ Baixar log completo",
                            data=_flog_dl.read(),
                            file_name=_log_path.name,
                            mime="text/plain",
                            key="aud_log_download",
                        )
        except Exception as _e_syslog:
            st.error(f"❌ Erro ao ler o log: {_e_syslog}")

    # ------------------------------------------------------------------
    # Métodos internos / privados
    # ------------------------------------------------------------------

    @staticmethod
    def _get_usuario_ativo() -> str:
        """Obtém o usuário logado via session_state ou fallback para hostname."""
        try:
            usuario = st.session_state.get("usuario_logado") or \
                      st.session_state.get("usuario") or \
                      st.session_state.get("login") or \
                      "sistema"
            return str(usuario)
        except Exception:
            return "sistema"

    @staticmethod
    def _get_hostname() -> str:
        """Retorna o hostname da máquina que executou a ação."""
        try:
            return socket.gethostname()
        except Exception:
            return "desconhecido"

    @staticmethod
    def _serializar(dados: Optional[Dict[str, Any]]) -> Optional[str]:
        """Converte dict para JSON string segura."""
        if dados is None:
            return None
        try:
            return json.dumps(dados, ensure_ascii=False, default=str)
        except Exception:
            return str(dados)

    @staticmethod
    def _gerar_diff(
        antes: Optional[Dict[str, Any]],
        depois: Optional[Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Gera diff campo a campo entre dois estados.

        Returns:
            Dict no formato {campo: {"antes": v1, "depois": v2}} para campos alterados.
        """
        if not antes or not depois:
            return {}

        diff = {}
        todas_chaves = set(antes.keys()) | set(depois.keys())

        for chave in todas_chaves:
            v_antes  = antes.get(chave)
            v_depois = depois.get(chave)
            if v_antes != v_depois:
                diff[chave] = {"antes": v_antes, "depois": v_depois}

        return diff

    @staticmethod
    def _garantir_coluna_maquina(conn: sqlite3.Connection) -> None:
        """Adiciona coluna `maquina` à tabela caso ainda não exista.
        Executada apenas uma vez por sessão para evitar PRAGMA a cada INSERT."""
        _key = "_audit_coluna_maquina_ok"
        try:
            if st.session_state.get(_key):
                return  # Já verificado nesta sessão
        except Exception:  # st.session_state indisponível fora do contexto Streamlit
            pass  # Fora do contexto Streamlit — verifica sempre (modo script)

        try:
            cursor = conn.execute("PRAGMA table_info(historico_alteracoes)")
            colunas = [row[1] for row in cursor.fetchall()]
            if "maquina" not in colunas:
                conn.execute(
                    "ALTER TABLE historico_alteracoes ADD COLUMN maquina TEXT"
                )
            try:
                st.session_state[_key] = True
            except Exception:
                pass  # st.session_state indisponível fora do contexto Streamlit
        except Exception as _e_audit_col:
            logger.debug("audit: _garantir_coluna_maquina falhou — %s", _e_audit_col)
            pass  # Falha silenciosa — não deve interromper a operação principal

    @staticmethod
    def _renderizar_detalhes_evento(evento: pd.Series) -> None:
        """Renderiza card com todos os detalhes de um evento de auditoria."""
        col1, col2 = st.columns(2)

        with col1:
            st.markdown(f"**ID:** `{evento.get('id')}`")
            st.markdown(f"**Tabela:** {_TABELAS_LABEL.get(evento.get('tabela', ''), evento.get('tabela', ''))}")
            st.markdown(f"**Opera\u00e7\u00e3o:** {_OPERACOES_LABEL.get(evento.get('acao', ''), evento.get('acao', ''))}")

        with col2:
            st.markdown(f"**Registro ID:** `{evento.get('registro_id')}`")
            st.markdown(f"**Usu\u00e1rio:** {evento.get('usuario', '—')}")
            st.markdown(f"**Data/Hora:** {evento.get('timestamp', '—')}")

        # Dados antes
        dados_antes_raw = evento.get("dados_antigos")
        if dados_antes_raw:
            with st.expander("📄 Estado Anterior"):
                try:
                    st.json(json.loads(dados_antes_raw))
                except Exception:
                    st.code(dados_antes_raw)

        # Dados depois / diff
        dados_depois_raw = evento.get("dados_novos")
        if dados_depois_raw:
            with st.expander("📄 Estado Posterior / Diff"):
                try:
                    dados = json.loads(dados_depois_raw)
                    if "diff" in dados:
                        st.write("**Campos alterados:**")
                        for campo, valores in dados["diff"].items():
                            st.markdown(
                                f"- **{campo}**: "
                                f"`{valores.get('antes')}` → `{valores.get('depois')}`"
                            )
                    else:
                        st.json(dados)
                except Exception:
                    st.code(dados_depois_raw)


# ---------------------------------------------------------------------------
# Singleton global — importe e use direto: from utils.audit import audit
# ---------------------------------------------------------------------------
audit = AuditLog()
