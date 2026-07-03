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

def _gerar_planilha_modelo() -> bytes:
    """Retorna bytes de uma planilha .xlsx com 3 linhas de exemplo."""
    dados = {
        "nome":           ["LUIZ MIRANDA FELIPE JUNIOR", "LUIZ MIRANDA FELIPE JUNIOR", "LUIS CARLOS RODRIGUES TEIXEIRA DIAS"],
        "data":           ["01/05/2026", "02/05/2026", "01/05/2026"],
        "entrada":        ["07:30", "07:30", "07:00"],
        "saida":          ["17:30", "17:30", "17:00"],
        "almoco_ida":     ["12:00", "12:00", "12:00"],
        "almoco_retorno": ["13:00", "13:00", "13:00"],
    }
    df = pd.DataFrame(dados)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Ponto")
        ws = writer.sheets["Ponto"]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 35
    return buf.getvalue()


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

def _secao_ocr_foto() -> None:
    """Seção de importação de ponto por FOTO da folha de papel (OCR).

    Liga a UI ao motor real em ``utils/ocr_ponto_melhorado.py``. O motor lê os
    horários da imagem, salva os registros do funcionário e retorna um resumo.
    """
    st.subheader("📷 Importação por Foto (OCR)")
    st.caption(
        "Envie a foto de uma folha de ponto de papel. O sistema lê os horários "
        "automaticamente e cria os registros do funcionário selecionado."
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
    fotos = st.file_uploader(
        "📎 Foto(s) da folha de ponto",
        type=["png", "jpg", "jpeg", "webp", "bmp"],
        accept_multiple_files=True,
        key="ocr_foto_files",
    )
    if not fotos:
        return

    if not st.button("🔎 Ler foto(s) e importar", type="primary",
                     use_container_width=True, key="ocr_foto_btn"):
        return

    try:
        from utils.ocr_ponto_melhorado import processar_folha_ponto
    except ImportError:
        from ocr_ponto_melhorado import processar_folha_ponto

    import os
    import tempfile

    total_salvos = total_extraidos = total_dup = 0
    for foto in fotos:
        with st.spinner(f"Lendo {foto.name}…"):
            sufixo = os.path.splitext(foto.name)[1] or ".png"
            with tempfile.NamedTemporaryFile(delete=False, suffix=sufixo) as tmp:
                tmp.write(foto.getbuffer())
                tmp_path = tmp.name
            try:
                res = processar_folha_ponto(image_path=tmp_path,
                                            nome_funcionario=funcionario)
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        if res.get("sucesso"):
            st.success(f"✅ {foto.name}: {res.get('registros_salvos', 0)} salvo(s), "
                       f"{res.get('registros_duplicados', 0)} duplicado(s).")
        else:
            msg = res.get("mensagem", "falha na leitura")
            if "easyocr" in msg.lower() or "torch" in msg.lower():
                msg = ("motor de OCR indisponível — dependência `easyocr` não "
                       "instalada neste ambiente.")
            st.warning(f"⚠️ {foto.name}: {msg}")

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
        "Faça upload de uma planilha Excel ou CSV com os registros de ponto. "
        "Cada linha = 1 registro de 1 funcionário em 1 dia."
    )

    # Download do modelo
    col_info, col_down = st.columns([3, 1])
    with col_down:
        st.download_button(
            "⬇️ Baixar modelo",
            data=_gerar_planilha_modelo(),
            file_name="modelo_importacao_ponto.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    with col_info:
        with st.expander("📋 Formato da planilha"):
            st.markdown("""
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

    # Ler arquivo
    try:
        if arquivo.name.endswith(".csv"):
            df_raw = pd.read_csv(arquivo, dtype=str)
        else:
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
    df_raw = df_raw[df_raw["nome"].str.strip() != ""]  # Remove linhas vazias

    st.info(f"📋 **{len(df_raw)} linha(s)** carregada(s) do arquivo.")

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
    df_preview = df_raw[["nome", "data", "entrada", "saida", "almoco_ida", "almoco_retorno"]].copy()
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
            st.dataframe(df_erros, use_container_width=True, hide_index=False)

    st.dataframe(
        df_preview[df_preview["Erros"] == "✅ OK"],
        use_container_width=True,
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
        use_container_width=True,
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
