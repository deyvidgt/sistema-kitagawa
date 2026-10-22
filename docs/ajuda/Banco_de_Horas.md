# ⏱️ Banco de Horas

> **📌 Em resumo:** controla as **horas a compensar** de cada funcionário. As horas extras do ponto entram como **crédito**; folgas compensadas saem como **débito**. Mostra o **saldo de todos**, o **extrato** de cada pessoa, avisa quem passou de **40h** acumuladas e permite lançamentos manuais (com quem aprovou) e estorno.
>
> **Quem usa:** RH e gestores. **Onde fica:** menu **⏱️ Banco de Horas**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 📊 **Visão Geral** | Saldo de todos, filtros, exportação e o fechamento do mês |
| 📋 **Extrato Individual** | Saldo e lançamentos de uma pessoa; importar extras de um mês; corrigir ou estornar |
| ➕ **Lançamento Manual** | Crédito/débito avulso |

---

## Levar as horas extras do ponto para o banco

**Todos de uma vez** — em **📊 Visão Geral › ⚡ Fechamento Automático de Mês**: informe **Mês** e **Ano** e clique em **🚀 Fechar mês para todos**. Mostra quantos lançamentos foram criados e para quem (e quem não teve extras). O *📅 Fechamento de Mês* faz isso também.

**Uma pessoa** — em **📋 Extrato Individual**, escolha o funcionário, o **Ano** e o **Mês** e clique em **⬇️ Importar**.

> Cada dia de ponto entra **uma vez só**: importar de novo não duplica (*"Nenhum registro novo para importar"*). Extras 50% e 100% entram como horas (sem multiplicar).

---

## Ver saldos

Em **📊 Visão Geral**: filtre por **Saldo** (*Todos, Positivo ▲, Negativo ▼, Zerado ◆*), **🏘️ Equipe** e **🔍 Funcionário**. Exporte em **📊 Excel**, **📄 CSV** ou **🖨️ PDF**.

⚠️ No topo aparece quem tem **saldo acima de 40h** — programe folgas para essas pessoas.

No fim da **📊 Visão Geral**, **⏰ Alertas de Banco de Horas Crítico** lista quem passou do **limite** que você escolher (positivo ou negativo), com o link **📲 WhatsApp** já com a mensagem pronta (para o telefone do funcionário ou o do gestor informado).

Em **📋 Extrato Individual**: **Saldo Atual** e todos os lançamentos (data, tipo, horas, origem, descrição), com exportação Excel/CSV.

---

## Lançamento manual (passo a passo)

<!-- print: Banco_de_Horas_Lancamento_Manual | ➕ Lançamento Manual -->

1. Aba **➕ Lançamento Manual** → escolha **👤 Funcionário**.
2. **Tipo**: *✅ Crédito (horas ganhas)* ou *🔴 Débito (horas compensadas)*.
3. **⏱️ Horas** (ex.: 2,5 = 2h30) e **📅 Data de Referência**.
4. **Origem**: EXTRA_50/EXTRA_100 (extras do ponto), FERIADO (trabalhou em feriado), COMPENSACAO (folga usada) ou MANUAL (ajuste).
5. **💬 Descrição / Motivo** e **✍️ Aprovado por**.
6. **💾 Salvar Lançamento**.

### Corrigir ou estornar um lançamento errado
Na aba **📋 Extrato Individual**, escolha o funcionário e, embaixo do extrato, Abra **✏️ Corrigir ou estornar um lançamento**, escolha o registro em **Registro**, corrija data, tipo (crédito/débito), horas, origem, aprovado por ou descrição e clique em **💾 Salvar alterações**. O saldo é refeito na hora. Para estornar, marque **Confirmar exclusão deste registro** e clique em **🗑️ Excluir**.

---

## Regras legais (lembrete)

- Banco de horas por **acordo individual**: compensação em até **6 meses** (CLT art. 59 §5º); por **acordo/convenção coletiva**: até **1 ano** (§2º).
- Horas não compensadas no prazo ou na rescisão devem ser **pagas como extras**. O saldo entra no cálculo da *📋 Rescisão Contratual* (campo *Saldo Banco de Horas*).

> ℹ️ O sistema não controla o prazo de vencimento de cada crédito — acompanhe pelo extrato.

---

## Perguntas comuns

**O saldo não mudou depois do ponto.** As extras só entram quando você importa (fechamento do mês ou ⬇️ Importar).

**O funcionário folgou para compensar.** Lance um **Débito** com origem COMPENSACAO.

---

### As outras abas da tela

**📋 Extrato Individual**

<!-- print: Banco_de_Horas_Extrato_Individual | 📋 Extrato Individual -->
