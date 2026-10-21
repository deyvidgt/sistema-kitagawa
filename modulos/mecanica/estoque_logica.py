"""Regras de negócio do estoque que não dependem do Streamlit (fáceis de testar)."""
import math
import re
import unicodedata
from urllib.parse import quote

import pandas as pd


def normalizar(texto):
    """Minúsculas e sem acentos, para buscas tolerantes ('oleo' acha 'Óleo')."""
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return texto.encode("ascii", "ignore").decode("ascii").lower().strip()


def brl(valor):
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        valor = 0.0
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _float(valor):
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(numero) else numero


def situacao(atual, minimo):
    atual, minimo = _float(atual), _float(minimo)
    if atual <= 0:
        return "🔴 Em falta"
    if atual <= minimo:
        return "🟡 Repor"
    return "🟢 OK"


def nivel_percentual(atual, minimo, maximo):
    """Quanto do estoque ideal está ocupado (0-100). Sem máximo, usa 2x o mínimo."""
    referencia = _float(maximo) or 2 * _float(minimo)
    if referencia <= 0:
        return 100 if _float(atual) > 0 else 0
    return int(max(0, min(100, round(100 * _float(atual) / referencia))))


# ---------------------------------------------------------------------------
# Unidades, quantidades com vírgula e embalagens de compra
# ---------------------------------------------------------------------------

UNIDADES_FRACIONADAS = {"L", "kg", "m"}  # aceitam quantidade com vírgula (ex.: 2,5 L)
EMBALAGENS_PADRAO = ["cx", "pct", "balde", "galão", "tambor", "rolo", "fardo", "jg", "kit", "saco", "lata"]


def unidade_fracionada(unidade):
    return str(unidade or "").strip() in UNIDADES_FRACIONADAS


def numero_qtd(valor):
    """Converte para número (aceita '2,5'). Inteiros ficam int; o resto vira float com 3 casas."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return 0
    if isinstance(valor, str):
        texto = valor.strip()
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        valor = float(texto) if texto else 0
    valor = round(float(valor), 3)
    return int(valor) if valor == int(valor) else valor


def qtd_permitida(valor, unidade):
    """Peças contadas (un, pç, kit…) só aceitam número inteiro; L, kg e m aceitam vírgula."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return False
    return unidade_fracionada(unidade) or abs(numero - round(numero)) < 1e-9


def fmt_qtd(valor, unidade=None):
    """Quantidade no padrão brasileiro: 1.250 · 2,5 · 0,125 (sem zeros sobrando)."""
    try:
        numero = round(float(valor), 3)
    except (TypeError, ValueError):
        return str(valor or "")
    if numero == int(numero):
        texto = f"{int(numero):,}".replace(",", ".")
    else:
        inteiro, decimal = f"{numero:.3f}".rstrip("0").split(".")
        texto = f"{int(inteiro):,}".replace(",", ".") + "," + decimal
        if numero < 0 and not texto.startswith("-"):
            texto = "-" + texto
    return f"{texto} {unidade}" if unidade else texto


def fator_embalagem(fator):
    try:
        fator = float(fator or 1)
    except (TypeError, ValueError):
        return 1.0
    return fator if fator > 0 else 1.0


def tem_embalagem(embalagem, fator):
    return bool(str(embalagem or "").strip()) and fator_embalagem(fator) != 1


def descrever_embalagem(embalagem, fator, unidade):
    """Ex.: 'cx c/ 100 pç', 'balde de 20 L'. Vazio quando não há embalagem."""
    if not tem_embalagem(embalagem, fator):
        return ""
    ligacao = "de" if unidade_fracionada(unidade) else "c/"
    return f"{embalagem} {ligacao} {fmt_qtd(fator)} {unidade}"


def unidade_de_compra(embalagem, fator, unidade):
    """Como a peça é comprada: (rótulo, fator). Sem embalagem, compra-se na própria unidade."""
    if tem_embalagem(embalagem, fator):
        return descrever_embalagem(embalagem, fator, unidade), fator_embalagem(fator)
    return str(unidade or "un"), 1.0


def embalagens_para_quantidade(qtd_base, fator, unidade):
    """Quantas embalagens fechadas cobrem a quantidade (arredonda para cima)."""
    fator = fator_embalagem(fator)
    if fator == 1:
        return numero_qtd(qtd_base) if unidade_fracionada(unidade) else math.ceil(round(float(qtd_base), 6))
    return math.ceil(round(float(qtd_base) / fator, 6))


# Ordem importa: primeiro o que é contado (um "filtro de óleo" é contado em unidades, não em litros).
_REGRAS_CONTADAS = [
    (r"\b(filtro|lampada|rele|fusivel|bateria|farol|sensor|cartucho)\b", "un"),
    (r"\b(kit|reparo)\b", "kit"),
    (r"\b(jogo|jg)\b", "jg"),
    (r"\b(parafuso|porca|arruela|rebite|pino|contrapino|abracadeira|grampo|faca|sapata|cruzeta|bico|junta|correia|rolamento|retentor|bucha)\b", "pç"),
]
_REGRAS_A_GRANEL = [
    (r"\b(oleo|fluido|aditivo|arla|diesel|gasolina|liquido|desengraxante|thinner|solvente)\b", "L"),
    (r"\bgraxa\b", "kg"),
    (r"\b(mangueira hidraulica|fio|cabo eletrico|corrente de rolo|tubo)\b|\bmetro\b|\bpor metro\b", "m"),
]


def sugerir_unidade(nome):
    """Sugere a unidade pelo nome da peça (ex.: 'Óleo 15W40' -> 'L', 'Parafuso M12' -> 'pç'). None = sem palpite."""
    texto = normalizar(nome)
    if not texto:
        return None
    for padrao, unidade in _REGRAS_CONTADAS:
        if re.search(padrao, texto):
            return unidade
    if re.search(r"\d+(?:[.,]\d+)?\s*(l|lt|litros?)\b", texto):
        return "L"
    if re.search(r"\d+(?:[.,]\d+)?\s*kg\b", texto):
        return "kg"
    for padrao, unidade in _REGRAS_A_GRANEL:
        if re.search(padrao, texto):
            return unidade
    return None


_REGRA_EMBALAGEM = re.compile(
    r"\b(caixa|cx|pacote|pct|balde|galao|tambor|rolo|fardo|saco|lata)\b\s*(?:de|com|c/|c\/)?\s*(\d+(?:[.,]\d+)?)\s*"
    r"(l|lt|litros?|kg|m|metros?|un|unidades?|pc|pcs|pecas?)?\b"
)
_NOME_EMBALAGEM = {"caixa": "cx", "cx": "cx", "pacote": "pct", "pct": "pct", "galao": "galão", "balde": "balde",
                   "tambor": "tambor", "rolo": "rolo", "fardo": "fardo", "saco": "saco", "lata": "lata"}


def sugerir_embalagem(nome):
    """Lê a embalagem do nome: 'Óleo (balde 20 L)' -> ('balde', 20); 'Parafuso cx c/ 100' -> ('cx', 100)."""
    achado = _REGRA_EMBALAGEM.search(normalizar(nome))
    if not achado:
        return None
    fator = numero_qtd(achado.group(2))
    if not fator or fator == 1:
        return None
    return _NOME_EMBALAGEM.get(achado.group(1), achado.group(1)), fator


def filtrar_pecas(df, busca="", categoria="Todas", situacao_filtro="Todas", maquina="Todas", maquinas_por_peca=None):
    """Aplica os filtros da tela de consulta. `maquinas_por_peca`: {CODIGO: [máquinas]}."""
    maquinas_por_peca = maquinas_por_peca or {}
    resultado = df.copy()
    if resultado.empty:
        return resultado

    if categoria and categoria != "Todas":
        resultado = resultado[resultado["Categoria"] == categoria]
    if situacao_filtro and situacao_filtro != "Todas":
        resultado = resultado[
            [situacao(a, m) == situacao_filtro for a, m in zip(resultado["Quantidade_Atual"], resultado["Quantidade_Minima"])]
        ]
    if maquina and maquina != "Todas":
        resultado = resultado[[maquina in maquinas_por_peca.get(str(c).upper(), []) for c in resultado["Codigo"]]]

    termos = normalizar(busca).split()
    if termos:
        def texto_linha(linha):
            maqs = " ".join(maquinas_por_peca.get(str(linha["Codigo"]).upper(), []))
            return normalizar(
                f"{linha['Codigo']} {linha['Nome']} {linha['Marca']} {linha['Modelo_Medidas']} "
                f"{linha['Categoria']} {linha['Localizacao']} {linha['Fornecedor']} {maqs}"
            )

        textos = resultado.apply(texto_linha, axis=1)
        mascara = textos.apply(lambda t: all(termo in t for termo in termos))
        resultado = resultado[mascara]
    return resultado


def calcular_reposicao(df_pecas, df_consumo, df_fornecedores, dias_consumo=90, margem_dias=3, prazo_padrao=7, em_pedido=None):
    """Monta a lista de compras sugerida.

    Entra na lista a peça que está em falta, abaixo do mínimo ou que, no ritmo de
    consumo dos últimos `dias_consumo` dias, acaba antes do prazo de entrega do
    fornecedor (+ margem). A sugestão completa o estoque máximo (ou 2x o mínimo /
    30 dias de consumo, quando não há máximo cadastrado).
    `em_pedido` ({CODIGO: qtd}) desconta o que já foi pedido e ainda não chegou, para não comprar duas vezes.
    """
    colunas = [
        "Codigo", "Nome", "Fornecedor", "Unidade", "Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo",
        "Custo_Unitario", "Consumo", "Consumo_Dia", "Cobertura_Dias", "Prazo_Dias", "Motivo", "Em_Pedido", "Sugestao",
        "Embalagem_Compra", "Qtd_Por_Embalagem", "Unidade_Compra", "Sugestao_Compra",
    ]
    if df_pecas.empty:
        return pd.DataFrame(columns=colunas)

    df = df_pecas.copy()
    df["_chave"] = df["Codigo"].astype(str).str.upper()
    consumo = df_consumo.copy() if df_consumo is not None else pd.DataFrame(columns=["Codigo", "Consumo"])
    if not consumo.empty:
        consumo["_chave"] = consumo["Codigo"].astype(str).str.upper()
        df = df.merge(consumo[["_chave", "Consumo"]], on="_chave", how="left")
    else:
        df["Consumo"] = 0
    df["Consumo"] = pd.to_numeric(df["Consumo"], errors="coerce").fillna(0).clip(lower=0)
    df["Consumo_Dia"] = df["Consumo"] / float(dias_consumo)

    prazos = {}
    if df_fornecedores is not None and not df_fornecedores.empty:
        prazos = dict(zip(df_fornecedores["Nome"], df_fornecedores["Prazo_Entrega_Dias"]))
    df["Prazo_Dias"] = df["Fornecedor"].map(lambda f: int(prazos.get(f, prazo_padrao)))

    def cobertura(linha):
        if linha["Consumo_Dia"] <= 0:
            return math.inf
        return max(linha["Quantidade_Atual"], 0) / linha["Consumo_Dia"]

    df["Cobertura_Dias"] = df.apply(cobertura, axis=1)

    def motivo(linha):
        if linha["Quantidade_Atual"] <= 0:
            return "🔴 Em falta"
        if linha["Quantidade_Atual"] <= linha["Quantidade_Minima"]:
            return "🟡 Abaixo do mínimo"
        if linha["Cobertura_Dias"] < linha["Prazo_Dias"] + margem_dias:
            return "🟠 Acaba antes da entrega"
        return ""

    df["Motivo"] = df.apply(motivo, axis=1)

    def sugestao(linha):
        minimo, atual = float(linha["Quantidade_Minima"]), float(linha["Quantidade_Atual"])
        alvo = float(linha["Estoque_Maximo"])
        if alvo <= 0:
            alvo = max(2 * minimo, minimo + math.ceil(linha["Consumo_Dia"] * 30))
        qtd = alvo - max(atual, 0)
        if qtd <= 0:
            qtd = max(minimo - atual + 1, 1)
        return qtd

    df = df[df["Motivo"] != ""].copy()
    if df.empty:
        return pd.DataFrame(columns=colunas)
    df["Sugestao"] = df.apply(sugestao, axis=1)
    em_pedido = {str(c).upper(): float(q) for c, q in (em_pedido or {}).items()}
    df["Em_Pedido"] = df["_chave"].map(lambda c: numero_qtd(em_pedido.get(c, 0)))
    df["Sugestao"] = (df["Sugestao"] - df["Em_Pedido"]).clip(lower=0)
    # Arredonda para o que dá para comprar: embalagens fechadas (ou inteiro, nas peças contadas).
    for coluna, padrao in (("Embalagem_Compra", ""), ("Qtd_Por_Embalagem", 1.0)):
        if coluna not in df.columns:
            df[coluna] = padrao
    compra = [unidade_de_compra(e, f, u) for e, f, u in zip(df["Embalagem_Compra"], df["Qtd_Por_Embalagem"], df["Unidade"])]
    df["Unidade_Compra"] = [c[0] for c in compra]
    df["Qtd_Por_Embalagem"] = [c[1] for c in compra]
    df["Sugestao_Compra"] = [
        embalagens_para_quantidade(q, f, u) if q > 0 else 0
        for q, f, u in zip(df["Sugestao"], df["Qtd_Por_Embalagem"], df["Unidade"])
    ]
    df["Sugestao"] = [numero_qtd(c * f) for c, f in zip(df["Sugestao_Compra"], df["Qtd_Por_Embalagem"])]

    ordem = {"🔴 Em falta": 0, "🟡 Abaixo do mínimo": 1, "🟠 Acaba antes da entrega": 2}
    df["_ordem"] = df["Motivo"].map(ordem)
    df = df.sort_values(["_ordem", "Fornecedor", "Nome"])
    return df[colunas].reset_index(drop=True)


def curva_abc(df_saidas, limite_a=80.0, limite_b=95.0):
    """Classifica as peças pelo valor consumido (A = itens que somam até 80% do gasto)."""
    colunas = ["Codigo", "Nome_Peca", "Quantidade", "Valor", "Percentual", "Acumulado", "Classe"]
    if df_saidas is None or df_saidas.empty:
        return pd.DataFrame(columns=colunas)
    agrupado = (
        df_saidas.assign(Quantidade=lambda d: d["Quantidade"].abs())
        .groupby(["Codigo", "Nome_Peca"], as_index=False)
        .agg(Quantidade=("Quantidade", "sum"), Valor=("Valor_Total", "sum"))
        .sort_values("Valor", ascending=False)
        .reset_index(drop=True)
    )
    total = agrupado["Valor"].sum()
    if total <= 0:
        agrupado["Percentual"] = 0.0
        agrupado["Acumulado"] = 0.0
        agrupado["Classe"] = "C"
        return agrupado[colunas]
    agrupado["Percentual"] = (100 * agrupado["Valor"] / total).round(2)
    agrupado["Acumulado"] = agrupado["Percentual"].cumsum().round(2)
    acumulado_anterior = agrupado["Acumulado"] - agrupado["Percentual"]
    agrupado["Classe"] = [
        "A" if anterior < limite_a else ("B" if anterior < limite_b else "C") for anterior in acumulado_anterior
    ]
    return agrupado[colunas]


# ---------------------------------------------------------------------------
# Importação de planilha
# ---------------------------------------------------------------------------

COLUNAS_IMPORTACAO = [
    "Codigo", "Nome", "Marca", "Modelo_Medidas", "Categoria", "Localizacao", "Unidade",
    "Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario", "Fornecedor",
    "Maquinas", "Observacoes", "Embalagem_Compra", "Qtd_Por_Embalagem",
]

_APELIDOS = {
    "codigo": "Codigo", "cod": "Codigo", "part number": "Codigo", "pn": "Codigo", "referencia": "Codigo",
    "nome": "Nome", "descricao": "Nome", "peca": "Nome", "nome da peca": "Nome", "produto": "Nome", "item": "Nome",
    "marca": "Marca", "fabricante": "Marca",
    "modelo": "Modelo_Medidas", "medidas": "Modelo_Medidas", "modelo medidas": "Modelo_Medidas", "modelo_medidas": "Modelo_Medidas",
    "categoria": "Categoria", "grupo": "Categoria",
    "localizacao": "Localizacao", "local": "Localizacao", "prateleira": "Localizacao", "endereco": "Localizacao",
    "unidade": "Unidade", "un": "Unidade", "und": "Unidade",
    "quantidade": "Quantidade_Atual", "qtd": "Quantidade_Atual", "saldo": "Quantidade_Atual", "estoque": "Quantidade_Atual",
    "quantidade atual": "Quantidade_Atual", "quantidade_atual": "Quantidade_Atual",
    "minimo": "Quantidade_Minima", "estoque minimo": "Quantidade_Minima", "quantidade minima": "Quantidade_Minima",
    "quantidade_minima": "Quantidade_Minima", "qtd minima": "Quantidade_Minima",
    "maximo": "Estoque_Maximo", "estoque maximo": "Estoque_Maximo", "estoque_maximo": "Estoque_Maximo",
    "custo": "Custo_Unitario", "preco": "Custo_Unitario", "valor unitario": "Custo_Unitario", "custo unitario": "Custo_Unitario",
    "custo_unitario": "Custo_Unitario",
    "fornecedor": "Fornecedor",
    "maquinas": "Maquinas", "maquina": "Maquinas", "aplicacao": "Maquinas",
    "observacoes": "Observacoes", "obs": "Observacoes", "observacao": "Observacoes",
    "embalagem": "Embalagem_Compra", "embalagem de compra": "Embalagem_Compra", "embalagem_compra": "Embalagem_Compra",
    "qtd por embalagem": "Qtd_Por_Embalagem", "quantidade por embalagem": "Qtd_Por_Embalagem",
    "qtd_por_embalagem": "Qtd_Por_Embalagem", "fator": "Qtd_Por_Embalagem", "unidades por embalagem": "Qtd_Por_Embalagem",
}


def _nome_coluna_padrao(nome):
    chave = re.sub(r"[\s_]+", " ", normalizar(nome)).strip()
    return _APELIDOS.get(chave) or _APELIDOS.get(chave.replace(" ", "_"))


def _numero(valor, inteiro=True):
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return 0
    if isinstance(valor, str):
        texto = valor.strip().replace("R$", "").strip()
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        try:
            valor = float(texto) if texto else 0
        except ValueError:
            return None
    try:
        return int(round(float(valor))) if inteiro else round(float(valor), 4)
    except (TypeError, ValueError):
        return None


def preparar_importacao(df_bruto, codigos_existentes, nomes_existentes=None):
    """Padroniza as colunas da planilha e diz o que acontecerá com cada linha.

    Só o nome é obrigatório. Linha sem código atualiza a peça cadastrada com o mesmo nome
    (`nomes_existentes`: {NOME EM MAIÚSCULAS: código}) ou vira peça nova com código automático.
    Quantidade, mínimo, máximo e custo em branco ficam vazios (NaN): na peça nova valem 0 e na que já
    existe não mudam. Retorna um DataFrame com as colunas padrão + 'Acao' ('Nova', 'Atualizar' ou 'Erro: ...').
    """
    mapa = {}
    for coluna in df_bruto.columns:
        padrao = _nome_coluna_padrao(coluna)
        if padrao and padrao not in mapa.values():
            mapa[coluna] = padrao
    df = df_bruto.rename(columns=mapa)
    presentes = [c for c in COLUNAS_IMPORTACAO if c in df.columns]
    for coluna in COLUNAS_IMPORTACAO:
        if coluna not in df.columns:
            df[coluna] = None
    df = df[COLUNAS_IMPORTACAO].copy()
    # Os números são convertidos célula a célula abaixo; no pandas 3 uma coluna lida como texto
    # ("3,0") é do tipo str e recusa receber o número convertido.
    for coluna in ("Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario", "Qtd_Por_Embalagem"):
        df[coluna] = df[coluna].astype(object)

    texto = ["Codigo", "Nome", "Marca", "Modelo_Medidas", "Categoria", "Localizacao", "Unidade", "Fornecedor", "Maquinas",
             "Observacoes", "Embalagem_Compra"]
    for coluna in texto:
        df[coluna] = df[coluna].apply(lambda v: "" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v).strip())
    df["Codigo"] = df["Codigo"].str.upper()
    # Células em branco preenchidas pelo sistema: na peça que já existe elas não mudam nada.
    automaticos = {indice: {c for c in ("Unidade", "Categoria") if not linha[c]} for indice, linha in df.iterrows()}
    # Sem unidade/embalagem na planilha: tenta descobrir pelo nome ('Óleo 15W40 balde 20 L' -> L, balde de 20).
    df["Unidade"] = [u or sugerir_unidade(n) or "un" for u, n in zip(df["Unidade"], df["Nome"])]
    for indice, linha in df.iterrows():
        if not linha["Embalagem_Compra"] and _vazio(linha["Qtd_Por_Embalagem"]):
            sugerida = sugerir_embalagem(linha["Nome"])
            if sugerida:
                df.at[indice, "Embalagem_Compra"], df.at[indice, "Qtd_Por_Embalagem"] = sugerida
                automaticos[indice] |= {"Embalagem_Compra", "Qtd_Por_Embalagem"}
    df["Categoria"] = df["Categoria"].replace("", "Outros")

    existentes = {str(c).strip().upper() for c in codigos_existentes}
    por_nome = {str(n).strip().upper(): str(c).strip().upper() for n, c in (nomes_existentes or {}).items()}
    vistos, nomes_sem_codigo = set(), set()
    acoes = []
    for indice, linha in df.iterrows():
        erros = []
        if not linha["Codigo"] and linha["Nome"].upper() in por_nome:
            linha["Codigo"] = df.at[indice, "Codigo"] = por_nome[linha["Nome"].upper()]
        for coluna in ("Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario"):
            if _vazio(linha[coluna]):
                df.at[indice, coluna] = math.nan  # em branco: 0 na peça nova, sem mudança na que já existe
                continue
            numero = _numero(linha[coluna], inteiro=False)
            if numero is None or numero < 0:
                erros.append(f"{coluna} inválido")
                numero = 0
            elif coluna != "Custo_Unitario" and not qtd_permitida(numero, linha["Unidade"]):
                erros.append(f"{coluna} com vírgula não vale para a unidade '{linha['Unidade']}' (use L, kg ou m)")
            df.at[indice, coluna] = numero
        fator = _numero(linha["Qtd_Por_Embalagem"], inteiro=False) if not _vazio(linha["Qtd_Por_Embalagem"]) else 1
        if fator is None or fator <= 0:
            erros.append("Qtd_Por_Embalagem inválida")
            fator = 1
        df.at[indice, "Qtd_Por_Embalagem"] = fator
        if not linha["Nome"] and linha["Codigo"] not in existentes:
            erros.append("sem nome")
        if linha["Codigo"] and linha["Codigo"] in vistos:
            erros.append("código repetido na planilha")
        if not linha["Codigo"] and linha["Nome"]:
            if linha["Nome"].upper() in nomes_sem_codigo:
                erros.append("nome repetido na planilha (sem código)")
            nomes_sem_codigo.add(linha["Nome"].upper())
        vistos.add(linha["Codigo"])
        if erros:
            acoes.append("Erro: " + ", ".join(erros))
        elif linha["Codigo"] in existentes:
            acoes.append("Atualizar")
        else:
            acoes.append("Nova")
    df["Acao"] = acoes
    for coluna in ("Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo", "Custo_Unitario", "Qtd_Por_Embalagem"):
        df[coluna] = df[coluna].astype(float)
    df.attrs["colunas_presentes"] = presentes
    df.attrs["preenchidos_automaticamente"] = automaticos
    return df


def separar_maquinas(texto):
    return [m.strip() for m in re.split(r"[;|\n]", str(texto or "")) if m.strip()]


# ---------------------------------------------------------------------------
# Mensagens para fornecedores
# ---------------------------------------------------------------------------

def texto_pedido(fornecedor, itens, empresa="Oficina Kitagawa"):
    """Texto pronto para mandar no WhatsApp/e-mail.

    `itens`: DataFrame com Codigo, Nome, Qtd e Unidade. Com as colunas Qtd_Compra e Unidade_Compra,
    o pedido sai na embalagem de compra (ex.: '3 cx c/ 100 pç').
    """
    linhas = [f"Olá, {fornecedor}! Aqui é da {empresa}.", "Gostaria de solicitar orçamento/pedido dos itens abaixo:", ""]
    com_compra = {"Qtd_Compra", "Unidade_Compra"} <= set(itens.columns)
    for _, item in itens.iterrows():
        if com_compra and item["Unidade_Compra"] and item["Unidade_Compra"] != item["Unidade"]:
            quantidade = f"{fmt_qtd(item['Qtd_Compra'])} {item['Unidade_Compra']}"
        else:
            quantidade = f"{fmt_qtd(item['Qtd'])} {item['Unidade']}"
        linhas.append(f"• {quantidade} — {item['Nome']} (cód. {item['Codigo']})")
    linhas += ["", "Por favor, confirme preço e prazo de entrega. Obrigado!"]
    return "\n".join(linhas)


def link_whatsapp(telefone, texto):
    digitos = re.sub(r"\D", "", str(telefone or ""))
    if not digitos:
        return None
    if not digitos.startswith("55"):
        digitos = "55" + digitos
    return f"https://wa.me/{digitos}?text={quote(texto)}"


# ---------------------------------------------------------------------------
# Planilha de recebimento (peças pedidas que chegaram)
# ---------------------------------------------------------------------------

COLUNAS_RECEBIMENTO = [
    "Codigo", "Peca", "Fornecedor", "Unidade", "Qtd_Pedida", "Qtd_Recebida", "Custo_Unitario", "Nota_Fiscal", "Observacao",
]

_APELIDOS_RECEBIMENTO = {
    "codigo": "Codigo", "cod": "Codigo", "part number": "Codigo", "pn": "Codigo", "referencia": "Codigo",
    "peca": "Peca", "nome": "Peca", "descricao": "Peca",
    "fornecedor": "Fornecedor",
    "unidade": "Unidade", "un": "Unidade",
    "qtd pedida": "Qtd_Pedida", "quantidade pedida": "Qtd_Pedida", "pedido": "Qtd_Pedida",
    "qtd recebida": "Qtd_Recebida", "quantidade recebida": "Qtd_Recebida", "recebido": "Qtd_Recebida",
    "recebida": "Qtd_Recebida", "chegou": "Qtd_Recebida", "qtd chegou": "Qtd_Recebida", "quantidade": "Qtd_Recebida",
    "qtd": "Qtd_Recebida",
    "custo unitario": "Custo_Unitario", "custo": "Custo_Unitario", "preco": "Custo_Unitario", "valor unitario": "Custo_Unitario",
    "nota fiscal": "Nota_Fiscal", "nf": "Nota_Fiscal", "nota": "Nota_Fiscal", "documento": "Nota_Fiscal",
    "observacao": "Observacao", "obs": "Observacao", "observacoes": "Observacao",
}


def _coluna_recebimento(nome):
    chave = re.sub(r"[\s_]+", " ", normalizar(nome)).strip()
    chave = re.sub(r"\s*\(.*\)$", "", chave)  # ignora "(preencha)" etc.
    return _APELIDOS_RECEBIMENTO.get(chave)


def _vazio(valor):
    return valor is None or (isinstance(valor, float) and math.isnan(valor)) or str(valor).strip() == ""


def preparar_recebimento(df_bruto, codigos_cadastrados, unidades=None, fatores=None):
    """Lê a planilha preenchida e diz o que fazer com cada linha.

    A quantidade e o custo da planilha estão na **unidade de compra** (ex.: caixas). `fatores` ({CODIGO: qtd por
    embalagem}) converte para a unidade do estoque; `unidades` ({CODIGO: un}) diz se aceita vírgula.
    Retorna DataFrame com Codigo, Peca, Qtd_Recebida (na unidade do estoque), Qtd_Compra (como foi preenchida),
    Custo_Unitario (por unidade do estoque, ou None = manter custo), Nota_Fiscal, Fornecedor, Observacao e
    Situacao ('Entrar', 'Não chegou' ou 'Erro: ...').
    """
    unidades = {str(c).upper(): u for c, u in (unidades or {}).items()}
    fatores = {str(c).upper(): fator_embalagem(f) for c, f in (fatores or {}).items()}
    mapa = {}
    for coluna in df_bruto.columns:
        padrao = _coluna_recebimento(coluna)
        if padrao and padrao not in mapa.values():
            mapa[coluna] = padrao
    df = df_bruto.rename(columns=mapa)
    for coluna in COLUNAS_RECEBIMENTO:
        if coluna not in df.columns:
            df[coluna] = None
    df = df[COLUNAS_RECEBIMENTO].copy()
    df = df[~df.apply(lambda l: all(_vazio(v) for v in l), axis=1)].reset_index(drop=True)  # linhas em branco

    cadastrados = {str(c).strip().upper() for c in codigos_cadastrados}
    linhas = []
    for _, linha in df.iterrows():
        codigo = "" if _vazio(linha["Codigo"]) else str(linha["Codigo"]).strip().upper()
        texto = lambda v: "" if _vazio(v) else str(v).strip()  # noqa: E731
        situacao_linha = "Entrar"
        qtd = qtd_compra = 0
        fator = fatores.get(codigo, 1.0)
        if _vazio(linha["Qtd_Recebida"]):
            situacao_linha = "Não chegou"
        else:
            numero = _numero(linha["Qtd_Recebida"], inteiro=False)
            if numero is None or numero < 0 or not qtd_permitida(numero * fator, unidades.get(codigo, "un")):
                situacao_linha = "Erro: quantidade recebida inválida"
            else:
                qtd_compra = numero_qtd(numero)
                qtd = numero_qtd(numero * fator)
                if qtd == 0:
                    situacao_linha = "Não chegou"
        custo = None
        if not _vazio(linha["Custo_Unitario"]):
            custo = _numero(linha["Custo_Unitario"], inteiro=False)
            if custo is None or custo < 0:
                situacao_linha = "Erro: custo inválido"
                custo = None
            else:
                custo = round(custo / fator, 6)  # custo da embalagem -> custo por unidade do estoque
        if situacao_linha == "Entrar":
            if not codigo:
                situacao_linha = "Erro: sem código"
            elif codigo not in cadastrados:
                situacao_linha = "Erro: código não cadastrado"
        linhas.append({
            "Situacao": situacao_linha,
            "Codigo": codigo,
            "Peca": texto(linha["Peca"]),
            "Qtd_Recebida": qtd,
            "Qtd_Compra": qtd_compra,
            "Custo_Unitario": custo,
            "Nota_Fiscal": texto(linha["Nota_Fiscal"]),
            "Fornecedor": texto(linha["Fornecedor"]),
            "Observacao": texto(linha["Observacao"]),
        })
    return pd.DataFrame(linhas, columns=["Situacao", "Codigo", "Peca", "Qtd_Recebida", "Qtd_Compra", "Custo_Unitario",
                                         "Nota_Fiscal", "Fornecedor", "Observacao"])
