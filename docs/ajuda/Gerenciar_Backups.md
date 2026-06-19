# 💾 Gerenciar Backups

## O que é
Interface para criação manual, listagem, limpeza e restauração de backups do banco de dados SQLite.

## Ações disponíveis
| Ação | Descrição |
|------|-----------|
| **Criar Backup** | Copia o banco atual para `backups/` com timestamp |
| **Limpar Antigos** | Remove backups com mais de 30 dias (política padrão) |
| **Estatísticas** | Total de backups, tamanho em disco, mais antigo/recente |
| **Restaurar** | Substitui o banco atual por um backup selecionado |

## Como criar um backup
1. Acesse **Gerenciar Backups**
2. Clique em **💾 Criar Backup Agora**
3. Arquivo salvo em `programa/backups/backup_YYYYMMDD_HHMMSS.db`

## Como restaurar
⚠️ **Ação irreversível** — crie um backup antes de restaurar.

1. Marque a confirmação no checkbox
2. Selecione o backup na lista
3. Clique em **♻️ Restaurar Selecionado**
4. Reinicie o sistema para aplicar

## Backup automático
Ativado por padrão: backup diário automático via `backup_automatico_agendado()`. Verificar em **Configurações → Backup**.

## Localização dos arquivos
`programa/backups/` — pasta criada automaticamente na inicialização.
