"""Relatório de estoque em PDF (fpdf2).

Seções disponíveis (escolhidas na tela):
- resumo: números principais, situação das peças e valor por categoria (gráfico de barras)
- posicao: posição do estoque, agrupada por categoria ou localização, com subtotais
- reposicao: lista de compras sugerida, por fornecedor
- movimentacoes: entradas/saídas do período, peças mais consumidas e consumo por máquina
- abc: curva ABC do consumo
- inventario: folha de contagem física para imprimir e preencher na prateleira
"""
import os
import re

import matplotlib
from fpdf import FPDF

from .estoque_logica import brl, fmt_qtd, situacao
from .utils import CAMINHO_LOGO, agora_brasilia

SECOES = {
    "resumo": "Resumo geral",
    "posicao": "Posição do estoque",
    "reposicao": "O que comprar (reposição)",
    "movimentacoes": "Movimentações do período",
    "abc": "Curva ABC do consumo",
    "inventario": "Folha de inventário (contagem)",
}

COR = {
    "texto": (31, 41, 55),
    "cinza": (107, 114, 128),
    "linha": (229, 231, 235),
    "zebra": (248, 250, 252),
    "cabecalho": (31, 41, 55),
    "grupo": (236, 253, 243),
    "destaque": (21, 128, 61),
    "vermelho": (220, 38, 38),
    "amarelo": (202, 138, 4),
    "verde": (22, 163, 74),
    "azul": (30, 80, 153),
}
COR_SITUACAO = {"Em falta": COR["vermelho"], "Repor": COR["amarelo"], "OK": COR["verde"]}

_PASTA_FONTES = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
_EMOJI = re.compile("[\U0001F000-\U0001FFFF️‍⃣]")


def _situacao_texto(atual, minimo):
    """Situação sem o emoji (o PDF usa cor no lugar)."""
    return situacao(atual, minimo).split(" ", 1)[1]


class RelatorioPDF(FPDF):
    def __init__(self, titulo, subtitulo="", empresa="", usuario="", gerado_em="", paisagem=True, logo=CAMINHO_LOGO):
        super().__init__(orientation="L" if paisagem else "P", unit="mm", format="A4")
        self.titulo, self.subtitulo, self.empresa = titulo, subtitulo, empresa
        self.usuario, self.logo = usuario, logo
        self.gerado_em = gerado_em or agora_brasilia().strftime("%d/%m/%Y %H:%M")
        self.unicode = self._carregar_fontes()
        self.set_auto_page_break(True, margin=16)
        self.set_margins(12, 12, 12)
        self.alias_nb_pages()
        self.set_title(titulo)
        self.set_author(empresa or "Sistema Kitagawa")
        self.set_creator("Sistema Kitagawa - Estoque de Peças")

    # ---------- Fontes e texto ----------
    def _carregar_fontes(self):
        normal = os.path.join(_PASTA_FONTES, "DejaVuSans.ttf")
        negrito = os.path.join(_PASTA_FONTES, "DejaVuSans-Bold.ttf")
        if os.path.exists(normal) and os.path.exists(negrito):
            self.add_font("DejaVu", "", normal)
            self.add_font("DejaVu", "B", negrito)
            self.fonte = "DejaVu"
            return True
        self.fonte = "helvetica"
        return False

    def t(self, valor):
        """Texto seguro para a fonte: sem emojis (e só latin-1 se não houver fonte Unicode)."""
        texto = "" if valor is None else str(valor)
        texto = " ".join(_EMOJI.sub("", texto).split())
        if not self.unicode:
            texto = texto.replace("—", "-").replace("…", "...").encode("latin-1", "ignore").decode("latin-1")
        return texto

    def caber(self, texto, largura):
        """Corta o texto com reticências para caber na largura (mm)."""
        texto = self.t(texto)
        if self.get_string_width(texto) <= largura - 2:
            return texto
        reticencias = "…" if self.unicode else "..."
        while texto and self.get_string_width(texto + reticencias) > largura - 2:
            texto = texto[:-1]
        return texto + reticencias

    def fonte_(self, tamanho=9, negrito=False, cor=None):
        self.set_font(self.fonte, "B" if negrito else "", tamanho)
        self.set_text_color(*(cor or COR["texto"]))

    # ---------- Cabeçalho e rodapé ----------
    def header(self):
        x0 = self.l_margin
        if self.logo and os.path.exists(self.logo):
            try:
                self.image(self.logo, x=x0, y=8, h=13)
                x0 += 16
            except Exception:
                pass
        self.set_xy(x0, 8)
        self.fonte_(15, True)
        self.cell(0, 7, self.t(self.titulo), new_x="LMARGIN", new_y="NEXT")
        self.set_x(x0)
        self.fonte_(8.5, cor=COR["cinza"])
        self.cell(0, 5, self.caber(self.subtitulo, self.w - self.r_margin - 95 - x0), new_x="LMARGIN", new_y="NEXT")
        self.set_xy(self.w - self.r_margin - 90, 8)
        self.fonte_(9, True)
        self.cell(90, 6, self.t(self.empresa), align="R")
        self.set_xy(self.w - self.r_margin - 90, 14)
        self.fonte_(8, cor=COR["cinza"])
        self.cell(90, 5, self.t(f"Emitido em {self.gerado_em}"), align="R")
        self.set_draw_color(*COR["destaque"])
        self.set_line_width(0.6)
        self.line(self.l_margin, 23, self.w - self.r_margin, 23)
        self.set_line_width(0.2)
        self.set_y(27)

    def footer(self):
        self.set_y(-11)
        self.set_draw_color(*COR["linha"])
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.fonte_(7.5, cor=COR["cinza"])
        quem = f"Gerado por {self.usuario} · " if self.usuario else ""
        self.cell(0, 6, self.t(f"{quem}Sistema Kitagawa · Estoque de Peças"), align="L")
        self.set_x(self.l_margin)
        self.cell(0, 6, self.t(f"Página {self.page_no()} de {{nb}}"), align="R")

    # ---------- Blocos ----------
    @property
    def largura_util(self):
        return self.w - self.l_margin - self.r_margin

    def garantir_espaco(self, altura):
        if self.get_y() + altura > self.page_break_trigger:
            self.add_page()

    def secao(self, titulo, descricao=""):
        self.garantir_espaco(48)  # título nunca fica sozinho no pé da página
        self.ln(2)
        self.set_fill_color(*COR["destaque"])
        self.rect(self.l_margin, self.get_y() + 1, 1.6, 6, style="F")
        self.set_x(self.l_margin + 4)
        self.fonte_(12, True)
        self.cell(0, 8, self.t(titulo), new_x="LMARGIN", new_y="NEXT")
        if descricao:
            self.fonte_(8.5, cor=COR["cinza"])
            self.multi_cell(0, 4.5, self.t(descricao), new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def cartoes(self, itens):
        """`itens`: lista de (rótulo, valor, cor)."""
        self.garantir_espaco(20)
        espaco = 3
        largura = (self.largura_util - espaco * (len(itens) - 1)) / len(itens)
        y = self.get_y()
        for i, (rotulo, valor, cor) in enumerate(itens):
            x = self.l_margin + i * (largura + espaco)
            self.set_fill_color(*COR["zebra"])
            self.set_draw_color(*COR["linha"])
            self.rect(x, y, largura, 17, style="DF")
            self.set_fill_color(*(cor or COR["destaque"]))
            self.rect(x, y, 1.4, 17, style="F")
            self.set_xy(x + 3.5, y + 2)
            self.fonte_(7.5, cor=COR["cinza"])
            self.cell(largura - 5, 4.5, self.caber(rotulo, largura - 5))
            self.set_xy(x + 3.5, y + 7.5)
            tamanho = 13.0
            self.fonte_(tamanho, True, cor=cor or COR["texto"])
            while tamanho > 7 and self.get_string_width(self.t(valor)) > largura - 6:  # número sempre inteiro
                tamanho -= 0.5
                self.fonte_(tamanho, True, cor=cor or COR["texto"])
            self.cell(largura - 5, 7, self.caber(valor, largura - 5))
        self.set_y(y + 21)

    def barras(self, dados, formato=brl, titulo="", cor=None, max_itens=10):
        """Gráfico de barras horizontais simples. `dados`: lista de (rótulo, valor)."""
        dados = [d for d in dados if d[1] > 0][:max_itens]
        if not dados:
            return
        altura_linha = 6
        self.garantir_espaco(altura_linha * len(dados) + 12)
        if titulo:
            self.fonte_(9, True)
            self.cell(0, 6, self.t(titulo), new_x="LMARGIN", new_y="NEXT")
        maior = max(v for _, v in dados)
        largura_rotulo, largura_valor = 62, 32
        largura_barra = self.largura_util - largura_rotulo - largura_valor - 4
        for rotulo, valor in dados:
            y = self.get_y()
            self.fonte_(8)
            self.cell(largura_rotulo, altura_linha, self.caber(rotulo, largura_rotulo))
            self.set_fill_color(*(cor or COR["destaque"]))
            comprimento = max(0.8, largura_barra * valor / maior)
            self.rect(self.l_margin + largura_rotulo + 2, y + 1.2, comprimento, altura_linha - 2.4, style="F")
            self.set_xy(self.l_margin + largura_rotulo + 4 + largura_barra, y)
            self.fonte_(8, True)
            self.cell(largura_valor, altura_linha, self.t(formato(valor)), align="R", new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def tabela(self, colunas, linhas, total=None, altura=6.2, fonte=8):
        """Tabela com cabeçalho repetido a cada página, linhas zebradas e grupos opcionais.

        colunas: lista de dicts {titulo, largura (fração), chave, alinhar ('L','C','R'), formato (func), cor (func linha->rgb)}
        linhas: lista de dicts; uma linha com {"_grupo": "texto"} vira faixa de agrupamento.
        total: dict com valores da linha de total (mesmas chaves).
        """
        larguras = [c["largura"] * self.largura_util for c in colunas]

        def cabecalho():
            self.set_fill_color(*COR["cabecalho"])
            self.fonte_(fonte, True, cor=(255, 255, 255))
            for coluna, largura in zip(colunas, larguras):
                self.cell(largura, altura + 0.6, self.caber(coluna["titulo"], largura), align=coluna.get("alinhar", "L"), fill=True)
            self.ln()

        self.garantir_espaco(altura * 3)
        cabecalho()
        zebra = False
        for linha in linhas:
            if self.get_y() + altura > self.page_break_trigger:
                self.add_page()
                cabecalho()
            if "_grupo" in linha:
                self.set_fill_color(*COR["grupo"])
                self.fonte_(fonte, True, cor=COR["destaque"])
                self.cell(sum(larguras), altura, self.caber(linha["_grupo"], sum(larguras)), fill=True, new_x="LMARGIN", new_y="NEXT")
                zebra = False
                continue
            self.set_fill_color(*(COR["zebra"] if zebra else (255, 255, 255)))
            for coluna, largura in zip(colunas, larguras):
                valor = linha.get(coluna["chave"], "")
                texto = coluna["formato"](valor) if coluna.get("formato") and valor not in ("", None) else valor
                cor = coluna["cor"](linha) if coluna.get("cor") else None
                self.fonte_(fonte, bool(coluna.get("negrito")), cor=cor)
                x, y = self.get_x(), self.get_y()
                self.cell(largura, altura, self.caber(texto, largura), align=coluna.get("alinhar", "L"), fill=True)
                if coluna.get("caixa"):  # campo para escrever à mão
                    self.set_draw_color(*COR["cinza"])
                    self.rect(x + 1.5, y + 1, largura - 3, altura - 2)
            self.ln()
            self.set_draw_color(*COR["linha"])
            self.line(self.l_margin, self.get_y(), self.l_margin + sum(larguras), self.get_y())
            zebra = not zebra
        if total:
            self.set_fill_color(*COR["linha"])
            for coluna, largura in zip(colunas, larguras):
                valor = total.get(coluna["chave"], "")
                texto = coluna["formato"](valor) if coluna.get("formato") and valor not in ("", None) else valor
                self.fonte_(fonte, True)
                self.cell(largura, altura + 0.4, self.caber(texto, largura), align=coluna.get("alinhar", "L"), fill=True)
            self.ln()
        self.ln(3)

    def aviso(self, texto):
        self.fonte_(9, cor=COR["cinza"])
        self.multi_cell(0, 5, self.t(texto), new_x="LMARGIN", new_y="NEXT")
        self.ln(2)


# ---------------------------------------------------------------------------
# Montagem do relatório
# ---------------------------------------------------------------------------

def _inteiro(v):
    return f"{int(v):,}".replace(",", ".")


def _qtd(v):
    """Quantidade que pode ter vírgula (2,5 L)."""
    return fmt_qtd(v) if v not in ("", None) else ""


def _cor_situacao(linha):
    return COR_SITUACAO.get(linha.get("Situacao"))


def _linhas_agrupadas(df, agrupar_por):
    """Linhas da tabela de posição, com faixas de grupo e subtotais no título do grupo."""
    linhas = []
    coluna = {"categoria": "Categoria", "localizacao": "Localizacao"}.get(agrupar_por)
    ordem = [coluna, "Nome"] if coluna else ["Nome"]
    dados = df.sort_values(ordem)
    grupos = dados.groupby(coluna, sort=True) if coluna else [(None, dados)]
    for nome, parte in grupos:
        if coluna:
            rotulo = nome or ("Sem localização" if coluna == "Localizacao" else "Sem categoria")
            linhas.append({"_grupo": f"{rotulo}  ·  {len(parte)} peça(s)  ·  {brl(parte['Valor_Total'].sum())}"})
        for _, peca in parte.iterrows():
            linhas.append({
                "Codigo": peca["Codigo"], "Nome": peca["Nome"], "Marca": peca["Marca"], "Categoria": peca["Categoria"],
                "Localizacao": peca["Localizacao"] or "—", "Saldo": float(peca["Quantidade_Atual"]),
                "Minimo": float(peca["Quantidade_Minima"]), "Unidade": peca["Unidade"], "Custo": float(peca["Custo_Unitario"]),
                "Valor": float(peca["Valor_Total"]),
                "Situacao": _situacao_texto(peca["Quantidade_Atual"], peca["Quantidade_Minima"]),
            })
    return linhas


def gerar_relatorio_estoque(
    pecas,
    *,
    secoes=("resumo", "posicao", "reposicao"),
    empresa="",
    usuario="",
    gerado_em="",
    filtro_descricao="",
    agrupar_por="categoria",
    reposicao=None,
    movimentacoes=None,
    abc=None,
    periodo_dias=90,
    inventario_com_saldo=False,
    logo=CAMINHO_LOGO,
):
    """Gera o PDF e devolve os bytes.

    pecas: DataFrame de `database.obter_pecas()` (já filtrado, se for o caso)
    reposicao: DataFrame de `calcular_reposicao` (seção 'reposicao')
    movimentacoes: DataFrame de `obter_movimentacoes` do período (seção 'movimentacoes')
    abc: DataFrame de `curva_abc` (seção 'abc')
    """
    secoes = [s for s in SECOES if s in set(secoes)]
    if not secoes:
        raise ValueError("Escolha pelo menos uma seção para o relatório.")
    subtitulo = "Relatório completo" if len(secoes) == len(SECOES) else ", ".join(SECOES[s] for s in secoes)
    if filtro_descricao:
        subtitulo = f"{filtro_descricao} · {subtitulo}"
    pdf = RelatorioPDF("Relatório de Estoque de Peças", subtitulo, empresa, usuario, gerado_em, logo=logo)
    pdf.add_page()

    for secao in secoes:
        if secao == "resumo":
            _secao_resumo(pdf, pecas)
        elif secao == "posicao":
            _secao_posicao(pdf, pecas, agrupar_por)
        elif secao == "reposicao":
            _secao_reposicao(pdf, reposicao)
        elif secao == "movimentacoes":
            _secao_movimentacoes(pdf, movimentacoes, periodo_dias)
        elif secao == "abc":
            _secao_abc(pdf, abc, periodo_dias)
        elif secao == "inventario":
            _secao_inventario(pdf, pecas, inventario_com_saldo)

    saida = pdf.output()
    return bytes(saida)


def _secao_resumo(pdf, pecas):
    pdf.secao("Resumo geral")
    em_falta = int((pecas["Quantidade_Atual"] <= 0).sum())
    repor = int(((pecas["Quantidade_Atual"] > 0) & (pecas["Quantidade_Atual"] <= pecas["Quantidade_Minima"])).sum())
    ok = len(pecas) - em_falta - repor
    pdf.cartoes([
        ("Peças cadastradas", _inteiro(len(pecas)), COR["azul"]),
        ("Peças com saldo", _inteiro((pecas["Quantidade_Atual"] > 0).sum()), COR["azul"]),
        ("Valor em estoque", brl(pecas["Valor_Total"].sum()), COR["destaque"]),
        ("Em falta", _inteiro(em_falta), COR["vermelho"]),
        ("Abaixo do mínimo", _inteiro(repor), COR["amarelo"]),
        ("Em dia", _inteiro(ok), COR["verde"]),
    ])
    if pecas.empty:
        return
    por_categoria = pecas.groupby("Categoria")["Valor_Total"].sum().sort_values(ascending=False)
    pdf.barras(list(por_categoria.items()), titulo="Valor em estoque por categoria")
    top = pecas.sort_values("Valor_Total", ascending=False).head(8)
    pdf.barras(list(zip(top["Nome"], top["Valor_Total"])), titulo="Peças com mais dinheiro parado", cor=COR["azul"], max_itens=8)


def _secao_posicao(pdf, pecas, agrupar_por):
    pdf.secao("Posição do estoque", "Saldo atual de cada peça, custo médio ponderado e valor em estoque (saldo × custo médio).")
    if pecas.empty:
        pdf.aviso("Nenhuma peça para mostrar com os filtros escolhidos.")
        return
    colunas = [
        {"titulo": "Código", "largura": 0.10, "chave": "Codigo", "negrito": True},
        {"titulo": "Peça", "largura": 0.25, "chave": "Nome"},
        {"titulo": "Marca", "largura": 0.10, "chave": "Marca"},
        {"titulo": "Categoria" if agrupar_por != "categoria" else "Local", "largura": 0.11,
         "chave": "Categoria" if agrupar_por != "categoria" else "Localizacao"},
        {"titulo": "Saldo", "largura": 0.06, "chave": "Saldo", "alinhar": "R", "formato": _qtd, "negrito": True},
        {"titulo": "Mín.", "largura": 0.05, "chave": "Minimo", "alinhar": "R", "formato": _qtd},
        {"titulo": "Un.", "largura": 0.04, "chave": "Unidade", "alinhar": "C"},
        {"titulo": "Custo médio", "largura": 0.09, "chave": "Custo", "alinhar": "R", "formato": brl},
        {"titulo": "Valor", "largura": 0.11, "chave": "Valor", "alinhar": "R", "formato": brl, "negrito": True},
        {"titulo": "Situação", "largura": 0.09, "chave": "Situacao", "alinhar": "C", "cor": _cor_situacao, "negrito": True},
    ]
    total = {"Codigo": "TOTAL", "Nome": f"{len(pecas)} peça(s)", "Valor": float(pecas["Valor_Total"].sum())}
    pdf.tabela(colunas, _linhas_agrupadas(pecas, agrupar_por), total=total)


def _secao_reposicao(pdf, reposicao):
    pdf.secao("O que comprar (reposição)",
              "Peças em falta, abaixo do mínimo ou que acabam antes do prazo de entrega do fornecedor. "
              "A quantidade sugerida completa o estoque máximo.")
    if reposicao is None or reposicao.empty:
        pdf.aviso("Nada para comprar agora: todas as peças estão acima do mínimo.")
        return
    dados = reposicao.copy()
    dados["Fornecedor"] = dados["Fornecedor"].replace("", "Sem fornecedor")
    dados["Total"] = dados["Sugestao"] * dados["Custo_Unitario"]
    linhas = []
    for fornecedor, parte in dados.sort_values(["Fornecedor", "Nome"]).groupby("Fornecedor", sort=True):
        linhas.append({"_grupo": f"{fornecedor}  ·  {len(parte)} item(ns)  ·  {brl(parte['Total'].sum())}"})
        for _, item in parte.iterrows():
            motivo = item["Motivo"].split(" ", 1)[1] if " " in item["Motivo"] else item["Motivo"]
            linhas.append({
                "Motivo": motivo, "Codigo": item["Codigo"], "Nome": item["Nome"],
                "Saldo": f"{fmt_qtd(item['Quantidade_Atual'])} {item['Unidade']}", "Minimo": float(item["Quantidade_Minima"]),
                "Sugestao": float(item.get("Sugestao_Compra", item["Sugestao"])),
                "Unidade": item.get("Unidade_Compra") or item["Unidade"],
                "Custo": float(item["Custo_Unitario"]) * float(item.get("Qtd_Por_Embalagem", 1) or 1),
                "Total": float(item["Total"]),
            })
    cor_motivo = {"Em falta": COR["vermelho"], "Abaixo do mínimo": COR["amarelo"], "Acaba antes da entrega": (234, 88, 12)}
    colunas = [
        {"titulo": "Motivo", "largura": 0.15, "chave": "Motivo", "cor": lambda l: cor_motivo.get(l.get("Motivo")), "negrito": True},
        {"titulo": "Código", "largura": 0.10, "chave": "Codigo"},
        {"titulo": "Peça", "largura": 0.24, "chave": "Nome"},
        {"titulo": "Saldo", "largura": 0.08, "chave": "Saldo", "alinhar": "R"},
        {"titulo": "Mín.", "largura": 0.05, "chave": "Minimo", "alinhar": "R", "formato": _qtd},
        {"titulo": "Comprar", "largura": 0.07, "chave": "Sugestao", "alinhar": "R", "formato": _qtd, "negrito": True},
        {"titulo": "Compra em", "largura": 0.10, "chave": "Unidade", "alinhar": "C"},
        {"titulo": "Preço", "largura": 0.09, "chave": "Custo", "alinhar": "R", "formato": brl},
        {"titulo": "Total", "largura": 0.12, "chave": "Total", "alinhar": "R", "formato": brl, "negrito": True},
    ]
    pdf.tabela(colunas, linhas, total={"Motivo": "TOTAL ESTIMADO", "Nome": f"{len(dados)} item(ns)",
                                       "Total": float(dados["Total"].sum())})


def _secao_movimentacoes(pdf, movs, dias):
    pdf.secao(f"Movimentações dos últimos {dias} dias", "Lançamentos estornados não entram nos totais.")
    if movs is None or movs.empty:
        pdf.aviso("Nenhuma movimentação no período.")
        return
    validos = movs[movs["Estornado"] == 0]
    entradas = validos[validos["Tipo"] == "Entrada"]
    saidas = validos[validos["Tipo"].isin(["Saída", "Saída O.S."])]
    pdf.cartoes([
        ("Lançamentos", _inteiro(len(movs)), COR["azul"]),
        ("Entradas", _inteiro(len(entradas)), COR["verde"]),
        ("Compras (valor)", brl(entradas["Valor_Total"].sum()), COR["verde"]),
        ("Saídas", _inteiro(len(saidas)), COR["vermelho"]),
        ("Consumo (valor)", brl(saidas["Valor_Total"].sum()), COR["vermelho"]),
        ("Ajustes", _inteiro((validos["Tipo"] == "Ajuste").sum()), COR["amarelo"]),
    ])
    if saidas.empty:
        return
    top = (saidas.assign(Q=-saidas["Quantidade"]).groupby(["Codigo", "Nome_Peca"], as_index=False)
           .agg(Q=("Q", "sum"), Valor=("Valor_Total", "sum"), Retiradas=("ID", "count"))
           .sort_values("Valor", ascending=False).head(15))
    pdf.fonte_(9, True)
    pdf.cell(0, 6, pdf.t("Peças mais consumidas (por valor)"), new_x="LMARGIN", new_y="NEXT")
    pdf.tabela(
        [
            {"titulo": "Código", "largura": 0.14, "chave": "Codigo"},
            {"titulo": "Peça", "largura": 0.44, "chave": "Nome_Peca"},
            {"titulo": "Retiradas", "largura": 0.12, "chave": "Retiradas", "alinhar": "R", "formato": _inteiro},
            {"titulo": "Quantidade", "largura": 0.12, "chave": "Q", "alinhar": "R", "formato": _qtd},
            {"titulo": "Valor", "largura": 0.18, "chave": "Valor", "alinhar": "R", "formato": brl, "negrito": True},
        ],
        top.to_dict("records"),
    )
    por_maquina = (saidas.assign(Maquina=saidas["Maquina"].replace("", "Uso geral"))
                   .groupby("Maquina")["Valor_Total"].sum().sort_values(ascending=False))
    pdf.barras(list(por_maquina.items()), titulo="Gasto com peças por máquina", cor=COR["azul"])


def _secao_abc(pdf, abc, dias):
    pdf.secao(f"Curva ABC do consumo ({dias} dias)",
              "A = poucas peças que somam cerca de 80% do gasto (controle rigoroso) · B = próximos 15% · C = o restante.")
    if abc is None or abc.empty:
        pdf.aviso("Sem consumo no período para calcular a curva ABC.")
        return
    cores = {"A": COR["vermelho"], "B": COR["amarelo"], "C": COR["verde"]}
    resumo = [(f"Classe {c}", f"{int((abc['Classe'] == c).sum())} peças · {brl(abc.loc[abc['Classe'] == c, 'Valor'].sum())}", cores[c])
              for c in "ABC"]
    pdf.cartoes(resumo)
    pdf.tabela(
        [
            {"titulo": "Classe", "largura": 0.08, "chave": "Classe", "alinhar": "C", "negrito": True,
             "cor": lambda l: cores.get(l.get("Classe"))},
            {"titulo": "Código", "largura": 0.13, "chave": "Codigo"},
            {"titulo": "Peça", "largura": 0.37, "chave": "Nome_Peca"},
            {"titulo": "Quantidade", "largura": 0.10, "chave": "Quantidade", "alinhar": "R", "formato": _qtd},
            {"titulo": "Valor", "largura": 0.14, "chave": "Valor", "alinhar": "R", "formato": brl, "negrito": True},
            {"titulo": "% do gasto", "largura": 0.09, "chave": "Percentual", "alinhar": "R", "formato": lambda v: f"{v:.1f}%"},
            {"titulo": "% acumulado", "largura": 0.09, "chave": "Acumulado", "alinhar": "R", "formato": lambda v: f"{v:.1f}%"},
        ],
        abc.to_dict("records"),
    )


def _secao_inventario(pdf, pecas, com_saldo):
    pdf.add_page()
    pdf.secao(
        "Folha de inventário (contagem física)",
        "Conte cada peça na prateleira e anote em 'Contado'. Depois lance as diferenças em "
        "Entrada e Saída → Ajuste de inventário. Ordenada por localização para facilitar o percurso."
        + ("" if com_saldo else " O saldo do sistema foi omitido de propósito (contagem às cegas)."),
    )
    if pecas.empty:
        pdf.aviso("Nenhuma peça para contar.")
        return
    dados = pecas.assign(_l=pecas["Localizacao"].replace("", "ZZZ")).sort_values(["_l", "Nome"])
    linhas = [{
        "Localizacao": p["Localizacao"] or "—", "Codigo": p["Codigo"], "Nome": p["Nome"], "Unidade": p["Unidade"],
        "Sistema": fmt_qtd(p["Quantidade_Atual"]) if com_saldo else "", "Contado": "", "Diferenca": "", "Obs": "",
    } for _, p in dados.iterrows()]
    colunas = [
        {"titulo": "Local", "largura": 0.09, "chave": "Localizacao", "negrito": True},
        {"titulo": "Código", "largura": 0.11, "chave": "Codigo"},
        {"titulo": "Peça", "largura": 0.33, "chave": "Nome"},
        {"titulo": "Un.", "largura": 0.05, "chave": "Unidade", "alinhar": "C"},
        {"titulo": "Sistema", "largura": 0.08, "chave": "Sistema", "alinhar": "R"},
        {"titulo": "Contado", "largura": 0.10, "chave": "Contado", "alinhar": "C", "caixa": True},
        {"titulo": "Diferença", "largura": 0.09, "chave": "Diferenca", "alinhar": "C", "caixa": True},
        {"titulo": "Observação", "largura": 0.15, "chave": "Obs"},
    ]
    pdf.tabela(colunas, linhas, altura=8.2, fonte=8.5)
    pdf.garantir_espaco(24)
    pdf.ln(4)
    pdf.fonte_(9)
    largura = pdf.largura_util / 3
    for rotulo in ("Contado por", "Conferido por", "Data"):
        pdf.cell(largura, 8, pdf.t(f"{rotulo}: ______________________________"))
    pdf.ln(10)


# ---------------------------------------------------------------------------
# Pedido de compra
# ---------------------------------------------------------------------------

def _data_br(texto, com_hora=False):
    texto = str(texto or "")
    if len(texto) < 10:
        return "—"
    ano, mes, dia = texto[:4], texto[5:7], texto[8:10]
    return f"{dia}/{mes}/{ano}" + (f" {texto[11:16]}" if com_hora and len(texto) >= 16 else "")


def gerar_pdf_pedido(pedido, itens, fornecedor=None, empresa="", usuario="", logo=CAMINHO_LOGO):
    """PDF do pedido de compra para enviar ao fornecedor.

    pedido: dict de `obter_pedido`; itens: DataFrame de `obter_itens_pedido`; fornecedor: dict do cadastro.
    """
    fornecedor = fornecedor or {}
    numero = pedido.get("Numero_Formatado") or f"PC-{int(pedido['Numero']):04d}"
    pdf = RelatorioPDF(f"Pedido de Compra {numero}", f"Situação: {pedido.get('Status', '')}", empresa, usuario,
                       paisagem=False, logo=logo)
    pdf.add_page()

    # Quadros: fornecedor e pedido
    largura = (pdf.largura_util - 4) / 2
    y = pdf.get_y()
    blocos = [
        ("FORNECEDOR", [
            ("", fornecedor.get("Nome") or pedido.get("Fornecedor", "")),
            ("CNPJ", fornecedor.get("CNPJ", "")), ("Contato", fornecedor.get("Contato", "")),
            ("Telefone", fornecedor.get("Telefone", "")), ("E-mail", fornecedor.get("Email", "")),
        ]),
        ("PEDIDO", [
            ("Número", numero), ("Emitido em", _data_br(pedido.get("Criado_Em"))),
            ("Solicitante", pedido.get("Criado_Por", "")),
            ("Entrega prevista", _data_br(pedido.get("Previsao_Entrega"))),
            ("Comprador", empresa),
        ]),
    ]
    for i, (titulo, linhas) in enumerate(blocos):
        x = pdf.l_margin + i * (largura + 4)
        pdf.set_draw_color(*COR["linha"])
        pdf.set_fill_color(*COR["zebra"])
        pdf.rect(x, y, largura, 38, style="DF")
        pdf.set_xy(x + 3, y + 2)
        pdf.fonte_(7.5, True, cor=COR["destaque"])
        pdf.cell(largura - 6, 5, titulo)
        linha_y = y + 8
        for rotulo, valor in linhas:
            if not valor:
                continue
            pdf.set_xy(x + 3, linha_y)
            if rotulo:
                pdf.fonte_(8, cor=COR["cinza"])
                pdf.cell(26, 5.5, pdf.t(rotulo))
                pdf.fonte_(8.5)
                pdf.cell(largura - 32, 5.5, pdf.caber(valor, largura - 32))
            else:
                pdf.fonte_(10.5, True)
                pdf.cell(largura - 6, 5.5, pdf.caber(valor, largura - 6))
            linha_y += 5.6
    pdf.set_y(y + 44)

    com_compra = {"Qtd_Compra", "Unidade_Compra", "Custo_Compra"} <= set(itens.columns)
    linhas = [{
        "Item": i + 1, "Codigo": l["Codigo"], "Nome": l["Nome_Peca"],
        "Unidade": l["Unidade_Compra"] if com_compra else l["Unidade"],
        "Qtd": float(l["Qtd_Compra"] if com_compra else l["Qtd_Pedida"]),
        "Custo": float(l["Custo_Compra"] if com_compra else l["Custo_Unitario"]),
        "Total": float(l["Qtd_Pedida"] * l["Custo_Unitario"]),
    } for i, (_, l) in enumerate(itens.iterrows())]
    pdf.tabela(
        [
            {"titulo": "#", "largura": 0.05, "chave": "Item", "alinhar": "C"},
            {"titulo": "Código", "largura": 0.15, "chave": "Codigo", "negrito": True},
            {"titulo": "Descrição", "largura": 0.31, "chave": "Nome"},
            {"titulo": "Un.", "largura": 0.13, "chave": "Unidade", "alinhar": "C"},
            {"titulo": "Qtd", "largura": 0.08, "chave": "Qtd", "alinhar": "R", "formato": _qtd, "negrito": True},
            {"titulo": "Preço unit.", "largura": 0.13, "chave": "Custo", "alinhar": "R", "formato": brl},
            {"titulo": "Total", "largura": 0.15, "chave": "Total", "alinhar": "R", "formato": brl, "negrito": True},
        ],
        linhas,
        total={"Codigo": "TOTAL", "Nome": f"{len(linhas)} item(ns)",
               "Total": float((itens["Qtd_Pedida"] * itens["Custo_Unitario"]).sum())},
        altura=7,
    )
    if pedido.get("Observacao"):
        pdf.fonte_(9, True)
        pdf.cell(0, 6, "Observações", new_x="LMARGIN", new_y="NEXT")
        pdf.fonte_(9)
        pdf.multi_cell(0, 5, pdf.t(pedido["Observacao"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.fonte_(8.5, cor=COR["cinza"])
    pdf.multi_cell(0, 4.5, pdf.t(
        f"Favor confirmar preço, disponibilidade e prazo de entrega. Na nota fiscal, informe o número do pedido ({numero})."
    ), new_x="LMARGIN", new_y="NEXT")
    pdf.garantir_espaco(30)
    pdf.ln(16)
    meia = pdf.largura_util / 2
    pdf.set_draw_color(*COR["texto"])
    for i, rotulo in enumerate(("Autorizado por (comprador)", "Recebido por (fornecedor)")):
        x = pdf.l_margin + i * meia + 8
        pdf.line(x, pdf.get_y(), x + meia - 16, pdf.get_y())
    pdf.ln(1.5)
    pdf.fonte_(8, cor=COR["cinza"])
    for rotulo in ("Autorizado por (comprador)", "Recebido por (fornecedor)"):
        pdf.cell(meia, 5, pdf.t(rotulo), align="C")
    pdf.ln()
    return bytes(pdf.output())
