# 🧾 DCTFWeb — Apuração previdenciária para conferência

> **📌 Em resumo:** calcula, para o mês escolhido, os valores previdenciários que vão compor a **DCTFWeb**: base de cálculo, **INSS dos segurados**, **CPP patronal**, **RAT** e **terceiros**, com o total e o detalhe por funcionário. Serve para **conferir** antes de transmitir no eCAC — o sistema **não gera nem envia** a DCTFWeb.
>
> **Quem usa:** RH, departamento pessoal e contabilidade. **Onde fica:** menu lateral → **Obrigações Legais → 🧾 DCTFWeb**.

<!-- print -->

---

### Como a DCTFWeb funciona (e onde o sistema entra)

A DCTFWeb **não é um arquivo** que a empresa gera: a Receita a monta sozinha no **eCAC** a partir do que já
foi enviado no **eSocial** (folha) e na **EFD-Reinf** (serviços tomados e retenções). Por isso, o papel desta
tela é mostrar quanto **deveria** dar, para você comparar com o que aparece no eCAC antes de transmitir.

### Passo a passo

1. Escolha o **Mês** e o **Ano** da competência.
2. Confira **Terceiros (%)** — a alíquota de contribuição a terceiros (Sistema S, salário-educação, INCRA),
   que depende do **FPAS** da empresa. Vem preenchida com o valor salvo em **⚙️ Configurações → Tabelas Legais →
   🏛️ Encargos Patronais**; ajuste aqui se o contador indicar outro (vale só para esta conta, não é salvo).
3. Leia os **cartões**:
   - **Base de cálculo** — soma dos salários.
   - **INSS segurados** — o desconto de INSS dos funcionários (tabela progressiva).
   - **CPP patronal** — a contribuição da empresa (o percentual aparece no título do cartão).
   - **RAT** — risco ambiental do trabalho.
   - **Terceiros** — base × a alíquota informada.
   - **💰 Total previdenciário** — a soma de tudo.
4. Em **Detalhe por funcionário**, confira a base e cada valor pessoa por pessoa.
5. Compare com a apuração da DCTFWeb no **eCAC**.

> **Diferença entre o sistema e o eCAC?** Quase sempre é um **evento que faltou** no eSocial ou na EFD-Reinf
> (admissão, afastamento, folha não fechada, serviço tomado não informado). Confira com a contabilidade.

---

### Dúvidas comuns

**Aparece "Nenhum funcionário ativo para apurar nesta competência".** Não há funcionário ativo com salário no
mês escolhido. Confira o mês/ano e os cadastros em **👥 Funcionários**.

**Os valores consideram horas extras, faltas e adicionais?** A apuração usa a **base do cadastro** (mesma da
GFIP). Para os valores com variáveis do mês, confira a **💼 Folha Mensal**.

**A empresa é do Simples / produtor rural pessoa física.** As alíquotas mudam. Escolha o **Regime previdenciário**
em **⚙️ Configurações → Tabelas Legais → 🏛️ Encargos Patronais** e confirme os percentuais com o contador — o
mesmo regime vale para as provisões, o custo por equipe e a GFIP.
