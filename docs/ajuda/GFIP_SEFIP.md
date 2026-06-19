# 🏦 GFIP/SEFIP

## O que é
Geração da **Guia de Recolhimento do FGTS e Informações à Previdência Social** com arquivo `.SEF` para importação no SEFIP.

## O que é gerado
| Arquivo | Conteúdo |
|---------|----------|
| Guia FGTS (PDF) | Valor a recolher por funcionário no mês |
| INSS Patronal (PDF) | Contribuição patronal (20% do salário bruto) |
| Arquivo .SEF | Importar no SEFIP da Caixa Econômica Federal |

## Como gerar
1. Acesse **GFIP/SEFIP**
2. Selecione **competência** (mês/ano)
3. Revise a lista de funcionários e valores
4. Clique em **Gerar GFIP**
5. Baixe o PDF de guia e o arquivo .SEF

## Alíquotas
- **FGTS**: 8% do salário bruto por funcionário
- **INSS patronal**: 20% sobre o total da folha (+ RAT + terceiros, quando aplicável)

## Prazo de recolhimento
FGTS: até o dia 7 do mês seguinte. INSS: até dia 20 do mês seguinte.

## Atenção
O arquivo .SEF gerado deve ser validado no programa SEFIP da CEF antes de transmitir.
