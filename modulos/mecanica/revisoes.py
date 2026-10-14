"""Plano de revisões por horas (troca de óleo, filtros, correias...) de cada máquina.

Cada item do plano vence a cada Intervalo_Horas desde a última execução (Ultima_Horas).
O horímetro atual da máquina é o mais novo entre a última O.S. (historico_horimetros) e o
último lançamento no Abastecimento (banco_pedidos.horimetro_da_frota, máquinas da frota).
A execução é registrada pela O.S. Preventiva (oficina.py) ou à mão na tela 🗓️ Revisões.
"""
import uuid

import pandas as pd

from . import banco_pedidos
from .banco_conexao import get_db_connection, ler_df
from .utils import agora_brasilia

PERTO = 0.10  # avisa quando faltam até 10% do intervalo

VENCIDA, AVISO, EM_DIA, SEM_HORIMETRO = "🔴 Vencida", "🟡 Perto", "🟢 Em dia", "⚪ Sem horímetro"


def listar_plano(maquina=None):
    """Itens ativos do plano (todas as máquinas ou uma)."""
    sql, params = "SELECT * FROM plano_revisoes WHERE COALESCE(Ativo, 1) = 1", ()
    if maquina:
        sql, params = sql + " AND Maquina = ?", (maquina,)
    return ler_df(sql + " ORDER BY Maquina, Servico", params)


def salvar_item(maquina, servico, intervalo_horas, ultima_horas=0, ultima_data="", id_item=None):
    """Cria (sem id_item) ou altera um item do plano. Devolve o ID."""
    servico = str(servico or "").strip()
    if not maquina or not servico:
        raise ValueError("Informe a máquina e o serviço.")
    if int(intervalo_horas) <= 0:
        raise ValueError("O intervalo precisa ser maior que zero.")
    conn = get_db_connection()
    try:
        if id_item:
            conn.execute("UPDATE plano_revisoes SET Maquina = ?, Servico = ?, Intervalo_Horas = ?, Ultima_Horas = ?, "
                         "Ultima_Data = ? WHERE ID = ?",
                         (maquina, servico, int(intervalo_horas), int(ultima_horas), ultima_data, id_item))
        else:
            id_item = uuid.uuid4().hex
            conn.execute("INSERT INTO plano_revisoes (ID, Maquina, Servico, Intervalo_Horas, Ultima_Horas, Ultima_Data, "
                         "Ativo) VALUES (?, ?, ?, ?, ?, ?, 1)",
                         (id_item, maquina, servico, int(intervalo_horas), int(ultima_horas), ultima_data))
        conn.commit()
    finally:
        conn.close()
    return id_item


def remover_item(id_item):
    """Tira o item do plano (fica guardado como inativo)."""
    conn = get_db_connection()
    try:
        conn.execute("UPDATE plano_revisoes SET Ativo = 0 WHERE ID = ?", (id_item,))
        conn.commit()
    finally:
        conn.close()


def registrar_execucao(ids, horimetro, conn=None):
    """Marca os itens como feitos agora, no horímetro informado (a O.S. passa a própria conexão)."""
    if not ids:
        return
    propria = conn is None
    conn = conn or get_db_connection()
    try:
        data = agora_brasilia().strftime("%d/%m/%Y")
        for id_item in ids:
            conn.execute("UPDATE plano_revisoes SET Ultima_Horas = ?, Ultima_Data = ? WHERE ID = ?",
                         (int(horimetro), data, id_item))
        if propria:
            conn.commit()
    finally:
        if propria:
            conn.close()


def horimetros_atuais():
    """{máquina: horímetro} — o mais novo entre a última O.S. e o Abastecimento."""
    df = ler_df("SELECT Maquina, Ultimo_Horimetro FROM historico_horimetros")
    atuais = {str(m): float(pd.to_numeric(h, errors="coerce") or 0) for m, h in df.itertuples(index=False)}
    for maquina in set(listar_plano()["Maquina"]) | set(atuais):
        leitura = banco_pedidos.horimetro_da_frota(maquina)
        if leitura:
            atuais[maquina] = max(atuais.get(maquina, 0.0), float(leitura[0]))
    return atuais


def situacao(plano=None, atuais=None):
    """O plano com Atual, Proxima, Faltam e Situacao — vencidas primeiro."""
    plano = listar_plano() if plano is None else plano
    colunas = list(plano.columns) + ["Atual", "Proxima", "Faltam", "Situacao"]
    if plano.empty:
        return pd.DataFrame(columns=colunas)
    atuais = horimetros_atuais() if atuais is None else atuais
    df = plano.copy()
    df["Intervalo_Horas"] = pd.to_numeric(df["Intervalo_Horas"], errors="coerce").fillna(0)
    df["Ultima_Horas"] = pd.to_numeric(df["Ultima_Horas"], errors="coerce").fillna(0)
    df["Atual"] = df["Maquina"].map(lambda m: atuais.get(m))
    df["Proxima"] = df["Ultima_Horas"] + df["Intervalo_Horas"]
    df["Faltam"] = df["Proxima"] - df["Atual"]

    def _situacao(r):
        if pd.isna(r["Atual"]) or not r["Atual"]:
            return SEM_HORIMETRO
        if r["Faltam"] <= 0:
            return VENCIDA
        if r["Faltam"] <= r["Intervalo_Horas"] * PERTO:
            return AVISO
        return EM_DIA

    df["Situacao"] = df.apply(_situacao, axis=1)
    ordem = {VENCIDA: 0, AVISO: 1, SEM_HORIMETRO: 2, EM_DIA: 3}
    return df.sort_values(["Situacao", "Faltam"], key=lambda s: s.map(ordem) if s.name == "Situacao" else s,
                          ignore_index=True)


def contagem():
    """(vencidas, perto) — para os avisos."""
    s = situacao()
    return int((s["Situacao"] == VENCIDA).sum()), int((s["Situacao"] == AVISO).sum())
