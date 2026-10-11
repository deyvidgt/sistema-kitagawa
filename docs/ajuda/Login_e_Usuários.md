# 🔑 Login, Usuários e Perfis de Acesso

> **📌 Em resumo:** cada pessoa entra com **usuário e senha** próprios. O **perfil** do usuário define quais telas aparecem no menu (ex.: o perfil *Financeiro* não vê SST; o *Mecânico* só vê o Estoque de Peças). O gestor cria usuários, troca perfis, redefine senhas e desativa acessos em **👤 Usuários & Permissões**.
>
> **Quem usa:** todos (login); gestor/administrador (usuários). **Onde fica:** tela de login e menu **👤 Usuários & Permissões**.

---

## Entrar no sistema

1. Abra o sistema (navegador ou atalho).
2. Digite **Usuário** e **Senha** e clique em **🔑 Entrar**.

- Um aviso aparece se o **CapsLock** estiver ligado — a senha diferencia maiúsculas de minúsculas.
- Depois de **5 tentativas erradas** seguidas, o login fica bloqueado por **60 segundos**.
- O login **continua salvo no navegador** (inclusive depois de fechar e abrir) até você clicar em **🚪 Sair** na barra lateral ou ficar muito tempo sem usar (o prazo é definido pelo gestor).

### Primeira vez (sistema novo)
Se ainda não existe nenhum usuário, aparece **"Primeiro acesso — configure o administrador"**: escolha usuário e senha (mínimo 6 caracteres), confirme e clique em **✅ Criar e Entrar**. Esse usuário tem acesso total.

---

## Perfis de acesso

| Perfil | O que acessa |
|---|---|
| 🛡️ **Administrador** | Tudo, inclusive usuários e configurações |
| 🔐 **Gestor** | Acesso total |
| 🚀 **RH Estratégico** | Todo o RH, exceto configurações do sistema |
| 👤 **RH Operacional** | Ponto, SST e funcionários (sem a parte financeira) |
| 💰 **Financeiro** | Folha, cálculos e obrigações legais |
| 🔑 **Operador** | Leitura básica (ponto, consultas) |
| 📦 **Almoxarifado** | Estoque de Peças e Oficina |
| 🔧 **Mecânico** | Peças, saídas, O.S. e pneus |
| 🌱 **Insumos** | Controle de insumos agrícolas |

As telas **Início** e **Ajuda** aparecem para todos. O mapa completo, tela por tela, está em **👤 Usuários & Permissões › 📋 Mapa de Acesso**.

---

## Gerenciar usuários (gestor)

Em **👤 Usuários & Permissões**:

| Aba | O que fazer |
|---|---|
| 👤 **Usuários** | Buscar, **➕ Novo Usuário**, **🔑 Alterar Senha**, desativar/reativar, excluir; **Redefinir** a senha de alguém sem saber a atual; **Criar usuário de emergência** (se todos os gestores ficaram sem acesso); definir as **horas de inatividade até o logout** |
| 🎭 **Perfis por Usuário** | Escolher o perfil de cada usuário |
| 📋 **Mapa de Acesso** | Ver quais telas cada perfil abre |

> Desative em vez de excluir quem saiu: o usuário não entra mais, mas o histórico da Auditoria continua com o nome dele.

---

## Problemas de acesso

| Problema | Solução |
|---|---|
| Esqueci a senha | Peça ao gestor: *Usuários & Permissões › 👤 Usuários › Redefinir* |
| "Muitas tentativas falhas" | Espere 60 segundos |
| Uma tela sumiu do menu | Seu perfil não tem acesso — peça ao gestor |
| O login não fica salvo | O navegador está bloqueando dados do site (modo anônimo ou limpeza automática) |
| Quero trocar minha senha (não sou gestor) | Peça ao gestor para redefini-la |

---

## Boas práticas

- Um usuário **por pessoa** — nunca compartilhe senha. Toda ação fica na **🔍 Auditoria** com o nome de quem fez.
- Dê o **menor perfil** que resolve o trabalho da pessoa.
- Revise os usuários ativos de tempos em tempos e desative quem saiu.
