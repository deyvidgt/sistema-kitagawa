# -*- coding: utf-8 -*-
"""
registros_crud.py — Editar, excluir e anular registros das telas de cadastro.

Várias telas só deixavam lançar: um registro errado ficava para sempre.
Aqui fica o caminho comum para corrigir:

  • atualizar_registro / excluir_registro / anular_registro — por id, com
    _validar_identificador nos nomes e o antes/depois gravado na auditoria;
  • secao_editar_excluir(...) — expander "✏️ Editar ou excluir" para pôr
    embaixo da listagem: escolhe o registro, mostra o formulário preenchido
    e exclui com a confirmação padrão (aviso + caixa + botão).

Os campos do formulário vêm de uma lista de Campo(coluna, rotulo, tipo, ...).
Datas ficam gravadas como texto AAAA-MM-DD, como no resto do sistema.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Optional

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

try:
    from utils.db import get_connection, _validar_identificador
except ImportError:
    from db import get_connection, _validar_identificador

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None


# ── Banco ─────────────────────────────────────────────────────────────────────

def _linha(conn, tabela: str, registro_id: int) -> Optional[dict]:
    # libsql (Turso) não tem row_factory: monta o dict pelo cursor.description
    cur = conn.execute(f"SELECT * FROM {tabela} WHERE id=?", (registro_id,))
    row = cur.fetchone()
    if row is None:
        return None
    return {d[0]: v for d, v in zip(cur.description, row) if not isinstance(v, (bytes, bytearray, memoryview))}


def atualizar_registro(tabela: str, registro_id: int, campos: dict) -> bool:
    """UPDATE tabela SET campos WHERE id=registro_id. True se gravou."""
    if not campos:
        return True
    _validar_identificador(tabela, "tabela")
    for col in campos:
        _validar_identificador(col, "coluna")
    sets = ", ".join(f"{c}=?" for c in campos)
    try:
        with get_connection() as conn:
            antes = _linha(conn, tabela, registro_id)
            if antes is None:
                return False
            conn.execute(f"UPDATE {tabela} SET {sets} WHERE id=?", (*campos.values(), registro_id))
        if _audit:
            _audit.registrar_edicao(tabela, registro_id, {c: antes.get(c) for c in campos}, dict(campos))
        return True
    except Exception as e:
        logger.exception("registros_crud: erro ao atualizar %s #%s: %s", tabela, registro_id, e)
        return False


def excluir_registro(tabela: str, registro_id: int,
                     dependentes: Optional[list[tuple[str, str]]] = None) -> bool:
    """DELETE FROM tabela WHERE id=registro_id. True se apagou.

    dependentes: [(tabela_filha, coluna_fk)] apagados antes, na mesma conexão
    (ex.: as ações de um PDI) — senão a FK impede a exclusão."""
    _validar_identificador(tabela, "tabela")
    for t, c in dependentes or []:
        _validar_identificador(t, "tabela")
        _validar_identificador(c, "coluna")
    try:
        with get_connection() as conn:
            antes = _linha(conn, tabela, registro_id)
            if antes is None:
                return False
            for t, c in dependentes or []:
                conn.execute(f"DELETE FROM {t} WHERE {c}=?", (registro_id,))
            conn.execute(f"DELETE FROM {tabela} WHERE id=?", (registro_id,))
        if _audit:
            _audit.registrar_exclusao(tabela, registro_id, antes)
        return True
    except Exception as e:
        logger.exception("registros_crud: erro ao excluir %s #%s: %s", tabela, registro_id, e)
        return False


def anular_registro(tabela: str, registro_id: int, motivo: str,
                    col_status: str = "status", col_obs: str = "observacao",
                    valor_anulado: str = "Anulada") -> bool:
    """Documento legal não se apaga: marca o status como anulado e acrescenta o motivo à observação."""
    _validar_identificador(tabela, "tabela")
    _validar_identificador(col_status, "coluna")
    _validar_identificador(col_obs, "coluna")
    try:
        with get_connection() as conn:
            antes = _linha(conn, tabela, registro_id)
        if antes is None:
            return False
        obs = (str(antes.get(col_obs) or "").strip() + "\n" if antes.get(col_obs) else "")
        obs += f"ANULADA em {date.today().strftime('%d/%m/%Y')}: {motivo.strip()}"
        return atualizar_registro(tabela, registro_id, {col_status: valor_anulado, col_obs: obs})
    except Exception as e:
        logger.exception("registros_crud: erro ao anular %s #%s: %s", tabela, registro_id, e)
        return False


# ── Interface ─────────────────────────────────────────────────────────────────

@dataclass
class Campo:
    """Um campo do formulário de edição.

    tipo: "texto" | "area" | "data" | "numero" | "inteiro" | "opcoes" | "sim_nao" | "hora"
          | "lista" (várias opções, gravadas como lista JSON)
    """
    coluna: str
    rotulo: str
    tipo: str = "texto"
    opcoes: list = field(default_factory=list)
    obrigatorio: bool = False
    rotulos: dict = field(default_factory=dict)  # opções: valor gravado → texto na tela


def _para_data(valor) -> Optional[date]:
    texto = str(valor or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, fmt).date()
        except ValueError:
            continue
    return None


def _num(valor, padrao=0.0) -> float:
    try:
        v = float(valor)
        return padrao if pd.isna(v) else v
    except (TypeError, ValueError):
        return padrao


def _widget(c: Campo, atual: Any, key: str):
    if c.tipo == "area":
        return st.text_area(c.rotulo, value=str(atual or ""), height=80, key=key)
    if c.tipo == "data":
        d = _para_data(atual)
        v = st.date_input(c.rotulo, value=d, format="DD/MM/YYYY", key=key)
        return v.isoformat() if v else ""
    if c.tipo == "numero":
        return st.number_input(c.rotulo, value=_num(atual), step=0.1, format="%.2f", key=key)
    if c.tipo == "inteiro":
        return int(st.number_input(c.rotulo, value=int(_num(atual)), step=1, key=key))
    if c.tipo == "opcoes":
        opcoes = list(c.opcoes)
        if atual not in opcoes and atual not in (None, ""):
            opcoes = [atual] + opcoes
        idx = opcoes.index(atual) if atual in opcoes else 0
        return st.selectbox(c.rotulo, opcoes, index=idx, key=key,
                            format_func=lambda v: c.rotulos.get(v, v))
    if c.tipo == "sim_nao":
        return 1 if st.checkbox(c.rotulo, value=bool(_num(atual)), key=key) else 0
    if c.tipo == "lista":
        try:
            marcados = json.loads(atual) if atual else []
        except (TypeError, ValueError):
            marcados = []
        opcoes = list(dict.fromkeys(list(c.opcoes) + list(marcados)))
        return json.dumps(st.multiselect(c.rotulo, opcoes, default=marcados, key=key,
                                         placeholder="Escolha uma ou mais opções"), ensure_ascii=False)
    if c.tipo == "hora":
        return st.text_input(c.rotulo, value=str(atual or ""), placeholder="HH:MM", key=key).strip()
    return st.text_input(c.rotulo, value="" if atual is None or (isinstance(atual, float) and pd.isna(atual))
                         else str(atual), key=key).strip()


def secao_editar_excluir(
    df: pd.DataFrame,
    tabela: str,
    rotulo: Callable[[dict], str],
    campos: list[Campo],
    key: str,
    permitir_excluir: bool = True,
    anular: bool = False,
    col_status: str = "status",
    col_obs: str = "observacao",
    valor_anulado: str = "Anulada",
    ao_mudar: Optional[Callable[[], None]] = None,
    ao_salvar: Optional[Callable[[int], None]] = None,
    pode_excluir: Optional[Callable[[dict], Optional[str]]] = None,
    dependentes: Optional[list[tuple[str, str]]] = None,
    titulo: str = "✏️ Editar ou excluir um registro",
) -> None:
    """Expander com edição (e exclusão ou anulação) de um registro de `df` (precisa da coluna id).

    anular=True troca o Excluir por "Anular com motivo" (documento legal: o registro fica).
    ao_mudar: chamada depois de salvar/excluir (ex.: limpar cache) — antes do st.rerun().
    ao_salvar: chamada com o id depois de salvar (ex.: recalcular campos derivados).
    pode_excluir: recebe o registro e devolve o motivo para NÃO excluir (ou None se pode).
    """
    if df is None or df.empty or "id" not in df.columns:
        return
    registros = df.to_dict("records")
    with st.expander(titulo):
        escolhido = st.selectbox(
            "Registro", registros, format_func=rotulo, key=f"{key}_crud_sel",
            index=None, placeholder="Escolha o registro para corrigir",
        )
        if not escolhido:
            return
        rid = int(escolhido["id"])

        with st.form(f"{key}_crud_form_{rid}"):
            novos = {}
            cols = st.columns(2)
            for i, c in enumerate(campos):
                with cols[i % 2] if c.tipo != "area" else st.container():
                    novos[c.coluna] = _widget(c, escolhido.get(c.coluna), f"{key}_crud_{c.coluna}_{rid}")
            salvar = st.form_submit_button("💾 Salvar alterações", type="primary")
        if salvar:
            faltando = [c.rotulo for c in campos if c.obrigatorio and novos.get(c.coluna) in ("", None)]
            if faltando:
                st.error(f"❌ Preencha: {', '.join(faltando)}.")
            else:
                mudou = {k: v for k, v in novos.items() if v != escolhido.get(k)}
                if not mudou:
                    st.info("Nada foi alterado.")
                elif atualizar_registro(tabela, rid, mudou):
                    if ao_salvar:
                        ao_salvar(rid)
                    if ao_mudar:
                        ao_mudar()
                    st.toast("✅ Alterações salvas.", icon="💾")
                    st.session_state.pop(f"{key}_crud_sel", None)
                    st.rerun()
                else:
                    st.error("❌ Não foi possível salvar as alterações.")

        st.markdown("---")
        if anular:
            if str(escolhido.get(col_status) or "") == valor_anulado:
                st.caption("Este registro já está anulado.")
                return
            st.caption(f"Documento legal não é apagado: fica marcado como **{valor_anulado}**, com o motivo.")
            motivo = st.text_input("Motivo da anulação", key=f"{key}_crud_motivo_{rid}")
            conf = st.checkbox("Confirmar anulação deste registro", key=f"{key}_crud_conf_{rid}")
            if st.button("🚫 Anular", key=f"{key}_crud_anular_{rid}", type="secondary",
                         disabled=not (conf and motivo.strip())):
                if anular_registro(tabela, rid, motivo, col_status, col_obs, valor_anulado):
                    if ao_mudar:
                        ao_mudar()
                    st.toast("Registro anulado.", icon="🚫")
                    st.session_state.pop(f"{key}_crud_sel", None)
                    st.rerun()
                else:
                    st.error("❌ Não foi possível anular.")
        elif permitir_excluir:
            bloqueio = pode_excluir(escolhido) if pode_excluir else None
            if bloqueio:
                st.info(f"🗑️ Não dá para excluir: {bloqueio}")
                return
            st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
            conf = st.checkbox("Confirmar exclusão deste registro", key=f"{key}_crud_conf_{rid}")
            if st.button("🗑️ Excluir", key=f"{key}_crud_excluir_{rid}", type="secondary", disabled=not conf):
                if excluir_registro(tabela, rid, dependentes):
                    if ao_mudar:
                        ao_mudar()
                    st.toast("Registro excluído.", icon="🗑️")
                    st.session_state.pop(f"{key}_crud_sel", None)
                    st.rerun()
                else:
                    st.error("❌ Não foi possível excluir.")
