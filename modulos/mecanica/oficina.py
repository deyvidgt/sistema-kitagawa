"""Telas da oficina: indicadores de manutenção, ordens de serviço, pneus, cadastros e exportação."""
import uuid
from datetime import timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from . import banco_pedidos, imagens_pecas, revisoes
from . import database as db
from .database import (
    atualizar_estoque,
    atualizar_ultimo_horimetro,
    buscar_ultimo_fabricante_modelo,
    get_cached_connection,
    get_db_connection,
    ler_df,
    obter_estoque_item,
    obter_lista,
)
from .permissoes import pode
from . import telas_comum as tc
from .telas_comum import avisar, campo_almoxarifado, mostrar_aviso
from .estoque_logica import fmt_qtd, numero_qtd, qtd_permitida
from .utils import (
    FPDF_AVAILABLE,
    _slugify,
    agora_brasilia,
    gerar_excel_completo,
    gerar_pdf_completo,
    scanner_botao,
)

WHATSAPP_LOG = "log_alertas_whatsapp.txt"
OPCAO_SEM_PECA = "-- Selecionar Peça do Estoque --"


def _ordem_data_br(coluna):
    """Expressão SQL que ordena datas gravadas como dd/mm/aaaa (as da oficina) em ordem cronológica.
    Texto que já está em aaaa-mm-dd fica como está."""
    return (f"CASE WHEN substr({coluna}, 3, 1) = '/' THEN substr({coluna}, 7, 4) || '-' || substr({coluna}, 4, 2) "
            f"|| '-' || substr({coluna}, 1, 2) || substr({coluna}, 11) ELSE {coluna} END")


def simular_whatsapp(mecanico, maquina, peca_nome, status):
    if status == "⚠️ Parado por Falta de Peça":
        mensagem = (
            f"🚨 *MÁQUINA PARADA!* 🚨\n"
            f"Equipamento: {maquina}\n"
            f"Mecânico: {mecanico}\n"
            f"Aguardando Peça: {peca_nome}\n"
            f"Horário: {agora_brasilia().strftime('%d/%m/%Y %H:%M:%S')}"
        )
        with open(WHATSAPP_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{agora_brasilia().strftime('%Y-%m-%d %H:%M:%S')}] ENVIADO WHATSAPP:\n{mensagem}\n{'-'*30}\n")
        st.toast("Mensagem enviada para o grupo da oficina!", icon="🚨")


# ---------------------------------------------------------------------------
# 📊 Indicadores de manutenção
# ---------------------------------------------------------------------------

def _secao_custo_por_maquina():
    with st.expander("💰 Custo por máquina — peças + Abastecimento", expanded=True):
        hoje = agora_brasilia().date()
        periodo = st.date_input("Período", value=(hoje - timedelta(days=90), hoje), format="DD/MM/YYYY",
                                key="custo_maq_periodo")
        if not isinstance(periodo, (list, tuple)) or len(periodo) != 2:
            st.caption("Escolha a data inicial e a final.")
            return
        df = banco_pedidos.custo_por_maquina(periodo[0], periodo[1])
        if df.empty:
            st.info("Nenhum gasto no período.")
            return
        dinheiro = st.column_config.NumberColumn(format="R$ %.2f")
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "Peças (R$)": dinheiro, "Abastecimento (R$)": dinheiro, "Total (R$)": dinheiro,
            "Litros": st.column_config.NumberColumn(format="%.0f")})
        st.caption("Peças: saídas e O.S. com a máquina informada (sem estornos). Abastecimento: tudo o que foi "
                   "lançado para a mesma placa no ⛽ Abastecimento (combustível, ARLA, filtros...). "
                   "Máquinas fora da frota do Abastecimento mostram só as peças.")


def pagina_dashboard_manutencao():
    st.title("📊 Indicadores de Manutenção")
    _secao_custo_por_maquina()
    df_manut = ler_df(f"SELECT * FROM registro_manutencao ORDER BY {_ordem_data_br('Data_Hora')} DESC")
    df_pecas = ler_df("SELECT * FROM pecas_utilizadas")

    if df_manut.empty:
        st.info("Nenhuma ordem de serviço registrada ainda para gerar indicadores.")
        return

    df_manut["Data_Hora_dt"] = pd.to_datetime(df_manut["Data_Hora"], format="%d/%m/%Y %H:%M:%S", errors="coerce")
    if df_manut["Data_Hora_dt"].isna().all():
        df_manut["Data_Hora_dt"] = pd.to_datetime(df_manut["Data_Hora"], errors="coerce")
    df_manut["Mes"] = df_manut["Data_Hora_dt"].dt.to_period("M").astype(str)

    tc.cartoes([
        (len(df_manut), "ordens de serviço"),
        (int(df_manut["Maquina"].nunique()), "máquinas com O.S."),
        (int(df_manut["Mecanico"].nunique()), "mecânicos envolvidos"),
        (len(df_pecas), "peças usadas (lançamentos)"),
    ], cor=tc.LARANJA)

    st.markdown("---")
    status_counts = df_manut["Status"].value_counts().rename_axis("Status").reset_index(name="Quantidade")
    tipo_counts = df_manut["Tipo"].value_counts().rename_axis("Tipo").reset_index(name="Quantidade")
    maquinas_counts = df_manut["Maquina"].value_counts().rename_axis("Maquina").reset_index(name="Total_OS")
    mensal_counts = df_manut.groupby("Mes").size().reset_index(name="Total_OS").sort_values("Mes")

    col1, col2 = st.columns(2)
    col1.plotly_chart(px.pie(status_counts, names="Status", values="Quantidade", title="Status das Ordens de Serviço"), width="stretch")
    col2.plotly_chart(
        px.bar(tipo_counts, x="Tipo", y="Quantidade", title="Tipos de Serviço Realizados", color="Tipo"),
        width="stretch",
    )
    st.plotly_chart(
        px.bar(maquinas_counts, x="Maquina", y="Total_OS", title="Ordens de Serviço por Máquina", color="Maquina"),
        width="stretch",
    )
    fig_mensal = px.line(mensal_counts, x="Mes", y="Total_OS", title="Ordens de Serviço por Mês", markers=True)
    fig_mensal.update_layout(xaxis_title="Mês", yaxis_title="Total de O.S.")
    st.plotly_chart(fig_mensal, width="stretch")

    if not df_pecas.empty:
        top_pecas = (
            df_pecas.assign(Quantidade=pd.to_numeric(df_pecas["Quantidade"], errors="coerce").fillna(0))
            .groupby("Nome_Peca")["Quantidade"].sum().reset_index()
            .sort_values("Quantidade", ascending=False).head(10)
        )
        fig_pecas = px.bar(top_pecas, x="Nome_Peca", y="Quantidade", title="Top 10 Peças Mais Utilizadas em O.S.",
                           labels={"Nome_Peca": "Peça", "Quantidade": "Quantidade Usada"})
        fig_pecas.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig_pecas, width="stretch")


# ---------------------------------------------------------------------------
# 🔧 Ordens de serviço
# ---------------------------------------------------------------------------

def pagina_ordens_servico():
    mostrar_aviso()
    st.title("🔧 Ordem de Serviço")
    st.caption("As peças lançadas aqui saem do estoque automaticamente quando a O.S. é gravada.")
    col_f, col_p = st.columns([1, 1])
    id_os_atual = st.session_state.setdefault("os_id_atual", agora_brasilia().strftime("%Y%m%d%H%M%S"))

    with col_f:
        st.subheader("Nova Ordem de Serviço")
        mecanico_sel = st.selectbox("Mecânico Responsável:", obter_lista("mecanicos"))
        maquina_sel = st.selectbox("Máquina:", obter_lista("maquinas"))
        leitura = banco_pedidos.horimetro_da_frota(maquina_sel)
        horimetro_val = st.number_input("Horímetro Atual (Horas):", min_value=0, step=1,
                                        value=int(leitura[0]) if leitura else 0)
        if leitura:
            st.caption(f"⛽ Último lançado no Abastecimento: {leitura[0]:,.0f} em {leitura[1]} "
                       "— confira antes de gravar.".replace(",", "."))
        tipo_sel = st.radio("Tipo:", ["Corretiva", "Preventiva", "Preditiva"], horizontal=True)
        revisoes_feitas = []
        if tipo_sel == "Preventiva":
            plano_maq = revisoes.listar_plano(maquina_sel)
            if not plano_maq.empty:
                servicos = dict(zip(plano_maq["ID"], plano_maq["Servico"]))
                revisoes_feitas = st.multiselect("Revisões do plano feitas nesta O.S.:", list(servicos),
                                                 format_func=servicos.get,
                                                 help="Ficam registradas no horímetro desta O.S. (tela 🗓️ Revisões).", placeholder="Escolha uma ou mais opções")
        status_sel = st.selectbox("Status Final:", ["✅ Liberado", "🔧 Em Manutenção", "⚠️ Parado por Falta de Peça"])
        diagnostico_val = st.text_area("Diagnóstico / Serviço realizado:")

    with col_p:
        st.subheader("Peças Aplicadas")
        if "pecas_temp" not in st.session_state:
            st.session_state.pecas_temp = []

        scanner_botao("codigo_peca_input", rotulo="📷 Escanear Código da Peça")
        df_estoque = db.obter_pecas()

        with st.container(border=True):
            with st.form("form_pecas_os"):
                opcoes_pecas = [OPCAO_SEM_PECA] + df_estoque["Codigo"].astype(str).tolist()
                rotulos = {str(r["Codigo"]): f"{r['Nome']} · {r['Codigo']} (saldo {fmt_qtd(r['Quantidade_Atual'], r['Unidade'])})" for _, r in df_estoque.iterrows()}
                peca_estoque_sel = st.selectbox("Selecione a Peça da lista:", opcoes_pecas, key="peca_estoque_sel",
                                                format_func=lambda c: rotulos.get(c, c))
                codigo_input = st.text_input("Ou digite o Código (Part Number):", key="codigo_peca_input")
                nome_input = st.text_input("Ou digite o Nome da Peça:", key="nome_peca_input")

                marca_auto, modelo_auto = "", ""
                estoque_info = None
                if peca_estoque_sel != OPCAO_SEM_PECA:
                    estoque_info = df_estoque[df_estoque["Codigo"] == peca_estoque_sel].iloc[0].to_dict()
                    marca_auto, modelo_auto = estoque_info["Marca"], estoque_info["Modelo_Medidas"]
                    chave_auto = peca_estoque_sel
                elif nome_input and nome_input.strip():
                    marca_auto, modelo_auto = buscar_ultimo_fabricante_modelo(nome_input)
                    chave_auto = nome_input
                else:
                    chave_auto = "vazio"

                chave_slug = _slugify(chave_auto)
                marca_input = st.text_input("Marca/Fabricante:", value=marca_auto, key=f"marca_peca_{chave_slug}")
                modelo_input = st.text_input("Modelo/Medidas:", value=modelo_auto, key=f"modelo_peca_{chave_slug}")
                qtd_input = st.number_input("Quantidade Aplicada:", min_value=0.0, step=1.0, value=1.0, format="%g",
                                            key="qtd_peca_input", help="L, kg e m aceitam vírgula (ex.: 2,5 L de óleo).")

                if estoque_info is not None:
                    codigo_input = estoque_info["Codigo"]
                    nome_input = estoque_info["Nome"]
                else:
                    estoque_info = obter_estoque_item(codigo_input) or obter_estoque_item(nome_input)
                    if estoque_info is not None:
                        codigo_input = codigo_input or estoque_info["Codigo"]
                        nome_input = nome_input or estoque_info["Nome"]

                # Foto de referência (do banco): a da peça cadastrada ou, sem cadastro, a guardada pelo nome.
                if estoque_info is not None:
                    imagens_pecas.mostrar_foto(estoque_info["Codigo"], estoque_info, largura=180)
                elif str(nome_input).strip():
                    imagens_pecas.mostrar_foto(imagens_pecas.chave_por_nome(nome_input),
                                               {"Nome": nome_input, "Marca": marca_auto, "Modelo_Medidas": modelo_auto},
                                               largura=180)

                unidade_peca = "un"
                if estoque_info is not None:
                    unidade_peca = estoque_info.get("Unidade") or "un"
                    estoque_disp = float(estoque_info.get("Quantidade_Atual") or 0)
                    estoque_min = float(estoque_info.get("Quantidade_Minima") or 0)
                    disp, minimo_txt = fmt_qtd(estoque_disp, unidade_peca), fmt_qtd(estoque_min)
                    if estoque_disp <= 0:
                        st.error("⚠️ Esta peça está em falta no estoque.")
                    elif estoque_disp <= estoque_min:
                        st.warning(f"⚠️ Estoque baixo: restam {disp}, mínimo {minimo_txt}.")
                    else:
                        st.info(f"Estoque disponível: {disp} (mínimo recomendado {minimo_txt}).")
                elif str(codigo_input).strip() or str(nome_input).strip():
                    st.info("Peça não encontrada no estoque. Será registrada apenas na O.S.")

                enviar_peca = st.form_submit_button("Adicionar Peça à Lista ➕")

            if enviar_peca:
                if qtd_input <= 0:
                    st.warning("Informe a quantidade aplicada.")
                elif not qtd_permitida(qtd_input, unidade_peca):
                    st.warning(f"Esta peça é contada em '{unidade_peca}': use número inteiro (vírgula só para L, kg e m).")
                elif str(codigo_input).strip() and str(nome_input).strip():
                    st.session_state.pecas_temp.append({
                        "ID_OS": id_os_atual,
                        "Codigo_Peca": str(codigo_input).upper().strip(),
                        "Nome_Peca": str(nome_input).strip(),
                        "Marca": marca_input,
                        "Modelo_Medidas": modelo_input,
                        "Quantidade": numero_qtd(qtd_input),
                    })
                    st.toast("Peça adicionada à O.S.!")
                else:
                    st.warning("Preencha o Código e Nome da peça.")

        if st.session_state.pecas_temp:
            df_t = pd.DataFrame(st.session_state.pecas_temp)
            st.write("**Peças lançadas nesta O.S.:**")
            st.dataframe(df_t[["Codigo_Peca", "Nome_Peca", "Marca", "Modelo_Medidas", "Quantidade"]], width="stretch", hide_index=True)
            if st.button("Limpar Lista de Peças 🗑️"):
                st.session_state.pecas_temp = []
                st.rerun()

    st.divider()
    almox_os = campo_almoxarifado("os_almox", "De qual almoxarifado saíram as peças?")
    if st.button("Gravar Ordem de Serviço 💾", type="primary", width="stretch"):
        if not maquina_sel or not mecanico_sel:
            st.error("Escolha a máquina e o mecânico (cadastre em **Máquinas e Pessoas** se a lista estiver vazia).")
            return
        if not diagnostico_val.strip() or horimetro_val <= 0:
            st.error("Preencha a descrição do serviço e informe um horímetro válido.")
            return
        agora = agora_brasilia().strftime("%d/%m/%Y %H:%M:%S")
        conn = get_db_connection()
        try:
            # O número nasce quando a tela abre: se alguém já gravou uma O.S. com ele, usa outro.
            if conn.execute("SELECT 1 FROM registro_manutencao WHERE ID_OS = ?", (id_os_atual,)).fetchall():
                id_os_atual = f"{agora_brasilia().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:3].upper()}"
            conn.execute(
                "INSERT INTO registro_manutencao (ID_OS, Data_Hora, Maquina, Mecanico, Horimetro, Tipo, Status, Diagnostico) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (id_os_atual, agora, maquina_sel, mecanico_sel, int(horimetro_val), tipo_sel, status_sel, diagnostico_val),
            )
            atualizar_ultimo_horimetro(maquina_sel, horimetro_val, conn)
            revisoes.registrar_execucao(revisoes_feitas, horimetro_val, conn)
            for row_peca in st.session_state.pecas_temp:
                conn.execute(
                    "INSERT INTO pecas_utilizadas (ID, ID_OS, Codigo_Peca, Nome_Peca, Marca, Modelo_Medidas, Quantidade) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (uuid.uuid4().hex, id_os_atual, row_peca["Codigo_Peca"], row_peca["Nome_Peca"], row_peca["Marca"],
                     row_peca["Modelo_Medidas"], numero_qtd(row_peca["Quantidade"])),
                )
                atualizar_estoque(row_peca["Codigo_Peca"], row_peca["Quantidade"], conn,
                                  id_os=id_os_atual, maquina=maquina_sel, responsavel=mecanico_sel,
                                  almoxarifado=almox_os)
                simular_whatsapp(mecanico_sel, maquina_sel, row_peca["Nome_Peca"], status_sel)
            conn.commit()
        except Exception as erro:
            conn.rollback()
            st.error(f"Não foi possível gravar a O.S.: {erro}")
            return
        finally:
            conn.close()

        codigos = [p["Codigo_Peca"] for p in st.session_state.pecas_temp]
        alertas = []
        for codigo in codigos:
            peca = db.obter_peca(codigo)
            if peca and float(peca["Quantidade_Atual"] or 0) <= float(peca["Quantidade_Minima"] or 0):
                alertas.append(f"{peca['Nome']} ({fmt_qtd(peca['Quantidade_Atual'], peca['Unidade'])} restantes)")
        mensagem = f"Ordem de Serviço {id_os_atual} gravada com sucesso!"
        if alertas:
            mensagem += " ⚠️ Ficaram abaixo do mínimo: " + "; ".join(alertas)
        avisar("warning" if alertas else "success", mensagem)
        st.session_state.pecas_temp = []
        st.session_state.pop("os_id_atual", None)
        st.rerun()


# ---------------------------------------------------------------------------
# ⚙️ Pneus e lagartas
# ---------------------------------------------------------------------------

def _fmt_horas(valor):
    return "—" if pd.isna(valor) else f"{valor:,.0f} h".replace(",", ".")


def pagina_revisoes():
    mostrar_aviso()
    st.title("🗓️ Revisões por horas")
    st.caption("Plano de manutenção preventiva de cada máquina: a cada X horas desde a última vez. "
               "O horímetro atual é o mais novo entre a última O.S. e o ⛽ Abastecimento.")

    sit = revisoes.situacao()
    if sit.empty:
        st.info("Nenhuma revisão no plano ainda." + (" Cadastre abaixo." if pode("editar_plano") else ""))
    else:
        vencidas, perto = int((sit["Situacao"] == revisoes.VENCIDA).sum()), int((sit["Situacao"] == revisoes.AVISO).sum())
        tc.cartoes([
            (vencidas, "vencidas", tc.VERMELHO if vencidas else tc.VERDE),
            (perto, "perto (até 10% do intervalo)", tc.AMARELO if perto else tc.VERDE),
            (len(sit), "itens no plano", tc.CINZA),
        ])
        tabela = pd.DataFrame({
            "Situação": sit["Situacao"], "Máquina": sit["Maquina"], "Serviço": sit["Servico"],
            "A cada": sit["Intervalo_Horas"].map(_fmt_horas),
            "Última vez": [f"{_fmt_horas(h)} em {d}" if d else _fmt_horas(h)
                           for h, d in zip(sit["Ultima_Horas"], sit["Ultima_Data"].fillna(""))],
            "Horímetro atual": sit["Atual"].map(_fmt_horas), "Próxima": sit["Proxima"].map(_fmt_horas),
            "Faltam": sit["Faltam"].map(_fmt_horas)})
        st.dataframe(tabela, hide_index=True, width="stretch")
        st.caption("Para registrar uma revisão feita, grave uma **O.S. Preventiva** e marque o serviço "
                   "em *Revisões do plano feitas nesta O.S.*")

    if not pode("editar_plano"):
        return

    st.divider()
    with st.expander("➕ Adicionar revisão ao plano", expanded=sit.empty):
        maquinas = obter_lista("maquinas")
        if not maquinas:
            st.info("Cadastre a máquina em **Máquinas e Pessoas** primeiro.")
        else:
            c1, c2 = st.columns(2)
            maquina = c1.selectbox("Máquina", maquinas, key="rev_maquina")
            servico = c2.text_input("Serviço", placeholder="Ex.: Troca de óleo do motor e filtro", key="rev_servico")
            c3, c4 = st.columns(2)
            intervalo = c3.number_input("A cada (horas)", min_value=1, value=250, step=50, key="rev_intervalo")
            atual = revisoes.horimetros_atuais().get(maquina)
            ultima = c4.number_input("Feita pela última vez com (horas)", min_value=0, step=1,
                                     value=int(atual or 0), key=f"rev_ultima_{maquina}",
                                     help="Se não sabe, deixe o horímetro atual: a próxima vence daqui a um intervalo.")
            if st.button("💾 Adicionar ao plano", type="primary", key="rev_salvar"):
                try:
                    revisoes.salvar_item(maquina, servico, intervalo, ultima)
                    avisar("success", f"Revisão '{servico.strip()}' adicionada para {maquina}.")
                    st.rerun()
                except ValueError as erro:
                    st.error(str(erro))

    if sit.empty:
        return
    rotulos = {r.ID: f"{r.Maquina} — {r.Servico} (a cada {r.Intervalo_Horas:.0f} h)" for r in sit.itertuples()}
    col_a, col_b = st.columns(2)
    with col_a, st.expander("✅ Registrar revisão feita (sem O.S.)"):
        sel = st.selectbox("Revisão", list(rotulos), format_func=rotulos.get, key="rev_feita_sel")
        maq = sit.loc[sit["ID"] == sel, "Maquina"].iloc[0]
        horas = st.number_input("Feita com (horas)", min_value=0, step=1,
                                value=int(revisoes.horimetros_atuais().get(maq) or 0), key=f"rev_feita_h_{sel}")
        if st.button("Registrar", key="rev_feita_btn"):
            revisoes.registrar_execucao([sel], horas)
            avisar("success", "Revisão registrada.")
            st.rerun()
    with col_b, st.expander("🗑️ Tirar do plano"):
        sel_rm = st.selectbox("Revisão", list(rotulos), format_func=rotulos.get, key="rev_rm_sel")
        st.warning("⚠️ A revisão sai do plano e para de gerar avisos.")
        conf = st.checkbox("Confirmar", key=f"rev_rm_conf_{sel_rm}")
        if st.button("🗑️ Tirar", key="rev_rm_btn", type="secondary", disabled=not conf):
            revisoes.remover_item(sel_rm)
            avisar("success", "Revisão tirada do plano.")
            st.rerun()


def pagina_pneus():
    mostrar_aviso()
    st.title("⚙️ Pneus e Lagartas")
    col_pn1, col_pn2 = st.columns([1, 2])
    with col_pn1:
        st.write("### Registrar Troca/Instalação")
        pn_maquina = st.selectbox("Selecione a Máquina:", obter_lista("maquinas"), key="pn_maq")
        pn_posicao = st.selectbox("Posição de Instalação:", [
            "Dianteiro Esquerdo", "Dianteiro Direito",
            "Traseiro Esquerdo Interno", "Traseiro Esquerdo Externo",
            "Traseiro Direito Interno", "Traseiro Direito Externo",
            "Lagarta Esquerda", "Lagarta Direita",
        ])
        pn_marca = st.text_input("Marca do Pneu/Lagarta:")
        pn_modelo = st.text_input("Modelo/Medidas:")
        pn_horimetro = st.number_input("Horímetro de Instalação:", min_value=0, step=1)

        if st.button("Registrar Instalação ⚙️", type="primary"):
            if not pn_maquina:
                st.error("Escolha a máquina (cadastre em **Máquinas e Pessoas** se a lista estiver vazia).")
                return
            db.executar_sql_escrita(
                "INSERT INTO controle_pneus (ID, Maquina, Posicao, Marca, Modelo, Horimetro_Instalacao, Data_Instalacao) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, pn_maquina, pn_posicao, pn_marca, pn_modelo, int(pn_horimetro), agora_brasilia().strftime("%d/%m/%Y")),
            )
            avisar("success", "Pneu/Lagarta registrado com sucesso!")
            st.rerun()

    with col_pn2:
        st.write("### Histórico de Pneus Ativos e Trocados")
        df_pneus = ler_df(
            "SELECT cp.*, h.Ultimo_Horimetro FROM controle_pneus cp "
            "LEFT JOIN historico_horimetros h ON cp.Maquina = h.Maquina "
            f"ORDER BY {_ordem_data_br('cp.Data_Instalacao')} DESC"
        )
        if df_pneus.empty:
            st.info("Nenhum registro de pneus cadastrado.")
            return
        ultimo = pd.to_numeric(df_pneus["Ultimo_Horimetro"], errors="coerce")
        # Máquina da frota: vale a leitura mais nova entre a O.S. e o Abastecimento
        do_abastecimento = pd.to_numeric(df_pneus["Maquina"].map(
            lambda m: (banco_pedidos.horimetro_da_frota(m) or (None,))[0]), errors="coerce")
        ultimo = pd.concat([ultimo, do_abastecimento], axis=1).max(axis=1)
        instalacao = pd.to_numeric(df_pneus["Horimetro_Instalacao"], errors="coerce")
        df_pneus["Horas_Rodadas"] = (ultimo - instalacao).where(lambda s: s >= 0)

        st.caption("Horas rodadas calculadas pelo último horímetro conhecido da máquina. Amarelo: perto do limite · vermelho: passou do limite.")

        def destacar_horas(valor):
            if pd.isna(valor):
                return ""
            if valor >= 200:
                return "background-color: #ffcccc; color: #7f1d1d"
            if valor >= 120:
                return "background-color: #fff2cc; color: #713f12"
            return ""

        st.dataframe(df_pneus.style.map(destacar_horas, subset=["Horas_Rodadas"]), width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# 📋 Cadastros (máquinas e mecânicos)
# ---------------------------------------------------------------------------

def _lista_editavel(titulo, tabela, coluna, icone, prefixo):
    st.write(f"#### {titulo}")
    df = ler_df(f"SELECT {coluna} FROM {tabela} ORDER BY {coluna}").reset_index(drop=True)
    if df.empty:
        st.info("Nenhum registro ainda.")
    for idx, row in df.iterrows():
        valor = str(row[coluna])
        edit_key, confirm_key = f"{prefixo}_editing_{idx}", f"{prefixo}_confirm_del_{idx}"
        with st.container(border=True):
            if st.session_state.get(edit_key, False):
                novo = st.text_input("Nome", value=valor, key=f"{prefixo}_nome_{idx}")
                c1, c2 = st.columns(2)
                st.caption("O nome novo vale também nas O.S. e lançamentos antigos.")
                if c1.button("💾 Salvar", key=f"{prefixo}_save_{idx}", width="stretch"):
                    try:
                        if novo.strip():
                            novo = db.renomear_item_lista(tabela, valor, novo)
                    except ValueError as erro:
                        st.error(str(erro))
                    else:
                        if novo.strip() and novo != valor:
                            avisar("success", f"'{valor}' renomeado para '{novo}' em todo o sistema.")
                        st.session_state[edit_key] = False
                        st.rerun()
                if c2.button("✖️ Cancelar", key=f"{prefixo}_cancel_{idx}", width="stretch"):
                    st.session_state[edit_key] = False
                    st.rerun()
            elif st.session_state.get(confirm_key, False):
                st.markdown(f"⚠️ Excluir **{valor}**?")
                c1, c2 = st.columns(2)
                if c1.button("✅ Confirmar", key=f"{prefixo}_delyes_{idx}", width="stretch"):
                    conn = get_db_connection()
                    try:
                        conn.execute(f"DELETE FROM {tabela} WHERE {coluna} = ?", (valor,))
                        if tabela == "lista_maquinas":
                            conn.execute("DELETE FROM compatibilidade_pecas WHERE Maquina = ?", (valor,))
                        conn.commit()
                    except Exception:
                        conn.rollback()
                        raise
                    finally:
                        conn.close()
                    st.session_state[confirm_key] = False
                    st.rerun()
                if c2.button("❌ Cancelar", key=f"{prefixo}_delno_{idx}", width="stretch"):
                    st.session_state[confirm_key] = False
                    st.rerun()
            else:
                a, b, c = st.columns([3, 1, 1])
                a.markdown(f"{icone} {valor}")
                if b.button("✏️", key=f"{prefixo}_edit_{idx}", width="stretch", help="Editar"):
                    st.session_state[edit_key] = True
                    st.rerun()
                if c.button("🗑️", key=f"{prefixo}_del_{idx}", width="stretch", help="Excluir"):
                    st.session_state[confirm_key] = True
                    st.rerun()

    with st.form(f"form_novo_{prefixo}", clear_on_submit=True):
        novo = st.text_input(f"Adicionar em {titulo.lower()}:")
        if st.form_submit_button(f"Salvar {icone}") and novo.strip():
            if tabela == "lista_destinos":
                db.adicionar_destino(novo)  # fazendas/setores ficam em maiúsculas, como nas saídas
            else:
                db.executar_sql_escrita(f"INSERT OR IGNORE INTO {tabela} ({coluna}) VALUES (?)", (novo.strip(),))
            st.rerun()


def pagina_cadastros():
    mostrar_aviso()
    st.title("📋 Máquinas e Pessoas")
    st.caption("Essas listas aparecem nas telas de saída de peças, O.S. e pneus.")
    col1, col2, col3 = st.columns(3)
    with col1:
        if banco_pedidos.fonte_pessoas_rh is not None:
            st.info("👥 Os funcionários **ativos do RH** já aparecem nas listas automaticamente "
                    "(e os demitidos saem). Cadastre aqui só **terceiros** — prestadores, mecânico de concessionária etc.")
        _lista_editavel("Mecânicos e Responsáveis", "lista_mecanicos", "Nome", "👤", "mec")
    with col2:
        if banco_pedidos.fonte_frota is not None:
            st.info("🚚 Os veículos da **frota do Abastecimento** (menos os inativos) já aparecem nas "
                    "listas como *PLACA — MODELO*. Cadastre aqui só as máquinas que não estão lá.")
        _lista_editavel("Frota de Máquinas", "lista_maquinas", "Maquina", "🚜", "maq")
    with col3:
        _lista_editavel("Fazendas e Setores", "lista_destinos", "Nome", "🌾", "dest")


# ---------------------------------------------------------------------------
# 📥 Exportação da oficina
# ---------------------------------------------------------------------------

def pagina_exportar():
    st.title("📥 Exportar Relatórios da Oficina")
    from .configuracoes import eh_admin, secao_backup
    if eh_admin():
        with st.expander("💾 Backup do estoque de peças"):
            secao_backup()
    total = ler_df("SELECT COUNT(1) AS total FROM registro_manutencao")
    col1, col2 = st.columns(2)
    with col1:
        st.write("### Planilha completa (O.S., peças, pneus, estoque e movimentações)")
        st.download_button(
            label="Baixar Planilha Excel (.XLSX) 📊",
            data=gerar_excel_completo(get_cached_connection()),
            file_name=f"cct_relatorio_{agora_brasilia().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    with col2:
        st.write("### Relatório PDF das últimas O.S.")
        if int(total.loc[0, "total"]) == 0:
            st.info("Nenhuma O.S. gravada ainda.")
        elif FPDF_AVAILABLE:
            df_os = ler_df(f"SELECT * FROM registro_manutencao ORDER BY {_ordem_data_br('Data_Hora')} DESC LIMIT 10")
            st.download_button(
                label="Baixar Relatório PDF (.PDF) 📄",
                data=gerar_pdf_completo(df_os),
                file_name=f"cct_relatorio_{agora_brasilia().strftime('%Y%m%d')}.pdf",
                mime="application/pdf",
                width="stretch",
            )
        else:
            st.warning("Biblioteca FPDF não instalada para gerar PDF.")
