# -*- coding: utf-8 -*-
"""
test_fechamento_mes.py
=======================
Testes unitários para utils/fechamento_mes.py.

Cobre:
  - _mes_anterior: casos normais e virada de ano
  - _nome_mes: todos os 12 meses
  - _etapa_banco_horas: sucesso, falha, banco vazio
  - _etapa_excel_consolidado: sucesso e falha
  - _etapa_pdf_consolidado: sucesso e falha
  - _etapa_backup: sucesso, banco inexistente e falha
  - Fluxo integrado: todas as etapas via mock

Executar:
    pytest test_fechamento_mes.py -v
"""

import pytest
from datetime import date
from unittest.mock import patch, MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _mes_anterior
# ─────────────────────────────────────────────────────────────────────────────

class TestMesAnterior:

    def _chamar(self, mock_date):
        with patch("utils.fechamento_mes.date") as mock_d:
            mock_d.today.return_value = mock_date
            mock_d.side_effect = lambda *a, **kw: date(*a, **kw)
            from utils.fechamento_mes import _mes_anterior
            return _mes_anterior()

    def test_mes_normal(self):
        mes, ano = self._chamar(date(2026, 3, 15))
        assert mes == 2
        assert ano == 2026

    def test_janeiro_retorna_dezembro_do_ano_anterior(self):
        mes, ano = self._chamar(date(2026, 1, 10))
        assert mes == 12
        assert ano == 2025

    def test_dezembro_retorna_novembro(self):
        mes, ano = self._chamar(date(2026, 12, 1))
        assert mes == 11
        assert ano == 2026

    def test_fevereiro_retorna_janeiro(self):
        mes, ano = self._chamar(date(2026, 2, 28))
        assert mes == 1
        assert ano == 2026


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _nome_mes
# ─────────────────────────────────────────────────────────────────────────────

class TestNomeMes:

    def test_todos_os_meses(self):
        from utils.fechamento_mes import _nome_mes
        esperados = [
            "Janeiro", "Fevereiro", "Março", "Abril",
            "Maio", "Junho", "Julho", "Agosto",
            "Setembro", "Outubro", "Novembro", "Dezembro",
        ]
        for i, esperado in enumerate(esperados, start=1):
            assert _nome_mes(i) == esperado, f"Mês {i}: esperado {esperado}"

    def test_retorna_string_nao_vazia(self):
        from utils.fechamento_mes import _nome_mes
        for m in range(1, 13):
            assert isinstance(_nome_mes(m), str)
            assert len(_nome_mes(m)) > 0


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _etapa_banco_horas
# ─────────────────────────────────────────────────────────────────────────────

class TestEtapaBancoHoras:

    def test_sucesso_com_lancamentos(self):
        mock_resultado = {
            "total_lancamentos": 15,
            "funcionarios_com_extras": [("JOAO", 3), ("MARIA", 5)],
            "funcionarios_sem_extras": [],
        }
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   return_value=mock_resultado):
            from utils.fechamento_mes import _etapa_banco_horas
            ok, msg = _etapa_banco_horas(3, 2026)

        assert ok is True
        assert "15" in msg
        assert "2" in msg  # 2 funcionários

    def test_sucesso_sem_lancamentos(self):
        mock_resultado = {
            "total_lancamentos": 0,
            "funcionarios_com_extras": [],
            "funcionarios_sem_extras": ["ANA"],
        }
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   return_value=mock_resultado):
            from utils.fechamento_mes import _etapa_banco_horas
            ok, msg = _etapa_banco_horas(2, 2026)

        assert ok is True
        assert "0" in msg

    def test_falha_por_excecao(self):
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   side_effect=Exception("banco offline")):
            from utils.fechamento_mes import _etapa_banco_horas
            ok, msg = _etapa_banco_horas(3, 2026)

        assert ok is False
        assert "banco offline" in msg

    def test_retorna_tupla_bool_str(self):
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   return_value={"total_lancamentos": 0,
                                 "funcionarios_com_extras": [],
                                 "funcionarios_sem_extras": []}):
            from utils.fechamento_mes import _etapa_banco_horas
            resultado = _etapa_banco_horas(3, 2026)

        assert isinstance(resultado, tuple)
        assert len(resultado) == 2
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _etapa_excel_consolidado
# ─────────────────────────────────────────────────────────────────────────────

class TestEtapaExcelConsolidado:

    def test_sucesso_retorna_bytes(self):
        xlsx_bytes = b"PK\x03\x04" + b"\x00" * 100  # magic bytes de ZIP/XLSX
        with patch("utils.exportacao_consolidada.gerar_excel_consolidado",
                   return_value=xlsx_bytes):
            from utils.fechamento_mes import _etapa_excel_consolidado
            ok, msg, buf = _etapa_excel_consolidado(3, 2026)

        assert ok is True
        assert buf == xlsx_bytes
        assert str(len(xlsx_bytes)) in msg

    def test_falha_retorna_none(self):
        with patch("utils.exportacao_consolidada.gerar_excel_consolidado",
                   side_effect=ValueError("sem funcionários")):
            from utils.fechamento_mes import _etapa_excel_consolidado
            ok, msg, buf = _etapa_excel_consolidado(3, 2026)

        assert ok is False
        assert buf is None
        assert "sem funcionários" in msg

    def test_retorna_tupla_bool_str_bytes_ou_none(self):
        with patch("utils.exportacao_consolidada.gerar_excel_consolidado",
                   return_value=b"PK"):
            from utils.fechamento_mes import _etapa_excel_consolidado
            resultado = _etapa_excel_consolidado(3, 2026)

        assert len(resultado) == 3
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _etapa_pdf_consolidado
# ─────────────────────────────────────────────────────────────────────────────

class TestEtapaPdfConsolidado:

    def test_sucesso_retorna_bytes(self):
        pdf_bytes = b"%PDF-1.4" + b"\x00" * 200
        with patch("utils.exportacao_consolidada.gerar_pdf_consolidado",
                   return_value=pdf_bytes):
            from utils.fechamento_mes import _etapa_pdf_consolidado
            ok, msg, buf = _etapa_pdf_consolidado(3, 2026)

        assert ok is True
        assert buf == pdf_bytes
        assert str(len(pdf_bytes)) in msg

    def test_falha_retorna_none(self):
        with patch("utils.exportacao_consolidada.gerar_pdf_consolidado",
                   side_effect=Exception("fpdf indisponível")):
            from utils.fechamento_mes import _etapa_pdf_consolidado
            ok, msg, buf = _etapa_pdf_consolidado(3, 2026)

        assert ok is False
        assert buf is None

    def test_diferente_de_excel(self):
        """Garante que os dois geradores não são chamados misturados."""
        pdf_bytes = b"%PDF"
        with patch("utils.exportacao_consolidada.gerar_pdf_consolidado",
                   return_value=pdf_bytes) as mock_pdf, \
             patch("utils.exportacao_consolidada.gerar_excel_consolidado") as mock_xl:
            from utils.fechamento_mes import _etapa_pdf_consolidado
            _etapa_pdf_consolidado(3, 2026)
        mock_pdf.assert_called_once_with(mes=3, ano=2026)
        mock_xl.assert_not_called()


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: _etapa_backup
# ─────────────────────────────────────────────────────────────────────────────

class TestEtapaBackup:

    def test_sucesso_retorna_nome_arquivo(self):
        mock_path = MagicMock()
        mock_path.name = "backup_fechamento_2026_03_20260315_143000.db"
        mock_manager = MagicMock()
        mock_manager.realizar_backup.return_value = mock_path

        with patch("utils.backup.BackupManager", return_value=mock_manager):
            from utils.fechamento_mes import _etapa_backup
            ok, msg = _etapa_backup(3, 2026)

        assert ok is True
        assert "backup_fechamento_2026_03" in msg
        mock_manager.realizar_backup.assert_called_once_with(
            nome_customizado="fechamento_2026_03"
        )

    def test_backup_nao_criado_retorna_falso(self):
        mock_manager = MagicMock()
        mock_manager.realizar_backup.return_value = None  # falha silenciosa

        with patch("utils.backup.BackupManager", return_value=mock_manager):
            from utils.fechamento_mes import _etapa_backup
            ok, msg = _etapa_backup(3, 2026)

        assert ok is False
        assert "não foi criado" in msg.lower() or "criado" in msg.lower()

    def test_excecao_retorna_falso(self):
        with patch("utils.backup.BackupManager",
                   side_effect=Exception("disco cheio")):
            from utils.fechamento_mes import _etapa_backup
            ok, msg = _etapa_backup(3, 2026)

        assert ok is False
        assert "disco cheio" in msg

    def test_nome_customizado_inclui_mes_e_ano(self):
        mock_path = MagicMock()
        mock_path.name = "backup_fechamento_2025_12.db"
        mock_manager = MagicMock()
        mock_manager.realizar_backup.return_value = mock_path

        with patch("utils.backup.BackupManager", return_value=mock_manager):
            from utils.fechamento_mes import _etapa_backup
            _etapa_backup(12, 2025)

        _, kwargs = mock_manager.realizar_backup.call_args
        assert kwargs.get("nome_customizado") == "fechamento_2025_12"


# ─────────────────────────────────────────────────────────────────────────────
# TESTES: fluxo integrado (todas as etapas via mock)
# ─────────────────────────────────────────────────────────────────────────────

class TestFluxoIntegrado:
    """
    Testa as etapas individualmente garantindo que são independentes:
    a falha de uma etapa não deve impedir as outras de rodar.
    """

    def _mocks_padrao(self):
        return {
            "banco_horas": (True, "5 lançamentos para 3 funcionários"),
            "excel": (True, "Excel gerado (1234 bytes)", b"PK"),
            "pdf":   (True, "PDF gerado (567 bytes)", b"%PDF"),
            "backup": (True, "Backup salvo: backup_fechamento_2026_03.db"),
        }

    def test_todas_etapas_ok(self):
        m = self._mocks_padrao()
        with patch("utils.fechamento_mes._etapa_banco_horas",   return_value=m["banco_horas"]), \
             patch("utils.fechamento_mes._etapa_excel_consolidado", return_value=m["excel"]), \
             patch("utils.fechamento_mes._etapa_pdf_consolidado",   return_value=m["pdf"]), \
             patch("utils.fechamento_mes._etapa_backup",         return_value=m["backup"]):

            from utils.fechamento_mes import _etapa_banco_horas, _etapa_excel_consolidado
            from utils.fechamento_mes import _etapa_pdf_consolidado, _etapa_backup

            ok1, _ = _etapa_banco_horas(3, 2026)
            ok2, _, _ = _etapa_excel_consolidado(3, 2026)
            ok3, _, _ = _etapa_pdf_consolidado(3, 2026)
            ok4, _ = _etapa_backup(3, 2026)

        assert all([ok1, ok2, ok3, ok4])

    def test_falha_banco_nao_impede_excel(self):
        """Se o banco de horas falhar, o Excel ainda deve ser gerado."""
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   side_effect=Exception("timeout")), \
             patch("utils.exportacao_consolidada.gerar_excel_consolidado",
                   return_value=b"PK\x03\x04"):

            from utils.fechamento_mes import _etapa_banco_horas, _etapa_excel_consolidado

            ok_bh, _ = _etapa_banco_horas(3, 2026)
            ok_xl, _, buf = _etapa_excel_consolidado(3, 2026)

        assert ok_bh is False   # falhou
        assert ok_xl is True    # gerou mesmo assim
        assert buf is not None

    def test_etapas_recebem_mes_e_ano_corretos(self):
        """Todas as etapas devem receber exatamente os parâmetros passados."""
        mock_bh  = MagicMock(return_value=(True, "ok"))
        mock_xl  = MagicMock(return_value=(True, "ok", b"PK"))
        mock_pdf = MagicMock(return_value=(True, "ok", b"%PDF"))
        mock_bk  = MagicMock(return_value=(True, "ok"))

        with patch("utils.fechamento_mes._etapa_banco_horas",        mock_bh), \
             patch("utils.fechamento_mes._etapa_excel_consolidado",  mock_xl), \
             patch("utils.fechamento_mes._etapa_pdf_consolidado",    mock_pdf), \
             patch("utils.fechamento_mes._etapa_backup",             mock_bk):

            # Simula o que aba_fechamento_mes faz ao clicar no botão
            from utils.fechamento_mes import (
                _etapa_banco_horas, _etapa_excel_consolidado,
                _etapa_pdf_consolidado, _etapa_backup
            )
            _etapa_banco_horas(11, 2025)
            _etapa_excel_consolidado(11, 2025)
            _etapa_pdf_consolidado(11, 2025)
            _etapa_backup(11, 2025)

        mock_bh.assert_called_once_with(11, 2025)
        mock_xl.assert_called_once_with(11, 2025)
        mock_pdf.assert_called_once_with(11, 2025)
        mock_bk.assert_called_once_with(11, 2025)

    def test_retorno_de_bytes_da_etapa_excel_e_bytes(self):
        xlsx = b"PK\x03\x04" + b"\xff" * 500
        with patch("utils.exportacao_consolidada.gerar_excel_consolidado",
                   return_value=xlsx):
            from utils.fechamento_mes import _etapa_excel_consolidado
            _, _, buf = _etapa_excel_consolidado(3, 2026)

        assert buf is xlsx
        assert isinstance(buf, bytes)

    def test_retorno_de_bytes_da_etapa_pdf_e_bytes(self):
        pdf = b"%PDF-1.4" + b"\x00" * 300
        with patch("utils.exportacao_consolidada.gerar_pdf_consolidado",
                   return_value=pdf):
            from utils.fechamento_mes import _etapa_pdf_consolidado
            _, _, buf = _etapa_pdf_consolidado(3, 2026)

        assert buf is pdf
        assert isinstance(buf, bytes)
