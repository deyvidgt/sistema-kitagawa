# -*- coding: utf-8 -*-
"""
utils/ocorrencias.py
=====================
Interface Streamlit do módulo de Ocorrências Disciplinares — Sistema Kitagawa.

Módulo dividido em 2026.4:
  • ocorrencias_db.py  — constantes, schema e helpers de banco
  • ocorrencias_pdf.py — geração de PDFs (termo + boletinho)
  • ocorrencias.py     — seções de UI e ponto de entrada aba_ocorrencias()

Uso:
    from utils.ocorrencias import aba_ocorrencias
    # em app.py: elif escolha == "⚠️ Ocorrências": aba_ocorrencias()

Fundamento legal:
  CLT art. 482 (justa causa) — advertência é etapa prévia obrigatória antes
  de aplicar suspensão ou demissão por justa causa em casos de indisciplina.
"""
from __future__ import annotations

import io
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

from utils.db import get_connection
from utils.cache import get_funcionarios_cached, invalidar
from utils.formatadores import formatar_data, MESES_PT
from utils.download_utils import download_button as _st_download_button
from utils.decimo_pdf import _pdf_safe

# Importa constantes, helpers de banco e funções PDF dos submódulos
from utils.ocorrencias_db import (
    TIPOS_OCORRENCIA, GRAVIDADES, TIPOS_ADVERTENCIA, LIMITE_ALERTA,
    _criar_tabela, _criar_tabela_boletinhos,
    _listar_funcionarios_ativos, _listar_todos_funcionarios,
    _contagem_advertencias, _icone_tipo, _df_to_excel,
    registrar_edicao, obter_historico_edicoes,
)
from utils.ocorrencias_pdf import (
    gerar_termo_advertencia, gerar_boletinho_pdf,
    _fmt_data_br, _sp_b,
)
from utils.tooltips import tip

logger = logging.getLogger(__name__)


def aba_ocorrencias() -> None:
    """Facade - implementacao em utils/ocorrencias_ui.py."""
    try:
        from utils.ocorrencias_ui import aba_ocorrencias as _fn
    except ImportError:
        from ocorrencias_ui import aba_ocorrencias as _fn
    _fn()
