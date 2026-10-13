# =================================================================
# PAGES/PG_IMPORTACAO.PY
# =================================================================
import streamlit as st
from .. import db
from ..etl_web import ProcessorETL
from ..theme_web import get_theme, cabecalho


def render():
    t = get_theme()

    cabecalho("Importar / Backup", "Planilhas Excel (.xlsx / .xls) e cópia do banco", icon="upload_file")

    if st.session_state.get("usuario", {}).get("perfil") == "admin":
        aba_imp, aba_corr, aba_bk = st.tabs([":material/upload_file: Importar",
                                             ":material/event_repeat: Corrigir datas antigas",
                                             ":material/cloud_download: Backup"])
        with aba_corr:
            _corrigir_datas()
        with aba_bk:
            from .pg_backup import _aba_backup
            _aba_backup(t)
    else:
        aba_imp = st.container()
    with aba_imp:
        _importar()


def _corrigir_datas():
    st.markdown(
        "Até a versão 12.1, a importação **trocava o dia e o mês** de algumas datas "
        "(quando o dia era até 12): **01/06/2025 era gravado como 06/01/2025**. "
        "Isso bagunça a ordem por data e os relatórios por mês.")
    st.markdown(
        "**Como corrigir:** envie aqui **as mesmas planilhas** que já foram importadas. "
        "O sistema confere linha a linha e corrige só os lançamentos que ficaram com a "
        "data trocada. Nada é importado de novo, nada é apagado, e pode enviar a mesma "
        "planilha mais de uma vez sem problema.")
    arquivos = st.file_uploader("Planilhas já importadas", type=["xlsx", "xls"],
                                accept_multiple_files=True, key="corr_arquivos")
    if not arquivos:
        return
    if not st.button("Corrigir datas", icon=":material/event_repeat:", type="primary",
                     width="stretch", key="corr_btn"):
        return

    total = {"corrigidos": 0, "ja_certos": 0, "nao_encontrados": 0, "erros": 0}
    detalhes = []
    barra = st.progress(0, text="Conferindo...")
    for i, arq in enumerate(arquivos):
        barra.progress(i / len(arquivos), text=f"[{i+1}/{len(arquivos)}] {arq.name}...")
        res = ProcessorETL.corrigir_datas_arquivo(arq, arq.name, db)
        for k in total:
            total[k] += res[k]
        detalhes += [f"▶ {arq.name}"] + res["detalhes"]
    barra.progress(1.0, text="Concluído!")

    db.registrar_historico(
        "corrigiu datas", "registros", ", ".join(a.name for a in arquivos)[:200],
        detalhe=f"{total['corrigidos']} corrigido(s), {total['erros']} com problema")

    c1, c2, c3 = st.columns(3)
    c1.metric(":material/event_repeat: Datas corrigidas", total["corrigidos"])
    c2.metric(":material/check_circle: Já estavam certas", total["ja_certos"])
    c3.metric(":material/help: Não encontrados", total["nao_encontrados"],
              help="Linhas com data ambígua que não estão no banco com a data trocada "
                   "(ex.: já corrigidas antes, editadas à mão ou nunca importadas).")
    if total["corrigidos"]:
        st.success(f"{total['corrigidos']} lançamento(s) com a data corrigida.",
                   icon=":material/check_circle:")
    elif not total["erros"]:
        st.info("Nenhuma data trocada encontrada nessas planilhas.", icon=":material/info:")
    if total["erros"]:
        st.warning(f"{total['erros']} lançamento(s) não puderam ser corrigidos; veja os "
                   "detalhes.", icon=":material/warning:")
    with st.expander("Detalhes"):
        st.code("\n".join(detalhes) or "—", language=None)


def _importar():
    arquivos = st.file_uploader(
        "Selecione os arquivos Excel",
        type=["xlsx","xls"],
        accept_multiple_files=True,
        help="Arraste múltiplos arquivos de uma vez")

    if not arquivos:
        st.info("Selecione um ou mais arquivos Excel para importar.", icon=":material/folder_open:")
        return

    st.markdown(f"**{len(arquivos)} arquivo(s) selecionado(s)**")

    if st.button(":material/play_arrow: PROCESSAR ARQUIVOS", type="primary",
                  width="stretch", key="imp_btn"):
        placas_conhecidas = set()
        df_veic = db.get_veiculos()
        if not df_veic.empty:
            placas_conhecidas = set(df_veic["placa"].tolist())

        total = {"inseridos": 0, "duplicados": 0, "erros": 0}
        barra = st.progress(0, text="Iniciando...")
        log   = st.empty()
        linhas_log = []

        for i, arq in enumerate(arquivos):
            barra.progress((i)/len(arquivos),
                           text=f"[{i+1}/{len(arquivos)}] {arq.name}...")
            linhas_log.append(f"\n▶ {arq.name}")
            log.code("\n".join(linhas_log[-20:]))

            res = ProcessorETL.process_uploaded_file(
                arq, arq.name, db, placas_conhecidas)
            total["inseridos"]  += res["inseridos"]
            total["duplicados"] += res["duplicados"]
            total["erros"]      += res["erros"]
            linhas_log.extend(res["detalhes"])
            log.code("\n".join(linhas_log[-20:]))

        barra.progress(1.0, text=":material/check_circle: Concluído!")

        db.registrar_historico(
            "importou", "registros", ", ".join(a.name for a in arquivos)[:200],
            detalhe=f"{total['inseridos']} inserido(s), {total['duplicados']} "
                    f"duplicado(s), {total['erros']} erro(s)")
        db.inserir_import_log(
            arquivo=f"{len(arquivos)} arquivo(s)",
            inseridos=total["inseridos"],
            duplicados=total["duplicados"],
            erros=total["erros"],
            detalhes="\n".join(linhas_log))

        c1, c2, c3 = st.columns(3)
        c1.metric(":material/check_circle: Inseridos",  total["inseridos"])
        c2.metric(":material/repeat: Duplicados", total["duplicados"])
        c3.metric(":material/cancel: Erros",      total["erros"])

        if total["inseridos"] > 0:
            st.success(f"{total['inseridos']} registro(s) importado(s) com sucesso!", icon=":material/check_circle:")
            st.balloons()
        elif total["duplicados"] > 0:
            st.warning("Todos os registros já existiam no banco.")
        if total["erros"] > 0:
            st.error(f"{total['erros']} erro(s) durante a importação.")
