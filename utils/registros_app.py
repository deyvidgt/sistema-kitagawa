# -*- coding: utf-8 -*-
"""
utils/registros_app.py — Leituras de ponto + horímetro recebidas do app móvel.
Fonte dupla: SQLite (via API) + Google Sheets (CSV público).
"""
from __future__ import annotations

import logging
import os
from datetime import date, timedelta

try:
    from utils.db import get_connection
    from utils.db_registros import inserir_registro as _inserir_registro
except ImportError:
    from db import get_connection
    try:
        from db_registros import inserir_registro as _inserir_registro
    except ImportError:
        _inserir_registro = None


def _invalidar_cache_registros() -> None:
    try:
        from utils.cache import invalidar
        invalidar("registros")
    except Exception:
        pass

logger = logging.getLogger(__name__)

_SHEETS_CSV_URL_KEY = "registros_app_sheets_url"
_SHEETS_GAS_URL_KEY = "registros_app_gas_url"
_CSV_URL_PADRAO = (
    "https://docs.google.com/spreadsheets/d/e/"
    "2PACX-1vTf1yxAlRvetPgRyg0aN0RyLygpG2xwo67s0QaMSrZtGFZobHMD338_2ukne2WSFYp1lwj53Z3USzit"
    "/pub?gid=1199963350&single=true&output=csv"
)
_GAS_URL_PADRAO = (
    "https://script.google.com/macros/s/"
    "AKfycbzfFZG4A_evieM3iKVkaJJcUdqjFDjYIvc72MKLIdCPNiw5ecmBwTBfOweA6vOXTcCl/exec"
)


def _ler_config(chave: str, padrao: str = "") -> str:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT valor FROM configuracoes WHERE chave=?", (chave,)
            ).fetchone()
        return row[0] if row and row[0] else padrao
    except Exception:
        return padrao


def _salvar_config(chave: str, valor: str) -> None:
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO configuracoes(chave,valor) VALUES(?,?) "
                "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor, updated_at=datetime('now','localtime')",
                (chave, valor),
            )
    except Exception as e:
        logger.warning("_salvar_config %s: %s", chave, e)

# Colunas esperadas do GAS (ordem padrão do payload do app)
_COLS_SHEETS = ["id", "nome", "tipo", "timestamp", "propriedade", "servico",
                "maquina", "frente", "horimetro"]


# ─────────────────────────────────────────────────────────────────────────────
# DB LOCAL
# ─────────────────────────────────────────────────────────────────────────────

def _garantir_tabela() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS registros_app (
                id          TEXT PRIMARY KEY,
                nome        TEXT NOT NULL,
                tipo        TEXT NOT NULL,
                timestamp   TEXT NOT NULL,
                propriedade TEXT DEFAULT '',
                servico     TEXT DEFAULT '',
                maquina     TEXT DEFAULT '',
                frente      TEXT DEFAULT '',
                horimetro   TEXT DEFAULT '',
                origem      TEXT DEFAULT 'app',
                recebido_em TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_nome      ON registros_app(nome)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_timestamp ON registros_app(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_regapp_maquina   ON registros_app(maquina)")


def listar_registros(data_ini: str, data_fim: str, maquina: str = "", nome: str = "") -> list[dict]:
    _garantir_tabela()
    filtros = ["date(timestamp) BETWEEN ? AND ?"]
    params: list = [data_ini, data_fim]
    if maquina:
        filtros.append("maquina = ?"); params.append(maquina)
    if nome:
        filtros.append("nome = ?"); params.append(nome)
    where = " AND ".join(filtros)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT id, nome, tipo, timestamp, propriedade, servico,
                   maquina, frente, horimetro, recebido_em
            FROM registros_app WHERE {where}
            ORDER BY timestamp DESC
            """,
            params,
        ).fetchall()
    cols = ["id", "nome", "tipo", "timestamp", "propriedade", "servico",
            "maquina", "frente", "horimetro", "recebido_em"]
    return [dict(zip(cols, r)) for r in rows]


def listar_maquinas() -> list[str]:
    _garantir_tabela()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT maquina FROM registros_app WHERE maquina != '' ORDER BY maquina"
        ).fetchall()
    return [r[0] for r in rows]


def ultimas_leituras_horimetro() -> list[dict]:
    _garantir_tabela()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT maquina,
                   MAX(CASE WHEN tipo LIKE '%ntrada%'
                                THEN horimetro END) as hor_entrada,
                   MAX(CASE WHEN (tipo LIKE '%Sa%da%' OR tipo LIKE '%sa%da%')
                             AND tipo NOT LIKE '%lmo%'
                             AND tipo NOT LIKE '%olta%'
                                THEN horimetro END) as hor_saida,
                   MAX(timestamp) as ultima_leitura,
                   GROUP_CONCAT(DISTINCT nome) as operadores
            FROM registros_app
            WHERE maquina != '' AND maquina != 'N/A'
              AND horimetro != '' AND horimetro != 'N/A'
            GROUP BY maquina
            ORDER BY ultima_leitura DESC
            """
        ).fetchall()
    cols = ["maquina", "hor_entrada", "hor_saida", "ultima_leitura", "operadores"]
    return [dict(zip(cols, r)) for r in rows]


# ─────────────────────────────────────────────────────────────────────────────
# GOOGLE SHEETS — leitura
# ─────────────────────────────────────────────────────────────────────────────

def buscar_do_sheets(csv_url: str) -> "pd.DataFrame":  # noqa: F821 — pandas importado dentro
    import pandas as pd
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return pd.DataFrame()  # modo demonstração: nunca lê a planilha real (traria nomes de funcionários reais)
    try:
        df = pd.read_csv(csv_url, dtype=str).fillna("")
        # Normaliza nomes de colunas (lowercase, sem espaços)
        df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
        return df
    except Exception as e:
        logger.warning("Erro ao ler planilha: %s", e)
        return pd.DataFrame()


def importar_do_sheets(csv_url: str) -> tuple[int, int]:
    """Lê a planilha e salva registros novos no SQLite. Retorna (inseridos, duplicatas)."""
    df = buscar_do_sheets(csv_url)
    if df.empty:
        return 0, 0

    _garantir_tabela()
    # Monta as tuplas válidas (id não-vazio) de uma vez
    linhas = []
    for _, row in df.iterrows():
        uid = str(row.get("id", "")).strip()
        if not uid:
            continue
        linhas.append((
            uid,
            str(row.get("nome", "")).strip(),
            str(row.get("tipo", "")).strip(),
            str(row.get("timestamp", "")).strip(),
            str(row.get("propriedade", "")).strip(),
            str(row.get("servico", "")).strip(),
            str(row.get("maquina", "")).strip(),
            str(row.get("frente", "")).strip(),
            str(row.get("horimetro", "")).strip(),
        ))

    # Grava em lotes com INSERT multi-linha, cada lote na sua própria conexão
    # (stream Turso novo). O stream HTTP cai em operações longas; assim uma
    # queda custa no máximo 1 lote — que volta no próximo ciclo, pois
    # INSERT OR IGNORE é idempotente. Ver CLAUDE.md (Turso).
    inseridos = 0
    LOTE = 100  # 100 x 9 params < 999 (limite de variáveis do SQLite)
    for i in range(0, len(linhas), LOTE):
        lote = linhas[i:i + LOTE]
        valores = ",".join(["(?,?,?,?,?,?,?,?,?,'sheets')"] * len(lote))
        params = [v for linha in lote for v in linha]
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO registros_app "
                    "(id, nome, tipo, timestamp, propriedade, servico, "
                    "maquina, frente, horimetro, origem) VALUES " + valores,
                    params,
                )
                inseridos += conn.execute("SELECT changes()").fetchone()[0]
        except Exception as e:
            logger.warning("Erro ao importar lote %d-%d: %s", i, i + len(lote), e)
    duplicatas = len(linhas) - inseridos
    return inseridos, duplicatas


# ─────────────────────────────────────────────────────────────────────────────
# GOOGLE SHEETS — escrita via GAS
# ─────────────────────────────────────────────────────────────────────────────

def exportar_para_sheets(gas_url: str, registros: list[dict]) -> tuple[int, int]:
    """Envia registros para o Google Apps Script (POST). Retorna (ok, erros)."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return 0, 0  # modo demonstração: nunca escreve na planilha real
    import urllib.request, json as _json
    ok = erros = 0
    for reg in registros:
        payload = _json.dumps(reg).encode("utf-8")
        req = urllib.request.Request(
            gas_url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            ok += 1
        except Exception as e:
            logger.warning("Erro ao exportar registro %s: %s", reg.get("id"), e)
            erros += 1
    return ok, erros


# ─────────────────────────────────────────────────────────────────────────────
# SINCRONIZAÇÃO COM PONTO OFICIAL
# ─────────────────────────────────────────────────────────────────────────────

_TIPO_PARA_CAMPO = {
    "Entrada":       "entrada",
    "Saída Almoço":  "almoco_ida",
    "Volta Almoço":  "almoco_retorno",
    "Saída":         "saida",
}
_TIPOS_OBSERVACAO = {"Folga", "Falta", "Atestado", "Dispensa"}


_LOTE_PONTO = 20  # dias gravados por conexão na sincronização do ponto oficial

_CAMPOS_COMPARAVEIS = (
    "entrada", "saida", "almoco_ida", "almoco_retorno", "observacao",
    "normal", "extra_50", "extra_100", "adicional_noturno", "total_horas",
)


def _igual(a, b) -> bool:
    """Compara valor novo x gravado tolerando None/'' e float vs texto."""
    if a in (None, "") and b in (None, ""):
        return True
    try:
        return round(float(a), 4) == round(float(b), 4)
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def _parse_data_admissao(valor):
    """Data de admissão do cadastro → date (ou None).

    Aceita AAAA-MM-DD, AAAA/MM/DD e DD/MM/AAAA — há cadastros gravados com
    barra, e com fromisoformat puro as horas desses funcionários nunca eram
    calculadas na sincronização do app de ponto.
    """
    from datetime import date as _date, datetime as _dt
    if not valor:
        return None
    s = str(valor).strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return _dt.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"data de admissão em formato desconhecido: {valor!r}")


def sincronizar_para_ponto_oficial(
    data_ini: str, data_fim: str, somente_alterados: bool = False
) -> tuple[int, int]:
    """Agrega registros do app em linhas diárias e insere/atualiza tabela oficial.

    `somente_alterados=True` (usado pelo auto-sync de hora em hora) pula os dias
    cujo registro oficial já tem exatamente esses valores — antes os 90 dias eram
    regravados a cada hora (~2 comandos por dia, cada um uma ida ao Turso).

    Retorna (inseridos, erros).
    """
    from datetime import datetime
    from collections import defaultdict

    if _inserir_registro is None:
        logger.error("inserir_registro indisponível")
        return 0, 0

    registros = listar_registros(data_ini, data_fim)
    if not registros:
        return 0, 0

    grupos: dict[tuple, dict] = defaultdict(dict)

    for r in registros:
        nome = r.get("nome", "").strip()
        ts   = r.get("timestamp", "")
        tipo = r.get("tipo", "").strip()
        if not nome or not ts:
            continue
        try:
            ts_clean = ts[:19].replace("T", " ")
            dt = datetime.strptime(ts_clean, "%Y-%m-%d %H:%M:%S")
        except Exception:
            continue

        key      = (nome, dt.strftime("%Y-%m-%d"))
        hora_str = dt.strftime("%H:%M")

        col = _TIPO_PARA_CAMPO.get(tipo)
        if col:
            grupos[key][col] = hora_str
        elif tipo in _TIPOS_OBSERVACAO:
            obs = grupos[key].get("observacao", "")
            grupos[key]["observacao"] = (obs + " " + tipo).strip() if obs else tipo

    # Carrega escala dos funcionários uma vez
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome, tipo_escala, data_admissao FROM funcionarios"
            ).fetchall()
        escala_map = {r[0]: (r[1] or "5x2", r[2]) for r in rows}
    except Exception:
        escala_map = {}

    try:
        from utils.calculos import calcular_detalhes_kitagawa
    except ImportError:
        try:
            from calculos import calcular_detalhes_kitagawa
        except ImportError:
            calcular_detalhes_kitagawa = None

    existentes: dict = {}
    if somente_alterados:
        try:
            with get_connection() as conn:
                cur = conn.execute(
                    "SELECT nome, data, " + ", ".join(_CAMPOS_COMPARAVEIS)
                    + " FROM registros WHERE data BETWEEN ? AND ?",
                    (data_ini, data_fim),
                )
                existentes = {(r[0], r[1]): dict(zip(_CAMPOS_COMPARAVEIS, r[2:]))
                              for r in cur.fetchall()}
        except Exception as e:
            logger.warning("sincronizar_ponto: leitura dos existentes falhou: %s", e)
            existentes = {}

    # 1) Calcula tudo sem tocar no banco
    a_gravar: list[dict] = []
    for (nome, data_str), campos in grupos.items():
        dados = {"nome": nome, "data": data_str}
        dados.update(campos)

        # Calcula horas se entrada e saída presentes
        if calcular_detalhes_kitagawa and campos.get("entrada") and campos.get("saida"):
            try:
                from datetime import date as _date, time as _time
                def _parse_time(s):
                    h, m = map(int, s.split(":"))
                    return _time(h, m)
                dt = _date.fromisoformat(data_str)
                tipo_esc, admissao = escala_map.get(nome, ("5x2", None))
                dt_adm = _parse_data_admissao(admissao)
                res = calcular_detalhes_kitagawa(
                    data=dt,
                    h_ent=_parse_time(campos["entrada"]),
                    h_sai=_parse_time(campos["saida"]),
                    h_alm_sai=_parse_time(campos["almoco_ida"])     if campos.get("almoco_ida")     else None,
                    h_alm_ret=_parse_time(campos["almoco_retorno"]) if campos.get("almoco_retorno") else None,
                    tipo_escala=tipo_esc,
                    data_inicio_escala=dt_adm,
                )
                dados["normal"]           = res.get("h_normal", 0)
                dados["extra_50"]         = res.get("h_extra_50", 0)
                dados["extra_100"]        = res.get("h_extra_100", 0)
                dados["adicional_noturno"]= res.get("adicional_noturno", 0)
                dados["total_horas"]      = res.get("total_liquido", 0)
            except Exception as e:
                logger.warning("calcular_horas %s %s: %s", nome, data_str, e)

        atual = existentes.get((nome, data_str))
        if atual is not None and all(
            _igual(v, atual.get(k)) for k, v in dados.items() if k in _CAMPOS_COMPARAVEIS
        ):
            continue  # já gravado com os mesmos valores
        a_gravar.append(dados)

    # 2) Grava em lotes curtos, cada um numa conexão nova. Uma transação única
    # para os 90 dias ficava aberta tempo demais e o Turso a derrubava ("stream
    # idle for too long" → "stream not found"), perdendo todas as gravações.
    # Se qualquer linha do lote falha, o Turso já desfez o lote inteiro —
    # refaz o lote todo 1× numa conexão nova (o upsert é idempotente).
    inseridos = erros = 0
    for i in range(0, len(a_gravar), _LOTE_PONTO):
        lote = a_gravar[i:i + _LOTE_PONTO]
        for tentativa in (1, 2):
            oks = []
            try:
                with get_connection() as conn:
                    for dados in lote:
                        try:
                            oks.append(bool(_inserir_registro(conn, dados)))
                        except Exception as e:
                            logger.warning("sincronizar_ponto %s %s: %s",
                                           dados["nome"], dados["data"], e)
                            oks.append(False)
            except Exception as e:  # commit do lote falhou
                logger.warning("sincronizar_ponto: lote %d falhou (tentativa %d): %s",
                               i // _LOTE_PONTO, tentativa, e)
                oks = [False] * len(lote)
            if all(oks):
                break
        inseridos += sum(oks)
        erros += len(oks) - sum(oks)

    return inseridos, erros


# ─────────────────────────────────────────────────────────────────────────────
# AUTO-SYNC (chamado pelo app.py a cada página)
# ─────────────────────────────────────────────────────────────────────────────

def _push_funcionarios_para_gas() -> None:
    """Envia lista de funcionários ativos para a aba Funcionarios do Sheets via GAS."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return  # modo demonstração: nunca envia nomes de exemplo para a planilha real
    # Só o banco oficial (Turso) define a lista do app de ponto. Cópias locais
    # (desktop, testes, bancos antigos) enviariam uma lista desatualizada para a
    # planilha de produção — o endereço do GAS é fixo no código.
    try:
        from utils.backup_turso import turso_ativo
    except ImportError:
        from backup_turso import turso_ativo
    if not turso_ativo():
        logger.info("_push_funcionarios_para_gas: banco local — lista não enviada à planilha")
        return
    gas_url = _ler_config(_SHEETS_GAS_URL_KEY, _GAS_URL_PADRAO)
    if not gas_url:
        return
    import urllib.request, json as _json
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()
        nomes = [r[0] for r in rows if r[0]]
        if not nomes:
            return
        payload = _json.dumps({"acao": "sincronizar_funcionarios", "funcionarios": nomes}).encode("utf-8")
        req = urllib.request.Request(
            gas_url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=15)
        logger.info("_push_funcionarios_para_gas: %d funcionários enviados", len(nomes))
    except Exception as e:
        logger.warning("_push_funcionarios_para_gas: %s", e)


def auto_sincronizar_sheets() -> None:
    """Importa planilha, sincroniza ponto oficial e banco de horas. TTL 1h via cache do chamador."""
    if os.environ.get("KITAGAWA_DEMO") == "1":
        return  # modo demonstração: não lê nem escreve na planilha real do app de ponto
    csv_url = _ler_config(_SHEETS_CSV_URL_KEY, _CSV_URL_PADRAO)
    if not csv_url:
        return
    from datetime import datetime, date, timedelta
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    try:
        # 1. Push funcionários ativos → Sheets (para o app sempre ter lista atualizada)
        _push_funcionarios_para_gas()

        # 2. Importa batidas da planilha → registros_app
        ins, _ = importar_do_sheets(csv_url)

        # 3. Agrega batidas → registros oficial (horas calculadas)
        sincronizar_para_ponto_oficial(
            str(date.today() - timedelta(days=90)), str(date.today()),
            somente_alterados=True,
        )

        # 4. Lança horas extras no banco de horas do mês atual e anterior
        try:
            from utils.banco_horas import importar_extras_todos_funcionarios
        except ImportError:
            try:
                from banco_horas import importar_extras_todos_funcionarios
            except ImportError:
                importar_extras_todos_funcionarios = None
        if importar_extras_todos_funcionarios:
            hoje = date.today()
            importar_extras_todos_funcionarios(hoje.month, hoje.year)
            if hoje.month > 1:
                importar_extras_todos_funcionarios(hoje.month - 1, hoje.year)
            else:
                importar_extras_todos_funcionarios(12, hoje.year - 1)

        if ins > 0:
            logger.info("auto_sincronizar_sheets: %d novos registros sincronizados", ins)
            _invalidar_cache_registros()
    except Exception as e:
        logger.warning("auto_sincronizar_sheets: %s", e)
    finally:
        _salvar_config("ultima_sync_ponto", agora)


# ─────────────────────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────────────────────

def aba_registros_app() -> None:
    try:
        import streamlit as st
        import pandas as pd
    except ImportError:
        return

    st.subheader("📱 Ponto + Horímetro — App Móvel")

    tab_reg, tab_hor, tab_sheets = st.tabs(["📋 Registros", "⏱️ Horímetro por Máquina", "📊 Google Sheets"])

    # ── Registros locais ──────────────────────────────────────────────────────
    with tab_reg:
        c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
        with c1:
            d_ini = st.date_input("De", value=date.today() - timedelta(days=7), key="rap_ini", format="DD/MM/YYYY")
        with c2:
            d_fim = st.date_input("Até", value=date.today(), key="rap_fim", format="DD/MM/YYYY")
        with c3:
            maquinas = [""] + listar_maquinas()
            filtro_maq = st.selectbox("Máquina", maquinas, key="rap_maq",
                                      format_func=lambda x: "Todas" if x == "" else x)
        with c4:
            filtro_nome = st.text_input("Funcionário", key="rap_nome", placeholder="Buscar...")

        registros = listar_registros(str(d_ini), str(d_fim), filtro_maq, filtro_nome.strip())

        col_sync, _ = st.columns([1, 3])
        with col_sync:
            if st.button("🔄 Sincronizar com Ponto Oficial", key="rap_sync",
                         type="primary", width="stretch"):
                with st.spinner("Sincronizando..."):
                    ins, errs = sincronizar_para_ponto_oficial(str(d_ini), str(d_fim))
                if ins == 0 and errs == 0:
                    st.info("Nenhum registro no período para sincronizar.")
                elif errs == 0:
                    _invalidar_cache_registros()
                    st.success(f"✅ {ins} dia(s) sincronizado(s) com o ponto oficial.")
                else:
                    _invalidar_cache_registros()
                    st.warning(f"⚠️ {ins} sincronizados, {errs} erros.")

        if not registros:
            st.info("Nenhum registro no período. Use a aba **Google Sheets** para importar da planilha.")
        else:
            df = pd.DataFrame(registros)
            df["Data"] = pd.to_datetime(df["timestamp"], errors="coerce").dt.strftime("%d/%m/%Y")
            df["Hora"] = pd.to_datetime(df["timestamp"], errors="coerce").dt.strftime("%H:%M")
            st.caption(f"{len(df)} registros")
            st.dataframe(
                df[["Data", "Hora", "nome", "tipo", "maquina", "frente", "horimetro", "propriedade", "servico"]].rename(columns={
                    "nome": "Funcionário", "tipo": "Tipo", "maquina": "Máquina",
                    "frente": "Frente", "horimetro": "Horímetro",
                    "propriedade": "Propriedade", "servico": "Serviço",
                }),
                width="stretch", hide_index=True,
            )
            try:
                import io
                buf = io.BytesIO()
                df.to_excel(buf, index=False)
                st.download_button("⬇️ Excel", buf.getvalue(),
                                   f"registros_app_{d_ini}_{d_fim}.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            except Exception:
                pass

    # ── Horímetro ─────────────────────────────────────────────────────────────
    with tab_hor:
        st.caption("Última leitura de horímetro por máquina (Entrada e Saída).")
        leituras = ultimas_leituras_horimetro()
        if not leituras:
            st.info("Nenhuma leitura ainda. Importe da planilha ou registre pelo app.")
        else:
            df_h = pd.DataFrame(leituras)
            df_h["Última leitura"] = pd.to_datetime(df_h["ultima_leitura"], errors="coerce").dt.strftime("%d/%m/%Y %H:%M")
            df_h["Horas trabalhadas"] = df_h.apply(
                lambda r: _calc_horas(r["hor_entrada"], r["hor_saida"]), axis=1
            )
            # Formata lista de operadores: "João, Maria" → mais legível
            df_h["Operadores"] = df_h["operadores"].apply(
                lambda v: ", ".join(sorted(set(str(v).split(",")))) if v else "—"
            )
            st.dataframe(
                df_h[["maquina", "hor_entrada", "hor_saida", "Horas trabalhadas", "Última leitura", "Operadores"]].rename(columns={
                    "maquina": "Máquina", "hor_entrada": "Horímetro Entrada",
                    "hor_saida": "Horímetro Saída",
                }),
                width="stretch", hide_index=True,
            )

    # ── Google Sheets ─────────────────────────────────────────────────────────
    with tab_sheets:
        # URLs fixas — persiste no banco na primeira carga
        csv_url = _ler_config(_SHEETS_CSV_URL_KEY, _CSV_URL_PADRAO)
        gas_url = _ler_config(_SHEETS_GAS_URL_KEY, _GAS_URL_PADRAO)
        if not _ler_config(_SHEETS_CSV_URL_KEY):
            _salvar_config(_SHEETS_CSV_URL_KEY, _CSV_URL_PADRAO)
        if not _ler_config(_SHEETS_GAS_URL_KEY):
            _salvar_config(_SHEETS_GAS_URL_KEY, _GAS_URL_PADRAO)

        # Auto-importa ao abrir a aba
        if "rap_auto_importado" not in st.session_state:
            st.session_state["rap_auto_importado"] = True
            with st.spinner("Importando registros da planilha..."):
                ins, dup = importar_do_sheets(csv_url)
            if ins > 0:
                sincronizar_para_ponto_oficial(
                    str(date.today() - timedelta(days=90)), str(date.today())
                )
                _invalidar_cache_registros()
                st.success(f"✅ {ins} novos registros importados automaticamente.")
                st.rerun()

        st.caption(f"📊 Planilha: Ponto Kitagawa · sync automático a cada 1h")

        col_v, col_i = st.columns([1, 1])
        with col_v:
            if st.button("👁️ Visualizar planilha", key="rap_visualizar"):
                with st.spinner("Buscando..."):
                    df_s = buscar_do_sheets(csv_url)
                if df_s.empty:
                    st.warning("Planilha vazia ou inacessível.")
                else:
                    st.caption(f"{len(df_s)} linhas na planilha")
                    st.dataframe(df_s, width="stretch", hide_index=True)

        with col_i:
            if st.button("⬇️ Importar agora", key="rap_importar", type="primary"):
                with st.spinner("Importando..."):
                    ins, dup = importar_do_sheets(csv_url)
                if ins == 0 and dup == 0:
                    st.warning("Planilha vazia ou sem registros válidos.")
                else:
                    st.success(f"✅ {ins} importados, {dup} já existiam.")
                    if ins > 0:
                        s_ins, _ = sincronizar_para_ponto_oficial(
                            str(date.today() - timedelta(days=90)), str(date.today())
                        )
                        if s_ins:
                            _invalidar_cache_registros()
                            st.info(f"🔄 {s_ins} dia(s) sincronizados com o ponto oficial.")
                    st.rerun()


def _calc_horas(entrada: str, saida: str) -> str:
    try:
        h_in = float(str(entrada).replace(",", "."))
        h_out = float(str(saida).replace(",", "."))
        diff = h_out - h_in
        return f"{diff:.1f}h" if diff >= 0 else "—"
    except Exception:
        return "—"
