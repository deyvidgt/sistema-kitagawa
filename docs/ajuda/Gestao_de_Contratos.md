# 🔄 Gestão de Contratos

## O que é
Cadastro e monitoramento de contratos de trabalho com alertas automáticos de vencimento em 30, 60 e 90 dias.

## Tipos de contrato suportados
- CLT Experiência (45 + 45 dias)
- CLT Determinado
- CLT Indeterminado
- PJ / Prestação de Serviços

## Alertas de vencimento
| Prazo | Cor |
|-------|-----|
| ≤ 30 dias | 🔴 Crítico |
| 31–60 dias | 🟡 Atenção |
| 61–90 dias | 🔵 Aviso |

## Como cadastrar
1. Acesse **Gestão de Contratos**
2. **Novo Contrato** → funcionário, tipo, data início/fim
3. Salve — alertas são gerados automaticamente

## Renovação automática
Ao renovar um contrato de experiência (de 45 para 90 dias), o sistema cria novo registro e arquiva o anterior.

## Banco de dados
Tabela `contratos_rh` (migração 4.0). Índices `idx_contratos_func` e `idx_contratos_venc` para consultas rápidas.
