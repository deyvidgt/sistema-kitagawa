# 📋 Calculadora de Rescisão

> **📌 Em resumo:** calcula **quanto o funcionário tem a receber na saída**: saldo de salário, aviso prévio, 13º e férias proporcionais, férias vencidas (em dobro se passou do prazo), saldo do banco de horas, multa do FGTS, INSS e IRRF — para os 5 tipos de desligamento. Puxa os dados do cadastro ou aceita **valores digitados à mão** (para simular antes de decidir).
>
> **Quem usa:** RH / departamento pessoal e direção. **Onde fica:** menu **📋 Calculadora de Rescisão** (também chamada pelo botão **🧮 Calcular Rescisão** quando alguém é marcado como Demitido).

<!-- print -->

---

## Passo a passo

1. Em **Dados do funcionário**, escolha:
   - **Buscar do cadastro** → selecione o **👤 Funcionário** (salário e admissão vêm preenchidos, e o saldo do banco de horas é carregado sozinho); ou
   - **Informar manualmente** → digite o nome (para simulação).
2. Confira/preencha:
   - **💰 Salário Base**, **📅 Data de Admissão**, **📅 Data de Demissão**;
   - **⚖️ Tipo de Demissão** (tabela abaixo);
   - **⏱️ Saldo Banco de Horas (h)** — positivo = horas a pagar; negativo = horas a descontar;
   - **🏦 FGTS Acumulado (R$)** — saldo do extrato da Caixa (com 0 a multa não é calculada);
   - **🏖️ Períodos de férias já gozados** — vem sugerido pelas férias lançadas no sistema.
3. Clique em **🧮 Calcular Rescisão**.
4. Leia o resultado: **Tempo de Casa**, **Salário Base**, **Total Bruto**, a tabela **Verbas Rescisórias** (verba e valor), INSS, IRRF, FGTS e o líquido. Exporte a tabela pelos botões de exportação.

---

## Tipos de desligamento

| Tipo | Aviso prévio | 13º e férias prop. | Multa FGTS | Saque FGTS |
|---|---|---|---|---|
| **Sem justa causa** (empresa demite) | Indenizado, 30 dias + 3/ano (máx. 90) | Sim | **40%** | Sim |
| **Justa causa** (art. 482) | Não | Não (só férias vencidas) | Não | Não |
| **Pedido de demissão** | Não indenizado | Sim | Não | Não |
| **Acordo mútuo** (art. 484-A) | Metade | Sim | **20%** | 80% |
| **Culpa recíproca** (art. 484) | Metade | Metade | **20%** | Sim |

---

## O que o sistema faz sozinho

- Calcula o **aviso prévio proporcional** (Lei 12.506/2011).
- Conta **13º** por mês com 15 dias ou mais trabalhados.
- Separa **férias vencidas** (períodos completos não gozados) e paga **em dobro** as que passaram do prazo concessivo (CLT art. 137).
- Aplica as tabelas de **INSS** e **IRRF** vigentes (*📋 Tabelas Legais*).

> ⚠️ É uma **estimativa** com base no que foi informado. Médias de horas extras/comissões, acordos coletivos, pensão ou plano de saúde devem ser conferidos com a contabilidade antes da homologação.

---

## Perguntas comuns

**Qual a diferença para a aba Rescisão de *Pagamentos e Trabalhistas*?** Lá a rescisão é sempre de um funcionário do cadastro e gera o **Termo de Rescisão em PDF**. Aqui é a calculadora rápida, que também aceita simulação manual.

**A multa do FGTS veio zerada.** Informe o *FGTS Acumulado* (saldo do extrato).
