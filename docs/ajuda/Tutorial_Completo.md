# 📚 Tutorial Completo — Sistema Kitagawa

Este guia complementa os materiais já existentes e foi pensado para funcionar como referência prática de uso diário, onboarding e operação do sistema. Ele reúne o essencial em um único fluxo: primeiro acesso, configuração, ponto, colaboradores, RH, fechamento, backups e boas práticas.

---

## 1. Visão geral do sistema

O Kitagawa é uma plataforma de gestão de ponto e RH com foco em:

- controle de jornada e presença;
- gestão de colaboradores e escalas;
- cálculos trabalhistas e financeiros;
- geração de relatórios e exportações;
- auditoria, alertas, backup e segurança;
- suporte à decisão com dashboards e IA.

Ele foi desenhado para reduzir retrabalho manual, padronizar processos e dar visibilidade operacional para gestores, departamentos de RH e administração.

> O objetivo do sistema não é apenas registrar ponto: ele também ajuda a manter a empresa em conformidade com regras trabalhistas, reduzir erros e organizar o fechamento mensal.

---

## 2. Primeiro acesso e boas-vindas

### 2.1 Como abrir o sistema

No ambiente local, normalmente o acesso é feito em:

```text
http://localhost:8501
```

Se estiver em rede interna, pode ser acessado pelo IP do servidor:

```text
http://IP_DO_SERVIDOR:8501
```

### 2.2 Login inicial

Quando o sistema for aberto pela primeira vez, use o usuário padrão:

- Usuário: `admin`
- Senha: `admin123`

### 2.3 Recomendação imediata

Assim que entrar, é recomendável:

1. alterar a senha padrão;
2. validar feriados do ano;
3. importar ou cadastrar colaboradores;
4. configurar escalas;
5. criar um backup inicial.

> O sistema registra ações importantes em auditoria e também em logs operacionais, então sempre que houver dúvida sobre uma alteração, é útil verificar a trilha de eventos.

---

## 3. Fluxo de configuração inicial

### 3.1 Configurar feriados

Acesse:

```text
📅 Feriados
```

O sistema usa os feriados para ajustar regras de ponto, principalmente em feriados nacionais e estaduais, que influenciam o cálculo de horas e o conceito de H3/extra.

O ideal é:

- importar os feriados do ano atual;
- revisar municípios ou estados relevantes;
- manter sempre atualizados para evitar erros de cálculo.

### 3.2 Configurar o período operacional

Acesse:

```text
🌾 Período Operacional
```

Essa área organiza contextos operacionais como:

- Safra;
- Entressafra;
- Manutenção;
- outros ciclos da operação.

Isso ajuda em relatórios, dashboards e análise do comportamento da equipe ao longo do ano.

### 3.3 Cadastrar colaboradores

Acesse:

```text
👥 Funcionários
```

Você pode fazer isso de duas formas:

- cadastro individual manual;
- importação em massa via Excel.

Para importação em lote, o ideal é:

1. baixar o modelo disponibilizado;
2. preencher corretamente os campos;
3. validar nome, função, turno, data de admissão e salário;
4. fazer upload e revisar os dados antes de confirmar.

### 3.4 Definir escalas

Acesse:

```text
📋 Escala
```

A escala define o padrão de jornada e o calendário de folgas. Isso é fundamental para:

- geração automática de registros;
- cálculo de horas extras;
- banco de horas;
- planejamento de equipe.

> A data de início da escala é um ponto crítico: se estiver errada, o ciclo passa a ficar deslocado e todos os dias de folga e turnos seguintes podem ficar inconsistentes.

### 3.5 Criar um backup inicial

Acesse:

```text
⚙️ Configurações → Backup
```

O backup inicial é uma medida preventiva. Faça isso antes de grandes alterações, importações em lote ou ajustes de calendário.

---

## 4. Operação diária do sistema

### 4.1 Registrar ponto manualmente

Acesse:

```text
✏️ Registrar Ponto
```

Use esse fluxo quando:

- o colaborador registrou fora do padrão;
- houve ajuste de horário;
- o sistema não capturou a marcação corretamente;
- há ponto pendente para correção.

O usuário escolhe o funcionário, a data e os horários e salva a marcação. Caso o intervalo não seja preenchido, o sistema pode seguir a lógica padrão da jornada configurada.

### 4.2 Gerar registros do mês

Em muitos casos, o recomendado é gerar o mês de forma automática com base na escala e nos parâmetros configurados.

Fluxo:

```text
✏️ Registrar Ponto → Gerar registros do mês
```

Esse processo é útil para:

- economizar tempo em meses recorrentes;
- padronizar horários;
- reduzir erros de lançamento manual.

### 4.3 Acompanhar pendências

A área de dashboard e alertas deve ser revisada periodicamente. Há indicadores para:

- ponto pendente;
- colaboradores sem marcação;
- atrasos e ausências;
- férias próximas;
- feriados e exceções.

Essa revisão diária reduz a necessidade de correções em massa no final do mês.

---

## 5. Gestão de colaboradores

### 5.1 Cadastro e dados básicos

No módulo de funcionários, o cadastro deve conter:

- nome completo;
- função ou cargo;
- data de admissão;
- turno e escala;
- salário base;
- CPF ou identificador sensível quando necessário;
- dados complementares exigidos pela operação.

### 5.2 Ficha do funcionário

A ficha centraliza o histórico e os principais dados de cada colaborador. Ela serve como base para:

- inclusão de afastamentos;
- revisão de férias;
- consulta de atestados;
- acompanhamento de ocorrências;
- histórico de salário;
- organização documental.

### 5.3 Arquivos digitais e documentação

O sistema também permite registrar documentação digitalmente, o que ajuda em:

- contratos;
- documentos pessoais;
- anexos de licença ou prestação de contas;
- histórico documental em um único local.

---

## 6. Escalas, férias e feriados

### 6.1 Escalas

A escalar é o coração do planejamento operacional. Ela define:

- dias trabalhados;
- folgas;
- turnos;
- padrões de jornada.

Se a escala estiver inconsistente, o ponto e o fechamento financeiro podem refletir isso.

### 6.2 Férias

Acesse:

```text
🏖️ Férias
```

Nessa área é possível:

- conferenciar períodos de férias;
- verificar vencimentos;
- analisar pendências;
- validar regras de concessão e pagamentos.

### 6.3 Feriados

Acesse:

```text
📅 Feriados
```

O sistema considera feriados para a lógica de ponto, carga de trabalho e regras de sobrejornada. Em contextos onde o operador necessita ajustar eventos específicos, o cadastro manual também pode ser usado.

---

## 7. RH e ocorrências

### 7.1 Atestados

Acesse:

```text
🩺 Atestados
```

Aqui o sistema permite registrar documentação médica e acompanhar a relação com a jornada, licença, ausência e possíveis ajustes de ponto.

### 7.2 Ocorrências e advertências

Acesse:

```text
⚠️ Ocorrências
```

É o módulo usado para:

- registrar ocorrências disciplinares;
- controlar advertências;
- armazenar histórico e evidências;
- manter organização documental.

### 7.3 EPI, cursos e compliance

O sistema também contempla módulos relacionados a:

- EPI;
- cursos NR;
- CAT;
- PPP;
- compliance e segurança.

Esses módulos ajudam a manter o ambiente de trabalho regular e documentado.

---

## 8. Financeiro e fechamento mensal

### 8.1 Pagamentos e trabalhistas

Acesse:

```text
💰 Pagamentos e Trabalhistas
```

Essa área reúne cálculos e informações relacionadas a:

- folha mensal;
- holerite;
- salário, descontos e benefícios;
- 13º salário;
- férias e rescisão;
- indicadores financeiros.

### 8.2 Fechamento do mês

Acesse:

```text
📅 Fechamento de Mês
```

O fechamento mensal é o momento de consolidar as informações do período. É aqui que o sistema organiza dados para:

- revisão final dos lançamentos;
- conferência de horas extras;
- análise de ajustes e pendências;
- preparação para pagamentos e relatórios.

### 8.3 Banco de horas

Acesse:

```text
⏱️ Banco de Horas
```

Esse módulo cuida do saldo e das movimentações de horas, incluindo:

- créditos e débitos;
- compensações;
- ajustes de jornada;
- acompanhamento de saldo por colaborador.

---

## 9. Relatórios, dashboard e análise

### 9.1 Dashboard principal

O dashboard centraliza indicadores importantes do negócio. A rotina recomendada é:

- revisar alertas diários;
- conferir faltas e atrasos;
- observar escalas problemáticas;
- acompanhar férias e pendências.

### 9.2 Relatórios de ponto

Acesse:

```text
📄 Relatórios de Ponto
```

Use para:

- exportar espelho de ponto;
- conferir jornadas do mês;
- validar horas extras e ausências;
- gerar arquivos para auditoria ou envio para gestão.

### 9.3 IA e análise

O sistema também integra funções de análise, previsões e suporte da IA para orientar decisões de gestão e RH. Esse uso deve ser sempre acompanhado por revisão humana.

---

## 10. Segurança, backups e auditoria

### 10.1 Usuários e permissões

Acesse:

```text
⚙️ Configurações → Usuários e Permissões
```

Defina níveis de acesso com cuidado. Em ambientes corporativos, o ideal é:

- manter menor privilégio necessário;
- separar acesso de gestão de acesso operacional;
- revisar permissões periodicamente.

### 10.2 Auditoria

Acesse:

```text
🔍 Auditoria
```

Essa área mostra ações relevantes do sistema. É a melhor forma de responder perguntas como:

- quem alterou um registro;
- quando foi feita a mudança;
- qual ação foi executada;
- em qual módulo ela ocorreu.

### 10.3 Backup

Acesse:

```text
⚙️ Configurações → Backup
```

O backup deve ser rotina, não exceção. Use:

- backup automático;
- backup manual antes de grandes mudanças;
- restauração apenas em situações controladas e com revisão.

> Sempre mantenha pelo menos uma cópia recente em local seguro fora do ambiente principal.

---

## 11. Boas práticas para operação segura

### Checklist recomendado

- [ ] Usuários e senhas revisados
- [ ] Feriados do ano atual carregados
- [ ] Funcionários cadastrados corretamente
- [ ] Escalas definidas e validadas
- [ ] Ponto revisado diariamente
- [ ] Férias e afastamentos conferidos
- [ ] Backup semanal ou antes de alterações críticas
- [ ] Dashboard revisado com rotina de gestão

### Regras úteis

- nunca altere dados críticos sem validar a origem da informação;
- revise registros antes do fechamento do mês;
- mantenha nomes e cargos padronizados;
- registre qualquer excepcionalidade em auditoria ou observações do processo;
- sempre confira o impacto de mudanças na escala antes de usar em produção.

---

## 12. Problemas comuns e como resolver

### Senha não entra

- verifique se o Caps Lock está ativado;
- confirme se o usuário e a senha estão corretos;
- valide se a conta foi desativada ou alterada.

### Feriados ou escalas inconsistentes

- verifique se a data inicial da escala está correta;
- confirme se o período operacional e os feriados foram carregados;
- revise o calendário do colaborador.

### Ponto com divergência

- consulte a auditoria;
- verifique o registro manual;
- revise se houve importação ou correção automatizada;
- compare com a escala e com o calendário de férias/feriados.

### Backup não aparece

- confirme a pasta de backups do sistema;
- verifique se o processo foi concluído com sucesso;
- revise logs e mensagens do sistema.

---

## 13. Fluxo recomendado para gestão de rotina

### Diariamente

- revisar ponto e pendências;
- ajustar registros incompletos;
- validar faltas, atrasos e ocorrências;
- verificar alertas do dashboard.

### Semanalmente

- conferir banco de horas;
- revisar férias próximas;
- validar faltas e compensações;
- revisar eventos de saúde e segurança.

### Mensalmente

- fechar o período;
- revisar folha e pagamentos;
- conferir ocorrências e afastamentos;
- gerar relatórios finais;
- criar backup de segurança.

---

## 14. Suporte e continuidade

Para continuar aprendendo, consulte as áreas específicas da Central de Ajuda, como:

- Primeiros Passos;
- Registrar Ponto;
- Funcionários;
- Escala;
- Férias;
- Fechamento de Mês;
- Pagamentos e Trabalhistas;
- Configurações e Backup;
- Perguntas Frequentes.

> O melhor uso do sistema acontece quando o usuário combina o tutorial geral com a consulta direta em cada módulo específico.

---

## 15. Resumo executivo

Se você estiver começando agora, o caminho mais seguro é:

1. abrir o sistema e trocar a senha;
2. importar feriados e configurar o período operacional;
3. cadastrar funcionários e escalas;
4. gerar ou validar o ponto do mês;
5. revisar alerts e dashboard;
6. fechar o mês com conferência e backup.

Esse ciclo simples, quando bem executado, reduz erros operacionais e melhora a qualidade da gestão de RH e ponto.
