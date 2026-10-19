"""Importa a planilha 'Estoque Kitagawa 2026.xlsx' para o banco.

- Aba 'Geral' ............................. catálogo (princípio ativo, classe, concentração)
- Abas de estoque (Escritório, SFS Barracão, Brejo, Rio Velho, Santo Antônio, Bio Sala SFS)
                                            -> saldo inicial (INVENTARIO) por local, com validade
- Abas 'CONTROLE DE SAÍDAS ...' ........... histórico de saídas/devoluções (não mexe no saldo)

Uso pela linha de comando:  python importar.py "../Estoque Kitagawa 2026.xlsx"
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import openpyxl
import pandas as pd

from . import db
from .utils import chave, ler_data, ler_quantidade, ler_validade, normalizar_classe, sem_acento, texto_ou_none

PLANILHA_PADRAO = Path(__file__).resolve().parent.parent / "Estoque Kitagawa 2026.xlsx"

CABECALHOS = {"PRODUTO", "PRODUTOS", "ESTOQUE", "COLUNA1", ""}


def _aba(wb, *trechos):
    """Acha a aba pelo nome, ignorando acentos/maiúsculas/espaços."""
    for ws in wb.worksheets:
        k = chave(ws.title)
        if all(chave(t) in k for t in trechos):
            yield ws


def _linhas(ws):
    for linha in ws.iter_rows(values_only=True):
        if any(v not in (None, "") and str(v).strip() for v in linha):
            yield linha


def _col(linha, i):
    return linha[i] if i < len(linha) else None


def ler_planilha(caminho) -> dict:
    """Lê a planilha e devolve estruturas prontas para gravar (sem tocar no banco)."""
    wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)

    catalogo: dict[str, dict] = {}  # chave -> dados do produto

    def catalogar(nome, principio=None, classe=None, concentracao=None, forcar_classe=None):
        k = chave(nome)
        if not k or k in CABECALHOS:
            return None
        item = catalogo.setdefault(k, {"nome": nome, "unidades": Counter()})
        principio = texto_ou_none(principio)
        if principio and not item.get("principio_ativo"):
            item["principio_ativo"] = principio.upper()
        c = forcar_classe or normalizar_classe(classe)
        if c and not item.get("classe"):
            item["classe"] = c
        if concentracao not in (None, "") and not item.get("concentracao"):
            conc = str(concentracao).strip()
            if conc not in ("99", "999"):  # 99/999 na planilha = "não se aplica"
                item["concentracao"] = conc
        return k

    # ------------------------------------------------------------ catálogo
    for ws in _aba(wb, "GERAL"):
        for linha in _linhas(ws):
            catalogar(_col(linha, 0), _col(linha, 1), _col(linha, 2), _col(linha, 3))

    # ------------------------------------------------------------ estoques
    # (nome do local, trechos do nome da aba, coluna qtd, coluna validade, tem colunas de catálogo, classe forçada)
    abas_estoque = [
        ("ESCRITÓRIO", ("ESCRITORIO",), 5, 4, True, None),
        ("SFS BARRACÃO", ("SFS", "BARRAC"), 4, None, True, None),
        ("BREJO", ("BREJO",), 4, None, False, None),
        ("RIO VELHO", ("RIO", "VELHO"), 4, None, False, None),
        ("SANTO ANTÔNIO", ("SANTO", "ANTONIO"), 4, None, False, None),
        ("BIO SALA SFS", ("BIO", "SALA"), 4, 3, True, "Biológico"),
    ]
    estoques = []  # dicts: local, chave, qtd, unidade, validade, validade_obs
    avisos = []
    for local, trechos, col_qtd, col_val, tem_catalogo, classe_forcada in abas_estoque:
        for ws in _aba(wb, *trechos):
            em_epi = False
            for linha in _linhas(ws):
                nome = _col(linha, 0)
                k0 = chave(nome)
                if k0 in ("EPI", "COLUNA1"):
                    em_epi = True  # bloco de EPIs no fim da aba do barracão (ignorado)
                    continue
                if em_epi:  # EPIs ficam fora do controle de insumos
                    continue
                if tem_catalogo:
                    conc = _col(linha, 3) if col_val != 3 else None
                    k = catalogar(nome, _col(linha, 1), _col(linha, 2), conc, classe_forcada)
                else:
                    k = catalogar(nome, forcar_classe=classe_forcada)
                if not k:
                    continue
                bruto = _col(linha, col_qtd)
                qtd, unidade = ler_quantidade(bruto)
                if unidade:
                    catalogo[k]["unidades"][unidade] += 1
                validade, validade_obs = (None, None)
                if col_val is not None:
                    validade, validade_obs = ler_validade(_col(linha, col_val))
                    v = _col(linha, col_val)
                    if isinstance(v, (int, float)) and not catalogo[k].get("concentracao"):
                        catalogo[k]["concentracao"] = str(v)  # número na coluna validade = concentração
                if qtd is None and bruto not in (None, "") and str(bruto).strip():
                    avisos.append(f"{local}: quantidade não entendida para {nome!r}: {bruto!r}")
                if qtd:
                    estoques.append({"local": local, "chave": k, "qtd": qtd, "unidade": unidade,
                                     "validade": validade, "validade_obs": validade_obs})

    # ------------------------------------------------------------ saídas
    saidas = []
    vistos = set()
    ignoradas = 0
    # só "CONTROLE DE SAÍDAS (DE PRODUTOS)": a planilha também tem "CONTROLE DE SAIDA DE PEÇAS" e
    # "CONTROLE DE DIESEL", que não são insumos (viravam produtos e saídas falsos)
    for ws in (w for w in _aba(wb, "CONTROLE", "SAIDA") if "PECA" not in chave(w.title)):
        for linha in _linhas(ws):
            data_, produto, qtd_bruta, fazenda, funcionario = (_col(linha, i) for i in range(5))
            k = chave(produto)
            if not k or k in ("PRODUTO",) or "SAFRA" in k:
                continue
            d = ler_data(data_)
            qtd, unidade = ler_quantidade(qtd_bruta)
            if d is None or not qtd:
                ignoradas += 1
                avisos.append(f"Saída ignorada ({ws.title.strip()}): {data_!r} | {produto!r} | {qtd_bruta!r}")
                continue
            catalogar(produto)
            if unidade:
                catalogo[k]["unidades"][unidade] += 1
            fazenda_txt = texto_ou_none(fazenda) if not hasattr(fazenda, "year") else None
            devolucao = bool(fazenda_txt) and sem_acento(fazenda_txt).upper().startswith("DEVOLU")
            assinatura = (d, k, round(qtd, 4), chave(fazenda_txt))
            if assinatura in vistos:  # mesma linha nas duas abas de controle
                continue
            vistos.add(assinatura)
            saidas.append({
                "data": d, "chave": k, "qtd": qtd, "unidade": unidade,
                "tipo": "DEVOLUCAO" if devolucao else "SAIDA",
                "fazenda": None if devolucao else fazenda_txt,
                "funcionario": texto_ou_none(funcionario),
                "obs": f"Planilha: {qtd_bruta}".strip() if isinstance(qtd_bruta, str) else None,
            })
    wb.close()

    for item in catalogo.values():
        item["unidade"] = item["unidades"].most_common(1)[0][0] if item["unidades"] else "L"

    return {"catalogo": catalogo, "estoques": estoques, "saidas": saidas, "avisos": avisos,
            "saidas_ignoradas": ignoradas}


def importar(caminho=PLANILHA_PADRAO, data_inventario: date | None = None, substituir: bool = False) -> dict:
    """Grava a planilha no banco. Com substituir=True apaga tudo antes."""
    db.iniciar()
    dados = ler_planilha(caminho)
    data_inventario = data_inventario or date.today()
    if substituir:
        db.apagar_tudo()

    with db.transacao() as con:
        ids = {}
        for k, item in dados["catalogo"].items():
            ids[k] = db.obter_ou_criar_produto(
                con, item["nome"], principio_ativo=item.get("principio_ativo"), classe=item.get("classe"),
                concentracao=item.get("concentracao"), unidade=item["unidade"], observacao=item.get("observacao"),
            )

        # locais na ordem das abas
        local_ids = {}
        for nome in ("SFS BARRACÃO", "ESCRITÓRIO", "BIO SALA SFS", "BREJO", "RIO VELHO", "SANTO ANTÔNIO"):
            local_ids[nome] = db.obter_ou_criar_local(con, nome)

        # saldo inicial: soma linhas repetidas do mesmo produto no mesmo local
        agregados = defaultdict(lambda: {"qtd": 0.0, "validades": [], "obs": []})
        for e in dados["estoques"]:
            a = agregados[(e["local"], e["chave"])]
            a["qtd"] += e["qtd"]
            if e["validade"]:
                a["validades"].append(e["validade"])
            if e["validade_obs"]:
                a["obs"].append(e["validade_obs"])
        for (local, k), a in agregados.items():
            db.registrar(
                con, data=data_inventario, tipo="INVENTARIO", produto_id=ids[k], local_id=local_ids[local],
                quantidade=round(a["qtd"], 4), validade=min(a["validades"]) if a["validades"] else None,
                validade_obs="; ".join(a["obs"]) or None, observacao="Saldo importado da planilha",
                origem="planilha", auditar_registro=False,
            )

        barracao = local_ids["SFS BARRACÃO"]
        for s in dados["saidas"]:
            db.registrar(
                con, data=s["data"], tipo=s["tipo"], produto_id=ids[s["chave"]], quantidade=s["qtd"],
                local_id=barracao, fazenda_id=db.obter_ou_criar_fazenda(con, s["fazenda"]),
                funcionario_id=db.obter_ou_criar_funcionario(con, s["funcionario"]),
                observacao=s["obs"], afeta_estoque=False, origem="planilha", auditar_registro=False,
            )
        db.auditar(con, "IMPORTAR", "planilha", None,
                   f"{Path(caminho).name}: {len(dados['catalogo'])} produtos, {len(agregados)} saldos, "
                   f"{len(dados['saidas'])} lançamentos históricos")

    return {
        "produtos": len(dados["catalogo"]),
        "saldos": len(agregados),
        "saidas": sum(1 for s in dados["saidas"] if s["tipo"] == "SAIDA"),
        "devolucoes": sum(1 for s in dados["saidas"] if s["tipo"] == "DEVOLUCAO"),
        "ignoradas": dados["saidas_ignoradas"],
        "avisos": dados["avisos"],
    }


# ---------------------------------------------------------------- importação assistida (analisar → conferir → aplicar)

LOCAIS_PADRAO = ("SFS BARRACÃO", "ESCRITÓRIO", "BIO SALA SFS", "BREJO", "RIO VELHO", "SANTO ANTÔNIO")
CRIAR_NOVO = "➕ Cadastrar como produto novo"


def agregar_estoques(dados) -> dict:
    """Soma linhas repetidas do mesmo produto no mesmo local."""
    agregados = defaultdict(lambda: {"qtd": 0.0, "validades": [], "obs": []})
    for e in dados["estoques"]:
        a = agregados[(e["local"], e["chave"])]
        a["qtd"] += e["qtd"]
        if e["validade"]:
            a["validades"].append(e["validade"])
        if e["validade_obs"]:
            a["obs"].append(e["validade_obs"])
    return agregados


def _assinatura_saida(data_, produto_id, qtd, fazenda) -> tuple:
    """fazenda: id do cadastro (ou a chave do nome, se a fazenda ainda não existe)."""
    return (str(data_)[:10], int(produto_id), round(float(qtd), 3), fazenda)


def _ids_fazendas() -> dict:
    """chave do nome -> id da fazenda, incluindo nomes antigos de fazendas mescladas."""
    ids = dict(db.consulta("SELECT chave, fazenda_id FROM fazenda_apelidos").itertuples(index=False))
    ids.update(dict(db.consulta("SELECT chave, id FROM fazendas").itertuples(index=False)))
    return {k: int(v) for k, v in ids.items()}


def analisar(dados) -> dict:
    """Compara a planilha com o que já está no sistema, sem gravar nada."""
    import difflib

    prods = db.produtos()
    por_chave = dict(zip(prods["chave"], prods["id"].astype(int)))
    nomes = dict(zip(prods["id"].astype(int), prods["nome"]))
    apelidos = dict(db.consulta("SELECT chave, produto_id FROM produto_apelidos").itertuples(index=False))

    reconhecidos, nao_reconhecidos = {}, []
    for k, item in dados["catalogo"].items():
        pid = por_chave.get(k) or apelidos.get(k)
        if pid:
            reconhecidos[k] = int(pid)
            continue
        parecidos = difflib.get_close_matches(k, list(por_chave), n=1, cutoff=0.82) if len(k) >= 4 else []
        sugestao = int(por_chave[parecidos[0]]) if parecidos else None
        nao_reconhecidos.append({"chave": k, "nome_planilha": item["nome"].strip().upper(),
                                 "sugestao_id": sugestao, "sugestao": nomes.get(sugestao),
                                 "semelhanca": round(difflib.SequenceMatcher(None, k, parecidos[0]).ratio() * 100)
                                 if parecidos else None})

    agregados = agregar_estoques(dados)
    saldos = db.saldos()
    saldo_sist = {(r.local, int(r.produto_id)): float(r.saldo) for r in saldos.itertuples()}
    comparacao = []
    sugeridos = {n["chave"]: n["sugestao_id"] for n in nao_reconhecidos if n["sugestao_id"]}
    for (local, k), a in agregados.items():
        pid = reconhecidos.get(k) or sugeridos.get(k)  # nome parecido: compara com o produto sugerido
        atual = saldo_sist.get((local, pid), 0.0) if pid else 0.0
        comparacao.append({"local": local, "chave": k, "produto": dados["catalogo"][k]["nome"].strip().upper(),
                           "planilha": round(a["qtd"], 4), "sistema": round(atual, 4),
                           "diferenca": round(a["qtd"] - atual, 4), "reconhecido": k in reconhecidos})

    existentes = set()
    if reconhecidos:
        mov = db.consulta("SELECT data, produto_id, quantidade, fazenda_id FROM movimentos "
                          "WHERE tipo IN ('SAIDA', 'DEVOLUCAO')")
        existentes = {_assinatura_saida(r.data, r.produto_id, r.quantidade,
                                        None if pd.isna(r.fazenda_id) else int(r.fazenda_id))
                      for r in mov.itertuples()}
    faz_ids = _ids_fazendas()

    def fazenda_de(nome):
        k = chave(nome)
        return faz_ids.get(k, k or None)

    novas = [s for s in dados["saidas"]
             if not (s["chave"] in reconhecidos
                     and _assinatura_saida(s["data"], reconhecidos[s["chave"]], s["qtd"], fazenda_de(s["fazenda"]))
                     in existentes)]
    datas = [s["data"] for s in dados["saidas"]]
    return {
        "reconhecidos": reconhecidos, "nao_reconhecidos": nao_reconhecidos, "comparacao": comparacao,
        "saidas_total": len(dados["saidas"]), "saidas_novas": novas,
        "periodo": (min(datas), max(datas)) if datas else None, "banco_vazio": db.banco_vazio(),
    }


def aplicar(dados, analise, mapa: dict, *, atualizar_saldos: bool, importar_saidas: bool, data_inventario,
            zerar_ausentes: bool = False, saidas_descontam: bool = False, nome_arquivo: str = "planilha",
            progresso=None) -> dict:
    """Grava sem apagar nada: ajustes de contagem e/ou saídas novas. mapa: chave da planilha -> id do produto
    (None = cadastrar novo). Os nomes ligados a produtos existentes viram apelidos (reconhecidos da próxima vez)."""
    progresso = progresso or (lambda f, t: None)
    resultado = {"produtos_novos": 0, "apelidos": 0, "ajustes": 0, "zerados": 0, "saidas": 0, "devolucoes": 0}
    with db.transacao() as con:
        ids = dict(analise["reconhecidos"])
        usados = {k for (_, k) in agregar_estoques(dados)} if atualizar_saldos else set()
        if importar_saidas:
            usados |= {s["chave"] for s in analise["saidas_novas"]}
        progresso(0.05, "Cadastrando produtos e nomes...")
        for k in sorted(usados - set(ids)):
            item = dados["catalogo"][k]
            destino = mapa.get(k)
            if destino:
                con.execute("INSERT INTO produto_apelidos (chave, produto_id) VALUES (?, ?) "
                            "ON CONFLICT (chave) DO UPDATE SET produto_id = excluded.produto_id", (k, int(destino)))
                ids[k] = int(destino)
                resultado["apelidos"] += 1
            else:
                ids[k] = db.obter_ou_criar_produto(
                    con, item["nome"], principio_ativo=item.get("principio_ativo"), classe=item.get("classe"),
                    concentracao=item.get("concentracao"), unidade=item["unidade"])
                resultado["produtos_novos"] += 1

        local_ids = {n: db.obter_ou_criar_local(con, n) for n in LOCAIS_PADRAO}
        obs = f"Contagem importada da planilha {nome_arquivo}"
        if atualizar_saldos:
            progresso(0.2, "Conferindo saldos...")
            saldo_sist = {(int(r.local_id), int(r.produto_id)): float(r.saldo) for r in db.saldos().itertuples()}
            # junta nomes diferentes da planilha que viraram o mesmo produto (apelidos) no mesmo local;
            # senão cada nome seria comparado sozinho com o saldo inteiro do produto
            por_produto = defaultdict(lambda: {"qtd": 0.0, "validades": [], "obs": []})
            for (local, k), a in agregar_estoques(dados).items():
                b = por_produto[(local_ids[local], ids[k])]
                b["qtd"] += a["qtd"]
                b["validades"] += a["validades"]
                b["obs"] += a["obs"]
            agregados = agregar_estoques(dados)
            for i, ((lid, pid), a) in enumerate(por_produto.items()):
                dif = round(a["qtd"] - saldo_sist.get((lid, pid), 0.0), 4)
                if dif:
                    db.registrar(con, data=data_inventario, tipo="AJUSTE", produto_id=pid, local_id=lid,
                                 quantidade=dif, motivo="Contagem de inventário", observacao=obs,
                                 validade=min(a["validades"]) if a["validades"] else None,
                                 validade_obs="; ".join(a["obs"]) or None, origem="planilha",
                                 auditar_registro=False)
                    resultado["ajustes"] += 1
                if i % 25 == 0:
                    progresso(0.2 + 0.4 * i / max(len(por_produto), 1), "Conferindo saldos...")
            if zerar_ausentes:
                na_planilha = {(local_ids[l], ids[k]) for (l, k) in agregados}
                locais_planilha = {local_ids[l] for (l, _) in agregados}
                for (lid, pid), saldo in saldo_sist.items():
                    if lid in locais_planilha and (lid, pid) not in na_planilha and round(saldo, 4) != 0:
                        db.registrar(con, data=data_inventario, tipo="AJUSTE", produto_id=pid, local_id=lid,
                                     quantidade=-round(saldo, 4), motivo="Contagem de inventário",
                                     observacao=obs + " (não consta na planilha)", origem="planilha",
                                     auditar_registro=False)
                        resultado["zerados"] += 1

        if importar_saidas:
            barracao = local_ids["SFS BARRACÃO"]
            novas = analise["saidas_novas"]
            # confere de novo já com os nomes ligados nesta tela: um nome desconhecido ligado a um produto
            # que já tem essa saída (ex.: produto renomeado) não pode lançá-la duas vezes
            existentes = {_assinatura_saida(r["data"], r["produto_id"], r["quantidade"], r["fazenda_id"])
                          for r in con.execute("SELECT data, produto_id, quantidade, fazenda_id FROM movimentos "
                                               "WHERE tipo IN ('SAIDA', 'DEVOLUCAO')")}
            for i, s in enumerate(novas):
                fid = db.obter_ou_criar_fazenda(con, s["fazenda"])
                assinatura = _assinatura_saida(s["data"], ids[s["chave"]], s["qtd"], fid)
                if assinatura in existentes:
                    continue
                existentes.add(assinatura)
                db.registrar(con, data=s["data"], tipo=s["tipo"], produto_id=ids[s["chave"]], quantidade=s["qtd"],
                             local_id=barracao, fazenda_id=fid,
                             funcionario_id=db.obter_ou_criar_funcionario(con, s["funcionario"]),
                             observacao=s["obs"], afeta_estoque=saidas_descontam, origem="planilha",
                             auditar_registro=False)
                resultado["saidas" if s["tipo"] == "SAIDA" else "devolucoes"] += 1
                if i % 25 == 0:
                    progresso(0.6 + 0.35 * i / max(len(novas), 1), "Lançando saídas novas...")

        db.auditar(con, "IMPORTAR", "planilha", None,
                   f"{nome_arquivo} (atualização): {resultado['ajustes']} ajuste(s) de saldo, "
                   f"{resultado['zerados']} zerado(s), {resultado['saidas']} saída(s) e {resultado['devolucoes']} "
                   f"devolução(ões) novas, {resultado['produtos_novos']} produto(s) novo(s), "
                   f"{resultado['apelidos']} nome(s) ligado(s) a produtos existentes", None, resultado)
    progresso(1.0, "Pronto.")
    return resultado


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    caminho = Path(sys.argv[1]) if len(sys.argv) > 1 else PLANILHA_PADRAO
    r = importar(caminho, substituir=True)
    print({k: v for k, v in r.items() if k != "avisos"})
    for aviso in r["avisos"]:
        print(" -", aviso)
