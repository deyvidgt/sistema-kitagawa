# 💳 CNAB 240 — Arquivo Bancário de Pagamento

## O que é
Geração do arquivo CNAB 240 para pagamento de salários via débito em conta, compatível com os 4 principais bancos.

## Bancos suportados
| Banco | Código FEBRABAN |
|-------|----------------|
| Banco do Brasil | 001 |
| Caixa Econômica Federal | 104 |
| Bradesco | 237 |
| Itaú | 341 |

## Como gerar
1. Acesse **CNAB 240**
2. Selecione a **competência** (mês/ano)
3. Escolha o **banco** da empresa
4. Revise a lista de funcionários (apenas os com agência/conta preenchidos)
5. Clique em **Gerar CNAB**
6. Baixe o arquivo `.txt` e envie ao banco via internet banking ou DDA

## Pré-requisito
Preencha **agência**, **conta** e **código do banco** no cadastro de cada funcionário (**Funcionários → Editar → Dados Bancários**).

## Formato técnico
- 240 caracteres por linha (exato)
- Estrutura: Header banco → Header lote → Segmentos A+B → Trailer lote → Trailer banco
- Codificação: EBCDIC / ASCII conforme banco

## Atenção
Sempre valide o arquivo no sistema do banco antes de autorizar o pagamento.
