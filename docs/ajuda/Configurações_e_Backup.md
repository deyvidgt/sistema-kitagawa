# ⚙️ Configurações

> **📌 Em resumo:** é o painel de ajustes do sistema: **tema e Modo Fácil**, **ordem do menu**, **tabelas do INSS e salário mínimo**, **recálculo de horas em lote**, **backup/importação**, **limpeza de dados**, **recuperação de emergência**, **chaves de IA**, **favoritos** e **informações do sistema** (com um canal para registrar bugs e sugestões).
>
> **Quem usa:** administrador do sistema (algumas partes, como tema e favoritos, servem para qualquer usuário). **Onde fica:** menu **⚙️ Configurações**.

<!-- print -->

---

## As 8 abas da tela

| Aba | Para que serve |
|---|---|
| 🎨 **Aparência** | Modo Fácil, tema de cores, ordem do menu lateral e tamanho da janela do `KITAGAWA.exe` |
| ⚖️ **Legais** | Tabela do INSS, teto e salário mínimo do ano; recálculo de horas de um mês |
| 💾 **Banco de Dados** | Backup rápido, baixar/restaurar o arquivo `.db`, importar planilhas e baixar modelos |
| 🛠️ **Manutenção** | Log de erros, apagar funcionários ou ponto, reset total |
| 🚑 **Recuperação de Emergência** | Diagnóstico do banco e restauração de backup (veja a página própria) |
| 🤖 **IA** | Situação das chaves Groq e Claude e teste de conexão |
| ⭐ **Favoritos** | Fixar até 5 telas no topo do menu |
| ℹ️ **Sobre o Sistema** | Versão, ambiente, módulos e registro de bugs/sugestões |

---

## 🎨 Aparência

- **Modo Fácil** — letras e botões maiores e mais contraste, **só para o seu usuário**. Também liga pelo menu lateral, abaixo do seu nome (veja *🔎 Modo Fácil*).
- **Tema** — clique em **Selecionar** embaixo do tema desejado; muda na hora. Por padrão o tema muda sozinho pelo horário (escuro das 18h às 6h); ao escolher um tema manualmente, o automático pausa nesta sessão. **💾 Salvar tema como padrão** grava a escolha para as próximas aberturas.
- **Ordem do Menu Lateral** — use **↑ ↓** para mudar a posição das telas, depois **💾 Salvar Ordem** (recarregue a página para ver). **↩️ Padrão** volta a ordem original.
- **Resolução da Janela** — tamanho com que a janela abre no `KITAGAWA.exe` (só no programa instalado).

---

## ⚖️ Legais

**Tabelas INSS e Salário Mínimo.** No topo aparece se as tabelas são do ano atual (✅) ou estão atrasadas (⚠️). Em **📊 Ver tabelas vigentes** você confere faixas, teto, salário mínimo e FGTS. Para atualizar no começo do ano:

- **🌐 Buscar automaticamente** — **🔍 Buscar INPC via IBGE** estima as faixas novas aplicando o INPC do ano. São valores **estimados**: confira com a Portaria oficial, ajuste o teto e o salário mínimo e clique em **💾 Salvar tabelas**.
- **✏️ Editar manualmente** — digite os valores da Portaria e **💾 Salvar tabelas (manual)**.

A cada gravação o arquivo anterior fica guardado como cópia (`.json.bak`). Para editar também o **IRRF** e as demais tabelas, use a tela **📋 Tabelas Legais**.

**Recálculo em Lote.** Escolha **mês**, **ano** e **funcionário** (ou todos) e clique em **🔄 Recalcular Agora**: as horas trabalhadas e extras dos registros de ponto do período são recalculadas com as regras atuais. Use depois de corrigir jornada, escala ou feriados.

---

## 💾 Banco de Dados

- **💾 Gerar Backup Agora** — copia o banco para a pasta `backups/`.
- **📤 Exportar** — **💾 Baixar Banco de Dados** baixa o arquivo `.db` inteiro.
- **📥 Restaurar** — envie um `.db` e clique em **⚠️ Restaurar Agora**: o banco atual é **substituído** (sem pedir confirmação extra).
- **Importar Dados do Excel** — *👤 Apenas Funcionários* (abre o assistente de importação) ou *📊 Planilha Completa* (funcionários + calendários de ponto; com **🔄 Sobrescrever registros existentes** ligado, o ponto já lançado é substituído).
- **Templates de Importação** — gere e baixe os modelos de planilha de Funcionários e de Calendário.

> ☁️ **Sistema na nuvem:** backup, exportar e restaurar desta aba mexem só no **arquivo local** do servidor, **não** nos dados reais. Na nuvem use **💾 Gerenciar Backups → ☁️ Nuvem (dados reais)**.

---

## 🛠️ Manutenção

- **Log do Sistema** — mostra os últimos avisos e erros (escolha quantas linhas e o nível mínimo) e permite **⬇️ Baixar log completo**. É o que o suporte vai pedir quando algo der errado.
- **Limpeza de Tabelas** — **🗑️ Apagar Tudo** (todos os funcionários e a escala) e **🔥 Limpar Histórico** (todos os registros de ponto). Cada um pede **✅ Confirmar**.
- **☢️ ZONA DE PERIGO — Reset Total** — apaga o arquivo do banco inteiro. Exige marcar *"Eu entendo que todos os dados serão perdidos permanentemente"*.

> ⚠️ **Não tem volta.** O backup automático feito antes da limpeza é do **arquivo local**. No sistema na nuvem a limpeza apaga os **dados reais** e esse backup não os protege — gere antes um backup em **💾 Gerenciar Backups → ☁️ Nuvem**.

---

## 🤖 IA

Mostra se as chaves estão configuradas: **Groq** (gratuita, usada pelo Chatbot RH e análises) e **Claude/Anthropic** (opcional, usada quando o Groq não responde). **▶️ Testar Groq agora** confirma se a conexão funciona.

As chaves **não são digitadas nesta tela**: ficam nos *secrets* — arquivo `.streamlit/secrets.toml` no computador, ou nos **Secrets do Streamlit Cloud** no sistema na nuvem. Sem chave, tudo funciona, menos os textos gerados por IA.

```toml
GROQ_API_KEY = "gsk_..."
ANTHROPIC_API_KEY = ""   # opcional
```

---

## ⭐ Favoritos e ℹ️ Sobre o Sistema

- **⭐ Favoritos** — clique na ☆ ao lado de uma tela para fixá-la no topo do menu (máximo **5**; com 5 marcados as outras ficam bloqueadas). Os favoritos são por usuário.
- **ℹ️ Sobre o Sistema** — versão, versões do Python e do Streamlit e lista de módulos. Em **🐛 Bugs e sugestões** escolha o tipo, a tela afetada, descreva e clique em **📨 Registrar feedback**; os registros aparecem logo abaixo, com a situação (*❌ Pendente* / *✅ Resolvido*).

---

## ❓ Perguntas frequentes

**Salvei o tema/ordem do menu/tabelas e depois voltou ao que era.**
Essas escolhas ficam gravadas em arquivo no servidor. No sistema na nuvem, o servidor reinicia de vez em quando (por exemplo, a cada atualização) e esses arquivos voltam à versão original. Se isso acontecer com as tabelas legais, peça ao suporte para gravar os valores novos no sistema.

**Qual a diferença entre esta tela e "💾 Gerenciar Backups"?**
Aqui ficam atalhos para o arquivo local. **💾 Gerenciar Backups** tem o histórico, a lista de backups e — no sistema na nuvem — o backup e a restauração dos **dados reais**.

Suporte: **Deyvid Gustavo — (34) 99774-8166**
