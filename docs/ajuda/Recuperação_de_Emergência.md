# 🚑 Recuperação de Emergência

> **📌 Em resumo:** verifica se o **arquivo do banco** está corrompido e, se estiver, troca ele pelo **último backup bom** — sem precisar de técnico. O banco estragado é guardado à parte (`banco_corrompido_DATA.db`) para análise.
>
> **Quem usa:** administrador, **só quando o sistema der erro grave de banco** (não abre, dados sumiram, mensagens de "database disk image is malformed"). **Onde fica:** **⚙️ Configurações → aba 🚑 Recuperação de Emergência**.

<!-- print -->

> ☁️ **Sistema na nuvem:** a própria tela avisa disso no topo. Ela verifica e restaura o **arquivo local** do servidor, não os dados reais (que ficam no banco na nuvem). Para voltar os dados da nuvem a um backup, use **💾 Gerenciar Backups → ☁️ Nuvem (dados reais) → ♻️ Restaurar um backup**. Esta tela vale para o sistema **instalado no computador** (`KITAGAWA.exe`).

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 🔍 **Diagnóstico** | Ver se o banco está íntegro e se há backups bons |
| ⚡ **Restauração Automática** | Restaurar sozinho o backup bom mais recente — só se o banco estiver corrompido |
| 🗃️ **Restaurar Backup Específico** | Escolher qual backup colocar no lugar |

---

## 1. Fazer o diagnóstico

Clique em **🔍 Executar Diagnóstico Completo**. Aparece:

- ✅ **Banco de dados íntegro** ou ❌ **Banco de dados corrompido**, com o motivo;
- **Tamanho do Banco**, **Backups Válidos** (bons / total), **Funcionários** e **Registros de Ponto**;
- o **último backup válido** e há quantas horas foi feito: 🟢 menos de 24 h, 🟡 até 3 dias, 🔴 mais que isso;
- a lista de tabelas e o caminho do arquivo do banco.

O teste é o oficial do SQLite (`integrity_check`); arquivos com menos de 1 KB também contam como corrompidos.

---

## 2. Restaurar automaticamente

1. Abra **⚡ Restauração Automática**.
2. Peça para **ninguém mais usar o sistema** durante a restauração.
3. Marque *"Entendo que o banco atual será substituído pelo último backup válido"*.
4. Clique em **🚑 Restaurar Automaticamente**.

O sistema tenta os backups do mais novo para o mais antigo até achar um que passe no teste. **Se o banco estiver íntegro, ele não faz nada** e avisa *"restauração não necessária"* — para voltar um banco bom a uma data anterior, use a aba seguinte.

---

## 3. Restaurar um backup específico

1. Abra **🗃️ Restaurar Backup Específico**.
2. Em **Selecione o backup**, escolha pelo nome, tamanho e data (só aparecem backups que passaram no teste).
3. Marque *"Confirmo que quero restaurar este backup específico"* e clique em **🗃️ Restaurar Este Backup**.

> ⚠️ Tudo o que foi lançado **depois** da data do backup se perde. O banco anterior fica salvo como `banco_corrompido_DATA.db` na pasta do banco, caso precise recuperar algo dele.

---

## ❓ Perguntas frequentes

**Aparece "Nenhum backup válido encontrado".**
Não há backups na pasta `backups/` (ou todos estão estragados). Crie backups com frequência em **💾 Gerenciar Backups**; o sistema também faz um por dia, às 02:00, se estiver aberto.

**Restaurei e ainda dá erro.**
Feche e abra o sistema de novo. Se continuar, baixe o log em **⚙️ Configurações → 🛠️ Manutenção** e chame o suporte: **Deyvid Gustavo — (34) 99774-8166**.
