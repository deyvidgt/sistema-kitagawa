import streamlit as st

from .. import ui
from ..paginas import avisos as pg_avisos
from ..paginas.dados import sobre


def pagina():
    st.title("⚙️ Configurações")
    ui.mensagem_pendente()

    # Tema, senha e aparelhos conectados ficam no sistema RH (login único).
    abas = st.tabs(["🔔 Avisos e estoque mínimo", "ℹ️ Sobre o sistema"])

    with abas[0]:
        st.subheader("Avisos e estoque mínimo")
        pg_avisos.configurar()

    with abas[1]:
        sobre()
