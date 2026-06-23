## Saúde do Sistema

Monitoramento em tempo real do estado do banco de dados, uso de disco, integridade dos arquivos e versão do schema.

---

### Acessar

```
⚙️ Sistema → "Saúde do Sistema"
(somente admin e gestor)
```

---

### Indicadores Monitorados

#### Banco de Dados

| Indicador | O que significa |
|-----------|----------------|
| **Tamanho do banco** | Tamanho atual do arquivo `kitagawa.db` em MB |
| **WAL mode** | Write-Ahead Logging ativo (previne corrupção em múltiplos acessos) |
| **Integridade** | `PRAGMA integrity_check` — verifica consistência interna |
| **Foreign keys** | `PRAGMA foreign_keys = ON` ativo em todas as conexões |
| **Versão do schema** | Versão atual das migrações (ex: `4.4`) |

#### Sistema de Arquivos

| Indicador | O que significa |
|-----------|----------------|
| **Espaço livre** | Disco disponível para banco e backups |
| **Pasta exports/** | Tamanho total dos arquivos exportados (PDFs, Excel, etc.) |
| **Pasta backups/** | Número e tamanho dos backups disponíveis |
| **Último backup** | Data e hora do backup automático mais recente |

#### Aplicação

| Indicador | O que significa |
|-----------|----------------|
| **Versão do sistema** | Versão atual do Kitagawa |
| **Uptime** | Tempo desde o último restart do servidor |
| **Usuários ativos** | Sessões abertas no momento |
| **Python / Streamlit** | Versões dos componentes internos |

---

### Diagnóstico de Banco

```
Saúde do Sistema → aba "🔍 Diagnóstico"

  → Executar VACUUM    — compacta o banco (recupera espaço)
  → Executar ANALYZE   — atualiza estatísticas do SQLite
  → Verificar integridade — "ok" = banco íntegro
```

> Execute VACUUM mensalmente se o banco crescer muito após deletar registros antigos.

---

### Migrações Pendentes

```
Saúde do Sistema → aba "🔄 Migrações"

  Lista de migrações:
    ✅ Aplicada  — versão já no banco
    ⏳ Pendente  — será aplicada na próxima inicialização
  
  Versão atual do banco vs versão do código
```

As migrações são aplicadas automaticamente na inicialização — não é necessário executar manualmente.

---

### Logs do Sistema

```
Saúde do Sistema → aba "📋 Logs"

  Filtros: nível (INFO / WARNING / ERROR), módulo, período
  → Últimas 500 entradas de log
  → Exportar .txt para suporte técnico
```

---

### Quando Acionar Suporte

| Sintoma | Ação |
|---------|------|
| Integridade: resultado diferente de "ok" | Restaurar backup imediatamente |
| Banco > 500 MB | Execute VACUUM + revisar exports |
| Disco < 500 MB livre | Mover exports antigos para outro local |
| Migração pendente há mais de 1 dia | Verificar logs de inicialização |
| Erro "database is locked" | Reiniciar o servidor |

📞 **Suporte:** Deyvid Gustavo — (34) 99774-8166
