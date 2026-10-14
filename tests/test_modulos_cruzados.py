# -*- coding: utf-8 -*-
"""Dados cruzados entre os módulos de estoque e o RH:
horímetro do Abastecimento na Mecânica, custo por máquina, pendências no Desligamento
e backup diário dos módulos no Drive. Bancos temporários (fixture do test_modulos_estoque)."""
import io
import sqlite3
import zipfile

import pytest

from tests.test_modulos_estoque import bancos_temporarios  # noqa: F401 — fixture
from tests.test_modulos_no_rh import db_abastecimento_intacto, streamlit_de_verdade  # noqa: F401


@pytest.fixture
def mecanica(bancos_temporarios, monkeypatch):  # noqa: F811
    from modulos.mecanica import banco_pedidos, integracao
    from modulos.mecanica import database as db
    integracao._preparar_banco(db.configuracao_banco(), db.VERSAO_ESQUEMA)
    for gancho in ("fonte_frota", "fonte_horimetros", "fonte_gastos_frota"):
        monkeypatch.setattr(banco_pedidos, gancho, None)
    return banco_pedidos


def _sql(sql, params=()):
    from modulos.mecanica import database as db
    conn = db.get_db_connection()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


# ── 1. Horímetro do Abastecimento ────────────────────────────────────────────

def test_ultimos_horimetros_no_demo(monkeypatch, db_abastecimento_intacto):  # noqa: F811
    from modulos.abastecimento import integracao
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    integracao._registros_periodo.clear()
    integracao.ultimos_horimetros.clear()
    h = integracao.ultimos_horimetros()
    assert h["ABC1234"]["horimetro"] > 10000 and len(h["ABC1234"]["data"]) == 10
    integracao._registros_periodo.clear()
    integracao.ultimos_horimetros.clear()


def test_horimetro_da_frota_pela_placa(mecanica):
    mecanica.fonte_horimetros = lambda: {"ABC1234": {"horimetro": 15230.0, "data": "10/10/2026"}}
    assert mecanica.horimetro_da_frota("ABC1234 — VOLVO FH") == (15230.0, "10/10/2026")
    assert mecanica.horimetro_da_frota("Trator Transbordo T1") is None
    mecanica.fonte_horimetros = lambda: 1 / 0  # Abastecimento fora do ar
    assert mecanica.horimetro_da_frota("ABC1234 — VOLVO FH") is None


# ── 2. Custo por máquina ─────────────────────────────────────────────────────

def _mov(id_, tipo, maquina, valor, data="2099-10-05 10:00:00", estornado=0):  # longe dos dados de exemplo
    _sql("INSERT INTO movimentacoes_estoque (ID, Data_Hora, Codigo, Tipo, Quantidade, Valor_Total, Maquina, "
         "Estornado) VALUES (?, ?, 'P1', ?, 1, ?, ?, ?)", (id_, data, tipo, valor, maquina, estornado))


def test_custo_por_maquina_soma_pecas_e_abastecimento(mecanica):
    _mov("m1", "Saída", "ABC1234 — VOLVO FH", 300.0)
    _mov("m2", "Saída O.S.", "ABC1234 — VOLVO FH", 200.0)
    _mov("m3", "Saída", "Trator Transbordo T1", 50.0)
    _mov("m4", "Saída", "ABC1234 — VOLVO FH", 999.0, estornado=1)      # estornada: fora
    _mov("m5", "Entrada", "ABC1234 — VOLVO FH", 777.0)                 # entrada: fora
    _mov("m6", "Saída", "ABC1234 — VOLVO FH", 888.0, data="2099-01-01 08:00:00")  # fora do período
    mecanica.fonte_frota = lambda: ["ABC1234 — VOLVO FH", "XYZ9876 — HILUX"]
    mecanica.fonte_gastos_frota = lambda ini, fim: {"ABC1234": {"litros": 1000.0, "valor": 6190.0},
                                                    "XYZ9876": {"litros": 80.0, "valor": 495.2}}
    df = mecanica.custo_por_maquina("2099-10-01", "2099-10-31").set_index("Máquina")
    assert df.loc["ABC1234 — VOLVO FH", "Peças (R$)"] == 500.0
    assert df.loc["ABC1234 — VOLVO FH", "Total (R$)"] == 6690.0
    assert df.loc["XYZ9876 — HILUX", "Peças (R$)"] == 0.0
    assert df.loc["Trator Transbordo T1", "Abastecimento (R$)"] == 0.0
    assert df.index[0] == "ABC1234 — VOLVO FH"  # maior total primeiro


def test_custo_por_maquina_sem_abastecimento(mecanica):
    _mov("m1", "Saída", "Trator Transbordo T1", 50.0)
    mecanica.fonte_gastos_frota = lambda ini, fim: 1 / 0
    df = mecanica.custo_por_maquina("2099-10-01", "2099-10-31")
    assert list(df["Máquina"]) == ["Trator Transbordo T1"]


# ── 6. Pendências no Desligamento ────────────────────────────────────────────

def test_os_aberta_aparece_no_desligamento(mecanica):
    from modulos.mecanica import integracao
    _sql("INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, "
         "Diagnostico) VALUES ('OS1', '05/10/2026 08:00:00', 'Trator T1', 'José da Silva', 0, 'Corretiva', "
         "'🔧 Em Manutenção', '')")
    _sql("INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, "
         "Diagnostico) VALUES ('OS2', '06/10/2026 08:00:00', 'Trator T2', 'JOSE DA SILVA', 0, 'Corretiva', "
         "'✅ Liberado', '')")
    itens = integracao.pendencias_funcionario("JOSE DA SILVA")
    assert len(itens) == 1 and "OS1" in itens[0] and "05/10/2026" in itens[0]


def test_condutor_aparece_no_desligamento(monkeypatch, db_abastecimento_intacto):  # noqa: F811
    from modulos.abastecimento import integracao
    monkeypatch.setenv("KITAGAWA_DEMO", "1")
    integracao._registros_periodo.clear()
    itens = integracao.pendencias_funcionario("Joao Silva")
    assert any("condutor" in i for i in itens)
    integracao._registros_periodo.clear()


def test_desligamento_junta_os_modulos_e_ignora_quem_falha(monkeypatch):
    import importlib
    import utils.desligamento as dsl

    class _Pecas:
        pendencias_funcionario = staticmethod(lambda nome: [f"O.S. aberta de {nome}"])

    class _Abs:
        @staticmethod
        def pendencias_funcionario(nome):
            raise ConnectionError("fora do ar")

    falsos = {"modulos.mecanica.integracao": _Pecas, "modulos.abastecimento.integracao": _Abs}
    monkeypatch.setattr(importlib, "import_module", falsos.__getitem__)
    assert dsl.pendencias_modulos("ANA") == {"🔧 Peças": ["O.S. aberta de ANA"]}


# ── 7. Backup diário dos módulos ─────────────────────────────────────────────

def test_backup_da_mecanica_tem_o_banco_inteiro(mecanica):
    from modulos.mecanica import integracao
    _mov("m1", "Saída", "Trator T1", 10.0)
    from modulos.mecanica import database as db
    conn = db.get_db_connection()
    try:
        na_origem = conn.execute("SELECT COUNT(*) FROM movimentacoes_estoque").fetchone()[0]
    finally:
        conn.close()
    dados = integracao.gerar_backup()
    with zipfile.ZipFile(io.BytesIO(dados)) as zf, zf.open("estoque_pecas.db") as f:
        conteudo = f.read()
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        caminho = os.path.join(tmp, "b.db")
        with open(caminho, "wb") as out:
            out.write(conteudo)
        conn = sqlite3.connect(caminho)
        try:
            assert conn.execute("SELECT COUNT(*) FROM movimentacoes_estoque").fetchone()[0] == na_origem
            assert conn.execute("SELECT 1 FROM movimentacoes_estoque WHERE ID = 'm1'").fetchone()
        finally:
            conn.close()


class _DriveFalso:
    def __init__(self, nomes=()):
        self.arquivos = {f"backups_modulos/{n}": b"x" for n in nomes}

    def listar(self, prefixo=""):
        return [{"nome": c.split("/")[-1], "caminho_logico": c} for c in self.arquivos if c.startswith(prefixo)]

    def salvar(self, caminho, dados):
        self.arquivos[caminho] = dados
        return True

    def remover(self, caminho):
        self.arquivos.pop(caminho, None)
        return True


def _modulo(banco, dados=b"zip"):
    class _M:
        sobre = staticmethod(lambda: {"modulo": "x", "versao": "1", "data": "", "banco": banco})
        gerar_backup = staticmethod(lambda: dados)
    return _M


def test_backup_modulos_envia_poda_e_pula(monkeypatch):
    import importlib
    from datetime import datetime
    from utils import backup_modulos, backup_turso
    hoje = datetime.now().strftime("%Y%m%d")
    antigos = [f"mecanica_202601{d:02d}_020000.zip" for d in range(1, 21)]          # 20 antigos
    drive = _DriveFalso(antigos + [f"insumos_{hoje}_010000.zip"])                   # insumos já feito hoje
    monkeypatch.setattr(backup_turso, "drive_disponivel", lambda: True)
    monkeypatch.setattr(backup_turso, "turso_ativo", lambda: True)
    monkeypatch.setattr(backup_turso, "_storage", lambda: drive)
    monkeypatch.setattr(backup_turso, "_registrar_historico", lambda *a: None)
    falsos = {"modulos.mecanica.integracao": _modulo("Turso (nuvem, banco próprio)"),
              "modulos.insumos.integracao": _modulo("PostgreSQL / Supabase (x)"),
              "modulos.abastecimento.integracao": _modulo("SQLite local (arquivo)")}
    monkeypatch.setattr(importlib, "import_module", falsos.__getitem__)

    status = backup_modulos.executar_backup_automatico()
    assert status == {"mecanica": "ok", "insumos": "ja_feito", "abastecimento": "local_na_nuvem"}
    da_mecanica = [n for n in drive.arquivos if "/mecanica_" in n]
    assert len(da_mecanica) == backup_modulos.MANTER_POR_MODULO
    assert any(hoje in n for n in da_mecanica)  # o novo ficou, os mais velhos saíram
    assert backup_modulos.ultimos_backups()["abastecimento"] is None


def test_backup_modulos_sem_drive(monkeypatch):
    from utils import backup_modulos, backup_turso
    monkeypatch.setattr(backup_turso, "drive_disponivel", lambda: False)
    assert backup_modulos.executar_backup_automatico() == {"*": "sem_drive"}
