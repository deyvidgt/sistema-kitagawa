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

### Níveis de Acesso

| Nível | O que pode fazer |
|-------|-----------------|
| **admin** | Acesso total — incluindo criar/excluir usuários e ver auditoria |
| **gestor** | Acesso a todos os módulos operacionais, sem gerenciamento de usuários |
| **operador** | Acesso restrito: registrar ponto, consultar próprios registros |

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
  → Criar novo usuário: informe nome, nível e senha inicial
  → Editar nível: selecione o usuário e altere o nível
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
| Usuário não existe | O administrador deve cadastrar o usuário em `⚙️ Configurações → Usuários` |
