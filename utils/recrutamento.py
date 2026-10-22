# -*- coding: utf-8 -*-
"""
utils/recrutamento.py — Vagas, candidatos e contratação (inclui safristas)
==========================================================================
Fluxo: vaga aberta → candidatos (inscrito → entrevista → aprovado | reprovado) →
"Contratar" cria o funcionário no cadastro (status Ativo), o checklist de onboarding e
dispara o webhook funcionario.admitido. Para safra, "Contratar aprovados" faz o lote todo.
A tela fica em utils/recrutamento_ui.py.
"""
from __future__ import annotations

import logging
import re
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

ETAPAS: dict[str, str] = {
    "inscrito":   "📝 Inscrito",
    "entrevista": "🗣️ Entrevista",
    "aprovado":   "✅ Aprovado",
    "reprovado":  "❌ Reprovado",
    "contratado": "🤝 Contratado",
}

# Mesmas chaves do Contrato PDF (utils/contrato_pdf._TIPOS_CONTRATO)
TIPOS_CONTRATO: dict[str, str] = {
    "clt_indeterminado": "Prazo indeterminado",
    "clt_experiencia":   "Experiência (90 dias)",
    "clt_determinado":   "Prazo determinado",
    "rural_safra":       "Safra (Lei 5.889/73)",
}


def _df(cur) -> pd.DataFrame:
    return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])


# ─── Vagas ────────────────────────────────────────────────────────────────────

def criar_vaga(titulo: str, funcao: str, equipe: str = "", quantidade: int = 1,
               tipo_contrato: str = "clt_indeterminado", safra: str = "", salario: float = 0.0,
               observacao: str = "") -> int:
    if not titulo.strip() or not funcao.strip():
        raise ValueError("Informe o título e a função da vaga.")
    if tipo_contrato not in TIPOS_CONTRATO:
        raise ValueError("Tipo de contrato inválido.")
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO recrutamento_vagas (titulo, funcao, equipe, quantidade, tipo_contrato, safra, salario, observacao) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (titulo.strip(), funcao.strip().upper(), equipe.strip().upper(), max(1, int(quantidade)),
             tipo_contrato, safra.strip(), float(salario or 0), observacao.strip()),
        )
        return int(cur.lastrowid or 0)


def listar_vagas(apenas_abertas: bool = False) -> pd.DataFrame:
    sql = ("SELECT v.*, "
           "(SELECT COUNT(*) FROM recrutamento_candidatos c WHERE c.vaga_id = v.id) AS candidatos, "
           "(SELECT COUNT(*) FROM recrutamento_candidatos c WHERE c.vaga_id = v.id AND c.etapa = 'contratado') AS contratados "
           "FROM recrutamento_vagas v")
    if apenas_abertas:
        sql += " WHERE v.status = 'aberta'"
    sql += " ORDER BY v.status, v.id DESC"
    with get_connection() as conn:
        return _df(conn.execute(sql))


def encerrar_vaga(vaga_id: int, reabrir: bool = False) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE recrutamento_vagas SET status = ? WHERE id = ?",
                     ("aberta" if reabrir else "encerrada", int(vaga_id)))


def _vaga(conn, vaga_id: int) -> dict:
    cur = conn.execute("SELECT * FROM recrutamento_vagas WHERE id = ?", (int(vaga_id),))
    row = cur.fetchone()
    if not row:
        raise ValueError("Vaga não encontrada.")
    return dict(zip([d[0] for d in cur.description], row))


# ─── Candidatos ───────────────────────────────────────────────────────────────

def _cifrar(cpf: str) -> str | None:
    digitos = re.sub(r"\D", "", cpf or "")
    if not digitos:
        return None
    try:
        from utils.cpf_cripto import validar_cpf_formato as validar_cpf, cifrar_cpf
    except ImportError:
        from cpf_cripto import validar_cpf_formato as validar_cpf, cifrar_cpf
    if not validar_cpf(digitos):
        raise ValueError("CPF inválido.")
    return cifrar_cpf(digitos)


def adicionar_candidato(vaga_id: int, nome: str, cpf: str = "", telefone: str = "",
                        cidade: str = "", observacao: str = "") -> int:
    if not nome.strip():
        raise ValueError("Informe o nome do candidato.")
    cpf_c = _cifrar(cpf)
    with get_connection() as conn:
        _vaga(conn, vaga_id)
        cur = conn.execute(
            "INSERT INTO recrutamento_candidatos (vaga_id, nome, cpf, telefone, cidade, observacao) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (int(vaga_id), nome.strip().upper(), cpf_c, re.sub(r"\D", "", telefone or ""),
             cidade.strip(), observacao.strip()),
        )
        return int(cur.lastrowid or 0)


def listar_candidatos(vaga_id: int) -> pd.DataFrame:
    with get_connection() as conn:
        return _df(conn.execute(
            "SELECT id, nome, telefone, cidade, etapa, observacao, contratado_em, criado_em "
            "FROM recrutamento_candidatos WHERE vaga_id = ? ORDER BY nome", (int(vaga_id),)))


def mudar_etapa(candidato_id: int, etapa: str) -> None:
    if etapa not in ETAPAS or etapa == "contratado":
        raise ValueError("Etapa inválida (contratar é pelo botão Contratar).")
    with get_connection() as conn:
        conn.execute("UPDATE recrutamento_candidatos SET etapa = ? WHERE id = ? AND etapa != 'contratado'",
                     (etapa, int(candidato_id)))


def excluir_candidato(candidato_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM recrutamento_candidatos WHERE id = ? AND etapa != 'contratado'",
                     (int(candidato_id),))


# ─── Contratação ──────────────────────────────────────────────────────────────

def contratar(candidato_id: int, data_admissao: date, usuario: str = "") -> str:
    """Cria o funcionário a partir do candidato aprovado. Devolve o nome cadastrado."""
    with get_connection() as conn:
        cur = conn.execute("SELECT * FROM recrutamento_candidatos WHERE id = ?", (int(candidato_id),))
        row = cur.fetchone()
        if not row:
            raise ValueError("Candidato não encontrado.")
        cand = dict(zip([d[0] for d in cur.description], row))
        if cand["etapa"] != "aprovado":
            raise ValueError(f"{cand['nome']} não está aprovado(a).")
        vaga = _vaga(conn, cand["vaga_id"])
        if conn.execute("SELECT 1 FROM funcionarios WHERE UPPER(TRIM(nome)) = ? LIMIT 1",
                        (cand["nome"],)).fetchone():
            raise ValueError(f"Já existe um funcionário chamado {cand['nome']} no cadastro.")
        conn.execute(
            "INSERT INTO funcionarios (nome, funcao, equipe, salario_base, data_admissao, data_inicio_escala, "
            "cpf, telefone, tipo_contrato, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Ativo')",
            (cand["nome"], vaga["funcao"], vaga["equipe"], float(vaga["salario"] or 0),
             str(data_admissao), str(data_admissao), cand["cpf"], cand["telefone"] or None,
             vaga["tipo_contrato"]),
        )
        conn.execute("UPDATE recrutamento_candidatos SET etapa = 'contratado', contratado_em = ? WHERE id = ?",
                     (str(data_admissao), int(candidato_id)))
    _depois_de_contratar(cand["nome"], vaga, data_admissao, usuario)
    return cand["nome"]


def contratar_aprovados(vaga_id: int, data_admissao: date, usuario: str = "") -> tuple[list[str], list[str]]:
    """Contrata todos os aprovados da vaga (safra). Devolve (contratados, erros)."""
    with get_connection() as conn:
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM recrutamento_candidatos WHERE vaga_id = ? AND etapa = 'aprovado' ORDER BY nome",
            (int(vaga_id),)).fetchall()]
    ok, erros = [], []
    for cid in ids:
        try:
            ok.append(contratar(cid, data_admissao, usuario))
        except Exception as e:
            erros.append(str(e))
    return ok, erros


def _depois_de_contratar(nome: str, vaga: dict, data_admissao: date, usuario: str) -> None:
    """Cache, auditoria, onboarding e webhook — nada disso pode desfazer a contratação."""
    try:
        try:
            from utils.cache import invalidar
        except ImportError:
            from cache import invalidar
        invalidar("funcionarios")
    except Exception:
        pass
    if _audit:
        try:
            _audit.registrar_criacao("funcionarios", 0, {"nome": nome, "funcao": vaga["funcao"],
                                                         "origem": f"Recrutamento — vaga #{vaga['id']}"})
        except Exception:
            logger.warning("auditoria não registrada (funcionarios)", exc_info=True)
    try:
        try:
            from utils.onboarding import criar_checklist
        except ImportError:
            from onboarding import criar_checklist
        criar_checklist(nome)
    except Exception as e:
        logger.debug("recrutamento: onboarding: %s", e)
    try:
        try:
            from utils.webhooks import disparar
        except ImportError:
            from webhooks import disparar
        disparar("funcionario.admitido", {"nome": nome, "funcao": vaga["funcao"], "equipe": vaga["equipe"],
                                          "data_admissao": str(data_admissao), "origem": "recrutamento"})
    except Exception as e:
        logger.debug("recrutamento: webhook: %s", e)


def aba_recrutamento() -> None:
    """Facade — implementação em utils/recrutamento_ui.py."""
    try:
        from utils.recrutamento_ui import aba_recrutamento as _fn
    except ImportError:
        from recrutamento_ui import aba_recrutamento as _fn
    _fn()
