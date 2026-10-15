"""Importa da planilha do cliente o histórico da lavoura: chuvas, colheita, voos (drone/avião) e chegadas a granel.

Formato (Estoque Kitagawa .xlsx), reconhecido pelo nome e pelo cabeçalho das abas:
- 'CHUVAS ...' ......... blocos por mês: uma linha com as datas e, abaixo, uma linha por fazenda (mm por dia).
                         Datas em vários formatos ('16,12,2024', '30.12.2024', '29/112024'); a coluna TOTAL
                         (digitada à mão) só é conferida, nunca importada.
- colheita ............. cabeçalho com 'TONELADA' e 'ATR' (ex.: aba 'Página48'): fazenda, data, t, ATR, AR.
- 'VOOS DRONE E AVIÃO' . fazendas nas linhas, datas nas colunas, finalidade na célula (pré-seca, maturador).
- 'CHEGADA(S) ... ROÇA'  data, produto, quantidade, área descarregada, responsável. A coluna 'QUANTIDADE T'
                         mistura toneladas (< 100, ex.: 48,44) e kg (ex.: 47000) — tudo vira kg.

ler() só lê (nada no banco); aplicar() grava. Reimportar a mesma planilha não duplica nada.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import openpyxl

from . import db, lavoura
from .utils import chave, limpar_nome, texto_ou_none

LIMITE_TONELADA = 100  # na chegada a granel, valores abaixo disto são toneladas; a partir disto, kg
_MESES = {"JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO"}
_NAO_FAZENDA = {"TOTAL", "DATA", "CHUVA", "CHUVAS", "FAZENDA", "APLICACOES", "MES"}
_RE_DATA = re.compile(r"^\s*(\d{1,2})\s*[/.,-]?\s*(\d{1,2})\s*[/.,-]\s*(\d{4})\s*$|^\s*(\d{1,2})\s*[/.,-]\s*(\d{2})(\d{4})\s*$")


def ler_data_cabecalho(valor) -> date | None:
    """Data de cabeçalho de coluna: datetime ou texto em vários formatos (inclusive '29/112024')."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if not isinstance(valor, str):
        return None
    m = _RE_DATA.match(valor)
    if not m:
        return None
    d, mes, ano = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
    try:
        return date(int(ano), int(mes), int(d))
    except ValueError:
        return None


def _numero(valor) -> float | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        s = valor.strip().replace(".", "").replace(",", ".") if "," in valor else valor.strip()
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _rotulo_de_mes(k: str) -> bool:
    """'ABRIL', 'MÊS 10/26', 'CHUVAS DO MÊS', 'CHUVAS DE DEZEMBRO 2024' (chave: sem acento nem espaço)."""
    return k in _MESES or bool(re.match(r"^MES\d", k)) or k.startswith("CHUVAS")


_NUM_MES = {m: i for i, m in enumerate(("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                        "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"), 1)}


def _mes_ano_do_titulo(texto: str) -> tuple[int | None, int | None]:
    """'CHUVAS DO MES DE DEZEMBRO 2023' -> (12, 2023); 'MÊS 10/26' -> (10, 2026); sem ano -> (mês, None)."""
    k = chave(texto)
    m = re.match(r"^MES(\d{2})(\d{2})$", k)
    if m:
        return int(m.group(1)), 2000 + int(m.group(2))
    mes = next((n for nome, n in _NUM_MES.items() if nome in k), None)
    ano = re.search(r"(20\d{2})", k)
    return mes, int(ano.group(1)) if ano else None


def _e_fazenda(texto) -> bool:
    k = chave(texto)
    return (bool(k) and k not in _NAO_FAZENDA and not k.startswith("TOTAL") and not _rotulo_de_mes(k)
            and not k.isdigit())


def _linhas(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


# ---------------------------------------------------------------- chuvas

def _inicio_de_bloco(r) -> bool:
    """Linha que abre um bloco de mês: tem datas, ou um rótulo de mês ('ABRIL', 'MÊS 10/26'), ou TOTAL em texto."""
    if any(ler_data_cabecalho(c) for c in r):
        return True
    textos = [chave(c) for c in r if isinstance(c, str) and c.strip()]
    return any(t.startswith("TOTAL") for t in textos) or bool(textos and _rotulo_de_mes(textos[0]))


def _ler_chuvas(ws, avisos: list, blocos: list) -> list:
    linhas = _linhas(ws)
    leituras = []
    titulo = (None, None)  # mês/ano do último título sem datas (ex.: "CHUVAS DO MES DE DEZEMBRO 2023")
    i = 0
    while i < len(linhas):
        if not _inicio_de_bloco(linhas[i]):
            i += 1
            continue
        datas = {j: d for j, c in enumerate(linhas[i]) if (d := ler_data_cabecalho(c))}
        rotulo = next((c.strip() for c in linhas[i] if isinstance(c, str) and c.strip()), "")
        if not datas:
            titulo = _mes_ano_do_titulo(rotulo)
        else:
            mes_t, ano_t = titulo
            erradas = {j: d for j, d in datas.items() if ano_t and d.year != ano_t and d.month == (mes_t or d.month)}
            if erradas:  # o título diz o ano; as datas foram digitadas com outro
                datas.update({j: d.replace(year=ano_t) for j, d in erradas.items()})
                anos = sorted({d.year for d in erradas.values()})
                avisos.append(f"{ws.title.strip()} linha {i + 1}: {len(erradas)} data(s) com ano "
                              f"{'/'.join(map(str, anos))} sob o título de {ano_t} — importadas como {ano_t}")
            titulo = (None, None)
        total = next((j for j, c in enumerate(linhas[i]) if isinstance(c, str) and chave(c).startswith("TOTAL")), None)
        primeira = min(datas) if datas else 1
        sem_cabecalho = {j for j, c in enumerate(linhas[i]) if j >= primeira and j not in datas and j != total}
        bloco = {"id": len(blocos), "aba": ws.title.strip(), "linha": i + 1, "rotulo": rotulo,
                 "meses": [], "leituras": 0, "mm": 0.0,
                 "sem_data": 0, "totais_diferentes": 0}
        i += 1
        while i < len(linhas) and not _inicio_de_bloco(linhas[i]):
            r = linhas[i]
            nome = next((c for c in r[:primeira] if isinstance(c, str) and c.strip()), None)
            if nome and _e_fazenda(nome):
                soma = 0.0
                for j, d in datas.items():
                    mm = _numero(r[j]) if j < len(r) else None
                    if mm and mm > 0:
                        leituras.append({"bloco": bloco["id"], "aba": bloco["aba"], "linha": i + 1, "data": d,
                                         "fazenda": limpar_nome(nome), "mm": mm})
                        soma += mm
                        bloco["leituras"] += 1
                bloco["mm"] += soma
                bloco["sem_data"] += sum(1 for j in sem_cabecalho if j < len(r) and (_numero(r[j]) or 0) > 0)
                tot = _numero(r[total]) if total is not None and total < len(r) else None
                if tot is not None and datas and abs(tot - soma) > 0.5:
                    bloco["totais_diferentes"] += 1
            i += 1
        bloco["meses"] = sorted({(r["data"].year, r["data"].month) for r in leituras if r["bloco"] == bloco["id"]})
        if bloco["sem_data"]:
            avisos.append(f"{bloco['aba']} linha {bloco['linha']} ({rotulo or 'bloco'}): {bloco['sem_data']} valor(es) "
                          "de chuva numa coluna sem data — não importados"
                          + ("" if datas else " (o bloco não tem nenhuma data no cabeçalho)"))
        blocos.append(bloco)
    return leituras


def chuvas_sem_repeticao(dados: dict) -> tuple[list, list]:
    """Mesma fazenda e dia em dois lugares: valor igual vira uma leitura; valor diferente, fica a primeira e
    sai um aviso. Retorna (leituras, avisos)."""
    vistos, saida, avisos = {}, [], []
    for r in dados["chuvas"]:
        k = (chave(r["fazenda"]), r["data"])
        if k in vistos:
            outra = vistos[k]
            if abs(outra["mm"] - r["mm"]) > 1e-9:
                avisos.append(f"{r['fazenda']} em {r['data']:%d/%m/%Y}: {outra['mm']:g} mm ({outra['aba']} linha "
                              f"{outra['linha']}) e {r['mm']:g} mm ({r['aba']} linha {r['linha']}) — ficou o primeiro")
            continue
        vistos[k] = r
        saida.append(r)
    return saida, avisos


# ---------------------------------------------------------------- colheita

def _ler_colheita(ws) -> list:
    linhas = _linhas(ws)
    saida = []
    frente = None
    cab = None
    for i, r in enumerate(linhas):
        textos = [chave(c) for c in r if isinstance(c, str)]
        if any("TONELADA" in t for t in textos) and "ATR" in textos:
            cab = i
            frente = texto_ou_none(r[0]) if isinstance(r[0], str) and "TONELADA" not in chave(r[0]) else None
            continue
        if cab is None or len(r) < 3:
            continue
        nome, d, ton = r[0], r[1], _numero(r[2])
        d = d.date() if isinstance(d, datetime) else d if isinstance(d, date) else None
        if not (isinstance(nome, str) and d and ton and ton > 0):
            continue
        m = re.match(r"^(.*?)\s+(\d{3,})$", nome.strip())  # 'ANDRÉ 38023': fazenda + código
        fazenda, codigo = (m.group(1), m.group(2)) if m else (nome, None)
        atr = _numero(r[3]) if len(r) > 3 else None
        ar = _numero(r[4]) if len(r) > 4 else None
        saida.append({"aba": ws.title.strip(), "linha": i + 1, "data": d, "fazenda": limpar_nome(fazenda),
                      "frente": frente, "toneladas": ton, "atr": atr or None, "ar": ar or None,
                      "observacao": f"Código {codigo}" if codigo else None})
    return saida


# ---------------------------------------------------------------- aplicações aéreas

def _finalidade(texto: str) -> str:
    k = chave(texto)
    if "MATURADOR" in k:
        return "Maturador"
    if "PRESECA" in k:
        return "Pré-seca"
    return "Outra"


def _ler_voos(ws) -> list:
    linhas = _linhas(ws)
    saida = []
    datas = {}
    for i, r in enumerate(linhas):
        achadas = {j: d for j, c in enumerate(r) if (d := ler_data_cabecalho(c))}
        if achadas:
            datas = achadas
            continue
        nome = r[0] if r else None
        if not (datas and isinstance(nome, str) and _e_fazenda(nome)):
            continue
        for j, d in datas.items():
            celula = texto_ou_none(r[j]) if j < len(r) else None
            if not celula:
                continue
            fin = _finalidade(celula)
            resto = re.sub(r"(?i)^\s*(matura\w*|pr[eé][\s-]*seca)\s*", "", celula).strip()
            saida.append({"aba": ws.title.strip(), "linha": i + 1, "data": d, "fazenda": limpar_nome(nome),
                          "finalidade": fin, "produtos": resto or None, "observacao": f"Planilha: {celula}"})
    return saida


# ---------------------------------------------------------------- chegadas a granel

def _ler_granel(ws, nomes_locais: set, avisos: list) -> list:
    linhas = _linhas(ws)
    saida = []
    cab = None
    for i, r in enumerate(linhas):
        textos = [chave(c) for c in r if isinstance(c, str)]
        if any(t.startswith("PRODUTO") for t in textos) and any(t.startswith("QUANTIDADE") for t in textos):
            cab = i
            continue
        if cab is None or len(r) < 4:
            continue
        d, produto, qtd, area = r[0], texto_ou_none(r[1]), _numero(r[2]), texto_ou_none(r[3])
        d = d.date() if isinstance(d, datetime) else d if isinstance(d, date) else None
        if not (d and produto and qtd and qtd > 0):
            continue
        onde = f"{ws.title.strip()} linha {i + 1}"
        if not area:
            avisos.append(f"{onde}: {produto} sem área descarregada — não importado")
            continue
        if "BARRAC" in chave(area) or chave(area) in nomes_locais:
            avisos.append(f"{onde}: {produto} ({qtd:g}) descarregado em '{area}', que é depósito e não área de "
                          "fazenda — não importado (lance como Entrada em 🔄 Movimentar)")
            continue
        talhao = None
        m = re.match(r"^(.*?)\s*\((.+)\)\s*$", area)  # 'SANTAL (SOQUEIRA)'
        if m:
            area, talhao = m.group(1), m.group(2).strip().title()
        toneladas = qtd < LIMITE_TONELADA
        kg = qtd * 1000 if toneladas else qtd
        if LIMITE_TONELADA <= qtd < 1000:
            avisos.append(f"{onde}: {produto} com {qtd:g} — importado como {qtd:g} kg; confira se não eram toneladas")
        saida.append({"aba": ws.title.strip(), "linha": i + 1, "data": d, "produto": limpar_nome(produto),
                      "kg": kg, "fazenda": limpar_nome(area), "talhao": talhao,
                      "responsavel": texto_ou_none(r[4]) if len(r) > 4 else None,
                      "observacao": f"Planilha: {qtd:g} ({'toneladas' if toneladas else 'kg'})"})
    return saida


# ---------------------------------------------------------------- leitura

def ler(caminho) -> dict:
    """Lê as abas da lavoura. Não grava nada."""
    wb = openpyxl.load_workbook(Path(caminho), data_only=True, read_only=True)
    avisos: list[str] = []
    chuvas, blocos, colheita, voos, granel = [], [], [], [], []
    nomes_locais = {chave(n) for n in db.locais(apenas_ativos=False)["nome"]}
    for ws in wb.worksheets:
        k = chave(ws.title)
        if "CHUVA" in k:
            chuvas += _ler_chuvas(ws, avisos, blocos)
        elif "VOOS" in k or "DRONE" in k:
            voos += _ler_voos(ws)
        elif "CHEGADA" in k and "DIESEL" not in k and "DIEESEL" not in k:
            granel += _ler_granel(ws, nomes_locais, avisos)
        else:
            colheita += _ler_colheita(ws)
    wb.close()
    diferentes = sum(b["totais_diferentes"] for b in blocos)
    if diferentes:
        avisos.append(f"Chuvas: em {diferentes} linha(s) o TOTAL digitado na planilha não bate com a soma dos dias "
                      "(o sistema usa os valores de cada dia)")
    # um nome por fazenda: 'CHAUÁ' e 'CHAUA' são a mesma (vale a grafia mais usada)
    registros = [r for lista in (chuvas, colheita, voos, granel) for r in lista]
    canonico = {}
    for nome, _ in Counter(r["fazenda"] for r in registros).most_common():
        canonico.setdefault(chave(nome), nome)
    for r in registros:
        r["fazenda"] = canonico[chave(r["fazenda"])]
    contagem = Counter(r["fazenda"] for r in registros)
    return {"chuvas": chuvas, "blocos": blocos, "colheita": colheita, "voos": voos, "granel": granel,
            "fazendas": dict(sorted(contagem.items())), "avisos": avisos}


def sugerir_fazendas(fazendas: dict[str, int]) -> dict:
    """Para cada nome da planilha (com quantas vezes aparece): id da fazenda cadastrada (pelo nome, por um nome
    antigo ou por um nome muito parecido, ex.: ISRRAEL → ISRAEL), outro nome da planilha muito parecido e mais
    usado (texto) ou None (cadastrar)."""
    faz = db.fazendas(False)
    por_chave = dict(zip(faz["chave"], faz["id"].astype(int)))
    apelidos = db.consulta("SELECT chave, fazenda_id FROM fazenda_apelidos")
    por_chave.update({k: int(v) for k, v in zip(apelidos["chave"], apelidos["fazenda_id"]) if k not in por_chave})
    planilha = {chave(n): n for n in fazendas}
    sugestao = {}
    for nome in fazendas:
        k = chave(nome)
        if k in por_chave:
            sugestao[nome] = por_chave[k]
            continue
        parecido = difflib.get_close_matches(k, list(por_chave), n=1, cutoff=0.85)
        if parecido:
            sugestao[nome] = por_chave[parecido[0]]
            continue
        outros = [c for c in planilha if c != k and fazendas[planilha[c]] > fazendas[nome]]
        parecido = difflib.get_close_matches(k, outros, n=1, cutoff=0.85)
        sugestao[nome] = planilha[parecido[0]] if parecido else None
    return sugestao


def _resolver(nome: str, mapa: dict, ids: dict, con, profundidade: int = 0) -> int:
    """Id da fazenda para o nome da planilha, seguindo o mapa (id, outro nome ou None = cadastrar)."""
    if nome in ids:
        return ids[nome]
    alvo = mapa.get(nome)
    if isinstance(alvo, str) and alvo != nome and profundidade < 5:
        fid = _resolver(alvo, mapa, ids, con, profundidade + 1)
    elif isinstance(alvo, int) and not isinstance(alvo, bool):
        fid = alvo
    else:
        fid = db.obter_ou_criar_fazenda(con, nome)
    atual = con.execute("SELECT nome FROM fazendas WHERE id = ?", (fid,)).fetchone()
    if atual and chave(nome) != chave(atual[0]):
        db._gravar_apelido(con, "fazendas", chave(nome), fid)  # próximas importações já reconhecem o nome
    ids[nome] = fid
    return fid


# ---------------------------------------------------------------- gravação

def aplicar(dados: dict, mapa_fazendas: dict, usuario: str | None = None) -> dict:
    """Grava o que ainda não está no sistema. mapa_fazendas: nome da planilha -> id de fazenda cadastrada,
    outro nome da planilha (junta com ele) ou None (cadastra)."""
    n = Counter()
    vez = Counter()  # linhas iguais na planilha (ex.: dois caminhões de 47 t no mesmo dia) entram todas;
    #                  a N-ª só é pulada se o banco já tiver N iguais (reimportar não duplica)
    leituras, _ = chuvas_sem_repeticao(dados)
    with db.transacao() as con:
        ids: dict[str, int] = {}
        for nome in dados["fazendas"]:
            _resolver(nome, mapa_fazendas, ids, con)

        for r in leituras:
            fid = ids[r["fazenda"]]
            if con.execute("SELECT 1 FROM chuvas WHERE fazenda_id = ? AND data = ?",
                           (fid, r["data"].isoformat())).fetchone():
                n["chuvas_existentes"] += 1
                continue
            lavoura.gravar_chuva(con, r["data"], fid, r["mm"], origem="planilha", usuario=usuario)
            n["chuvas"] += 1

        for r in dados["colheita"]:
            fid = ids[r["fazenda"]]
            assinatura = ("colheita", fid, r["data"], r["toneladas"], r["frente"] or "")
            vez[assinatura] += 1
            if con.execute("SELECT COUNT(*) FROM colheitas WHERE fazenda_id = ? AND data = ? AND toneladas = ? "
                           "AND COALESCE(frente, '') = ?",
                           (fid, r["data"].isoformat(), r["toneladas"], r["frente"] or "")).fetchone()[0] \
                    >= vez[assinatura]:
                n["colheita_existentes"] += 1
                continue
            lavoura.gravar_colheita(con, r["data"], fid, r["toneladas"], r["frente"], r["atr"], r["ar"],
                                    r["observacao"], origem="planilha", usuario=usuario)
            n["colheita"] += 1

        for r in dados["voos"]:
            fid = ids[r["fazenda"]]
            if con.execute("SELECT 1 FROM aplicacoes_aereas WHERE fazenda_id = ? AND data = ? "
                           "AND COALESCE(finalidade, '') = ?", (fid, r["data"].isoformat(), r["finalidade"])).fetchone():
                n["voos_existentes"] += 1
                continue
            lavoura.gravar_aplicacao(con, r["data"], fid, "Não informado", r["finalidade"], None, r["produtos"],
                                     None, r["observacao"], origem="planilha", usuario=usuario)
            n["voos"] += 1

        for r in dados["granel"]:
            fid = ids[r["fazenda"]]
            pid = db.obter_ou_criar_produto(con, r["produto"], unidade="KG")
            unidade = con.execute("SELECT unidade FROM produtos WHERE id = ?", (pid,)).fetchone()[0]
            if unidade not in ("KG", "T"):
                n["granel_unidade_diferente"] += 1
                continue
            qtd = r["kg"] / 1000 if unidade == "T" else r["kg"]
            assinatura = ("granel", pid, fid, r["data"], round(qtd, 3))
            vez[assinatura] += 1
            if con.execute("SELECT COUNT(*) FROM movimentos WHERE motivo = ? AND produto_id = ? AND fazenda_id = ? "
                           "AND data = ? AND ABS(quantidade - ?) < 0.001",
                           (db.MOTIVO_GRANEL, pid, fid, r["data"].isoformat(), qtd)).fetchone()[0] \
                    >= vez[assinatura]:
                n["granel_existentes"] += 1
                continue
            resp = db.obter_ou_criar_funcionario(con, r["responsavel"]) if r["responsavel"] else None
            lavoura.gravar_granel(con, r["data"], pid, qtd, fid, resp, talhao=r["talhao"],
                                  observacao=r["observacao"], origem="planilha", usuario=usuario)
            n["granel"] += 1
        db.auditar(con, "IMPORTAR", "lavoura", None,
                   f"Planilha: {n['chuvas']} chuvas, {n['colheita']} colheitas, {n['voos']} aplicações aéreas, "
                   f"{n['granel']} chegadas a granel", usuario=usuario)
    return dict(n)
