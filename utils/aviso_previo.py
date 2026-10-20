# -*- coding: utf-8 -*-
"""
aviso_previo.py — Aviso prévio e pedido de demissão em PDF, para assinar.

  • gerar_aviso_previo(nome, modalidade, data_aviso, ...) — os bytes do PDF
      "empregador_trabalhado" — a empresa dispensa e o funcionário cumpre 30 dias, com a
                                redução de jornada (rural: 1 dia de folga por semana —
                                Lei 5.889/73, art. 15; urbano: CLT art. 488); o acréscimo
                                da Lei 12.506/2011 é indenizado
      "empregador_indenizado" — a empresa dispensa e paga o aviso sem trabalho
      "pedido_demissao"       — carta do funcionário: cumpre, pede dispensa ou não cumpre
                                (desconto de 30 dias — CLT art. 487, §2º)
  • secao_aviso_previo(nome, motivo, key) — o formulário com Gerar, Baixar e Imprimir
    (tela de Desligamento)

O aviso conta a partir do dia seguinte ao da comunicação (Súmula 380 TST).
Sai com local e data, assinaturas do empregador e do empregado (com "ciente em") e
duas testemunhas, para o caso de recusa em assinar.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

try:
    from utils.documentos_rh import KitagawaPDF, _cpf, _dados_empresa, _dados_funcionario, _data, _local_data
except ImportError:
    from documentos_rh import KitagawaPDF, _cpf, _dados_empresa, _dados_funcionario, _data, _local_data

try:
    from utils.calculos_trabalhistas import calcular_aviso_previo
except ImportError:
    from calculos_trabalhistas import calcular_aviso_previo

logger = logging.getLogger(__name__)

MODALIDADES = {
    "empregador_indenizado": "Dispensa pela empresa — aviso indenizado",
    "empregador_trabalhado": "Dispensa pela empresa — aviso trabalhado",
    "pedido_demissao":       "Pedido de demissão do funcionário",
}

REDUCOES = {
    "rural": "Rural — 1 dia de folga por semana (Lei 5.889/73, art. 15)",
    "2h":    "Urbano — 2 horas a menos por dia (CLT art. 488)",
    "7dias": "Urbano — últimos 7 dias corridos de folga (CLT art. 488, parágrafo único)",
}

OPCOES_PEDIDO = {
    "cumprir":     "Vai cumprir os 30 dias de aviso",
    "dispensa":    "Pede para ser dispensado de cumprir o aviso",
    "nao_cumprir": "Não vai cumprir (ciente do desconto de 30 dias)",
}

_TEXTO_REDUCAO = {
    "rural": "Durante o aviso, terá 1 (um) dia de folga por semana, sem prejuízo do salário integral, "
             "para procurar novo emprego (Lei 5.889/73, art. 15), em dia combinado com a chefia.",
    "2h":    "Durante o aviso, sua jornada será reduzida em 2 (duas) horas diárias, sem prejuízo do "
             "salário integral (CLT art. 488).",
    "7dias": "Por sua opção, deixará de trabalhar nos últimos 7 (sete) dias corridos do aviso, sem "
             "prejuízo do salário integral (CLT art. 488, parágrafo único).",
}


def datas_aviso(data_aviso: date, dias_acrescimo: int = 0) -> dict:
    """Início e fim dos 30 dias (Súmula 380 TST: começa no dia seguinte) e o fim com o acréscimo."""
    inicio = data_aviso + timedelta(days=1)
    fim = data_aviso + timedelta(days=30)
    return {"inicio": inicio, "fim": fim, "projecao": fim + timedelta(days=dias_acrescimo)}


def gerar_aviso_previo(nome: str, modalidade: str, data_aviso: date, reducao: str = "rural",
                       opcao_pedido: str = "cumprir", observacao: str = "",
                       hoje: date | None = None) -> bytes:
    if modalidade not in MODALIDADES:
        raise ValueError(f"Modalidade de aviso desconhecida: {modalidade!r}")
    hoje = hoje or date.today()
    f = _dados_funcionario(nome) or {"nome": nome}
    empresa = _dados_empresa()
    nome_f = f.get("nome", nome)
    cpf = _cpf(f.get("cpf"))
    ident = nome_f + (f", CPF {cpf}" if cpf else "") + (f", na função de {f['funcao']}" if f.get("funcao") else "")
    admissao = _data(f.get("data_admissao"))
    acrescimo, total = 0, 30
    if admissao and admissao <= data_aviso:
        av = calcular_aviso_previo(0.0, admissao, referencia=data_aviso)
        acrescimo, total = av["dias_acrescimo"], av["dias_total"]
    d = datas_aviso(data_aviso, acrescimo)

    if modalidade == "pedido_demissao":
        titulo = "PEDIDO DE DEMISSÃO"
        paragrafos = [
            f"Eu, {ident}, admitido(a) em {admissao:%d/%m/%Y}," if admissao else f"Eu, {ident},",
        ]
        paragrafos[0] += (f" venho comunicar à {empresa['nome'] or 'empresa'} o meu pedido de demissão "
                          f"do emprego, a partir de {data_aviso:%d/%m/%Y}.")
        if opcao_pedido == "dispensa":
            paragrafos.append("Solicito a dispensa do cumprimento do aviso prévio. Se a empresa não concordar, "
                              f"cumprirei os 30 dias, de {d['inicio']:%d/%m/%Y} a {d['fim']:%d/%m/%Y}.")
        elif opcao_pedido == "nao_cumprir":
            paragrafos.append("Não cumprirei o aviso prévio e estou ciente de que o valor correspondente a 30 "
                              "(trinta) dias de salário será descontado das verbas rescisórias "
                              "(CLT art. 487, §2º).")
        else:
            paragrafos.append(f"Cumprirei o aviso prévio de 30 (trinta) dias, de {d['inicio']:%d/%m/%Y} a "
                              f"{d['fim']:%d/%m/%Y}, sendo este o meu último dia de trabalho.")
        paragrafos.append("Declaro que faço este pedido por livre e espontânea vontade.")
    else:
        indenizado = modalidade == "empregador_indenizado"
        titulo = "AVISO PRÉVIO DO EMPREGADOR — " + ("INDENIZADO" if indenizado else "TRABALHADO")
        paragrafos = [f"Ao(À) Sr.(a) {ident}" + (f", admitido(a) em {admissao:%d/%m/%Y}." if admissao else ".")]
        if indenizado:
            projecao = data_aviso + timedelta(days=total)
            paragrafos += [
                f"Comunicamos que, a partir de {data_aviso:%d/%m/%Y}, V.Sa. está dispensado(a) do trabalho, "
                f"sem justa causa, e não precisará cumprir o aviso prévio de {total} dias, que será "
                "indenizado (CLT art. 487, §1º; Lei 12.506/2011).",
                f"Para todos os efeitos legais, o contrato de trabalho se estende até {projecao:%d/%m/%Y} "
                "(projeção do aviso prévio).",
                f"As verbas rescisórias serão pagas até {data_aviso + timedelta(days=10):%d/%m/%Y} "
                "(CLT art. 477, §6º).",
            ]
        else:
            paragrafos += [
                f"Comunicamos que, por não mais convirem os seus serviços, o seu contrato de trabalho será "
                f"rescindido sem justa causa. V.Sa. cumprirá o aviso prévio de 30 (trinta) dias, de "
                f"{d['inicio']:%d/%m/%Y} a {d['fim']:%d/%m/%Y}, último dia de trabalho.",
                _TEXTO_REDUCAO.get(reducao, _TEXTO_REDUCAO["rural"]),
            ]
            if acrescimo:
                paragrafos.append(
                    f"Pelo tempo de serviço, V.Sa. tem direito a mais {acrescimo} dias de aviso (Lei 12.506/2011), "
                    f"que serão indenizados, projetando o contrato até {d['projecao']:%d/%m/%Y}.")
            paragrafos.append(f"As verbas rescisórias serão pagas até {d['fim'] + timedelta(days=10):%d/%m/%Y} "
                              "(CLT art. 477, §6º).")
        paragrafos.append("Compareça ao exame médico demissional na data que lhe for informada (NR-7).")
    if observacao.strip():
        paragrafos.append(f"Observação: {observacao.strip()}")

    pdf = KitagawaPDF(titulo=titulo, subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 11)
    for p in paragrafos:
        pdf.multi_cell(0, 6.5, pdf._safe(p), align="J")
        pdf.ln(2)
    pdf.ln(2)
    _local_data(pdf, empresa, hoje)
    if pdf.get_y() > pdf.h - 105:  # assinaturas + testemunhas não cabem: próxima página
        pdf.add_page()
    _assinaturas(pdf, empresa["nome"] or "Empregador", nome_f, modalidade == "pedido_demissao")
    return bytes(pdf.output())


def _linha_assinatura(pdf, x: float, y: float, nome: str, papel: str) -> None:
    pdf.line(x, y, x + 80, y)
    pdf.set_xy(x, y + 1)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(80, 5, pdf._safe(nome), align="C")
    pdf.set_xy(x, y + 6)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(80, 4, pdf._safe(papel), align="C")


def _assinaturas(pdf, empresa: str, nome: str, pedido: bool) -> None:
    pdf.ln(18)
    y = pdf.get_y()
    _linha_assinatura(pdf, 15, y, empresa, "Empregador" + (" — de acordo" if pedido else ""))
    _linha_assinatura(pdf, pdf.w - 95, y, nome, "Empregado(a)")
    # Quem recebe o aviso dá a ciência: no pedido, a empresa; na dispensa, o empregado
    pdf.set_xy(15 if pedido else pdf.w - 95, y + 12)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(80, 4, pdf._safe(("Recebido em" if pedido else "Ciente em") + " ____/____/________"), align="C")
    pdf.set_y(y + 20)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Testemunhas", ln=True)
    if not pedido:
        pdf.set_font("Helvetica", "I", 8)
        pdf.multi_cell(0, 4, pdf._safe("Em caso de recusa do(a) empregado(a) em assinar, as testemunhas atestam que "
                                       "este aviso lhe foi lido e entregue."))
    pdf.ln(14)
    y = pdf.get_y()
    for n, x in ((1, 15), (2, pdf.w - 95)):
        pdf.line(x, y, x + 80, y)
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_xy(x, y + 1)
        pdf.cell(80, 4, pdf._safe(f"Testemunha {n}"), align="C")
        pdf.set_font("Helvetica", "", 8)
        pdf.set_xy(x, y + 5)
        pdf.cell(80, 4, pdf._safe("Nome: ______________________________"))
        pdf.set_xy(x, y + 10)
        pdf.cell(80, 4, pdf._safe("CPF: _______________________________"))
    pdf.set_y(y + 16)


# Motivo escolhido no Desligamento → modalidade sugerida
_MODALIDADE_DO_MOTIVO = {"Pedido de Demissão": "pedido_demissao"}


def secao_aviso_previo(nome: str, motivo: str = "", key: str = "avp") -> None:
    """Formulário do aviso prévio: Gerar, ⬇️ Baixar e 🖨️ Imprimir."""
    import streamlit as st
    try:
        from utils.download_utils import botao_imprimir_pdf
    except ImportError:
        from download_utils import botao_imprimir_pdf

    mods = list(MODALIDADES)
    sugerida = _MODALIDADE_DO_MOTIVO.get(motivo, "empregador_indenizado")
    c1, c2 = st.columns(2)
    modalidade = c1.selectbox("Tipo de aviso", mods, index=mods.index(sugerida),
                              format_func=MODALIDADES.get, key=f"{key}_mod")
    data_aviso = c2.date_input("Data da comunicação", value=date.today(), format="DD/MM/YYYY",
                               key=f"{key}_data", help="O aviso começa a contar no dia seguinte (Súmula 380 TST).")
    reducao, opcao = "rural", "cumprir"
    if modalidade == "empregador_trabalhado":
        reducao = st.radio("Redução da jornada durante o aviso", list(REDUCOES), format_func=REDUCOES.get,
                           key=f"{key}_red")
        d = datas_aviso(data_aviso)
        st.caption(f"Cumpre de **{d['inicio']:%d/%m/%Y}** a **{d['fim']:%d/%m/%Y}**. Use esse último dia "
                   "como data de demissão na Calculadora, com o aviso **Trabalhado**.")
    elif modalidade == "pedido_demissao":
        opcao = st.radio("O funcionário", list(OPCOES_PEDIDO), format_func=OPCOES_PEDIDO.get, key=f"{key}_op")
    obs = st.text_input("Observação (opcional)", key=f"{key}_obs")

    chave = f"_{key}_pdf"
    escolhas = (nome, modalidade, data_aviso, reducao, opcao, obs)
    if st.button("📄 Gerar aviso prévio (PDF)", key=f"{key}_gerar", type="primary"):
        try:
            st.session_state[chave] = (escolhas, gerar_aviso_previo(nome, modalidade, data_aviso, reducao, opcao, obs))
        except Exception as e:
            logger.warning("aviso_previo: %s", e)
            st.error(f"❌ Não foi possível gerar o aviso. Motivo: {e}")
    gerado = st.session_state.get(chave)
    if gerado and gerado[0] == escolhas:  # mudou algo depois de gerar: gera de novo
        base = "".join(ch if ch.isalnum() else "_" for ch in nome).strip("_")
        st.download_button("⬇️ Baixar aviso prévio (PDF)", data=gerado[1], mime="application/pdf",
                           file_name=f"Aviso_previo_{base}.pdf", key=f"{key}_baixar")
        botao_imprimir_pdf(gerado[1])
        st.caption("Imprima em 2 vias: uma fica com o funcionário. Se ele se recusar a assinar, "
                   "colha a assinatura das duas testemunhas.")
