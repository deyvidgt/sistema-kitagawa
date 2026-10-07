## Primeiros Passos — Sistema Kitagawa v2026.10.2

Bem-vindo! Este guia cobre o essencial para começar a usar o sistema em poucos minutos.

---

### O que o Sistema faz

| Área | Funcionalidades |
|------|----------------|
| **Ponto** | Registro manual, QR Code, relatórios, espelho de ponto |
| **Colaboradores** | Cadastro completo, escala, férias, feriados, EPI |
| **RH** | Atestados, ocorrências disciplinares, histórico salarial |
| **Financeiro** | Holerite, 13º, férias, rescisão, banco de horas, fechamento mensal |
| **Análise** | Dashboard, alertas, produtividade, absenteísmo |
| **IA** | Previsão de turnover, sazonalidade, análise de CID |
| **Sistema** | Backup automático, auditoria, WhatsApp, configurações |

---

### Primeiro Acesso

```
1. Abra o sistema → tela de login
2. Usuário padrão: admin
   Senha padrão:   admin123
3. ⚠️ Troque a senha imediatamente:
   ⚙️ Configurações → Segurança → Alterar Senha
```

> ⇪ **Dica:** se a senha não funcionar, verifique se o **CapsLock** está ativo — o sistema exibe um aviso amarão na tela de login quando isso acontece.

---

### Configuração Inicial (faça uma vez)

**1. Cadastre os feriados do ano**
```
📅 Feriados → "Carregar Feriados Nacionais" → selecione o ano → Salvar
```

**2. Configure o período operacional**
```
🌾 Período Operacional → cadastre Safra, Entressafra e Manutenção
(usado na análise de sazonalidade da IA)
```

**3. Cadastre os funcionários**
```
👥 Funcionários → "➕ Adicionar" (um a um)
— ou —
👥 Funcionários → "📥 Importar via Excel" (todos de uma vez)
```

**4. Defina as escalas**
```
📋 Escala → selecione o funcionário → configure tipo de escala e data de início
```

**5. Faça backup da configuração**
```
⚙️ Configurações → Backup → "💾 Criar Backup Agora"
```

---

### Fluxo Diário Recomendado

```
08h — Colaboradores registram o ponto (manual ou QR Code)
      ↓
17h — Conferência dos registros do dia
      ✏️ Registrar Ponto → ajuste pendências
      ↓
Semanal — Revisar banco de horas e alertas
           📊 Dashboard → 🚨 Alertas
      ↓
Mensal — Fechamento e geração dos holerites
          📅 Fechamento de Mês → 💰 Pagamentos
```

---

### Atalhos Úteis

| O que fazer | Caminho |
|-------------|---------|
| Ver registros de hoje | ✏️ Registrar Ponto → selecione colaborador e data atual |
| Consultar holerite | 💰 Pagamentos → Gerar Holerite PDF |
| Ver quem faltou | 📊 Dashboard → 🚨 Alertas → "Ponto Pendente" |
| Exportar espelho de ponto | 📄 Relatórios de Ponto → Baixar PDF |
| Trocar senha | Menu lateral → 🔑 Alterar Senha |

---

### Suporte

📞 Deyvid Gustavo — **(34) 99774-8166**  
Atendimento via WhatsApp em horário comercial.

Para bugs ou sugestões, acesse `⚙️ Configurações → Sobre o Sistema`.
