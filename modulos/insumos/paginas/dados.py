import io
import json
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from .. import conexao
from .. import db
from .. import importar
from .. import ui


def pagina():
    st.title("💾 Importar / Backup")
    ui.mensagem_pendente()

    from ..paginas import importacao
    importacao.secao()

    st.divider()
    st.subheader("📤 Exportar tudo para Excel")
    if st.button("Gerar planilha completa"):
        estoque = db.saldos().pivot_table(index=["produto", "classe", "unidade"], columns="local", values="saldo",
                                          aggfunc="sum", fill_value=0).reset_index()
        mov = db.movimentos()
        mov = mov.drop(columns=[c for c in mov.columns if c.endswith("_id")])
        st.download_button(
            "⬇️ Baixar", ui.para_excel({"Estoque": estoque, "Produtos": db.produtos(), "Movimentações": mov,
                                       "Fazendas": db.fazendas(False), "Funcionários": db.funcionarios(False)}),
            file_name=f"dados_kitagawa_{date.today():%Y-%m-%d}.xlsx",
        )

    st.divider()
    st.subheader("🛟 Backup")
    st.caption(f"Banco em uso: **{conexao.descricao_banco()}**. O backup é um arquivo .zip com todos os cadastros, "
               "movimentações, usuários e a auditoria. Guarde num pendrive ou na nuvem.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Gerar backup"):
            st.download_button("⬇️ Baixar backup (.zip)", gerar_backup(),
                               file_name=f"backup_kitagawa_insumos_{datetime.now():%Y-%m-%d_%H%M}.zip",
                               mime="application/zip")
    with c2:
        enviado = st.file_uploader("Restaurar backup (.zip)", type=["zip"], key="restaurar")
        if enviado:
            dados = ler_backup(enviado.getvalue())
            if dados is None:
                st.error("Este arquivo não é um backup válido do sistema de insumos.")
            else:
                aviso_restaurar(dados)
                if st.button("Restaurar este backup", type="primary"):
                    restaurar(dados, "Backup restaurado a partir de arquivo")

    st.divider()
    copias_automaticas()


def copias_automaticas():
    st.subheader("🕒 Cópias automáticas")
    st.caption(f"Antes de **Substituir tudo** pela planilha ou de **restaurar um backup**, o sistema guarda "
               f"sozinho uma cópia de tudo (no próprio banco, inclusive no Supabase). Ficam as "
               f"{db.COPIAS_GUARDADAS} mais recentes. Se algo der errado, volte para a cópia de antes.")
    df = db.copias()
    if df.empty:
        st.caption("Nenhuma cópia ainda.")
        return
    rotulos = {int(r.id): f"{pd.Timestamp(r.criado_em):%d/%m/%Y %H:%M} · antes de {r.motivo} · {r.resumo}"
               f" · por {r.usuario}" for r in df.itertuples()}
    escolha = st.selectbox("Cópia", list(rotulos), format_func=rotulos.get, key="copia_sel")
    c1, c2 = st.columns(2)
    if c1.button("⬇️ Preparar download (.zip)", key="copia_baixar", use_container_width=True):
        c1.download_button("⬇️ Baixar esta cópia", gerar_backup(db.ler_copia(escolha)), mime="application/zip",
                           file_name=f"copia_automatica_{escolha}.zip", key="copia_download", use_container_width=True)
    with c2:
        confirma = st.checkbox("Quero voltar os dados para esta cópia", key="copia_conf",
                               help="O que existe agora também é guardado como cópia antes, então dá para desfazer.")
        if st.button("↩️ Voltar para esta cópia", type="primary", disabled=not confirma, key="copia_voltar",
                     use_container_width=True):
            restaurar(db.ler_copia(escolha), f"Dados voltaram para a cópia automática de {rotulos[escolha]}",
                      motivo="voltar para uma cópia automática")


def aviso_restaurar(dados: dict):
    """Mostra o que tem no backup e quem perde o acesso, antes de substituir tudo."""
    contar = lambda t: len(dados.get(t) or [])  # noqa: E731
    st.warning(f"Os cadastros, movimentações **e usuários** atuais serão SUBSTITUÍDOS pelos do backup "
               f"({contar('produtos')} produtos, {contar('movimentos')} movimentações, {contar('usuarios')} "
               "usuários). A auditoria atual é mantida.")
    no_backup = {u.get("usuario") for u in dados.get("usuarios") or []}
    atuais = db.consulta("SELECT usuario, nome FROM usuarios")
    perdem = atuais[~atuais["usuario"].isin(no_backup)]
    if not perdem.empty:
        st.error("Estes usuários **não existem no backup** e não vão conseguir entrar depois de restaurar: "
                 + ", ".join(f"{n} ({u})" for u, n in perdem.itertuples(index=False))
                 + ". Recadastre-os em 🗂️ Cadastros › Usuários se precisar.")
    eu = (st.session_state.get("usuario") or {}).get("usuario")
    if eu and eu not in no_backup:
        st.error("**Você** não está nesse backup: será desconectado ao restaurar.")
    elif eu:
        st.caption("A senha de cada usuário volta a ser a que ele tinha na data do backup.")


def sobre():
    from ..versao import DATA, VERSAO
    st.divider()
    st.subheader("ℹ️ Sobre o sistema")
    st.markdown(f"**Versão {VERSAO}** ({DATA}) · banco: {conexao.descricao_banco()}")
    changelog = db.PASTA.parent / "CHANGELOG.md"
    if changelog.exists():
        with st.expander("O que mudou em cada versão"):
            st.markdown(changelog.read_text(encoding="utf-8").split("\n", 2)[-1])


def gerar_backup(dados: dict | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("kitagawa_insumos.json", json.dumps(dados or db.exportar_tudo(), ensure_ascii=False))
    return buffer.getvalue()


def ler_backup(conteudo: bytes) -> dict | None:
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            dados = json.loads(z.read("kitagawa_insumos.json"))
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError):
        return None
    return dados if isinstance(dados, dict) else None


def restaurar(dados: dict, descricao: str, motivo: str = "restaurar backup"):
    """Substitui tudo (o sistema guarda antes uma cópia automática do que existe agora)."""
    try:
        db.importar_tudo(dados, motivo=motivo)
    except ValueError as e:
        st.error(str(e))
        return
    db.registrar_evento("RESTAURAR", "base de dados", descricao)
    ui.ok_e_recarregar("Dados restaurados. Uma cópia do que existia antes ficou em 🕒 Cópias automáticas.")
