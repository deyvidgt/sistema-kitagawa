"""Cálculo dos avisos: produto acabando, abaixo do mínimo, saldo negativo e validade."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from . import db

ACABOU = "⚫ Acabou"
CRITICO = "🔴 Estoque crítico"
MINIMO = "🟠 Abaixo do mínimo"
ACABANDO = "🟡 Acabando"
ORDEM = {ACABOU: 0, CRITICO: 1, MINIMO: 2, ACABANDO: 3}


def produtos_acabando() -> pd.DataFrame:
    """Produtos ativos que acabaram, estão abaixo do mínimo ou vão acabar em poucos dias.

    'Acabando' usa o consumo médio dos últimos N dias (config dias_consumo): se o saldo total cobre
    menos que dias_alerta dias de consumo, avisa. Funciona mesmo sem estoque mínimo cadastrado.
    """
    dias_consumo = int(db.config("dias_consumo"))
    dias_alerta = int(db.config("dias_alerta"))
    critico = float(db.config("critico_percentual")) / 100
    hoje = date.today()

    tot = db.saldo_total_por_produto()
    tot = tot[tot["ativo"] == 1]
    cons = db.consumo(hoje - timedelta(days=dias_consumo), hoje)
    cons = cons[cons["motivo"] != db.MOTIVO_GRANEL]  # granel vai direto para a área, não sai de depósito
    por_prod = cons.groupby("produto_id")["consumo"].sum().clip(lower=0)
    ultima = cons[cons["tipo"] == "SAIDA"].groupby("produto_id")["data"].max()

    df = tot.assign(
        # reindex em vez de map: map com Series vazia de datas quebra no pandas 2 (sem saídas no período)
        consumo_periodo=por_prod.reindex(tot["produto_id"]).fillna(0.0).to_numpy(),
        ultima_saida=ultima.reindex(tot["produto_id"]).to_numpy(),
    )
    df["consumo_dia"] = df["consumo_periodo"] / dias_consumo
    df["dias_restantes"] = (df["saldo"].clip(lower=0) / df["consumo_dia"]).where(df["consumo_dia"] > 0)
    df["acaba_em"] = [
        pd.Timestamp(hoje + timedelta(days=int(d))) if pd.notna(d) else pd.NaT for d in df["dias_restantes"]
    ]

    def situacao(r):
        usado = r["consumo_periodo"] > 0
        if r["saldo"] <= 0 and (usado or r["estoque_minimo"] > 0):
            return ACABOU
        if r["estoque_minimo"] > 0 and r["saldo"] < r["estoque_minimo"] * critico:
            return CRITICO
        if r["estoque_minimo"] > 0 and r["saldo"] < r["estoque_minimo"]:
            return MINIMO
        if usado and r["dias_restantes"] < dias_alerta:
            return ACABANDO
        return None

    df["situacao"] = df.apply(situacao, axis=1)
    df = df[df["situacao"].notna()].copy()
    # sugestão: repor o suficiente para 2x o período de alerta (ou até o mínimo, o que for maior)
    alvo = pd.concat([df["consumo_dia"] * dias_alerta * 2, df["estoque_minimo"]], axis=1).max(axis=1)
    df["sugestao_compra"] = (alvo - df["saldo"].clip(lower=0)).clip(lower=0).round(1)
    df["_o"] = df["situacao"].map(ORDEM)
    return df.sort_values(["_o", "dias_restantes", "produto"]).drop(columns="_o")


# quanto vale 1 unidade de estoque na unidade da dose (ex.: 1 L = 1000 mL)
_FATOR_DOSE = {
    ("L", "L/ha"): 1, ("ML", "L/ha"): 0.001, ("L", "mL/ha"): 1000, ("ML", "mL/ha"): 1,
    ("KG", "kg/ha"): 1, ("G", "kg/ha"): 0.001, ("KG", "g/ha"): 1000, ("G", "g/ha"): 1,
    ("DOSE", "dose/ha"): 1,
}


def alertas_aplicacao(data_apl, qtd, unidade, area_ha=None, data_colheita=None, hora=None,
                      carencia_dias=None, reentrada_horas=None, dose_ha=None, dose_unidade=None) -> list[str]:
    """Confere uma aplicação contra carência, reentrada e dose recomendada."""
    msgs = []
    data_apl = pd.Timestamp(data_apl)
    if carencia_dias and pd.notna(carencia_dias) and data_colheita is not None and pd.notna(data_colheita):
        liberado = data_apl + pd.Timedelta(days=int(carencia_dias))
        if liberado > pd.Timestamp(data_colheita):
            msgs.append(f"⛔ Fora da carência: colheita só a partir de {liberado:%d/%m/%Y} "
                        f"({int(carencia_dias)} dias)")
    if reentrada_horas and pd.notna(reentrada_horas):
        inicio = pd.Timestamp(f"{data_apl:%Y-%m-%d} {hora or '07:00'}")
        fim = inicio + pd.Timedelta(hours=int(reentrada_horas))
        if fim > pd.Timestamp.now():
            msgs.append(f"🚷 Reentrada proibida até {fim:%d/%m %H:%M}")
    if dose_ha and pd.notna(dose_ha) and area_ha and pd.notna(area_ha) and area_ha > 0:
        fator = _FATOR_DOSE.get((unidade, dose_unidade))
        if fator:
            aplicada = qtd * fator / area_ha
            if aplicada > dose_ha * 1.1:
                msgs.append(f"⚠️ Dose acima da recomendada: {aplicada:.2f} {dose_unidade} (recomendado {dose_ha:g})")
            elif aplicada < dose_ha * 0.9:
                msgs.append(f"ℹ️ Dose abaixo da recomendada: {aplicada:.2f} {dose_unidade} (recomendado {dose_ha:g})")
    return msgs


def aplicacoes_com_alerta(dias: int = 365) -> pd.DataFrame:
    """Saídas recentes fora da carência, com reentrada em andamento ou dose fora do recomendado."""
    df = db.movimentos(date.today() - timedelta(days=dias), None, tipos=["SAIDA"])
    df = df[df["data_colheita"].notna() | df["reentrada_horas"].notna() | df["area_ha"].notna()]
    linhas = []
    for _, m in df.iterrows():
        msgs = alertas_aplicacao(m["data"], m["quantidade"], m["unidade"], m["area_ha"], m["data_colheita"],
                                 m["hora_aplicacao"], m["carencia_dias"], m["reentrada_horas"], m["dose_ha"],
                                 m["dose_unidade"])
        for msg in msgs:
            if msg.startswith("ℹ️"):
                continue
            linhas.append({**m.to_dict(), "alerta": msg})
    return pd.DataFrame(linhas)


def saldos_negativos() -> pd.DataFrame:
    return db.saldos().query("saldo < 0").sort_values("produto")


def validades_criticas(dias: int = 30) -> pd.DataFrame:
    """Produtos com saldo vencidos ou que vencem nos próximos `dias` (30, 60 ou 90)."""
    v = db.validades()
    v = v[v["saldo"] > 0]
    hoje = pd.Timestamp(date.today())
    vencido = (v["validade"] < hoje) | (v["validade"].isna() & v["validade_obs"].str.contains("VENCID", na=False))
    proximo = (v["validade"] >= hoje) & (v["validade"] <= hoje + pd.Timedelta(days=dias))
    return v[vencido | proximo].sort_values("validade", na_position="first")


def resumo() -> dict:
    """Contagens para o menu e para o aviso ao entrar."""
    if db.banco_vazio():
        return {"acabou": 0, "critico": 0, "minimo": 0, "acabando": 0, "negativos": 0, "validade": 0,
                "aplicacao": 0, "total": 0}
    a = produtos_acabando()
    r = {
        "acabou": int((a["situacao"] == ACABOU).sum()),
        "critico": int((a["situacao"] == CRITICO).sum()),
        "minimo": int((a["situacao"] == MINIMO).sum()),
        "acabando": int((a["situacao"] == ACABANDO).sum()),
        "negativos": len(saldos_negativos()),
        "validade": len(validades_criticas()),
        "aplicacao": len(aplicacoes_com_alerta()),
    }
    r["total"] = r["acabou"] + r["critico"] + r["minimo"] + r["acabando"]
    return r


def resumo_cache() -> dict:
    """Resumo para o menu (recalculado a cada 5 min ou quando algo é salvo)."""
    return _resumo_cache(db.geracao())


# a geração do banco faz parte da chave: qualquer gravação refaz o resumo, sem limpar os caches do RH
@st.cache_data(ttl=300, show_spinner=False, max_entries=4)
def _resumo_cache(geracao: int) -> dict:
    return resumo()
