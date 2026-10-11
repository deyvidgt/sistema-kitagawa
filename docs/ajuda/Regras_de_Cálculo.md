# 🧮 Regras de Cálculo

> **📌 Em resumo:** explica **como o sistema transforma as batidas de ponto em horas e dinheiro**: o que é hora normal, extra 50% e extra 100%, como funciona o sábado, o domingo e o feriado, o desconto do almoço, o adicional noturno (regra rural), o DSR e o valor da hora. Use para conferir um cálculo ou explicar um holerite ao funcionário.
>
> **Quem usa:** RH, financeiro e contabilidade. **Onde fica:** só aqui na Ajuda (não é uma tela do menu).

---

## 1. Valor da hora

**Valor da hora = salário-base ÷ 220**

| Tipo de hora | Quanto vale | Exemplo (salário R$ 2.200 → hora R$ 10,00) |
|---|---|---|
| Normal | × 1,0 | R$ 10,00 |
| Extra 50% | × 1,5 | R$ 15,00 |
| Extra 100% | × 2,0 | R$ 20,00 |
| Adicional noturno (rural) | + 25% da hora | + R$ 2,50 por hora noturna |

---

## 2. Tipo de dia

Cada dia de ponto recebe um tipo, que decide como as horas são divididas:

| Tipo | Quando | Como as horas viram pagamento |
|---|---|---|
| **H1 — dia útil** | Dia de trabalho da escala | Até **8 h** = normais; o que passar = **extra 50%** |
| **H2 — sábado** | Sábado, **só nas escalas 5x2 e ADM** | **Todas** são extras: as 2 primeiras = **50%**, o resto = **100%** |
| **H3 — domingo, feriado ou folga** | Domingo (5x2/ADM), **feriado** (qualquer escala) ou **dia de folga** da escala | **Todas** = **extra 100%** |

**Escalas com ciclo** (6x1, 5x1, 4x2, 4x3, 3x3, 2x2, 12x36, 24x48): o sistema conta os dias a partir da **data de início da escala** no cadastro. Dia de trabalho do ciclo = H1; dia de folga trabalhado = H3. Nessas escalas o sábado não é especial. **Sem data de início**, todo dia é tratado como H1 — mantenha esse campo preenchido.

**Turno que passa da meia-noite** para um dia de outro tipo (ex.: sábado 22h → domingo 6h): as horas são divididas e cada parte segue a regra do seu dia.

---

## 3. Intervalo de almoço

| Situação | O que o sistema desconta |
|---|---|
| Almoço batido (ida e volta) | O tempo real entre as duas batidas |
| Ida e volta no **mesmo horário**, ou intervalo de **mais de 4 h** | Entende como erro de digitação e desconta **1 h** |
| **Sem** batida de almoço, dia de **4 h ou mais** | Desconta **1 h** automaticamente |
| Sem batida de almoço, dia de menos de 4 h | Nada |

> ⚠️ Um sábado das 7h às 11h **sem** batida de almoço vira 3 h (4 h − 1 h automática). Sempre lance os horários reais do intervalo que houve.

---

## 4. Exemplos (calculados pelo sistema)

| Dia | Batidas | Resultado |
|---|---|---|
| Quarta (5x2) | 07:00 – 11:00 / 12:00 – 18:00 | 10 h: **8 h normais + 2 h extra 50%** |
| Sábado (5x2) | 07:00 – 11:00 / 11:15 – 13:00 | 5h45: **2 h extra 50% + 3h45 extra 100%** |
| Sábado (5x2) | 07:00 – 11:00, sem almoço | 3 h (1 h descontada): **2 h extra 50% + 1 h extra 100%** |
| Domingo (5x2) | 07:00 – 09:00 / 09:15 – 11:00 | 3h45: **tudo extra 100%** |
| Quarta (5x2) | 14:00 – 18:00 / 19:00 – 23:30 | 8h30: **8 h normais + 0h30 extra 50%** e **2h30 de adicional noturno** (das 21h às 23h30) |

---

## 5. Adicional noturno

As horas dentro do horário noturno recebem um adicional sobre o valor da hora, somado ao que já se paga por elas (normal ou extra). O sistema conta as horas de relógio — no trabalho rural não existe "hora reduzida".

| Regra (*⚙️ Configurações → ⚖️ Legais → 🌙 Adicional Noturno*) | Horário | Adicional |
|---|---|---|
| 🌾 **Rural — lavoura** (padrão) | 21:00 às 05:00 | **+25%** |
| 🐄 Rural — pecuária | 20:00 às 04:00 | +25% |
| 🏙️ Urbana | 22:00 às 05:00 | +20% |

Base legal: Lei 5.889/73, art. 7º (rural) e CLT, art. 73 (urbana). A regra vale para todos os funcionários.

> ℹ️ Ao trocar a regra, o **percentual** muda na hora em todos os cálculos de valores. As **horas noturnas** já lançadas no ponto só são recontadas pelo **🔄 Recálculo em Lote** (mesma aba), mês a mês.

---

## 6. DSR sobre horas extras

Quando há horas extras no mês, o sistema soma o **DSR** (descanso semanal remunerado) à folha (Lei 605/49 e Súmula 172 do TST):

**DSR = valor das extras do mês (já com 50%/100%) ÷ dias úteis do mês × domingos e feriados do mês**

Dias úteis = dias do mês − domingos − feriados (o sábado conta como dia útil).

**Exemplo** — outubro/2026 (4 domingos + feriado de 12/10 = 5 dias de descanso; 26 dias úteis), salário R$ 2.200 (hora R$ 10):
2 h extra 50% (R$ 30) + 4 h extra 100% (R$ 80) = R$ 110 de extras → DSR = 110 ÷ 26 × 5 = **R$ 21,15**.

---

## 7. INSS, IRRF e FGTS

- **INSS** e **IRRF**: tabelas e exemplos em **📋 Tabelas INSS e IRRF**. O IR desconta antes o INSS e R$ 189,59 por dependente, e aplica o redutor da Lei 15.270/2025 (quem ganha até R$ 5.000 não paga).
- **FGTS**: **8%** da remuneração, pago pela empresa (não sai do salário).

**Multa do FGTS na rescisão:**

| Tipo de saída | Multa sobre o saldo |
|---|---|
| Dispensa sem justa causa | 40% |
| Acordo entre as partes (art. 484-A da CLT) | 20% |
| Culpa recíproca | 20% |
| Pedido de demissão / justa causa | sem multa |

> ⚠️ Na **📋 Rescisão Contratual**, o saldo do FGTS vem **estimado** (8% × salário × meses). Use o valor do extrato real da conta do funcionário.

---

## ❓ Perguntas frequentes

**Por que o sábado inteiro saiu como hora extra?**
Na escala 5x2 o sábado não faz parte da jornada, então todas as horas trabalhadas nele são extras (2 h a 50% e o resto a 100%).

**Trabalhou num dia de folga da 12x36 e saiu 100%.**
Correto: folga trabalhada é H3 (100%). Se não era folga, confira a **data de início da escala** no cadastro do funcionário.

Suporte: **Deyvid Gustavo — (34) 99774-8166**
