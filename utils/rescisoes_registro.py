# -*- coding: utf-8 -*-
"""
rescisoes_registro.py — Rescisões registradas (aba 📜 da Calculadora de Rescisão).

  • registrar_rescisao(nome, resultado) — guarda o cálculo de calcular_rescisao()
  • listar_rescisoes() / resultado_salvo(id) — para a lista e para reemitir o TRCT
  • situacao_prazo(prazo, pago_em) — 10 dias para pagar (CLT art. 477, §6º); depois,
    multa de um salário (§8º)
  • secao_rescisoes_registradas() — a tela

Tabela `rescisoes` criada pela migração 4.19.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.calculos_trabalhistas import descricao_aviso, _TIPOS_DEMISSAO
except ImportError:
    from calculos_trabalhistas import descricao_aviso, _TIPOS_DEMISSAO

logger = logging.getLogger(__name__)

# Campos de data do resultado (viram texto no JSON e voltam a ser date ao ler)
_DATAS = ("admissao", "demissao", "data_projetada", "prazo_pagamento", "data_fim_contrato")


def _json(resultado: dict) -> str:
    return json.dumps(resultado, default=lambda v: v.isoformat() if isinstance(v, date) else str(v),
                      ensure_ascii=False)


def registrar_rescisao(nome: str, resultado: dict, usuario: str = "") -> int:
    r = resultado
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO rescisoes (funcionario, tipo, data_demissao, aviso, total_bruto, total_liquido, "
            "prazo_pagamento, dados_json, registrado_por) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nome, r["tipo_demissao"], str(r["demissao"]), descricao_aviso(r), float(r["total_bruto"]),
             float(r["total_liquido"]), str(r["prazo_pagamento"]), _json(r), usuario),
        )
        return int(cur.lastrowid)


def listar_rescisoes() -> pd.DataFrame:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT id, funcionario, tipo, data_demissao, aviso, total_bruto, total_liquido, "
            "prazo_pagamento, pago_em, observacao FROM rescisoes ORDER BY data_demissao DESC, id DESC")
        return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])


def resultado_salvo(rescisao_id: int) -> Optional[dict]:
    """O dict de calcular_rescisao() gravado, com as datas de volta como date."""
    with get_connection() as conn:
        row = conn.execute("SELECT dados_json FROM rescisoes WHERE id = ?", (int(rescisao_id),)).fetchone()
    if not row:
        return None
    r = json.loads(row[0] or "{}")
    for k in _DATAS:
        if r.get(k):
            r[k] = date.fromisoformat(str(r[k])[:10])
    return r


def situacao_prazo(prazo, pago_em=None, hoje: Optional[date] = None) -> str:
    hoje = hoje or date.today()
    prazo_d = date.fromisoformat(str(prazo)[:10])
    if pago_em:
        pago_d = date.fromisoformat(str(pago_em)[:10])
        return "✅ Paga no prazo" if pago_d <= prazo_d else "🟠 Paga com atraso (multa art. 477, §8º)"
    if hoje > prazo_d:
        return "🔴 Atrasada — multa de um salário (art. 477, §8º)"
    faltam = (prazo_d - hoje).days
    return "🟡 Vence hoje" if faltam == 0 else f"🟡 Faltam {faltam} dia(s)"


def _brl(v) -> str:
    return f"R$ {float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _br(v) -> str:
    try:
        return date.fromisoformat(str(v)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return ""


def secao_rescisoes_registradas() -> None:
    try:
        df = listar_rescisoes()
    except Exception as e:  # tabela ainda não criada (banco antigo)
        logger.warning("rescisoes: %s", e)
        st.info("Nenhuma rescisão registrada ainda.")
        return
    if df.empty:
        st.info("Nenhuma rescisão registrada ainda. Depois de calcular, clique em **💾 Registrar esta rescisão**.")
        return

    df["situacao"] = [situacao_prazo(p, g) for p, g in zip(df["prazo_pagamento"], df["pago_em"])]
    atrasadas = int(df["situacao"].str.startswith("🔴").sum())
    if atrasadas:
        st.error(f"🔴 {atrasadas} rescisão(ões) sem pagamento depois do prazo de 10 dias.")
    st.dataframe(pd.DataFrame({
        "Nº": df["id"], "Funcionário": df["funcionario"],
        "Tipo": df["tipo"].map(lambda t: _TIPOS_DEMISSAO.get(t, t)),
        "Demissão": df["data_demissao"].map(_br), "Aviso": df["aviso"],
        "Líquido": df["total_liquido"].map(_brl), "Pagar até": df["prazo_pagamento"].map(_br),
        "Pago em": df["pago_em"].map(lambda v: _br(v) if v else ""), "Situação": df["situacao"],
    }), width="stretch", hide_index=True)

    escolhida = st.selectbox(
        "Rescisão", df.to_dict("records"), index=None, key="resc_reg_sel",
        format_func=lambda r: f"Nº {r['id']} — {r['funcionario']} — {_br(r['data_demissao'])}",
        placeholder="Escolha para marcar como paga ou emitir o TRCT de novo")
    if escolhida:
        rid = int(escolhida["id"])
        c1, c2 = st.columns(2)
        with c1:
            if not escolhida["pago_em"]:
                pago = st.date_input("Pago em", value=date.today(), format="DD/MM/YYYY", key=f"resc_reg_pago_{rid}")
                if st.button("✅ Marcar como paga", key=f"resc_reg_pagar_{rid}"):
                    try:
                        from utils.registros_crud import atualizar_registro
                    except ImportError:
                        from registros_crud import atualizar_registro
                    if atualizar_registro("rescisoes", rid, {"pago_em": str(pago)}):
                        st.rerun()
                    st.error("❌ Não foi possível marcar como paga.")
        with c2:
            r = resultado_salvo(rid)
            if r:
                try:
                    try:
                        from utils.trct import gerar_trct
                        from utils.download_utils import botao_imprimir_pdf
                    except ImportError:
                        from trct import gerar_trct
                        from download_utils import botao_imprimir_pdf
                    pdf = gerar_trct(escolhida["funcionario"], r)
                    st.download_button("⬇️ TRCT desta rescisão (PDF)", data=pdf, mime="application/pdf",
                                       file_name=f"TRCT_{rid}_{escolhida['funcionario'].replace(' ', '_')}.pdf",
                                       key=f"resc_reg_trct_{rid}", width="stretch")
                    botao_imprimir_pdf(pdf)
                except Exception as e:
                    logger.warning("rescisoes: TRCT %s — %s", rid, e)
                    st.caption("⚠️ Não foi possível gerar o TRCT desta rescisão.")

    try:
        from utils.registros_crud import Campo, secao_editar_excluir
    except ImportError:
        from registros_crud import Campo, secao_editar_excluir
    secao_editar_excluir(
        df, "rescisoes",
        rotulo=lambda r: f"Nº {r['id']} — {r['funcionario']} — {_br(r['data_demissao'])}",
        campos=[Campo("pago_em", "Pago em", "data"), Campo("observacao", "Observação", "area")],
        key="resc_reg", titulo="✏️ Corrigir ou excluir uma rescisão registrada",
    )
