## Configurações e Backup

Painel central de configuração do sistema, segurança, tabelas legais e backup de dados.

---

### Seções Disponíveis

| Seção | O que configura |
|-------|----------------|
| 👤 Usuários | Criar, editar, desativar usuários e redefinir senhas |
| 🔒 Segurança | Alterar própria senha |
| 📋 Tabelas Legais | INSS, IRRF, FGTS, salário mínimo |
| 🤖 IA / Anthropic | Chave de API para análise textual |
| 💬 WhatsApp | Token e configurações de envio |
| 🎨 Aparência | Tema claro/escuro, tamanho da janela |
| 🔧 Manutenção | Otimizar banco, limpar cache |
| 💾 Backup | Criar, listar e restaurar backups |
| 📜 Sobre | Versão, créditos e informações técnicas |

---

### Gerenciar Usuários *(somente admin)*

```
⚙️ Configurações → "👤 Usuários"
  → Criar:    nome + nível + senha inicial
  → Editar:   alterar nível (admin / gestor / operador)
  → Redefinir senha: selecione o usuário → "🔑 Redefinir"
  → Desativar: toggle → usuário não consegue mais fazer login
```

> Usuários desativados preservam o histórico de auditoria.

---

### Tabelas Legais

```
⚙️ Configurações → "📋 Tabelas Legais"
  → Visualize as faixas de INSS e IRRF vigentes
  → Edite valores manualmente após novas portarias
  → Clique em "💾 Salvar" — vigência imediata
  → "🔄 Estimar próximo ano" — aplica INPC automaticamente
```

**Tabelas configuráveis:**
- Faixas e alíquotas INSS (4 faixas progressivas)
- Faixas, alíquotas e deduções IRRF
- Redutor Lei 15.270/2025 (isenção até R$ 5.000)
- Salário mínimo, FGTS, aviso prévio
- Dedução por dependente (IRRF)

> Backup automático do JSON anterior é criado a cada salvamento.

---

### Chave de API — IA Avançada

```
⚙️ Configurações → "🤖 IA / Anthropic"
  → Cole a chave ANTHROPIC_API_KEY
  → Clique em "✅ Salvar"
```

Ou edite diretamente o arquivo `.streamlit/secrets.toml`:
```toml
ANTHROPIC_API_KEY = "sk-ant-..."
```

Sem a chave, os gráficos funcionam normalmente — apenas o texto analítico da IA fica indisponível.

---

### Backup

**Backup automático:** criado a cada inicialização do sistema, mantendo os últimos 7.

**Backup manual:**
```
⚙️ Configurações → Backup → "💾 Criar Backup Agora"
```

**Restaurar:**
```
⚙️ Configurações → Backup → "📋 Gerenciar Backups"
  → Selecione o arquivo → "⬆️ Restaurar"
```
> Um backup de segurança é criado automaticamente antes de qualquer restauração.

**Localização:** pasta `backups/` ao lado do executável.

---

### Manutenção do Banco

```
⚙️ Configurações → Manutenção → "🔧 Otimizar Banco"
  → Executa VACUUM + ANALYZE no SQLite
  → Recomendado mensalmente ou quando o sistema ficar lento
```

---

### Aparência

```
⚙️ Configurações → "🎨 Aparência"
  → Tema: Claro | Escuro | Automático (segue o sistema)
  → Tamanho da janela: Normal | Expandido | Tela Cheia
```

O tema é salvo localmente e persiste entre sessões.

---

### Sobre o Sistema

```
⚙️ Configurações → "📜 Sobre"
  → Versão atual: v2026.5
  → Data de atualização
  → Informações do banco de dados
  → Link para o suporte
```

Suporte: **Deyvid Gustavo — (34) 99774-8166**
