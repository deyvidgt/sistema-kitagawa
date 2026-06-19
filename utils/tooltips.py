# -*- coding: utf-8 -*-
"""
utils/tooltips.py
==================
Dicionário central de tooltips explicativos para campos do sistema.

Uso:
    from utils.tooltips import tip, TIPS
    st.text_input("CBO", help=tip("cbo"))
    st.selectbox("Escala", opcoes, help=tip("tipo_escala"))
"""
from __future__ import annotations

# ── Dicionário central ────────────────────────────────────────────────────────
TIPS: dict[str, str] = {

    # ── Dados cadastrais ──────────────────────────────────────────────────────
    "nome": (
        "Nome completo conforme consta na CTPS e documentos pessoais. "
        "Use letras maiúsculas sem abreviações."
    ),
    "cpf": (
        "CPF do colaborador — 11 dígitos, apenas números. "
        "Armazenado de forma criptografada (LGPD art. 11). "
        "Obrigatório para eSocial, CAGED e RAIS."
    ),
    "rg": (
        "Número do RG (Registro Geral / Carteira de Identidade). "
        "Informe apenas os números, sem pontos ou traços."
    ),
    "pis": (
        "PIS (trabalhador com carteira assinada) ou "
        "NIT (contribuinte individual / MEI). "
        "11 dígitos — encontrado no cartão cidadão ou extrato do CAGED."
    ),
    "ctps": (
        "Número da Carteira de Trabalho e Previdência Social. "
        "Obrigatório para registro do vínculo empregatício. "
        "Na CTPS digital, use o número do CPF."
    ),
    "ctps_serie": (
        "Série da CTPS, geralmente 3 dígitos impressos "
        "abaixo do número da carteira física."
    ),
    "titulo_eleitor": (
        "Número do título de eleitor — 12 dígitos. "
        "Opcional, mas necessário para alguns benefícios e declarações."
    ),
    "grau_instrucao": (
        "Nível de escolaridade mais alto concluído. "
        "Exigido pelo eSocial (tabela 29) e utilizado na RAIS."
    ),
    "estado_civil": (
        "Estado civil do colaborador. "
        "Afeta o cálculo do IRRF (dedução por dependente) "
        "e alguns benefícios previdenciários."
    ),

    # ── Contrato e salário ────────────────────────────────────────────────────
    "funcao": (
        "Cargo ou função conforme consta ou constará na CTPS. "
        "Use a denominação correta do CBO quando possível."
    ),
    "cbo": (
        "Código Brasileiro de Ocupações — 7 dígitos. "
        "Obrigatório no eSocial e RAIS. "
        "Ex: 6220-10 (Trabalhador Agropecuário), "
        "5143-20 (Vigia / Vigilante). "
        "Consulte: cbo.mte.gov.br"
    ),
    "salario_base": (
        "Salário mensal bruto acordado em contrato. "
        "Para Diarista: informe o valor de 1 dia de trabalho. "
        "Para Por Hora: informe o valor de 1 hora. "
        "Não inclui extras, adicionais ou descontos."
    ),
    "tipo_salario": (
        "Define como o salário é calculado:\n"
        "• Mensal: valor fixo por mês\n"
        "• Diarista: valor por dia trabalhado\n"
        "• Por Hora: valor por hora trabalhada\n"
        "Impacta o cálculo do holerite e das horas extras."
    ),
    "data_admissao": (
        "Data de início do vínculo empregatício — "
        "primeiro dia de trabalho registrado. "
        "Base para cálculo de: tempo de serviço, aviso prévio, "
        "13º proporcional e período aquisitivo de férias."
    ),
    "data_demissao": (
        "Data de encerramento do contrato de trabalho. "
        "Preencher apenas ao desligar o colaborador. "
        "Usada para calcular rescisão, aviso prévio e verbas proporcionais."
    ),
    "tipo_contrato": (
        "CLT (indeterminado): contrato sem prazo de término.\n"
        "Experiência: prazo determinado de até 45 dias, "
        "prorrogável por mais 45 (máx. 90 dias — CLT art. 445).\n"
        "Após o prazo, converte automaticamente em CLT."
    ),
    "data_fim_experiencia": (
        "Data de término do contrato de experiência. "
        "O sistema alerta 7 dias antes para você decidir: "
        "efetivar, prorrogar ou desligar."
    ),

    # ── Escala e jornada ──────────────────────────────────────────────────────
    "tipo_escala": (
        "Ciclo de trabalho e folgas do colaborador:\n"
        "• 5x2: trabalha seg a sex, folga sáb e dom\n"
        "• ADM: igual ao 5x2, para cargos administrativos\n"
        "• 6x1: 6 dias trabalhando, 1 dia de folga (rotativo)\n"
        "• 4x2: 4 dias trabalhando, 2 de folga\n"
        "• 12x36: 12h trabalhando, 36h de folga\n"
        "• 24x48: 24h trabalhando, 48h de folga\n"
        "Impacta: horas extras, adicional noturno e banco de horas."
    ),
    "data_inicio_ciclo": (
        "Data de referência para escalas cíclicas (6x1, 4x2, 12x36). "
        "Define qual dia do ciclo corresponde a hoje. "
        "Para 5x2 e ADM, não é necessário."
    ),
    "turno": (
        "Turno principal de trabalho:\n"
        "• T.A: Turno A (geralmente manhã)\n"
        "• T.B: Turno B (tarde/noite)\n"
        "• ADM: Administrativo (horário comercial)\n"
        "Usado para filtros nos relatórios e escala."
    ),
    "horario_trabalho": (
        "Horário padrão de entrada e saída — ex: '07:30 às 17:30'. "
        "Aparece no holerite e nos relatórios. "
        "Não afeta o cálculo automático do ponto eletrônico."
    ),

    # ── Ponto e registros ─────────────────────────────────────────────────────
    "entrada": (
        "Horário de chegada ao trabalho. "
        "O sistema calcula automaticamente atrasos, "
        "horas extras e adicional noturno a partir deste campo."
    ),
    "saida": (
        "Horário de saída do trabalho. "
        "Junto com a entrada e o almoço, determina "
        "o total de horas trabalhadas no dia."
    ),
    "almoco_ida": (
        "Horário de início do intervalo de almoço. "
        "A CLT (art. 71) exige mínimo 1h para jornadas acima de 6h. "
        "Se não preenchido, o sistema desconta 1h automaticamente."
    ),
    "almoco_retorno": (
        "Horário de retorno do intervalo de almoço. "
        "Junto com a ida, calcula o tempo real de intervalo."
    ),
    "observacao_ponto": (
        "Campo livre para justificar alterações no ponto: "
        "'Atestado médico', 'Saída antecipada autorizada', "
        "'Esqueceu de bater saída'. "
        "Fica no histórico de auditoria."
    ),

    # ── Banco de horas ────────────────────────────────────────────────────────
    "saldo_inicial_bh": (
        "Saldo de banco de horas existente antes do sistema. "
        "Use para migrar dados de planilha antiga. "
        "Positivo = horas a receber. Negativo = horas devendo."
    ),
    "limite_banco_horas": (
        "Limite máximo de horas acumuladas permitido (CLT art. 59). "
        "Horas acima do limite devem ser pagas ou compensadas. "
        "O padrão legal é 10h por dia e limitado por acordo coletivo."
    ),

    # ── Ocorrências ───────────────────────────────────────────────────────────
    "tipo_ocorrencia": (
        "Tipo de medida disciplinar:\n"
        "• Advertência Verbal: primeiro aviso (sem registro formal)\n"
        "• Advertência Escrita: segundo passo — gera documento\n"
        "• Suspensão: afastamento sem pagamento (CLT art. 474, máx. 30 dias)\n"
        "• Justa Causa: demissão sem direito a aviso/multa FGTS\n"
        "Três advertências podem embasar uma suspensão."
    ),
    "artigo_violado": (
        "Artigo da CLT ou do regulamento interno que embasa a ocorrência. "
        "Ex: CLT art. 482 (justa causa), art. 165 (estabilidade). "
        "Importante para validar a medida em eventual ação trabalhista."
    ),
    "dias_suspensao": (
        "Número de dias corridos de suspensão. "
        "Máximo legal: 30 dias (CLT art. 474). "
        "Suspensões de 1 a 3 dias são as mais comuns na prática."
    ),
    "testemunhas": (
        "Nome(s) das testemunhas presentes na entrega da advertência. "
        "Recomendado ter ao menos 1 testemunha — "
        "válido mesmo se o funcionário se recusar a assinar."
    ),

    # ── Atestados ─────────────────────────────────────────────────────────────
    "cid": (
        "Código Internacional de Doenças (CID-10). "
        "Ex: J00 (resfriado comum), M54 (dor nas costas), "
        "Z00 (exame de rotina). "
        "Obrigatório em atestados para afastamento ao INSS."
    ),
    "dias_atestado": (
        "Número de dias de afastamento indicados pelo médico. "
        "Até 15 dias: empresa paga. "
        "A partir do 16º dia: INSS assume (auxílio-doença)."
    ),
    "tipo_atestado": (
        "Tipo de afastamento médico:\n"
        "• Médico: consulta/tratamento (até 15 dias, pago pela empresa)\n"
        "• Odontológico: até 1 dia por convenção coletiva\n"
        "• Acidente de Trabalho: CAT obrigatória, FGTS continua recolhendo\n"
        "• Hospitalar: internação — geralmente acima de 15 dias"
    ),

    # ── Férias ────────────────────────────────────────────────────────────────
    "periodo_aquisitivo": (
        "Período de 12 meses de trabalho que gera direito a férias. "
        "O colaborador precisa completar 12 meses para ter direito "
        "a 30 dias de férias (CLT art. 130)."
    ),
    "dias_ferias": (
        "Quantidade de dias de férias a gozar. "
        "Máximo 30 dias. Mínimo 14 dias (pode fracionar em até 3 períodos — "
        "CLT art. 134 §1º, desde que um período tenha no mínimo 14 dias)."
    ),
    "abono_ferias": (
        "O colaborador pode vender até 1/3 das férias (10 dias) "
        "e receber em dinheiro — CLT art. 143. "
        "O pagamento deve ser feito 2 dias antes das férias."
    ),

    # ── EPI ───────────────────────────────────────────────────────────────────
    "ca_numero": (
        "Número do Certificado de Aprovação do EPI — emitido pelo MTE. "
        "Obrigatório para EPIs vendidos no Brasil (NR-6). "
        "Consulte: consultaca.mte.gov.br"
    ),
    "vida_util_epi": (
        "Prazo de vida útil do EPI em meses — conforme fabricante. "
        "O sistema alerta quando está próximo do vencimento "
        "para renovação preventiva."
    ),

    # ── Financeiro ────────────────────────────────────────────────────────────
    "inss": (
        "Desconto previdenciário obrigatório — tabela progressiva 2026:\n"
        "• Até R$ 1.412,00: 7,5%\n"
        "• R$ 1.412,01 a R$ 2.666,68: 9%\n"
        "• R$ 2.666,69 a R$ 4.000,03: 12%\n"
        "• R$ 4.000,04 a R$ 7.786,02: 14%\n"
        "Calculado sobre o salário bruto (sistema progressivo)."
    ),
    "irrf": (
        "Imposto de Renda Retido na Fonte — tabela 2026:\n"
        "• Até R$ 2.824,00: isento\n"
        "• R$ 2.824,01 a R$ 3.751,05: 7,5%\n"
        "• R$ 3.751,06 a R$ 4.664,68: 15%\n"
        "• R$ 4.664,69 a R$ 6.101,06: 22,5%\n"
        "• Acima de R$ 6.101,06: 27,5%\n"
        "Calculado sobre salário bruto menos INSS e dependentes."
    ),
    "fgts": (
        "Fundo de Garantia por Tempo de Serviço — 8% do salário bruto. "
        "Pago pelo empregador mensalmente à Caixa Econômica. "
        "Em demissão sem justa causa: multa de 40% sobre o saldo."
    ),

    # ── Segurança do trabalho ─────────────────────────────────────────────────
    "agente_nocivo": (
        "Exposição a agentes físicos (ruído, calor, vibração), "
        "químicos (agrotóxicos, solventes) ou biológicos (vírus, fungos). "
        "Exige laudo PPRA/PGR e gera direito à aposentadoria especial."
    ),
    "aso_tipo": (
        "Tipo de Atestado de Saúde Ocupacional:\n"
        "• Admissional: antes de iniciar o trabalho\n"
        "• Periódico: conforme prazo da NR-7 (anual ou bianual)\n"
        "• Retorno ao Trabalho: após afastamento >30 dias\n"
        "• Mudança de Função: ao mudar de cargo/setor\n"
        "• Demissional: no desligamento"
    ),

    # ── Configurações ─────────────────────────────────────────────────────────
    "session_ttl": (
        "Tempo máximo de inatividade antes de pedir novo login. "
        "Menos horas = mais segurança. "
        "Recomendado: 8h para uso em horário comercial, "
        "4h para sistemas compartilhados."
    ),
    "salario_minimo": (
        "Salário mínimo nacional vigente. "
        "Base para cálculo de piso salarial, férias, 13º e rescisão. "
        "Atualize sempre que o governo publicar novo valor."
    ),

    # ── Médico / ASO ─────────────────────────────────────────────────────────
    "cid": (
        "Código Internacional de Doenças (CID-10). Formato: letra + 2 dígitos + ponto + dígito. "
        "Ex.: J11.1 (gripe), M54.5 (lombalgia), Z00.0 (exame de rotina). "
        "Consultável em: cid10.com.br"
    ),
    "crm": (
        "Número do Conselho Regional de Medicina do médico emitente. "
        "Formato: número + UF. Ex.: 12345/MG. "
        "Pode ser verificado em portal.cfm.org.br."
    ),
    "tipo_aso": (
        "Tipo do Atestado de Saúde Ocupacional (NR-7 / PCMSO):\n"
        "• Admissional: antes do início das atividades\n"
        "• Periódico: conforme periodicidade do PCMSO\n"
        "• Demissional: até 90 dias antes da demissão\n"
        "• Retorno ao Trabalho: após afastamento ≥ 30 dias\n"
        "• Mudança de Função: quando há exposição a novos riscos"
    ),
    "dias_afastamento": (
        "Total de dias corridos de afastamento, incluindo fins de semana. "
        "A partir de 3 dias consecutivos, é necessário apresentar o atestado. "
        "A partir de 15 dias, o funcionário passa ao INSS (auxílio-doença)."
    ),

    # ── Financeiro / Trabalhista ──────────────────────────────────────────────
    "salario_base": (
        "Remuneração fixa mensal, sem incluir adicionais, horas extras ou benefícios. "
        "Base para cálculo de INSS, IRRF, FGTS, férias, 13° e rescisão. "
        "Deve ser igual ou superior ao piso da categoria e ao salário mínimo."
    ),
    "fgts": (
        "Fundo de Garantia do Tempo de Serviço — 8% do salário bruto mensal. "
        "Depositado pelo empregador na Caixa Econômica Federal. "
        "Em demissão sem justa causa, acrescenta-se multa de 40% sobre o saldo."
    ),
    "hora_extra_50": (
        "Horas trabalhadas além da jornada contratual em dia útil. "
        "Valor: hora normal × 1,50 (CLT art. 59). "
        "Banco de horas pode substituir o pagamento se houver acordo coletivo."
    ),
    "hora_extra_100": (
        "Horas trabalhadas em domingo ou feriado. "
        "Valor: hora normal × 2,00 (CLT art. 59, §1º). "
        "Escalas 12x36 têm regime especial — verificar convenção coletiva."
    ),
    "adicional_noturno": (
        "Adicional de 20% sobre a hora normal para trabalho entre 22h e 05h. "
        "Para atividade rural (NR-31): das 20h às 04h. "
        "A hora noturna é computada como 52min 30seg (CLT art. 73, §1º)."
    ),
    "dsr": (
        "Descanso Semanal Remunerado — folga semanal paga (Lei 605/1949). "
        "Para quem recebe por hora, o DSR é calculado proporcionalmente "
        "às horas extras da semana."
    ),

    # ── EPI ──────────────────────────────────────────────────────────────────
    "ca_epi": (
        "Certificado de Aprovação emitido pelo MTE para cada EPI. "
        "Obrigatório conforme NR-6. Verifique se o CA não está cancelado em: "
        "sit.trabalho.gov.br/certificacao"
    ),
    "validade_epi": (
        "Data de validade do EPI conforme CA do fabricante. "
        "EPIs vencidos não oferecem proteção legal nem técnica. "
        "O sistema emite alerta 30 dias antes do vencimento."
    ),

    # ── Cursos NR ─────────────────────────────────────────────────────────────
    "nr_tipo": (
        "Norma Regulamentadora da qual o curso é obrigatório:\n"
        "NR-01 GRO, NR-06 EPI, NR-07 PCMSO, NR-11 Elevadores,\n"
        "NR-12 Máquinas, NR-17 Ergonomia, NR-31 Rural, NR-35 Altura."
    ),
    "carga_horaria_nr": (
        "Carga horária mínima exigida pela NR para o curso ser válido. "
        "Cursos com carga inferior à mínima legal não geram habilitação. "
        "Verifique o Anexo da NR específica para a atividade."
    ),

    # ── QR Ponto ─────────────────────────────────────────────────────────────
    "qr_tolerancia": (
        "Margem em minutos aceita para registros próximos ao horário previsto. "
        "Ex.: tolerância de 5 min → entrada às 08h05 é considerada pontual. "
        "CLT art. 58, §1º: tolerância máxima de 5 minutos por registro."
    ),

    # ── CNH ──────────────────────────────────────────────────────────────────
    "cnh_numero": (
        "Número da Carteira Nacional de Habilitação (18 dígitos). "
        "Obrigatório para funções que exigem condução de veículos. "
        "Consulte o registro em detran.ms.gov.br ou portal similar."
    ),
    "cnh_categoria": (
        "Categorias da CNH e veículos permitidos:\n"
        "• A: motos e similares\n"
        "• B: automóveis e caminhonetes (até 3.500 kg)\n"
        "• C: caminhões (acima de 3.500 kg)\n"
        "• D: ônibus e vans com mais de 8 passageiros\n"
        "• E: combinações de veículos (bitrens, carretas)\n"
        "Para equipamentos agrícolas (tratores, colheitadeiras): "
        "verifique exigência no CONTRAN — geralmente categoria B ou superior."
    ),
    "cnh_vencimento": (
        "Data de expiração da CNH. "
        "Após o vencimento, o motorista não pode conduzir veículos. "
        "O sistema emite alerta 90 dias antes para dar tempo de renovar. "
        "Renovação: DETRAN local, com exame médico e toxicológico (C/D/E)."
    ),
    "cnh_primeiro_habilitacao": (
        "Data do primeiro registro de habilitação. "
        "Utilizada para calcular o tempo de habilitação — "
        "exigido em concursos, certidões e contratos com requisito de experiência."
    ),

    # ── Ordem de Serviço ─────────────────────────────────────────────────────
    "os_tipo": (
        "Tipo da Ordem de Serviço conforme NR-1 e NR-31:\n"
        "• Admissional: entregue na contratação (NR-1 item 1.7)\n"
        "• Anual: revisão periódica obrigatória\n"
        "• Por Função: específica para mudança de cargo ou setor\n"
        "• Emergência: para atividades de risco eventual\n"
        "A OS deve conter: riscos da função, EPIs obrigatórios e primeiros socorros."
    ),
    "os_periodicidade": (
        "Periodicidade de revisão da Ordem de Serviço. "
        "NR-1 exige revisão sempre que ocorrer alteração nas condições de trabalho, "
        "acidente ou mudança de função. "
        "Boa prática: revisão anual mesmo sem mudanças."
    ),
    "os_assinatura": (
        "Assinatura do colaborador comprova que recebeu e entendeu a OS. "
        "Guarde uma via assinada — é documento essencial em fiscalizações "
        "do MTE e no caso de acidente de trabalho (NR-1 item 1.7.4)."
    ),

    # ── Guia FGTS ────────────────────────────────────────────────────────────
    "fgts_competencia": (
        "Mês de referência do recolhimento — formato MM/AAAA. "
        "O FGTS é recolhido até o dia 7 do mês seguinte à competência. "
        "Ex.: competência Junho → pagar até 07 de Julho."
    ),
    "fgts_codigo_recolhimento": (
        "Código que identifica o tipo de recolhimento no FGTS Digital:\n"
        "• 115: recolhimento mensal normal\n"
        "• 635: rescisão sem justa causa (multa 40%)\n"
        "• 655: rescisão por justa causa (sem multa)\n"
        "• 145: aviso prévio indenizado\n"
        "Consulte a tabela completa em fgts.caixa.gov.br"
    ),
    "fgts_digital": (
        "Desde março de 2024, o FGTS é recolhido pelo FGTS Digital "
        "(substituiu a GFIP/SEFIP). "
        "O cálculo é baseado nas informações enviadas ao eSocial. "
        "Acesse: fgts.caixa.gov.br → Empresas → FGTS Digital."
    ),
    "fgts_multa": (
        "Multa rescisória sobre o saldo do FGTS:\n"
        "• 40% em demissão sem justa causa (pago pelo empregador)\n"
        "• 20% em rescisão por acordo mútuo (Lei 13.467/2017 art. 484-A)\n"
        "• 0% em pedido de demissão ou justa causa\n"
        "Base de cálculo: todos os depósitos realizados durante o contrato."
    ),
}


def tip(chave: str, sufixo: str = "") -> str:
    """Retorna o tooltip de um campo pelo nome da chave.

    Args:
        chave:  Identificador do campo (ex: "cpf", "tipo_escala").
        sufixo: Texto adicional a concatenar ao final (opcional).

    Returns:
        String com o texto de ajuda, ou string vazia se não encontrado.
    """
    texto = TIPS.get(chave.lower().strip(), "")
    if sufixo and texto:
        return texto + "\n\n" + sufixo
    return texto or sufixo


def tip_obrigatorio(chave: str) -> str:
    """Retorna o tooltip com aviso de campo obrigatório."""
    base = tip(chave)
    aviso = "⚠️ Campo obrigatório."
    return base + ("\n\n" + aviso if base else aviso)


def listar_chaves() -> list[str]:
    """Lista todas as chaves de tooltip disponíveis."""
    return sorted(TIPS.keys())
