# 🔐 Usuários & Permissões

Tudo relacionado a acesso fica na aba **Usuários & Permissões** (menu principal, só admin/gestor), com quatro áreas:

- **👤 Usuários** — cadastrar, editar e remover acessos; **Reset de Emergência** (redefinir senha sem saber a atual / criar usuário break-glass) e **Tempo de Sessão** (horas até novo login)
- **🎭 Perfis por Usuário** — define o perfil RBAC de cada usuário
- **📋 Mapa de Acesso** — mostra quais módulos cada perfil enxerga

> A gestão de usuários antes ficava em Configurações — foi consolidada aqui.

---

## Permissões e Perfis de Acesso (RBAC)

Controle de acesso baseado em perfis — cada usuário tem acesso apenas aos módulos do seu perfil.

---

### Perfis Disponíveis

| Perfil | Ícone | Descrição |
|--------|-------|-----------|
| **admin** | 🛡️ | Administrador — sistema completo + gerenciar usuários |
| **gestor** | 🔐 | Acesso total a todos os módulos operacionais |
| **rh_estrategico** | 🚀 | RH completo exceto configurações do sistema |
| **rh_operacional** | 👤 | Ponto, SST, funcionários (sem dados financeiros) |
| **financeiro** | 💰 | Folha, cálculos e obrigações legais |
| **operador** | 🔑 | Leitura básica — apenas registrar ponto e consultar |

---

### Tabela de Acesso por Módulo

#### Colaboradores

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Funcionários | ✅ | ✅ | ✅ | ✅ | ✅ ver | ✅ ver |
| Ficha do Funcionário | ✅ | ✅ | ✅ | ✅ | — | — |
| Uniformes | ✅ | ✅ | ✅ | ✅ | — | — |
| Aprovações | ✅ | ✅ | ✅ | ✅ | — | — |
| Organograma | ✅ | ✅ | ✅ | ✅ | — | — |
| Onboarding | ✅ | ✅ | ✅ | ✅ | — | — |
| Afastamentos | ✅ | ✅ | ✅ | ✅ | — | — |
| Advertências | ✅ | ✅ | ✅ | ✅ | — | — |
| Importar Funcionários | ✅ | ✅ | ✅ | ✅ | — | — |

#### Ponto e Jornada

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Registrar Ponto | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| QR Ponto | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| Relatórios de Ponto | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| Banco de Horas | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| Escala | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| Jornada 12x36 | ✅ | ✅ | ✅ | ✅ | — | — |
| Feriados | ✅ | ✅ | ✅ | ✅ | — | ✅ |

#### Financeiro e Folha

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Folha Mensal | ✅ | ✅ | ✅ | — | ✅ | — |
| Pagamentos e Trabalhistas | ✅ | ✅ | ✅ | — | ✅ | — |
| Fechamento de Mês | ✅ | ✅ | ✅ | — | ✅ | — |
| Guia do FGTS | ✅ | ✅ | ✅ | — | ✅ | — |
| Calculadora de Rescisão | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| Férias | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| CAGED | ✅ | ✅ | ✅ | ✅ | — | — |
| Benefícios VT/VA | ✅ | ✅ | ✅ | — | ✅ | — |
| Comparativo de Folha | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| Tabelas Legais | ✅ | ✅ | ✅ | ✅ | ✅ | — |

#### SST e Saúde

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Atestados | ✅ | ✅ | ✅ | ✅ | — | — |
| EPI | ✅ | ✅ | ✅ | ✅ | — | — |
| CNH | ✅ | ✅ | ✅ | ✅ | — | — |
| Cursos NR | ✅ | ✅ | ✅ | ✅ | — | — |
| Ordem de Serviço | ✅ | ✅ | ✅ | ✅ | — | — |
| PGRTR/PCMSO/LTCAT | ✅ | ✅ | ✅ | ✅ | — | — |
| Ambiental | ✅ | ✅ | ✅ | ✅ | — | — |
| CAT | ✅ | ✅ | ✅ | ✅ | — | — |
| PPP | ✅ | ✅ | ✅ | ✅ | — | — |
| Compliance SST | ✅ | ✅ | ✅ | ✅ | — | — |
| Agenda de Exames | ✅ | ✅ | ✅ | ✅ | — | — |
| NR-31 Rural | ✅ | ✅ | ✅ | ✅ | — | — |
| Ferramentas Rastreáveis | ✅ | ✅ | ✅ | ✅ | — | — |
| Monitoramento de Calor | ✅ | ✅ | ✅ | ✅ | — | — |
| DDS | ✅ | ✅ | ✅ | ✅ | — | — |

#### Obrigações Legais

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Contrato PDF | ✅ | ✅ | ✅ | — | ✅ | — |
| e-Social XML | ✅ | ✅ | ✅ | — | ✅ | — |
| DIRF | ✅ | ✅ | ✅ | — | ✅ | — |
| GFIP/SEFIP | ✅ | ✅ | ✅ | — | ✅ | — |
| CNAB 240 | ✅ | ✅ | ✅ | — | ✅ | — |
| Cotas Sociais | ✅ | ✅ | ✅ | ✅ | — | — |

#### RH Estratégico

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Simulador de Reajuste | ✅ | ✅ | ✅ | — | — | — |
| Provisões Automáticas | ✅ | ✅ | ✅ | — | ✅ | — |
| Cargos e Salários | ✅ | ✅ | ✅ | — | — | — |
| Avaliação 360° | ✅ | ✅ | ✅ | — | — | — |
| PDI | ✅ | ✅ | ✅ | — | — | — |
| 9-Box Matrix | ✅ | ✅ | ✅ | — | — | — |
| Gestão de Contratos | ✅ | ✅ | ✅ | — | — | — |
| Risco de Turnover | ✅ | ✅ | ✅ | — | — | — |
| Heatmap Absenteísmo | ✅ | ✅ | ✅ | — | — | — |
| Planejamento de Sucessão | ✅ | ✅ | ✅ | — | — | — |
| Relatório Executivo | ✅ | ✅ | ✅ | — | ✅ | — |
| Previsão de Folha | ✅ | ✅ | ✅ | — | ✅ | — |

#### Análise e IA

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Dashboard | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Alertas | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Absenteísmo | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| Produtividade | ✅ | ✅ | ✅ | — | — | — |
| IA Avançada | ✅ | ✅ | ✅ | — | — | — |
| Chatbot RH | ✅ | ✅ | ✅ | ✅ | — | — |
| Burnout | ✅ | ✅ | ✅ | — | — | — |
| KPIs de RH | ✅ | ✅ | ✅ | — | — | — |
| Auditoria | ✅ | ✅ | ✅ | — | — | — |

#### Sistema

| Módulo | admin | gestor | rh_estrategico | rh_operacional | financeiro | operador |
|--------|:-----:|:------:|:--------------:|:--------------:|:----------:|:--------:|
| Configurações | ✅ | ✅ | — | — | — | — |
| Gerenciar Backups | ✅ | ✅ | — | — | — | — |
| Saúde do Sistema | ✅ | ✅ | — | — | — | — |
| Changelog | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Permissões RBAC | ✅ | — | — | — | — | — |

---

### Gerenciar Perfis de Usuário

```
⚙️ Configurações → aba "👤 Usuários"  (somente admin)

  Criar usuário:  nome + senha + perfil RBAC
  Editar perfil:  selecione o usuário → altere o perfil → Salvar
  Desativar:      toggle ao lado do nome (histórico preservado)
  Redefinir senha: botão 🔑 ao lado do usuário
```

> Usuários com perfil `admin` podem gerenciar outros usuários. Perfis `gestor` e abaixo não têm acesso à tela de usuários.

---

### Trocar Senha (qualquer perfil)

```
Menu lateral → "🔑 Alterar Senha"
  → Informe senha atual
  → Digite nova senha (mínimo 6 caracteres)
  → Confirme → "✅ Alterar"
```
