# 📋 MANUAL DO USUÁRIO — SISTEMA KITAGAWA

> **Sistema de Controle de Ponto e Gestão de RH**  
> Versão 2026.10.1 · Desenvolvido por DGT  
> 📞 Suporte: Deyvid Gustavo — **(34) 99774-8166**

---

## 📌 ÍNDICE

| Seção | Conteúdo |
|-------|---------|
| [1. Visão Geral](#1-visão-geral) | O que o sistema faz |
| [2. Primeiros Passos](#2-primeiros-passos) | Configuração inicial passo a passo |
| [3. Login e Usuários](#3-login-e-usuários) | Acesso, níveis e segurança |
| [4. Registro de Ponto](#4-registro-de-ponto) | 6 formas de lançar o ponto |
| [5. Gestão de Funcionários](#5-gestão-de-funcionários) | Cadastro e administração |
| [6. Escalas de Trabalho](#6-escalas-de-trabalho) | Tipos e configuração |
| [7. Relatórios de Ponto](#7-relatórios-de-ponto) | Espelho, exportação |
| [8. Dashboard e Alertas](#8-dashboard-e-alertas) | KPIs e alertas automáticos |
| [9. Fechamento de Mês](#9-fechamento-de-mês) | Consolidação e DRE contábil |
| [10. Pagamentos Trabalhistas](#10-pagamentos-trabalhistas) | Holerite, 13º, rescisão |
| [11. Férias e Feriados](#11-férias-e-feriados) | Controle de férias e calendário |
| [12. Banco de Horas](#12-banco-de-horas) | Saldo e movimentação |
| [13. Atestados Médicos](#13-atestados-médicos) | Registro e controle |
| [14. Ocorrências](#14-ocorrências) | Advertências e suspensões |
| [15. QR Ponto](#15-qr-ponto) | Batida pelo celular |
| [16. WhatsApp](#16-whatsapp) | Notificações |
| [17. Auditoria](#17-auditoria) | Log de todas as ações |
| [18. Configurações e Backup](#18-configurações-e-backup) | Sistema e segurança |
| [19. Regras de Cálculo](#19-regras-de-cálculo) | H1, H2, H3 e multiplicadores |
| [20. Tabelas INSS e IRRF 2026](#20-tabelas-inss-e-irrf-2026) | Valores vigentes |
| [21. Período Operacional](#21-período-operacional) | Safra, entressafra, manutenção |
| [22. Dicas Práticas](#22-dicas-práticas) | Boas práticas de uso |
| [23. Solução de Problemas](#23-solução-de-problemas) | Erros mais comuns |
| [24. Perguntas Frequentes](#24-perguntas-frequentes) | FAQ |

---

## 1. VISÃO GERAL

O **Sistema Kitagawa** é uma plataforma completa de gestão de ponto e RH que centraliza tudo que a empresa precisa para controlar jornada, calcular pagamentos e manter a conformidade trabalhista.

### O que o sistema faz

✅ Registro de ponto: manual, automático, OCR, QR Code, Google Forms  
✅ Cálculo automático de horas normais, extras 50%, extras 100% e adicional noturno  
✅ Espelho de ponto individual e consolidado (Excel e PDF)  
✅ Holerite PDF com INSS, IRRF e descontos calculados automaticamente  
✅ Cálculo de 13º salário, férias proporcionais e rescisão contratual  
✅ Controle de férias com alertas automáticos de vencimento  
✅ Banco de horas com movimentação manual e automática  
✅ Atestados médicos integrados à escala e ao relatório de absenteísmo  
✅ Ocorrências disciplinares com geração de PDF formal  
✅ Notificações via WhatsApp (Web ou API Business)  
✅ Auditoria completa de todas as ações do sistema  
✅ Backup automático e manual do banco de dados  
✅ Dashboard com KPIs, gráficos e alertas inteligentes  
✅ Excel Contábil (DRE) pronto para enviar ao escritório de contabilidade  

### Como acessar

```
Na mesma máquina do servidor:  http://localhost:8501
Na rede da empresa:             http://IP_DO_SERVIDOR:8501
                                (IP exibido no rodapé da barra lateral)
```

---

## 2. PRIMEIROS PASSOS

Siga esses passos **na primeira vez** que usar o sistema. Faça na ordem indicada.

### 2.1 — Definir o Estado (Feriados Estaduais)

O estado determina quais feriados estaduais são aplicados nos cálculos.

- Padrão configurado: **MG (Minas Gerais)**
- Para alterar: contate o suporte técnico para modificar em `config.py`

### 2.2 — Importar os Feriados do Ano

```
Menu lateral → 📅 Feriados
  1. Informe o ano (ex.: 2026)
  2. Clique em "🗓️ Importar Feriados"
  3. Para feriados municipais: use "➕ Cadastro Manual"
```

⚠️ Faça isso **antes** de gerar registros de ponto. Feriados definem o tipo H3 (extras 100%).

### 2.3 — Cadastrar os Funcionários

**Opção A — Cadastro manual (um a um):**
```
👥 Funcionários → "➕ Adicionar Novo Funcionário"
  Nome:          JOÃO DA SILVA (sempre em maiúsculo)
  Função:        OPERADOR, TÉCNICO, SUPERVISOR...
  Turno:         T.A, T.B, ADM...
  Escala:        5x2, 6x1, 12x36, ADM...
  Data Admissão: data de contratação
  Salário Base:  valor mensal em R$
  CPF:           opcional — armazenado criptografado (LGPD)
  Clique em "✅ Salvar Novo"
```

**Opção B — Importação em lote via Excel (recomendado para muitos):**
```
⚙️ Configurações → Importação de Dados
  1. Clique em "📋 Baixar Modelo" para obter a planilha formatada
  2. Preencha com os dados de todos os colaboradores
  3. Faça upload → "🚀 Iniciar Importação"
```

💡 O CPF é criptografado (LGPD). Guarde o arquivo `kitagawa.key` em local seguro.

### 2.4 — Configurar a Escala de Cada Funcionário

```
📋 Escala → "⚙️ Configurar Ciclo de Escala"
  1. Selecione o colaborador
  2. Escolha o tipo de escala (5x2, 6x1, 12x36...)
  3. Defina a data de início do ciclo
     ⚠️ Use a data de admissão na primeira configuração
  4. Clique em "✅ Confirmar Nova Escala"
```

⚠️ **Atenção:** a data de início do ciclo é o ponto zero da rotação. Um dia errado desloca todos os dias de folga subsequentes.

### 2.5 — Gerar os Registros do Primeiro Mês

```
✏️ Registrar Ponto → "📅 Gerar Registros do Mês Automaticamente"
  1. Selecione mês e ano
  2. Defina os horários padrão:
     Entrada: 08:00 · Almoço (ida): 12:00 · Retorno: 13:00 · Saída: 17:00
  3. Clique em "🚀 Gerar e Salvar Registros do Mês"
```

### ✅ Checklist de Configuração Inicial

```
[ ] Estado dos feriados configurado (MG ou seu estado)
[ ] Feriados do ano importados
[ ] Funcionários cadastrados (manual ou via Excel)
[ ] Escala configurada para cada colaborador
[ ] Primeiro mês de registros gerado
[ ] Backup inicial realizado
```

---

## 3. LOGIN E USUÁRIOS

### Níveis de Acesso

| Nível | Permissões |
|-------|-----------|
| 🔐 **Gestor** | Acesso total: cadastros, pagamentos, configurações, auditoria, exclusões |
| 👤 **Operador** | Registrar ponto, consultar escala, relatórios de leitura |

### Criar Usuários

```
⚙️ Configurações → "🔑 Gerenciamento de Usuários" → "➕ Novo Usuário"
  Informe: nome de usuário, senha e nível (Gestor ou Operador)
```

### Sessão Persistente

O login é mantido entre recarregamentos do navegador (F5). A sessão expira após **8 horas** de inatividade ou ao clicar em **🚪 Sair**.

### Segurança

- Senhas com **PBKDF2-HMAC-SHA256** (padrão NIST 2023)
- Bloqueio após **5 tentativas** falhas (60 segundos)
- Todas as ações registradas na **Auditoria**

---

## 4. REGISTRO DE PONTO

### 4.1 — Manual (dia a dia)

```
✏️ Registrar Ponto
  1. Selecione o funcionário e a data
  2. Preencha: Entrada · Almoço (ida/retorno) · Saída
  3. Clique em "💾 Salvar Registro"
```

💡 Se não houver intervalo, deixe os campos de almoço em branco. O sistema desconta 1h automaticamente para jornadas ≥ 4h.

### 4.2 — Automático (mês inteiro)

```
✏️ Registrar Ponto → "📅 Gerar Registros do Mês Automaticamente"
  1. Selecione mês e ano
  2. Defina os horários padrão
  3. Clique em "🚀 Gerar e Salvar"
```

Respeita automaticamente: escalas, férias, feriados e dias reais do mês.

### 4.3 — OCR (foto da folha física)

```
✏️ Registrar Ponto → "📸 Importação por Foto"
  1. Selecione o funcionário
  2. Foto: iluminação uniforme, câmera paralela, papel plano
  3. Faça upload (.png ou .jpg)
  4. Clique em "📸 Processar com OCR"
  5. Revise e confirme os horários detectados
```

### 4.4 — Planilha Excel

```
✏️ Registrar Ponto → "📸 Importação por Foto ou Planilha"
  1. Selecione o funcionário
  2. Faça upload do .xlsx
  3. Clique em "📊 Processar Excel"
```

### 4.5 — Google Forms

```
Configuração única:
  1. Google Sheets → Arquivo → Publicar na Web → CSV
  2. Copie o link → cole em .streamlit/secrets.toml:
     GOOGLE_SHEET_URL = "https://docs.google.com/..."
  3. Reinicie o sistema

Uso diário:
  Rodapé da barra lateral → "🔄 Sincronizar Pontos"
```

### 4.6 — QR Code (celular)

Ver seção [15. QR Ponto](#15-qr-ponto).

### 4.7 — Corrigir um Registro Salvo

```
📄 Relatórios de Ponto
  1. Selecione colaborador e mês
  2. Anote o ID do registro na tabela
  3. Expanda "✏️ Gerenciar Registro" → "🔧 Editar"
  4. Informe o ID, corrija os horários → "💾 Salvar"
```

---

## 5. GESTÃO DE FUNCIONÁRIOS

### Cadastro

```
👥 Funcionários → "➕ Adicionar Novo Funcionário"
```

Campos obrigatórios: Nome, Função, Turno, Escala, Data de Admissão, Salário Base.

### Tipos de Escala

| Escala | Ciclo | Descrição |
|--------|-------|-----------|
| 5x2 | 7 dias | Seg.–sex. trabalha, sáb.–dom. folga (mais comum) |
| 6x1 | 7 dias | 6 trabalha, 1 folga |
| 4x2 | 6 dias | 4 trabalha, 2 folga |
| 12x36 | 2 dias | 12h trabalho, 36h folga |
| 24x48 | 3 dias | 24h trabalho, 48h folga |
| 3x3 | 6 dias | 3 trabalha, 3 folga |
| ADM | Fixo | Seg.–sex. normal, sáb.=H2, dom.=H3 |

### Demitir

```
👥 Funcionários → "🔴 Demitir" → informe a data → confirme
```

O histórico de registros é mantido. Colaborador pode ser consultado em "Demitidos".

### Exportar

```
📊 Lista de ativos (Excel)
📊 Lista de demitidos (Excel)
📄 Fichas PDF (individual ou ZIP com todos)
```

---

## 6. ESCALAS DE TRABALHO

### Visualizar o Calendário

```
📋 Escala → selecione ano, mês e equipe
  → Modo Calendário Visual (HTML interativo)
  → Modo Tabela (filtrável)
```

**Cores:**
⬜ Trabalho · 🔵 Folga · 🟣 Férias · 🟡 Atestado · 🔴 Falta · 🟠 Dispensa

### Configurar o Ciclo

```
📋 Escala → "⚙️ Configurar Ciclo de Escala"
  Selecione colaborador, tipo de escala e data de início
  → "✅ Confirmar Nova Escala"
```

### Alterar um Dia Específico

```
📋 Escala → "✏️ Alterar Escala Manualmente"
  Selecione: colaborador, data, novo status
  → "✅ Salvar Alteração"
```

### Exportar

```
🖼️ Mural da Equipe:
  → "📊 Exportar Excel"
  → "📄 PDF Individual" (por funcionário)
  → "📄 PDF Consolidado" (toda a equipe — ideal para mural)
```

---

## 7. RELATÓRIOS DE PONTO

### Consultar o Espelho

```
📄 Relatórios de Ponto
  1. Selecione colaborador, mês e ano
  2. Clique em "🔍 Carregar"
  3. Visualize dia a dia: horários, horas por tipo e status
```

### Resumo Financeiro

| Item | Cálculo |
|------|---------|
| Salário Base | Valor fixo do cadastro |
| Extras 50% | Horas × valor/hora × 1,5 |
| Extras 100% | Horas × valor/hora × 2,0 |
| Noturno | Horas noturnas × valor/hora × 1,2 |
| DSR | Descanso Semanal Remunerado (Súmula 172 TST) |
| 1/3 Férias | Adicional constitucional (se em férias) |
| **Total Bruto** | Soma de todos os proventos |

### Exportar

```
→ "📊 Baixar Excel" — planilha completa
→ "📕 Baixar PDF"  — documento formatado para impressão
```

---

## 8. DASHBOARD E ALERTAS

### KPIs Principais

| Indicador | O que mostra |
|-----------|--------------|
| 👥 Funcionários ativos | Total no período |
| ✅ Registros do mês | Dias lançados |
| ⏰ Horas extras | Total acumulado no mês |
| 🏥 Atestados | Dias de afastamento |

### Alertas Automáticos

| Alerta | Condição | Severidade |
|--------|----------|-----------|
| Ponto pendente | Sem registro em dia útil | 🔴 CRÍTICA |
| Férias vencidas | 12+ meses sem férias | 🔴 CRÍTICA |
| Férias próx. vencimento | 11 meses sem férias | 🟠 ALTA |
| Banco de horas crítico | Saldo > 40h | 🟠 ALTA |
| Alta taxa de atestados | Acima da média | 🟡 MÉDIA |
| 7+ dias consecutivos | Possível violação CLT | 🟡 MÉDIA |
| Contrato exp. vencendo | ≤ 7 dias | 🟡 MÉDIA |

### KPIs de RH (Análise Avançada)

```
📊 Dashboard → seção "Análise Avançada de RH"
  → Taxa de Absenteísmo (meta: ≤ 3%)
  → Turnover (últimos 12 meses)
  → Custo de Extras como % da Folha
  → Ranking de Horas Extras
```

---

## 9. FECHAMENTO DE MÊS

### Pré-requisitos

```
✅ Todos os registros do mês conferidos
✅ Férias, atestados e feriados lançados
✅ Backup recente realizado
```

### Processo

```
📅 Fechamento de Mês
  1. Selecione mês e ano
  2. "🔍 Carregar Registros"
  3. Revise os totais
  4. "✅ Fechar Mês"
```

### Exportações

| Formato | Para quem |
|---------|-----------|
| 📊 Excel Consolidado | Arquivo interno (resumo + individual) |
| 📕 PDF Consolidado | Assinatura e arquivo |
| 📊 Excel Contábil (DRE) | Contador (3 abas: Resumo / DRE / Lançamentos) |
| 📕 PDF Contábil | Escritório de contabilidade |

### Excel Contábil — 3 Abas

**Aba 1 — Resumo por Funcionário:** valores filtrável por colaborador  
**Aba 2 — Por Verba / DRE:** agrupado por equipe e centro de custo  
**Aba 3 — Lançamentos Contábeis:** débito/crédito/histórico prontos para importar

### Recalcular em Lote (após correções)

```
⚙️ Configurações → "🔄 Recalcular Horas — Lote Mensal"
  Selecione o mês → "🔄 Recalcular"
```

---

## 10. PAGAMENTOS TRABALHISTAS

### Holerite

```
💰 Pagamentos → aba "🧾 Gerar Holerite PDF"
  1. Selecione colaborador e mês
  2. Revise descontos (INSS, IRRF, adiantamentos, VT...)
  3. "📄 Gerar Holerite PDF"
```

### 13º Salário

```
💰 Pagamentos → aba "💰 13º Salário"
  Calcula automaticamente:
  → Meses com ≥ 15 dias trabalhados contam como mês cheio
  → 1ª parcela (50% do bruto proporcional — paga até 30/nov)
  → 2ª parcela com INSS e IRRF
  → "📄 Gerar PDF" — extrato completo
```

### Férias Proporcionais

```
💰 Pagamentos → aba "🏖️ Férias Proporcionais"
  Calcula: dias de direito, valor, 1/3 constitucional
  Abono pecuniário disponível se solicitado
```

### Rescisão Contratual

```
💰 Pagamentos → aba "📋 Rescisão Contratual"
  1. Selecione colaborador e data de demissão
  2. Escolha o tipo:
```

| Tipo | Aviso | FGTS + Multa |
|------|-------|-------------|
| Sem justa causa (empresa) | Indenizado ou trabalhado | 40% sobre FGTS |
| Pedido de demissão | Trabalhado pelo empregado | Sem multa |
| Justa causa | Sem aviso | Sem multa |
| Acordo mútuo | 50% do aviso | 20% sobre FGTS |
| Fim de contrato (prazo) | Sem aviso | 50% sobre FGTS |

```
  3. Sistema calcula: saldo, aviso prévio, 13º prop., férias,
     FGTS + multa, INSS e IRRF sobre rescisão
  4. "📄 Gerar PDF" — Termo de Rescisão Contratual
```

### Provisões Mensais

```
💰 Pagamentos → aba "📊 Provisões da Equipe"
  → Custo real mensal por colaborador (salário + encargos)
  → Provisão 13º, férias, FGTS, INSS patronal, RAT + terceiros
  → Gráficos e exportação Excel DRE
```

### Descontos do Holerite

```
💰 Pagamentos → aba "💸 Descontos"
  Tipos: Adiantamento · Vale Transporte · Vale Refeição
         Plano de Saúde · Empréstimos · Outros
  Pode ser valor fixo ou percentual do salário
```

---

## 11. FÉRIAS E FERIADOS

### Agendar Férias

```
🏖️ Férias → "➕ Agendar Férias"
  1. Selecione colaborador
  2. Informe datas de início e fim
  3. "💾 Salvar"
```

Ao salvar: dias marcados na escala, 1/3 constitucional calculado, alertas de vencimento atualizados.

### Alertas de Vencimento

O sistema alerta automaticamente quando um colaborador está:
- **11 meses** sem férias → alerta ALTA (férias prestes a vencer)
- **12+ meses** sem férias → alerta CRÍTICA (férias vencidas — risco de pagamento em dobro)

### Importar Feriados

```
📅 Feriados
  1. Informe o ano
  2. "🗓️ Importar Feriados" — nacionais e estaduais automáticos
  3. "➕ Cadastro Manual" — feriados municipais da cidade
```

---

## 12. BANCO DE HORAS

### Conceito

Horas extras acumuladas para compensação com folgas em vez de pagamento direto.

**Base legal:** CLT art. 59, §2º — compensação em até 6 meses (ou 1 ano por convenção coletiva). Saldo vencido deve ser pago com adicional.

### Visualizar o Saldo

```
⏱️ Banco de Horas → selecione o colaborador
  ✅ Positivo: horas a compensar (crédito)
  ❌ Negativo: horas devidas (débito)
```

### Lançar Movimentação

```
⏱️ Banco de Horas → "➕ Lançar Movimentação"
  Tipo:    Crédito (extras acumuladas) ou Débito (folga compensada)
  Horas:   ex.: 2.5 = 2h30min
  Observação: obrigatória para fins de auditoria
```

---

## 13. ATESTADOS MÉDICOS

### Registrar

```
🩺 Atestados → "➕ Novo Atestado"
  - Funcionário, data início, data fim
  - CID (ex.: J00 = Resfriado)
  - Médico/CRM (opcional)
  - Anexo: foto ou PDF do documento
  → "💾 Salvar Atestado"
```

### Regras Trabalhistas

| Duração | Quem paga |
|---------|-----------|
| Até 15 dias | Empresa paga integralmente |
| A partir do 16º dia | INSS assume (auxílio-doença) |
| Acidente de trabalho | INSS desde o 1º dia + CAT obrigatória |

---

## 14. OCORRÊNCIAS

### Tipos

| Tipo | Quando usar |
|------|-------------|
| Advertência Verbal | Primeira orientação informal |
| Advertência Escrita | Registro formal — reincidência |
| Suspensão | Afastamento temporário sem remuneração |
| Elogio | Reconhecimento formal |
| Outro | Qualquer evento relevante |

### Registrar

```
⚠️ Ocorrências → "➕ Nova Ocorrência"
  Funcionário · Data · Tipo · Descrição detalhada · Anexo
  → "💾 Registrar"
  → "📄 Gerar PDF" — documento com espaço para assinatura
```

### Progressão Disciplinar

```
1ª: Advertência Verbal
2ª: Advertência Escrita
3ª: Suspensão (1 a 30 dias — CLT art. 474)
Reincidência: Rescisão por Justa Causa
```

⚠️ 3 faltas **consecutivas** podem configurar abandono de emprego. Registre cada falta no mesmo dia.

---

## 15. QR PONTO

### Como Funciona

```
[Gestor]
  📱 QR Ponto → QR Code gerado automaticamente (válido 15 min)
  → Exiba na tela ou imprima para o mural

[Colaborador]
  1. Aponta a câmera para o QR (qualquer celular, sem app)
  2. Seleciona o tipo de batida:
     🟢 Entrada · 🟡 Saída Almoço · 🔵 Retorno Almoço · 🔴 Saída
  3. Confirma — registrado com hora do servidor
```

Todas as batidas aparecem na **Auditoria** com origem "QR Ponto".

---

## 16. WHATSAPP

### Modos de Envio

| Modo | Funcionamento | Custo |
|------|--------------|-------|
| WhatsApp Web | Gera link wa.me/ — você confirma | Gratuito |
| API Business | Envio automático pelo servidor | Conta Meta Business |

### Enviar Mensagem

```
💬 WhatsApp
  → Individual: selecione destinatário → escreva ou use template → "📤 Enviar"
  → Em massa: "📣 Disparo em Massa" → filtre equipe → use {nome} → "🚀 Iniciar"
```

### Templates Prontos

📅 Lembrete de ponto · 🏖️ Aviso de férias · 💰 Holerite disponível · ⚠️ Aviso geral · 🎉 Boas-vindas

---

## 17. AUDITORIA

### O que é Registrado

Toda ação crítica: cadastros, edições, exclusões, logins, backups, importações.

Para cada ação: usuário responsável, data/hora, computador de origem, valores antes e depois.

### Consultar

```
🔍 Auditoria
  Filtros: período · usuário · tipo de ação · tabela afetada · texto livre
  → Clique em qualquer linha para ver detalhes completos (antes/depois)
  → "📥 Exportar CSV" — histórico completo
```

---

## 18. CONFIGURAÇÕES E BACKUP

### Backup

```
Automático: criado a cada inicialização → /backups/ (últimos 7 arquivos)
Manual:     ⚙️ Configurações → "💾 Gerar Backup Agora"
Exportar:   ⚙️ Configurações → "📤 Exportar" → "💾 Baixar Banco de Dados"
Restaurar:  ⚙️ Configurações → "📥 Restaurar" → upload .db → "⚠️ Restaurar Agora"
```

⚠️ A restauração **substitui todos os dados atuais**. Sempre faça backup antes.

### Outras Configurações

| Seção | O que faz |
|-------|-----------|
| 📋 Tabelas Legais | Atualizar INSS, IRRF e salário mínimo |
| 🎨 Aparência | Temas: Claro, Escuro, Azul, Verde |
| 📋 Ordem do Menu | Reordenar abas do menu lateral |
| 🖥️ Resolução | Tamanho da janela no KITAGAWA.exe |
| 🔄 Recalcular Lote | Recalcular horas de um mês inteiro |
| 📥 Importação | Importar funcionários via Excel |
| 🔑 Usuários | Criar e gerenciar usuários |
| 🏥 Saúde | Status do sistema (🟢 OK · 🟡 Aviso · 🔴 Erro) |

---

## 19. REGRAS DE CÁLCULO

### Tipos de Dia

| Tipo | Quando | Regra |
|------|--------|-------|
| **H1** | Dias úteis (seg.–sex.) | Até 8h = normal · Acima = extra 50% |
| **H2** | Sábado | Primeiras 2h = extra 50% · Acima = extra 100% |
| **H3** | Domingo ou Feriado | Todas as horas = extra 100% |

### Multiplicadores

| Tipo | Multiplicador | Exemplo (R$13,64/h) |
|------|-------------|---------------------|
| Normal | ×1,0 | R$13,64/h |
| Extra 50% | ×1,5 | R$20,45/h |
| Extra 100% | ×2,0 | R$27,27/h |
| Noturno (22h–5h) | +20% | R$16,36/h |

**Valor da hora** = Salário base ÷ 220h (jornada mensal CLT)

### DSR — Descanso Semanal Remunerado

Calculado automaticamente conforme a **Súmula 172 TST** sobre as horas extras de cada semana.

```
DSR semana = valor extras da semana ÷ dias úteis trabalhados na semana
DSR mensal = soma dos DSRs de todas as semanas
```

### Intervalo de Almoço

- Com batida de intervalo: descontado exatamente conforme registrado
- Sem batida de intervalo: desconto automático de **1 hora** para jornadas ≥ 4h

---

## 20. TABELAS INSS E IRRF 2026

### INSS Progressivo 2026
*(Portaria Interministerial MPS/MF nº 13, de 09/01/2026)*

| Faixa salarial | Alíquota |
|----------------|----------|
| Até R$ 1.621,00 | 7,5% |
| R$ 1.621,01 a R$ 2.902,84 | 9,0% |
| R$ 2.902,85 a R$ 4.354,27 | 12,0% |
| R$ 4.354,28 a R$ 8.475,55 | 14,0% |

**Exemplo — salário R$3.000:**
```
Faixa 1: R$1.621,00 × 7,5%  = R$121,58
Faixa 2: R$1.379,00 × 9,0%  = R$124,11
INSS total:                    R$245,69
```

### IRRF 2026
*(Lei 9.250/95)*

**Base** = Salário bruto − INSS − (dependentes × R$189,59)

| Base de cálculo | Alíquota | Dedução |
|----------------|----------|---------|
| Até R$ 2.259,20 | Isento | — |
| R$ 2.259,21 a R$ 2.826,65 | 7,5% | R$ 169,44 |
| R$ 2.826,66 a R$ 3.751,05 | 15,0% | R$ 381,44 |
| R$ 3.751,06 a R$ 4.664,68 | 22,5% | R$ 662,77 |
| Acima de R$ 4.664,68 | 27,5% | R$ 896,00 |

Dedução por dependente: R$ 189,59

### Salário Mínimo 2026

R$ 1.621,00/mês · R$ 7,37/hora *(Decreto nº 12.302/2025)*

### FGTS

8% sobre remuneração bruta mensal  
Multa rescisória sem justa causa: 40% sobre saldo FGTS  
Multa acordo mútuo: 20% sobre saldo FGTS  

---

## 21. PERÍODO OPERACIONAL

Classifica a fase atual da empresa para contextualizar relatórios e o Dashboard.

| Período | Cor | Quando usar |
|---------|-----|-------------|
| 🌾 Safra | Verde | Operação em plena atividade |
| ⏸️ Entressafra | Amarelo | Pausa entre safras |
| 🔧 Manutenção | Vermelho | Parada técnica programada |

```
🌾 Período Operacional (menu lateral)
  → Clique no período desejado
  → Adicione observação opcional
  → Badge aparece imediatamente no Dashboard
```

O período é apenas informativo — não altera cálculos de horas ou pagamentos.

---

## 22. DICAS PRÁTICAS

1. **Importe os funcionários via Excel** no início — economiza muito tempo com equipes grandes.
2. **Use a geração automática do mês** e ajuste apenas as exceções manualmente.
3. **Configure os feriados no início de cada ano** — evita horas extras calculadas incorretamente.
4. **Faça backup antes de qualquer mudança grande** — restaurar é simples quando necessário.
5. **Use o OCR para folhas físicas** — não precisa redigitar nada, só revisar.
6. **Recalcule em lote após corrigir escalas** — ⚙️ Configurações → Recalcular Lote Mensal.
7. **Registre ocorrências com a data exata** — têm valor jurídico.
8. **Monitore o banco de horas mensalmente** — saldos acima de 6 meses devem ser pagos.
9. **Guarde o `kitagawa.key`** em local seguro — necessário para recuperar CPFs.
10. **Envie o Excel Contábil ao contador no fechamento** — 3 abas prontas para importação.
11. **Configure a ordem do menu** (⚙️ Configurações → Ordem do Menu) conforme sua rotina.
12. **Use a Busca Rápida** (campo no topo direito da tela) para navegar sem usar o menu.
13. **Configure o QR Ponto** para colaboradores sem computador — sem app, funciona em qualquer celular.

---

## 23. SOLUÇÃO DE PROBLEMAS

### Cálculo de horas incorreto

```
Verifique em ordem:
1. Tipo de escala do colaborador (👥 Funcionários → editar)
2. Data de início do ciclo de escala (📋 Escala → Configurar Ciclo)
3. Feriados do mês importados (📅 Feriados)
4. Estado configurado em config.py (padrão: MG)
5. Salário base preenchido no cadastro
```

### Funcionário não aparece na lista

```
Status "Demitido" → pode estar filtrado
→ Use o filtro "Incluir Demitidos" onde disponível
→ Ou verifique em 👥 Funcionários → aba "Demitidos"
```

### INSS ou IRRF inesperado

O cálculo é **progressivo por faixas** (não uma alíquota única). Isso é o correto.

```
Para ver os detalhes: 💰 Pagamentos → Holerite → expanda "Detalhes do Cálculo"
Para verificar tabelas: ⚙️ Configurações → "📋 Tabelas Legais"
```

### Dados sumiram após reiniciar

```
1. Atualize o navegador (F5)
2. Verifique se ponto_funcionarios.db existe na pasta do sistema
3. Se existir: ⚙️ Configurações → "📥 Restaurar" → upload do backup mais recente
4. Em caso de dúvida, contate o suporte ANTES de sobrescrever qualquer coisa
```

### Erro na sincronização com Google Forms (404)

```
1. Google Sheets → Arquivo → Publicar na Web → formato CSV → Publicar
2. Copie o link gerado (diferente do link de compartilhamento)
3. Cole em .streamlit/secrets.toml:
   GOOGLE_SHEET_URL = "https://docs.google.com/spreadsheets/d/ID/export?format=csv&gid=GID"
4. Reinicie o sistema
```

### OCR com baixa precisão

```
Melhorar qualidade:
✓ Iluminação uniforme, sem flash direto
✓ Câmera paralela ao papel, sem inclinação
✓ Papel totalmente plano, sem dobras
✓ Fonte legível (sem manuscrito muito cursivo)
Alternativa: use a importação via planilha Excel
```

### Sistema lento

```
Causas comuns:
→ Muitas abas do navegador abertas
→ Primeiro carregamento do Dashboard (normal — cache criado uma vez)
→ Acesso via rede lenta → tente localhost:8501 na mesma máquina
→ Banco de dados grande → ⚙️ Configurações → Saúde do Sistema para diagnóstico
```

---

## 24. PERGUNTAS FREQUENTES

**P: Como criar um usuário operador para um colaborador acessar o próprio ponto?**  
R: ⚙️ Configurações → Usuários → Novo Usuário → nível Operador. O operador acessa registrar ponto, escala e relatórios de leitura.

**P: Posso acessar o sistema de outro computador na rede?**  
R: Sim. Use o endereço `http://IP:8501` exibido no rodapé da barra lateral.

**P: O que fazer se esquecer a senha do administrador?**  
R: Entre em contato com o suporte técnico. A senha não pode ser recuperada sem acesso ao banco de dados.

**P: Como alterar o salário de um colaborador?**  
R: 👥 Funcionários → localize → ✏️ Editar → altere o Salário Base → 💾 Salvar. A alteração vale a partir da próxima geração de registros.

**P: O sistema funciona sem internet?**  
R: Sim, completamente. Tudo roda localmente. A internet é necessária apenas para sincronizar Google Forms, enviar WhatsApp e importar feriados.

**P: Como fazer para o sistema iniciar automaticamente com o Windows?**  
R: Crie um atalho para `KITAGAWA.exe` (ou para `iniciar_programa.bat`) na pasta de inicialização do Windows: `Win+R → shell:startup → cole o atalho`.

**P: Com que frequência devo fazer backup?**  
R: O sistema faz backup automático a cada inicialização. Para operações críticas (fechamento de mês, rescisões), faça um backup manual adicional.

---

## 📞 SUPORTE TÉCNICO

**Antes de ligar, tenha em mãos:**
- Mensagem de erro exibida na tela (tire um print)
- Última linha do arquivo `logs/kitagawa.log`
- Versão do Python (ex.: 3.11, 3.12)
- Sistema operacional (Windows 10, Windows 11...)

📞 **Deyvid Gustavo:** (34) 99774-8166

---

*Sistema Kitagawa v2026.10.1 — Desenvolvido por DGT · Todos os direitos reservados.*
