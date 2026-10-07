# -*- coding: utf-8 -*-
"""
Seções de exportação/edição do Mapa de Escalas (extraídas de abas/escala.py):
  • secao_exportar_mural   — Mural da Equipe (Excel, PDF, calendários, PNG, IA)
  • secao_editar_via_excel — baixar modelo e reimportar a escala por planilha
"""
import streamlit as st
import calendar
from datetime import date
import pandas as pd
import io
import zipfile

try:
    from utils.download_utils import download_button as _st_download_button
except ImportError:
    from download_utils import download_button as _st_download_button
try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection
try:
    from utils.escala_mural import _gerar_escala_mural_png
except ImportError:
    from escala_mural import _gerar_escala_mural_png
try:
    from utils.escala_ia import _sugerir_escala_ia
except ImportError:
    from escala_ia import _sugerir_escala_ia
try:
    from fpdf import FPDF
except ImportError:
    FPDF = None


def secao_exportar_mural(df_funcs, df_escalas, df_mapa, escala_por_func,
                         feriados_br, ano_f: int, mes_f: int) -> None:
    """Mural da Equipe — exportar a escala do mês (layout alinhado)."""
    st.markdown("---")
    st.write("### 🖼️ Mural da Equipe")
    st.caption("Selecione o formato desejado para exportar a escala do mês:")

    col_ex, col_pdf, col_ind = st.columns(3)

    # ─── Coluna 1: Mural Excel ───
    with col_ex:
        with st.container(border=True):
            st.markdown("##### 📗 Mural Excel")
            st.caption("Baixe o mural completo em planilha.")
            st.write("")
            _chave_mural_xl = f"_mural_xl_{ano_f}_{mes_f}"
            if st.button("📅 Gerar Mural (Excel)", use_container_width=True, key="btn_mural_excel"):
                output_ex = io.BytesIO()
                # ✅ FIX BUG 2: engine corrigido de "xlsxwriter" para "openpyxl"
                with pd.ExcelWriter(output_ex, engine="openpyxl") as writer:
                    df_mapa.to_excel(writer, sheet_name="Mural", index=False)
                st.session_state[_chave_mural_xl] = output_ex.getvalue()
            if _chave_mural_xl in st.session_state:
                _st_download_button(
                    "⬇️ Baixar Excel",
                    st.session_state[_chave_mural_xl],
                    f"Mural_{ano_f}_{mes_f:02d}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
                    key="dl_mural_excel",
                )

    # ─── Coluna 2: Mural PDF ───
    with col_pdf:
        with st.container(border=True):
            st.markdown("##### 📕 Mural PDF")
            exibicao_pdf = st.selectbox(
                "Exibir dias de trabalho como:",
                ["Apenas Inicial (T)", "Texto Completo (Trabalho)", "Espaço em Branco"],
                key="opcoes_pdf_trabalho",
            )
            if FPDF and st.button("📕 Gerar Mural (PDF)", use_container_width=True, key="btn_mural_pdf"):
                try:
                    pdf = FPDF(orientation="L", unit="mm", format="A4")
                    pdf.add_page()
                    pdf.set_font("Helvetica", "B", 14)
                    pdf.cell(0, 10, f"MURAL DE ESCALA - {mes_f}/{ano_f}",
                             align="C", new_x="LMARGIN", new_y="NEXT")
                    pdf.ln(5)
                    pdf.set_font("Helvetica", "B", 7)
                    pdf.cell(35, 7, "Funcionario", border=1, align="C",
                             new_x="RIGHT", new_y="TOP")

                    dias_cols = [c for c in df_mapa.columns if c.isdigit()]
                    larg_dia = (pdf.w - 55) / (len(dias_cols) + 1.5)

                    for d in dias_cols:
                        dv = date(ano_f, mes_f, int(d))
                        if dv in feriados_br:
                            pdf.set_fill_color(255, 204, 204)
                        elif dv.weekday() == 6:
                            pdf.set_fill_color(240, 240, 240)
                        else:
                            pdf.set_fill_color(255, 255, 255)
                        pdf.cell(larg_dia, 7, d, border=1, align="C", fill=True,
                                 new_x="RIGHT", new_y="TOP")
                    pdf.cell(larg_dia * 1.5, 7, "Total", border=1, align="C",
                             new_x="LMARGIN", new_y="NEXT")

                    pdf.set_font("Helvetica", "", 6)
                    for _, row in df_mapa.iterrows():
                        pdf.cell(35, 6, str(row["Funcionário"])[:20], border=1,
                                 new_x="RIGHT", new_y="TOP")
                        for d in dias_cols:
                            dv = date(ano_f, mes_f, int(d))
                            status_celula = str(row[d])
                            if "Folga" in status_celula or status_celula == "F":
                                char = "F"
                                pdf.set_fill_color(135, 206, 235)
                            else:
                                if exibicao_pdf == "Apenas Inicial (T)":
                                    char = "T"
                                elif exibicao_pdf == "Texto Completo (Trabalho)":
                                    char = "Trab."
                                else:
                                    char = ""
                                if dv in feriados_br:
                                    pdf.set_fill_color(255, 220, 220)
                                elif dv.weekday() == 6:
                                    pdf.set_fill_color(245, 245, 245)
                                else:
                                    pdf.set_fill_color(255, 255, 255)
                            pdf.cell(larg_dia, 6, char, 1, 0, "C", True)
                        pdf.set_fill_color(255, 255, 255)
                        pdf.cell(larg_dia * 1.5, 6, str(row["Total Folgas"]),
                                 border=1, align="C", new_x="LMARGIN", new_y="NEXT")

                    pdf.ln(5)
                    pdf.set_font("Helvetica", "B", 7)
                    _txt = "Vazio" if exibicao_pdf == "Espaço em Branco" else exibicao_pdf
                    pdf.cell(0, 5,
                             f"LEGENDA: F = Folga  |  {_txt} = Trabalho  |  Vermelho = Feriado",
                             border=0, new_x="LMARGIN", new_y="NEXT")

                    pdf_bytes = bytes(pdf.output())
                    _st_download_button(
                        "⬇️ Baixar PDF",
                        pdf_bytes,
                        f"Mural_{ano_f}_{mes_f:02d}.pdf",
                        "application/pdf", use_container_width=True,
                        key="dl_mural_pdf",
                    )
                except Exception as e:
                    st.error(f"Erro ao gerar PDF: {e}")

    # ─── Coluna 3: Calendários Individuais ───
    with col_ind:
        with st.container(border=True):
            st.markdown("##### 📆 Calendários Individuais")
            st.caption("PDF de calendário para cada funcionário, compactados em ZIP.")

            opcao_ind = st.selectbox(
                "Gerar para:",
                ["Todos os Funcionários"] + df_funcs["nome"].tolist(),
                key="sel_pdf_individual",
            )

            btn_label = (
                "📥 Gerar ZIP (todos)"
                if opcao_ind == "Todos os Funcionários"
                else f"📥 Gerar PDF de {opcao_ind.split()[0]}"
            )

            if FPDF and st.button(btn_label, use_container_width=True,
                                  type="primary", key="btn_pdf_individual"):
                from utils.escala_pdf import _gerar_pdf_individual
                if opcao_ind == "Todos os Funcionários":
                    try:
                        zip_buffer = io.BytesIO()
                        total_func = len(escala_por_func)
                        progresso = st.progress(0, text="Gerando PDFs individuais…")

                        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                            for idx, (nome_func, esc_func) in enumerate(escala_por_func.items()):
                                progresso.progress(
                                    (idx + 1) / total_func,
                                    text=f"Gerando: {nome_func} ({idx+1}/{total_func})",
                                )
                                pdf_bytes = _gerar_pdf_individual(
                                    nome_func, esc_func, ano_f, mes_f, feriados_br
                                )
                                nome_arq = (
                                    f"{nome_func.replace(' ', '_')}_{ano_f}_{mes_f:02d}.pdf"
                                )
                                zf.writestr(nome_arq, pdf_bytes)

                        progresso.empty()
                        zip_buffer.seek(0)
                        st.success(f"✅ {total_func} PDFs gerados!")
                        _st_download_button(
                            f"⬇️ Baixar ZIP ({total_func} PDFs)",
                            zip_buffer.getvalue(),
                            f"Escalas_Individuais_{ano_f}_{mes_f:02d}.zip",
                            mime="application/zip", use_container_width=True,
                            key="dl_zip_pdfs",
                        )
                    except Exception as e:
                        st.error(f"❌ Erro ao gerar ZIPs: {e}")
                        import traceback
                        st.code(traceback.format_exc())
                else:
                    try:
                        esc_func = escala_por_func.get(opcao_ind, {})
                        pdf_bytes = _gerar_pdf_individual(
                            opcao_ind, esc_func, ano_f, mes_f, feriados_br
                        )
                        nome_arq = f"{opcao_ind.replace(' ', '_')}_{ano_f}_{mes_f:02d}.pdf"
                        st.success(f"✅ PDF de {opcao_ind} gerado!")
                        _st_download_button(
                            f"⬇️ Baixar PDF",
                            pdf_bytes,
                            nome_arq,
                            mime="application/pdf", use_container_width=True,
                            key="dl_pdf_individual_unico",
                        )
                    except Exception as e:
                        st.error(f"❌ Erro ao gerar PDF: {e}")

    # ─── FEATURE 9: PDF Consolidado Imprimível (tabela todos × dias) ───
    st.markdown("---")
    with st.expander("🖨️ PDF Consolidado para Imprimir (Quadro Geral da Equipe)", expanded=False):
        st.caption(
            "Gera uma folha A4 paisagem com a escala de **todos os funcionários × todos os dias** "
            "do mês — ideal para colar na parede ou enviar ao gestor."
        )
        if FPDF and st.button("🖨️ Gerar PDF Consolidado", type="primary", use_container_width=True, key="btn_pdf_consolidado"):
            try:
                from utils.escala_pdf import _gerar_pdf_consolidado_escala
                pdf_cons = _gerar_pdf_consolidado_escala(
                    df_mapa, escala_por_func, ano_f, mes_f, feriados_br
                )
                st.success("✅ PDF consolidado gerado!")
                _st_download_button(
                    "⬇️ Baixar PDF Consolidado",
                    pdf_cons,
                    f"Escala_Consolidada_{ano_f}_{mes_f:02d}.pdf",
                    mime="application/pdf", use_container_width=True,
                    key="dl_pdf_consolidado",
                )
            except Exception as e:
                st.error(f"❌ Erro: {e}")

    # ─── NOVA FEATURE: PNG para Mural ───────────────────────────────────
    st.markdown("---")
    with st.expander("🖼️ Exportar Escala como Imagem (PNG para Mural)", expanded=False):
        st.caption(
            "Gera uma imagem PNG colorida da escala do mês — "
            "ideal para **imprimir e afixar no mural** ou enviar pelo WhatsApp."
        )
        col_png1, col_png2 = st.columns([3, 1])
        with col_png2:
            png_dpi = st.selectbox("Resolução", ["150 dpi (padrão)", "200 dpi (alta)", "300 dpi (impressão)"],
                                   key="escala_png_dpi")
            dpi_val = int(png_dpi.split()[0])
        with col_png1:
            st.info("A imagem inclui todos os funcionários ativos, com legenda de cores por status.")

        _chave_mural_png = f"_mural_png_{ano_f}_{mes_f}"
        if st.button("🖼️ Gerar PNG do Mural", type="primary", use_container_width=True, key="btn_mural_png"):
            try:
                feriados_set: set = set()
                for d in [date(ano_f, mes_f, dia) for dia in range(1, calendar.monthrange(ano_f, mes_f)[1]+1)]:
                    if d in feriados_br:
                        feriados_set.add(d.strftime("%Y-%m-%d"))
                with st.spinner("Gerando imagem..."):
                    png_bytes = _gerar_escala_mural_png(
                        df_escalas, df_funcs, ano_f, mes_f, feriados_set
                    )
                try:
                    from utils.formatadores import MESES_DICT
                    _nm = MESES_DICT.get(mes_f, str(mes_f))
                except Exception:
                    _nm = str(mes_f)
                st.success("✅ Imagem gerada!")
                st.image(png_bytes, caption=f"Escala {_nm}/{ano_f}", use_container_width=True)
                st.session_state[_chave_mural_png] = png_bytes
            except Exception as e:
                st.error(f"❌ Erro ao gerar imagem: {e}")
        if _chave_mural_png in st.session_state:
            _st_download_button(
                "⬇️ Baixar PNG",
                data=st.session_state[_chave_mural_png],
                file_name=f"Escala_Mural_{ano_f}_{mes_f:02d}.png",
                mime="image/png", use_container_width=True,
                key="dl_mural_png",
            )

    # ─── NOVA FEATURE: Sugestão de Escala por IA ────────────────────────
    st.markdown("---")
    with st.expander("🤖 Sugestão Automática de Escala (IA)", expanded=False):
        st.caption(
            "A IA analisa os funcionários, escalas, férias e legislação trabalhista "
            "e sugere como organizar o mês de forma otimizada."
        )
        st.info(
            "💡 Requer `ANTHROPIC_API_KEY` configurada em `.streamlit/secrets.toml`. "
            "A sugestão é orientativa — o gestor decide a escala final.",
            icon="ℹ️",
        )
        if st.button("🤖 Gerar Sugestão de Escala com IA", type="primary", use_container_width=True, key="btn_ia_escala"):
            with st.spinner("Analisando equipe e gerando sugestão..."):
                sugestao = _sugerir_escala_ia(df_funcs, df_escalas, ano_f, mes_f)
            st.session_state["_ia_escala_sugestao"] = sugestao

        if "_ia_escala_sugestao" in st.session_state:
            st.markdown("---")
            st.markdown("### 💡 Sugestão da IA")
            st.markdown(st.session_state["_ia_escala_sugestao"])
            if st.button("🗑️ Limpar sugestão", key="btn_ia_limpar"):
                del st.session_state["_ia_escala_sugestao"]
                st.rerun()



def secao_editar_via_excel(df_mapa, ano_f: int, mes_f: int) -> None:
    """Editar a escala do mês via planilha Excel (modelo + importação)."""
    st.markdown("---")
    with st.expander("📝 Editar Escala via Planilha Excel", expanded=False):
        st.info(
            "**Como usar:**\n\n"
            "1. Clique em **Baixar Modelo Excel** para obter a planilha atual.  \n"
            "2. Edite os valores diretamente (use: `Trabalho`, `Folga`, `Atestado`, `Dispensa`, `Falta`, `FÉRIAS`).  \n"
            "3. Faça o upload do arquivo editado e clique em **Importar Alterações**."
        )

        col_dl_modelo, col_up = st.columns(2)

        with col_dl_modelo:
            st.markdown("**📥 Baixar modelo para edição:**")
            output_modelo = io.BytesIO()
            df_editavel = df_mapa.drop(columns=["Total Folgas", "funcao"], errors="ignore")
            try:
                # ✅ FIX BUG 2: engine alterado de "xlsxwriter" para "openpyxl"
                # xlsxwriter não está nos requirements e causava ModuleNotFoundError.
                # Formatação adaptada para a API do openpyxl.
                from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
                from openpyxl.utils import get_column_letter

                with pd.ExcelWriter(output_modelo, engine="openpyxl") as writer:
                    df_editavel.to_excel(writer, sheet_name="Escala", index=False)
                    wb = writer.book
                    ws = writer.sheets["Escala"]

                    _thin = Side(style="thin")
                    _border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)

                    def _fill(hex_color):
                        return PatternFill("solid", fgColor=hex_color.lstrip("#"))

                    # Formata cabeçalho
                    for col_num, col_name in enumerate(df_editavel.columns, start=1):
                        cell = ws.cell(row=1, column=col_num)
                        cell.fill = _fill("#2C3E50")
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                        cell.border = _border
                        col_letter = get_column_letter(col_num)
                        if str(col_name).isdigit():
                            ws.column_dimensions[col_letter].width = 9
                        elif col_name == "Funcionário":
                            ws.column_dimensions[col_letter].width = 24
                        else:
                            ws.column_dimensions[col_letter].width = 10

                    # Formata células de dados
                    for row_num, (_, row_data) in enumerate(df_editavel.iterrows(), start=2):
                        for col_num, col_name in enumerate(df_editavel.columns, start=1):
                            val = str(row_data[col_name])
                            cell = ws.cell(row=row_num, column=col_num, value=val)
                            cell.alignment = Alignment(horizontal="center")
                            cell.border = _border
                            if "Folga" in val or val == "F":
                                cell.fill = _fill("#87CEEB")
                            elif val in ["FÉRIAS", "FERIAS"]:
                                cell.fill = _fill("#DDA0DD")
                            elif val == "Atestado":
                                cell.fill = _fill("#f1c40f")
                            else:
                                cell.fill = _fill("#FFFFFF")

                _st_download_button(
                    "📥 Baixar Modelo Excel (editável)",
                    output_modelo.getvalue(),
                    f"Editar_Escala_{ano_f}_{mes_f:02d}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
                    key="dl_modelo_escala",
                )
            except Exception as e:
                st.error(f"Erro ao gerar modelo: {e}")

        with col_up:
            st.markdown("**📤 Upload da planilha editada:**")
            arquivo_escala = st.file_uploader(
                "Selecione o arquivo .xlsx editado",
                type=["xlsx"],
                key="up_escala_editada",
            )

            if arquivo_escala:
                if st.button("💾 Importar Alterações", use_container_width=True,
                             type="primary", key="btn_importar_escala"):
                    try:
                        df_import = pd.read_excel(arquivo_escala)
                        df_import.columns = [str(c).strip() for c in df_import.columns]

                        if "Funcionário" not in df_import.columns:
                            st.error("❌ Coluna 'Funcionário' não encontrada na planilha.")
                        else:
                            salvos = 0
                            erros = 0
                            with get_connection() as conn:
                                cursor = conn.cursor()
                                for _, row_imp in df_import.iterrows():
                                    nome_imp = str(row_imp.get("Funcionário", "")).strip()
                                    if not nome_imp or nome_imp.upper() == "NAN":
                                        continue
                                    for col_imp in df_import.columns:
                                        if not str(col_imp).isdigit():
                                            continue
                                        try:
                                            dia_int = int(col_imp)
                                            data_imp = date(ano_f, mes_f, dia_int)
                                            data_str_imp = data_imp.strftime("%Y-%m-%d")
                                            status_imp = str(row_imp[col_imp]).strip()
                                            if status_imp in ["nan", "", "None"]:
                                                continue
                                            cursor.execute("""
                                                    INSERT INTO escala (nome, data, status)
                                                    VALUES (?, ?, ?)
                                                    ON CONFLICT(nome, data) DO UPDATE SET status = excluded.status
                                                """, (nome_imp, data_str_imp, status_imp))
                                            salvos += 1
                                        except Exception:
                                            erros += 1
                                # ✅ FIX: conn.commit() removido — get_connection() já faz commit.

                            if salvos > 0:
                                # ✅ FIX: era invalidar("funcionarios") mas a tabela
                                # modificada é 'escala' — cache correto a invalidar.                                    invalidar("escala")
                                st.success(f"✅ {salvos} células importadas com sucesso!")
                            if erros > 0:
                                st.warning(f"⚠️ {erros} células ignoradas por erro.")
                            st.rerun()

                    except Exception as e:
                        st.error(f"❌ Erro ao importar: {e}")

