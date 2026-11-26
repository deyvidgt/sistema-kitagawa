# =================================================================
# MODO_DEMO.PY — Abre o sistema com dados de exemplo, sem o Supabase.
# Use pelo "testar (modo demonstracao).bat". Login: qualquer usuário,
# senha "demo". Nada do que for salvo aqui vai para o banco de verdade.
# =================================================================
import sys
import runpy
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

APP = Path(__file__).parent
sys.path.insert(0, str(APP))
import db

PLACAS = [("ABC1234", "VOLVO FH 540", "Caminhão"), ("XYZ9876", "HILUX SRV", "Caminhonete"),
          ("QWE4567", "SCANIA R450", "Caminhão"), ("TRT0001", "JOHN DEERE 6125", "Trator"),
          ("DRONE-001", "DJI AGRAS T40", "Drone")]
CONDUTORES = ["JOÃO SILVA", "MARIA SOUZA", "PEDRO LIMA"]


@st.cache_resource
def _dados():
    """Dez meses de lançamentos de exemplo, terminando hoje."""
    linhas, i, hoje = [], 0, date.today()
    for m in range(10, 0, -1):
        base = hoje - timedelta(days=30 * m)
        for j, (placa, _, _) in enumerate(PLACAS):
            i += 1
            litros = 180 + j * 40 + (10 - m) * 3
            linhas.append(dict(id=i, data=str(base + timedelta(days=j)), produto="DIESEL S10",
                responsavel=CONDUTORES[j % 3], placa=placa, frota=f"F{j + 1:02d}",
                valor=round(litros * 6.19, 2), quantidade=litros,
                horimetro=10000 * (j + 1) + (10 - m) * 900, categoria="ABASTECIMENTO",
                arquivo_origem="planilha_exemplo.xlsx", hash_verificacao=f"demo{i}"))
            if m % 3 == 0:
                i += 1
                linhas.append(dict(id=i, data=str(base + timedelta(days=10 + j)), produto="FILTRO",
                    responsavel="OFICINA", placa=placa, frota=f"F{j + 1:02d}",
                    valor=850.0 + j * 120, quantidade=0,
                    horimetro=10000 * (j + 1) + (10 - m) * 900 + 50, categoria="MANUTENÇÃO",
                    arquivo_origem="planilha_exemplo.xlsx", hash_verificacao=f"demo{i}"))
    return pd.DataFrame(linhas)


def _registros(data_ini=None, data_fim=None, placa=None, produto=None, limit=500):
    df = _dados().copy()
    if data_ini: df = df[df["data"] >= data_ini]
    if data_fim: df = df[df["data"] <= data_fim]
    if placa:    df = df[df["placa"].str.contains(placa)]
    if produto:  df = df[df["produto"].str.contains(produto)]
    df = df.sort_values("data", ascending=False).head(limit)
    return db._formatar_datas(df) if not df.empty else pd.DataFrame()


USUARIOS = [dict(id=1, usuario="admin", perfil="admin", ativo=True, criado_em="2026-01-01T10:00:00"),
            dict(id=2, usuario="operador", perfil="operador", ativo=True, criado_em="2026-03-01T08:00:00")]

db.get_registros = _registros
db.get_todos_registros = lambda: _registros(limit=10000)
db.get_veiculos = lambda: db._tabela([dict(placa=p, modelo=m, tipo=t, status="Ativo", frota=f"F{i+1:02d}")
                                        for i, (p, m, t) in enumerate(PLACAS)], ("placa", "modelo", "tipo", "status", "combustivel", "frota"))
db.get_condutores = lambda: db._tabela([dict(nome=n, status="Ativo") for n in CONDUTORES + ["OFICINA"]], ("nome", "status"))
db.get_import_log = lambda: pd.DataFrame([dict(id=1, arquivo="planilha_exemplo.xlsx",
    data_import=f"{date.today()}T09:30:00", inseridos=58, duplicados=2, erros=0,
    detalhes="[OK] 'Plan1' → mapeado")])
db.listar_usuarios = lambda: pd.DataFrame(USUARIOS)
db.verificar_login = lambda u, s: (
    {"usuario": u.strip() or "demo", "perfil": "operador" if u.strip() == "operador" else "admin"}
    if s == "demo" else None)
db.get_preferencia_usuario = lambda *a, **k: None
db.criar_token_lembrar = lambda u: None        # sem banco: não lembra o dispositivo
db.usuario_por_token = lambda token: None
db.exportar_tabela = lambda nome: (_dados().to_dict("records") if nome == "registros"
                                   else USUARIOS if nome == "usuarios" else [])
for nome in ("salvar_preferencia_usuario", "alterar_senha", "criar_usuario",
             "inserir_import_log", "restaurar_tabela", "definir_ativo", "alterar_perfil"):
    setattr(db, nome, lambda *a, **k: True)


# ── Histórico em memória (some ao fechar o navegador) ─────────────
def _hist() -> list:
    if "_demo_historico" not in st.session_state:
        agora = pd.Timestamp.now(tz="America/Sao_Paulo")
        r = _dados().iloc[0].to_dict()
        st.session_state["_demo_historico"] = [
            dict(quando=agora - pd.Timedelta(days=2, hours=3), usuario="operador", acao="criou",
                 tabela="registros", chave=str(r["id"]), antes=None, depois=r, detalhe=None),
            dict(quando=agora - pd.Timedelta(days=1), usuario="admin", acao="editou",
                 tabela="registros", chave=str(r["id"]), antes=r,
                 depois={**r, "valor": r["valor"] + 50, "quantidade": r["quantidade"] + 8.25},
                 detalhe=None),
            dict(quando=agora - pd.Timedelta(hours=5), usuario="admin", acao="importou",
                 tabela="registros", chave="planilha_exemplo.xlsx", antes=None, depois=None,
                 detalhe="58 inserido(s), 2 duplicado(s), 0 erro(s)"),
        ]
    return st.session_state["_demo_historico"]


def _registrar(acao, tabela, chave=None, antes=None, depois=None, detalhe="", por=None):
    if acao == "editou" and db.sem_mudanca(
            {k: v for k, v in (antes or {}).items() if k in (depois or {})}, depois):
        return
    _hist().append(dict(quando=pd.Timestamp.now(tz="America/Sao_Paulo"),
                        usuario=por or db._quem(), acao=acao, tabela=tabela,
                        chave=None if chave is None else str(chave),
                        antes=antes, depois=depois, detalhe=detalhe or None))


def _historico(data_ini=None, data_fim=None, usuario=None, acao=None, tabela=None, limit=2000):
    df = pd.DataFrame(_hist())
    df = df[(df["quando"].dt.date >= pd.to_datetime(data_ini or "2000-01-01").date()) &
            (df["quando"].dt.date <= pd.to_datetime(data_fim or "2100-01-01").date())]
    return df.sort_values("quando", ascending=False).fillna({"chave": "", "detalhe": ""})


def _historico_item(tabela, chave):
    df = pd.DataFrame(_hist())
    return df[(df["tabela"] == tabela) & (df["chave"] == str(chave))].sort_values("quando")


def _linha(reg_id):
    df = _dados()
    achou = df[df["id"] == int(reg_id)]
    return achou.iloc[0].to_dict() if not achou.empty else None


def _inserir(data, produto, responsavel, placa, frota, valor, quantidade, horimetro,
             categoria, arquivo_origem, hash_v, historico=True):
    if historico:
        _registrar("criou", "registros", "novo", depois=dict(
            data=data, produto=produto, responsavel=responsavel, placa=placa,
            valor=valor, quantidade=quantidade, horimetro=horimetro, categoria=categoria))
    return True


def _atualizar(reg_id, data, produto, responsavel, placa, valor, quantidade, horimetro, categoria):
    _registrar("editou", "registros", reg_id, antes=_linha(reg_id), depois=dict(
        data=data, produto=produto, responsavel=responsavel, placa=placa,
        valor=valor, quantidade=quantidade, horimetro=horimetro, categoria=categoria))
    return True


db.registrar_historico = _registrar
db.get_historico = _historico
db.get_historico_item = _historico_item
db.inserir_registro = _inserir
db.atualizar_registro = _atualizar
db.excluir_registro = lambda reg_id: _registrar("excluiu", "registros", reg_id,
                                                antes=_linha(reg_id)) or True
db.inserir_veiculo = lambda placa, modelo, tipo, status="Ativo": _registrar(
    "criou", "veiculos", placa, depois=dict(placa=placa, modelo=modelo, tipo=tipo)) or True
db.atualizar_veiculo = lambda antiga, nova, modelo, tipo, status: _registrar(
    "editou", "veiculos", nova, antes=dict(placa=antiga),
    depois=dict(placa=nova, modelo=modelo, tipo=tipo, status=status)) or True
db.excluir_veiculo = lambda placa: _registrar("excluiu", "veiculos", placa) or True
db.inserir_condutor = lambda nome: _registrar("criou", "condutores", nome) or True
def _hor_anterior(placa, data, excluir_id=None):
    df = _dados()
    df = df[(df["placa"] == placa) & (df["data"] <= str(data)) & (df["horimetro"] > 0)]
    if excluir_id is not None:
        df = df[df["id"] != int(excluir_id)]
    if df.empty:
        return None
    return (df.sort_values(["data", "id"], ascending=False).iloc[0]
            [["id", "data", "horimetro", "produto", "responsavel"]].to_dict())


db.get_horimetro_anterior = _hor_anterior
db.contar_registros_condutor =lambda nome: int((_dados()["responsavel"] == nome).sum())
db.atualizar_condutor = lambda antigo, novo: _registrar(
    "editou", "condutores", novo, antes={"nome": antigo}, depois={"nome": novo}) or True
db.excluir_condutor = lambda nome: _registrar("excluiu", "condutores", nome,
                                              antes={"nome": nome}) or True

st.session_state["modo_demo"] = True
runpy.run_path(str(APP / "app.py"), run_name="__main__")
