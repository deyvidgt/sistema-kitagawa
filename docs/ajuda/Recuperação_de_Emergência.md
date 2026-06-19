## Recuperação de Emergência — Restauração do Banco de Dados

Módulo de segurança que detecta corrupção no banco SQLite, localiza o último backup válido e restaura o sistema automaticamente — sem necessidade de intervenção técnica manual.

---

### Como Acessar

```
⚙️ Configurações e Backup → sub-aba "🚑 Recuperação de Emergência"
```

> Use este módulo **apenas quando o sistema apresentar erros graves** de banco de dados, dados ausentes ou falha ao iniciar.

---

### Funções Disponíveis

#### 1. Verificar Integridade do Banco

Executa o comando `PRAGMA integrity_check` do SQLite e verifica:
- Tamanho mínimo do arquivo (banco vazio = corrompido)
- Integridade estrutural de todas as tabelas
- Consistência dos índices

| Resultado | Significado |
|-----------|-------------|
| ✅ OK | Banco íntegro — nenhuma ação necessária |
| ❌ Corrompido | Restauração recomendada imediatamente |

#### 2. Listar Backups Válidos

Exibe todos os backups disponíveis na pasta de backups do sistema, ordenados do mais recente ao mais antigo, com:
- Data e hora do backup
- Tamanho do arquivo
- Status de validação (íntegro / suspeito)

#### 3. Restaurar Último Backup Válido

Substitui o banco atual pelo backup mais recente que passou na verificação de integridade.

**O sistema realiza automaticamente:**
1. Cópia de segurança do banco atual (mesmo corrompido) antes de restaurar
2. Verificação do backup candidato antes de aplicá-lo
3. Restauração atômica — sem risco de deixar o banco pela metade

#### 4. Diagnóstico Completo

Relatório detalhado com:
- Caminho do banco de dados
- Tamanho atual
- Data da última modificação
- Resultado do `integrity_check`
- Lista de backups disponíveis com validação individual

---

### Quando Usar

| Sintoma | Ação sugerida |
|---------|--------------|
| "Banco não encontrado" ao iniciar | Executar Diagnóstico Completo |
| Dados sumindo sem motivo aparente | Verificar Integridade |
| Sistema travando em operações de gravação | Verificar Integridade + Restaurar se necessário |
| Após queda de energia ou crash | Verificar Integridade |

---

### Importante

> ⚠️ **A restauração substitui o banco atual.** Dados registrados após o backup mais recente serão perdidos. O sistema salva uma cópia do banco atual antes de restaurar, mas avalie a situação antes de prosseguir.

---

### Relação com Outras Abas

- **⚙️ Configurações e Backup** — agendamento e geração de backups regulares
- **🔍 Auditoria** — logs de todas as operações realizadas no sistema

---

### Perguntas Frequentes

**Com que frequência devo verificar a integridade?**  
O sistema verifica automaticamente na inicialização. Use este módulo manualmente apenas ao suspeitar de problemas.

**Onde ficam os backups?**  
Na pasta `backups/` dentro do diretório de instalação do sistema (configurável em ⚙️ Configurações e Backup).

**E se não houver backup válido disponível?**  
O sistema informará que não foi possível restaurar automaticamente. Nesse caso, entre em contato com o suporte: Deyvid Gustavo — (34) 99774-8166.
