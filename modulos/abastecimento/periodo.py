# =================================================================
# PERIODO.PY — Filtro "De / Até" com atalhos (7d, 30d, 1 ano...)
# =================================================================
import streamlit as st
from datetime import date, timedelta

INICIO_TUDO = date(2000, 1, 1)


def _aplicar(chave_ini, chave_fim, dias):
    st.session_state[chave_ini] = (INICIO_TUDO if dias is None
                                   else date.today() - timedelta(days=dias))
    st.session_state[chave_fim] = date.today()


def filtro_periodo(prefixo: str, atalhos: dict, larguras: list, exportar: bool = False):
    """Desenha os campos De/Até e os botões de atalho.

    Os atalhos gravam as datas no session_state, então o período escolhido
    continua valendo quando a página recarrega (antes voltava ao padrão).
    exportar=True reserva uma coluna no fim da mesma linha (barra de ferramentas) e a devolve
    como 3º valor — passe-a para botoes_download(..., compacto=True).
    """
    chave_ini, chave_fim = f"{prefixo}_ini", f"{prefixo}_fim"
    st.session_state.setdefault(chave_ini, INICIO_TUDO)
    st.session_state.setdefault(chave_fim, date.today())

    cols = st.columns(list(larguras) + ([1.7] if exportar else []), vertical_alignment="bottom")
    data_ini = cols[0].date_input("De",  key=chave_ini, format="DD/MM/YYYY")
    data_fim = cols[1].date_input("Até", key=chave_fim, format="DD/MM/YYYY")
    for col, (rotulo, dias) in zip(cols[2:], atalhos.items()):
        col.button(rotulo, key=f"{prefixo}_{rotulo}", width="stretch",
                   on_click=_aplicar, args=(chave_ini, chave_fim, dias))
    if exportar:
        return data_ini, data_fim, cols[-1]
    return data_ini, data_fim
