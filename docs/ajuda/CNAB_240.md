# 💳 CNAB 240 — Remessa de Pagamento de Salários

> **📌 Em resumo:** gera o **arquivo de remessa bancária CNAB 240** (padrão FEBRABAN) para pagar os salários de todos os funcionários ativos de uma vez, por crédito em conta, no **Banco do Brasil, Caixa, Bradesco ou Itaú**. Você envia o arquivo pelo internet banking da empresa; depois, confere o resultado na aba *📥 Retorno* desta mesma tela.
>
> **Quem usa:** financeiro / RH. **Onde fica:** menu **💳 CNAB** → aba **📤 Remessa** (também em *📅 Fechamento de Mês › 🏦 CNAB 240*).

<!-- print -->

---

## Passo a passo

1. Escolha o **Banco da empresa**: 001 Banco do Brasil · 104 Caixa · 237 Bradesco · 341 Itaú.
2. **Competência — Mês** e **Ano**.
3. Dados da conta **da empresa**: **Agência**, **Conta corrente**, **CNPJ** e **Nome**.
4. Confira a lista de funcionários e valores.
5. **⚙️ Gerar Arquivo CNAB 240** → baixe o arquivo.
6. No internet banking empresarial, use a opção de **pagamento de salários por arquivo / remessa CNAB** e envie.

---

## Pré-requisito: conta bancária de cada funcionário

O arquivo usa **banco, agência e conta** de cada funcionário.

> ⚠️ Hoje **não há campo na tela de cadastro** para esses dados bancários (eles existem no banco de dados, mas nenhuma tela os preenche). Sem eles, a remessa sai **sem a conta dos funcionários** e o banco rejeita. Até essa tela existir, peça ao suporte para carregar as contas, ou use outra forma de pagamento.

---

## Depois de enviar

O banco devolve um **arquivo de retorno** (.ret/.txt) com o resultado de cada crédito — confira na aba **📥 Retorno** desta mesma tela.

---

### As outras abas da tela

**📥 Retorno — resultado do banco**

<!-- print: CNAB_240_Retorno_resultado_do_banco | 📥 Retorno — resultado do banco -->
