# 📅 Fechamento de Mês

> **📌 Em resumo:** fecha o mês **com um clique**: leva as horas extras do ponto para o **banco de horas** de todos, gera o **Excel consolidado** (resumo, por equipe e uma aba por funcionário com espelho e valores), gera o **PDF consolidado**, faz um **backup** com o nome do mês e permite **avisar todos pelo WhatsApp** que o espelho de ponto está disponível. Também gera consolidados avulsos e o arquivo **CNAB 240** de pagamento de salários.
>
> **Quem usa:** RH / departamento pessoal, no fim de cada mês. **Onde fica:** menu **📅 Fechamento de Mês**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 🚀 **Fechamento Completo** | As 4 etapas do fechamento num clique |
| 📦 **Exportação Avulsa** | Excel/PDF consolidado de qualquer mês, sem fechar |
| 🏦 **CNAB 240** | Arquivo de remessa bancária para pagar os salários |

---

## Antes de fechar (checklist)

1. Todos os dias trabalhados estão lançados? Confira em *📄 Relatórios de Ponto*.
2. Atestados, férias e faltas do mês estão registrados (*🩺 Atestados*, *🏖️ Férias*, *📋 Escala*)?
3. Feriados do mês estão cadastrados (*📅 Feriados*)?
4. Descontos do mês (plano de saúde, VT, adiantamento, pensão) informados em *Relatórios de Ponto*?

## Fechamento completo (passo a passo)

1. Aba **🚀 Fechamento Completo** → informe **Mês** e **Ano**. Aparece *"📅 Fechando: Mês / Ano"* e a lista do que será feito.
2. Clique em **🚀 Fechar (mês) / (ano)** e acompanhe a barra de progresso:
   1. **Banco de horas** — importa as extras do ponto de todos os funcionários;
   2. **Excel consolidado** — com as abas da tabela abaixo;
   3. **PDF consolidado** — resumo financeiro do mês;
   4. **Backup** — cópia com o nome `fechamento_AAAA_MM`.
3. Cada etapa mostra ✅ ou ❌. No fim: *"🎉 Todas as etapas concluídas"* ou quais deram erro.
4. Baixe o **Excel** e o **PDF**.
5. Opcional: em **📲 Notificar funcionários**, revise a mensagem, confira os destinatários (quem tem telefone) e clique em **📲 Enviar para N funcionário(s)**.
6. **🗑️ Limpar resultados** apaga a tela para outro fechamento.

> ℹ️ No sistema em nuvem, a etapa de backup copia só o arquivo local do servidor. O backup que vale é o da nuvem: *💾 Gerenciar Backups › ☁️ Nuvem* (também feito sozinho 1× por dia).

### O que tem no Excel consolidado
| Aba | Conteúdo |
|---|---|
| **Índice** | Legenda de cores, lista de abas e data de geração |
| **Resumo Geral** | Uma linha por funcionário: horas normais, extras 50%/100%, noturno, DSR, 1/3 de férias e **total bruto** |
| **Por Equipe** | Totais por equipe/setor, com alerta de extras excessivas |
| **[Nome do funcionário]** | Espelho de ponto diário + resumo financeiro individual |

---

## Exportação avulsa

<!-- print: Fechamento_de_Mês_Exportacao_Avulsa | 📦 Exportação Avulsa -->

Para conferir um mês sem rodar o fechamento: escolha **📅 Mês** e **Ano**, marque se quer **uma aba por funcionário** e clique em **📊 Gerar Excel Consolidado** ou **📕 Gerar PDF Consolidado**.

## CNAB 240 (pagamento de salários)

<!-- print: Fechamento_de_Mês_CNAB_240 | 🏦 CNAB 240 -->

1. Aba **🏦 CNAB 240** → **Mês de competência** e **Ano** (já vem o mês anterior).
2. Escolha o **Banco** e preencha **CNPJ**, **nome da empresa**, **agência** e **conta corrente** da empresa.
3. Clique em **⚙️ Gerar CNAB 240** e baixe o arquivo para enviar ao banco (internet banking empresarial).

Usa os funcionários **ativos** com dados bancários. Detalhes e retorno do banco: menu *💳 CNAB* (abas Remessa e Retorno).

---

## Perguntas comuns

**Posso fechar de novo?** Sim. O fechamento não trava nada; corrigiu um ponto, rode de novo.

**Rodar duas vezes duplica o banco de horas?** Não. Cada dia de ponto é levado ao banco de horas uma vez só; na segunda vez entram apenas dias novos ou que ainda não tinham ido.

**Onde ficam INSS, IRRF e o holerite?** Em *💰 Folha Mensal*, *🤖 Assistente de Folha* e *💰 Pagamentos e Trabalhistas*.
