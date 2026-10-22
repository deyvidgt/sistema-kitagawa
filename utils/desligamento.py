# -*- coding: utf-8 -*-
"""
utils/desligamento.py — Desligamento guiado
===========================================
Junta num passo a passo o que antes ficava solto em várias telas:
  1. pendências: EPIs e uniformes sem devolução, ferramentas em uso (com botão de devolver);
  2. verbas: abre a Calculadora de Rescisão já no funcionário;
  3. efetivar: grava status DEMITIDO, data e motivo no cadastro, agenda o exame demissional
     (opcional) e dispara o webhook funcionario.desligado;
  4. depois: links para e-Social (S-2299) e CAGED.
A tela fica em utils/desligamento_ui.py.
"""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)


def _df(conn, sql: str, params: tuple) -> pd.DataFrame:
    try:
        cur = conn.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])
    except Exception as e:  # tabela do módulo ainda não criada (banco novo)
        logger.debug("desligamento: %s", e)
        return pd.DataFrame()


def pendencias(nome: str) -> dict[str, pd.DataFrame]:
    """{"epi", "uniforme", "ferramenta"} — o que o funcionário ainda tem em mãos."""
    with get_connection() as conn:
        return {
            "epi": _df(conn,
                       "SELECT e.id, COALESCE(p.nome, 'EPI') AS item, e.quantidade, e.data_entrega "
                       "FROM entrega_epi e LEFT JOIN epis p ON p.id = e.epi_id "
                       "WHERE e.funcionario = ? AND COALESCE(e.devolvido, 0) = 0 ORDER BY e.data_entrega",
                       (nome,)),
            "uniforme": _df(conn,
                            "SELECT e.id, COALESCE(u.nome, 'Uniforme') AS item, e.quantidade, e.data_entrega "
                            "FROM entrega_uniforme e LEFT JOIN catalogo_uniformes u ON u.id = e.uniforme_id "
                            "WHERE e.funcionario = ? AND COALESCE(e.devolvido, 0) = 0 ORDER BY e.data_entrega",
                            (nome,)),
            "ferramenta": _df(conn,
                              "SELECT id, numero, tipo, COALESCE(marca, '') AS marca FROM ferramentas "
                              "WHERE funcionario_atual = ? ORDER BY numero",
                              (nome,)),
        }


_MODULOS = (("🔧 Peças", "modulos.mecanica.integracao"),
            ("⛽ Abastecimento", "modulos.abastecimento.integracao"))


def pendencias_modulos(nome: str) -> dict[str, list[str]]:
    """{"🔧 Peças": ["O.S. ... em aberto"], ...} — o que o funcionário tem nos módulos de estoque.
    Módulo sem banco ou fora do ar fica de fora (o desligamento não depende disso)."""
    import importlib
    achados = {}
    for rotulo, pacote in _MODULOS:
        try:
            itens = importlib.import_module(pacote).pendencias_funcionario(nome)
        except Exception as e:
            logger.warning("desligamento: %s indisponível: %s", rotulo, e)
            continue
        if itens:
            achados[rotulo] = itens
    return achados


def devolver(tipo: str, reg_id: int, motivo: str = "Desligamento") -> None:
    """Registra a devolução e repõe o estoque (mesma regra das telas de EPI/Uniformes/Ferramentas)."""
    hoje = str(date.today())
    if tipo == "ferramenta":
        try:
            from utils.ferramentas import devolver_ferramenta
        except ImportError:
            from ferramentas import devolver_ferramenta
        devolver_ferramenta(int(reg_id), "Boa", hoje, motivo)
        return
    with get_connection() as conn:
        if tipo == "epi":
            reg = conn.execute("SELECT epi_id, quantidade FROM entrega_epi WHERE id = ? AND COALESCE(devolvido, 0) = 0",
                               (int(reg_id),)).fetchone()
            if not reg:
                return
            conn.execute("UPDATE entrega_epi SET devolvido = 1, data_devolucao = ?, motivo_troca = ? WHERE id = ?",
                         (hoje, motivo, int(reg_id)))
            conn.execute("UPDATE epis SET estoque = estoque + ?, updated_at = datetime('now','localtime') WHERE id = ?",
                         (reg[1] or 0, reg[0]))
        elif tipo == "uniforme":
            reg = conn.execute("SELECT uniforme_id, quantidade FROM entrega_uniforme "
                               "WHERE id = ? AND COALESCE(devolvido, 0) = 0", (int(reg_id),)).fetchone()
            if not reg:
                return
            conn.execute("UPDATE entrega_uniforme SET devolvido = 1, data_devolucao = ?, "
                         "observacao = COALESCE(observacao, '') || ' | Dev.: ' || ? WHERE id = ?",
                         (hoje, motivo, int(reg_id)))
            conn.execute("UPDATE catalogo_uniformes SET estoque = estoque + ?, "
                         "updated_at = datetime('now','localtime') WHERE id = ?", (reg[1] or 0, reg[0]))
        else:
            raise ValueError(f"Tipo de pendência desconhecido: {tipo}")


def efetivar(nome: str, data_desligamento: date, motivo: str, usuario: str = "",
             agendar_demissional: bool = False) -> None:
    """Grava o desligamento no cadastro. Levanta ValueError se não fizer sentido."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT data_admissao, COALESCE(status, '') FROM funcionarios WHERE nome = ?", (nome,)
        ).fetchone()
        if not row:
            raise ValueError("Funcionário não encontrado.")
        if str(row[1]).strip().upper() in ("DEMITIDO", "INATIVO"):
            raise ValueError(f"{nome} já está desligado(a).")
        if row[0] and str(data_desligamento) < str(row[0])[:10]:
            raise ValueError("A data de desligamento é antes da admissão.")
        conn.execute(
            "UPDATE funcionarios SET status = 'DEMITIDO', data_demissao = ?, motivo_saida = ?, "
            "updated_at = datetime('now','localtime') WHERE nome = ?",
            (str(data_desligamento), motivo, nome),
        )
    if _audit:
        try:
            _audit.registrar_edicao("funcionarios", 0, {"nome": nome, "status": row[1]},
                                    {"status": "DEMITIDO", "data_demissao": str(data_desligamento), "motivo": motivo})
        except Exception:
            logger.warning("auditoria não registrada (funcionarios)", exc_info=True)
    try:
        try:
            from utils.cache import invalidar
        except ImportError:
            from cache import invalidar
        invalidar("funcionarios")
    except Exception:
        pass
    if agendar_demissional:
        try:
            try:
                from utils.agenda_exames import agendar_exame
            except ImportError:
                from agenda_exames import agendar_exame
            agendar_exame(nome, "demissional", str(data_desligamento), "", "Desligamento", usuario)
        except Exception as e:
            logger.warning("desligamento: exame demissional não agendado: %s", e)
    try:
        try:
            from utils.webhooks import disparar
        except ImportError:
            from webhooks import disparar
        disparar("funcionario.desligado", {"nome": nome, "data_demissao": str(data_desligamento), "motivo": motivo})
    except Exception as e:
        logger.debug("desligamento: webhook: %s", e)


def aba_desligamento() -> None:
    """Facade — implementação em utils/desligamento_ui.py."""
    try:
        from utils.desligamento_ui import aba_desligamento as _fn
    except ImportError:
        from desligamento_ui import aba_desligamento as _fn
    _fn()
