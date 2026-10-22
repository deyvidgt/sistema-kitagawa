# 📋 EFD-Reinf

> **📌 Em resumo:** gera os **XMLs da EFD-Reinf** para os **serviços tomados com retenção de INSS** (ex.: empresa terceirizada que presta serviço na fazenda, com 11% retido na nota): **R-1000** (cadastro da sua empresa), **R-2010** (cada prestador no mês, com valor bruto, base, INSS retido e SENAR) e **R-9001** (fechamento do mês).
>
> **Quem usa:** contabilidade / financeiro. **Onde fica:** menu **📋 EFD-Reinf**.

<!-- print -->

---

## Antes de tudo

Escolha o **Ambiente** (testes ou produção) e informe **CNPJ da empresa (contratante)** e **Razão social**. As abas R-1000, R-2010 e R-9001 só aparecem **depois que o CNPJ é informado** (até lá a tela mostra *⚠️ Informe o CNPJ para gerar os XMLs*).

## As 3 abas

### 📋 R-1000 Contribuinte
Cadastro da empresa na EFD-Reinf — **uma vez** e quando algo mudar. Informe a **Competência (AAAA-MM)** de início e a **Classificação tributária** (*01 Empresa em geral, 07 MEI, 22 Entidade imune/isenta, 99 Outras*) → **⚙️ Gerar R-1000**.

### 🔧 R-2010 Serviços Tomados
**Um evento por prestador por mês.** Informe **CNPJ** e **nome do prestador**, **Competência**, **CNAE do serviço** (7 dígitos), **Valor bruto da NF**, **Base de cálculo do INSS**, **INSS retido** e, em atividade agropecuária, o **SENAR** → **⚙️ Gerar R-2010**.

### 🔒 R-9001 Fechamento
Depois de todos os R-2010 do mês: **Competência** e **Total de INSS retido no período** → **⚙️ Gerar R-9001**.

---

## Envio

O sistema **gera** os XMLs; a transmissão é feita com **certificado digital** pelo programa do contador ou pelos canais da Receita (e-CAC / SPED). Prazo: até o **dia 15 do mês seguinte**. Os valores declarados aqui alimentam a **DCTFWeb**.

> Atividade rural: verifique com a contabilidade a incidência de **SENAR** e **GILRAT (RAT × FAP)**.
