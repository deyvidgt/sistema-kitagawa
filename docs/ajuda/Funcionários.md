# 👥 Funcionários

> **📌 Em resumo:** é o **cadastro central** de todos os colaboradores — ativos e demitidos. Tudo no sistema (ponto, escala, férias, folha, EPI, cursos, atestados…) usa os dados daqui. Nesta tela você **admite** (ficha de admissão), **edita**, **demite**, **exclui**, gera a **ficha em PDF**, exporta para **Excel** e importa por planilha.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **👥 Funcionários**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 👥 **Cadastro e Gestão** | Admitir, listar, editar, demitir, exportar, importar |
| 📜 **Histórico de Atividades** | Tudo o que foi alterado em cada cadastro (veja a seção própria) |
| 💰 **Histórico Salarial** | Reajustes e promoções (veja a seção própria) |

No topo aparecem alertas de **contrato de experiência** vencendo nos próximos 7 dias, vencendo hoje ou já vencido.

---

## Admitir um funcionário (passo a passo)

1. Abra **➕ Adicionar Novo Funcionário manualmente**. O formulário segue o **Roteiro para Admissão de Empregados**.
2. Preencha o **NOME COMPLETO** (obrigatório, como na CTPS) e o **CARGO / FUNÇÃO**.
3. Preencha documentos (RG/UF, CPF, PIS/NIT, CTPS, título de eleitor/zona/seção), grau de instrução, estado civil, telefone/WhatsApp e endereço.
4. Em **dados operacionais**: admissão, salário base, equipe, turno, **escala** (5x2, 6x1, 12x36…), data de início da escala e tipo de contrato.
5. Clique em **✅ Salvar Ficha de Admissão**.

O sistema confere os **dígitos do CPF e do PIS** e avisa se estiverem errados. Depois de salvar, oferece **📄 Baixar OS para impressão e assinatura** (e **🖨️ Imprimir**) — a **Ordem de Serviço de segurança (NR-01)**, que o funcionário deve assinar antes de começar.

> 💡 Admissão de muitos de uma vez: **📥 Importar Funcionários via Planilha Excel** (no fim da tela) ou o menu *📥 Importar Funcionários*.

---

## A lista de colaboradores

- Filtre por **🔍 nome**, **Status** (Todos/Ativo/Demitido), **🏘️ Equipe** e **🏷️ Função**. A lista é paginada (12 por página).
- Cada cartão mostra matrícula, CPF, função, admissão, telefone (com atalho para WhatsApp), equipe, salário, escala, turno e a **situação das férias** (ex.: ⛔ VENCIDAS).
- A **situação das férias** segue a CLT: com 12 meses o funcionário adquire o direito e a empresa tem mais 12 meses para conceder. 🟢 **Em dia** — nenhum período esperando; 🟡 **A conceder** — mostra quantos dias faltam para o fim do prazo; 🟠 **Conceder em N dias** — faltam 60 dias ou menos; ⛔ **VENCIDAS** — passou do prazo, as férias são pagas **em dobro** (art. 137). Férias fracionadas contam como um período só.

### Botões de cada cartão
| Botão | O que faz |
|---|---|
| 📁 | Abre a **ficha completa** (Ficha do Funcionário) |
| 🚗 | **CNH** do funcionário |
| 📋 | **Ordem de Serviço** dele |
| 🎓 | **Cursos NR** dele |
| 📝 **Editar** | Abre o formulário de edição |
| 📋 (abaixo de Editar) | **Histórico de alterações** daquele cadastro |
| 🗑️ | Excluir (pede confirmação) |
| 📄 (rodapé) | Gera a **ficha em PDF** — informe a cidade para a assinatura e clique em **🖨️ Gerar PDF**; depois **⬇️ PDF** baixa e **🖨️** imprime direto; 🔄 gera de novo com outra cidade |

---

## Editar

1. Clique em **📝 Editar** no cartão.
2. Altere o que precisar: nome, data de nascimento, **foto** (até 2 MB), dados de trabalho e, em **📄 Documentos e Dados Complementares**, endereço, horário, sindicato, se reside na propriedade e tipo de salário.
3. Salve. Toda alteração vai para o histórico (quem, quando, valor antigo e novo).

## Demitir

> 💡 Prefira a tela **🚪 Desligamento**: ela confere devoluções de EPI, uniforme e ferramentas, abre a rescisão, dá baixa e agenda o exame demissional num passo a passo.

1. Em **📝 Editar**, mude o status para **Demitido** e informe a **📅 Data da Demissão**.
2. Salve. Aparece o aviso *"… marcado como Demitido. Calcule a rescisão trabalhista"* com o botão **🧮 Calcular Rescisão**.

O demitido **sai das listas ativas** (ponto, escala, QR, módulos de estoque) mas **todo o histórico fica**.

## Excluir

Clique em **🗑️** e confirme em **✅ Sim, excluir** (ou **❌ Cancelar**). Use só para cadastro feito por engano — para quem saiu da empresa, use **Demitir**.

---

## Exportar

- **📥 Baixar Excel — Ativos** e a planilha dos demitidos.
- **🗂️ Gerar ZIP — Todas as Fichas**: todas as fichas em PDF num arquivo só (**🔄 Reger ZIP** refaz depois de mudanças).

---

## E-mail do funcionário

O campo **✉️ E-mail** (no cadastro e no **📝 Editar**) é usado para enviar aviso/recibo de férias e contratos. O próprio funcionário pode pedir a correção pelo Portal.

## Perguntas comuns

**CPF inválido, mas está certo.** O sistema confere os dígitos verificadores; confira se não há um número trocado.

**Mudei a escala e as horas não bateram.** Confira também a *data de início da escala* — ela define em que ponto do ciclo (12x36, 6x1…) o funcionário está.

**Um funcionário aparece em 12x36 sem ser.** Até a versão 2026.10.10, salvar o **📝 Editar** podia trocar a escala para 12x36 sozinho. Abra o Editar, escolha a escala certa e salve — e confira as horas do período desde a edição.

**Demiti por engano.** Edite de novo e volte o status para **Ativo**.

**Grau de instrução / estado civil aparecem como *Não informado*.** O cadastro está em branco nesses campos — escolha a opção certa e salve. Deixar em branco não grava nada no lugar.
