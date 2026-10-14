# -*- coding: utf-8 -*-
"""
utils/backup_modulos.py — backup diário dos bancos dos módulos de estoque no Google Drive
=========================================================================================
Peças, Insumos e Abastecimento têm bancos próprios (fora do backup do RH). Uma vez por dia,
junto com o backup do Turso do RH (utils/backup_scheduler.py), cada módulo gera o mesmo
arquivo do botão de backup dele e o envia para backups_modulos/ no Drive, mantendo os
MANTER_POR_MODULO mais recentes de cada um.

Roda no próprio processo (não em processo isolado): as credenciais dos módulos só existem
no st.secrets do app — num processo filho a Mecânica cairia no arquivo local sem avisar.
"""
from __future__ import annotations

import importlib
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

PASTA_DRIVE = "backups_modulos"
MANTER_POR_MODULO = 14
MODULOS = (("mecanica", "modulos.mecanica.integracao"),
           ("insumos", "modulos.insumos.integracao"),
           ("abastecimento", "modulos.abastecimento.integracao"))


def _bt():
    try:
        from utils import backup_turso
    except ImportError:
        import backup_turso
    return backup_turso


def _do_modulo(itens: list, nome: str) -> list:
    """Backups do módulo no Drive, mais recente primeiro."""
    return sorted((b for b in itens if b["nome"].startswith(f"{nome}_")), key=lambda b: b["nome"], reverse=True)


def executar_backup_automatico() -> dict:
    """{modulo: status} — 'ok' | 'ja_feito' | 'sem_banco' | 'local_na_nuvem' | 'falha'.
    {"*": "sem_drive"} sem Google Drive."""
    bt = _bt()
    if not bt.drive_disponivel():
        return {"*": "sem_drive"}
    sd = bt._storage()
    nuvem = bt.turso_ativo()
    hoje = datetime.now().strftime("%Y%m%d")
    existentes = sd.listar(PASTA_DRIVE)
    status = {}
    for nome, pacote in MODULOS:
        if any(b["nome"].startswith(f"{nome}_{hoje}_") for b in existentes):
            status[nome] = "ja_feito"
            continue
        try:
            mod = importlib.import_module(pacote)
            banco = str(mod.sobre().get("banco", ""))
            if banco == "não configurado":
                status[nome] = "sem_banco"
                continue
            if nuvem and "local" in banco.lower():  # arquivo efêmero do servidor: não é o dado de verdade
                status[nome] = "local_na_nuvem"
                continue
            dados = mod.gerar_backup()
            if not dados:
                status[nome] = "sem_banco"
                continue
            arquivo = f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.zip"
            if not sd.salvar(f"{PASTA_DRIVE}/{arquivo}", dados):
                status[nome] = "falha"
                continue
            for antigo in _do_modulo(sd.listar(PASTA_DRIVE), nome)[MANTER_POR_MODULO:]:
                sd.remover(antigo["caminho_logico"])
            bt._registrar_historico(arquivo, f"modulo_{nome}", len(dados))
            status[nome] = "ok"
        except Exception as e:  # um módulo com problema não impede os outros
            logger.error("backup_modulos: %s falhou: %s", nome, e)
            status[nome] = "falha"
    logger.info("backup_modulos: %s", status)
    return status


def ultimos_backups() -> dict:
    """{modulo: nome do backup mais recente no Drive ou None} — para a tela de backups."""
    itens = _bt()._storage().listar(PASTA_DRIVE)
    return {nome: (_do_modulo(itens, nome) or [{"nome": None}])[0]["nome"] for nome, _ in MODULOS}
