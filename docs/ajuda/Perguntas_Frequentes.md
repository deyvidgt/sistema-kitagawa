## Perguntas Frequentes

---

### Ponto e Registros

**Por que o sistema calculou 7h em vez de 8h no turno noturno?**  
Jornadas de 4h ou mais recebem automaticamente 1h de desconto de intervalo quando não há batida de almoço registrada. Para registrar sem desconto, informe o horário de almoço explicitamente.

**O colaborador trabalhou no domingo — por que não gerou 100%?**  
Verifique se o domingo foi cadastrado como dia de trabalho na **Escala**. O sistema precisa saber que era dia ativo para classificar como H3 (100%).

**Como corrijo um registro com hora errada?**
```
✏️ Registrar Ponto → selecione colaborador e data
→ Clique no registro → "✏️ Editar" → ajuste → Salvar
```
Toda alteração fica registrada na **Auditoria** com o usuário responsável.

**Por que a senha não funciona mesmo digitando corretamente?**  
Verifique se o **CAPS LOCK** está ativo — a senha é sensível a maiúsculas e minúsculas. Na tela de login, um aviso amarelo ⇪ aparece automaticamente quando o CapsLock está ligado.

---

### Funcionários

**Como importar vários funcionários de uma vez?**
```
👥 Funcionários → "📥 Importar via Excel"
→ Baixe o modelo → preencha → faça upload
```
O sistema reconhece variações de nome de coluna (NOME, nome, FUNCIONARIO, etc.).

**Apareceu o erro "no such column: rg" ao editar funcionário.**  
Era um bug corrigido nas versões anteriores. Reinicie o sistema — a migração será aplicada automaticamente e os campos de documentos (RG, PIS, CTPS, etc.) serão criados no banco.

---

### Downloads no Executável

**Clico no botão de download e nada acontece.**  
O executável usa WebView2, que bloqueia downloads nativos. Os arquivos são salvos automaticamente na pasta **`exports/`** ao lado do executável e abertos com o programa padrão do Windows.

---

### EPI

**Por que não consigo registrar entrega de EPI?**  
Verifique se o EPI tem estoque disponível no catálogo. O sistema bloqueia entregas quando `estoque = 0`.

**O CA do capacete venceu — o que fazer?**  
O EPI com CA vencido aparece no painel **⚠️ Alertas** com ícone ⛔. Providencie a renovação do CA junto ao fabricante antes de continuar fornecendo o item.

---

### Pagamentos e Cálculos

**O IRRF do colaborador estava sendo descontado mas agora zerou.**  
A partir de 01/01/2026, a Lei 15.270/2025 criou isenção total para salários brutos até R$ 5.000/mês. Colaboradores nessa faixa têm IRRF = R$ 0,00 por lei — o sistema aplica essa regra automaticamente. Veja detalhes em **📋 Tabelas INSS e IRRF**.

**O 13º proporcional zerou na rescisão por justa causa.**  
Correto — pela CLT art. 482, demissão por justa causa não gera direito ao 13º proporcional.

**A multa FGTS de 40% apareceu zerada na rescisão.**  
O campo **"FGTS Acumulado"** deve ser preenchido com o saldo real da conta FGTS do colaborador (extrato da CAIXA). O sistema pré-preenche com uma estimativa, mas o valor real pode ser diferente.

**Como gerar o holerite de um mês já fechado?**
```
💰 Pagamentos e Trabalhistas → selecione mês e ano → "📄 Gerar Holerite"
```
É possível gerar holerites de qualquer mês passado.

---

### IA Avançada

**Os gráficos aparecem mas o texto de análise não.**  
Verifique se a chave `ANTHROPIC_API_KEY` está configurada em `⚙️ Configurações → IA`. Sem a chave, os gráficos ficam disponíveis mas a análise textual não é gerada.

**O score de turnover de um colaborador está alto mas ele não tem intenção de sair.**  
O score é baseado em indicadores comportamentais (faltas, atrasos, atestados, banco de horas negativo). É um **sinal de alerta** para uma conversa de acompanhamento, não uma certeza.

---

### Backup e Segurança

**Onde ficam os backups automáticos?**  
Na pasta `backups/` ao lado do executável. São criados automaticamente a cada inicialização (mantendo os últimos 7).

**Como fazer backup manual?**
```
⚙️ Configurações → Backup → "💾 Criar Backup Agora"
```

**Como restaurar um backup antigo?**
```
⚙️ Configurações → Backup → "📋 Gerenciar Backups"
→ Selecione o backup → "⬆️ Restaurar"
```
⚠️ Um backup de segurança é criado automaticamente antes da restauração.

---

### Sistema

**O sistema ficou lento após muitos meses de uso.**
```
⚙️ Configurações → Manutenção → "🔧 Otimizar Banco"
```
Executa VACUUM e ANALYZE no SQLite, liberando espaço e atualizando estatísticas.

**Como ver quem alterou um registro?**
```
🔍 Auditoria → filtre por usuário, data ou tipo de ação
```
Todas as operações de criação, edição e exclusão são registradas com timestamp e usuário responsável.

**Como atualizar as tabelas de INSS e IRRF após nova portaria?**
```
⚙️ Configurações → "📋 Tabelas Legais"
→ Edite os valores e salve — vigência imediata
```
