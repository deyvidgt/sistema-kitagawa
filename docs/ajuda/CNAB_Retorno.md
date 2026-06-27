# CNAB Retorno

Processa o arquivo de retorno bancário (CNAB 240) enviado pelo banco após o pagamento da folha, confirmando quais créditos foram efetuados com sucesso.

## O que é o arquivo de retorno

Após você enviar a remessa CNAB para o banco, o banco processa os pagamentos e devolve um arquivo `.ret` com o status de cada lançamento:
- **Crédito efetuado** (código 00) — pagamento realizado
- **Conta inválida** / **CPF divergente** — pagamento rejeitado
- **Agência encerrada** — dado bancário desatualizado

## Como processar

1. Acesse **CNAB Retorno**
2. Clique em **📂 Carregar arquivo** e selecione o `.ret` enviado pelo banco
3. O sistema lê e exibe um resumo: total processado, aprovados, rejeitados
4. Os registros rejeitados ficam destacados em vermelho com o motivo

## Ações para rejeições

Para cada pagamento rejeitado:
1. Acesse a **Ficha do Funcionário** e corrija os dados bancários
2. Gere uma nova remessa CNAB apenas com os funcionários pendentes
3. Envie ao banco e repita o processo

## Bancos suportados

BB (Banco do Brasil), Caixa Econômica Federal, Bradesco, Itaú — layout CNAB 240 padrão FEBRABAN.

## Dica

Guarde os arquivos de retorno por pelo menos 5 anos — são exigidos em auditorias trabalhistas para comprovar que os salários foram pagos.
