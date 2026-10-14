# -*- coding: utf-8 -*-
"""
utils/backup_scheduler.py
==========================
Backup automático diário — Sistema Kitagawa.

Executa backup às 02:00 (horário local) usando uma thread daemon.
st.cache_resource garante que a thread é criada uma única vez por
processo Streamlit, mesmo que o módulo seja importado múltiplas vezes.

Uso (em app.py, antes de st.set_page_config):
    try:
        from utils.backup_scheduler import iniciar_scheduler_backup
        iniciar_scheduler_backup()
    except Exception:
        pass
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

import streamlit as st

logger = logging.getLogger(__name__)


def _segundos_ate_prox_02h() -> float:
    """Calcula segundos até a próxima execução às 02:00."""
    agora = datetime.now()
    alvo  = agora.replace(hour=2, minute=0, second=0, microsecond=0)
    if alvo <= agora:
        alvo += timedelta(days=1)
    return max((alvo - agora).total_seconds(), 60)


@st.cache_resource(show_spinner=False)
def iniciar_scheduler_backup() -> threading.Thread:
    """
    Inicia backup automático diário às 02:00.

    Executado 1× por processo Streamlit (garantido por cache_resource).
    Thread daemon — encerrada automaticamente quando o servidor para.
    """
    def _loop_turso(bt) -> None:
        # Na nuvem o app hiberna sem visitas, então um horário fixo (02:00) não
        # dispararia. Checa de hora em hora — e logo ao acordar — se o backup
        # de hoje já está no Drive; se não, faz.
        # A leitura do banco inteiro roda num processo separado: o libsql segura
        # o GIL em cada consulta e congelaria o app durante o backup. Aqui só
        # consulta o Drive (HTTP comum, não trava) para saber se precisa.
        try:
            from utils.processo_isolado import rodar_isolado
        except ImportError:
            from processo_isolado import rodar_isolado
        time.sleep(600)  # deixa o boot (migrações, 1º sync) terminar antes
        while True:
            try:
                if bt.drive_disponivel() and not bt.backup_do_dia_feito():
                    rodar_isolado("utils.backup_turso", "executar_backup_automatico")
            except Exception as e:
                logger.error("backup_scheduler: falha no backup Turso: %s", e)
            try:  # bancos dos módulos de estoque — no próprio processo (credenciais no st.secrets)
                try:
                    from utils.backup_modulos import executar_backup_automatico as _bkp_modulos
                except ImportError:
                    from backup_modulos import executar_backup_automatico as _bkp_modulos
                _bkp_modulos()
            except Exception as e:
                logger.error("backup_scheduler: falha no backup dos módulos: %s", e)
            time.sleep(3600)

    def _loop() -> None:
        try:
            try:
                from utils import backup_turso as _bt
            except ImportError:
                import backup_turso as _bt
            if _bt.turso_ativo():
                _loop_turso(_bt)
                return
        except Exception as e:
            logger.error("backup_scheduler: backup Turso indisponível: %s", e)

        espera = _segundos_ate_prox_02h()
        logger.info(
            "backup_scheduler: próximo backup em %.0f min (às 02:00).",
            espera / 60,
        )
        time.sleep(espera)
        while True:
            try:
                try:
                    from utils.backup import BackupManager
                except ImportError:
                    from backup import BackupManager
                BackupManager().realizar_backup("auto_diario")
                logger.info("backup_scheduler: backup diário concluído — %s.",
                            datetime.now().strftime("%d/%m/%Y %H:%M"))
            except Exception as e:
                logger.error("backup_scheduler: falha no backup diário: %s", e)
            time.sleep(86400)  # aguarda 24h para o próximo

    t = threading.Thread(target=_loop, daemon=True, name="kitagawa-backup-auto")
    t.start()
    logger.info("backup_scheduler: thread de backup diário iniciada.")
    return t
