## Login e Usuários

---

### Fazer Login

```
1. Abra o sistema (executável ou navegador)
2. Digite seu nome de usuário
3. Digite sua senha
4. Clique em "🔑 Entrar"
```

> ⇪ **Atenção ao CapsLock:** um aviso amarelo aparece automaticamente na tela de login quando o CapsLock está ativo. A senha é sensível a maiúsculas e minúsculas.

---

### Proteção contra Tentativas Excessivas

Após **5 tentativas falhas consecutivas**, o acesso fica bloqueado por **60 segundos**.  
O contador zera a cada login bem-sucedido.

---

### Perfis de Acesso (RBAC)

O sistema usa **6 perfis** com permissões distintas por módulo:

| Perfil | Ícone | O que pode acessar |
|--------|-------|--------------------|
| **admin** | 🛡️ | Sistema completo — inclui criar/excluir usuários, auditoria e configurações avançadas |
| **gestor** | 🔐 | Acesso total a todos os módulos operacionais (exceto gerenciar usuários) |
| **rh_estrategico** | 🚀 | RH completo: ponto, SST, funcionários, folha, obrigações legais, análises — **sem** configurações do sistema |
| **rh_operacional** | 👤 | Ponto, SST, funcionários, férias, atestados, ocorrências — **sem** dados financeiros |
| **financeiro** | 💰 | Folha, fechamento, FGTS, rescisão, obrigações legais (DIRF, GFIP, e-Social, CNAB) — **sem** SST |
| **operador** | 🔑 | Leitura básica: registrar ponto, consultar dashboard, ver férias e alertas |

> Para ver a tabela completa módulo por módulo, acesse **⚙️ Sistema → Permissões RBAC** no menu.

---

### Trocar sua Senha

```
Menu lateral → "🔑 Alterar Senha"
  → Informe a senha atual
  → Digite e confirme a nova senha (mínimo 6 caracteres)
  → Clique em "✅ Alterar"
```

---

### Gerenciar Usuários *(somente admin)*

```
⚙️ Configurações → "👤 Usuários"
  → Criar novo usuário: informe nome, perfil RBAC e senha inicial
  → Editar perfil: selecione o usuário e altere o perfil
  → Redefinir senha: selecione o usuário → "🔑 Redefinir"
  → Desativar: toggle ao lado do nome (não exclui o histórico)
```

> Usuários desativados não conseguem fazer login mas o histórico de auditoria é preservado.

---

### Sessão e Cookie

O sistema salva a sessão em um **cookie local** por segurança. Em uso normal:

- A sessão persiste enquanto o navegador estiver aberto
- Ao fechar e reabrir, o login é restaurado automaticamente se o cookie for válido
- Para sair manualmente: **Menu lateral → "🚪 Sair"**

---

### Problemas de Acesso

| Problema | Solução |
|----------|---------|
| Esqueci a senha | Peça ao administrador para redefinir em `⚙️ Configurações → Usuários` |
| CapsLock ativo | Observe o aviso ⇪ na tela de login — desative antes de digitar |
| Conta bloqueada (5 falhas) | Aguarde 60 segundos e tente novamente |
| Login não persiste | Verifique se o navegador aceita cookies locais (localStorage) |
| Usuário não existe | O administrador deve cadastrar em `⚙️ Configurações → Usuários` |
| "Módulo não autorizado" | Seu perfil não tem acesso — solicite ao admin a alteração do perfil |

---

### Boas Práticas de Segurança

- Nunca compartilhe sua senha com outros colaboradores
- Use perfis com **mínimo de privilégios** — atribua `rh_operacional` para quem só registra ponto
- O perfil `operador` é ideal para colaboradores que acessam apenas o ponto próprio
- Revise os usuários ativos mensalmente em `⚙️ Configurações → Usuários`
- Toda ação no sistema fica registrada em **🔍 Auditoria** com usuário, IP e data/hora
