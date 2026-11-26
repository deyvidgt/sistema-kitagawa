# =================================================================
# PAGES/PG_NOVO_REGISTRO.PY
# =================================================================
import streamlit as st
from datetime import datetime
import db
import avisos
from etl_web import identify_category
from theme_web import get_theme, cabecalho
from export_utils import fmt_brl, numero_br


def _parse_data(texto: str):
    """
    Aceita vários formatos e retorna (data_str AAAA-MM-DD, erro_str).
    Aceita: 25/05/2025, 25-05-2025, 25052025, 2025-05-25, 2025/05/25
    """
    texto = texto.strip().replace("-", "/").replace(".", "/")

    # Formato DDMMAAAA (sem separador, 8 dígitos)
    if texto.isdigit() and len(texto) == 8:
        texto = f"{texto[:2]}/{texto[2:4]}/{texto[4:]}"

    formatos = [
        ("%d/%m/%Y", True),   # 25/05/2025
        ("%Y/%m/%d", False),  # 2025/05/25
        ("%d/%m/%y", True),   # 25/05/25
    ]

    for fmt, _ in formatos:
        try:
            d = datetime.strptime(texto, fmt)
        except ValueError:
            continue
        # Pega erros de digitação como 01/02/0025 ou 03/10/2062
        if d.year < 2000:
            return None, None, f"Ano {d.year} fora do esperado. Use DD/MM/AAAA"
        if d.date() > datetime.now().date():
            return None, None, f"A data {d:%d/%m/%Y} está no futuro."
        return d.strftime("%Y-%m-%d"), d.strftime("%d/%m/%Y"), None

    return None, None, f"Data inválida: '{texto}'. Use DD/MM/AAAA"


def render():
    t = get_theme()

    cabecalho("Lançamento Manual", "Registre um abastecimento ou manutenção", icon="add_circle")

    # CSS para feedback visual da data
    st.markdown(f"""
    <style>
    .data-ok    {{ color: {t['C_SUCCESS']}; font-size: 12px; margin-top: 2px; }}
    .data-erro  {{ color: {t['C_DANGER']};  font-size: 12px; margin-top: 2px; }}
    .data-hint  {{ color: {t['C_MUTED']};   font-size: 11px; margin-top: 2px; }}
    </style>
    """, unsafe_allow_html=True)

    msg = st.session_state.pop("msg_registro_salvo", None)
    if msg:
        st.success(msg)
        aviso = st.session_state.pop("msg_registro_aviso", None)
        if aviso:
            st.warning("Salvo com aviso: " + aviso, icon=":material/speed:")
        else:
            st.balloons()

    df_veic = db.get_veiculos()
    df_cond = db.get_condutores()
    veiculos   = df_veic["placa"].tolist() if not df_veic.empty else []
    condutores = df_cond["nome"].tolist()  if not df_cond.empty else []

    # Labels com modelo para facilitar identificação
    def label_v(placa):
        row = df_veic[df_veic["placa"] == placa]
        if not row.empty and row.iloc[0].get("modelo"):
            return f"{placa} — {row.iloc[0]['modelo']}"
        return placa

    labels_veic = [label_v(p) for p in veiculos]
    placa_map   = {label_v(p): p for p in veiculos}

    if not veiculos:
        st.warning("Cadastre ao menos um veículo antes de lançar.")
        return

    c1, c2 = st.columns(2)

    # ── Campo de data inteligente ─────────────────────────────────
    hoje_fmt = datetime.now().strftime("%d/%m/%Y")

    if "data_input" not in st.session_state:
        st.session_state["data_input"] = hoje_fmt

    with c1:
        st.markdown("**:material/calendar_month: Data** (DD/MM/AAAA)")
        data_raw = st.text_input(
            "data_input_lbl",
            value=st.session_state["data_input"],
            placeholder="DD/MM/AAAA",
            label_visibility="collapsed",
            key="data_txt",
            help="Digite a data no formato DD/MM/AAAA. Aceita também DD-MM-AAAA ou DDMMAAAA")

        # Valida
        data_iso, data_exibicao, data_erro = _parse_data(data_raw)

        if data_iso:
            st.markdown(f'<p class="data-ok">✔ {data_exibicao}</p>',
                        unsafe_allow_html=True)
        elif data_raw and len(data_raw) > 2:
            st.markdown(f'<p class="data-erro">⚠ {data_erro or "Continue digitando..."}</p>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<p class="data-hint">Ex: 25/05/2025 ou 25-05-2025</p>',
                        unsafe_allow_html=True)

    with c2:
        sel_label = st.selectbox(":material/local_shipping: Veículo (Placa)", labels_veic)
        placa     = placa_map.get(sel_label, veiculos[0] if veiculos else "")

    with c1:
        condutor = st.selectbox(":material/person: Condutor", condutores or ["—"])

    with c2:
        produto  = st.selectbox(":material/local_gas_station: Produto/Combustível",
                     ["DIESEL S10","DIESEL S500","GASOLINA","ETANOL",
                      "ARLA 32","ÓLEO","FILTRO","PNEU","OUTRO"])

    qtd   = c1.number_input(":material/inventory_2: Quantidade (L)",   min_value=0.0, step=0.1,  format="%.2f")
    valor = c1.number_input(":material/payments: Valor Total (R$)", min_value=0.0, step=0.01, format="%.2f")
    hor   = c2.number_input(":material/speed: Horímetro / KM",   min_value=0.0, step=1.0,  format="%.1f")

    # Aviso (não bloqueia): horímetro menor que o lançamento anterior do veículo
    anterior = avisos.horimetro_anterior(placa, data_iso) if data_iso else None
    aviso_hor = avisos.aviso_horimetro(anterior, hor)
    with c2:
        if aviso_hor:
            st.warning(aviso_hor, icon=":material/speed:")
        elif anterior:
            st.caption(avisos.referencia_horimetro(anterior))

    categoria = identify_category(produto)
    st.info(f"Categoria detectada automaticamente: **{categoria}**")

    # ── Preço por litro ───────────────────────────────────────────
    if qtd > 0 and valor > 0:
        st.success(f"Preço por litro: **R$ {numero_br(valor / qtd, 3)}**", icon=":material/lightbulb:")

    # ── Botão registrar ───────────────────────────────────────────
    if st.button(":material/add_circle: FINALIZAR LANÇAMENTO", type="primary",
                  width="stretch"):
        if not data_iso:
            st.error(f"{data_erro or 'Data inválida. Use DD/MM/AAAA'}", icon=":material/warning:")
        elif qtd <= 0 and categoria == "ABASTECIMENTO":
            # Manutenção (filtro, pneu...) pode não ter litros
            st.error("Informe a quantidade em litros.", icon=":material/warning:")
        elif valor <= 0:
            st.error("Informe o valor total.", icon=":material/warning:")
        else:
            hv = f"MAN-{datetime.now().timestamp()}-{placa}"
            # Salva no banco (e fallback offline se falhar conexão)
            sucesso = False
            try:
                sucesso = db.inserir_registro(
                    data_iso, produto.upper(), condutor.upper(),
                    placa.upper(), "MANUAL", valor, qtd, hor,
                    categoria, "LANÇAMENTO MANUAL", hv)
            except Exception:
                sucesso = False

            if sucesso:
                # Guarda a mensagem para mostrar depois do rerun
                st.session_state["msg_registro_salvo"] = (
                    f":material/check_circle: Registro salvo!\n\n"
                    f":material/calendar_month: {data_exibicao}  |  :material/local_shipping: {placa}  |  "
                    f":material/local_gas_station: {produto}  |  :material/inventory_2: {numero_br(qtd, 2)} L  |  :material/payments: {fmt_brl(valor)}")
                if aviso_hor:
                    st.session_state["msg_registro_aviso"] = aviso_hor
                st.session_state["data_input"] = hoje_fmt
                st.session_state.pop("data_txt", None)
                st.rerun()
            else:
                # Se falhou por falta de conexão ou erro, armazena na fila offline do localStorage
                st.html(f"""
                <script>
                try {{
                    const registro = {{
                        data: "{data_iso}", produto: "{produto.upper()}", condutor: "{condutor.upper()}",
                        placa: "{placa.upper()}", origem: "MANUAL", valor: {valor}, quantidade: {qtd},
                        horimetro: {hor}, categoria: "{categoria}", arquivo: "LANÇAMENTO MANUAL OFFLINE", hash: "{hv}"
                    }};
                    let queue = JSON.parse(localStorage.getItem('kitagawa_offline_queue') || '[]');
                    queue.push(registro);
                    localStorage.setItem('kitagawa_offline_queue', JSON.stringify(queue));
                    alert("Sem conexão com o servidor. Lançamento salvo no celular offline e será enviado assim que voltar online!");
                }} catch(e) {{}}
                </script>
                """, unsafe_allow_javascript=True)
                st.warning("Sem conexão com a nuvem. Registro armazenado com segurança no dispositivo (modo offline) para envio automático ao reconectar.", icon=":material/cloud_off:")
