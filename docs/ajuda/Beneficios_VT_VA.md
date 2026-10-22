# 🎁 Benefícios (VT, VA, VR, Plano de Saúde)

> **📌 Em resumo:** cadastra os benefícios da empresa (**Vale-Transporte, Vale-Alimentação, Vale-Refeição, Plano de Saúde** e outros), liga cada um aos funcionários e calcula todo mês **quanto custa para a empresa** e **quanto é descontado do funcionário** — no VT, já com o limite legal de **6% do salário**. Tem também um simulador de VT.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **🎁 Benefícios VT/VA**.

<!-- print -->

---

## As 4 abas

| Aba | Para que serve |
|---|---|
| 📋 **Relatório Mensal** | Custo e descontos do mês, por funcionário, com Excel |
| ⚙️ **Tipos de Benefício** | Cadastrar os benefícios da empresa |
| 👤 **Vincular Funcionário** | Dizer quem recebe o quê |
| 🧮 **Simulador VT** | Calcular o VT de um salário sem cadastrar nada |

---

## Configurar (passo a passo)

### 1. Cadastrar o benefício
Aba **⚙️ Tipos de Benefício**: **Nome** (ex.: *VT Circular Uberlândia*), **Tipo** (*Vale Transporte, Vale Alimentação, Vale Refeição, Plano de Saúde, Outros*), **Valor por dia útil (R$)** e **Operadora / cartão** → **✅ Salvar Tipo**.

### 2. Ligar ao funcionário
Aba **👤 Vincular Funcionário**: escolha **Funcionário** e **Benefício**, informe **Dias úteis/mês**, o **Desconto % (VA/VR)** (para VT o desconto é automático) e a **Data início** → **✅ Vincular**. Cada funcionário tem um vínculo por benefício (vincular de novo atualiza).

### 3. Ver o mês
Aba **📋 Relatório Mensal**: escolha **Mês** e **Ano**. Aparecem 👥 funcionários com benefício, 💰 **custo total da empresa**, 💳 **desconto total dos funcionários** e a tabela por pessoa (valor total, desconto, custo empresa). **⬇️ Excel** baixa.

---

## Como o valor é calculado

| Benefício | Valor total | Desconto do funcionário |
|---|---|---|
| **Vale-Transporte** | Valor/dia × dias úteis | **O menor** entre 6% do salário base e o valor total (Lei 7.418/85) |
| **VA / VR / Plano / Outros** | Valor/dia × dias úteis | O **%** informado no vínculo |

**Custo da empresa** = valor total − desconto do funcionário.

### Exemplo de VT
Salário R$ 2.000, VT R$ 10/dia, 22 dias → total R$ 220; 6% do salário = R$ 120 → desconta **R$ 120** e a empresa paga **R$ 100**.

---

## 🧮 Simulador VT

<!-- print: Beneficios_VT_VA_Simulador_VT | 🧮 Simulador VT -->
Informe **Salário base**, **Valor do VT/dia** e **Dias úteis**: mostra **💳 VT Total**, **💸 Desconto Func.** e **🏢 Custo Empresa**.

---

## Perguntas comuns

**O desconto do VT apareceu menor que 6%.** Quando o VT do mês custa menos que 6% do salário, o desconto é o próprio valor do VT.

**O desconto vai para o holerite?** Lance o desconto do mês em *💸 Descontos do Holerite* (Pagamentos e Trabalhistas) ou em *Relatórios de Ponto › Descontos do Mês*.

---

### As outras abas da tela

**⚙️ Tipos de Benefício**

<!-- print: Beneficios_VT_VA_Tipos_de_Beneficio | ⚙️ Tipos de Benefício -->

**👤 Vincular Funcionário**

<!-- print: Beneficios_VT_VA_Vincular_Funcionario | 👤 Vincular Funcionário -->
