# ⚠️ Ocorrências Disciplinares e Boletinho de Acidente

> **📌 Em resumo:** registro formal, com data, de tudo o que acontece com o funcionário: advertências, suspensões, faltas, atrasos, conflitos, danos, acidentes e também **elogios**. Gera o **Termo de Advertência em PDF** para assinatura, avisa quando alguém chega a **3 advertências ativas** (risco de justa causa) e tem o **Boletinho de Acidente** digital, igual ao formulário de papel.
>
> **Quem usa:** RH, gestores e encarregados. **Onde fica:** menu **⚠️ Ocorrências**.

<!-- print -->

---

## As 5 abas da tela

| Aba | Para que serve |
|---|---|
| ➕ **Nova Ocorrência** | Registrar um fato (com documento assinado, se tiver) |
| 🔍 **Consultar / Gerenciar** | Filtrar, gerar o PDF, baixar anexo, mudar status, ver edições, excluir |
| 📅 **Timeline por Funcionário** | Todo o histórico de uma pessoa em ordem de data |
| 📊 **Relatório Analítico** | Padrões por equipe, tipo e período; reincidentes do ano |
| 📋 **Boletinho de Acidente** | Formulário de acidente com PDF pronto para assinar |

No topo da tela aparece, em vermelho, quem já está na **zona de risco** (3 ou mais advertências ativas).

---

## Registrar uma ocorrência (passo a passo)

1. Abra **➕ Nova Ocorrência**.
2. Escolha o **👤 Funcionário**. O botão **📁 Ver ficha de (nome)** ao lado acompanha a escolha.
3. Escolha o **📋 Tipo** e a **📅 Data**.
4. Se for suspensão, informe os **⏸️ Dias de Suspensão** (máximo legal: 30 dias — CLT art. 474).
5. Preencha **📝 Descrição dos fatos** (obrigatória — seja específico: o quê, onde, quando, quem viu). Ela fica logo acima do formulário.
   - **🤖 Classificar por IA** sugere o tipo, a gravidade e uma ação recomendada a partir do texto (usa Claude ou Groq se houver chave em *⚙️ Configurações → 🤖 IA*; sem chave, usa regras por palavra-chave).
   - **✅ Usar sugestão** preenche o **Tipo** e, se estiver vazia, a **Providência**. Você pode trocar à vontade antes de salvar.
6. Opcional: responsável pelo registro, artigo/norma violada, testemunhas, providência/orientação dada e observações.
7. Marque **✅ Funcionário assinou ciência** se ele já assinou, e anexe o documento assinado (PDF/PNG/JPG até 10 MB).
8. Clique em **💾 Salvar Ocorrência**.

### Tipos e gravidade (definida automaticamente)

| Tipo | Gravidade | Conta para o limite de 3? |
|---|---|---|
| Advertência Verbal | 🟡 Baixa | ✅ |
| Advertência Escrita | 🟠 Média | ✅ |
| Suspensão | 🔴 Alta | ✅ |
| Falta Injustificada | 🟠 Média | ✅ |
| Atraso Recorrente | 🟡 Baixa | — |
| Descumprimento de Norma | 🟠 Média | — |
| Conflito Interpessoal | 🟠 Média | — |
| Dano ao Patrimônio | 🔴 Alta | — |
| Acidente de Trabalho | 🔴 Alta | — |
| Ocorrência Geral | ⚪ Info | — |
| Elogio / Reconhecimento | 🟢 — | — |

---

## O que o sistema faz sozinho

- 🚨 Ao salvar, **avisa se a pessoa chegou a 3 advertências/suspensões ativas** (risco de justa causa — CLT art. 482).
- ⏸️ Em suspensão, mostra quantos dias foram registrados.
- 🕐 Guarda o **histórico de edições** de cada registro (quem mudou, quando e o quê).
- 📊 Alimenta a Timeline, o Relatório Analítico e a ficha do funcionário.

---

## Consultar e gerenciar

Na aba **🔍 Consultar / Gerenciar**, filtre por funcionário, tipo, ano, mês, gravidade, status ou responsável. Abaixo da tabela:

- **📄 Gerar Termo de Advertência PDF** — escolha o ID e clique em **📄 Gerar PDF** (depois, baixe ou **🖨️ Imprimir**). Sai com dados do funcionário, descrição, providência, base legal e campos de assinatura.
- **📎 Baixar Documento Anexado** — baixa o arquivo assinado que foi anexado.
- **✏️ Atualizar Status** — marque como *Cumprido* (suspensão encerrada) ou *Cancelado* (registro errado), com motivo.
- **🕐 Histórico de Edições** — trilha completa de alterações.
- **🗑️ Excluir Ocorrência** — digite o ID, marque a confirmação e clique em **❌ Excluir**. É permanente; prefira *Cancelado* para manter o histórico.

---

## Boletinho de Acidente

<!-- print: Ocorrências_Boletinho_de_Acidente | 📋 Boletinho de Acidente -->

1. Abra **📋 Boletinho de Acidente**.
2. Preencha **data** (obrigatória), horário, setor, local, equipamento e o funcionário responsável pelo equipamento.
3. Em **causador**, selecione da lista ou digite **nome** (obrigatório), matrícula e função.
4. Escreva o **📝 Histórico do Acidente** (obrigatório), testemunhas e chefia.
5. Clique em **💾 Salvar e Gerar PDF do Boletinho** e depois em **📄 Baixar Boletinho de Ocorrência (PDF)** ou **🖨️ Imprimir**.

Para imprimir de novo um boletinho antigo: em **📁 Boletinhos registrados**, selecione o registro e clique em **📄 Gerar PDF do boletinho selecionado**.

> 💡 Acidente com afastamento ou lesão: emita também a **CAT** (menu 📋 CAT).

---

## Progressão disciplinar (referência)

| Etapa | Medida comum |
|---|---|
| 1ª falta leve | Advertência verbal |
| Reincidência | Advertência escrita |
| Nova reincidência | Suspensão (1 a 30 dias) |
| Falta grave ou reincidência após suspensão | Pode embasar justa causa (CLT art. 482) |

> ⚠️ Abandono de emprego normalmente exige **30 dias** de faltas seguidas (Súmula 32 do TST). Registre cada falta no dia em que ocorrer.

---

## Perguntas comuns

**O botão "Ver ficha de…" não mudou de pessoa.** Ele acompanha o campo Funcionário ao lado; escolha a pessoa e clique.

**Registrei errado.** Use *✏️ Atualizar Status → Cancelado* (fica no histórico) ou exclua pelo ID.

**Elogio conta como advertência?** Não. Só advertências verbais/escritas, suspensões e faltas injustificadas contam para o limite de 3.

---

### As outras abas da tela

**🔍 Consultar / Gerenciar**

<!-- print: Ocorrências_Consultar_Gerenciar | 🔍 Consultar / Gerenciar -->

**📅 Timeline por Funcionário**

<!-- print: Ocorrências_Timeline_por_Funcionario | 📅 Timeline por Funcionário -->

**📊 Relatório Analítico**

<!-- print: Ocorrências_Relatorio_Analitico | 📊 Relatório Analítico -->
