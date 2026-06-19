# 🔮 Planejamento de Sucessão

## O que é
Mapa de cargos críticos com titulares e substitutos potenciais, classificados por prontidão.

## Níveis de prontidão
| Nível | Significado |
|-------|------------|
| `imediato` | Pronto para assumir agora |
| `12m` | Pronto em até 12 meses |
| `24m` | Pronto em até 24 meses |
| `desenvolvimento` | Precisa de mais formação |

## Como usar
1. Acesse **Planejamento de Sucessão**
2. Aba **Novo Plano** → preencha:
   - Cargo crítico
   - Titular atual
   - Substituto potencial
   - Nível de prontidão
3. Adicione observações e ações de desenvolvimento

## Visualização
Tabela filtrada por cargo ou prontidão. Indicadores de cobertura (quantos cargos críticos têm substituto imediato).

## Banco de dados
Tabela `plano_sucessao` (migração 4.0): `cargo_critico`, `titular`, `substituto`, `prontidao`, `observacoes`.

## Integração
Candidatos a substituto devem ter **PDI** e posição no **9-Box Matrix** definidos.
