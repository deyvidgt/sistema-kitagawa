# -*- coding: utf-8 -*-
"""
Os 4 módulos que não tinham teste e não são telas aba_*:
  • utils/backup_scheduler.py — horário do backup e as duas rotas do laço (Turso / arquivo local)
  • utils/llm_local.py        — chave do Groq, mensagens enviadas, falhas, busca web (sem rede)
  • utils/ui_estilo.py        — modo fácil e componentes visuais
  • abas/escala_exportar.py   — planilha-modelo da escala e as duas seções na tela
"""
import importlib
import io
import sys
import types
from datetime import date, datetime

import pandas as pd
import pytest


def _streamlit_real(monkeypatch):
    from tests.test_modulos_estoque import _streamlit_real as _real
    _real(monkeypatch)
    import streamlit as st
    return st


# ═════════════════════════════════════════════════════════════════════════════
# backup_scheduler
# ═════════════════════════════════════════════════════════════════════════════

class _Parar(BaseException):
    """Interrompe o laço infinito do scheduler. BaseException de propósito: o _loop tem
    `except Exception` em volta do laço do Turso e, se engolisse a parada, cairia no laço de
    backup do arquivo local com o BackupManager real (backup de verdade a cada volta)."""


@pytest.fixture
def scheduler(monkeypatch):
    _streamlit_real(monkeypatch)
    import utils.backup_scheduler as bs
    bs = importlib.reload(bs)  # o @st.cache_resource precisa ser o do streamlit real
    bs.iniciar_scheduler_backup.clear()

    class _SemBackupReal:  # nenhum teste daqui pode fazer backup de verdade
        def realizar_backup(self, tipo):
            raise _Parar("backup real chamado sem querer")

    import utils.backup as backup
    monkeypatch.setattr(backup, "BackupManager", _SemBackupReal)
    yield bs
    bs.iniciar_scheduler_backup.clear()


def _relogio(bs, monkeypatch, agora: datetime):
    class _DT(datetime):
        @classmethod
        def now(cls, tz=None):
            return agora
    monkeypatch.setattr(bs, "datetime", _DT)


def test_proximo_backup_hoje_ou_amanha_as_2h(scheduler, monkeypatch):
    _relogio(scheduler, monkeypatch, datetime(2026, 10, 20, 1, 0))
    assert scheduler._segundos_ate_prox_02h() == 3600
    _relogio(scheduler, monkeypatch, datetime(2026, 10, 20, 2, 0))
    assert scheduler._segundos_ate_prox_02h() == 24 * 3600
    _relogio(scheduler, monkeypatch, datetime(2026, 10, 20, 1, 59, 30))
    assert scheduler._segundos_ate_prox_02h() == 60  # nunca menos de 1 minuto


def _rodar_laco(bs, monkeypatch, parar_no_sleep: int):
    """Captura o alvo da thread e roda o laço até o sleep de `parar_no_sleep` segundos."""
    alvos = []

    class _Thread:
        def __init__(self, target, daemon, name):
            alvos.append((target, daemon, name))

        def start(self):
            pass

    monkeypatch.setattr(bs.threading, "Thread", _Thread)
    sonos = []

    def _sleep(seg):
        sonos.append(seg)
        if seg == parar_no_sleep or len(sonos) >= 5:  # trava de segurança: nunca roda solto
            raise _Parar

    monkeypatch.setattr(bs.time, "sleep", _sleep)
    bs.iniciar_scheduler_backup()
    alvo, daemon, nome = alvos[0]
    assert daemon is True and nome == "kitagawa-backup-auto"
    with pytest.raises(_Parar):
        alvo()
    return sonos


def test_sem_turso_faz_backup_do_arquivo_e_espera_24h(scheduler, monkeypatch):
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "turso_ativo", lambda: False)
    feitos = []

    class _BM:
        def realizar_backup(self, tipo):
            feitos.append(tipo)

    import utils.backup as backup
    monkeypatch.setattr(backup, "BackupManager", _BM)
    sonos = _rodar_laco(scheduler, monkeypatch, 86400)
    assert feitos == ["auto_diario"]
    assert sonos[-1] == 86400 and sonos[0] >= 60  # esperou até as 02:00 antes


def test_com_turso_faz_backup_da_nuvem_e_dos_modulos_se_faltar_o_de_hoje(scheduler, monkeypatch):
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "turso_ativo", lambda: True)
    monkeypatch.setattr(bt, "drive_disponivel", lambda: True)
    monkeypatch.setattr(bt, "backup_do_dia_feito", lambda: False)
    isolados, modulos = [], []
    import utils.processo_isolado as pi
    monkeypatch.setattr(pi, "rodar_isolado", lambda mod, fn: isolados.append((mod, fn)))
    import utils.backup_modulos as bm
    monkeypatch.setattr(bm, "executar_backup_automatico", lambda: modulos.append(1))
    sonos = _rodar_laco(scheduler, monkeypatch, 3600)
    assert sonos == [600, 3600]  # espera o boot, faz, dorme 1 hora
    assert isolados == [("utils.backup_turso", "executar_backup_automatico")]
    assert modulos == [1]


def test_com_turso_nao_repete_backup_ja_feito(scheduler, monkeypatch):
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "turso_ativo", lambda: True)
    monkeypatch.setattr(bt, "drive_disponivel", lambda: True)
    monkeypatch.setattr(bt, "backup_do_dia_feito", lambda: True)
    isolados = []
    import utils.processo_isolado as pi
    monkeypatch.setattr(pi, "rodar_isolado", lambda mod, fn: isolados.append(mod))
    import utils.backup_modulos as bm
    monkeypatch.setattr(bm, "executar_backup_automatico", lambda: None)
    _rodar_laco(scheduler, monkeypatch, 3600)
    assert isolados == []


def test_com_turso_erro_no_laco_nao_cai_no_backup_local(scheduler, monkeypatch):
    """Regressão: um erro dentro do laço da nuvem (aqui, o import do processo isolado) era
    engolido pelo _loop, que passava a fazer backup do arquivo local — inútil na nuvem — e o
    do Drive parava. Agora o laço registra o erro e tenta de novo a cada hora."""
    import utils.backup_turso as bt
    monkeypatch.setattr(bt, "turso_ativo", lambda: True)
    monkeypatch.setattr(bt, "drive_disponivel", lambda: True)
    monkeypatch.setattr(bt, "backup_do_dia_feito", lambda: False)
    monkeypatch.setitem(sys.modules, "utils.processo_isolado", None)  # import falha
    monkeypatch.setitem(sys.modules, "processo_isolado", None)
    modulos = []
    import utils.backup_modulos as bm
    monkeypatch.setattr(bm, "executar_backup_automatico", lambda: modulos.append(1))
    # o BackupManager falso do fixture para o teste se o backup local for chamado
    sonos = _rodar_laco(scheduler, monkeypatch, -1)  # para na trava de 5 sleeps
    assert sonos == [600, 3600, 3600, 3600, 3600]
    assert modulos == [1, 1, 1, 1]  # o backup dos módulos segue de hora em hora


def test_thread_criada_uma_vez_por_processo(scheduler, monkeypatch):
    criadas = []

    class _Thread:
        def __init__(self, target, daemon, name):
            criadas.append(name)

        def start(self):
            pass

    monkeypatch.setattr(scheduler.threading, "Thread", _Thread)
    scheduler.iniciar_scheduler_backup()
    scheduler.iniciar_scheduler_backup()
    assert criadas == ["kitagawa-backup-auto"]


# ═════════════════════════════════════════════════════════════════════════════
# llm_local
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def llm(monkeypatch):
    # st.secrets vazio: a chave vem só do ambiente (e nada vai para a rede)
    monkeypatch.setitem(sys.modules, "streamlit", types.SimpleNamespace(secrets={}))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    import utils.llm_local as m
    return m


class _Resp:
    def __init__(self, status, conteudo="", texto=""):
        self.status_code, self._conteudo, self.text = status, conteudo, texto

    def json(self):
        return {"choices": [{"message": {"content": self._conteudo}}]}


def _requests_falso(monkeypatch, resposta):
    enviados = []

    def _post(url, headers, json, timeout):
        enviados.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(post=_post))
    return enviados


def test_sem_chave_nao_chama_a_api(llm, monkeypatch):
    enviados = _requests_falso(monkeypatch, _Resp(200, "oi"))
    assert llm.verificar_groq() is False
    assert llm.chamar_groq("olá") == ""
    assert enviados == []


def test_chave_do_secrets_tem_prioridade(llm, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env")
    monkeypatch.setitem(sys.modules, "streamlit", types.SimpleNamespace(secrets={"GROQ_API_KEY": "gsk_secrets"}))
    assert llm._obter_groq_key() == "gsk_secrets"
    monkeypatch.setitem(sys.modules, "streamlit", types.SimpleNamespace(secrets={}))
    assert llm._obter_groq_key() == "gsk_env"


def test_mensagens_enviadas_system_ultimas_6_e_pergunta(llm, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    enviados = _requests_falso(monkeypatch, _Resp(200, "Resposta do RH"))
    historico = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(10)]
    assert llm.chamar_groq("quantas férias?", system="Você é do RH", historico=historico) == "Resposta do RH"
    [env] = enviados
    msgs = env["json"]["messages"]
    assert msgs[0] == {"role": "system", "content": "Você é do RH"}
    assert [m["content"] for m in msgs[1:-1]] == [f"m{i}" for i in range(4, 10)]  # só as 6 últimas
    assert msgs[-1] == {"role": "user", "content": "quantas férias?"}
    assert env["headers"]["Authorization"] == "Bearer gsk_teste"
    assert env["json"]["model"] == llm._GROQ_MODELO_PADRAO and env["timeout"] == 25


def test_erro_http_ou_de_rede_devolve_vazio(llm, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_teste")
    _requests_falso(monkeypatch, _Resp(429, texto="rate limit"))
    assert llm.chamar_groq("oi") == ""
    _requests_falso(monkeypatch, ConnectionError("sem internet"))
    assert llm.chamar_groq("oi") == ""


def test_busca_web_com_e_sem_pacote(llm, monkeypatch):
    class _DDGS:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def text(self, query, max_results):
            return [{"title": f"{query} {i}", "href": "h", "body": "b"} for i in range(max_results)]

    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=_DDGS))
    assert [r["title"] for r in llm.buscar_web("NR-31", max_results=2)] == ["NR-31 0", "NR-31 1"]
    monkeypatch.setitem(sys.modules, "ddgs", None)               # import ddgs falha
    monkeypatch.setitem(sys.modules, "duckduckgo_search", None)  # e o nome antigo também
    assert llm.buscar_web("NR-31") == []


# ═════════════════════════════════════════════════════════════════════════════
# ui_estilo
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def estilo(monkeypatch):
    import utils.ui_estilo as ue
    sessao = {}
    monkeypatch.setattr(ue, "st", types.SimpleNamespace(session_state=sessao))
    banco = {}
    import utils.db_config as dbc
    leituras = []

    def _get(chave, padrao=None):
        leituras.append(chave)
        return banco.get(chave, padrao)

    monkeypatch.setattr(dbc, "get_configuracao", _get)
    monkeypatch.setattr(dbc, "set_configuracao", lambda chave, valor: banco.__setitem__(chave, valor) or True)
    return types.SimpleNamespace(ue=ue, sessao=sessao, banco=banco, leituras=leituras)


def test_modo_facil_desligado_sem_usuario(estilo):
    assert estilo.ue.modo_facil_ativo() is False
    assert estilo.ue.definir_modo_facil(True) is False
    assert estilo.banco == {}


def test_modo_facil_por_usuario_lido_uma_vez_por_sessao(estilo):
    estilo.sessao["usuario_logado"] = " Maria "
    assert estilo.ue.definir_modo_facil(True) is True
    assert estilo.banco == {"modo_facil:maria": "1"}
    estilo.sessao.pop("_modo_facil")  # sessão nova: lê do banco
    assert estilo.ue.modo_facil_ativo() is True
    assert estilo.ue.modo_facil_ativo() is True
    assert estilo.leituras == ["modo_facil:maria"]  # a 2ª vez veio do cache da sessão
    estilo.sessao["usuario_logado"] = "joao"  # outro usuário no mesmo navegador
    assert estilo.ue.modo_facil_ativo() is False


def test_componentes_desenham(monkeypatch):
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import utils.ui_estilo as ue
    monkeypatch.setattr(ue, "st", st_real)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(
        "from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao\n"
        "cabecalho_pagina('Férias', 'Gestão do período', '🏖️')\n"
        "card_metrica('Vencidas', '3', delta='+1', icone='🔴', status='perigo')\n"
        "divisor_secao('Lista')\n"
        "divisor_secao()\n", default_timeout=30)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    html = " ".join(m.value for m in at.markdown)
    assert '<h1>🏖️ Férias</h1><p class="kit-subtitle">Gestão do período</p>' in html
    assert 'data-status="perigo"' in html and "kit-card-delta" in html
    assert 'kit-divider-label">Lista' in html
    assert len(at.divider) == 1  # sem rótulo usa o divider nativo


# ═════════════════════════════════════════════════════════════════════════════
# escala_exportar
# ═════════════════════════════════════════════════════════════════════════════

def _mapa():
    return pd.DataFrame([
        {"Funcionário": "ANA", "1": "Trabalho", "2": "Folga", "3": "FÉRIAS", "Total Folgas": 1, "funcao": "X"},
        {"Funcionário": "BRUNO", "1": "Atestado", "2": "F", "3": "Trabalho", "Total Folgas": 1, "funcao": "Y"},
    ])


def test_modelo_excel_colore_por_status():
    from openpyxl import load_workbook
    from abas.escala_exportar import _modelo_excel_escala
    df = _mapa().drop(columns=["Total Folgas", "funcao"])
    ws = load_workbook(io.BytesIO(_modelo_excel_escala(df)))["Escala"]
    assert [c.value for c in ws[1]] == ["Funcionário", "1", "2", "3"]
    cor = {ws.cell(r, c).value + f"@{r}": ws.cell(r, c).fill.fgColor.rgb[-6:]
           for r in (2, 3) for c in (2, 3, 4)}
    assert cor["Folga@2"] == "87CEEB" and cor["F@3"] == "87CEEB"
    assert cor["FÉRIAS@2"].upper() == "DDA0DD" and cor["Atestado@3"].upper() == "F1C40F"
    assert cor["Trabalho@2"] == "FFFFFF"
    assert ws["A1"].font.bold and ws.column_dimensions["A"].width == 24


def test_secoes_da_escala_abrem(monkeypatch):
    _streamlit_real(monkeypatch)
    import streamlit as st_real
    import abas.escala_exportar as ee
    monkeypatch.setattr(ee, "st", st_real)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(
        "import pandas as pd\nfrom abas.escala_exportar import secao_exportar_mural, secao_editar_via_excel\n"
        "from tests.test_modulos_restantes import _mapa\n"
        "m = _mapa()\n"
        "funcs = pd.DataFrame({'nome': ['ANA', 'BRUNO'], 'funcao': ['X', 'Y']})\n"
        "secao_exportar_mural(funcs, pd.DataFrame(), m, {}, set(), 2026, 10)\n"
        "secao_editar_via_excel(m, 2026, 10)\n", default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="btn_mural_excel").click().run()
    assert not at.exception, [e.value for e in at.exception]
    rotulos = [b.proto.label for b in at.get("download_button")]
    assert "⬇️ Baixar Excel" in rotulos and "📥 Baixar Modelo Excel (editável)" in rotulos
