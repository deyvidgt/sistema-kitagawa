# 📋 Calculadora de Rescisão

> **📌 Em resumo:** calcula **quanto o funcionário tem a receber na saída**: saldo de salário, aviso prévio, 13º e férias proporcionais, férias vencidas (em dobro se passou do prazo), saldo do banco de horas, multa do FGTS, INSS e IRRF — para os 8 tipos de desligamento, inclusive **fim de contrato a prazo e de safra**. Puxa os dados do cadastro ou aceita **valores digitados à mão** (para simular antes de decidir), **avisa se o funcionário tem estabilidade** na data da demissão gera o **TRCT** para assinatura e guarda a rescisão com o **prazo de 10 dias** para pagar.
>
> **Quem usa:** RH / departamento pessoal e direção. **Onde fica:** menu **📋 Calculadora de Rescisão** (também aberta pelo **🚪 Desligamento**, já com o funcionário, a data e o tipo).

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
   - **🏖️ Períodos de férias já gozados** — vem sugerido pelas férias lançadas no sistema;
   - **📣 Aviso prévio** — aparece na demissão sem justa causa e no pedido de demissão (veja abaixo);
   - **📅 Término previsto do contrato** — na rescisão antecipada de contrato a prazo;
   - **🎄 1ª parcela do 13º já paga** — se a demissão é depois do pagamento da 1ª parcela (até 30/11);
   - **💵 Vales e adiantamentos do mês** — já vem com os vales lançados em *💵 Adiantamentos e Vales* no mês da demissão.
3. Clique em **🧮 Calcular Rescisão**.
4. Leia o resultado: **Tempo de Casa**, **Salário Base**, **Total Bruto**, a tabela **Verbas Rescisórias** (verba e valor), INSS, IRRF, FGTS e o líquido. Exporte a tabela pelos botões de exportação.
5. Em **📄 Termo de Rescisão (TRCT)**, clique em **⬇️ Gerar TRCT para assinatura** ou em **🖨️ Imprimir**. Imprima em 2 vias: uma fica com o trabalhador.
6. Clique em **💾 Registrar esta rescisão** (só com funcionário do cadastro) para acompanhar o pagamento na aba **📜 Rescisões registradas**.

---

## 📣 Aviso prévio

| Situação | Opções | O que acontece |
|---|---|---|
| **Sem justa causa** | **Indenizado** | A empresa paga todos os dias do aviso (30 + 3 por ano, até 90) e o contrato se projeta por esses dias (13º e férias contam até lá). |
| | **Trabalhado** | O funcionário trabalha 30 dias; o **acréscimo** da Lei 12.506 (3 dias por ano) é indenizado e projetado. Use como **data de demissão o último dia do aviso**. No rural, ele tem **1 dia de folga por semana** durante o aviso (Lei 5.889/73, art. 15); na cidade, 2 horas a menos por dia ou 7 dias corridos (CLT art. 488). |
| **Pedido de demissão** | **Cumprido** | Trabalha os 30 dias (a proporcionalidade só vale a favor do funcionário). |
| | **Dispensado pela empresa** | A empresa abre mão: nada a pagar nem a descontar. |
| | **Não cumprido** | Desconta 30 dias de salário (CLT art. 487, §2º). |

O documento do aviso (para o funcionário assinar) sai no **🚪 Desligamento**, passo **1️⃣ Aviso prévio**.

---

## 📜 Rescisões registradas

A segunda aba lista as rescisões guardadas, com o **líquido**, o **prazo de pagamento** (10 dias da demissão — CLT art. 477, §6º) e a situação: 🟡 faltam N dias · 🔴 atrasada (multa de **um salário**, art. 477, §8º) · ✅ paga no prazo · 🟠 paga com atraso.

Escolha uma para **✅ Marcar como paga** (com a data) ou emitir o **TRCT** de novo (⬇️ ou 🖨️). Em **✏️ Corrigir ou excluir uma rescisão registrada** você ajusta a data do pagamento, põe uma observação ou exclui.

---

## 📄 TRCT (Termo de Rescisão do Contrato de Trabalho)

Uma página com empregador, trabalhador (CPF, PIS, CTPS, função), contrato (causa, admissão, afastamento, como foi o aviso prévio, término previsto), as verbas, os descontos (INSS, IRRF, aviso não cumprido, 1ª parcela do 13º, vales) e o **valor líquido**, mais as assinaturas do empregador e do trabalhador. O **FGTS do mês e a multa** saem como nota à parte: vão para a conta vinculada e **não** entram no líquido.

> O pagamento deve sair em até **10 dias** do fim do contrato (CLT art. 477, §6º) — o TRCT mostra a data. A aba *Rescisão* de *💰 Pagamentos e Trabalhistas* gera o mesmo TRCT.

---

## 🛡️ Aviso de estabilidade

Se o funcionário escolhido do cadastro está em **estabilidade provisória** na data da demissão, aparece um aviso acima do resultado, com a data até quando ela vale:

| Situação | Estável até | Base legal |
|---|---|---|
| **Gestante** (registrada como *Gestação confirmada* em Afastamentos) | 5 meses após o parto previsto | ADCT art. 10, II, b |
| **Licença-maternidade ou adoção** | 5 meses após o início da licença | ADCT art. 10, II, b; CLT art. 391-A |
| **Acidente de trabalho (B91)** | Enquanto afastado e 12 meses após a alta | Lei 8.213/91 art. 118 |

- 🛑 **Vermelho** em demissão sem justa causa, acordo ou culpa recíproca — demitir agora pode gerar **reintegração ou indenização de todo o período**.
- ⚠️ **Amarelo** em justa causa (a estabilidade não protege contra falta grave, mas ela precisa estar bem documentada) e em pedido de demissão (de empregado estável só vale com **assistência do sindicato** — CLT art. 500).

> O aviso depende do que está lançado em *📋 Afastamentos*. Registre a gravidez assim que souber.

---

## Tipos de desligamento

| Tipo | Aviso prévio | 13º e férias prop. | Multa FGTS | Saque FGTS |
|---|---|---|---|---|
| **Sem justa causa** (empresa demite) | Indenizado ou trabalhado, 30 dias + 3/ano (máx. 90) | Sim | **40%** | Sim |
| **Justa causa** (art. 482) | Não | Não (só férias vencidas) | Não | Não |
| **Pedido de demissão** | Cumprido, dispensado ou descontado (30 dias) | Sim | Não | Não |
| **Acordo mútuo** (art. 484-A) | Metade | Sim | **20%** | 80% |
| **Culpa recíproca** (art. 484) | Metade | Metade | **20%** | Sim |
| **Término do contrato a prazo** (experiência, determinado, safra) | Não | Sim | Não | Sim |
| **Rescisão antecipada pelo empregador** (art. 479) | Não — paga a **metade dos dias que faltavam** | Sim | **40%** | Sim |
| **Rescisão antecipada pelo empregado** (art. 480) | Não — **desconta** até a metade dos dias que faltavam | Sim | Não | Não |

**Safra:** no término, marque **🌾 Contrato de safra** para pagar a indenização de **1/12 do salário por mês** trabalhado (fração acima de 14 dias conta como mês — Lei 5.889/73, art. 14). Há divergência sobre ela ainda valer depois do FGTS: confirme com o contador ou o sindicato.

---

## O que o sistema faz sozinho

- Calcula o **aviso prévio proporcional** (Lei 12.506/2011).
- Conta **13º** por mês com 15 dias ou mais trabalhados.
- Separa **férias vencidas** (períodos completos não gozados) e paga **em dobro** as que passaram do prazo concessivo (CLT art. 137).
- Aplica as tabelas de **INSS** e **IRRF** vigentes (*📋 Tabelas Legais*). O **IRRF** incide só sobre o saldo de salário (com as horas do banco) e, em separado, sobre o 13º: **aviso prévio indenizado, férias indenizadas e indenizações são isentos** (Lei 7.713/88, art. 6º, V).
- Calcula o **FGTS do mês** sobre saldo, horas do banco, 13º e aviso indenizado (Súmula 305 TST).

> ⚠️ É uma **estimativa** com base no que foi informado. Médias de horas extras/comissões, acordos coletivos e pensão alimentícia devem ser conferidos com a contabilidade antes da homologação.

---

## Perguntas comuns

**Qual a diferença para a aba Rescisão de *Pagamentos e Trabalhistas*?** Lá a rescisão é sempre de um funcionário do cadastro. Aqui é a calculadora rápida, que também aceita simulação manual e mostra o aviso de estabilidade. As duas geram o **mesmo TRCT**.

**O TRCT pede para calcular de novo.** No modo *Informar manualmente*, digite o nome do funcionário antes de clicar em **🧮 Calcular Rescisão**.

**A multa do FGTS veio zerada.** Informe o *FGTS Acumulado* (saldo do extrato).

**Não acho o funcionário depois de desligá-lo.** A busca do cadastro mostra só ativos. Calcule e **registre** a rescisão antes de efetivar o desligamento — depois, o TRCT sai de novo pela aba **📜 Rescisões registradas**.
