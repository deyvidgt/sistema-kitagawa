# Assistente de Lançamento de Folha

O Assistente automatiza o lançamento da folha mensal a partir dos registros de ponto — sem precisar digitar nada manualmente.

## Fluxo em 3 passos

### 1. Selecionar competência
Escolha o **mês** e o **ano** da folha e clique em **Apurar Ponto**. O sistema lê todos os registros de ponto do período e consolida por funcionário:
- Horas normais trabalhadas
- Horas extras 50% e 100%
- Horas noturnas
- Faltas (dias sem nenhum registro)

### 2. Revisar e ajustar
A tabela de prévia mostra os cálculos de cada funcionário. Você pode abrir os **ajustes individuais** de qualquer funcionário e informar:
- **Periculosidade** (adicional de 30% sobre salário)
- **Insalubridade** (grau mínimo/médio/máximo)
- **Vale Transporte** — valor adicional de VT para o mês
- **Outros** — adicionais ou descontos livres

### 3. Lançar folha
Marque **Confirmar lançamento** e clique em **🚀 Lançar Folha**. O sistema salva cada funcionário na tabela `folha_mensal` com status **Rascunho**, preservando todos os proventos e descontos calculados.

Após o lançamento, acesse **Folha Mensal** para revisar, imprimir holerites e fechar o mês.

## Cálculos aplicados

| Item | Cálculo |
|------|---------|
| Hora extra 50% | valor_hora × 1,5 |
| Hora extra 100% | valor_hora × 2,0 |
| Falta | desconto = salário_diário × nº_faltas |
| INSS | tabela progressiva 2024 (7,5% a 14%) |
| IRRF | tabela progressiva com dedução por dependente |
| FGTS | 8% sobre bruto |

## Dicas

- Importe as horas extras do ponto pelo **Banco de Horas** antes de usar o assistente para garantir que os dados estejam completos.
- O status **Rascunho** permite editar a folha em **Folha Mensal** antes de fechar definitivamente.
- Funcionários sem nenhum registro de ponto no mês não aparecem na prévia — cadastre uma falta manual se necessário.
