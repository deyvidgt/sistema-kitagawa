# 🔁 CNAB Retorno — Resultado dos Pagamentos

> **📌 Em resumo:** lê o **arquivo de retorno** que o banco devolve depois da remessa CNAB 240 e mostra, funcionário por funcionário, **quais créditos de salário foram pagos** e **quais deram erro** (conta inválida, CPF divergente, agência encerrada…), com o valor de cada um.
>
> **Quem usa:** financeiro / RH. **Onde fica:** menu **💳 CNAB** → aba **📥 Retorno** (antes era uma tela separada).

<!-- print -->

---

## Passo a passo

1. Baixe no internet banking o **arquivo de retorno** da remessa (.ret ou .txt).
2. Em **📤 Carregue o arquivo de retorno CNAB 240**, envie o arquivo.
3. Aparece *"✅ Arquivo processado — (banco) — (data)"* e a lista de pagamentos.
4. Use **Filtrar**: *Todos*, *✅ Sucesso* ou *❌ Erros*.
5. Abra **⚠️ N pagamento(s) com erro ou pendência** para ver quem não recebeu e o motivo.

---

## O que fazer com os erros

1. Corrija o dado bancário do funcionário (banco/agência/conta/CPF).
2. Pague essas pessoas por outro meio **ou** gere uma nova remessa só com elas.
3. Leia o novo retorno para confirmar.

Se aparecer *"Nenhum registro de crédito (segmento A) encontrado"*, o arquivo não é um retorno de pagamento de salários (ou é de outro tipo de serviço do banco).
