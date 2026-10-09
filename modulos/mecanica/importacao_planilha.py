"""Importação da planilha do almoxarifado no formato usado pela Kitagawa.

A planilha tem várias abas, de dois tipos que o sistema reconhece pelo cabeçalho:
- **Estoque** (PRODUTO / CÓDIGO / MARCA / QUANTIDADE / VENDEDOR / MÁQUINA / ESTOQUE MÍNIMO): vira o cadastro
  de peças com o saldo de cada almoxarifado (a cidade sai do nome da aba: "SFS ..." = São Francisco,
  "... BARRETOS" = Barretos).
- **Saídas** (DATA / PRODUTO / QUANTIDADE / FROTA / FAZENDA / RESPONSÁVEL): vira o histórico de retiradas
  (com máquina, fazenda/setor e quem retirou), ligado à peça pelo código ou pelo nome.

Aqui só há regras puras (sem Streamlit e sem banco), para serem fáceis de testar.
"""
import hashlib
import math
import numbers
import re
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from .estoque_logica import normalizar, numero_qtd, qtd_permitida, sugerir_unidade

ESTOQUE = "estoque"
SAIDAS = "saidas"

SAO_FRANCISCO = "São Francisco"
BARRETOS = "Barretos"

UNIDADES_CONTADAS = {"un", "pç", "kit", "jg", "cx"}


# ---------------------------------------------------------------------------
# Quantidades escritas à mão: "2 [40L]", "1 PACOTE DE 100 PEÇAS", "500 ML", "[18KG] 1"...
# ---------------------------------------------------------------------------

@dataclass
class Quantidade:
    qtd: float
    unidade: str = None      # None = só o número, sem unidade escrita
    embalagem: str = ""      # balde, galão, cx, pct...
    fator: float = 1         # quanto vem em cada embalagem (na unidade)


_NUM = r"(\d+(?:[.,]\d+)?)"
_MEDIDA = r"(LITROS?|LTS?|L|ML|KG|G)"
_UNIDADE = r"(LITROS?|LTS?|L|ML|KG|G|UNIDADES?|UND|UN|PECAS?|PCS?|PC|CAIXAS?|CX|BALDES?|GALOES|GALAO)"
_CONVERSAO = {
    "L": ("L", 1), "LT": ("L", 1), "LTS": ("L", 1), "LITRO": ("L", 1), "LITROS": ("L", 1), "ML": ("L", 0.001),
    "KG": ("kg", 1), "G": ("kg", 0.001),
    "UN": ("un", 1), "UND": ("un", 1), "UNIDADE": ("un", 1), "UNIDADES": ("un", 1),
    "PC": ("pç", 1), "PCS": ("pç", 1), "PECA": ("pç", 1), "PECAS": ("pç", 1),
    "CX": ("cx", 1), "CAIXA": ("cx", 1), "CAIXAS": ("cx", 1),
    "BALDE": ("un", 1), "BALDES": ("un", 1), "GALAO": ("un", 1), "GALOES": ("un", 1),
}


def _vazio(valor):
    return valor is None or (isinstance(valor, float) and math.isnan(valor)) or str(valor).strip() == ""


def _medida(numero, sigla):
    unidade, multiplicador = _CONVERSAO[sigla]
    return numero_qtd(numero_qtd(numero) * multiplicador), unidade


def embalagem_por_tamanho(tamanho, unidade):
    """Nome da embalagem pelo tamanho: 20 L = balde, 5 L = galão, 0,9 L = frasco."""
    if unidade == "L":
        return "balde" if tamanho >= 18 else "galão" if tamanho >= 2 else "frasco"
    if unidade == "kg":
        return "balde" if tamanho >= 10 else "pote"
    return "cx"


def interpretar_quantidade(valor):
    """Lê a quantidade como foi digitada na planilha. None = não deu para entender."""
    if _vazio(valor) or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return Quantidade(numero_qtd(valor))
    texto = normalizar(valor).upper().replace("'", " ").replace('"', " ")
    texto = re.sub(r"\s+", " ", texto).strip()
    if not re.search(r"\d", texto):
        return None

    # "[18KG] 1", "[900ML] 1": tamanho da embalagem e depois quantas embalagens
    achado = re.match(rf"^\[\s*{_NUM}\s*{_MEDIDA}\s*\]\s*{_NUM}$", texto)
    if achado:
        tamanho, unidade = _medida(achado.group(1), achado.group(2))
        quantas = numero_qtd(achado.group(3))
        return Quantidade(numero_qtd(tamanho * quantas), unidade, embalagem_por_tamanho(tamanho, unidade), tamanho)

    # "2 [40L]": quantas embalagens e o total entre colchetes
    achado = re.match(rf"^{_NUM}\s*\[\s*{_NUM}\s*{_MEDIDA}\s*\]$", texto)
    if achado:
        quantas = numero_qtd(achado.group(1))
        total, unidade = _medida(achado.group(2), achado.group(3))
        if quantas > 0:
            tamanho = numero_qtd(total / quantas)
            return Quantidade(total, unidade, embalagem_por_tamanho(tamanho, unidade), tamanho)
        return Quantidade(total, unidade)

    # "2 CAIXAS [40 UN]"
    achado = re.match(rf"^{_NUM}\s*(CAIXAS?|CX|PACOTES?|PCTS?)\s*\[\s*{_NUM}\s*(UNIDADES?|UND|UN|PECAS?|PCS?|PC)\s*\]$", texto)
    if achado:
        quantas, total = numero_qtd(achado.group(1)), numero_qtd(achado.group(3))
        unidade = _CONVERSAO[achado.group(4)][0]
        embalagem = "pct" if achado.group(2).startswith("P") else "cx"
        return Quantidade(total, unidade, embalagem, numero_qtd(total / quantas) if quantas else 1)

    # "1 PACOTE DE 100 PEÇAS", "6 PACOTES DE 50 PEÇAS E 2 DE 100 PEÇAS"
    if re.search(r"PACOTE|PCT|CAIXA|CX", texto):
        partes = re.findall(rf"{_NUM}\s*(?:PACOTES?|PCTS?|CAIXAS?|CX)?\s*(?:DE|COM|C/)\s*{_NUM}\s*(PECAS?|PCS?|PC|UNIDADES?|UND|UN)\b", texto)
        if partes:
            total = numero_qtd(sum(numero_qtd(a) * numero_qtd(b) for a, b, _ in partes))
            unidade = _CONVERSAO[partes[0][2]][0]
            embalagem = "pct" if re.search(r"PACOTE|PCT", texto) else "cx"
            return Quantidade(total, unidade, embalagem, numero_qtd(partes[0][1]))
        # "13 CAIXAS", "1 [CAIXA]", "1 CAIXA [50 DE CADA]"
        achado = re.match(rf"^{_NUM}\s*\[?\s*(CAIXAS?|CX|PACOTES?|PCTS?)\b", texto)
        if achado:
            return Quantidade(numero_qtd(achado.group(1)), "cx")

    achado = re.search(rf"{_NUM}\s*{_UNIDADE}\b", texto)
    if achado:
        qtd, unidade = _medida(achado.group(1), achado.group(2))
        return Quantidade(qtd, unidade)

    achado = re.search(_NUM, texto)
    return Quantidade(numero_qtd(achado.group(1))) if achado else None


def converter_para_unidade(quantidade, unidade_peca):
    """Quantidade lida -> unidade da peça. None se as unidades não combinam (ex.: L numa peça contada)."""
    if quantidade.unidade is None or quantidade.unidade == unidade_peca:
        return quantidade.qtd
    if quantidade.unidade in UNIDADES_CONTADAS and unidade_peca in UNIDADES_CONTADAS:
        return quantidade.qtd
    return None


# ---------------------------------------------------------------------------
# Códigos, marcas e nomes
# ---------------------------------------------------------------------------

_CNPJ = re.compile(r"(CNPJ\s*:?\s*)?\d{2}\.?\d{3}\.?\d{3}\s*/\s*\d{4}\s*-?\s*\d{2}")


def limpar_codigo(valor):
    """Código da peça como texto. Retorna (código principal, outros códigos, observação).

    Ignora traços de preenchimento, CNPJ e números curtos (lote); "PSD 460/1" continua um código só,
    "CXT33665/0901100008" vira o principal CXT33665 com o outro guardado."""
    if _vazio(valor):
        return "", [], ""
    if isinstance(valor, float) and valor == int(valor):
        valor = int(valor)
    texto = re.sub(r"['\"`´]", "", str(valor)).strip().upper()
    observacao = ""
    if _CNPJ.search(texto):
        observacao = "CNPJ do fornecedor: " + _CNPJ.search(texto).group(0).replace("CNPJ", "").strip(" :")
        texto = _CNPJ.sub(" ", texto)
    if not re.search(r"[A-Z0-9]", texto) or re.fullmatch(r"[X\-\s.]*", texto):
        return "", [], observacao

    juntas = []
    for parte in (p.strip() for p in texto.split("/")):
        if not parte:
            continue
        if juntas and len(re.sub(r"[^A-Z0-9]", "", parte)) <= 2:
            juntas[-1] += "/" + parte  # sufixo curto faz parte do código (PSD460/1, GIO4/7)
        else:
            juntas.append(parte)
    codigos = []
    for parte in juntas:
        codigo = re.sub(r"\s+", "", parte)
        codigo = re.sub(r"-{2,}", "", codigo).strip("-.")
        if codigo and re.search(r"[A-Z0-9]", codigo):
            codigos.append(codigo)
    lotes = [c for c in codigos if re.fullmatch(r"\d{1,3}", c)]
    validos = [c for c in codigos if c not in lotes]
    if lotes and not validos:
        observacao = "; ".join(x for x in (observacao, "Lote/ref. na planilha: " + ", ".join(lotes)) if x)
    if not validos:
        return "", [], observacao
    return validos[0], validos[1:], observacao


def chave_codigo(codigo):
    """Código só com letras e números, para comparar 'ARS 889' com 'ARS889'."""
    return re.sub(r"[^A-Z0-9]", "", normalizar(codigo).upper())


_JOHN_DEERE = {"JHONNDEERE", "JHONDEERE", "JOHNDEERE", "JHONDERE", "JOHNDERE", "JHONNDERE", "JOHMDEERE", "JD"}


def limpar_marca(valor):
    """Marca padronizada ('JHONN DEERE' -> 'JOHN DEERE'). Retorna (marca, unidade sugerida pela marca)."""
    if _vazio(valor) or isinstance(valor, (int, float)):
        return "", None
    texto = re.sub(r"\s+", " ", str(valor)).strip()
    unidade = None
    if re.search(r"LITRO", normalizar(texto).upper()):
        unidade = "L"
        texto = re.sub(r"\s*/\s*LITRO\S*", "", texto, flags=re.IGNORECASE).strip()
    if not re.search(r"[A-Za-z0-9]", texto) or re.fullmatch(r"[Xx\-\s.]+", texto):
        return "", unidade
    if re.sub(r"[^A-Z]", "", normalizar(texto).upper()) in _JOHN_DEERE:
        return "JOHN DEERE", unidade
    return texto.upper(), unidade


def limpar_nome(valor):
    if _vazio(valor):
        return ""
    if isinstance(valor, float) and valor == int(valor):
        valor = int(valor)
    return re.sub(r"\s+", " ", str(valor)).strip().upper()


def parece_nome(texto):
    """'SELO MECANICO 5/8' é nome; 'ARS 223' ou 'RE 541922' é código."""
    return bool(re.search(r"\b[A-Z]{5,}\b", normalizar(texto).upper()))


_REGRAS_CATEGORIA = [
    (r"\b(filtro|fitro|elemento filtrante)", "Filtros"),
    (r"^(oleo|graxa|fluido|lubrificante|aditivo|querosene|arla)\b|\b(spirax|rimula|tellus|dot ?[345]|b12|coll ?gard|radcoll)\b",
     "Lubrificantes e Fluidos"),
    (r"\b(rolamento|rolo conico|mancal)", "Rolamentos"),
    (r"\b(correia|corrente|polia)", "Correias e Correntes"),
    (r"\b(mangueira|hidraulic|engate rapido|flexivel)", "Hidráulica e Mangueiras"),
    (r"\b(rele|sensor|lampada|farol|interruptor|contator|botao|honimetro|horimetro|bateria|motor limpador|chicote)", "Elétrica"),
    (r"\b(paraf|porca|arruela|pino|fixador|abrac|grampo|rebite)", "Fixação"),
    (r"\b(retentor|junta|vedacao|selo|coifa|anel|o-?ring)", "Vedação"),
    (r"\b(faca|facao|talisca|lamina)", "Facas e Corte"),
    (r"\b(cruzeta|cardan|embreagem|sincroniz|homocinetica|cambio)", "Transmissão"),
    (r"\b(camara d|pneu|protetor radial|esteira|rolete)", "Rodagem e Esteiras"),
    (r"\b(freio|pastilha|lona de freio|cilindro de roda|cilindro mestre)", "Freios"),
    (r"\b(bomba d.?agua|bronzina|cabecote|compressor|virabrequim)", "Motor"),
]


def sugerir_categoria(nome, aba=""):
    """Categoria pelo nome: vale a regra cuja palavra aparece primeiro ('MANGUEIRA ... OLEO' = mangueira)."""
    texto = normalizar(nome)
    achados = []
    for ordem, (padrao, categoria) in enumerate(_REGRAS_CATEGORIA):
        achado = re.search(padrao, texto)
        if achado:
            achados.append((achado.start(), ordem, categoria))
    if achados:
        return min(achados)[2]
    if "filtro" in normalizar(aba):
        return "Filtros"
    if "lubrificante" in normalizar(aba):
        return "Lubrificantes e Fluidos"
    return "Outros"


def codigo_gerado(*partes):
    """Código estável para itens sem código na planilha (ex.: SC-3F9A2C)."""
    base = "|".join(" ".join(normalizar(p).split()) for p in partes)
    return "SC-" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:6].upper()


def detectar_almoxarifado(nome_aba):
    texto = normalizar(nome_aba).upper()
    if "BARRETOS" in texto:
        return BARRETOS
    if re.search(r"\bSFS\b|SAO FRANCISCO", texto):
        return SAO_FRANCISCO
    return None


# ---------------------------------------------------------------------------
# Leitura das abas
# ---------------------------------------------------------------------------

@dataclass
class Aba:
    nome: str
    tipo: str                     # ESTOQUE ou SAIDAS
    almoxarifado: str = None
    colunas: dict = field(default_factory=dict)
    linhas: list = field(default_factory=list)   # [(nº da linha no Excel, {campo: valor})]


_CAMPOS_CABECALHO = [
    ("data", lambda t: t.startswith("DATA")),
    ("codigo", lambda t: "CODIGO" in t),
    ("produto", lambda t: t.startswith("PRODUTO") or t in ("DESCRICAO", "PECA", "ITEM")),
    ("marca", lambda t: t.startswith("MARCA") or t == "FABRICANTE"),
    ("quantidade", lambda t: t.startswith("QUANTIDADE") or t in ("QTD", "QTDE", "SALDO")),
    ("fornecedor", lambda t: t in ("VENDEDOR", "FORNECEDOR")),
    ("maquina", lambda t: t.startswith("MAQUINA") or t == "APLICACAO"),
    ("minimo", lambda t: "MINIMO" in t),
    ("frota", lambda t: t.startswith("FROTA")),
    ("fazenda", lambda t: t.startswith("FAZENDA") or t in ("SETOR", "DESTINO")),
    ("responsavel", lambda t: t.startswith("RESPONSAVEL") or t.startswith("FUNCIONARIO")),
    ("lote", lambda t: t.startswith("LOTE")),
]


def _mapear_cabecalho(celulas):
    mapa = {}
    for indice, valor in enumerate(celulas):
        if _vazio(valor):
            continue
        texto = re.sub(r"\s+", " ", normalizar(valor).upper()).strip()
        for campo, regra in _CAMPOS_CABECALHO:
            if campo not in mapa and regra(texto):
                mapa[campo] = indice
                break
    return mapa


def _e_cabecalho(mapa):
    return "quantidade" in mapa and ("produto" in mapa or "codigo" in mapa)


def _cabecalho_com_secao(celulas):
    """Cabeçalho da aba ou de uma seção no meio dela. Retorna (mapa de colunas, tipo de peça da seção).

    Seções como "ROLAMENTOS | CODIGO | QUANTIDADE" ou "PEÇAS VARIADAS | CODIGO | QUANTIDADE" têm o título na
    coluna do produto: em "ROLAMENTOS" essa coluna traz a marca (o nome vira "ROLAMENTO <código>"); nas outras,
    o nome da peça."""
    mapa = _mapear_cabecalho(celulas)
    if not _e_cabecalho(mapa) or "produto" in mapa:
        return mapa, None
    usadas = set(mapa.values())
    for indice, valor in enumerate(celulas):
        if indice in usadas or _vazio(valor) or not isinstance(valor, str):
            continue
        titulo = re.sub(r"\s+", " ", normalizar(valor).upper()).strip()
        if titulo.startswith("ROLAMENTO"):
            return {**mapa, "marca": indice}, "ROLAMENTO"
        return {**mapa, "produto": indice}, None
    return mapa, None


def ler_abas(linhas_por_aba):
    """`linhas_por_aba`: {nome da aba: lista de linhas (tuplas de células)}. Retorna as abas reconhecidas."""
    abas = []
    for nome, linhas in linhas_por_aba.items():
        for posicao, celulas in enumerate(linhas[:6]):
            mapa, tipo_peca = _cabecalho_com_secao(celulas)
            if _e_cabecalho(mapa):
                break
        else:
            continue
        tipo = SAIDAS if "data" in mapa else ESTOQUE
        aba = Aba(nome=nome.strip(), tipo=tipo, almoxarifado=detectar_almoxarifado(nome), colunas=mapa)
        for numero, celulas in enumerate(linhas[posicao + 1:], start=posicao + 2):
            if tipo == ESTOQUE:
                novo, novo_tipo = _cabecalho_com_secao(celulas)
                if _e_cabecalho(novo) and "data" not in novo:
                    mapa, tipo_peca = novo, novo_tipo  # começa outra seção na mesma aba
                    continue
            valores = {c: (celulas[i] if i < len(celulas) else None) for c, i in mapa.items()}
            if any(not _vazio(v) for k, v in valores.items() if k in ("produto", "codigo", "quantidade")):
                if tipo_peca:
                    valores["tipo_peca"] = tipo_peca
                aba.linhas.append((numero, valores))
        abas.append(aba)
    return abas


def ler_planilha(arquivo):
    """Abre o .xlsx (caminho ou arquivo enviado) e reconhece as abas."""
    from openpyxl import load_workbook

    livro = load_workbook(arquivo, data_only=True, read_only=True)
    try:
        return ler_abas({ws.title: [tuple(l) for l in ws.iter_rows(values_only=True)] for ws in livro.worksheets})
    finally:
        livro.close()


# ---------------------------------------------------------------------------
# Catálogo (abas de estoque)
# ---------------------------------------------------------------------------

COLUNAS_CATALOGO = [
    "Acao", "Codigo", "Nome", "Marca", "Categoria", "Unidade", "Quantidade_Atual", "Por_Almoxarifado",
    "Quantidade_Minima", "Embalagem_Compra", "Qtd_Por_Embalagem", "Fornecedor", "Maquinas", "Observacoes", "Origem",
    "Linhas_Planilha", "Repetida_Na_Aba", "Uma_Linha", "Detalhe_Linhas", "Saldos", "Minimos",
]


def _tamanho_no_nome(nome):
    """'SPIRAX S4TXM 20L' -> (20, 'L'); 'TINTA 3L' -> (3, 'L')."""
    achado = re.search(rf"{_NUM}\s*{_MEDIDA}\b", normalizar(nome).upper())
    if not achado:
        return None
    return _medida(achado.group(1), achado.group(2))


def _maquinas(valor):
    if _vazio(valor):
        return []
    if isinstance(valor, float) and valor == int(valor):
        valor = int(valor)
    maquinas = []
    for parte in re.split(r"[/;,]", str(valor)):
        parte = re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", parte)).strip().upper()
        if parte and not re.fullmatch(r"X+|DCA|-+", parte):
            maquinas.append(parte)
    return maquinas


def _tem_digito(valor):
    return not _vazio(valor) and bool(re.search(r"\d", str(valor)))


def separar_codigo_marca(valor):
    """Código e marca escritos juntos na coluna do código: 'R10020 DELA ROSA' -> ('R10020', 'DELA ROSA');
    só a marca ('AGCO', 'TUROTEST') -> ('', 'AGCO'). Retorna None quando é só o código."""
    if _vazio(valor) or not isinstance(valor, str):
        return None
    texto = re.sub(r"\s+", " ", valor).strip().upper()
    if not re.search(r"\d", texto):
        return ("", texto) if re.search(r"[A-Z]{3,}", texto) and not re.fullmatch(r"[X\-\s.]+", texto) else None
    achado = re.fullmatch(r"([A-Z0-9][A-Z0-9\-./]*\d[A-Z0-9\-./]*)\s+([A-Z][A-Z ]{2,})", texto)
    return (achado.group(1), achado.group(2)) if achado else None


_NOME_DE_LUBRIFICANTE = re.compile(r"^(oleo|graxa|fluido|lubrificante|aditivo|querosene|arla|dot|b12|coll|radcoll)\b")


def _nome_de_oleo(nome, aba):
    """Nas abas de lubrificantes, '15 W 40', 'SPIRAX' ou '433' viram 'OLEO 15W40', 'OLEO SPIRAX', 'OLEO 433'."""
    if "lubrificante" not in normalizar(aba) or _NOME_DE_LUBRIFICANTE.search(normalizar(nome)):
        return nome
    if sugerir_categoria(nome) not in ("Outros", "Lubrificantes e Fluidos"):
        return nome  # peça anotada na aba de lubrificantes (parafuso, arruela...)
    return "OLEO " + re.sub(r"(\d+)\s*W\s*-?\s*(\d+)", r"\1W\2", nome)


def _linha_estoque(aba, numero, valores):
    """Converte uma linha de aba de estoque num item do catálogo (ou None para linha vazia)."""
    tem_produto = "produto" in valores
    tipo_peca = valores.get("tipo_peca")
    bruto_codigo, bruto_marca = valores.get("codigo"), valores.get("marca")
    if tipo_peca and _tem_digito(bruto_marca) and not _tem_digito(bruto_codigo):
        bruto_codigo, bruto_marca = bruto_marca, bruto_codigo  # marca e código digitados trocados
    if tem_produto and _vazio(bruto_marca) and separar_codigo_marca(bruto_codigo):
        bruto_codigo, bruto_marca = separar_codigo_marca(bruto_codigo)
    nome = limpar_nome(valores.get("produto")) if tem_produto else ""
    codigo, outros, nota_codigo = limpar_codigo(bruto_codigo)
    marca, unidade_marca = limpar_marca(bruto_marca)
    if tipo_peca and codigo:
        nome = f"{tipo_peca} {codigo}"
    if not codigo and isinstance(bruto_marca, (int, float)) and not _vazio(bruto_marca) and len(str(int(bruto_marca))) >= 6:
        codigo = str(int(bruto_marca))  # código digitado na coluna MARCA
    if not tem_produto and not tipo_peca:
        texto = limpar_nome(valores.get("codigo"))
        if texto and parece_nome(texto):
            nome, codigo, outros = texto, "", []
        elif codigo:
            nome = f"FILTRO {codigo}" if "filtro" in normalizar(aba.nome) else codigo
    if not nome and not codigo:
        return None
    if not nome:
        nome = codigo
    nome_planilha = nome
    nome = _nome_de_oleo(nome, aba.nome)

    bruto_qtd = valores.get("quantidade")
    lida = interpretar_quantidade(bruto_qtd)
    erros, notas = [], [n for n in (nota_codigo,) if n]
    if outros:
        notas.append("Outros códigos: " + ", ".join(outros))
    if not _vazio(valores.get("lote")):
        notas.append(f"Lote: {limpar_nome(valores.get('lote'))}")

    embalagem, fator = "", 1
    if lida is None:
        if not _vazio(bruto_qtd):
            erros.append(f"quantidade ilegível ('{bruto_qtd}')")
        lida = Quantidade(0)
    qtd = lida.qtd
    sugerida = sugerir_unidade(nome)
    if lida.unidade:
        unidade = lida.unidade
        embalagem, fator = lida.embalagem, lida.fator
    elif unidade_marca:
        unidade = unidade_marca
    elif sugerida in ("L", "kg"):
        tamanho = _tamanho_no_nome(nome)
        if tamanho and tamanho[1] == sugerida:
            unidade = sugerida
            embalagem, fator = embalagem_por_tamanho(tamanho[0], sugerida), tamanho[0]
            qtd = numero_qtd(qtd * tamanho[0])
        else:
            unidade = "un"  # só o número de embalagens, sem o tamanho: conta embalagens
            if sugerir_categoria(nome, aba.nome) == "Lubrificantes e Fluidos":
                notas.append("Quantidade em embalagens (a planilha não diz quantos litros/kg cada uma tem)")
    else:
        unidade = sugerida or "un"
    if not qtd_permitida(qtd, unidade):
        erros.append(f"quantidade com vírgula ({qtd}) numa peça contada em {unidade}")

    if not _vazio(bruto_qtd) and not isinstance(bruto_qtd, (int, float)):
        notas.append(f"Quantidade na planilha: '{str(bruto_qtd).strip()}'")

    minimo = interpretar_quantidade(valores.get("minimo"))
    fornecedor, _ = limpar_marca(valores.get("fornecedor"))
    return {
        "Codigo": codigo,
        "Nome": nome,
        "Nome_Planilha": nome_planilha,
        "Marca": marca,
        "Categoria": sugerir_categoria(nome, aba.nome),
        "Unidade": unidade,
        "Qtd": qtd,
        "Minimo": minimo.qtd if minimo else 0,
        "Embalagem_Compra": embalagem,
        "Qtd_Por_Embalagem": fator if embalagem else 1,
        "Fornecedor": fornecedor,
        "Maquinas": _maquinas(valores.get("maquina")),
        "Notas": notas,
        "Erros": erros,
        "Origem": f"{aba.nome} (linha {numero})",
    }


def _marcas_combinam(a, b):
    return not a or not b or chave_codigo(a) == chave_codigo(b)


def _unidades_combinam(a, b):
    return a == b or (a in UNIDADES_CONTADAS and b in UNIDADES_CONTADAS)


def montar_catalogo(abas, codigos_existentes=(), uma_linha=None):
    """Junta as abas de estoque num catálogo único, com o saldo de cada almoxarifado.

    A mesma peça (mesmo código e marca) em linhas ou abas diferentes vira uma peça só, com os saldos somados
    por almoxarifado. Mesmo código com marca diferente vira outra peça (código com sufixo -2).

    Quando a mesma peça aparece em mais de uma linha da MESMA aba, `uma_linha` (códigos) diz quais contam uma
    linha só (a maior quantidade) em vez de somar. `None` = automático: só quando as linhas são vizinhas e têm a
    mesma quantidade (o jeito típico de digitar duas vezes). A coluna Repetida_Na_Aba mostra os casos para conferir.
    """
    existentes = {str(c).strip().upper() for c in codigos_existentes}
    itens = OrderedDict()
    erros = []
    for aba in abas:
        if aba.tipo != ESTOQUE:
            continue
        almox = aba.almoxarifado or aba.nome
        for numero, valores in aba.linhas:
            item = _linha_estoque(aba, numero, valores)
            if item is None:
                continue
            nome_planilha = item.pop("Nome_Planilha")
            if item["Erros"]:
                erros.append(item)
                continue
            codigo = item["Codigo"] or codigo_gerado(nome_planilha, item["Marca"])
            base, sufixo = codigo, 1
            while codigo in itens and not (
                _marcas_combinam(itens[codigo]["Marca"], item["Marca"])
                and _unidades_combinam(itens[codigo]["Unidade"], item["Unidade"])
            ):
                sufixo += 1
                codigo = f"{base}-{sufixo}"
            if sufixo > 1:
                item["Notas"].append(f"Código {base} já usado por outra peça na planilha; cadastrada como {codigo}")
            linha = (aba.nome, almox, numero, item.pop("Qtd"))
            if codigo not in itens:
                item["Codigo"] = codigo
                item["Linhas"] = [linha]
                item["Minimos"] = {almox: item.pop("Minimo")}
                item["Origens"] = [item.pop("Origem")]
                itens[codigo] = item
                continue
            atual = itens[codigo]  # mesma peça em outra linha
            atual["Linhas"].append(linha)
            atual["Minimos"][almox] = max(atual["Minimos"].get(almox, 0), item["Minimo"])
            atual["Origens"].append(item["Origem"])
            atual["Marca"] = atual["Marca"] or item["Marca"]
            atual["Fornecedor"] = atual["Fornecedor"] or item["Fornecedor"]
            atual["Maquinas"] += [m for m in item["Maquinas"] if m not in atual["Maquinas"]]
            atual["Notas"] += [n for n in item["Notas"] if n not in atual["Notas"]]
            if not atual["Embalagem_Compra"] and item["Embalagem_Compra"]:
                atual["Embalagem_Compra"], atual["Qtd_Por_Embalagem"] = item["Embalagem_Compra"], item["Qtd_Por_Embalagem"]

    linhas = []
    for codigo, item in itens.items():
        _calcular_saldos(item, uma_linha)
        linhas.append(_linha_catalogo(item, "Já cadastrada" if codigo.upper() in existentes else "Nova"))
    for item in erros:
        item["Linhas"] = []
        item.setdefault("Minimos", {})
        item["Origens"] = [item.get("Origem", "")]
        _calcular_saldos(item, uma_linha)
        linhas.append(_linha_catalogo(item, "Erro: " + "; ".join(item["Erros"])))
    return pd.DataFrame(linhas, columns=COLUNAS_CATALOGO)


def _calcular_saldos(item, uma_linha):
    """Saldo de cada almoxarifado a partir das linhas da planilha (somando ou contando uma linha por aba)."""
    from .estoque_logica import fmt_qtd

    por_aba = OrderedDict()
    for aba, almox, numero, qtd in item["Linhas"]:
        por_aba.setdefault((aba, almox), []).append((numero, qtd))
    repetida = any(len(l) > 1 for l in por_aba.values())
    vizinhas_iguais = any(
        b[0] - a[0] == 1 and a[1] == b[1]
        for l in por_aba.values() for a, b in zip(sorted(l), sorted(l)[1:])
    )
    so_uma = (item["Codigo"] in uma_linha) if uma_linha is not None else vizinhas_iguais
    saldos = OrderedDict()
    for (aba, almox), l in por_aba.items():
        qtd = max(q for _, q in l) if so_uma and len(l) > 1 else sum(q for _, q in l)
        saldos[almox] = numero_qtd(saldos.get(almox, 0) + qtd)
        if so_uma and len(l) > 1:
            nota = f"Linhas {', '.join(str(n) for n, _ in l)} da aba {aba} contadas como uma só"
            if nota not in item["Notas"]:
                item["Notas"].append(nota)
    item["Saldos"] = dict(saldos)
    item["Repetida"] = repetida
    item["Uma_Linha"] = bool(so_uma and repetida)
    item["Detalhe"] = "; ".join(f"{aba} linha {n}: {fmt_qtd(q)}" for aba, _, n, q in item["Linhas"])


def _linha_catalogo(item, acao):
    from .estoque_logica import fmt_qtd

    saldos = item.get("Saldos", {})
    return {
        "Acao": acao,
        "Codigo": item["Codigo"],
        "Nome": item["Nome"],
        "Marca": item["Marca"],
        "Categoria": item["Categoria"],
        "Unidade": item["Unidade"],
        "Quantidade_Atual": numero_qtd(sum(saldos.values())),
        "Por_Almoxarifado": " · ".join(f"{a}: {fmt_qtd(q)}" for a, q in saldos.items()),
        "Quantidade_Minima": numero_qtd(sum(item.get("Minimos", {}).values())),
        "Embalagem_Compra": item["Embalagem_Compra"],
        "Qtd_Por_Embalagem": item["Qtd_Por_Embalagem"],
        "Fornecedor": item["Fornecedor"],
        "Maquinas": "; ".join(item["Maquinas"]),
        "Observacoes": " | ".join(item["Notas"]),
        "Origem": "; ".join(item["Origens"]),
        "Linhas_Planilha": len(item.get("Linhas", [])),
        "Repetida_Na_Aba": bool(item.get("Repetida")),
        "Uma_Linha": bool(item.get("Uma_Linha")),
        "Detalhe_Linhas": item.get("Detalhe", ""),
        "Saldos": dict(saldos),
        "Minimos": dict(item.get("Minimos", {})),
    }


# ---------------------------------------------------------------------------
# Saídas (histórico de retiradas)
# ---------------------------------------------------------------------------

COLUNAS_SAIDAS = [
    "Situacao", "Data", "Produto", "Qtd_Planilha", "Quantidade", "Unidade", "Tipo", "Codigo", "Peca", "Almoxarifado",
    "Maquina", "Destino", "Responsavel", "Lote", "Origem", "Data_Hora",
]

OK = "✅ Ligada à peça"
SEM_PECA = "❓ Sem peça no estoque"
AMBIGUA = "❓ Mais de uma peça parecida"
UNIDADE_DIFERENTE = "⚠️ Unidade diferente"
ILEGIVEL = "⚠️ Quantidade ilegível"
JA_CADASTRADA = "⏭️ Peça já cadastrada (não importa)"
IGNORADA = "⏭️ Ignorada"

_PALAVRAS_VAZIAS = {"OLEO", "DE", "DO", "DA", "DOS", "DAS", "D", "P", "PARA", "COM", "C", "E", "O", "A"}


def _tokens(texto):
    texto = normalizar(texto).upper()
    texto = re.sub(r"(\d+)\s*W\s*-?\s*(\d+)", r"\1W\2", texto)  # 15 W 40, 85W-140 -> 15W40, 85W140
    return [t for t in re.split(r"[^A-Z0-9]+", texto) if t]


def chave_produto(texto):
    return " ".join(_tokens(texto))


def _data(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, numbers.Real) and not isinstance(valor, bool) and 20000 <= valor <= 80000:
        # célula de data formatada como número no Excel (dias desde 30/12/1899)
        return (datetime(1899, 12, 30) + timedelta(days=int(valor))).date()
    if isinstance(valor, str):
        texto = valor.strip().split(" ")[0].split("T")[0]  # ignora a hora ("05/10/2026 08:30")
        for formato in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
            try:
                return datetime.strptime(texto, formato).date()
            except ValueError:
                pass
    return None


def _frota(valor):
    if _vazio(valor):
        return ""
    if isinstance(valor, float) and valor == int(valor):
        valor = int(valor)
    texto = re.sub(r"\s+", " ", str(valor)).strip()
    if not re.search(r"\d", texto):
        return ""
    texto = re.sub(r"\s*,\s*", ", ", texto)
    return "Frota " + re.sub(r"\bE\b", "e", texto.upper())


def _pessoa(valor):
    if _vazio(valor) or not isinstance(valor, str):
        return ""
    texto = re.sub(r"\s+", " ", valor).strip()
    return "" if re.fullmatch(r"[-\s.]*", texto) else texto.title()


class IndicePecas:
    """Procura a peça de uma saída pelo código citado no nome ou pelas palavras do nome."""

    def __init__(self, pecas):
        self.pecas = {}
        self.por_codigo = {}
        for p in pecas:
            codigo = str(p["Codigo"])
            nome_tokens = {t for t in _tokens(p["Nome"]) if t not in _PALAVRAS_VAZIAS}
            todos = nome_tokens | {t for t in _tokens(p.get("Marca", "")) if t not in _PALAVRAS_VAZIAS}
            chaves = {chave_codigo(codigo)} | {chave_codigo(o) for o in p.get("Outros_Codigos", [])}
            todos |= chaves
            self.pecas[codigo] = {"nome": p["Nome"], "unidade": p["Unidade"], "nome_tokens": nome_tokens, "todos": todos,
                                  "locais": set(p.get("Locais") or ())}
            for chave in chaves:
                if len(chave) >= 4 and re.search(r"\d", chave):
                    self.por_codigo.setdefault(chave, set()).add(codigo)
        self._cache = {}

    def procurar(self, produto, almoxarifado=None):
        """Retorna (código ou None, situação, detalhe). Empate: prefere a peça do mesmo almoxarifado."""
        chave = (chave_produto(produto), almoxarifado)
        if chave in self._cache:
            return self._cache[chave]
        resultado = self._procurar(produto, almoxarifado)
        self._cache[chave] = resultado
        return resultado

    def _procurar(self, produto, almoxarifado=None):
        brutos = re.sub(r"\s+", " ", normalizar(produto).upper()).split(" ")
        candidatos_codigo = [chave_codigo(t) for t in brutos]
        candidatos_codigo += [chave_codigo(a + b) for a, b in zip(brutos, brutos[1:])]
        for chave in candidatos_codigo:
            achados = self.por_codigo.get(chave)
            if achados and len(achados) == 1:
                return next(iter(achados)), OK, ""
        palavras = {t for t in _tokens(produto) if t not in _PALAVRAS_VAZIAS}
        if not palavras:
            return None, SEM_PECA, ""
        candidatos = [c for c, p in self.pecas.items() if palavras <= p["todos"]]
        if len(candidatos) > 1 and almoxarifado:
            mesmo_local = [c for c in candidatos if almoxarifado in self.pecas[c]["locais"]]
            if mesmo_local:
                candidatos = mesmo_local
        if len(candidatos) > 1:
            exatos = [c for c in candidatos if self.pecas[c]["nome_tokens"] == palavras]
            if len(exatos) == 1:
                candidatos = exatos
        if len(candidatos) == 1:
            return candidatos[0], OK, ""
        if candidatos:
            nomes = ", ".join(f"{self.pecas[c]['nome']} ({c})" for c in candidatos[:4])
            return None, AMBIGUA, nomes + (" …" if len(candidatos) > 4 else "")
        return None, SEM_PECA, ""


def _linhas_saida(abas):
    for aba in abas:
        if aba.tipo != SAIDAS:
            continue
        for numero, valores in aba.linhas:
            yield aba, numero, valores


def contar_sem_data(abas):
    return sum(1 for _, _, v in _linhas_saida(abas) if _data(v.get("data")) is None)


def montar_saidas(abas, catalogo, pecas_existentes=None, vinculos=None, criar_faltantes=False):
    """Lê as abas de saídas e liga cada linha a uma peça.

    `catalogo`: DataFrame de `montar_catalogo` (as peças que vão ser importadas).
    `pecas_existentes`: DataFrame com Codigo/Nome/Marca/Unidade das peças já cadastradas no sistema.
    `vinculos`: {chave_produto: código} escolhidos à mão na tela ('' = ignorar o produto).
    `criar_faltantes`: produtos sem peça viram peças novas (saldo final zero) para o histórico entrar
    (os que batem com mais de uma peça continuam pendentes, para escolher qual é).
    Retorna (saídas, peças novas criadas a partir das saídas).
    """
    vinculos = vinculos or {}
    validos = catalogo[~catalogo["Acao"].str.startswith("Erro")] if not catalogo.empty else catalogo
    importadas = set(validos.loc[validos["Acao"] == "Nova", "Codigo"]) if not validos.empty else set()
    pecas = [
        {"Codigo": r["Codigo"], "Nome": r["Nome"], "Marca": r["Marca"], "Unidade": r["Unidade"], "Locais": list(r["Saldos"]),
         "Outros_Codigos": re.findall(r"Outros códigos: ([^|]+)", r["Observacoes"] or "")[0].split(", ")
         if "Outros códigos:" in (r["Observacoes"] or "") else []}
        for _, r in validos.iterrows()
    ]
    if pecas_existentes is not None and not pecas_existentes.empty:
        ja = {p["Codigo"] for p in pecas}
        pecas += [
            {"Codigo": r["Codigo"], "Nome": r["Nome"], "Marca": r.get("Marca", ""), "Unidade": r["Unidade"]}
            for _, r in pecas_existentes.iterrows() if r["Codigo"] not in ja
        ]
    indice = IndicePecas(pecas)
    unidade_de = {p["Codigo"]: p["Unidade"] for p in pecas}
    nome_de = {p["Codigo"]: p["Nome"] for p in pecas}

    linhas = []
    for aba, numero, valores in _linhas_saida(abas):
        dia = _data(valores.get("data"))
        produto = limpar_nome(valores.get("produto"))
        if dia is None or not produto or re.fullmatch(r"[-\s.]*", produto):
            continue
        fazenda = valores.get("fazenda")
        maquina = _frota(valores.get("frota"))
        destino = ""
        if isinstance(fazenda, (int, float)) and not _vazio(fazenda):
            maquina = maquina or _frota(fazenda)  # número da frota digitado na coluna FAZENDA
        elif isinstance(fazenda, str):
            destino = re.sub(r"\s+", " ", fazenda).strip().upper()
            if re.fullmatch(r"[-\s.]*", destino):
                destino = ""
        tipo = "Devolução" if normalizar(destino).startswith("devolu") else "Saída"
        if tipo == "Devolução":
            destino = ""
        lida = interpretar_quantidade(valores.get("quantidade"))
        linha = {
            "Data": dia, "Produto": produto, "Qtd_Planilha": "" if _vazio(valores.get("quantidade")) else str(valores.get("quantidade")).strip(),
            "Quantidade": None, "Unidade": "", "Tipo": tipo, "Codigo": "", "Peca": "", "Almoxarifado": aba.almoxarifado or "",
            "Maquina": maquina, "Destino": destino, "Responsavel": _pessoa(valores.get("responsavel")),
            "Lote": limpar_nome(valores.get("lote")), "Origem": f"{aba.nome} (linha {numero})", "_lida": lida,
        }
        chave = chave_produto(produto)
        if chave in vinculos:
            codigo, situacao, detalhe = (vinculos[chave] or None), (OK if vinculos[chave] else IGNORADA), ""
        else:
            codigo, situacao, detalhe = indice.procurar(produto, aba.almoxarifado)
        linha["Situacao"] = situacao + (f": {detalhe}" if detalhe else "")
        linha["Codigo"] = codigo or ""
        linhas.append(linha)

    novas = []
    if criar_faltantes:
        faltantes = OrderedDict()
        for linha in linhas:
            # "mais de uma peça parecida" fica para escolher na tela: a peça existe, não se cria outra
            if linha["Situacao"].startswith(SEM_PECA):
                faltantes.setdefault(chave_produto(linha["Produto"]), []).append(linha)
        for chave, grupo in faltantes.items():
            unidades = Counter(l["_lida"].unidade for l in grupo if l["_lida"] and l["_lida"].unidade)
            nome = grupo[0]["Produto"]
            unidade = unidades.most_common(1)[0][0] if unidades else (sugerir_unidade(nome) or "un")
            if unidade == "cx":
                unidade = "un"
            codigo = codigo_gerado(chave)
            novas.append({
                "Acao": "Nova (das saídas)", "Codigo": codigo, "Nome": nome, "Marca": "",
                "Categoria": sugerir_categoria(nome), "Unidade": unidade, "Quantidade_Atual": 0, "Por_Almoxarifado": "",
                "Quantidade_Minima": 0, "Embalagem_Compra": "", "Qtd_Por_Embalagem": 1, "Fornecedor": "", "Maquinas": "",
                "Observacoes": "Cadastrada a partir do histórico de saídas da planilha (não estava nas abas de estoque)",
                "Origem": grupo[0]["Origem"], "Linhas_Planilha": 0, "Repetida_Na_Aba": False, "Uma_Linha": False,
                "Detalhe_Linhas": "", "Saldos": {}, "Minimos": {},
            })
            unidade_de[codigo], nome_de[codigo] = unidade, nome
            importadas.add(codigo)
            for linha in grupo:
                linha["Codigo"], linha["Situacao"] = codigo, OK

    for linha in linhas:
        lida = linha.pop("_lida")
        codigo = linha["Codigo"]
        if not codigo:
            continue
        linha["Peca"] = nome_de.get(codigo, "")
        unidade = unidade_de.get(codigo, "un")
        linha["Unidade"] = unidade
        if codigo not in importadas:
            linha["Situacao"] = JA_CADASTRADA
            continue
        if lida is None:
            linha["Situacao"] = ILEGIVEL
            continue
        qtd = converter_para_unidade(lida, unidade)
        if qtd is None:
            linha["Situacao"] = f"{UNIDADE_DIFERENTE}: planilha em {lida.unidade}, peça em {unidade}"
            continue
        if qtd <= 0 or not qtd_permitida(qtd, unidade):
            linha["Situacao"] = f"{ILEGIVEL}: {linha['Qtd_Planilha']}"
            continue
        linha["Quantidade"] = qtd

    # Horário: meio-dia, na ordem da planilha, para manter a sequência dentro do mesmo dia
    por_dia = Counter()
    for linha in sorted(linhas, key=lambda l: l["Data"]):
        momento = datetime.combine(linha["Data"], datetime.min.time()) + timedelta(hours=12, seconds=por_dia[linha["Data"]])
        por_dia[linha["Data"]] += 1
        linha["Data_Hora"] = momento.strftime("%Y-%m-%d %H:%M:%S")

    saidas = pd.DataFrame(linhas, columns=COLUNAS_SAIDAS)
    return saidas, pd.DataFrame(novas, columns=COLUNAS_CATALOGO)


def saidas_prontas(saidas):
    """Só as linhas que serão gravadas (ligadas a peça nova, com quantidade válida)."""
    if saidas.empty:
        return saidas
    return saidas[(saidas["Situacao"] == OK) & saidas["Quantidade"].notna()]


def produtos_pendentes(saidas):
    """Produtos das saídas que não acharam peça (para ligar à mão na tela)."""
    if saidas.empty:
        return pd.DataFrame(columns=["Chave", "Produto", "Situacao", "Saidas", "Exemplo"])
    pendentes = saidas[saidas["Situacao"].str.startswith(SEM_PECA) | saidas["Situacao"].str.startswith(AMBIGUA)
                       | saidas["Situacao"].str.startswith(IGNORADA)]
    if pendentes.empty:
        return pd.DataFrame(columns=["Chave", "Produto", "Situacao", "Saidas", "Exemplo"])
    grupos = pendentes.assign(Chave=pendentes["Produto"].map(chave_produto)).groupby("Chave", sort=False)
    return pd.DataFrame([
        {"Chave": chave, "Produto": g["Produto"].iloc[0], "Situacao": g["Situacao"].iloc[0], "Saidas": len(g),
         "Exemplo": f"{g['Qtd_Planilha'].iloc[0]} · {g['Origem'].iloc[0]}"}
        for chave, g in grupos
    ]).sort_values("Saidas", ascending=False, kind="stable").reset_index(drop=True)
