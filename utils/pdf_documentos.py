# -*- coding: utf-8 -*-
"""
pdf_documentos.py — Documentos impressos de SST e RH que faltavam.

  • gerar_pdf_dds                 — lista de presença do DDS para assinar (NR-31 art. 87)
  • gerar_pdf_inspecao_nr31       — checklist de uma inspeção NR-31
  • gerar_pdf_termo_ferramenta    — termo de entrega e responsabilidade da ferramenta
  • gerar_pdf_encaminhamento_aso  — guia de encaminhamento para exame ocupacional
  • gerar_pdf_viagem              — lista de passageiros de uma viagem (transporte rural)
  • gerar_pdf_wbgt                — registro das leituras de calor do período
  • gerar_pdf_onboarding          — checklist de integração do funcionário
  • gerar_pdf_pdi                 — plano de desenvolvimento individual com as ações
  • gerar_pdf_avaliacao           — resultado de uma avaliação de desempenho

Todos recebem dados prontos (dicts/listas) e devolvem os bytes do PDF — a tela
monta os dados; aqui só o desenho. Mesmo visual do resto: A4, Helvetica, logo
no canto, nome/CNPJ da empresa da Configuração Inicial.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Iterable, Optional

try:
    from utils.pdf_base import pdf_safe, inserir_logo
except ImportError:
    from pdf_base import pdf_safe, inserir_logo

try:
    from utils.db_config import dados_empresa as _dados_empresa
except ImportError:
    try:
        from db_config import dados_empresa as _dados_empresa
    except ImportError:
        def _dados_empresa() -> dict:  # type: ignore
            return {"nome": "", "cnpj": "", "endereco": ""}

_W = 180  # largura útil (A4 210 − margens 15+15)


def _br(valor) -> str:
    """'2026-10-19' → '19/10/2026' (devolve o texto se não for data)."""
    t = str(valor or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(t[:19] if " " in t else t[:10], fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return t


def _empresa() -> dict:
    try:
        d = _dados_empresa() or {}
    except Exception:
        d = {}
    return {"nome": d.get("nome") or "IRMÃOS KITAGAWA LTDA", "cnpj": d.get("cnpj") or "",
            "endereco": d.get("endereco") or ""}


class _Doc:
    """FPDF com cabeçalho/rodapé do sistema e os blocos usados nos documentos."""

    def __init__(self, titulo: str, subtitulo: str = "", paisagem: bool = False):
        from fpdf import FPDF

        emp = _empresa()

        class _P(FPDF):
            def footer(self_):
                self_.set_y(-12)
                self_.set_font("Helvetica", "I", 7)
                self_.set_text_color(120, 120, 120)
                self_.cell(0, 5, pdf_safe(f"Sistema Kitagawa · emitido em {date.today().strftime('%d/%m/%Y')} "
                                          f"· página {self_.page_no()}"), align="C")
                self_.set_text_color(0, 0, 0)

        self.pdf = _P(orientation="L" if paisagem else "P", unit="mm", format="A4")
        self.w = 267 if paisagem else _W
        self.pdf.set_margins(15, 15, 15)
        self.pdf.set_auto_page_break(True, margin=16)
        self.pdf.add_page()
        inserir_logo(self.pdf, x=15, y=10, w=16)
        p = self.pdf
        p.set_font("Helvetica", "B", 10)
        p.cell(self.w, 5, pdf_safe(emp["nome"]), align="R", new_x="LMARGIN", new_y="NEXT")
        p.set_font("Helvetica", "", 8)
        linha = " · ".join(x for x in (f"CNPJ {emp['cnpj']}" if emp["cnpj"] else "", emp["endereco"]) if x)
        p.cell(self.w, 4, pdf_safe(linha), align="R", new_x="LMARGIN", new_y="NEXT")
        p.ln(5)
        p.set_font("Helvetica", "B", 14)
        p.cell(self.w, 8, pdf_safe(titulo.upper()), align="C", new_x="LMARGIN", new_y="NEXT")
        if subtitulo:
            p.set_font("Helvetica", "", 9)
            p.cell(self.w, 5, pdf_safe(subtitulo), align="C", new_x="LMARGIN", new_y="NEXT")
        p.set_line_width(0.4)
        p.line(15, p.get_y() + 2, 15 + self.w, p.get_y() + 2)
        p.ln(6)

    def campos(self, pares: Iterable[tuple[str, object]], colunas: int = 2) -> None:
        """Rótulo: valor, em `colunas` colunas."""
        p = self.pdf
        larg = self.w / colunas
        pares = [(r, v) for r, v in pares if v not in (None, "")]
        p.set_font("Helvetica", "B", 9)
        # coluna do rótulo do tamanho do maior rótulo (senão rótulo longo cobre o valor)
        w_rot = min(max((p.get_string_width(pdf_safe(f"{r}:")) for r, _ in pares), default=10) + 3, larg * 0.6)
        for i, (rot, val) in enumerate(pares):
            p.set_font("Helvetica", "B", 9)
            p.cell(w_rot, 6, pdf_safe(f"{rot}:"))
            p.set_font("Helvetica", "", 9)
            fim = (i % colunas == colunas - 1) or i == len(pares) - 1
            p.cell(larg - w_rot, 6, pdf_safe(val)[:70], new_x="LMARGIN" if fim else "RIGHT",
                   new_y="NEXT" if fim else "TOP")
        p.ln(3)

    def secao(self, titulo: str) -> None:
        p = self.pdf
        p.ln(2)
        p.set_font("Helvetica", "B", 10)
        p.set_fill_color(230, 236, 245)
        p.cell(self.w, 7, pdf_safe(titulo), fill=True, new_x="LMARGIN", new_y="NEXT")
        p.ln(1)

    def texto(self, texto: str, tamanho: int = 9) -> None:
        if not str(texto or "").strip():
            return
        self.pdf.set_font("Helvetica", "", tamanho)
        self.pdf.multi_cell(self.w, 5, pdf_safe(texto), new_x="LMARGIN", new_y="NEXT")
        self.pdf.ln(2)

    def tabela(self, cabecalho: list[str], linhas: list[list], larguras: list[float],
               altura: float = 7) -> None:
        """Tabela com cabeçalho repetido a cada página. larguras em proporção (somam qualquer coisa)."""
        p = self.pdf
        total = sum(larguras)
        ws = [self.w * l / total for l in larguras]

        def _cab():
            p.set_font("Helvetica", "B", 8)
            p.set_fill_color(40, 60, 100)
            p.set_text_color(255, 255, 255)
            for t, w in zip(cabecalho, ws):
                p.cell(w, 7, pdf_safe(t), border=1, fill=True, align="C")
            p.ln()
            p.set_text_color(0, 0, 0)
            p.set_font("Helvetica", "", 8)

        _cab()
        for n, linha in enumerate(linhas):
            if p.get_y() + altura > p.h - 18:
                p.add_page()
                _cab()
            p.set_fill_color(245, 247, 250)
            for valor, w in zip(linha, ws):
                txt = pdf_safe(valor)
                while txt and p.get_string_width(txt) > w - 2:
                    txt = txt[:-1]
                p.cell(w, altura, txt, border=1, fill=n % 2 == 1)
            p.ln()
        p.ln(3)

    def assinaturas(self, nomes: list[tuple[str, str]]) -> None:
        """[(nome, papel)] — linhas de assinatura lado a lado."""
        p = self.pdf
        if p.get_y() > p.h - 45:
            p.add_page()
        p.ln(14)
        larg = self.w / max(len(nomes), 1)
        y = p.get_y()
        for i, _ in enumerate(nomes):
            x = 15 + i * larg
            p.line(x + 6, y, x + larg - 6, y)
        p.ln(1)
        p.set_font("Helvetica", "", 8)
        for nome, papel in nomes:
            p.cell(larg, 4, pdf_safe(nome), align="C")
        p.ln()
        for nome, papel in nomes:
            p.cell(larg, 4, pdf_safe(papel), align="C")
        p.ln()

    def bytes(self) -> bytes:
        return bytes(self.pdf.output())


# ── Documentos ────────────────────────────────────────────────────────────────

def gerar_pdf_dds(dds: dict, participantes: list[str]) -> bytes:
    """Lista de presença do DDS: tema, condutor e uma linha de assinatura por participante."""
    d = _Doc("Diálogo Diário de Segurança — Lista de Presença", "NR-31, art. 87 — registro do tema e dos presentes")
    d.campos([("Data", _br(dds.get("data"))), ("Turno", dds.get("turno")),
              ("Frente / Equipe", dds.get("frente")), ("Condutor", dds.get("condutor"))])
    d.secao("Tema abordado")
    d.texto(dds.get("tema", ""))
    if dds.get("observacoes"):
        d.secao("Observações")
        d.texto(dds["observacoes"])
    d.secao(f"Participantes ({len(participantes)})")
    linhas = [[i, nome, ""] for i, nome in enumerate(participantes, 1)]
    linhas += [[len(participantes) + i, "", ""] for i in range(1, 4)]  # linhas em branco p/ quem faltou cadastrar
    d.tabela(["Nº", "Nome", "Assinatura"], linhas, [8, 92, 80], altura=9)
    d.assinaturas([(dds.get("condutor") or "", "Condutor do DDS")])
    return d.bytes()


def gerar_pdf_inspecao_nr31(cab: dict, itens: list[dict]) -> bytes:
    """itens: [{categoria, descricao, conforme, observacao}] — uma tabela por categoria."""
    nc = sum(1 for i in itens if i.get("conforme") == "Não Conforme")
    conf = sum(1 for i in itens if i.get("conforme") == "Conforme")
    d = _Doc("Inspeção de Segurança — NR-31", "Checklist de conformidade antes do início do turno")
    d.campos([("Data", _br(cab.get("data"))), ("Turno", cab.get("turno")),
              ("Frente / Talhão", cab.get("frente")), ("Responsável", cab.get("responsavel")),
              ("Itens", len(itens)), ("Conformes / Não conformes", f"{conf} / {nc}")])
    cats: dict[str, list] = {}
    for it in itens:
        cats.setdefault(it.get("categoria") or "Itens", []).append(it)
    for cat, lista in cats.items():
        d.secao(cat)
        d.tabela(["Item", "Situação", "Observação / ação corretiva"],
                 [[i.get("descricao"), i.get("conforme"), i.get("observacao") or ""] for i in lista],
                 [95, 25, 60])
    d.assinaturas([(cab.get("responsavel") or "", "Responsável pela inspeção")])
    return d.bytes()


def gerar_pdf_termo_ferramenta(entrega: dict) -> bytes:
    """entrega: ferramenta_numero, tipo, marca, funcionario, data_entrega, condicao_saida, observacoes."""
    d = _Doc("Termo de Entrega e Responsabilidade", "Ferramenta cortante — NR-31 (identificação individual)")
    d.campos([("Funcionário", entrega.get("funcionario")), ("Data de entrega", _br(entrega.get("data_entrega"))),
              ("Ferramenta nº", entrega.get("ferramenta_numero")), ("Tipo", entrega.get("tipo")),
              ("Marca", entrega.get("marca")), ("Condição na entrega", entrega.get("condicao_saida"))])
    d.secao("Declaração")
    d.texto(
        f"Declaro ter recebido da empresa {_empresa()['nome']} a ferramenta acima identificada, em "
        f"{entrega.get('condicao_saida') or 'boa'} condição, e me comprometo a: usá-la somente no serviço e "
        "com os EPIs exigidos (luvas, perneira, calçado de segurança); conservá-la e guardá-la no local "
        "indicado; comunicar imediatamente qualquer defeito, perda ou acidente; e devolvê-la quando "
        "solicitado ou no desligamento. Estou ciente de que o extravio ou dano proposital pode ser "
        "descontado na forma do art. 462, § 1º, da CLT."
    )
    if entrega.get("observacoes"):
        d.secao("Observações")
        d.texto(entrega["observacoes"])
    d.assinaturas([(entrega.get("funcionario") or "", "Funcionário"), ("", "Responsável pela entrega")])
    return d.bytes()


def gerar_pdf_encaminhamento_aso(exame: dict, funcionario: Optional[dict] = None) -> bytes:
    """exame: funcionario, tipo (texto), data_prevista, medico, observacoes. funcionario: cpf, funcao, setor, admissao."""
    f = funcionario or {}
    d = _Doc("Guia de Encaminhamento — Exame Ocupacional", "PCMSO — NR-07")
    d.campos([("Funcionário", exame.get("funcionario")), ("CPF", f.get("cpf")),
              ("Função", f.get("funcao")), ("Setor / equipe", f.get("setor")),
              ("Admissão", _br(f.get("admissao"))), ("Tipo de exame", exame.get("tipo")),
              ("Data prevista", _br(exame.get("data_prevista"))), ("Médico / clínica", exame.get("medico"))])
    d.secao("Solicitação")
    d.texto(
        f"Encaminhamos o(a) funcionário(a) acima para realização do exame {str(exame.get('tipo') or '').lower()}, "
        "conforme o PCMSO da empresa. Solicitamos a emissão do Atestado de Saúde Ocupacional (ASO) "
        "com a conclusão de aptidão para a função."
    )
    if exame.get("observacoes"):
        d.secao("Observações / exames complementares")
        d.texto(exame["observacoes"])
    d.assinaturas([("", "RH / responsável pelo encaminhamento"), ("", "Recebido pela clínica")])
    return d.bytes()


def gerar_pdf_viagem(viagem: dict, veiculo: dict, passageiros: list[str]) -> bytes:
    d = _Doc("Transporte de Trabalhadores — Lista de Passageiros", "NR-31, item 31.16")
    d.campos([("Data", _br(viagem.get("data"))), ("Veículo", f"{veiculo.get('placa', '')} — {veiculo.get('tipo', '')}"),
              ("Motorista", viagem.get("motorista") or veiculo.get("motorista")),
              ("Capacidade", veiculo.get("capacidade")),
              ("Origem", viagem.get("origem")), ("Destino", viagem.get("destino")),
              ("Saída", viagem.get("horario_saida")), ("Retorno", viagem.get("horario_retorno")),
              ("Vistoria válida até", _br(veiculo.get("validade_vistoria")))])
    d.secao(f"Passageiros ({len(passageiros)})")
    d.tabela(["Nº", "Nome", "Assinatura"], [[i, n, ""] for i, n in enumerate(passageiros, 1)], [8, 92, 80], altura=9)
    if viagem.get("observacoes"):
        d.secao("Observações")
        d.texto(viagem["observacoes"])
    d.assinaturas([(viagem.get("motorista") or veiculo.get("motorista") or "", "Motorista")])
    return d.bytes()


def gerar_pdf_wbgt(leituras: list[dict], periodo: str) -> bytes:
    crit = sum(1 for l in leituras if l.get("status") == "CRITICO")
    alerta = sum(1 for l in leituras if l.get("status") == "ALERTA")
    d = _Doc("Monitoramento de Calor — IBUTG (WBGT)", f"NR-15 Anexo 3 · {periodo}", paisagem=True)
    d.campos([("Leituras", len(leituras)), ("Alertas", alerta), ("Críticas", crit),
              ("WBGT máximo", f"{max((float(l.get('wbgt') or 0) for l in leituras), default=0):.1f} °C".replace(".", ","))],
             colunas=4)
    d.tabela(["Data", "Hora", "Local", "Regime", "Bulbo úmido", "Globo", "Bulbo seco", "WBGT", "Limite",
              "Situação", "Ação", "Medido por"],
             [[_br(l.get("data")), l.get("hora"), l.get("local"), l.get("regime_trabalho"),
               l.get("temperatura_bulbo_umido"), l.get("temperatura_globo"), l.get("temperatura_bulbo_seco"),
               l.get("wbgt"), l.get("limite_nr15"), l.get("status"), l.get("regime_recomendado"), l.get("operador")]
              for l in leituras],
             [16, 11, 24, 15, 14, 12, 14, 12, 12, 16, 40, 24])
    d.assinaturas([("", "Responsável pelas medições")])
    return d.bytes()


def gerar_pdf_onboarding(funcionario: str, tarefas: list[dict]) -> bytes:
    feitas = sum(1 for t in tarefas if t.get("concluido"))
    d = _Doc("Checklist de Integração (Onboarding)", funcionario)
    d.campos([("Funcionário", funcionario), ("Concluídas", f"{feitas} de {len(tarefas)}")])
    d.tabela(["Categoria", "Tarefa", "Responsável", "Prazo", "OK", "Observação"],
             [[t.get("categoria"), t.get("tarefa"), t.get("responsavel"), _br(t.get("prazo")),
               "Sim" if t.get("concluido") else "", t.get("observacoes") or ""] for t in tarefas],
             [24, 55, 22, 18, 8, 45])
    d.assinaturas([(funcionario, "Funcionário"), ("", "RH")])
    return d.bytes()


def gerar_pdf_pdi(pdi: dict, acoes: list[dict]) -> bytes:
    d = _Doc("Plano de Desenvolvimento Individual (PDI)", pdi.get("funcionario", ""))
    d.campos([("Funcionário", pdi.get("funcionario")), ("Gestor", pdi.get("gestor")),
              ("Ciclo", pdi.get("ciclo")), ("Prazo final", _br(pdi.get("prazo"))),
              ("Situação", pdi.get("status"))])
    d.secao("Objetivo geral")
    d.texto(pdi.get("objetivo_geral", ""))
    d.secao(f"Ações ({len(acoes)})")
    d.tabela(["Ação", "Responsável", "Prazo", "Situação"],
             [[a.get("descricao"), a.get("responsavel"), _br(a.get("prazo")), a.get("status")] for a in acoes],
             [95, 35, 20, 25])
    d.assinaturas([(pdi.get("funcionario") or "", "Funcionário"), (pdi.get("gestor") or "", "Gestor")])
    return d.bytes()


def gerar_pdf_avaliacao(ciclo: dict, avaliacao: dict, notas: list[tuple[str, object]]) -> bytes:
    """notas: [(pergunta, nota)]."""
    d = _Doc("Avaliação de Desempenho", f"{ciclo.get('nome', '')} · {ciclo.get('periodo', '')}")
    d.campos([("Avaliado", avaliacao.get("avaliado")), ("Avaliador", avaliacao.get("avaliador")),
              ("Tipo", avaliacao.get("tipo")), ("Nota geral", avaliacao.get("nota_geral"))])
    d.tabela(["Critério", "Nota"], [[p, n] for p, n in notas], [150, 30])
    if avaliacao.get("comentarios"):
        d.secao("Comentários")
        d.texto(avaliacao["comentarios"])
    d.assinaturas([(avaliacao.get("avaliado") or "", "Avaliado"), (avaliacao.get("avaliador") or "", "Avaliador")])
    return d.bytes()
