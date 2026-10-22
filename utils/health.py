# -*- coding: utf-8 -*-
"""
utils/health.py — Verificação de Saúde do Sistema Kitagawa
===========================================================
Checa banco de dados, backups, WAL, espaço em disco, dependências,
latência de queries, tamanho do banco e períodos sem backup.

Novo em relação à versão anterior:
  • check_wal_size       — WAL acima de 50 MB indica checkpoint travado
  • check_db_size        — banco acima de 100 MB merece atenção
  • check_latencia       — mede o tempo de uma query simples (detecta lock/lentidão)
  • check_backup_recente — alerta se o último backup tem mais de 24 h
  • check_tabelas_vazias — tabelas críticas sem nenhum registro
  • verificar_saude_resumida — versão rápida (< 100 ms) para o sidebar
"""

from __future__ import annotations

import logging
import re
import shutil
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from config import Config


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# LIMITES
# ─────────────────────────────────────────────────────────────────────────────
_LIMITE_DB_MB        = 100     # banco acima disso → warning
_LIMITE_DB_CRITICO_MB = 500    # banco acima disso → error
_LIMITE_WAL_MB       = 50      # WAL não checkpointed → warning
_LIMITE_DISCO_WARN_GB = 2.0    # espaço livre → warning
_LIMITE_DISCO_ERR_GB  = 0.5    # espaço livre → error
_LIMITE_LATENCIA_MS   = 500    # query simples deve ser < 500 ms
_LIMITE_BACKUP_HORAS  = 24     # sem backup em 24 h → warning
_LIMITE_BACKUP_CRIT_H = 72     # sem backup em 72 h → error


def _check(nome: str, status: str, mensagem: str) -> dict[str, str]:
    return {"nome": nome, "status": status, "mensagem": mensagem}


def _pior(atual: str, candidato: str) -> str:
    ordem = {"ok": 0, "warning": 1, "error": 2}
    return candidato if ordem.get(candidato, 0) > ordem.get(atual, 0) else atual


def _nuvem() -> bool:
    """True quando o RH usa o Turso: aí o arquivo .db local não é o banco de verdade."""
    try:
        try:
            from utils import backup_turso as _bt
        except ImportError:
            import backup_turso as _bt
        return bool(_bt.turso_ativo())
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# CHECKS INDIVIDUAIS
# ─────────────────────────────────────────────────────────────────────────────

def check_banco_existe() -> dict:
    if _nuvem():
        return _check("Banco de dados", "ok", "Turso (nuvem)")
    db_path = Config.db.get_db_path()
    if not db_path.exists():
        return _check("Banco de dados", "error", "Arquivo não encontrado")
    return _check("Banco de dados", "ok", f"Encontrado em {db_path.name}")


def check_integridade() -> dict:
    try:
        from utils.db import get_connection
        with get_connection() as conn:
            resultado = conn.execute("PRAGMA integrity_check").fetchone()
        if resultado and resultado[0] == "ok":
            return _check("Integridade do banco", "ok", "Banco íntegro")
        return _check("Integridade do banco", "error",
                      f"Problema detectado: {resultado[0] if resultado else '?'}")
    except Exception as e:
        return _check("Integridade do banco", "error", str(e))


def check_tabelas() -> dict:
    # ✅ FIX: adicionadas tabelas críticas criadas após a v2.3
    # Antes o health só monitorava 7 tabelas; o banco tem 20+.
    tabelas_esperadas = [
        "funcionarios", "registros", "escala", "ferias",
        "atestados", "banco_horas", "configuracoes",
        "ocorrencias", "historico_salarial", "feriados",
        "descontos_holerite", "epis", "entrega_epi",
    ]
    try:
        from utils.db import get_connection
        with get_connection() as conn:
            tabelas = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
        faltando = [t for t in tabelas_esperadas if t not in tabelas]
        if faltando:
            return _check("Estrutura do banco", "warning",
                          f"Tabelas ausentes: {', '.join(faltando)}")
        return _check("Estrutura do banco", "ok",
                      f"{len(tabelas)} tabelas presentes")
    except Exception as e:
        return _check("Estrutura do banco", "error", str(e))


def check_latencia() -> dict:
    """Mede o tempo de uma SELECT simples — detecta lock ou I/O lento."""
    try:
        from utils.db import get_connection
        t0 = time.perf_counter()
        with get_connection() as conn:
            conn.execute("SELECT COUNT(*) FROM funcionarios").fetchone()
        ms = (time.perf_counter() - t0) * 1000
        if ms > _LIMITE_LATENCIA_MS:
            return _check("Latência do banco", "warning",
                          f"Query lenta: {ms:.0f} ms (limite {_LIMITE_LATENCIA_MS} ms)")
        return _check("Latência do banco", "ok", f"{ms:.0f} ms")
    except Exception as e:
        return _check("Latência do banco", "error", str(e))


def check_versao_schema() -> dict:
    """A versão gravada em schema_version tem de ser a do config.py — senão alguma
    migração não rodou (no Turso já aconteceu de gravar a versão sem criar nada)."""
    try:
        from utils.db import get_connection
        from utils.migrations import _versao_tuple
        with get_connection() as conn:
            versoes = [r[0] for r in conn.execute("SELECT versao FROM schema_version").fetchall()]
    except Exception as e:
        return _check("Versão do banco", "error", f"schema_version ilegível: {e}")
    esperada = Config.db.MIGRATION_VERSION
    atual = max(versoes, key=_versao_tuple) if versoes else "0.0"
    if _versao_tuple(atual) < _versao_tuple(esperada):
        return _check("Versão do banco", "warning",
                      f"Banco na versão {atual}, sistema espera {esperada} — reinicie o app para migrar")
    return _check("Versão do banco", "ok", atual)


def check_db_size() -> dict:
    """Alerta quando o banco cresce demais (necessidade de VACUUM/migração)."""
    if _nuvem():
        return _check("Tamanho do banco", "ok", "não se aplica (banco na nuvem)")
    db_path = Config.db.get_db_path()
    if not db_path.exists():
        return _check("Tamanho do banco", "ok", "—")
    mb = db_path.stat().st_size / (1024 * 1024)
    if mb >= _LIMITE_DB_CRITICO_MB:
        return _check("Tamanho do banco", "error",
                      f"{mb:.0f} MB — considere VACUUM e arquivamento")
    if mb >= _LIMITE_DB_MB:
        return _check("Tamanho do banco", "warning",
                      f"{mb:.0f} MB — crescimento acima do esperado")
    return _check("Tamanho do banco", "ok", f"{mb:.1f} MB")


def check_wal_size() -> dict:
    """WAL muito grande indica que o checkpoint automático não está funcionando."""
    if _nuvem():
        return _check("Arquivo WAL", "ok", "não se aplica (banco na nuvem)")
    db_path = Config.db.get_db_path()
    wal_path = db_path.with_suffix(".db-wal")
    if not wal_path.exists():
        return _check("Arquivo WAL", "ok", "WAL vazio ou inexistente")
    mb = wal_path.stat().st_size / (1024 * 1024)
    if mb >= _LIMITE_WAL_MB:
        return _check("Arquivo WAL", "warning",
                      f"WAL com {mb:.0f} MB — checkpoint não executou recentemente. "
                      f"Execute PRAGMA wal_checkpoint(TRUNCATE) manualmente.")
    return _check("Arquivo WAL", "ok", f"{mb:.1f} MB")


def _avaliar_idade_backup(ultimo_dt: datetime, nome: str) -> dict:
    horas_atras = (datetime.now() - ultimo_dt).total_seconds() / 3600
    if horas_atras >= _LIMITE_BACKUP_CRIT_H:
        return _check("Backup recente", "error",
                      f"Último backup há {horas_atras:.0f}h — risco alto de perda de dados")
    if horas_atras >= _LIMITE_BACKUP_HORAS:
        return _check("Backup recente", "warning",
                      f"Último backup há {horas_atras:.0f}h ({nome})")
    return _check("Backup recente", "ok",
                  f"Último backup há {horas_atras:.0f}h ({nome})")


def _check_backup_nuvem() -> dict:
    """Na nuvem os dados reais estão no Turso: vale o último backup dele
    (registrado em backup_history pelo backup automático/manual), não a pasta local."""
    try:
        from utils.db import get_connection
        with get_connection() as conn:
            row = conn.execute(
                "SELECT arquivo, criado_em FROM backup_history "
                "WHERE arquivo LIKE 'backup_turso_%' ORDER BY criado_em DESC LIMIT 1"
            ).fetchone()
    except Exception as e:
        return _check("Backup recente", "warning", f"Histórico de backups indisponível: {e}")
    if not row:
        return _check("Backup recente", "warning",
                      "Nenhum backup da nuvem registrado — veja 💾 Gerenciar Backups → ☁️ Nuvem")
    try:
        ultimo_dt = datetime.fromisoformat(str(row[1]))
    except ValueError:
        return _check("Backup recente", "warning", f"Data inválida no histórico ({row[1]})")
    return _avaliar_idade_backup(ultimo_dt, row[0])


def check_backup_recente() -> dict:
    """Verifica se existe pelo menos um backup nas últimas N horas."""
    try:
        try:
            from utils import backup_turso as _bt
        except ImportError:
            import backup_turso as _bt
        if _bt.turso_ativo():
            return _check_backup_nuvem()
    except Exception:
        pass
    backup_dir = Config.paths.BACKUP_DIR
    if not backup_dir.exists():
        return _check("Backup recente", "warning", "Pasta de backups não existe")

    backups = sorted(backup_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not backups:
        return _check("Backup recente", "warning", "Nenhum backup encontrado")

    ultimo_dt = datetime.fromtimestamp(backups[0].stat().st_mtime)
    return _avaliar_idade_backup(ultimo_dt, backups[0].name)


def check_disco() -> dict:
    stat     = shutil.disk_usage(str(Config.paths.ROOT_DIR))
    livre_gb = stat.free / (1024 ** 3)
    total_gb = stat.total / (1024 ** 3)
    pct_livre = (stat.free / stat.total) * 100
    if livre_gb < _LIMITE_DISCO_ERR_GB:
        return _check("Espaço em disco", "error",
                      f"Crítico: apenas {livre_gb:.1f} GB livres de {total_gb:.0f} GB")
    if livre_gb < _LIMITE_DISCO_WARN_GB:
        return _check("Espaço em disco", "warning",
                      f"Baixo: {livre_gb:.1f} GB livres ({pct_livre:.0f}%)")
    return _check("Espaço em disco", "ok",
                  f"{livre_gb:.1f} GB livres de {total_gb:.0f} GB ({pct_livre:.0f}%)")


def check_dependencias() -> dict:
    essenciais = ["streamlit", "pandas", "plotly", "openpyxl", "cryptography"]
    ausentes = []
    for pkg in essenciais:
        try:
            __import__(pkg)
        except ImportError:
            ausentes.append(pkg)
    if ausentes:
        return _check("Dependências", "error",
                      f"Pacotes ausentes: {', '.join(ausentes)}")
    return _check("Dependências", "ok", "Todos os pacotes essenciais instalados")


def check_tabelas_vazias() -> dict:
    """Tabelas críticas sem nenhum registro podem indicar problema de migração."""
    criticas = ["funcionarios"]   # só alerta se funcionários estiver vazio
    try:
        from utils.db import get_connection, _validar_identificador
        with get_connection() as conn:
            vazias = []
            for tabela in criticas:
                try:
                    _validar_identificador(tabela, "health/check_tabelas_vazias")
                    total = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
                    if total == 0:
                        vazias.append(tabela)
                except Exception:
                    pass
        if vazias:
            return _check("Dados iniciais", "warning",
                          f"Tabelas sem registros: {', '.join(vazias)}")
        return _check("Dados iniciais", "ok", "Tabelas com dados")
    except Exception as e:
        return _check("Dados iniciais", "error", str(e))


# ─────────────────────────────────────────────────────────────────────────────
# VERIFICAÇÃO COMPLETA
# ─────────────────────────────────────────────────────────────────────────────


def check_tabelas_legais() -> dict:
    """
    Verifica integridade do tabelas_legais.json.
    Sem esse arquivo INSS e IRRF usam fallback embutido mas tabelas
    podem estar desatualizadas — alerta o usuário.
    """
    try:
        try:
            from utils.db_config import get_json_config
        except ImportError:
            from db_config import get_json_config
        salvas = get_json_config("tabelas_legais")
    except Exception:
        salvas = None
    if isinstance(salvas, dict) and salvas:  # o que foi salvo na tela vale mais que o arquivo
        faltando = {"inss", "irrf"} - set(salvas)
        if faltando:
            return _check("Tabelas Legais", "warning",
                          f"Chaves ausentes nas tabelas salvas no banco: {faltando}.")
        return _check("Tabelas Legais", "ok",
                      f"OK (salvas no banco) — INSS: {len(salvas['inss'].get('faixas', []))} faixas | "
                      f"IRRF: {len(salvas['irrf'].get('faixas', []))} faixas.")

    try:
        from config import Config
        _path = Config.paths.ROOT_DIR / "tabelas_legais.json"
    except Exception:
        from pathlib import Path
        _path = Path(__file__).parent / "tabelas_legais.json"

    if not _path.exists():
        return _check(
            "Tabelas Legais",
            "warning",
            "tabelas_legais.json ausente — INSS/IRRF usam tabela embutida (pode estar desatualizada).",
        )

    try:
        import json
        dados = json.loads(_path.read_text(encoding="utf-8"))
        chaves = {"inss", "irrf"}
        faltando = chaves - set(dados.keys())
        if faltando:
            return _check(
                "Tabelas Legais",
                "warning",
                f"Chaves ausentes em tabelas_legais.json: {faltando}. INSS/IRRF podem usar valores antigos.",
            )
        n_inss = len(dados.get("inss", {}).get("faixas", []))
        n_irrf = len(dados.get("irrf", {}).get("faixas", []))
        return _check(
            "Tabelas Legais",
            "ok",
            f"OK — INSS: {n_inss} faixas | IRRF: {n_irrf} faixas.",
        )
    except Exception as e:
        return _check("Tabelas Legais", "error", f"Erro ao ler tabelas_legais.json: {e}")


def verificar_saude_sistema() -> dict:
    """
    Executa todos os checks e retorna um dicionário com:
      - status: "ok" | "warning" | "error"
      - checks: lista de dicts {nome, status, mensagem}
      - mensagens: lista de strings com resumo dos problemas
    """
    resultado: dict[str, Any] = {
        "status": "ok",
        "checks": [],
        "mensagens": [],
        "timestamp": datetime.now().isoformat(),
    }

    checks = [
        check_banco_existe,
        check_integridade,
        check_tabelas,
        check_versao_schema,
        check_latencia,
        check_db_size,
        check_wal_size,
        check_backup_recente,
        check_disco,
        check_dependencias,
        check_tabelas_vazias,
        check_tabelas_legais,
    ]

    for fn in checks:
        try:
            c = fn()
        except Exception as e:
            c = _check(fn.__name__, "error", f"Exceção inesperada: {e}")
            logger.exception("health.%s falhou", fn.__name__)

        resultado["checks"].append(c)
        resultado["status"] = _pior(resultado["status"], c["status"])
        if c["status"] != "ok":
            resultado["mensagens"].append(f"{c['nome']}: {c['mensagem']}")

    return resultado


def _check_modulo(pacote: str, consulta: str) -> dict:
    """Um módulo de estoque: onde ficam os dados + uma leitura de verdade no banco dele."""
    import importlib
    mod = importlib.import_module(pacote)
    info = mod.sobre()
    nome, banco = info["modulo"], info["banco"]
    if banco == "não configurado":
        return _check(nome, "warning", "Banco não configurado nos Secrets")
    try:
        getattr(mod, consulta)()
    except Exception as e:
        return _check(nome, "error", f"{banco} — sem conexão: {e}")
    if _nuvem() and "local" in banco.lower():
        return _check(nome, "warning",
                      f"{banco} — na nuvem o arquivo local volta ao original a cada reinício")
    return _check(nome, "ok", f"{banco} — conectado (v{info['versao']})")


def verificar_modulos_estoque() -> list:
    """Peças, Insumos e Abastecimento (cada um no seu banco). Acessa a rede de cada
    módulo: só no painel (botão), nunca no boot."""
    checks = []
    for pacote, consulta in (("modulos.mecanica.integracao", "resumo_alertas"),
                             ("modulos.insumos.integracao", "resumo_alertas"),
                             ("modulos.abastecimento.integracao", "log_importacoes")):
        try:
            checks.append(_check_modulo(pacote, consulta))
        except Exception as e:  # um módulo quebrado não esconde os outros
            checks.append(_check(pacote.split(".")[1], "error", f"Módulo indisponível: {e}"))
    return checks


# ─────────────────────────────────────────────────────────────────────────────
# VERSÃO RESUMIDA — para uso no sidebar (< 100 ms, sem queries pesadas)
# ─────────────────────────────────────────────────────────────────────────────

def verificar_saude_resumida() -> dict:
    """
    Checks rápidos apenas (sem integridade completa nem tabelas vazias).
    Ideal para exibir no sidebar em todo rerun sem impactar a performance.
    """
    resultado: dict[str, Any] = {
        "status": "ok",
        "checks": [],
        "timestamp": datetime.now().isoformat(),
    }

    for fn in [check_banco_existe, check_disco, check_backup_recente, check_wal_size]:
        try:
            c = fn()
        except Exception as e:
            c = _check(fn.__name__, "error", str(e))
        resultado["checks"].append(c)
        resultado["status"] = _pior(resultado["status"], c["status"])

    return resultado


_TTL_ALERTAS = 1800  # a central de Alertas regera a cada 5 min; o check-up completo não precisa tanto
_cache_alertas: dict = {"quando": 0.0, "alertas": []}


def health_para_alertas() -> list:
    """
    Converte a saúde do sistema em AlertaRH para a central de Alertas / Página Inicial
    (chamada por GeradorAlertasRH.gerar_todos_alertas, que roda em segundo plano).

    Entra: banco do RH (inexistente, corrompido, sem tabelas, migração pendente), disco,
    WAL/tamanho do banco, os bancos dos módulos de estoque e — só na nuvem — o backup
    do Turso no Drive (no computador quem avisa é GeradorAlertasRH.verificar_backup).
    O resultado fica em cache por 30 min: o check-up acessa a rede.
    """
    agora = time.monotonic()
    if _cache_alertas["quando"] and agora - _cache_alertas["quando"] < _TTL_ALERTAS:
        return list(_cache_alertas["alertas"])
    try:
        from utils.dashboard_alertas import AlertaRH
    except Exception:
        return []

    _SEV = {"error": "CRÍTICA", "warning": "ALTA"}
    _CHECKS_CRITICOS = {  # chave = "nome" devolvido pelo check
        "Banco de dados":       "Banco de dados não encontrado — sistema inoperante",
        "Integridade do banco": "Banco de dados corrompido — risco de perda de dados",
        "Estrutura do banco":   "Tabelas críticas ausentes — execute as migrações",
        "Versão do banco":      "Migração do banco pendente",
        "Espaço em disco":      "Espaço em disco crítico — backups e uploads em risco",
        "Arquivo WAL":          "Arquivo WAL do banco muito grande — otimização necessária",
        "Tamanho do banco":     "Banco de dados muito grande — considere arquivamento",
    }
    if _nuvem():  # no computador o backup é avisado por verificar_backup (pasta backups/)
        _CHECKS_CRITICOS["Backup recente"] = "Backup da nuvem atrasado — risco de perda de dados"

    checks = list(verificar_saude_sistema().get("checks", []))
    try:
        modulos = verificar_modulos_estoque()
    except Exception as e:
        logger.warning("health_para_alertas: módulos indisponíveis: %s", e)
        modulos = []
    for c in modulos:
        if c["mensagem"].startswith("Banco não configurado"):
            continue  # módulo que a empresa não usa: não é problema
        _CHECKS_CRITICOS[c["nome"]] = f"Banco do módulo {c['nome']} com problema"
        checks.append(c)

    alertas = []
    for check in checks:
        status = check.get("status", "ok")
        nome   = check.get("nome", "")
        msg    = check.get("mensagem", "")
        if status == "ok" or nome not in _CHECKS_CRITICOS:
            continue
        descricao = _CHECKS_CRITICOS[nome]
        if msg and msg != descricao:
            descricao = f"{descricao} — {msg}"
        alertas.append(AlertaRH(
            tipo="SISTEMA",
            severidade=_SEV.get(status, "MÉDIA"),
            funcionario=re.sub(r"^\W+", "", nome),  # sem o emoji dos módulos (o card agrupado usa a 1ª palavra)
            mensagem=descricao,
            acao_sugerida="Abra ❤️ Saúde do Sistema → 🔄 Verificar agora para o diagnóstico completo.",
        ))

    _cache_alertas.update(quando=agora, alertas=alertas)
    return list(alertas)


# ─────────────────────────────────────────────────────────────────────────────
# RENDERIZAÇÃO STREAMLIT — painel visual completo
# ─────────────────────────────────────────────────────────────────────────────

def renderizar_painel_saude() -> None:
    """
    Renderiza o painel completo de saúde do sistema dentro de uma aba Streamlit.
    Chame de dentro de aba_configuracoes() ou de uma aba dedicada.
    """
    try:
        import streamlit as st
    except ImportError:
        return

    st.subheader("🩺 Saúde do Sistema")
    st.caption("Verificações automáticas de banco, backups, disco, performance "
               "e conexão dos módulos de estoque (Peças, Insumos, Abastecimento).")
    try:
        try:
            from utils.diagnostico_nuvem import secao_recursos_nuvem
        except ImportError:
            from diagnostico_nuvem import secao_recursos_nuvem
        secao_recursos_nuvem()
    except Exception as e:
        logger.warning("health: diagnóstico da nuvem indisponível: %s", e)

    col_btn, col_ts = st.columns([1, 3])
    with col_btn:
        if st.button("🔄 Verificar agora", width="stretch",
                     key="health_verificar"):
            _res = verificar_saude_sistema()
            for _c in verificar_modulos_estoque():
                _res["checks"].append(_c)
                _res["status"] = _pior(_res["status"], _c["status"])
                if _c["status"] != "ok":
                    _res["mensagens"].append(f"{_c['nome']}: {_c['mensagem']}")
            st.session_state["_health_resultado"] = _res

    resultado = st.session_state.get("_health_resultado")
    if not resultado:
        st.info("Clique em **Verificar agora** para executar os checks.")
        return

    with col_ts:
        ts = resultado.get("timestamp", "")
        if ts:
            try:
                dt = datetime.fromisoformat(ts)
                st.caption(f"Última verificação: {dt.strftime('%d/%m/%Y %H:%M:%S')}")
            except Exception:
                pass

    # Badge de status geral
    status = resultado["status"]
    badge = {"ok": "✅ Sistema saudável", "warning": "⚠️ Atenção necessária",
             "error": "❌ Problemas críticos detectados"}.get(status, status)
    if status == "ok":
        st.success(badge)
    elif status == "warning":
        st.warning(badge)
    else:
        st.error(badge)

    # Cards dos checks
    icone_status = {"ok": "✅", "warning": "⚠️", "error": "❌"}
    checks = resultado.get("checks", [])

    col1, col2 = st.columns(2)
    for i, check in enumerate(checks):
        col = col1 if i % 2 == 0 else col2
        with col:
            icone = icone_status.get(check["status"], "❓")
            cor   = {"ok": "success", "warning": "warning", "error": "error"
                     }.get(check["status"], "info")
            with st.container(border=True):
                st.markdown(f"**{icone} {check['nome']}**")
                st.caption(check["mensagem"])

    # Resumo de mensagens de problema
    mensagens = resultado.get("mensagens", [])
    if mensagens:
        with st.expander(f"📋 {len(mensagens)} problema(s) detalhados"):
            for m in mensagens:
                st.markdown(f"• {m}")

    # ── Status de rede ────────────────────────────────────────────────────────
    st.divider()
    st.markdown("**🌐 Acesso à Rede**")
    try:
        import socket as _socket
        _ip = _socket.gethostbyname(_socket.gethostname())
    except Exception:
        _ip = "127.0.0.1"
    col_loc, col_net = st.columns(2)
    with col_loc:
        st.markdown("🖥️ [localhost:8501](http://localhost:8501)")
        st.caption("Acesso local")
    with col_net:
        st.markdown(f"📶 [{_ip}:8501](http://{_ip}:8501)")
        st.caption("Acesso rede local")

    # ── Latência do banco (diagnóstico de região) ──────────────────────────────
    st.divider()
    st.markdown("**⏱️ Latência do banco**")
    st.caption("Tempo real de abrir conexão + SELECT 1 (o custo que o app paga por "
               "consulta). >50 ms sugere banco em região diferente do app.")
    if st.button("📡 Medir latência", key="health_ping_db"):
        try:
            from utils.db import get_connection as _gc
        except ImportError:
            from db import get_connection as _gc
        import time as _t
        amostras = []
        try:
            for _ in range(5):
                _ini = _t.perf_counter()
                with _gc() as _c:
                    _c.execute("SELECT 1").fetchone()
                amostras.append((_t.perf_counter() - _ini) * 1000)
        except Exception as _e_ping:
            st.error(f"Falha ao medir: {_e_ping}")
        if amostras:
            amostras.sort()
            st.session_state["_health_db_ping"] = {
                "mediana": amostras[len(amostras) // 2],
                "min": amostras[0], "max": amostras[-1],
            }
    _ping = st.session_state.get("_health_db_ping")
    if _ping:
        c1, c2, c3 = st.columns(3)
        c1.metric("Mediana", f"{num_br(_ping['mediana'], '.0f')} ms")
        c2.metric("Mínimo",  f"{num_br(_ping['min'], '.0f')} ms")
        c3.metric("Máximo",  f"{num_br(_ping['max'], '.0f')} ms")
