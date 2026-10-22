# -*- coding: utf-8 -*-
"""
registro_importacao.py — Importação em massa de registros de ponto
==================================================================
Sistema Kitagawa v2026.5

Funcionalidades:
  • Upload de planilha Excel/CSV com registros de ponto
  • Validação dos dados antes de inserir
  • Preview com erros destacados antes de confirmar
  • Inserção em lote com relatório de resultado
  • Download de planilha modelo
"""
from __future__ import annotations

import io
import logging
from datetime import datetime, date, time as dt_time

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

# ── Colunas esperadas na planilha ────────────────────────────────────────────
COLUNAS_MODELO = [
    "nome",           # Nome do funcionário (deve existir no banco)
    "data",           # DD/MM/YYYY ou YYYY-MM-DD
    "entrada",        # HH:MM
    "saida",          # HH:MM
    "almoco_ida",     # HH:MM (opcional — padrão 12:00)
    "almoco_retorno", # HH:MM (opcional — padrão 13:00)
]

COLUNAS_OPCIONALES = {"almoco_ida", "almoco_retorno"}

# ── Gerador de planilha modelo ────────────────────────────────────────────────

MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO",
         "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]

# Folha de ponto (modelo de papel da fazenda): uma aba por funcionário/mês.
# Colunas da tabela — a leitura usa a POSIÇÃO, não o texto do cabeçalho.
_FOLHA_COLUNAS = [("DIA", 6), ("ENTRADA", 11), ("INTERVALO\nSAÍDA", 11), ("INTERVALO\nVOLTA", 11),
                  ("SAÍDA", 11), ("SERVIÇO REALIZADO", 36), ("ASSINATURA", 24)]
_FOLHA_LINHA_CAB = 5  # linha do cabeçalho DIA | ENTRADA | ...; dias 1–31 logo abaixo


def _gerar_planilha_modelo() -> bytes:
    """Planilha .xlsx no formato da folha de ponto de papel (colorida), pronta para preencher."""
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    verde, verde_claro, grafite = "3A7D2C", "EEF6E6", "2F2F2F"
    fino = Side(style="thin", color="9E9E9E")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    entrada_fill = PatternFill("solid", fgColor="FFF8D6")
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Folha 1"
    for i, (_, larg) in enumerate(_FOLHA_COLUNAS, start=1):
        ws.column_dimensions[chr(64 + i)].width = larg

    # Linha 1 — faixa de título com o logo
    ws.row_dimensions[1].height = 42
    for c in range(1, 8):
        ws.cell(1, c).fill = PatternFill("solid", fgColor=grafite)
    ws.merge_cells("B1:G1")
    ws["B1"] = "FOLHA DE PONTO"
    ws["B1"].font = Font(bold=True, size=18, color="8DC63F")
    ws["B1"].alignment = Alignment(horizontal="center", vertical="center")
    try:
        from openpyxl.drawing.image import Image as _XLImage
        try:
            from utils.pdf_base import get_logo_path
        except ImportError:
            from pdf_base import get_logo_path
        logo = _XLImage(get_logo_path())
        logo.width = logo.height = 50
        ws.add_image(logo, "A1")
    except Exception:
        pass  # sem logo a planilha funciona igual

    # Linhas 2–3 — Nome / Mês / Propriedade / Ano (células amarelas = preencher)
    def _rotulo(ref, texto):
        ws[ref] = texto
        ws[ref].font = Font(bold=True, color=verde)
        ws[ref].alignment = Alignment(horizontal="right", vertical="center")

    def _campo(faixa):
        if ":" in faixa and faixa.split(":")[0] != faixa.split(":")[1]:
            ws.merge_cells(faixa)
        for linha in ws[faixa]:
            for cel in linha:
                cel.fill, cel.border = entrada_fill, borda
        ini = ws[faixa.split(":")[0]]
        ini.font = Font(bold=True, size=12)
        ini.alignment = Alignment(horizontal="left", vertical="center")

    for r in (2, 3):
        ws.row_dimensions[r].height = 24
    ws.merge_cells("A2:B2"); _rotulo("A2", "Nome:");        _campo("C2:E2")
    _rotulo("F2", "Mês:");                                   _campo("G2:G2")
    ws.merge_cells("A3:B3"); _rotulo("A3", "Propriedade:"); _campo("C3:E3")
    _rotulo("F3", "Ano:");                                   _campo("G3:G3")
    ws["G3"] = date.today().year
    dv_mes = DataValidation(type="list", formula1='"' + ",".join(MESES) + '"', allow_blank=True)
    ws.add_data_validation(dv_mes)
    dv_mes.add("G2")

    # Cabeçalho da tabela + dias 1..31
    h = _FOLHA_LINHA_CAB
    ws.row_dimensions[h].height = 32
    for i, (titulo, _) in enumerate(_FOLHA_COLUNAS, start=1):
        cel = ws.cell(h, i, titulo)
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor=verde)
        cel.alignment, cel.border = centro, borda
    for dia in range(1, 32):
        r = h + dia
        ws.row_dimensions[r].height = 20
        fundo = PatternFill("solid", fgColor=verde_claro if dia % 2 == 0 else "FFFFFF")
        for c in range(1, 8):
            cel = ws.cell(r, c)
            cel.fill, cel.border = fundo, borda
            cel.alignment = Alignment(horizontal="center" if c <= 5 else "left", vertical="center")
            if 2 <= c <= 5:
                cel.number_format = "hh:mm"
        ws.cell(r, 1, dia).font = Font(bold=True, color=verde)
    ultima = h + 31
    # Dia de folga (FOLGA escrito na ENTRADA) fica laranja
    ws.conditional_formatting.add(
        f"A{h + 1}:G{ultima}",
        FormulaRule(formula=[f'UPPER(TRIM($B{h + 1}))="FOLGA"'],
                    fill=PatternFill("solid", fgColor="FFE0B2"), font=Font(color="E65100", bold=True)),
    )

    # Rodapé
    r = ultima + 2
    ws.row_dimensions[r].height = 26
    ws.merge_cells(f"A{r}:B{r}"); _rotulo(f"A{r}", "Total Horas Extras:")
    ws.merge_cells(f"C{r}:D{r}")
    ws.cell(r, 3).border = Border(bottom=fino)
    ws.cell(r, 4).border = Border(bottom=fino)
    _rotulo(f"F{r}", "Assinatura Empregador(a):")
    ws.cell(r, 7).border = Border(bottom=fino)

    ws.freeze_panes = f"A{h + 1}"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True

    # Aba de instruções
    ins = wb.create_sheet("Como preencher")
    ins.column_dimensions["A"].width = 100
    ins["A1"] = "COMO PREENCHER A FOLHA DE PONTO"
    ins["A1"].font = Font(bold=True, size=14, color=verde)
    passos = [
        "1. Uma aba por funcionário e mês. Para outro funcionário: clique com o botão direito na aba "
        "'Folha 1' > Mover ou copiar > marque 'Criar uma cópia'.",
        "2. Preencha as células amarelas: Nome (igual ao cadastro do sistema), Mês, Ano e Propriedade.",
        "3. Em cada dia, digite os horários como 07:30. INTERVALO SAÍDA/VOLTA podem ficar em branco "
        "se não houve intervalo.",
        "4. Dia de folga: escreva FOLGA na coluna ENTRADA (a linha fica laranja e não é importada).",
        "5. Turno que passa da meia-noite (ex.: entrada 18:00 e saída 02:13) é lançado na data da entrada.",
        "6. SERVIÇO REALIZADO vai para a observação do registro. ASSINATURA é só para a folha impressa.",
        "7. No sistema: Registrar Ponto > Importação em Massa por Planilha > envie o arquivo.",
    ]
    for i, t in enumerate(passos, start=3):
        ins.cell(i, 1, t).alignment = Alignment(wrap_text=True, vertical="top")
        ins.row_dimensions[i].height = 32

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _gerar_modelo_pdf() -> bytes:
    """Folha de ponto em PDF A4, igual à de papel da fazenda, para imprimir e preencher à mão.
    Mesmo desenho que o "Ler horários" (foto/PDF) já lê."""
    from fpdf import FPDF
    try:
        from utils.pdf_base import get_logo_path, pdf_safe
    except ImportError:
        from pdf_base import get_logo_path, pdf_safe

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    esq, dir_ = 15.0, 10.0
    largura = pdf.w - esq - dir_
    cinza = (90, 90, 90)
    verde, verde_claro = (58, 125, 44), (238, 246, 230)  # as cores do modelo .xlsx

    # Topo: logo + Nome / Mês / Ano e Propriedade, com linha para escrever
    logo = get_logo_path()
    if logo:
        try:
            pdf.image(logo, esq, 10, 16)
        except Exception:
            pass

    def _campo(x: float, y: float, rotulo: str, ate: float) -> None:
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*verde)
        pdf.set_xy(x, y)
        pdf.cell(pdf.get_string_width(rotulo) + 1, 6, pdf_safe(rotulo))
        pdf.set_draw_color(*cinza)
        pdf.line(pdf.get_x(), y + 5.5, ate, y + 5.5)

    x0, fim = esq + 19, pdf.w - dir_
    _campo(x0, 13, "Nome:", x0 + 92)
    _campo(x0 + 93, 13, "Mês:", x0 + 133)
    _campo(x0 + 135, 13, "Ano:", fim)
    _campo(x0, 21, "Propriedade:", fim)

    # Tabela: cabeçalho + dias 1–31 + 1 linha em branco (como no papel)
    colunas = [("Dia", 5.5), ("ENTRADA", 19.5), ("INTER", 19), ("INTER", 18.5), ("SAIDA", 19),
               ("SERVIÇO REALIZADO", 59), ("ASSINATURA", 44)]
    escala = largura / sum(w for _, w in colunas)
    larguras = [w * escala for _, w in colunas]
    y, h = 30.0, 7.3
    pdf.set_draw_color(158, 158, 158)
    pdf.set_line_width(0.2)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(*verde)
    pdf.set_text_color(255, 255, 255)
    x = esq
    for (titulo, _), w in zip(colunas, larguras):
        pdf.set_xy(x, y)
        pdf.cell(w, h, pdf_safe(titulo), border=1, align="C", fill=True)
        x += w
    pdf.set_text_color(*verde)
    pdf.set_font("Helvetica", "B", 7)
    for linha in range(1, 33):
        y += h
        x = esq
        pdf.set_fill_color(*(verde_claro if linha % 2 == 0 else (255, 255, 255)))
        for c, w in enumerate(larguras):
            pdf.set_xy(x, y)
            texto = str(linha) if c == 0 and linha <= 31 else ""
            pdf.cell(w, h, texto, border=1, align="R", fill=True)
            x += w

    # Rodapé
    y += h + 7
    _campo(esq + 4, y, "Total Horas Extras:", esq + 70)
    _campo(esq + 76, y, "Assinatura Empregador (a):", fim)
    return bytes(pdf.output())


def _hora_txt(v) -> str:
    """Hora de uma célula do Excel (time, datetime, fração de dia ou texto '7:30'/'7.30'/'7h30') → 'HH:MM'."""
    if v is None:
        return ""
    if isinstance(v, datetime):
        v = v.time()
    if isinstance(v, dt_time):
        return v.strftime("%H:%M")
    if isinstance(v, (int, float)) and 0 <= v < 1:
        minutos = round(v * 24 * 60)
        return f"{minutos // 60 % 24:02d}:{minutos % 60:02d}"
    t = str(v).strip().lower().replace("h", ":").replace(".", ":").replace(";", ":")
    partes = t.split(":")
    if len(partes) >= 2 and partes[0].isdigit() and partes[1][:2].isdigit():
        return f"{int(partes[0]):02d}:{int(partes[1][:2]):02d}"
    return str(v).strip()


def _ler_folhas_ponto(arquivo) -> pd.DataFrame | None:
    """Lê as abas no formato folha de ponto (modelo novo): uma linha por dia trabalhado, com as
    mesmas colunas do formato em tabela. None se o arquivo não tiver nenhuma aba nesse formato."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(arquivo, data_only=True)
    except Exception:
        return None
    linhas, achou = [], False
    for ws in wb.worksheets:
        cab = next((r for r in range(1, 16)
                    if str(ws.cell(r, 1).value or "").strip().upper() == "DIA"), None)
        if cab is None:
            continue
        achou = True
        # "Nome:", "Mês:", "Ano:" → valor na próxima célula preenchida à direita
        campos = {}
        for r in range(1, cab):
            vals = [ws.cell(r, c).value for c in range(1, 9)]
            for i, v in enumerate(vals):
                if isinstance(v, str) and v.strip().endswith(":"):
                    campos[v.strip()[:-1].strip().upper()] = next(
                        (x for x in vals[i + 1:] if x not in (None, "")), "")
        nome = str(campos.get("NOME", "") or "").strip()
        mes_raw = campos.get("MÊS", campos.get("MES", ""))
        ano_raw = campos.get("ANO", "")
        mes_txt = str(mes_raw or "").strip().upper().replace("MARCO", "MARÇO")
        mes = (MESES.index(mes_txt) + 1 if mes_txt in MESES
               else int(float(mes_txt)) if mes_txt.replace(".", "", 1).isdigit() else None)
        try:
            ano = int(float(ano_raw))
            ano = ano + 2000 if ano < 100 else ano
        except (TypeError, ValueError):
            ano = None

        for r in range(cab + 1, cab + 32):
            dia = ws.cell(r, 1).value
            if not isinstance(dia, (int, float)):
                continue
            ent, i1, i2, sai = (ws.cell(r, c).value for c in range(2, 6))
            if all(v in (None, "") for v in (ent, i1, i2, sai)):
                continue
            if any("FOLGA" in str(v or "").upper() for v in (ent, i1, i2, sai)):
                continue
            try:
                data_txt = date(ano, mes, int(dia)).strftime("%d/%m/%Y")
            except (TypeError, ValueError):
                data_txt = f"dia {int(dia)} / mês {mes_raw or '?'} / ano {ano_raw or '?'} (aba {ws.title})"
            saida = _hora_txt(sai)
            sem_intervalo = i1 in (None, "") and i2 in (None, "")
            linhas.append({
                "nome": nome, "data": data_txt, "entrada": _hora_txt(ent), "saida": saida,
                # sem intervalo anotado: ida = volta (intervalo zero; a regra legal é aplicada no cálculo)
                "almoco_ida": saida if sem_intervalo else _hora_txt(i1),
                "almoco_retorno": saida if sem_intervalo else _hora_txt(i2),
                "observacao": str(ws.cell(r, 6).value or "").strip(),  # SERVIÇO REALIZADO
            })
    if not achou:
        return None
    return pd.DataFrame(linhas, columns=COLUNAS_MODELO + ["observacao"], dtype=str).fillna("")


# ── Parsing e validação ───────────────────────────────────────────────────────

def _parse_data(val: str) -> date | None:
    """Tenta parsear data em múltiplos formatos."""
    val = str(val).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(val, fmt).date()
        except ValueError:
            pass
    return None


def _parse_hora(val: str) -> dt_time | None:
    """Tenta parsear hora HH:MM."""
    val = str(val).strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(val, fmt).time()
        except ValueError:
            pass
    return None


def _validar_linha(row: pd.Series, idx: int, nomes_validos: set) -> list[str]:
    erros = []
    if not str(row.get("nome", "")).strip():
        erros.append("Nome vazio")
    elif str(row["nome"]).strip().upper() not in {n.upper() for n in nomes_validos}:
        erros.append(f"Funcionário não encontrado: '{row['nome']}'")
    if _parse_data(str(row.get("data", ""))) is None:
        erros.append(f"Data inválida: '{row.get('data','')}'")
    if _parse_hora(str(row.get("entrada", ""))) is None:
        erros.append(f"Entrada inválida: '{row.get('entrada','')}'")
    if _parse_hora(str(row.get("saida", ""))) is None:
        erros.append(f"Saída inválida: '{row.get('saida','')}'")
    return erros


# ── Interface Streamlit ───────────────────────────────────────────────────────

_PDF_MAX_PAGINAS = 31  # uma folha por dia do mês no máximo
_PDF_DPI = 200


def _ultimos_meses(hoje: date, quantidade: int = 13) -> list[tuple[int, int]]:
    """(mês, ano) do mês atual para trás — opções do 'Mês da folha'."""
    mes, ano, saida = hoje.month, hoje.year, []
    for _ in range(quantidade):
        saida.append((mes, ano))
        mes, ano = (mes - 1, ano) if mes > 1 else (12, ano - 1)
    return saida


def _paginas_pdf(dados: bytes) -> list[bytes]:
    """Cada página do PDF vira um PNG (200 dpi) para o mesmo OCR das fotos."""
    import io
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(dados)
    try:
        paginas = []
        for i in range(min(len(pdf), _PDF_MAX_PAGINAS)):
            buf = io.BytesIO()
            pdf[i].render(scale=_PDF_DPI / 72).to_pil().save(buf, format="PNG")
            paginas.append(buf.getvalue())
        return paginas
    finally:
        pdf.close()


def _secao_ocr_foto() -> None:
    """Seção de importação de ponto por FOTO ou PDF da folha de papel (OCR).

    Liga a UI ao motor real em ``utils/ocr_ponto_melhorado.py``. O motor lê os
    horários da imagem, salva os registros do funcionário e retorna um resumo.
    PDF: cada página é convertida em imagem e lida como uma foto.
    """
    st.subheader("📷 Importação por Foto ou PDF (OCR)")
    st.caption(
        "Envie fotos e/ou PDF da folha de ponto de papel (pode misturar). O sistema lê os "
        "horários automaticamente e cria os registros do funcionário selecionado. "
        "No PDF, cada página é lida como uma folha."
    )

    try:
        from utils.cache import listar_nomes_funcionarios_ativos
    except ImportError:
        from cache import listar_nomes_funcionarios_ativos

    nomes = list(listar_nomes_funcionarios_ativos())
    if not nomes:
        st.info("Cadastre funcionários ativos para usar o OCR por foto.")
        return

    funcionario = st.selectbox("Funcionário da folha", nomes, key="ocr_foto_func")
    mes, ano = st.selectbox("Mês da folha", _ultimos_meses(date.today()),
                            format_func=lambda c: f"{c[0]:02d}/{c[1]}", key="ocr_foto_mes")
    fotos = st.file_uploader(
        "📎 Foto(s) e/ou PDF da folha de ponto",
        type=["png", "jpg", "jpeg", "webp", "bmp", "pdf"],
        accept_multiple_files=True,
        key="ocr_foto_files",
    )
    if not fotos:
        return

    if not st.button("🔎 Ler e importar", type="primary",
                     width="stretch", key="ocr_foto_btn"):
        return

    try:
        from utils.ocr_ponto_melhorado import processar_folha_ponto
    except ImportError:
        from ocr_ponto_melhorado import processar_folha_ponto

    import os
    import tempfile

    # (rótulo, bytes, extensão): o PDF entra como uma folha por página
    folhas = []
    for foto in fotos:
        sufixo = os.path.splitext(foto.name)[1].lower() or ".png"
        if sufixo != ".pdf":
            folhas.append((foto.name, foto.getbuffer(), sufixo))
            continue
        try:
            paginas = _paginas_pdf(bytes(foto.getbuffer()))
        except Exception as e:
            st.warning(f"⚠️ {foto.name}: não foi possível abrir o PDF ({e}).")
            continue
        if not paginas:
            st.warning(f"⚠️ {foto.name}: PDF sem páginas.")
        for n, png in enumerate(paginas, 1):
            rotulo = f"{foto.name} (pág. {n})" if len(paginas) > 1 else foto.name
            folhas.append((rotulo, png, ".png"))

    total_salvos = total_extraidos = total_dup = 0
    for nome_folha, dados, sufixo in folhas:
        with st.spinner(f"Lendo {nome_folha}…"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=sufixo) as tmp:
                tmp.write(dados)
                tmp_path = tmp.name
            try:
                res = processar_folha_ponto(image_path=tmp_path,
                                            nome_funcionario=funcionario, mes=mes, ano=ano)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        if res.get("sucesso"):
            st.success(f"✅ {nome_folha}: {res.get('registros_salvos', 0)} salvo(s), "
                       f"{res.get('registros_duplicados', 0)} duplicado(s).")
        else:
            msg = res.get("mensagem", "falha na leitura")
            if "easyocr" in msg.lower() or "torch" in msg.lower():
                msg = ("motor de OCR indisponível — dependência `easyocr` não "
                       "instalada neste ambiente.")
            st.warning(f"⚠️ {nome_folha}: {msg}")

        total_salvos += res.get("registros_salvos", 0)
        total_extraidos += res.get("registros_extraidos", 0)
        total_dup += res.get("registros_duplicados", 0)

    if total_salvos:
        try:
            from utils.cache import invalidar
            invalidar()
        except Exception:
            pass

    st.info(f"📊 Total: {total_extraidos} horário(s) lido(s), "
            f"{total_salvos} salvo(s), {total_dup} duplicado(s).")


def _secao_importacao_massa() -> None:
    """Seção completa de importação em massa de ponto por planilha."""
    st.subheader("📊 Importação em Massa por Planilha")
    st.caption(
        "Baixe o modelo (folha de ponto igual à de papel, uma aba por funcionário), preencha e envie. "
        "Também aceita a planilha em tabela antiga (uma linha por funcionário por dia) ou CSV."
    )

    # Download do modelo
    col_info, col_down = st.columns([3, 1])
    with col_down:
        st.download_button(
            "⬇️ Baixar modelo",
            data=_gerar_planilha_modelo(),
            file_name="modelo_importacao_ponto.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
        try:
            st.download_button(
                "🖨️ Modelo em PDF",
                data=_gerar_modelo_pdf(),
                file_name="modelo_folha_ponto.pdf",
                mime="application/pdf",
                width="stretch",
                help="A mesma folha para imprimir e preencher à mão",
            )
        except Exception as e:
            logger.warning("modelo PDF da folha de ponto: %s", e)
    with col_info:
        with st.expander("📋 Formato da planilha"):
            st.markdown("""
**Modelo (folha de ponto):** preencha Nome, Mês e Ano nas células amarelas e os horários de cada dia
(ENTRADA, INTERVALO SAÍDA/VOLTA, SAÍDA). Escreva **FOLGA** nos dias de folga. Uma aba por funcionário —
as instruções estão na aba *Como preencher* do modelo.

**Ou planilha em tabela**, uma linha por funcionário por dia:

| Coluna | Obrigatório | Formato | Exemplo |
|---|---|---|---|
| `nome` | ✅ | Nome exato do funcionário | LUIZ MIRANDA FELIPE JUNIOR |
| `data` | ✅ | DD/MM/AAAA | 15/05/2026 |
| `entrada` | ✅ | HH:MM | 07:30 |
| `saida` | ✅ | HH:MM | 17:30 |
| `almoco_ida` | ⬜ | HH:MM | 12:00 |
| `almoco_retorno` | ⬜ | HH:MM | 13:00 |
""")

    st.divider()

    # Upload
    arquivo = st.file_uploader(
        "📎 Selecione a planilha",
        type=["xlsx", "xls", "csv"],
        key="reg_imp_arquivo",
    )

    if not arquivo:
        return

    # Ler arquivo: primeiro tenta o formato folha de ponto; senão, tabela
    df_folhas = None if arquivo.name.lower().endswith(".csv") else _ler_folhas_ponto(arquivo)
    try:
        if df_folhas is not None:
            df_raw = df_folhas
        elif arquivo.name.endswith(".csv"):
            df_raw = pd.read_csv(arquivo, dtype=str)
        else:
            arquivo.seek(0)
            df_raw = pd.read_excel(arquivo, dtype=str)
        df_raw.columns = [str(c).strip().lower().replace(" ", "_") for c in df_raw.columns]
    except Exception as e:
        st.error(f"❌ Não foi possível ler o arquivo: {e}")
        return

    # Verificar colunas obrigatórias
    obrigatorias = set(COLUNAS_MODELO) - COLUNAS_OPCIONALES
    faltam = obrigatorias - set(df_raw.columns)
    if faltam:
        st.error(f"❌ Colunas obrigatórias faltando: **{', '.join(sorted(faltam))}**")
        st.info(f"Colunas encontradas: {list(df_raw.columns)}")
        return

    # Preencher opcionais com padrão
    if "almoco_ida" not in df_raw.columns:
        df_raw["almoco_ida"] = "12:00"
    if "almoco_retorno" not in df_raw.columns:
        df_raw["almoco_retorno"] = "13:00"

    df_raw = df_raw.fillna("")
    if df_folhas is None:
        df_raw = df_raw[df_raw["nome"].str.strip() != ""]  # Remove linhas vazias
        st.info(f"📋 **{len(df_raw)} linha(s)** carregada(s) do arquivo.")
    else:  # na folha, nome em branco com dias preenchidos vira erro ("Nome vazio")
        st.info(f"📋 Folha de ponto: **{len(df_raw)} dia(s) trabalhado(s)** de "
                f"**{df_raw['nome'].nunique()} funcionário(s)** (folgas e dias em branco ignorados).")

    # Buscar funcionários válidos
    try:
        from utils.db import get_connection
    except ImportError:
        from db import get_connection

    try:
        with get_connection() as conn:
            nomes_validos = {r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo'"
            ).fetchall()}
    except Exception:
        nomes_validos = set()

    # Validar todas as linhas
    erros_por_linha: dict[int, list[str]] = {}
    for i, row in df_raw.iterrows():
        erros = _validar_linha(row, i, nomes_validos)
        if erros:
            erros_por_linha[i] = erros

    # Preview com destaque de erros
    df_preview = df_raw[[c for c in COLUNAS_MODELO + ["observacao"] if c in df_raw.columns]].copy()
    df_preview["Erros"] = df_preview.index.map(
        lambda i: "; ".join(erros_por_linha.get(i, [])) or "✅ OK"
    )
    n_ok  = len(df_raw) - len(erros_por_linha)
    n_err = len(erros_por_linha)

    col_ok, col_err = st.columns(2)
    col_ok.metric("✅ Linhas válidas",  n_ok)
    col_err.metric("❌ Linhas com erro", n_err,
                   delta=None if n_err == 0 else f"{n_err} serão ignoradas",
                   delta_color="inverse")

    if n_err:
        with st.expander(f"⚠️ {n_err} linha(s) com erro — clique para ver", expanded=True):
            df_erros = df_preview[df_preview["Erros"] != "✅ OK"]
            st.dataframe(df_erros, width="stretch", hide_index=False)

    st.dataframe(
        df_preview[df_preview["Erros"] == "✅ OK"],
        width="stretch",
        hide_index=False,
    )

    if n_ok == 0:
        st.error("❌ Nenhuma linha válida para importar.")
        return

    st.divider()

    if st.button(
        f"💾 Importar {n_ok} registro(s) válido(s)",
        key="reg_imp_confirmar",
        type="primary",
        width="stretch",
    ):
        try:
            from db_registros import inserir_registro
        except ImportError:
            try:
                from utils.db_registros import inserir_registro
            except ImportError:
                st.error("❌ Módulo db_registros não encontrado.")
                return

        try:
            from calculos import calcular_detalhes_kitagawa
        except ImportError:
            try:
                from utils.calculos import calcular_detalhes_kitagawa
            except ImportError:
                calcular_detalhes_kitagawa = None

        inseridos = ignorados = erros_ins = 0
        msgs_erro: list[str] = []

        progress = st.progress(0, text="Importando...")

        with get_connection() as conn:
            linhas_validas = [(i, row) for i, row in df_raw.iterrows()
                              if i not in erros_por_linha]
            total = len(linhas_validas)

            for pos, (i, row) in enumerate(linhas_validas):
                nome    = str(row["nome"]).strip()
                d_obj   = _parse_data(str(row["data"]))
                ent     = _parse_hora(str(row["entrada"]))
                sai     = _parse_hora(str(row["saida"]))
                alm_ida = _parse_hora(str(row.get("almoco_ida", "12:00"))) or dt_time(12, 0)
                alm_ret = _parse_hora(str(row.get("almoco_retorno", "13:00"))) or dt_time(13, 0)

                if not all([d_obj, ent, sai]):
                    erros_ins += 1
                    continue

                # Calcular horas se possível
                if calcular_detalhes_kitagawa:
                    try:
                        res = calcular_detalhes_kitagawa(
                            data=d_obj, h_ent=ent, h_sai=sai,
                            h_alm_sai=alm_ida, h_alm_ret=alm_ret,
                            data_inicio_escala=None,
                        )
                    except Exception:
                        res = {"h_normal": 0, "h_extra_50": 0, "h_extra_100": 0,
                               "adicional_noturno": 0, "total_liquido": 0}
                else:
                    from datetime import timedelta
                    from datetime import datetime as _dt
                    dt_ent = _dt.combine(d_obj, ent)
                    dt_sai = _dt.combine(d_obj, sai)
                    dt_ai  = _dt.combine(d_obj, alm_ida)
                    dt_ar  = _dt.combine(d_obj, alm_ret)
                    total_h = max(0.0, ((dt_sai - dt_ent).total_seconds() -
                                        (dt_ar - dt_ai).total_seconds()) / 3600)
                    res = {"h_normal": total_h, "h_extra_50": 0, "h_extra_100": 0,
                           "adicional_noturno": 0, "total_liquido": total_h}

                dados = {
                    "nome":            nome,
                    "data":            d_obj.isoformat(),
                    "entrada":         ent.strftime("%H:%M"),
                    "saida":           sai.strftime("%H:%M"),
                    "almoco_ida":      alm_ida.strftime("%H:%M"),
                    "almoco_retorno":  alm_ret.strftime("%H:%M"),
                    "intervalo":       0,
                    "normal":          res["h_normal"],
                    "extra_50":        res["h_extra_50"],
                    "extra_100":       res["h_extra_100"],
                    "adicional_noturno": res.get("adicional_noturno", 0),
                    "total_horas":     res["total_liquido"],
                }
                if str(row.get("observacao", "")).strip():  # SERVIÇO REALIZADO da folha
                    dados["observacao"] = str(row["observacao"]).strip()

                try:
                    ok = inserir_registro(conn, dados)
                    if ok:
                        inseridos += 1
                    else:
                        ignorados += 1  # duplicata
                except Exception as e_ins:
                    erros_ins += 1
                    msgs_erro.append(f"L{i+1} {nome} {d_obj}: {e_ins}")

                progress.progress((pos + 1) / total,
                                  text=f"Importando {pos+1}/{total}...")

        progress.empty()

        # Invalidar cache
        try:
            from utils.cache import invalidar as _inv
            _inv("registros")
        except Exception:
            pass

        # Resultado
        if inseridos:
            st.success(f"✅ **{inseridos}** registro(s) importado(s) com sucesso!")
        if ignorados:
            st.warning(f"⚠️ **{ignorados}** linha(s) ignorada(s) — registro já existia para aquela data.")
        if erros_ins:
            st.error(f"❌ **{erros_ins}** erro(s) durante inserção.")
            with st.expander("Ver erros"):
                for m in msgs_erro[:20]:
                    st.code(m)
