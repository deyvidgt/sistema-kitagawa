# 🚪 Desligamento

> **📌 Em resumo:** passo a passo para desligar um funcionário sem esquecer nada: confere o que ele ainda tem em mãos (**EPIs, uniformes, ferramentas**), abre a **Calculadora de Rescisão** já nele, dá **baixa no cadastro** (status Demitido, data e motivo), agenda o **exame demissional** e leva às obrigações (**e-Social S-2299** e **CAGED**).
>
> **Quem usa:** RH. **Onde fica:** menu **Funcionários → 🚪 Desligamento**.

<!-- print -->

---

## Passo a passo

1. Escolha o **👤 Funcionário**, a **Data do desligamento** e o **Motivo** (sem justa causa, pedido de demissão, justa causa, acordo, término de contrato…).
2. **1️⃣ Devoluções** — lista o que está em aberto:
   - 🦺 EPIs e 👕 uniformes entregues e não devolvidos;
   - 🔧 ferramentas em uso com ele.

   Clique em **↩️ Devolvido** em cada item que voltou: o estoque é reposto (ferramenta volta como disponível). Itens gastos ou perdidos podem ficar em aberto — o desligamento não depende disso.

   Logo abaixo, **📦 Nos módulos de estoque** mostra, só para conferência, o que ele tem nos módulos: **O.S. ainda abertas** em nome dele no 🔧 Estoque de Peças, e no ⛽ Abastecimento se ele é **condutor** (sai sozinho da lista do Novo lançamento quando for desligado) e os **abastecimentos dos últimos 30 dias**.
3. **2️⃣ Verbas rescisórias** — **🧮 Abrir a Calculadora de Rescisão neste funcionário** calcula as verbas e gera o termo em PDF.
4. **3️⃣ Baixa no cadastro** — deixe marcado **Agendar exame demissional** se quiser que ele entre na **📅 Agenda de Exames**. Marque a confirmação e clique em **🚪 Efetivar desligamento**.
5. Depois, os botões levam a **📤 e-Social S-2299** e **📊 CAGED**.

## O que o sistema faz sozinho

- Grava **status Demitido**, **data** e **motivo** no cadastro. O funcionário sai das listas de ativos (ponto, escala, folha, módulos de estoque), mas **todo o histórico fica**.
- Registra na **Auditoria** e avisa os sistemas ligados por **webhook** (*funcionário desligado*).

---

## Perguntas comuns

**Desliguei por engano.** Em **👥 Funcionários → 📝 Editar**, volte o status para Ativo e apague a data de demissão.

**A data é recusada.** A data de desligamento não pode ser antes da admissão.
