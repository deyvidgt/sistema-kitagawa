# 🚪 Desligamento

> **📌 Em resumo:** passo a passo para desligar um funcionário sem esquecer nada: gera o **aviso prévio** (ou o pedido de demissão) para assinar, confere o que ele ainda tem em mãos (**EPIs, uniformes, ferramentas**), abre a **Calculadora de Rescisão** já nele, dá **baixa no cadastro** (status Demitido, data e motivo), agenda o **exame demissional** e leva às obrigações (**e-Social S-2299** e **CAGED**).
>
> **Quem usa:** RH. **Onde fica:** menu **Funcionários → 🚪 Desligamento**.

<!-- print -->

---

## Passo a passo

1. Escolha o **👤 Funcionário**, a **Data do desligamento** e o **Motivo** (sem justa causa, pedido de demissão, justa causa, acordo, término de contrato…).
2. **1️⃣ Aviso prévio** — escolha o **Tipo de aviso** (vem sugerido pelo motivo) e a **Data da comunicação**:
   - **Dispensa pela empresa — aviso indenizado**: o funcionário para de trabalhar; o documento traz os dias de aviso (30 + 3 por ano) e até quando o contrato se projeta;
   - **Dispensa pela empresa — aviso trabalhado**: ele cumpre 30 dias (o sistema mostra o início e o último dia) com a **redução da jornada** — no **rural, 1 dia de folga por semana** (Lei 5.889/73, art. 15), padrão; na cidade, 2 horas por dia ou os últimos 7 dias corridos (CLT art. 488). Os dias a mais da Lei 12.506 saem como indenizados;
   - **Pedido de demissão do funcionário**: a carta dele, dizendo se vai **cumprir** os 30 dias, se **pede dispensa** ou se **não vai cumprir** (ciente do desconto).

   Clique em **📄 Gerar aviso prévio (PDF)** e depois em **⬇️ Baixar aviso prévio (PDF)** ou **🖨️ Imprimir**. O documento sai preenchido (nome, CPF, função, admissão, datas), com local e data, assinatura do empregador e do funcionário (*Ciente em ___/___/___*; no pedido, *Recebido em* para a empresa) e **duas testemunhas** com nome e CPF — para o caso de ele se recusar a assinar. O aviso começa a contar no **dia seguinte** à comunicação (Súmula 380 TST). Em justa causa e término de contrato não há aviso.
3. **2️⃣ Devoluções** — lista o que está em aberto:
   - 🦺 EPIs e 👕 uniformes entregues e não devolvidos;
   - 🔧 ferramentas em uso com ele.

   Clique em **↩️ Devolvido** em cada item que voltou: o estoque é reposto (ferramenta volta como disponível). Itens gastos ou perdidos podem ficar em aberto — o desligamento não depende disso.

   Logo abaixo, **📦 Nos módulos de estoque** mostra, só para conferência, o que ele tem nos módulos: **O.S. ainda abertas** em nome dele no 🔧 Estoque de Peças, e no ⛽ Abastecimento se ele é **condutor** (sai sozinho da lista do Novo lançamento quando for desligado) e os **abastecimentos dos últimos 30 dias**.
4. **3️⃣ Verbas rescisórias** — **🧮 Abrir a Calculadora de Rescisão neste funcionário** abre a calculadora já com o funcionário, a **data** e o **tipo** escolhidos aqui. Calcule, gere o TRCT e clique em **💾 Registrar esta rescisão** (antes de efetivar a baixa) para controlar o prazo de 10 dias para pagar.
5. **4️⃣ Baixa no cadastro** — deixe marcado **Agendar exame demissional** se quiser que ele entre na **📅 Agenda de Exames**. Marque a confirmação e clique em **🚪 Efetivar desligamento**.
6. Depois, os botões levam a **📤 e-Social S-2299** e **📊 CAGED**.

## O que o sistema faz sozinho

- Grava **status Demitido**, **data** e **motivo** no cadastro. O funcionário sai das listas de ativos (ponto, escala, folha, módulos de estoque), mas **todo o histórico fica**.
- Registra na **Auditoria** e avisa os sistemas ligados por **webhook** (*funcionário desligado*).

---

## Perguntas comuns

**Desliguei por engano.** Em **👥 Funcionários → 📝 Editar**, volte o status para Ativo e apague a data de demissão.

**A data é recusada.** A data de desligamento não pode ser antes da admissão.
