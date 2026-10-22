# ✏️ Registrar Ponto

> **📌 Em resumo:** é onde entram os horários de trabalho (entrada, almoço e saída). Dá para lançar **um dia**, **gerar o mês inteiro** pela escala, **ler a foto de uma folha de ponto de papel**, **importar uma planilha** ou deixar o funcionário bater pelo **QR Code** no celular. Ao salvar, o sistema calcula sozinho horas normais, extras 50%/100% e adicional noturno.
>
> **Quem usa:** RH / departamento pessoal. **Onde fica:** menu **✏️ Registrar Ponto** (abas *✏️ Registrar Ponto* e *📱 QR Ponto*).

<!-- print -->

---

## Formas de lançar o ponto

| Forma | Quando usar | Onde |
|---|---|---|
| 1. Registro de um dia | Lançamento avulso ou correção | Registrar Ponto › 📝 Registro Individual |
| 2. Gerar o mês pela escala | Funcionário com horário fixo | Expander 📅 Gerar Registros do Mês |
| 3. Foto ou PDF da folha (OCR) | Folha de ponto de papel ou escaneada | 📷 Importação por Foto ou PDF |
| 4. Planilha Excel/CSV | Muitos registros de uma vez | 📊 Importação em Massa |
| 5. App de ponto (planilha) | Funcionários que batem pelo app | Barra lateral › ⚙️ Ações do sistema |
| 6. QR Code no celular | Batida na hora, sem computador | aba 📱 QR Ponto (veja a seção QR Ponto) |

---

## 1. Registrar um dia (passo a passo)

1. Em **👤 Selecione o Funcionário**, escolha a pessoa.
2. Em **📅 Data do Trabalho**, escolha o dia.
3. Ajuste **Entrada**, **Almoço (Ida)**, **Almoço (Retorno)** e **Saída** (já vêm 08:00, 12:00, 13:00 e 17:00).
4. Clique em **💾 Salvar Registro**.

O que pode aparecer:
- 🚫 **REGISTRO NEGADO** — o funcionário está de **férias** nesse dia.
- ⚠️ **Já existe um registro** nesse dia — o novo **substitui** o anterior (é assim que se corrige um dia lançado errado).
- 🎉 **Feriado** — todas as horas do dia viram **Extra 100%**.

## 2. Gerar o mês inteiro pela escala

1. Escolha o funcionário e abra **📅 Gerar Registros do Mês Automaticamente (conforme Escala)**.
2. Escolha **mês** e **ano** e os **horários padrão**.
3. Clique em **🚀 Gerar e Salvar Registros do Mês** e acompanhe a barra de progresso.

O sistema segue a escala do funcionário (5x2, 6x1, 12x36…): gera só os **dias de trabalho**, **pula folgas e férias**, e em **feriado trabalhado** lança como extra 100%. No fim mostra quantos dias gerou e quantos pulou.

> ⚠️ Dias que **já tinham registro são sobrescritos** com o horário padrão. Se o mês já tem batidas reais, não use o gerador — lance só os dias que faltam.

## 3. Foto ou PDF da folha de ponto (OCR)

1. Em **📷 Importação por Foto ou PDF (OCR)**, escolha o **funcionário da folha** e o **mês da folha** (os dias lidos são gravados nesse mês).
2. Envie fotos e/ou PDF em **📎 Foto(s) e/ou PDF da folha de ponto** — pode misturar no mesmo envio. No PDF (folha escaneada, por exemplo) **cada página é lida como uma folha** (até 31 páginas por arquivo).
3. Clique em **🔎 Ler e importar**. Para cada foto ou página aparece quantos registros foram salvos.

Para ler bem: luz uniforme, sem flash; celular paralelo ao papel; folha lisa; no scanner, pelo menos 200 dpi. Confira os dias em *Relatórios de Ponto* depois.

## 4. Planilha (Excel ou CSV)

1. Em **📊 Importação em Massa por Planilha**, clique em **⬇️ Baixar modelo** e veja o formato em **📋 Formato da planilha**.
   Para preencher **à mão**, use **🖨️ Modelo em PDF**: a mesma folha de papel, colorida, para imprimir (depois mande a foto ou o PDF escaneado em **📷 Importação por Foto ou PDF (OCR)**).
2. Preencha e envie em **📎 Selecione a planilha**.
3. O sistema mostra quantas linhas leu e as **linhas com erro** (clique para ver o motivo).
4. Clique em **💾 Importar N registro(s) válido(s)**. Datas que já tinham registro são **ignoradas** (não sobrescreve).

## 5. App de ponto

As batidas do app chegam por uma planilha e são importadas **sozinhas a cada 1 hora**. Para puxar na hora: barra lateral › **⚙️ Ações do sistema** › **📱 Sincronizar App de Ponto**. Detalhes em *📲 Ponto App Móvel*.

---

## O que o sistema calcula sozinho

- Horas **normais**, **extra 50%**, **extra 100%** (domingo/feriado) e **adicional noturno** (padrão rural: 21h–5h; a regra fica em *⚙️ Configurações → ⚖️ Legais*).
- Respeita a **escala** do funcionário e o calendário de **feriados**.
- Recusa lançamento em dia de **férias**.
- Tudo aparece em *📄 Relatórios de Ponto* (espelho, resumo financeiro e carta de ponto).

---

## Perguntas comuns

**Lancei um horário errado. Como corrijo?** Lance o mesmo dia de novo com o horário certo — o registro é substituído.

**Funcionário não fez almoço.** O sistema sempre considera um intervalo: em jornada de 4h ou mais **sem batida de almoço** ele desconta **1h automaticamente** (a CLT, art. 71, exige intervalo acima de 6h). Ida e retorno no mesmo horário também viram 1h. Lance os horários reais do intervalo que houve.

**O intervalo saiu 1h, mas lancei outro valor.** Se o intervalo digitado passar de 4h (ex.: ida 13:00 e retorno 12:00, invertidos), o sistema entende como erro de digitação e usa 1h. Confira a ordem dos horários.

**As horas aparecem zeradas no relatório.** Abra o mês em *Relatórios de Ponto*: ele recalcula sozinho; se continuar zerado, confira a escala e a data de início da escala no cadastro.
