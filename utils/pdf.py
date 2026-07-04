# -*- coding: utf-8 -*-
import logging
import os
from utils.decimo_pdf import _pdf_safe  # sanitiza Latin-1 para fpdf2
import pandas as pd
from fpdf import FPDF
from datetime import datetime
logger = logging.getLogger(__name__)

# =====================================================
# CLASSE BASE PARA PDFs KITAGAWA
# =====================================================


class PDFKitagawa(FPDF):
    """Classe base com estilo padronizado para todos os PDFs"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_auto_page_break(auto=True, margin=15)

    def add_logo(self, x=10, y=8, w=25):
        """Adiciona logo se existir — busca em múltiplos caminhos."""
        try:
            from utils.decimo_pdf import _get_logo_path
        except ImportError:
            from decimo_pdf import _get_logo_path
        _logo = _get_logo_path()
        if _logo:
            self.image(_logo, x, y, w)

    def add_title(self, title, subtitle=None):
        """Adiciona título centralizado com estilo"""
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, title, 0, 1, "C")
        if subtitle:
            self.set_font("Helvetica", "I", 10)
            self.cell(0, 6, subtitle, 0, 1, "C")
        self.ln(5)

    def add_info_box(self, data_dict, cols=2):
        """Adiciona caixa de informações"""
        self.set_fill_color(240, 240, 240)
        self.set_font("Helvetica", "B", 9)

        items = list(data_dict.items())
        col_width = (self.w - 20) / cols

        for i, (key, value) in enumerate(items):
            if i > 0 and i % cols == 0:
                self.ln()
            self.cell(col_width, 6, f"{key}: {value}", 0, 0, "L")
        self.ln(8)


# =====================================================
# PDF PARA ESCALA MENSAL (HORIZONTAL)
# =====================================================


class PDFEscala(PDFKitagawa):
    """PDF para quadro de escala mensal"""

    def header(self):
        self.add_logo(10, 8, 20)
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, "KITAGAWA - Escala Mensal", 0, 1, "C")
        self.ln(3)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(
            0, 5, f'Gerado em {datetime.now().strftime("%d/%m/%Y às %H:%M")}', 0, 0, "C"
        )


def gerar_pdf_escala_horizontal(df, mes, ano):
    """
    Gera PDF da escala mensal em formato horizontal (A4 Paisagem)

    Args:
        df: DataFrame com colunas 'Funcionário' e dias (1-31)
        mes: Mês de referência
        ano: Ano de referência

    Returns:
        bytes: conteúdo do PDF pronto para st.download_button(data=...)
    """
    pdf = PDFEscala(orientation="L", unit="mm", format="A4")
    pdf.add_page()

    # Informações do período
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, f"Período: {mes}/{ano}", ln=True, align="C")
    pdf.ln(3)

    # Colunas de dias
    colunas_dias = [c for c in df.columns if str(c).isdigit()]
    num_dias = len(colunas_dias)

    # ✅ FIX BUG: DataFrame vazio (sem colunas de dias) causava ZeroDivisionError
    # na divisão (pdf.w - ...) / num_dias. Retornar PDF vazio com aviso.
    if num_dias == 0:
        pdf.set_font("Helvetica", "B", 12)
        pdf.ln(20)
        pdf.cell(0, 10, "Nenhum dado de escala disponivel para o periodo.", ln=True, align="C")
        return bytes(pdf.output())

    # Dimensões da tabela
    largura_nome = 45
    largura_dia = min(7, (pdf.w - largura_nome - 20) / num_dias)

    # Cabeçalho da tabela
    pdf.set_fill_color(70, 130, 180)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8)

    pdf.cell(largura_nome, 8, "Funcionário", border=1, align="C", fill=True)
    for dia in colunas_dias:
        pdf.cell(largura_dia, 8, str(int(dia)), border=1, align="C", fill=True)
    pdf.ln()

    # Linhas de dados
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 7)

    for index, row in df.iterrows():
        # Alterna cor de fundo
        if index % 2 == 0:
            pdf.set_fill_color(250, 250, 250)
        else:
            pdf.set_fill_color(255, 255, 255)

        # Nome do funcionário
        # ✅ FIX BUG 3: fallback correto — tenta "Funcionário" (com acento), depois "Funcionario" (sem), depois "nome"
        nome = str(row.get("Funcionário", row.get("Funcionario", row.get("nome", ""))))[:25]
        pdf.cell(largura_nome, 7, nome, border=1, fill=True)

        # Dias
        for dia in colunas_dias:
            status = row.get(dia, "-")

            # Define sigla e cor
            if status == "Trabalho":
                sigla = "T"
                cor = (144, 238, 144)  # Verde claro
            elif status == "Folga":
                sigla = "F"
                cor = (255, 182, 193)  # Rosa claro
            elif status == "Feriado":
                sigla = "H"
                cor = (255, 255, 153)  # Amarelo claro
            else:
                sigla = "-"
                cor = (255, 255, 255)

            pdf.set_fill_color(*cor)
            pdf.cell(largura_dia, 7, sigla, border=1, align="C", fill=True)

        pdf.ln()

    # Legenda
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 6, "Legenda:", ln=True)
    pdf.set_font("Helvetica", "", 8)

    legendas = [
        ("T = Trabalho", 144, 238, 144),
        ("F = Folga", 255, 182, 193),
        ("H = Feriado", 255, 255, 153),
    ]

    for texto, r, g, b in legendas:
        pdf.set_fill_color(r, g, b)
        pdf.cell(30, 5, texto, border=1, fill=True)
        pdf.cell(5, 5, "", border=0)

    # Rodapé com estatísticas
    pdf.ln(8)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 6, f"Total de Funcionários: {len(df)}", ln=True)

    # ✅ MEL 5: retorna bytes diretamente (sem gravar em disco)
    # Alinhado com pdf_folha.py — o chamador usa st.download_button(data=bytes)
    return bytes(pdf.output())


# =====================================================
# PDF PARA ESPELHO DE PONTO INDIVIDUAL
# =====================================================


class PDFPonto(PDFKitagawa):
    """PDF para espelho de ponto individual"""

    def __init__(self, funcionario_nome):
        super().__init__()
        self.funcionario_nome = funcionario_nome

    def header(self):
        self.add_logo(10, 8, 25)
        self.set_font("Helvetica", "B", 12)
        self.cell(0, 10, "KITAGAWA - Espelho de Ponto Mensal", 0, 1, "C")
        self.set_font("Helvetica", "I", 10)
        self.cell(0, 6, self.funcionario_nome, 0, 1, "C")
        self.ln(5)

    def footer(self):
        self.set_y(-35)
        self.set_font("Helvetica", "I", 8)
        self.cell(
            0, 5, f'Gerado em {datetime.now().strftime("%d/%m/%Y às %H:%M")}', 0, 1, "C"
        )
        self.ln(5)
        self.cell(0, 5, "__________________________________________", 0, 1, "C")
        self.cell(0, 5, "Assinatura do Funcionário", 0, 0, "C")


def gerar_pdf_ponto(df_funcionario, dados_func, mes_referencia, conn):
    """
    Gera PDF do espelho de ponto individual com totalizações

    Args:
        df_funcionario: DataFrame com registros de ponto do funcionário
        dados_func: Dicionário com dados do funcionário
        mes_referencia: String com mês/ano (ex: "01/2025")
        conn: Conexão com banco de dados SQLite

    Returns:
        bytes: conteúdo do PDF pronto para st.download_button(data=...)
    """
    pdf = PDFPonto(dados_func["nome"])
    pdf.add_page()

    # ===== SEÇÃO 1: DADOS DO FUNCIONÁRIO =====
    pdf.set_fill_color(240, 248, 255)
    pdf.rect(10, pdf.get_y(), pdf.w - 20, 32, "F")

    pdf.set_font("Helvetica", "B", 10)
    y_inicial = pdf.get_y() + 3

    # Linha 1 — nome ocupa a linha inteira (170mm) para não cobrir a Matrícula
    pdf.set_xy(15, y_inicial)
    pdf.cell(170, 6, f"Funcionário: {dados_func['nome']}", 0, 1)

    # Linha 2
    pdf.set_x(15)
    pdf.cell(85, 6, f"Matrícula: {dados_func['matricula']}", 0, 0)
    pdf.cell(85, 6, f"Equipe: {dados_func['equipe']}", 0, 1)

    # Linha 3
    pdf.set_x(15)
    pdf.cell(85, 6, f"Cargo: {dados_func.get('funcao', 'Não Informado')}", 0, 0)
    pdf.cell(85, 6, f"Escala: {dados_func['tipo_escala']}", 0, 1)

    # Linha 4
    pdf.set_x(15)
    pdf.cell(85, 6, f"Mês/Ano: {mes_referencia}", 0, 0)
    if "data_admissao" in dados_func:
        pdf.cell(85, 6, f"Admissão: {dados_func['data_admissao']}", 0, 1)
    else:
        pdf.ln(6)

    pdf.ln(8)

    # ===== SEÇÃO 2: TABELA DE REGISTROS =====
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Registros de Ponto:", ln=True)
    pdf.ln(2)

    # Cabeçalho da tabela
    pdf.set_fill_color(70, 130, 180)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8)

    colunas = [
        ("Data", 22),
        ("Entrada", 22),
        ("Saída", 22),
        ("Normal", 20),
        ("Extra 50%", 20),
        ("Extra 100%", 22),
        ("Total", 18),
        ("Observação", 44),
    ]

    for col_nome, col_width in colunas:
        pdf.cell(col_width, 8, col_nome, 1, 0, "C", True)
    pdf.ln()

    # Busca status da escala
    try:
        df_escala = pd.read_sql(
            # ✅ FIX: Parametrizado para evitar SQL injection (nome vinha direto via f-string)
            "SELECT data, status FROM escala WHERE nome=?",
            conn,
            params=[dados_func['nome']]
        )
    except Exception:
        df_escala = pd.DataFrame(columns=["data", "status"])

    # Variáveis para totalização
    total_normal = 0
    total_extra_50 = 0
    total_extra_100 = 0
    total_geral = 0
    dias_trabalhados = 0

    # Linhas de dados
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 8)

    for index, row in df_funcionario.iterrows():
        # Alterna cor de fundo
        if index % 2 == 0:
            pdf.set_fill_color(250, 250, 250)
        else:
            pdf.set_fill_color(255, 255, 255)

        # Busca status do dia
        data_str = str(row["data"])
        status_dia = df_escala[df_escala["data"] == data_str]["status"].tolist()
        obs = status_dia[0] if status_dia else "Trabalho"

        # Calcula totais
        normal = row.get("normal", 0)
        extra_50 = row.get("extra_50", 0)
        extra_100 = row.get("extra_100", 0)
        total_dia = normal + extra_50 + extra_100

        total_normal += normal
        total_extra_50 += extra_50
        total_extra_100 += extra_100
        total_geral += total_dia

        if total_dia > 0:
            dias_trabalhados += 1

        # Formata data
        try:
            data_obj = pd.to_datetime(data_str)
            data_formatada = data_obj.strftime("%d/%m")
        except Exception:
            data_formatada = data_str

        # Células
        pdf.cell(22, 7, data_formatada, 1, 0, "C", True)
        pdf.cell(22, 7, str(row.get("entrada", "-")), 1, 0, "C", True)
        pdf.cell(22, 7, str(row.get("saida", "-")), 1, 0, "C", True)
        pdf.cell(20, 7, f"{normal:.2f}", 1, 0, "C", True)
        pdf.cell(20, 7, f"{extra_50:.2f}", 1, 0, "C", True)
        pdf.cell(22, 7, f"{extra_100:.2f}", 1, 0, "C", True)
        pdf.cell(18, 7, f"{total_dia:.2f}", 1, 0, "C", True)
        pdf.cell(44, 7, obs[:15], 1, 1, "C", True)

    # ===== SEÇÃO 3: TOTALIZAÇÃO =====
    pdf.ln(3)
    pdf.set_fill_color(70, 130, 180)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)

    pdf.cell(88, 8, "TOTALIZAÇÃO DO PERÍODO", 1, 0, "C", True)
    pdf.cell(20, 8, f"{total_normal:.2f}h", 1, 0, "C", True)
    pdf.cell(20, 8, f"{total_extra_50:.2f}h", 1, 0, "C", True)
    pdf.cell(22, 8, f"{total_extra_100:.2f}h", 1, 0, "C", True)
    pdf.cell(18, 8, f"{total_geral:.2f}h", 1, 1, "C", True)

    # ===== SEÇÃO 4: ESTATÍSTICAS =====
    pdf.ln(5)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Estatísticas do Período:", ln=True)
    pdf.set_font("Helvetica", "", 9)

    media_horas_dia = total_geral / dias_trabalhados if dias_trabalhados > 0 else 0
    perc_extra = (
        (total_extra_50 + total_extra_100) / total_geral * 100 if total_geral > 0 else 0
    )

    estatisticas = [
        # ✅ FIX BUG: caracteres "•" (U+2022) causavam UnicodeEncodeError porque
        # a fonte Helvetica do fpdf usa latin-1 e não suporta esse caractere.
        # Substituídos por ">>" (ASCII puro, compatível com qualquer fonte).
        f">> Dias trabalhados: {dias_trabalhados}",
        f">> Media de horas/dia: {media_horas_dia:.2f}h",
        f">> Total de horas extras: {total_extra_50 + total_extra_100:.2f}h",
        f">> Percentual de extras: {perc_extra:.1f}%",
    ]

    for stat in estatisticas:
        pdf.cell(0, 5, stat, ln=True)

    # ===== SEÇÃO 5: OBSERVAÇÕES =====
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Observações:", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(
        0,
        5,
        "Este documento é válido apenas para fins de conferência. "
        "Para efeitos legais, considerar o registro oficial do sistema de ponto eletrônico.",
    )

    # ✅ MEL 5: retorna bytes diretamente (sem gravar em disco)
    # Alinhado com pdf_folha.py — o chamador usa st.download_button(data=bytes)
    return bytes(pdf.output())


# =====================================================
# FUNÇÃO EXTRA: RELATÓRIO CONSOLIDADO DE EQUIPE
# =====================================================


def gerar_pdf_relatorio_equipe(df_consolidado, equipe, mes_referencia):
    """
    Gera relatório consolidado de uma equipe

    Args:
        df_consolidado: DataFrame com totais por funcionário
        equipe: Nome da equipe
        mes_referencia: Período de referência

    Returns:
        bytes: conteúdo do PDF pronto para st.download_button(data=...)
    """
    pdf = PDFKitagawa()
    pdf.add_page()

    pdf.add_logo()
    pdf.add_title(
        "KITAGAWA - Relatório Consolidado de Equipe",
        f"Equipe: {equipe} | Período: {mes_referencia}",
    )

    # Cabeçalho da tabela
    pdf.set_fill_color(70, 130, 180)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)

    pdf.cell(60, 8, "Funcionário", 1, 0, "C", True)
    pdf.cell(25, 8, "Normal", 1, 0, "C", True)
    pdf.cell(25, 8, "Extra 50%", 1, 0, "C", True)
    pdf.cell(25, 8, "Extra 100%", 1, 0, "C", True)
    pdf.cell(25, 8, "Total", 1, 1, "C", True)

    # Dados
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 9)

    for index, row in df_consolidado.iterrows():
        pdf.cell(60, 7, str(row["nome"])[:30], 1, 0)
        pdf.cell(25, 7, f"{row['normal']:.2f}", 1, 0, "C")
        pdf.cell(25, 7, f"{row['extra_50']:.2f}", 1, 0, "C")
        pdf.cell(25, 7, f"{row['extra_100']:.2f}", 1, 0, "C")
        pdf.cell(25, 7, f"{row['total']:.2f}", 1, 1, "C")

    # ✅ MEL 5: retorna bytes diretamente (sem gravar em disco)
    return bytes(pdf.output())
    # ✅ FIX BUG 4: segundo 'return nome_arquivo' removido — era código morto (nunca alcançado)
