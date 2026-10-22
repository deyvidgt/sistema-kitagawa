# 🩺 Atestados Médicos e ASO

> **📌 Em resumo:** aqui você registra todo atestado médico (doença, dentista, acidente, maternidade…) e todo **ASO** (exame admissional, periódico, demissional, retorno e mudança de função). O sistema guarda o documento escaneado na pasta do funcionário, soma os dias de afastamento, avisa quem tem atestados demais e mostra quais ASOs estão vencendo.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **🩺 Atestados**.

<!-- print -->

---

## As 5 abas da tela

| Aba | Para que serve |
|---|---|
| ➕ **Novo Atestado** | Registrar um atestado ou ASO, com o arquivo anexado |
| 🔍 **Consultar / Gerenciar** | Ver, filtrar, exportar, baixar o documento, corrigir ou excluir |
| 📊 **Absenteísmo** | Gráficos de faltas/atrasos e de atestados por CID, mês e tipo |
| 🩺 **Vencimentos ASO** | Quem está com o exame periódico vencido, vencendo ou sem ASO |
| 📦 **Importar em Lote** | Lançar muitos atestados/ASOs de uma vez (planilha ou vários PDFs) |

---

## Registrar um atestado (passo a passo)

1. Abra **➕ Novo Atestado**.
2. Em **👤 Funcionário**, escolha a pessoa. O botão ao lado, **📁 Ver ficha de (nome)**, muda junto e abre a ficha completa dela.
3. Em **📋 Tipo de Atestado / ASO** escolha o tipo:
   - 💊 atestados: *Médico, Odontológico, Psicológico, Acidente de Trabalho, Maternidade/Paternidade, Acompanhamento Familiar, Outro*;
   - 🏥 exames ocupacionais: *ASO Admissional, Periódico, Demissional, Retorno ao Trabalho, Mudança de Função*.
4. Preencha **Data de Início** e **Data de Fim** (o mesmo dia, se for só um dia). O sistema calcula a quantidade de dias.
5. Se tiver, preencha **CID-10** (ex.: `J11.1`), a descrição, o **nome do médico** e o **CRM**.
6. Em **📎 Anexar documento**, envie a foto ou o PDF (PNG, JPG ou PDF, até 10 MB).
7. Clique em **💾 Salvar Atestado**. Aparece a confirmação com o total de dias.

> ⚠️ A data de fim não pode ser anterior à de início — o sistema recusa e avisa.

---

## O que o sistema faz sozinho

- 📂 **Guarda o arquivo na pasta do funcionário**: ASO vai para a pasta `ASO` com nome padronizado; atestado comum vai para `Atestados Médicos`. Também fica uma cópia no banco.
- 🔢 **Conta os dias** de afastamento.
- 📊 **Alimenta os relatórios** de absenteísmo, o Dashboard e o Relatório Executivo.
- 🩺 **ASO periódico** passa a contar para o controle de vencimentos (aba 🩺 Vencimentos ASO).
- ⚠️ Na consulta, **avisa quem teve 3 ou mais atestados** no período escolhido, sugerindo acompanhamento médico.

---

## Consultar, baixar, corrigir e excluir

Na aba **🔍 Consultar / Gerenciar**:

- Filtre por **funcionário**, **ano** e **mês**.
- No topo aparecem: total de atestados, total de dias, quantos funcionários foram afastados e o **CID mais frequente**.
- Exporte a lista para **Excel**.
- Em **📎 Visualizar Documento Anexado**, escolha o atestado e clique em **📄 Baixar Documento**.
- Para corrigir um lançamento: Abra **✏️ Corrigir ou excluir um atestado**, escolha o registro em **Registro**, corrija tipo, datas de início e fim, CID, descrição do CID, médico, CRM ou observação e clique em **💾 Salvar alterações**. Os dias de afastamento são contados de novo pelas datas.
- Para apagar um registro lançado errado: na mesma caixa, marque **Confirmar exclusão deste registro** e clique em **🗑️ Excluir**. Não tem volta.

---

## Vencimentos de ASO (NR-7)

A aba **🩺 Vencimentos ASO** cruza o último ASO de cada funcionário ativo com o prazo:

- **12 meses** para funções com risco (padrão rural);
- **24 meses** para funções administrativas.

Cada pessoa aparece como ⛔ **Vencido**, 🔴 **Crítico**, 🟡 **Atenção**, ❌ **Sem ASO** ou ✅ **Em dia**, já ordenada pelo mais urgente.

---

## Importar em lote

<!-- print: Atestados_Importar_em_Lote | 📦 Importar em Lote -->

Na aba **📦 Importar em Lote** há duas formas:

- **📊 Via Planilha** — baixe o modelo, preencha (colunas obrigatórias: `funcionario`, `tipo`, `data_inicio`) e envie. O sistema mostra quantas linhas leu e só grava quando você confirmar.
- **📎 Arquivo por Arquivo** — envie vários PDFs/fotos de uma vez; para cada um você escolhe o funcionário, o tipo e as datas e clica em **💾 Salvar este atestado**.

---

## Regras trabalhistas (lembrete)

| Duração | Quem paga |
|---|---|
| Até 15 dias | A empresa |
| A partir do 16º dia | INSS (auxílio por incapacidade) |
| Acidente de trabalho | Empresa nos 15 primeiros dias; emitir **CAT** (menu 📋 CAT) |

> 💡 Casos específicos: confirme com o médico do trabalho ou a contabilidade.

---

## Perguntas comuns

**O botão "Ver ficha de…" mostra outra pessoa.** Ele acompanha o funcionário escolhido no campo ao lado. Escolha a pessoa primeiro e depois clique no botão.

**Onde vejo a taxa de absenteísmo?** Na própria aba 📊 Absenteísmo, ou nos botões *KPI no Dashboard*, *Relatório completo* e *Diagnóstico IA* que ficam no topo dela.

**Lancei com a data errada.** Corrija em **✏️ Corrigir ou excluir um atestado** (aba Consultar). Se foi para o funcionário errado, exclua ali e lance de novo.

---

### As outras abas da tela

**🔍 Consultar / Gerenciar**

<!-- print: Atestados_Consultar_Gerenciar | 🔍 Consultar / Gerenciar -->

**📊 Absenteísmo**

<!-- print: Atestados_Absenteismo | 📊 Absenteísmo -->

**🩺 Vencimentos ASO**

<!-- print: Atestados_Vencimentos_ASO | 🩺 Vencimentos ASO -->
