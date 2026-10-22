# 💰 Folha Mensal

> **📌 Em resumo:** guarda e controla a **folha de pagamento de cada mês**: proventos (salário, horas extras, adicionais), descontos (INSS, IRRF, faltas, VT), **FGTS** e **líquido** de cada funcionário, com os totais do mês, o **PDF de resumo** e o ciclo **Rascunho → 🔒 Fechada → ✅ Paga**. O jeito recomendado de montar a folha é pelo **🤖 Assistente de Folha**, que lê as horas do ponto de cada pessoa.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **💰 Folha Mensal**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| ⚙️ **Processar** | Cálculo rápido da folha de todos os ativos |
| 📊 **Visualizar** | Ver a folha de um mês, totais, PDF, fechar e marcar como paga |
| 📋 **Histórico** | Todas as folhas, com filtro por funcionário, ano e status |

---

## Duas formas de montar a folha

| Forma | Horas extras usadas | Quando usar |
|---|---|---|
| **🤖 Assistente de Folha** (recomendado) | As **horas reais do ponto** de cada funcionário, mais adicionais individuais | Fechamento normal do mês |
| **⚙️ Processar** (aqui) | Um **mesmo número médio** de horas extras para **todos** | Estimativa rápida |

### Processar (cálculo rápido)
1. Aba **⚙️ Processar** → escolha mês e ano. Mostra quantos ativos entram.
2. Se quiser, em **⚙️ Adicionais globais para este mês**, informe **HE 50%** e **HE 100%** — o valor vale **igual para todos**.
3. Clique em **⚙️ Calcular Folha**. Cada funcionário é gravado como **Rascunho**.

> ⚠️ Calcular (ou lançar pelo Assistente) de novo **substitui a folha do mês, mesmo se já estiver 🔒 Fechada ou ✅ Paga** — ela volta a *Rascunho*.

---

## Visualizar, fechar e pagar (passo a passo)

<!-- print: Folha_Mensal_Visualizar | 📊 Visualizar -->

1. Aba **📊 Visualizar** → escolha **Mês** e **Ano**.
2. Confira a tabela e os totais: **Total Bruto**, **Total Líquido** e **Total FGTS**.
3. **📄 Gerar Resumo PDF** → **⬇️ Baixar PDF**.
4. Tudo certo? **🔒 Fechar Folha** (os rascunhos do mês viram *Fechada*).
5. Depois do pagamento: **✅ Marcar como Paga**.

---

## Como cada valor é calculado

| Item | Regra |
|---|---|
| Valor da hora | Salário base ÷ 220 |
| Hora extra 50% / 100% | Horas × valor da hora × 1,5 / × 2,0 |
| Adicional noturno | Horas noturnas × valor da hora × 25% (rural; 20% se a regra for urbana — *⚙️ Configurações → ⚖️ Legais*) |
| Periculosidade | 30% do **salário base** (CLT art. 193) |
| Insalubridade | 10% / 20% / 40% do **salário mínimo** (grau mínimo/médio/máximo) |
| Falta | Salário ÷ 30 × dias de falta |
| INSS | Tabela progressiva vigente (*📋 Tabelas Legais*) |
| IRRF | Tabela vigente, já descontado o INSS e os dependentes |
| VT | Valor do VT, limitado a 6% do salário (Lei 7.418/85) |
| FGTS | 8% da base — **encargo da empresa**, não desconta do funcionário |
| Adiantamentos e vales | Soma do que foi lançado em *💵 Adiantamentos e Vales* para o mês — não muda a base do INSS/IRRF/FGTS |
| Pensão alimentícia | Conforme o cadastro em *⚖️ Pensão Alimentícia*; deduzida da base do IRRF |
| Líquido | Proventos − (INSS + IRRF + faltas + VT + adiantamentos e vales + pensão) |

---

## Perguntas comuns

**As horas extras de cada um não bateram com o ponto.** Você usou o *⚙️ Processar*, que aplica o mesmo número para todos. Monte a folha pelo **🤖 Assistente de Folha**.

**O salário está desatualizado.** A folha usa o *Salário Base* do cadastro; atualize em *👥 Funcionários › Editar* e recalcule.

**Onde fica o holerite individual?** Em *💰 Pagamentos e Trabalhistas* e no *🔗 Portal do Colaborador*.

---

### As outras abas da tela

**📋 Histórico**

<!-- print: Folha_Mensal_Historico | 📋 Histórico -->
