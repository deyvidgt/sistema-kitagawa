# 🔐 Usuários & Permissões

> **📌 Em resumo:** aqui você **cria os logins**, **troca senhas**, **desativa** quem saiu e define o **perfil** de cada pessoa — o perfil decide **quais telas aparecem no menu** dela (ex.: o financeiro vê folha e obrigações; o mecânico vê só o Estoque de Peças).
>
> **Quem usa:** administrador / gestor. Outros usuários só conseguem trocar a própria senha. **Onde fica:** menu **🔐 Usuários & Permissões**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 👤 **Usuários** | Criar, listar, trocar senha, desativar/reativar e excluir logins; reset de emergência; tempo de sessão |
| 🎭 **Perfis por Usuário** | Escolher o perfil de cada um (o que ele pode ver) |
| 📋 **Mapa de Acesso** | Ver a lista de telas liberadas para cada perfil |

---

## Criar um usuário (passo a passo)

1. Em **👤 Usuários**, abra **➕ Novo Usuário**.
2. Digite o **Nome de usuário** (é o que a pessoa digita no login).
3. Em **Nível**, escolha **👤 Operador** ou **🔐 Gestor** — gestor pode gerenciar usuários.
4. Digite a **Senha** duas vezes (mínimo **6 caracteres**) e clique em **➕ Criar Usuário**.
5. Vá em **🎭 Perfis por Usuário**, escolha o **perfil** da pessoa e clique em **Salvar**.

> ⚠️ Sem o passo 5, um operador fica com o perfil *Operador* (leitura básica). Defina sempre o perfil certo.

---

## Os perfis

| Perfil | O que vê |
|---|---|
| 🛡️ **Administrador** | Tudo, inclusive usuários e configurações |
| 🔐 **Gestor** | Tudo |
| 🚀 **RH Estratégico** | Todo o RH (cadastro, ponto, folha, obrigações, SST, análises, Auditoria) — sem as telas de sistema |
| 👤 **RH Operacional** | Funcionários (inclui Recrutamento e Desligamento), ponto, férias, rescisão, SST (inclui Transporte Rural), ocorrências — sem folha financeira |
| 💰 **Financeiro** | Folha, FGTS, fechamento, rescisão, benefícios, obrigações legais e custos |
| 🔑 **Operador** | Leitura básica: ponto, escala, férias, atestados, ocorrências, alertas |
| 📦 **Almoxarifado** | Só **🔧 Estoque de Peças** (peças e oficina) |
| 🔧 **Mecânico** | Só **🔧 Estoque de Peças** (peças, saídas, O.S. e pneus) |
| 🌱 **Insumos** | Só **🌱 Insumos Agrícolas** e **🌾 Lavoura** |

**Início** e **Ajuda** aparecem para todos. A lista exata de cada perfil está em **📋 Mapa de Acesso**. Administrador e Gestor entram nos módulos de estoque como administradores deles.

---

## Gerenciar quem já tem acesso

Na lista de **👥 Usuários** (com busca e filtro *Todos / Ativo / Inativo*), cada pessoa tem três botões:

- **🔑** — definir uma nova senha para ela (sem precisar da senha antiga);
- **🔕** — **desativar**: a pessoa não entra mais, mas o histórico dela continua na Auditoria (**🔔** reativa);
- **🗑️** — **excluir** de vez (não tem volta). Prefira desativar.

Em **🎭 Perfis por Usuário** também dá para **Desativar** e, em *Usuários inativos*, **Reativar**.

**Trocar a própria senha:** aba **🔑 Alterar Senha → Alterar minha própria senha** (pede a senha atual).

---

## 🔑 Reset de Emergência e ⏱️ Tempo de Sessão

Só para usuários de nível **gestor**, abaixo da lista:

- **🔑 Reset de Emergência** — escolha o usuário, digite a nova senha e **🔑 Redefinir**. Se o usuário estava inativo, ele é **reativado** junto (se a reativação falhar, aparece o aviso *A senha mudou, mas o usuário continua inativo* — clique em **🔑 Redefinir** de novo). Em **➕ Criar novo usuário de emergência** dá para criar um acesso novo caso todos os gestores estejam bloqueados.
- **🔐 Tempo de Sessão** — quantas horas sem uso até o sistema pedir login de novo (1 a 72; padrão **8 h**). Clique em **💾 Salvar**; vale depois que o sistema reiniciar.

---

## ❓ Perguntas frequentes

**Mudei o perfil e a pessoa ainda vê as telas antigas.**
Peça para ela **sair e entrar de novo** no sistema.

**Esqueci a senha do administrador.**
Outro gestor redefine pelo **🔑 Reset de Emergência**. Se ninguém conseguir entrar, chame o suporte: **Deyvid Gustavo — (34) 99774-8166**.

---

### As outras abas da tela

**🎭 Perfis por Usuário**

<!-- print: Permissoes_RBAC_Perfis_por_Usuario | 🎭 Perfis por Usuário -->

**📋 Mapa de Acesso**

<!-- print: Permissoes_RBAC_Mapa_de_Acesso | 📋 Mapa de Acesso -->
