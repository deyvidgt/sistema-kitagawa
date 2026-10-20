# -*- coding: utf-8 -*-
"""
utils/afastamentos.py
=====================
Afastamentos INSS, Maternidade e Paternidade.

Tabela: afastamentos_inss
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.calculos_trabalhistas import calcular_inss
    from utils.constantes_trabalhistas import SALARIO_MINIMO
except ImportError:
    try:
        from calculos_trabalhistas import calcular_inss
        from constantes_trabalhistas import SALARIO_MINIMO
    except ImportError:
        SALARIO_MINIMO = 1621.0
        def calcular_inss(salario): return salario * 0.09

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl_btn
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl_btn = st.download_button


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

TIPOS_AFASTAMENTO = [
    "Auxílio-Doença (B31)",
    "Auxílio-Doença por Acidente de Trabalho (B91)",
    "Aposentadoria por Invalidez (B32)",
    "Licença Maternidade (B71)",
    "Licença Paternidade",
    "Licença Adoção",
    "Acidente de Trabalho sem afastamento",
    "Gestação confirmada (estabilidade)",
]

# Não é afastamento: registra a gravidez (início = confirmação, fim = parto previsto) para
# a estabilidade valer desde já (ADCT art. 10, II, b), antes da licença-maternidade.
TIPO_GESTACAO = "Gestação confirmada (estabilidade)"

STATUS_AFASTAMENTO = {
    "em_andamento": "🔵 Em Andamento",
    "encerrado": "✅ Encerrado",
    "prorrogado": "🔄 Prorrogado",
    "indeferido": "❌ Indeferido",
}

# Durações legais (dias) por tipo
_DURACOES_LEGAIS = {
    "Licença Maternidade (B71)": 120,
    "Licença Paternidade": 5,
    "Licença Adoção": 120,
    "Auxílio-Doença (B31)": 15,       # primeiros 15 dias = empresa
    "Auxílio-Doença por Acidente de Trabalho (B91)": 0,
}

# Dias pagos pela empresa (antes do INSS assumir)
_DIAS_EMPRESA = {
    "Auxílio-Doença (B31)": 15,
    "Auxílio-Doença por Acidente de Trabalho (B91)": 0,
    "Licença Maternidade (B71)": 120,
    "Licença Paternidade": 5,
    "Licença Adoção": 120,
}


# ─── Cálculos ─────────────────────────────────────────────────────────────────

def calcular_beneficio(tipo: str, salario: float, dias: int) -> dict:
    """
    Estimativa do benefício INSS.
    Para B31/B91: INSS paga 91% do salário de benefício após carência.
    Maternidade: 100% da média dos últimos 12 meses.
    """
    salario = max(salario, SALARIO_MINIMO)
    eh_mat = "Maternidade" in tipo or "Adoção" in tipo
    eh_pat = "Paternidade" in tipo

    if eh_mat:
        bruto_mensal = salario
        desconto_inss = calcular_inss(bruto_mensal)
        liquido_mensal = bruto_mensal - desconto_inss
        meses = dias / 30
        return {
            "responsavel": "Empresa (depois reembolso INSS)" if eh_mat else "Empresa",
            "bruto_mensal": bruto_mensal,
            "desconto_inss": desconto_inss,
            "liquido_mensal": liquido_mensal,
            "total_estimado": liquido_mensal * meses,
            "obs": f"Licença de {dias} dias. Empresa paga e reembolsa via eSocial.",
        }
    if eh_pat:
        return {
            "responsavel": "Empresa",
            "bruto_mensal": salario,
            "desconto_inss": 0.0,
            "liquido_mensal": salario,
            "total_estimado": salario / 30 * dias,
            "obs": "Licença paternidade: 5 dias (CLT) + até 20 dias se empresa aderiu ao PL.",
        }

    # Auxílio-doença: 91% do salário de benefício (mínimo: salário mínimo)
    salario_beneficio = max(salario * 0.91, SALARIO_MINIMO)
    dias_empresa = _DIAS_EMPRESA.get(tipo, 15)
    dias_inss = max(0, dias - dias_empresa)
    return {
        "responsavel": f"Empresa ({dias_empresa} dias) + INSS ({dias_inss} dias)",
        "bruto_mensal": salario_beneficio,
        "desconto_inss": 0.0,  # benefício INSS não sofre desconto de contrib.
        "liquido_mensal": salario_beneficio,
        "total_estimado": salario / 30 * dias_empresa + salario_beneficio / 30 * dias_inss,
        "obs": f"Primeiros {dias_empresa} dias: empresa paga salário normal. "
               f"A partir do {dias_empresa+1}º dia: INSS assume (91% do salário).",
    }


# ─── Estabilidade provisória ────────────────────────────────────────────────

def _data_iso(valor) -> Optional[date]:
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def estabilidades(ref: date, funcionario: str = "") -> list[dict]:
    """Estabilidades em vigor na data `ref`, pelos afastamentos registrados:
    gestação/licença-maternidade/adoção → até 5 meses após o parto (ADCT art. 10, II, b; CLT art.
    391-A); auxílio-doença acidentário (B91) → 12 meses após a alta (Lei 8.213/91 art. 118).
    Cada item: {funcionario, motivo, ate (date | None = sem data de fim), base_legal}."""
    try:
        from dateutil.relativedelta import relativedelta
        sql = ("SELECT funcionario, tipo, data_inicio, data_fim, status FROM afastamentos_inss "
               "WHERE status != 'indeferido'")
        params: list = []
        if funcionario:
            sql += " AND funcionario = ?"
            params.append(funcionario)
        with get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as e:
        logger.warning("afastamentos.estabilidades: %s", e)
        return []

    itens = []
    for func, tipo, ini, fim, status in rows:
        d_ini, d_fim = _data_iso(ini), _data_iso(fim)
        if not d_ini or d_ini > ref:
            continue
        if tipo == TIPO_GESTACAO:
            ate = d_fim + relativedelta(months=5) if d_fim else None
            motivo, base = "Gestante (parto previsto + 5 meses)", "ADCT art. 10, II, b"
        elif tipo in ("Licença Maternidade (B71)", "Licença Adoção"):
            ate = d_ini + relativedelta(months=5)
            motivo, base = f"{tipo} (5 meses após o início)", "ADCT art. 10, II, b; CLT art. 391-A"
        elif tipo == "Auxílio-Doença por Acidente de Trabalho (B91)":
            em_curso = status == "em_andamento" or not d_fim
            ate = None if em_curso else d_fim + relativedelta(months=12)
            motivo = "Acidente de trabalho (B91) — " + ("afastado" if em_curso else "12 meses após a alta")
            base = "Lei 8.213/91 art. 118"
        else:
            continue
        if ate is None or ate >= ref:
            itens.append({"funcionario": func, "motivo": motivo, "ate": ate, "base_legal": base})
    return sorted(itens, key=lambda i: (i["funcionario"], i["ate"] or date.max))


def _tab_estabilidades() -> None:
    st.markdown("**🛡️ Estabilidades em vigor**")
    st.caption("Quem está aqui não pode ser demitido sem justa causa até a data indicada. "
               "Para gestante, registre a gravidez como **Gestação confirmada** assim que souber.")
    itens = estabilidades(date.today())
    if not itens:
        st.caption("Nenhuma estabilidade em vigor.")
        return
    st.dataframe(pd.DataFrame([{
        "Funcionário": i["funcionario"], "Motivo": i["motivo"],
        "Estável até": i["ate"].strftime("%d/%m/%Y") if i["ate"] else "enquanto durar",
        "Base legal": i["base_legal"]} for i in itens]), width="stretch", hide_index=True)


# ─── DB ──────────────────────────────────────────────────────────────────────

def registrar_afastamento(dados: dict) -> int:
    sql = """
        INSERT INTO afastamentos_inss (
            funcionario, cargo, setor, tipo, cid, data_inicio, data_fim,
            dias_afastamento, protocolo_inss, status, motivo,
            salario_base, registrado_por, observacoes
        ) VALUES (
            :funcionario, :cargo, :setor, :tipo, :cid, :data_inicio, :data_fim,
            :dias_afastamento, :protocolo_inss, :status, :motivo,
            :salario_base, :registrado_por, :observacoes
        )
    """
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, dados)
            return cur.lastrowid
    except Exception as e:
        logger.error("afastamentos.registrar: %s", e)
        return -1


def listar_afastamentos(funcionario: str = "", tipo: str = "") -> pd.DataFrame:
    conds, params = ["1=1"], []
    if funcionario:
        conds.append("funcionario=?"); params.append(funcionario)
    if tipo:
        conds.append("tipo=?"); params.append(tipo)
    sql = f"""
        SELECT id, funcionario, tipo, cid, data_inicio, data_fim,
               dias_afastamento, protocolo_inss, status, criado_em
        FROM afastamentos_inss
        WHERE {' AND '.join(conds)}
        ORDER BY data_inicio DESC
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("afastamentos.listar: %s", e)
        return pd.DataFrame()


def obter_afastamento(af_id: int) -> Optional[dict]:
    try:
        with get_connection() as conn:
            cur = conn.execute("SELECT * FROM afastamentos_inss WHERE id=?", (af_id,))
            row = cur.fetchone()
            if row:
                return dict(zip([d[0] for d in cur.description], row))
    except Exception as e:
        logger.error("afastamentos.obter: %s", e)
    return None


def atualizar_status_afastamento(af_id: int, status: str, data_fim: str = "",
                                  protocolo: str = "") -> bool:
    try:
        with get_connection() as conn:
            if data_fim:
                conn.execute(
                    "UPDATE afastamentos_inss SET status=?, data_fim=?, protocolo_inss=? WHERE id=?",
                    (status, data_fim, protocolo, af_id)
                )
            else:
                conn.execute(
                    "UPDATE afastamentos_inss SET status=?, protocolo_inss=? WHERE id=?",
                    (status, protocolo, af_id)
                )
        return True
    except Exception as e:
        logger.error("afastamentos.atualizar: %s", e)
        return False


def recalcular_dias(af_id: int) -> None:
    """Depois de corrigir as datas: dias = fim − início + 1 (como no cadastro)."""
    try:
        with get_connection() as conn:
            row = conn.execute("SELECT data_inicio, data_fim FROM afastamentos_inss WHERE id=?",
                               (af_id,)).fetchone()
            if not row or not row[0] or not row[1]:
                return
            dias = (date.fromisoformat(str(row[1])[:10]) - date.fromisoformat(str(row[0])[:10])).days + 1
            conn.execute("UPDATE afastamentos_inss SET dias_afastamento=? WHERE id=?", (max(dias, 0), af_id))
    except Exception as e:
        logger.warning("afastamentos.recalcular_dias: %s", e)


def _buscar_func(nome: str) -> dict:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT cargo, setor, COALESCE(salario_base,0) FROM funcionarios WHERE nome=? LIMIT 1",
                (nome,)
            ).fetchone()
            if row:
                return {"cargo": row[0] or "", "setor": row[1] or "", "salario_base": row[2] or 0.0}
    except Exception as e:
        logger.warning("afastamentos.buscar_func: %s", e)
    return {"cargo": "", "setor": "", "salario_base": 0.0}


# ─── PDF ─────────────────────────────────────────────────────────────────────

def _gerar_atestado_afastamento(dados: dict) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado.")

    _MAP = {
        "ã":"a","â":"a","á":"a","à":"a","õ":"o","ô":"o","ó":"o","ê":"e","é":"e",
        "í":"i","ú":"u","ç":"c","Ã":"A","Â":"A","Á":"A","Õ":"O","Ô":"O","Ó":"O",
        "Ê":"E","É":"E","Í":"I","Ú":"U","Ç":"C","—":" - ","–":" - ",
    }
    def s(v) -> str:
        t = str(v) if v is not None else ""
        for a, b in _MAP.items(): t = t.replace(a, b)
        return t

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(20, 20, 20)
    pdf.add_page()
    W = 170

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(W, 10, "COMUNICADO DE AFASTAMENTO", align="C", ln=True)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(W, 7, s(dados.get("tipo", "")), align="C", ln=True)
    pdf.ln(4)
    pdf.set_line_width(0.5); pdf.line(20, pdf.get_y(), 190, pdf.get_y()); pdf.ln(6)

    pdf.set_font("Helvetica", "", 10)
    texto = (
        f"Comunicamos o afastamento do(a) colaborador(a):\n\n"
        f"Nome: {s(dados.get('funcionario',''))}     "
        f"Cargo: {s(dados.get('cargo',''))}     "
        f"Setor: {s(dados.get('setor',''))}\n\n"
        f"Tipo: {s(dados.get('tipo',''))}     CID: {s(dados.get('cid',''))}\n"
        f"Inicio: {s(dados.get('data_inicio',''))}     Fim previsto: {s(dados.get('data_fim',''))}\n"
        f"Dias: {s(dados.get('dias_afastamento',''))}     "
        f"Protocolo INSS: {s(dados.get('protocolo_inss',''))}\n\n"
        f"Motivo: {s(dados.get('motivo',''))}\n\n"
        f"Observacoes: {s(dados.get('observacoes',''))}\n\n"
        f"Data do registro: {datetime.now().strftime('%d/%m/%Y')}\n"
    )
    pdf.multi_cell(W, 6, texto)
    pdf.ln(8)
    y = pdf.get_y()
    pdf.line(20, y, 90, y); pdf.line(110, y, 190, y)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_xy(20, y+2); pdf.cell(70, 4, "Assinatura RH")
    pdf.set_xy(110, y+2); pdf.cell(80, 4, "Assinatura Funcionario / Responsavel")

    return bytes(pdf.output())


# ─── UI ──────────────────────────────────────────────────────────────────────

def _tab_novo() -> None:
    st.subheader("Registrar Afastamento")
    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo."); return

    c1, c2 = st.columns(2)
    func = c1.selectbox("Funcionário *", funcionarios, key="af_func")
    tipo = c2.selectbox("Tipo de Afastamento *", TIPOS_AFASTAMENTO, key="af_tipo")

    df_func = _buscar_func(func)
    ca, cb, cc = st.columns(3)
    cargo = ca.text_input("Cargo", value=df_func["cargo"], key="af_cargo")
    setor = cb.text_input("Setor", value=df_func["setor"], key="af_setor")
    salario = cc.number_input("Salário Base (R$)", min_value=0.0,
                               value=float(df_func["salario_base"]), format="%.2f", key="af_sal")

    cd, ce = st.columns(2)
    d_ini = cd.date_input("Data de Início *", value=date.today(), key="af_ini", format="DD/MM/YYYY")
    d_fim = ce.date_input("Data de Fim Previsto", value=date.today() + timedelta(days=15), key="af_fim", format="DD/MM/YYYY")

    if d_fim < d_ini:
        st.error("Data de fim deve ser após o início."); return

    gestacao = tipo == TIPO_GESTACAO
    if gestacao:
        dias = 0  # não é afastamento: só marca a estabilidade
        st.info("**Início** = data em que a gravidez foi confirmada; **Fim** = data prevista do parto. "
                "A funcionária fica estável até 5 meses após o parto (ADCT art. 10, II, b).")
    else:
        dias = (d_fim - d_ini).days + 1
        st.info(f"Duração: **{dias} dias**")

    cid = st.text_input("CID (código diagnóstico)", placeholder="Ex: J06.9", key="af_cid")
    protocolo = st.text_input("Protocolo INSS / Número do benefício", key="af_prot")
    motivo = st.text_area("Motivo / Descrição", height=80, key="af_motivo")
    obs = st.text_area("Observações internas", height=68, key="af_obs")

    # Previsão de benefício
    if salario > 0 and not gestacao:
        with st.expander("💰 Estimativa de Benefício"):
            est = calcular_beneficio(tipo, salario, dias)
            st.markdown(f"**Responsável pelo pagamento:** {est['responsavel']}")
            if est.get("bruto_mensal"):
                st.markdown(f"**Valor mensal estimado:** {formatar_moeda(est['liquido_mensal'])}")
            if est.get("total_estimado"):
                st.markdown(f"**Total estimado ({dias} dias):** {formatar_moeda(est['total_estimado'])}")
            st.caption(est.get("obs", ""))

    st.markdown("---")
    if st.button("💾 Registrar Afastamento", type="primary", width="stretch", key="af_salvar"):
        dados = {
            "funcionario": func, "cargo": cargo, "setor": setor,
            "tipo": tipo, "cid": cid,
            "data_inicio": str(d_ini), "data_fim": str(d_fim),
            "dias_afastamento": dias, "protocolo_inss": protocolo,
            "status": "em_andamento", "motivo": motivo,
            "salario_base": salario,
            "registrado_por": st.session_state.get("usuario_logado", "Sistema"),
            "observacoes": obs,
        }
        af_id = registrar_afastamento(dados)
        if af_id > 0:
            st.success(f"✅ Registrado! ID #{af_id}")
            try:
                pdf_b = _gerar_atestado_afastamento(dados)
                fname = f"Afastamento_{func.replace(' ','_')}_{d_ini}.pdf"
                _dl_btn("⬇️ Baixar Comunicado PDF", data=pdf_b, file_name=fname,
                        mime="application/pdf", key="af_dl")
                botao_imprimir_pdf(pdf_b)
            except Exception as e:
                _exibir_erro(e, ctx="gerar PDF")
        else:
            st.error("Erro ao registrar.")


def _tab_historico() -> None:
    st.subheader("Histórico de Afastamentos")
    f1, f2 = st.columns(2)
    filt_f = f1.selectbox("Funcionário", [""] + listar_nomes_funcionarios_ativos(), key="af_h_f")
    filt_t = f2.selectbox("Tipo", [""] + TIPOS_AFASTAMENTO, key="af_h_t")

    df = listar_afastamentos(filt_f, filt_t)
    if df.empty:
        st.info("Nenhum registro."); return

    df_ex = df.copy()
    df_ex["status"] = df_ex["status"].map(STATUS_AFASTAMENTO).fillna(df_ex["status"])
    st.dataframe(df_ex, width="stretch", hide_index=True)
    st.caption(f"{len(df)} registro(s)")

    try:
        with get_connection() as conn:
            _ph = ",".join("?" * len(df))
            df_full = pd.read_sql(f"SELECT * FROM afastamentos_inss WHERE id IN ({_ph})", conn,
                                  params=[int(i) for i in df["id"]])
    except Exception as e:
        logger.warning("afastamentos: carregar para edição — %s", e)
        df_full = pd.DataFrame()
    secao_editar_excluir(
        df_full, "afastamentos_inss",
        rotulo=lambda r: f"#{r['id']} — {r['funcionario']} — {r['tipo']} — desde {r['data_inicio']}",
        campos=[
            Campo("tipo", "Tipo", "opcoes", TIPOS_AFASTAMENTO),
            Campo("status", "Status", "opcoes", list(STATUS_AFASTAMENTO), rotulos=STATUS_AFASTAMENTO),
            Campo("data_inicio", "Data de início", "data", obrigatorio=True),
            Campo("data_fim", "Data de fim", "data"),
            Campo("cid", "CID"), Campo("protocolo_inss", "Protocolo INSS"),
            Campo("cargo", "Cargo"), Campo("setor", "Setor"),
            Campo("salario_base", "Salário base (R$)", "numero"),
            Campo("motivo", "Motivo"),
            Campo("observacoes", "Observações", "area"),
        ],
        key="af", ao_salvar=recalcular_dias,
        titulo="✏️ Corrigir ou excluir um afastamento",
    )

    st.markdown("---")
    sel = st.selectbox("Selecionar ID", df["id"].tolist(), key="af_h_sel")
    if not sel: return

    with st.expander("✏️ Atualizar status"):
        opts = list(STATUS_AFASTAMENTO.keys())
        novo = st.selectbox("Status", opts,
                            format_func=lambda x: STATUS_AFASTAMENTO.get(x, x),
                            key="af_novo_status")
        nova_fim = st.date_input("Data fim real", value=date.today(), key="af_nova_fim", format="DD/MM/YYYY")
        novo_prot = st.text_input("Protocolo INSS", key="af_novo_prot")
        if st.button("Salvar Atualização", key="af_upd"):
            if atualizar_status_afastamento(sel, novo, str(nova_fim), novo_prot):
                st.success("Atualizado!"); st.rerun()


def _tab_painel() -> None:
    st.subheader("Painel de Afastamentos")
    df = listar_afastamentos()
    if df.empty:
        st.info("Nenhum registro ainda."); return

    m1, m2, m3 = st.columns(3)
    em_and = (df["status"] == "em_andamento").sum()
    m1.metric("Total", len(df))
    m2.metric("Em Andamento", int(em_and))
    m3.metric("Dias Totais", int(df["dias_afastamento"].sum()))

    por_tipo = df.groupby("tipo").size().reset_index(name="qtd").sort_values("qtd", ascending=False)
    st.markdown("**Afastamentos por Tipo**")
    st.dataframe(por_tipo, width="stretch", hide_index=True)

    # Em andamento
    ativos = df[df["status"] == "em_andamento"]
    if not ativos.empty:
        st.markdown("**Em Andamento**")
        st.dataframe(ativos[["funcionario","tipo","data_inicio","data_fim","dias_afastamento"]],
                     width="stretch", hide_index=True)


def aba_afastamentos() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("Afastamentos", "Afastamento INSS, Maternidade e Paternidade", "🏥")
    tab1, tab2, tab3 = st.tabs(["➕ Registrar", "📋 Histórico", "📊 Painel"])
    with tab1: _tab_novo()
    with tab2: _tab_historico()
    with tab3:
        _tab_painel()
        st.divider()
        _tab_estabilidades()
