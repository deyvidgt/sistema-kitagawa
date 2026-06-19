# ✅ Aprovações

## O que é
Fluxo de aprovação de solicitações entre funcionário e gestor direto. Solicitações ficam com status **pendente** até o gestor aprovar ou rejeitar.

## Tipos de Solicitação
| Tipo | Descrição |
|------|-----------|
| `ferias` | Solicitação de férias |
| `hora_extra` | Autorização de hora extra |
| `abono_falta` | Justificar falta |
| `troca_escala` | Trocar turno/escala |

## Como usar

### Criar solicitação
1. Aba **Nova Solicitação**
2. Escolha o tipo e preencha os dados
3. Selecione o gestor responsável
4. Clique em **Enviar**

### Aprovar/Rejeitar (gestor)
1. Aba **Pendentes** — filtra automaticamente pelo seu usuário
2. Clique em **✅ Aprovar** ou **❌ Rejeitar**
3. Adicione observação (opcional)

### Histórico
Aba **Histórico** mostra todas as solicitações com status final e data de resolução.

## Banco de Dados
Tabela `solicitacoes_aprovacao` (migração 3.9). Coluna `gestor_direto` em `funcionarios` vincula automaticamente gestor ao funcionário.

## Dica
Cadastre o **gestor direto** no perfil do funcionário para que suas solicitações apareçam automaticamente na fila correta.
