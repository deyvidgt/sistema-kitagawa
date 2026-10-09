import io
import os
import re
import urllib.error
import urllib.request

# Logo do módulo (o app roda com a pasta do sistema RH como diretório de trabalho)
CAMINHO_LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
CAMINHO_CACHE_IMAGENS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache_imagens")
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF_AVAILABLE = False

try:
    from streamlit_qrcode_scanner import qrcode_scanner
    QRCODE_SCANNER_AVAILABLE = True
except ImportError:
    QRCODE_SCANNER_AVAILABLE = False

try:
    from ddgs import DDGS  # nome novo do duckduckgo-search (é o que o sistema RH instala)
    DDGS_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        DDGS_AVAILABLE = True
    except ImportError:
        DDGS_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")


def agora_brasilia():
    return datetime.now(FUSO_BRASILIA)


def _slugify(texto):
    texto = str(texto or "").strip().lower()
    substituicoes = {
        "á": "a", "à": "a", "â": "a", "ã": "a", "ä": "a",
        "é": "e", "è": "e", "ê": "e", "ë": "e",
        "í": "i", "ì": "i", "î": "i", "ï": "i",
        "ó": "o", "ò": "o", "ô": "o", "õ": "o", "ö": "o",
        "ú": "u", "ù": "u", "û": "u", "ü": "u",
        "ç": "c", "ñ": "n"
    }
    for orig, novo in substituicoes.items():
        texto = texto.replace(orig, novo)
    texto = re.sub(r"[^a-z0-9]+", "_", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto or "peca"


def scanner_botao(session_key, rotulo="📷 Escanear Código de Barras"):
    """Botão que abre a câmera do celular/tablet para ler código de barras
    ou QR code de uma peça, usando a lib html5-qrcode (câmera traseira por
    padrão). Ao ler com sucesso, grava o valor em st.session_state[session_key]
    e recarrega a página, para que o text_input com essa mesma key mostre o
    valor lido automaticamente.

    IMPORTANTE: deve ser chamado FORA de um st.form (Streamlit não permite
    st.button dentro de formulários) e ANTES do widget que usa session_key.
    """
    if not QRCODE_SCANNER_AVAILABLE:
        st.caption(
            "ℹ️ Leitura por câmera indisponível. Adicione `streamlit-qrcode-scanner` "
            "ao requirements.txt para habilitar o escaneamento."
        )
        return

    scan_key = f"scanner_ativo_{session_key}"

    if st.session_state.get(scan_key, False):
        st.caption("📷 Aponte a câmera para o código de barras da peça...")
        codigo_lido = qrcode_scanner(key=f"qr_{session_key}")
        if codigo_lido:
            st.session_state[session_key] = str(codigo_lido).strip()
            st.session_state[scan_key] = False
            st.toast(f"✅ Código lido: {codigo_lido}")
            st.rerun()
        if st.button("✖️ Fechar câmera", key=f"fechar_{session_key}", use_container_width=True):
            st.session_state[scan_key] = False
            st.rerun()
    else:
        if st.button(rotulo, key=f"abrir_{session_key}", use_container_width=True):
            st.session_state[scan_key] = True
            st.rerun()


def buscar_imagem_peca(nome_peca, maquina=""):
    if not nome_peca or not str(nome_peca).strip():
        return None

    cache_dir = CAMINHO_CACHE_IMAGENS
    os.makedirs(cache_dir, exist_ok=True)
    nome_arquivo = f"{_slugify(nome_peca)}.jpg"
    caminho_local = os.path.join(cache_dir, nome_arquivo)

    if os.path.exists(caminho_local) and os.path.getsize(caminho_local) > 0:
        return caminho_local

    if not DDGS_AVAILABLE:
        return None

    termo_busca = f"{maquina} {nome_peca}".strip()

    try:
        with DDGS() as ddgs:
            resultados = list(ddgs.images(keywords=termo_busca, region="br-pt", max_results=5))
    except Exception:
        return None

    if not resultados:
        return None

    for resultado in resultados:
        url_imagem = resultado.get("image")
        if not url_imagem:
            continue
        try:
            requisicao = urllib.request.Request(url_imagem, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(requisicao, timeout=6) as resposta:
                dados_imagem = resposta.read()
            if not dados_imagem:
                continue
            if PIL_AVAILABLE:
                try:
                    imagem = Image.open(io.BytesIO(dados_imagem))
                    imagem = imagem.convert("RGB")
                    imagem.thumbnail((600, 600), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.ANTIALIAS)
                    imagem.save(caminho_local, format="JPEG", quality=80)
                except Exception:
                    with open(caminho_local, "wb") as arquivo:
                        arquivo.write(dados_imagem)
            else:
                with open(caminho_local, "wb") as arquivo:
                    arquivo.write(dados_imagem)
            return caminho_local
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ConnectionError, ValueError, OSError):
            continue
    return None


def gerar_excel_completo(conn):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.read_sql("SELECT * FROM registro_manutencao", conn).to_excel(writer, sheet_name="Ordens de Servico", index=False)
        pd.read_sql("SELECT * FROM pecas_utilizadas", conn).to_excel(writer, sheet_name="Pecas Utilizadas", index=False)
        pd.read_sql("SELECT * FROM controle_pneus", conn).to_excel(writer, sheet_name="Controle de Pneus", index=False)
        pd.read_sql("SELECT * FROM estoque_pecas", conn).to_excel(writer, sheet_name="Estoque de Pecas", index=False)
        pd.read_sql("SELECT * FROM movimentacoes_estoque ORDER BY Data_Hora DESC", conn).to_excel(writer, sheet_name="Movimentacoes Estoque", index=False)
        pd.read_sql("SELECT * FROM fornecedores ORDER BY Nome", conn).to_excel(writer, sheet_name="Fornecedores", index=False)
    return output.getvalue()


def texto_pdf(valor, limite=None):
    """Texto seguro para as fontes padrão do PDF (latin-1): remove emojis e símbolos."""
    texto = str(valor if valor is not None else "")
    texto = texto.encode("latin-1", "ignore").decode("latin-1")
    texto = " ".join(texto.split())
    return texto[:limite] if limite else texto


def gerar_pdf_completo(df_os):
    if not FPDF_AVAILABLE:
        return None

    unicode_font_path = "DejaVuSansCondensed.ttf"
    use_unicode_font = os.path.exists(unicode_font_path)

    class PDF(FPDF):
        def header(self):
            if os.path.exists(CAMINHO_LOGO):
                self.image(CAMINHO_LOGO, 10, 8, 33)
            font_name = "DejaVu" if use_unicode_font else "helvetica"
            self.set_font(font_name, "B", 14)
            self.cell(80)
            self.cell(30, 10, "Relatorio de Manutencao de Frota", 0, 0, "C")
            self.ln(20)

        def footer(self):
            self.set_y(-15)
            font_name = "DejaVu" if use_unicode_font else "helvetica"
            self.set_font(font_name, "I", 8)
            self.cell(0, 10, f"Pagina {self.page_no()}", 0, 0, "C")

    pdf = PDF()
    if use_unicode_font:
        pdf.add_font("DejaVu", "", unicode_font_path, uni=True)
        pdf.add_font("DejaVu", "B", unicode_font_path, uni=True)
        pdf.add_font("DejaVu", "I", unicode_font_path, uni=True)
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.set_font("DejaVu" if use_unicode_font else "helvetica", "", 10)

    if not df_os.empty:
        pdf.set_font("DejaVu" if use_unicode_font else "helvetica", "B", 12)
        pdf.cell(0, 10, "Ultimas Ordens de Servico Registradas", 0, 1, "L")
        pdf.set_font("DejaVu" if use_unicode_font else "helvetica", "", 8)
        pdf.cell(30, 8, "Data", 1, 0, "C")
        pdf.cell(45, 8, "Maquina", 1, 0, "C")
        pdf.cell(35, 8, "Mecanico", 1, 0, "C")
        pdf.cell(20, 8, "Tipo", 1, 0, "C")
        pdf.cell(30, 8, "Status", 1, 0, "C")
        pdf.cell(30, 8, "Horimetro", 1, 1, "C")

        for _, r in df_os.iterrows():
            pdf.cell(30, 8, texto_pdf(r["Data_Hora"], 10), 1, 0, "C")
            pdf.cell(45, 8, texto_pdf(r["Maquina"], 22), 1, 0, "C")
            pdf.cell(35, 8, texto_pdf(r["Mecanico"], 18), 1, 0, "C")
            pdf.cell(20, 8, texto_pdf(r["Tipo"], 10), 1, 0, "C")
            pdf.cell(30, 8, texto_pdf(r["Status"], 15), 1, 0, "C")
            pdf.cell(30, 8, texto_pdf(r.get("Horimetro", "N/A")), 1, 1, "C")

    pdf_output = pdf.output(dest="S")
    if isinstance(pdf_output, str):
        return pdf_output.encode("latin1")
    if isinstance(pdf_output, bytearray):
        return bytes(pdf_output)
    return pdf_output
