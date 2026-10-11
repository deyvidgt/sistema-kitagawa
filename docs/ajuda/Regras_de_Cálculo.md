# 🧮 Regras de Cálculo

> **📌 Em resumo:** explica **como o sistema transforma as batidas de ponto em horas e dinheiro**: o que é hora normal, extra 50% e extra 100%, como funciona o sábado, o domingo e o feriado, o desconto do almoço, o adicional noturno, o DSR e o valor da hora. Use para conferir um cálculo ou explicar um holerite ao funcionário.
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
| Adicional noturno | + 20% da hora | + R$ 2,00 por hora noturna |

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
| Quarta (5x2) | 14:00 – 18:00 / 19:00 – 23:30 | 8h30: **8 h normais + 0h30 extra 50%** e **1h30 de adicional noturno** |

---

## 5. Adicional noturno

As horas entre **22:00 e 05:00** recebem **+20%** sobre o valor da hora, somados ao que já se paga por elas (normal ou extra). O sistema conta as horas de relógio (sem a "hora reduzida" de 52 min 30 s).

> ⚠️ **Trabalhador rural:** a lei do trabalho rural (Lei 5.889/73, art. 7º) define o noturno como **21h–5h na lavoura** e **20h–4h na pecuária**, com adicional de **25%**. O sistema hoje usa a regra urbana (22h–5h, 20%). Para funcionários rurais que trabalham à noite, confira o valor com a contabilidade.

---

## 6. DSR sobre horas extras

Quando há horas extras numa semana, o sistema soma um valor de **DSR** (descanso semanal remunerado) à folha:

**DSR da semana = (horas extras da semana ÷ dias com ponto na semana) × valor da hora normal**

O DSR do mês é a soma das semanas que tiveram extras.

> ℹ️ Confira o critério com a contabilidade: muitos escritórios calculam o DSR sobre o **valor** das extras (já com os 50%/100%) e proporcional aos domingos e feriados do mês, o que dá um valor maior que o do sistema.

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
