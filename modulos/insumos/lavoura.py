"""Lavoura: chuvas por fazenda, colheita, aplicações aéreas, chegadas a granel e o prazo do foliar.

Chuva, colheita e aplicação aérea têm tabelas próprias (ligadas às fazendas). A chegada a granel (adubo,
calcário, gesso entregues direto na área) é uma saída para a fazenda que não passa por depósito: entra no
consumo da fazenda, mas não mexe no saldo (afeta_estoque = 0, motivo MOTIVO_GRANEL).

O foliar não tem tabela: a aplicação é a aérea com finalidade FINALIDADE_FOLIAR ou a saída de um produto da
classe CLASSE_FOLIAR para a fazenda (aplicação com bomba). A próxima vence "foliar_intervalo" dias depois.
"""
from __future__ import annotations

import pandas as pd

from . import db

MEIOS = ["Drone", "Avião", "Não informado"]
FINALIDADES = ["Maturador", "Pré-seca", "Inseticida", "Fungicida", "Herbicida", "Fertilizante foliar", "Outra"]
FINALIDADE_FOLIAR = "Fertilizante foliar"
CLASSE_FOLIAR = "Fertilizante / Foliar"
MEIO_BOMBA = "Bomba (saída do estoque)"
VENCIDA, EM_BREVE, EM_DIA, SEM_REGISTRO = "🔴 Vencida", "🟡 Vence em breve", "🟢 Em dia", "⚪ Sem registro"

_ENTIDADE = {"chuvas": "chuva", "colheitas": "colheita", "aplicacoes_aereas": "aplicação aérea"}


def _filtros(inicio, fim, fazenda_ids, prefixo="x") -> tuple[str, list]:
    filtros, params = [], []
    if inicio:
        filtros.append(f"{prefixo}.data >= ?")
        params.append(db._iso(inicio))
    if fim:
        filtros.append(f"{prefixo}.data <= ?")
        params.append(db._iso(fim))
    if fazenda_ids:
        filtros.append(f"{prefixo}.fazenda_id IN ({','.join('?' * len(fazenda_ids))})")
        params += [int(i) for i in fazenda_ids]
    return ("WHERE " + " AND ".join(filtros)) if filtros else "", params


def _listar(tabela: str, inicio=None, fim=None, fazenda_ids=None) -> pd.DataFrame:
    where, params = _filtros(inicio, fim, fazenda_ids)
    df = db.consulta(f"""SELECT x.*, f.nome AS fazenda FROM {tabela} x JOIN fazendas f ON f.id = x.fazenda_id
                         {where} ORDER BY x.data DESC, f.nome, x.id DESC""", params)
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    return df


def _numero(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or v == "" else float(v)


# ---------------------------------------------------------------- chuvas

def gravar_chuva(con, data, fazenda_id: int, milimetros: float, observacao=None, origem="sistema",
                 usuario=None) -> tuple[int, bool]:
    """Grava a chuva do dia na fazenda; se o dia já tem leitura, corrige. Retorna (id, era_nova)."""
    if milimetros is None or float(milimetros) < 0:
        raise ValueError("Informe os milímetros de chuva (zero ou mais).")
    usuario = usuario or db._usuario_sessao()
    valores = {"data": db._iso(data), "fazenda_id": int(fazenda_id), "milimetros": float(milimetros),
               "observacao": observacao or None, "origem": origem, "usuario": usuario}
    antes = con.execute("SELECT * FROM chuvas WHERE fazenda_id = ? AND data = ?",
                        (valores["fazenda_id"], valores["data"])).fetchone()
    nome = con.execute("SELECT nome FROM fazendas WHERE id = ?", (valores["fazenda_id"],)).fetchone()
    descricao = f"{nome[0] if nome else fazenda_id} · {valores['data']} · {valores['milimetros']:g} mm"
    if antes:
        con.execute("UPDATE chuvas SET milimetros = ?, observacao = ?, usuario = ? WHERE id = ?",
                    (valores["milimetros"], valores["observacao"], usuario, antes["id"]))
        if float(antes["milimetros"]) != valores["milimetros"] or antes["observacao"] != valores["observacao"]:
            db.auditar(con, "ALTERAR", "chuva", antes["id"], descricao,
                       {"milimetros": antes["milimetros"], "observacao": antes["observacao"]},
                       {"milimetros": valores["milimetros"], "observacao": valores["observacao"]}, usuario)
        return int(antes["id"]), False
    cid = con.execute(f"INSERT INTO chuvas ({', '.join(valores)}) VALUES ({', '.join('?' * len(valores))})",
                      list(valores.values())).lastrowid
    db.auditar(con, "CRIAR", "chuva", cid, descricao, None, valores, usuario)
    return int(cid), True


def salvar_chuva(data, fazenda_id: int, milimetros: float, observacao=None) -> tuple[int, bool]:
    with db.transacao() as con:
        return gravar_chuva(con, data, fazenda_id, milimetros, observacao)


def chuvas(inicio=None, fim=None, fazenda_ids=None) -> pd.DataFrame:
    return _listar("chuvas", inicio, fim, fazenda_ids)


# ---------------------------------------------------------------- colheita

def gravar_colheita(con, data, fazenda_id: int, toneladas: float, frente=None, atr=None, ar=None,
                    observacao=None, origem="sistema", usuario=None) -> int:
    if toneladas is None or float(toneladas) <= 0:
        raise ValueError("Informe as toneladas colhidas.")
    usuario = usuario or db._usuario_sessao()
    valores = {"data": db._iso(data), "fazenda_id": int(fazenda_id), "frente": (frente or "").strip() or None,
               "toneladas": float(toneladas), "atr": _numero(atr), "ar": _numero(ar),
               "observacao": observacao or None, "origem": origem, "usuario": usuario}
    cid = con.execute(f"INSERT INTO colheitas ({', '.join(valores)}) VALUES ({', '.join('?' * len(valores))})",
                      list(valores.values())).lastrowid
    nome = con.execute("SELECT nome FROM fazendas WHERE id = ?", (valores["fazenda_id"],)).fetchone()
    db.auditar(con, "CRIAR", "colheita", cid,
               f"{nome[0] if nome else fazenda_id} · {valores['data']} · {valores['toneladas']:g} t", None,
               {k: v for k, v in valores.items() if v is not None}, usuario)
    return int(cid)


def salvar_colheita(data, fazenda_id: int, toneladas: float, frente=None, atr=None, ar=None,
                    observacao=None) -> int:
    with db.transacao() as con:
        return gravar_colheita(con, data, fazenda_id, toneladas, frente, atr, ar, observacao)


def colheitas(inicio=None, fim=None, fazenda_ids=None) -> pd.DataFrame:
    return _listar("colheitas", inicio, fim, fazenda_ids)


def resumo_colheita(df: pd.DataFrame, por: str = "fazenda") -> pd.DataFrame:
    """Toneladas somadas e ATR/AR médios ponderados pelas toneladas (dias sem ATR/AR ficam de fora da média)."""
    if df.empty:
        return pd.DataFrame(columns=[por, "toneladas", "dias", "atr_medio", "ar_medio"])
    linhas = []
    for chave_, g in df.groupby(por, dropna=False):
        linha = {por: chave_ if pd.notna(chave_) else "—", "toneladas": g["toneladas"].sum(), "dias": g["data"].nunique()}
        for col in ("atr", "ar"):
            v = g[g[col].fillna(0) > 0]
            linha[f"{col}_medio"] = (v[col] * v["toneladas"]).sum() / v["toneladas"].sum() if len(v) else None
        linhas.append(linha)
    return pd.DataFrame(linhas).sort_values("toneladas", ascending=False)


# ---------------------------------------------------------------- aplicações aéreas

def gravar_aplicacao(con, data, fazenda_id: int, meio="Não informado", finalidade=None, area_ha=None,
                     produtos=None, prestador=None, observacao=None, origem="sistema", usuario=None) -> int:
    usuario = usuario or db._usuario_sessao()
    valores = {"data": db._iso(data), "fazenda_id": int(fazenda_id), "meio": meio or "Não informado",
               "finalidade": finalidade or None, "area_ha": _numero(area_ha), "produtos": produtos or None,
               "prestador": prestador or None, "observacao": observacao or None, "origem": origem,
               "usuario": usuario}
    cid = con.execute(f"INSERT INTO aplicacoes_aereas ({', '.join(valores)}) "
                      f"VALUES ({', '.join('?' * len(valores))})", list(valores.values())).lastrowid
    nome = con.execute("SELECT nome FROM fazendas WHERE id = ?", (valores["fazenda_id"],)).fetchone()
    db.auditar(con, "CRIAR", "aplicação aérea", cid,
               f"{nome[0] if nome else fazenda_id} · {valores['data']} · {valores['meio']}"
               + (f" · {valores['finalidade']}" if valores["finalidade"] else ""), None,
               {k: v for k, v in valores.items() if v is not None}, usuario)
    return int(cid)


def salvar_aplicacao(data, fazenda_id: int, meio="Não informado", finalidade=None, area_ha=None, produtos=None,
                     prestador=None, observacao=None) -> int:
    with db.transacao() as con:
        return gravar_aplicacao(con, data, fazenda_id, meio, finalidade, area_ha, produtos, prestador, observacao)


def aplicacoes(inicio=None, fim=None, fazenda_ids=None) -> pd.DataFrame:
    return _listar("aplicacoes_aereas", inicio, fim, fazenda_ids)


# ---------------------------------------------------------------- corrigir (chuva, colheita, aplicação)

_EDITAVEIS = {
    "chuvas": {"data", "fazenda_id", "milimetros", "observacao"},
    "colheitas": {"data", "fazenda_id", "frente", "toneladas", "atr", "ar", "observacao"},
    "aplicacoes_aereas": {"data", "fazenda_id", "meio", "finalidade", "area_ha", "produtos", "prestador",
                          "observacao"},
}


def atualizar(tabela: str, registro_id: int, campos: dict):
    """Corrige um registro da lavoura (só os campos editáveis), com auditoria do antes/depois."""
    if tabela not in _EDITAVEIS:
        raise ValueError(f"Tabela desconhecida: {tabela}")
    campos = {k: v for k, v in campos.items() if k in _EDITAVEIS[tabela]}
    if "data" in campos:
        campos["data"] = db._iso(campos["data"])
    for k in ("milimetros", "toneladas", "atr", "ar", "area_ha"):
        if k in campos:
            campos[k] = _numero(campos[k])
    for k in ("observacao", "frente", "finalidade", "produtos", "prestador"):
        if k in campos:
            campos[k] = (str(campos[k]).strip() or None) if campos[k] is not None else None
    if "milimetros" in campos and (campos["milimetros"] is None or campos["milimetros"] < 0):
        raise ValueError("Informe os milímetros de chuva (zero ou mais).")
    if "toneladas" in campos and not (campos["toneladas"] or 0) > 0:
        raise ValueError("Informe as toneladas colhidas.")
    if "fazenda_id" in campos and not campos["fazenda_id"]:
        raise ValueError("Informe a fazenda.")
    with db.transacao() as con:
        antes = con.execute(f"SELECT * FROM {tabela} WHERE id = ?", (int(registro_id),)).fetchone()
        if not antes:
            raise ValueError("Este registro não existe mais (talvez outra pessoa o excluiu). Atualize a página.")
        antes = dict(antes)
        if tabela == "chuvas":  # uma leitura por fazenda e dia
            faz, dia = campos.get("fazenda_id", antes["fazenda_id"]), campos.get("data", antes["data"])
            if con.execute("SELECT 1 FROM chuvas WHERE fazenda_id = ? AND data = ? AND id <> ?",
                           (int(faz), dia, int(registro_id))).fetchone():
                raise ValueError("Já existe chuva lançada nesta fazenda neste dia. Corrija aquela leitura ou "
                                 "exclua uma das duas.")
        mudou = {k: v for k, v in campos.items() if antes.get(k) != v}
        if not mudou:
            return
        con.execute(f"UPDATE {tabela} SET {', '.join(f'{k} = ?' for k in mudou)} WHERE id = ?",
                    (*mudou.values(), int(registro_id)))
        nome = con.execute("SELECT nome FROM fazendas WHERE id = ?",
                           (int(mudou.get("fazenda_id", antes["fazenda_id"])),)).fetchone()
        db.auditar(con, "ALTERAR", _ENTIDADE[tabela], registro_id,
                   f"{nome[0] if nome else ''} · {mudou.get('data', antes['data'])}",
                   {k: antes.get(k) for k in mudou}, mudou)


# ---------------------------------------------------------------- excluir (chuva, colheita, aplicação)

def excluir(tabela: str, registro_id: int):
    if tabela not in _ENTIDADE:
        raise ValueError(f"Tabela desconhecida: {tabela}")
    with db.transacao() as con:
        antes = con.execute(f"SELECT x.*, f.nome AS fazenda FROM {tabela} x JOIN fazendas f ON f.id = x.fazenda_id "
                            "WHERE x.id = ?", (int(registro_id),)).fetchone()
        con.execute(f"DELETE FROM {tabela} WHERE id = ?", (int(registro_id),))
        if antes:
            db.auditar(con, "EXCLUIR", _ENTIDADE[tabela], registro_id, f"{antes['fazenda']} · {antes['data']}",
                       antes, None)


# ---------------------------------------------------------------- chegadas a granel

def gravar_granel(con, data, produto_id: int, quantidade: float, fazenda_id: int, funcionario_id=None,
                  cultura=None, talhao=None, nota_fiscal=None, fornecedor=None, observacao=None,
                  origem="sistema", usuario=None) -> int:
    if quantidade is None or float(quantidade) <= 0:
        raise ValueError("Informe a quantidade que chegou.")
    if not fazenda_id:
        raise ValueError("Informe a fazenda onde o produto foi descarregado.")
    return db.registrar(con, data=data, tipo="SAIDA", produto_id=produto_id, quantidade=quantidade,
                        fazenda_id=fazenda_id, funcionario_id=funcionario_id, cultura=cultura, talhao=talhao,
                        nota_fiscal=nota_fiscal, fornecedor=fornecedor, observacao=observacao,
                        afeta_estoque=False, motivo=db.MOTIVO_GRANEL, origem=origem, usuario=usuario)


def granel(inicio=None, fim=None) -> pd.DataFrame:
    df = db.movimentos(inicio, fim, tipos=["SAIDA"])
    return df[df["motivo"] == db.MOTIVO_GRANEL].reset_index(drop=True)


# ---------------------------------------------------------------- foliar

def aplicacoes_foliar(inicio=None, fim=None, fazenda_ids=None) -> pd.DataFrame:
    """Aplicações de foliar: aéreas com finalidade foliar e saídas de produto foliar para a fazenda (bomba)."""
    colunas = ["data", "fazenda_id", "fazenda", "meio", "produtos", "area_ha"]
    ae = _listar("aplicacoes_aereas", inicio, fim, fazenda_ids)
    ae = ae[ae["finalidade"] == FINALIDADE_FOLIAR]
    sa = db.movimentos(inicio, fim, tipos=["SAIDA"])
    sa = sa[(sa["classe"] == CLASSE_FOLIAR) & sa["fazenda_id"].notna() & (sa["motivo"] != db.MOTIVO_GRANEL)]
    if fazenda_ids:
        sa = sa[sa["fazenda_id"].isin([int(i) for i in fazenda_ids])]
    sa = sa.assign(meio=MEIO_BOMBA, produtos=[f"{p} ({q:g} {u})" for p, q, u in
                                               zip(sa["produto"], sa["quantidade"], sa["unidade"].fillna(""))])
    df = pd.concat([ae[colunas], sa[colunas]], ignore_index=True)
    df["fazenda_id"] = df["fazenda_id"].astype(int)
    return df.sort_values(["data", "fazenda"], ascending=[False, True], ignore_index=True)


def situacao_foliar(hoje=None) -> pd.DataFrame:
    """Uma linha por fazenda ativa: última aplicação de foliar, quando vence a próxima e a situação."""
    hoje = pd.Timestamp(hoje or pd.Timestamp.today()).normalize()
    intervalo, aviso = int(db.config("foliar_intervalo")), int(db.config("foliar_aviso"))
    faz = db.fazendas(True)[["id", "nome"]].rename(columns={"id": "fazenda_id", "nome": "fazenda"})
    apl = aplicacoes_foliar(fim=hoje)
    # a mais recente de cada fazenda (no mesmo dia, junta os meios e produtos)
    ultima = apl[apl["data"] == apl.groupby("fazenda_id")["data"].transform("max")]
    ultima = ultima.groupby("fazenda_id", as_index=False).agg(
        ultima=("data", "max"), meio=("meio", lambda s: " + ".join(dict.fromkeys(s))),
        produtos=("produtos", lambda s: " + ".join(dict.fromkeys(s.dropna()))))
    df = faz.merge(ultima, on="fazenda_id", how="left")
    df["ultima"] = pd.to_datetime(df["ultima"])  # sem nenhuma aplicação a coluna viria vazia
    df["proxima"] = df["ultima"] + pd.Timedelta(days=intervalo)
    df["dias"] = (df["proxima"] - hoje).dt.days
    df["situacao"] = [SEM_REGISTRO if pd.isna(d) else VENCIDA if d < 0 else EM_BREVE if d <= aviso else EM_DIA
                      for d in df["dias"]]
    ordem = {VENCIDA: 0, EM_BREVE: 1, EM_DIA: 2, SEM_REGISTRO: 3}
    return (df.assign(_o=df["situacao"].map(ordem)).sort_values(["_o", "dias", "fazenda"])
              .drop(columns="_o").reset_index(drop=True))
