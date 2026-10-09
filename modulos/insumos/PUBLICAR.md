# Tutorial: Supabase + Streamlit Cloud

Com o Supabase, os dados ficam num banco na nuvem, e o sistema pode ser aberto de qualquer lugar pelo
Streamlit Cloud. As tabelas são criadas **automaticamente** na primeira vez que o sistema abre. Você não
precisa rodar nenhum SQL.

---

## Parte 1 — Supabase (5 minutos)

### 1. Pegue a senha do banco
- Abra https://supabase.com/dashboard/project/xkolueezobzsrpywpfai
- Menu da esquerda: **Project Settings** (engrenagem) › **Database**.
- Em **Database password**, se você não lembra a senha, clique em **Reset database password**, gere uma nova
  e **guarde** num lugar seguro.
  > 💡 Use uma senha **só com letras e números**. Caracteres como `@ # / ? %` quebram a URL de conexão.

### 2. Copie a URL de conexão
- No topo do painel do projeto, clique no botão **Connect**.
- Escolha a aba/opção **Session pooler**, não a "Direct connection". A Direct connection usa IPv6 e não
  funciona no Streamlit Cloud nem na maioria das redes.
- Copie a **URI**. Ela é parecida com isto:
  ```
  postgresql://postgres.xkolueezobzsrpywpfai:[YOUR-PASSWORD]@aws-0-ca-central-1.pooler.supabase.com:5432/postgres
  ```
- Troque `[YOUR-PASSWORD]` (inclusive os colchetes) pela senha do passo 1.

Pronto, não é preciso fazer mais nada no Supabase.

> 🔒 Segurança: o sistema liga o **RLS** em todas as tabelas. Com isso, a API pública do Supabase (chave
> `anon`) não consegue ler nada. O sistema entra direto no banco com a senha, e ela fica só nos *secrets*.

---

## Parte 2 — Testar no seu computador (opcional, mas recomendado)

1. Na pasta `streamlit\.streamlit\`, copie `secrets.toml.exemplo` para **`secrets.toml`**.
2. Abra o `secrets.toml` no Bloco de Notas e cole a sua URL:
   ```toml
   [banco]
   url = "postgresql://postgres.xkolueezobzsrpywpfai:SUASENHA@aws-0-ca-central-1.pooler.supabase.com:5432/postgres"
   ```
3. Dê dois cliques em `iniciar programa.bat`.
4. Na tela **💾 Importar / Backup**, a linha "Banco em uso" deve mostrar **PostgreSQL / Supabase**.

### Já tem dados no sistema local (SQLite)? Leve tudo para o Supabase
Com o Supabase **ainda vazio**, abra o terminal na pasta `streamlit` e rode:
```
venv\Scripts\python migrar_para_supabase.py
```
O script lê a URL do `secrets.toml` e copia produtos, saldos, movimentações, usuários e a auditoria.

### Começando do zero com a planilha
Entre no sistema e crie o administrador. Depois vá em **💾 Importar / Backup** e envie a
`Estoque Kitagawa 2026.xlsx`. No computador, se a planilha estiver na pasta, a importação acontece
sozinha no primeiro uso.

---

## Parte 3 — Publicar no Streamlit Cloud

1. Acesse https://share.streamlit.io/deploy e entre com a sua conta do **GitHub** (`deyvidgt`).
   Na primeira vez, autorize o Streamlit a ver repositórios **privados**.
2. Preencha:
   | Campo | Valor |
   |---|---|
   | Repository | `deyvidgt/kitagawaherbicidas` |
   | Branch | `main` |
   | Main file path | **`streamlit/app.py`** |
   | App URL | o nome que quiser, ex.: `kitagawa-insumos` |
3. Clique em **Advanced settings**:
   - **Python version**: 3.12
   - **Secrets**: cole (com a sua URL):
     ```toml
     [banco]
     url = "postgresql://postgres.xkolueezobzsrpywpfai:SUASENHA@aws-0-ca-central-1.pooler.supabase.com:5432/postgres"
     ```
4. Clique em **Deploy**. A primeira instalação leva de 2 a 5 minutos.
5. Abra o endereço. Se o Supabase estiver vazio, a tela pede para criar o **administrador**. Depois disso,
   importe a planilha em **💾 Importar / Backup**.

### Quem pode abrir o sistema
- O sistema já pede **usuário e senha** (tela de login).
- No Streamlit Cloud, em **Settings › Sharing**, você também pode deixar o app visível **só para e-mails
  convidados**. Isso cria uma segunda proteção.

### Atualizações
Todo `git push` na branch `main` atualiza o app sozinho em cerca de 1 minuto.

---

## Problemas comuns

| Mensagem | O que fazer |
|---|---|
| `password authentication failed` | Senha errada na URL. Refaça o passo 1 da Parte 1. |
| `could not translate host name` / `Network is unreachable` | Você copiou a *Direct connection*. Use a **Session pooler**. |
| `Max client connections reached` | Muitas conexões abertas. Reinicie o app (menu ⋮ › Reboot no Streamlit Cloud). |
| O app "dorme" depois de dias sem uso | Normal no plano grátis: clique em "Yes, get this app back up". |
| Supabase pausado | Projetos grátis pausam após 7 dias **sem nenhum acesso**. Clique em *Restore* no painel. |

## Backup
- **💾 Importar / Backup › Gerar backup** baixa um `.zip` com tudo (cadastros, movimentações, usuários e
  auditoria), e ele serve para restaurar no Supabase ou no modo local.
- Nos planos pagos, o Supabase também faz backups diários automáticos (Project Settings › Database › Backups).
  No plano grátis, gere o `.zip` pelo sistema de vez em quando.
