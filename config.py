#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
config.py — Configurações centrais do Sistema Kitagawa v2026.10
==============================================================
Fonte única de verdade para caminhos, constantes e parâmetros do sistema.

Uso típico:
    from config import Config, OCRConfig
    Config.initialize()
    db = Config.db.get_db_path()
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, time
from pathlib import Path


# ─────────────────────────────────────────────────────────────────────────────
# Utilitário interno: raiz do projeto
# ─────────────────────────────────────────────────────────────────────────────

def _project_root() -> Path:
    """Retorna a raiz do projeto — funciona tanto em dev quanto em bundle PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(os.path.abspath(__file__)).parent


def _ler_version() -> str:
    """Lê a versão do arquivo VERSION na raiz. Fallback para '2026.10'."""
    try:
        return (_project_root() / "VERSION").read_text(encoding="utf-8").strip()
    except Exception:
        return "2026.10"


# ─────────────────────────────────────────────────────────────────────────────
# OCRConfig — configurações do módulo de OCR
# ─────────────────────────────────────────────────────────────────────────────

class OCRConfig:
    """Parâmetros do módulo de OCR de ponto."""

    IMAGEM_TIPOS_ACEITOS: list = [
        ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp",
    ]
    CONFIANCA_MINIMA: int = 60
    UPLOAD_MAX_MB: int = 10


# ─────────────────────────────────────────────────────────────────────────────
# Config — classe principal do sistema
# ─────────────────────────────────────────────────────────────────────────────

class Config:
    """
    Configurações centrais do Sistema Kitagawa.

    Estrutura:
        Config.db        -> banco de dados SQLite
        Config.paths     -> caminhos do sistema de arquivos
        Config.schedule  -> jornada de trabalho e escalas
        Config.backup    -> política de backup
        Config.ui        -> interface do usuário
        Config.initialize() -> inicializa diretórios e logging
    """

    VERSAO: str = _ler_version()

    # ── db — banco de dados principal ─────────────────────────────────────────

    class db:
        DB_FILENAME: str = "ponto_funcionarios.db"

        # Versão atual do schema — fonte única de verdade para migrations.py e utils/db.py
        MIGRATION_VERSION: str = "4.13"
        SCHEMA_VERSION:    str = "4.13"  # alias: migrations.py

        CONNECTION_TIMEOUT: int = 30
        TIMEOUT:            int = 30     # alias: utils/db.py (sqlite3.connect timeout)
        JOURNAL_MODE: str = "WAL"

        @staticmethod
        def get_db_path() -> Path:
            """Retorna o caminho absoluto do banco de dados principal."""
            return _project_root() / Config.db.DB_FILENAME

    # ── paths — caminhos do sistema de arquivos ───────────────────────────────

    class paths:
        ROOT_DIR:     Path = _project_root()
        BACKUP_DIR:   Path = _project_root() / "backups"
        LOG_DIR:      Path = _project_root() / "logs"
        LOG_FILE:     Path = _project_root() / "logs" / "kitagawa.log"
        LOGO_PATH:    Path = _project_root() / "logo.png"
        TABELAS_JSON: Path = _project_root() / "tabelas_legais.json"

    # ── schedule — jornada e escalas ──────────────────────────────────────────

    class schedule:
        ENTRADA_STR:   str   = "08:00"
        SAIDA_STR:     str   = "17:00"
        HORAS_DIA_PADRAO: float = 8.0
        ALMOCO_MINUTOS:   int   = 60
        ESTADO_FERIADOS:  str   = "MG"

        ESCALAS_DISPONIVEIS: list = [
            "5x2 (Seg-Sex)",
            "6x1",
            "12x36",
            "24x48",
            "3x3",
            "2x2",
            "4x3",
            "44h semanais",
            "36h semanais",
        ]

        FERIAS_ALERTA_VENCIDA_MESES: int = 10
        FERIAS_PRAZO_MAXIMO_MESES:   int = 12
        TOLERANCIA_PONTO_MINUTOS:    int = 5

        HORAS_MES_PADRAO: float = 220.0
        INICIO_NOTURNO:   time  = time(22, 0)
        FIM_NOTURNO:      time  = time(5, 0)

    # ── finance — verbas, alíquotas e salário mínimo ──────────────────────────

    class finance:
        SALARIO_MINIMO_BR:               float = 1518.00   # piso nacional 2025
        PERCENTUAL_H1:                   float = 1.5       # hora extra 50%
        PERCENTUAL_H2_H3:                float = 2.0       # hora extra 100%
        PERCENTUAL_ADICIONAL_NOTURNO:    float = 0.2       # adicional noturno 20%
        FGTS_ALIQUOTA:                   float = 0.08      # 8% FGTS

    # ── sync — pasta Google Drive for Desktop ────────────────────────────────

    class sync:
        """Configurações de sincronização via pasta Google Drive for Desktop.

        Os valores são lidos em runtime de launcher.cfg para não depender de
        arquivos gerados em tempo de build.
        """
        # Defaults de classe — sobrescritos pelos métodos abaixo
        PASTA_DRIVE: str   = ""
        # True = esta máquina é a fonte do banco — só ela sobe o backup no Drive
        MAQUINA_FONTE_DB: bool = False

        @staticmethod
        def _cfg_launcher() -> dict:
            try:
                import json as _json
                cfg_path = _project_root() / "launcher.cfg"
                with open(cfg_path, encoding="utf-8") as _f:
                    return _json.load(_f)
            except Exception:
                return {}

        @classmethod
        def pasta_drive_path(cls) -> "Path | None":
            """Retorna Path da pasta Drive ou None se não configurada."""
            p = cls._cfg_launcher().get("pasta_drive", "").strip()
            return Path(p) if p else None

        @classmethod
        def maquina_fonte_db(cls) -> bool:
            """True se launcher.cfg[maquina_fonte_db] == true."""
            return bool(cls._cfg_launcher().get("maquina_fonte_db", False))

    # ── backup — política de backup ───────────────────────────────────────────

    class backup:
        DIAS_RETENCAO_BACKUP: int = 30
        MAX_BACKUPS:          int = 30
        TIMESTAMP_FORMAT:     str = "%Y%m%d_%H%M%S"

        @staticmethod
        def gerar_nome_backup(prefixo: str = "backup") -> str:
            """Gera nome de arquivo de backup com timestamp."""
            ts = datetime.now().strftime(Config.backup.TIMESTAMP_FORMAT)
            return f"{prefixo}_{ts}.db"

    # ── ui — interface do usuário ─────────────────────────────────────────────

    class ui:
        MESES_PT: list = [
            "Janeiro", "Fevereiro", "Março", "Abril",
            "Maio", "Junho", "Julho", "Agosto",
            "Setembro", "Outubro", "Novembro", "Dezembro",
        ]

        MENSAGENS_BOAS_VINDAS: list = [
            "Bom trabalho hoje! 💪",
            "Vamos la, mais um otimo dia! 🌟",
            "Bem-vindo de volta! 😊",
            "Tudo pronto para comecar! 🚀",
            "Que seu dia seja produtivo! ✨",
            "Ola! Pronto para o trabalho? 👋",
            "Sistema carregado com sucesso! ✅",
            "Boa produtividade hoje! 🎯",
        ]

        TEMA_PADRAO:           str = "light"
        LINHAS_TABELA_PADRAO:  int = 20

    # ── validation — expressões regulares e regras de validação ──────────────

    class validation:
        """Padrões de validação usados em utils/db.py e demais módulos."""

        # Hora no formato HH:MM  (00:00 – 23:59)
        REGEX_HORA: str = r"^([01]?\d|2[0-3]):[0-5]\d$"

        # Data no formato DD/MM/YYYY
        REGEX_DATA_BR: str = r"^\d{2}/\d{2}/\d{4}$"

        # Data no formato ISO YYYY-MM-DD
        REGEX_DATA_ISO: str = r"^\d{4}-\d{2}-\d{2}$"

        # CPF — apenas dígitos, 11 caracteres
        REGEX_CPF: str = r"^\d{11}$"

        # CPF formatado  000.000.000-00
        REGEX_CPF_FORMATADO: str = r"^\d{3}\.\d{3}\.\d{3}-\d{2}$"

        # Salário: número com até 2 casas decimais (ex: 1234.56 ou 1234,56)
        REGEX_SALARIO: str = r"^\d+([.,]\d{1,2})?$"

        # Comprimento máximo de campos de texto livres
        MAX_LEN_NOME:      int = 120
        MAX_LEN_CARGO:     int = 80
        MAX_LEN_DESCRICAO: int = 500

    # ── initialize — configura o sistema na inicialização ─────────────────────

    @classmethod
    def initialize(cls) -> None:
        """Inicializa diretorios e logging. Seguro para chamar multiplas vezes."""
        cls.paths.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        cls.paths.LOG_DIR.mkdir(parents=True, exist_ok=True)

        root_logger = logging.getLogger()
        if not root_logger.handlers:
            try:
                logging.basicConfig(
                    level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                    handlers=[
                        logging.StreamHandler(sys.stdout),
                        logging.FileHandler(
                            str(cls.paths.LOG_FILE),
                            encoding="utf-8",
                            errors="replace",
                        ),
                    ],
                )
            except Exception:
                logging.basicConfig(level=logging.INFO)

        logging.getLogger(__name__).info(
            "Config inicializado | raiz: %s | db: %s | schema: %s",
            cls.paths.ROOT_DIR,
            cls.db.get_db_path(),
            cls.db.MIGRATION_VERSION,
        )
