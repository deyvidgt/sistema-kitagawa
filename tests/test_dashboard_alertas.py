# -*- coding: utf-8 -*-
"""
test_dashboard_alertas.py
==========================
Testes unitários para utils/dashboard_alertas.py — Sistema Kitagawa.

Foca nas partes testáveis sem Streamlit:
  • AlertaRH.__init__ e to_dict()
  • GeradorAlertasRH.verificar_experiencias_vencendo()  (DB patcheado)
  • alertas_experiencia_vencendo()                       (DB patcheado)

Executar:
    pytest tests/test_dashboard_alertas.py -v
"""
import pytest
import sqlite3
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# Mock de streamlit no nível de módulo (import-time)
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _mock_streamlit(monkeypatch):
    import sys, types
    st = MagicMock()
    st.session_state = {}
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ---------------------------------------------------------------------------
# Banco em memória com schema mínimo
# ---------------------------------------------------------------------------
@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE funcionarios (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            nome                 TEXT UNIQUE NOT NULL,
            status               TEXT DEFAULT 'ATIVO',
            data_admissao        TEXT,
            data_fim_experiencia TEXT,
            tipo_contrato        TEXT DEFAULT 'Experiência'
        );
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx


@pytest.fixture
def patch_conn(conn_ctx):
    with patch("utils.dashboard_alertas.get_connection", side_effect=conn_ctx):
        yield


# ═══════════════════════════════════════════════════════════════════════════════
# AlertaRH — construção e serialização
# ═══════════════════════════════════════════════════════════════════════════════

def _resolve_src(filename):
    """Localiza arquivo fonte na raiz do projeto (funciona em raiz e em tests/)."""
    import pathlib
    here = pathlib.Path(__file__).resolve().parent
    root = here.parent  # programa/
    for candidate in [
        here / filename,
        root / filename,
        root / "utils" / filename,
        root / "abas" / filename,
    ]:
        if candidate.exists():
            return str(candidate)
    return filename


class TestAlertaRH:

    def _alerta(self, tipo="TESTE", sev="MÉDIA", func="João", msg="msg"):
        from utils.dashboard_alertas import AlertaRH
        return AlertaRH(tipo=tipo, severidade=sev, funcionario=func, mensagem=msg)

    def test_atributos_basicos(self):
        a = self._alerta()
        assert a.tipo == "TESTE"
        assert a.severidade == "MÉDIA"
        assert a.funcionario == "João"
        assert a.mensagem == "msg"

    def test_data_referencia_padrao_hoje(self):
        a = self._alerta()
        assert a.data_referencia == date.today()

    def test_data_referencia_custom(self):
        from utils.dashboard_alertas import AlertaRH
        d = date(2025, 6, 15)
        a = AlertaRH("T", "ALTA", "Ana", "msg", data_referencia=d)
        assert a.data_referencia == d

    def test_acao_sugerida_padrao_none(self):
        a = self._alerta()
        assert a.acao_sugerida is None

    def test_acao_sugerida_custom(self):
        from utils.dashboard_alertas import AlertaRH
        a = AlertaRH("T", "ALTA", "Ana", "msg", acao_sugerida="Efetivação")
        assert a.acao_sugerida == "Efetivação"

    def test_to_dict_tem_chaves_obrigatorias(self):
        a = self._alerta()
        d = a.to_dict()
        for chave in ("Tipo", "Severidade", "Funcionário", "Mensagem", "Data", "Ação"):
            assert chave in d

    def test_to_dict_acao_none_vira_traco(self):
        a = self._alerta()
        assert a.to_dict()["Ação"] == "-"

    def test_to_dict_acao_preenchida(self):
        from utils.dashboard_alertas import AlertaRH
        a = AlertaRH("T", "ALTA", "Ana", "msg", acao_sugerida="Demissão")
        assert a.to_dict()["Ação"] == "Demissão"

    def test_to_dict_tipo_correto(self):
        a = self._alerta(tipo="FÉRIAS_PENDENTES")
        assert a.to_dict()["Tipo"] == "FÉRIAS_PENDENTES"

    def test_severidades_aceitas(self):
        from utils.dashboard_alertas import AlertaRH
        for sev in ("CRÍTICA", "ALTA", "MÉDIA", "BAIXA"):
            a = AlertaRH("T", sev, "func", "msg")
            assert a.severidade == sev


# ═══════════════════════════════════════════════════════════════════════════════
# GeradorAlertasRH.verificar_experiencias_vencendo
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarExperienciasVencendo:

    def _inserir(self, conn, nome, data_fim_exp):
        conn.execute(
            "INSERT INTO funcionarios (nome, status, data_fim_experiencia, tipo_contrato) "
            "VALUES (?, 'ATIVO', ?, 'Experiência')",
            (nome, data_fim_exp),
        )
        conn.commit()

    def test_sem_funcionarios_retorna_zero(self, mem_conn, patch_conn):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        n = g.verificar_experiencias_vencendo()
        assert n == 0
        assert len(g.alertas) == 0

    def test_vence_em_5_dias_gera_alerta_alta(self, mem_conn, patch_conn):
        d = (date.today() + timedelta(days=5)).isoformat()
        self._inserir(mem_conn, "Carlos", d)
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.verificar_experiencias_vencendo()
        assert any("Carlos" in a.funcionario for a in g.alertas)
        alerta = next(a for a in g.alertas if "Carlos" in a.funcionario)
        assert alerta.severidade == "ALTA"

    def test_vence_em_12_dias_gera_alerta_media(self, mem_conn, patch_conn):
        d = (date.today() + timedelta(days=12)).isoformat()
        self._inserir(mem_conn, "Marina", d)
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.verificar_experiencias_vencendo()
        alertas_marina = [a for a in g.alertas if "Marina" in a.funcionario]
        assert len(alertas_marina) >= 1
        assert alertas_marina[0].severidade == "MÉDIA"

    def test_vencida_ha_10_dias_gera_alerta_critica(self, mem_conn, patch_conn):
        d = (date.today() - timedelta(days=10)).isoformat()
        self._inserir(mem_conn, "Pedro", d)
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.verificar_experiencias_vencendo()
        alertas_pedro = [a for a in g.alertas if "Pedro" in a.funcionario]
        assert len(alertas_pedro) >= 1
        assert alertas_pedro[0].severidade == "CRÍTICA"

    def test_vence_em_30_dias_nao_gera_alerta(self, mem_conn, patch_conn):
        """Alertas só para vencimento em até 15 dias."""
        d = (date.today() + timedelta(days=30)).isoformat()
        self._inserir(mem_conn, "Longe", d)
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.verificar_experiencias_vencendo()
        assert not any("Longe" in a.funcionario for a in g.alertas)

    def test_multiplos_funcionarios(self, mem_conn, patch_conn):
        self._inserir(mem_conn, "Alpha", (date.today() + timedelta(days=3)).isoformat())
        self._inserir(mem_conn, "Beta",  (date.today() + timedelta(days=10)).isoformat())
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.verificar_experiencias_vencendo()
        nomes = [a.funcionario for a in g.alertas]
        assert "Alpha" in nomes
        assert "Beta" in nomes


# ═══════════════════════════════════════════════════════════════════════════════
# alertas_experiencia_vencendo — função de conveniência
# ═══════════════════════════════════════════════════════════════════════════════

class TestAlertasExperienciaVencendo:

    def _inserir(self, conn, nome, data_fim_exp):
        conn.execute(
            "INSERT INTO funcionarios (nome, status, data_fim_experiencia) "
            "VALUES (?, 'ATIVO', ?)",
            (nome, data_fim_exp),
        )
        conn.commit()

    def test_retorna_lista(self, mem_conn, patch_conn):
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        resultado = alertas_experiencia_vencendo()
        assert isinstance(resultado, list)

    def test_vazio_quando_sem_funcionarios(self, mem_conn, patch_conn):
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        assert alertas_experiencia_vencendo() == []

    def test_funcionario_vencendo_aparece_na_lista(self, mem_conn, patch_conn):
        d = (date.today() + timedelta(days=5)).isoformat()
        self._inserir(mem_conn, "Vencendo", d)
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        resultado = alertas_experiencia_vencendo(dias=7)
        nomes = [r["nome"] for r in resultado]
        assert "Vencendo" in nomes

    def test_resultado_tem_campos_obrigatorios(self, mem_conn, patch_conn):
        d = (date.today() + timedelta(days=3)).isoformat()
        self._inserir(mem_conn, "Campos", d)
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        resultado = alertas_experiencia_vencendo(dias=7)
        if resultado:
            item = resultado[0]
            for campo in ("nome", "dias_restantes", "data_fim", "severidade", "mensagem"):
                assert campo in item

    def test_ordenado_por_dias_restantes(self, mem_conn, patch_conn):
        self._inserir(mem_conn, "Urgente", (date.today() + timedelta(days=1)).isoformat())
        self._inserir(mem_conn, "Moderado", (date.today() + timedelta(days=10)).isoformat())
        from utils.dashboard_alertas import alertas_experiencia_vencendo
        resultado = alertas_experiencia_vencendo(dias=15)
        if len(resultado) >= 2:
            dias = [r["dias_restantes"] for r in resultado]
            assert dias == sorted(dias)


# ═══════════════════════════════════════════════════════════════════════════════
# GeradorAlertasRH.verificar_backup()  (adicionado em 2026.5)
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarBackup:
    """Testa verificar_backup() integrado ao GeradorAlertasRH."""

    def _st_bkp(self, nivel, horas=1.0, arquivo="bkp.db", motivo="ok"):
        return {
            "ok":           nivel == "OK",
            "nivel":        nivel,
            "horas":        horas,
            "limite_horas": 48.0,
            "arquivo":      arquivo,
            "data_str":     "14/05/2026 10:00",
            "motivo":       motivo,
        }

    def test_backup_ok_nao_gera_alerta(self):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        with patch("utils.dashboard_alertas.status_backup",
                   return_value=self._st_bkp("OK")):
            n = g.verificar_backup()
        assert n == 0
        assert len(g.alertas) == 0

    def test_backup_aviso_gera_alerta_alta(self):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        with patch("utils.dashboard_alertas.status_backup",
                   return_value=self._st_bkp("AVISO", horas=30)):
            n = g.verificar_backup()
        assert n == 1
        assert g.alertas[0].severidade == "ALTA"
        assert g.alertas[0].tipo == "BACKUP"

    def test_backup_critico_gera_alerta_critica(self):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        with patch("utils.dashboard_alertas.status_backup",
                   return_value=self._st_bkp("CRITICO", horas=72, motivo="desatualizado")):
            n = g.verificar_backup()
        assert n == 1
        assert g.alertas[0].severidade == "CRÍTICA"

    def test_sem_backup_gera_alerta_critica(self):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        with patch("utils.dashboard_alertas.status_backup",
                   return_value=self._st_bkp("CRITICO", horas=float("inf"),
                                             motivo="sem backup")):
            n = g.verificar_backup()
        assert n == 1
        assert g.alertas[0].severidade == "CRÍTICA"

    def test_alerta_tem_acao_sugerida(self):
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        with patch("utils.dashboard_alertas.status_backup",
                   return_value=self._st_bkp("CRITICO", horas=72)):
            g.verificar_backup()
        assert g.alertas[0].acao_sugerida

    def test_import_utils_backup(self):
        """Garante que o import usa utils.backup e não 'backup' direto."""
        import ast
        src = open(_resolve_src("dashboard_alertas.py"), encoding="utf-8").read()
        assert "from utils.backup import" in src
        assert "from backup import" not in src


# ---------------------------------------------------------------------------
# Atalho "Resolver" da Central de Alertas
# ---------------------------------------------------------------------------
class TestDestinoAlerta:
    def test_todo_destino_e_uma_aba_do_menu(self):
        from utils.dashboard_alertas import DESTINO_POR_TIPO
        from utils.menu_config import ABAS_MENU
        abas = {n for n, _ in ABAS_MENU}
        assert set(DESTINO_POR_TIPO.values()) <= abas

    def test_todo_tipo_gerado_tem_destino(self):
        """Tipo novo de alerta sem atalho: incluir em DESTINO_POR_TIPO."""
        import re
        from pathlib import Path
        from utils.dashboard_alertas import DESTINO_POR_TIPO
        raiz = Path(__file__).resolve().parent.parent / "utils"
        fonte = (raiz / "dashboard_alertas.py").read_text(encoding="utf-8") + \
            (raiz / "previsao_ml.py").read_text(encoding="utf-8")
        tipos = set(re.findall(r"""tipo\s*=\s*["']([A-ZÁÉÍÓÚÂÊÔÃÕÇ_0-9]+)["']""", fonte))
        assert tipos and tipos <= set(DESTINO_POR_TIPO)

    def test_destino_por_alerta(self):
        from utils.dashboard_alertas import AlertaRH, destino_alerta
        assert destino_alerta(AlertaRH("CNH_VENCIMENTO", "ALTA", "ANA", "x")) == "CNH"
        assert destino_alerta(AlertaRH("DESCONHECIDO", "ALTA", "ANA", "x")) is None

    def test_aprovacoes_pendentes_viram_alertas(self, monkeypatch):
        import utils.aprovacao as ap
        from utils.dashboard_alertas import alertas_aprovacoes_pendentes, destino_alerta
        antigo = (date.today() - timedelta(days=5)).strftime("%Y-%m-%d 08:00:00")
        hoje = date.today().strftime("%Y-%m-%d 09:00:00")
        df = pd.DataFrame([
            {"tipo": "ferias", "funcionario": "ANA", "criado_em": antigo},
            {"tipo": "documento", "funcionario": "BRUNO", "criado_em": hoje},
        ])
        monkeypatch.setattr(ap, "listar_solicitacoes", lambda status=None, **k: df if status == "pendente" else None)
        a, b = alertas_aprovacoes_pendentes()
        assert (a.funcionario, a.severidade) == ("ANA", "ALTA") and "há 5 dias" in a.mensagem
        assert (b.funcionario, b.severidade) == ("BRUNO", "MÉDIA") and "hoje" in b.mensagem
        assert destino_alerta(a) == "Aprovações"

    def test_sem_pendentes_nao_gera_alerta(self, monkeypatch):
        import utils.aprovacao as ap
        from utils.dashboard_alertas import alertas_aprovacoes_pendentes
        monkeypatch.setattr(ap, "listar_solicitacoes", lambda **k: pd.DataFrame())
        assert alertas_aprovacoes_pendentes() == []


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_ferias_pendentes — regra da CLT (arts. 130, 134, 137)
# ═══════════════════════════════════════════════════════════════════════════════

class TestFeriasPendentes:

    def _gerar(self, mem_conn, admissao, ferias=()):
        mem_conn.execute("CREATE TABLE ferias (nome_funcionario TEXT, data_inicio TEXT, ciclo_inicio TEXT)")
        mem_conn.execute("INSERT INTO funcionarios (nome, data_admissao) VALUES ('ANA', ?)", (admissao,))
        mem_conn.executemany("INSERT INTO ferias VALUES ('ANA', ?, '')", [(f,) for f in ferias])
        from utils.dashboard_alertas import GeradorAlertasRH
        g = GeradorAlertasRH()
        g.hoje = date(2026, 10, 20)
        with patch("utils.db_helpers.obter_nome_coluna_funcionario", return_value="nome_funcionario"):
            g.verificar_ferias_pendentes()
        return [a.tipo for a in g.alertas]

    def test_ferias_tiradas_uma_vez_nao_silenciam_periodos_vencidos_depois(self, mem_conn, patch_conn):
        # admissão 2021: tirou o 1º período em 2022; 2º e 3º passaram do prazo
        assert self._gerar(mem_conn, "2021-01-16", ["2022-03-01"]) == ["FÉRIAS_VENCIDA"]

    def test_18_meses_sem_ferias_e_pendente_nao_vencida(self, mem_conn, patch_conn):
        assert self._gerar(mem_conn, "2025-03-26") == ["FÉRIAS_PENDENTE"]

    def test_em_dia_sem_alerta(self, mem_conn, patch_conn):
        assert self._gerar(mem_conn, "2024-07-05", ["2025-08-10", "2026-08-01"]) == []
