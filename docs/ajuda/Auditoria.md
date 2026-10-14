# 🔍 Auditoria

> **📌 Em resumo:** mostra **quem fez o quê e quando** no sistema: criações, edições e exclusões (com o valor **antes** e **depois**), os **logins** — inclusive tentativas com senha errada — e o **log de erros** do sistema. Serve para descobrir quem alterou um dado, conferir acessos e investigar problemas.
>
> **Quem usa:** administrador, gestor e RH Estratégico. **Onde fica:** menu **🔍 Auditoria**.

<!-- print -->

---

## O que aparece na tela

1. **Resumo** — total de eventos e quantas **Criações**, **Edições** e **Exclusões** foram registradas.
2. **Tabela de eventos** — **Data/Hora**, **Op.** (🟢 Criação, 🟡 Edição, 🔴 Exclusão, 🔵 Login, 🟣 Exportação, 🟠 Importação), **Tabela**, **ID Registro** e **Usuário**.
3. **🔎 Detalhes do Evento** — escolha um ID para ver tudo sobre ele.
4. **📥 Exportar Auditoria para CSV**.
5. **🔑 Log de Acessos ao Sistema** — logins, logouts e falhas.
6. **📥 Importações de planilhas — Abastecimento** — cada planilha importada no módulo de abastecimento.
7. **📋 Log do Sistema** — avisos e erros técnicos.

---

## Descobrir quem alterou um dado

1. Abra **🔍 Filtros de Pesquisa**.
2. Escolha a **Tabela** (ex.: *👤 Funcionários*, *🕐 Registros de Ponto*, *🏖️ Férias*) e a **Operação** (ex.: *✏️ Edição*).
3. Se quiser, filtre por **Usuário** (pode digitar só parte do nome) e por período (**De** / **Até**). Em **Número máximo de registros** escolha quantos mostrar (padrão 100, até 500).
4. Na tabela, anote o **ID** do evento e escolha-o em **🔎 Detalhes do Evento**.
5. Abra **📄 Estado Anterior** (como estava) e **📄 Estado Posterior / Diff** — nas edições aparece só o que mudou, no formato `valor antigo → valor novo`.

O que entra na auditoria: cadastro, edição e exclusão de funcionários; lançamentos e correções de ponto; férias; banco de horas; histórico salarial; ocorrências; EPI; uniformes; aprovações; mudanças de período operacional; e cálculos em lote.

---

## Log de acessos

Mostra **Logins bem-sucedidos**, **Tentativas falhas** e o total, com data/hora, usuário, nível, **IP** e **máquina** de cada evento (✅ Login, ❌ Falha, 🚪 Logout). Exporte com **📥 Exportar Log de Acessos CSV**.

> 💡 Muitas ❌ **Falhas** seguidas no mesmo usuário podem ser alguém tentando adivinhar a senha — troque a senha dele em **🔐 Usuários & Permissões**.

---

## Importações de planilhas (Abastecimento)

Abra **📥 Importações de planilhas — Abastecimento** para ver as últimas importações feitas em *⛽ Abastecimento → 📥 Importar / Backup*: **quando**, **arquivo**, quantos lançamentos foram **inseridos**, quantos eram **duplicados** (ignorados) e quantos deram **erro**. Era a tela *Log de Importações* do módulo.

## Log do sistema

Últimas linhas de **aviso (WARNING)** e **erro (ERROR)** do arquivo de log técnico. Escolha quantas linhas e o nível mínimo, clique em **🔄 Atualizar** e, se o suporte pedir, use **⬇️ Baixar log completo**.

---

## ❓ Perguntas frequentes

**Dá para apagar um registro da auditoria?**
Não pela tela — a auditoria existe justamente para não ser alterada.

Suporte: **Deyvid Gustavo — (34) 99774-8166**
