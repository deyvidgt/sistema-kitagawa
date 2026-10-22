# ⚖️ Pensão Alimentícia

> **📌 Em resumo:** cadastra a pensão de cada funcionário **do jeito que está na sentença ou no ofício** (percentual ou valor fixo). A **Folha Mensal** e o **Assistente de Folha** descontam sozinhos todo mês, já **deduzindo a pensão da base do IRRF**, e o sistema gera o **comprovante anual** para o beneficiário.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **Folha & Cálculos → ⚖️ Pensão Alimentícia**.

<!-- print -->

---

## As formas de cálculo

| Forma | Como o sistema calcula |
|---|---|
| **% dos rendimentos brutos** | Percentual sobre o total de proventos do mês (salário, horas extras, adicionais), menos faltas |
| **% do líquido (bruto − INSS − IRRF)** | Percentual sobre o que sobra depois do INSS e do IRRF. Como a pensão diminui o IRRF, o sistema refaz a conta até os dois valores fecharem |
| **% do salário mínimo** | Percentual sobre o salário mínimo vigente (*📋 Tabelas Legais*) |
| **Valor fixo** | O valor em R$ informado |

> Confira na decisão qual é a base. Muitas sentenças dizem "rendimentos líquidos" querendo dizer bruto menos os descontos obrigatórios (INSS e IRRF), que é a forma *% do líquido*.

## Cadastrar (passo a passo)

1. Aba **➕ Cadastrar** → escolha a **Forma de cálculo**.
2. Escolha o **Funcionário**, informe o **Beneficiário** e o **Percentual** (ou o **Valor**).
3. Se quiser, preencha **CPF do beneficiário** (guardado cifrado), **Nº do processo** e **Pagar em** (banco, conta ou Pix).
4. **Descontar a partir de** (vale o mês inteiro) e, se houver, **Até**.
5. **💾 Cadastrar pensão**.

Um funcionário pode ter mais de uma pensão: cada uma é calculada e aparece separada.

## Pensões ativas

<!-- print: Pensao_Alimenticia_Pensoes_ativas | 📋 Pensões ativas -->

Lista as pensões com uma **simulação** do valor pela folha de hoje (sobre o salário-base, sem horas extras). Para **encerrar** (exoneração, maioridade, acordo), escolha a pensão, o **último mês descontado**, marque a confirmação e clique em **⏹️ Encerrar**. O histórico e os comprovantes continuam.

## Comprovantes

<!-- print: Pensao_Alimenticia_Comprovantes | 🧾 Comprovantes -->

Aba **🧾 Comprovantes** → escolha a pensão e o **Ano**: aparece o valor de cada mês (das folhas lançadas) e o botão **⬇️ Comprovante anual para o beneficiário (PDF)** — ele usa para declarar o Imposto de Renda.

---

## O que o sistema faz sozinho

- Na **Folha Mensal** e no **Assistente de Folha**, as pensões que valem no mês entram como desconto (*pensao_alimenticia*) e são **deduzidas da base do IRRF** (Lei 9.250/95, art. 4º, II). O INSS e o FGTS não mudam.
- O valor de cada pensão fica guardado na folha do mês, e é dele que sai o comprovante.

## Perguntas comuns

**A pensão incide sobre 13º e férias?** Depende da sentença. O sistema desconta na folha mensal. Para 13º, férias ou rescisão, lance o valor manualmente se a decisão mandar incidir.

**Já lançava a pensão no desconto manual do holerite.** Pare de lançar lá depois de cadastrar aqui; senão o desconto sai em dobro.
