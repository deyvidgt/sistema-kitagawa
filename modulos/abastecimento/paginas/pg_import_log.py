# =================================================================
# PAGES/PG_IMPORT_LOG.PY
# =================================================================
import streamlit as st
from .. import db
from ..theme_web import get_theme, cabecalho


def render():
    t = get_theme()

    cabecalho("Log de Importações", "Histórico detalhado de arquivos processados", icon="history")

    df = db.get_import_log()
    if df.empty:
        st.info("Nenhuma importação registrada ainda.")
        return

    for _, row in df.iterrows():
        data_str = str(row.get("data_import",""))[:16]
        with st.expander(
                f":material/folder_open: {row['arquivo']}  —  {data_str}  "
                f"| :material/check_circle: {row.get('inseridos',0)}  "
                f":material/repeat: {row.get('duplicados',0)}  "
                f":material/cancel: {row.get('erros',0)}"):
            c1, c2, c3 = st.columns(3)
            c1.metric(":material/check_circle: Inseridos",  row.get("inseridos",  0))
            c2.metric(":material/repeat: Duplicados", row.get("duplicados", 0))
            c3.metric(":material/cancel: Erros",      row.get("erros",      0))
            if row.get("detalhes"):
                st.code(row["detalhes"], language=None)
