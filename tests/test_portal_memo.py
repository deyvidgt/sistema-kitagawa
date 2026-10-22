# -*- coding: utf-8 -*-
"""Portal mais rápido: leituras guardadas por 60 s só enquanto o Portal é desenhado (_no_portal)."""
import types

import pandas as pd

import utils.portal_colaborador as pc


def _contador():
    chamadas = []

    @pc._no_portal
    def ler(nome, comp="x"):
        chamadas.append((nome, comp))
        return pd.DataFrame({"n": [len(chamadas)]})
    return ler, chamadas


def test_fora_do_portal_le_sempre_do_banco(monkeypatch):
    monkeypatch.setattr(pc, "_memo_portal", lambda: None)   # telas do RH / testes
    ler, chamadas = _contador()
    ler("ANA"); ler("ANA")
    assert len(chamadas) == 2


def test_no_portal_guarda_e_respeita_o_prazo(monkeypatch):
    memo = {}
    monkeypatch.setattr(pc, "_memo_portal", lambda: memo)
    agora = [1000.0]
    monkeypatch.setattr(pc, "time", types.SimpleNamespace(monotonic=lambda: agora[0]))
    ler, chamadas = _contador()
    a = ler("ANA")
    b = ler("ANA")
    assert len(chamadas) == 1 and a.equals(b)
    ler("BRUNO"); ler("ANA", comp="y")                     # outra chave: lê
    assert len(chamadas) == 3
    agora[0] += pc._TTL_PORTAL + 1                          # passou o prazo: lê de novo
    ler("ANA")
    assert len(chamadas) == 4


def test_devolve_copia(monkeypatch):
    memo = {}
    monkeypatch.setattr(pc, "_memo_portal", lambda: memo)
    ler, _ = _contador()
    df = ler("ANA")
    df.loc[0, "n"] = 999                                    # quem chamou mexeu no resultado
    assert ler("ANA").loc[0, "n"] == 1


def test_painel_liga_e_esvazia_a_memoria_depois_de_uma_acao():
    import inspect
    import utils.portal_colaborador_ui as ui
    src = inspect.getsource(ui._painel_colaborador)
    assert '"_portal_memo" not in st.session_state' in src
    assert '"_aviso_envio"' in src and '"_envio_leve_chegou"' in src


def test_leituras_do_portal_passam_pela_memoria():
    for fn in (pc._consulta, pc._escala_do_mes, pc._ferias_do_funcionario, pc._competencias_disponiveis,
               pc._beneficios_do_funcionario, pc._solicitacoes_do_funcionario, pc.listar_comunicados_ativos,
               pc.cadastro, pc.registros_ponto, pc.batidas, pc.assinaturas_pendentes, pc.saldo_banco_horas):
        assert fn.__wrapped__, fn          # functools.wraps do _no_portal
