# 🏛️ e-Social XML

> **📌 Em resumo:** gera os **arquivos XML dos eventos do eSocial** a partir dos dados do sistema: **S-1200** (remuneração), **S-2200** (admissão), **S-2299** (desligamento), **S-2210** (CAT), **S-2220** (ASO — monitoramento da saúde), **S-2230** (afastamento) e **S-2240** (condições ambientais / agentes nocivos). Você baixa o XML e envia pelo programa do contador ou ferramenta com certificado digital.
>
> **Quem usa:** RH / contabilidade. **Onde fica:** menu **🏛️ e-Social XML**.

<!-- print -->

---

## Antes de tudo

1. Informe **CNPJ do empregador** e **Razão social**.
2. Escolha o **Ambiente**: **2 — Testes/Homologação** (padrão, para conferir) ou **1 — Produção** (envio oficial).

---

## As abas (eventos)

| Aba | Evento | De onde vêm os dados |
|---|---|---|
| 💰 **S-1200 Remuneração** | Remuneração mensal de um trabalhador | Escolha o funcionário e o **salário bruto** |
| 📥 **S-2200 Admissão** | Cadastro do vínculo — enviar **antes do início** do trabalho | Cadastro do funcionário (CPF, PIS, CBO, salário, admissão) |
| 📤 **S-2299 Desligamento** | Desligamento — até **10 dias** após | Funcionários com status *Demitido* + **Motivo do desligamento** |
| 🚨 **S-2210 CAT** | Acidente de trabalho — até o 1º dia útil | CATs registradas em *📋 CAT* + tipo de acidente |
| 🩺 **S-2220 ASO** | Exame ocupacional (admissional, periódico, retorno, mudança de função, demissional) — até o dia 15 do mês seguinte | Exames marcados como **realizados** na *📅 Agenda de Exames* + nome, CRM e UF do médico do ASO e do coordenador do PCMSO |
| 🏥 **S-2230 Afastamento** | Afastamento temporário | Afastamentos de *📋 Afastamentos* |
| **S-2240** | Condições ambientais do trabalho | Funcionário + **Tipo de avaliação** (*Qualitativa* ou *Laudo quantitativo*) |

Em cada aba: escolha o funcionário/registro e clique em **⚙️ Gerar S-xxxx**, depois baixe o XML.

---

## Para o XML sair certo, tenha no cadastro

- **CPF** e **PIS** válidos, **data de nascimento**;
- **CBO** da função, salário base, data de admissão;
- Para S-2299: **data de demissão** e status *Demitido*.

---

## Importante

- O sistema **gera** o arquivo; o **envio** ao eSocial exige **assinatura com certificado digital** (e-CNPJ/e-CPF) — feito pelo contador ou por programa de transmissão.
- Gere primeiro em **ambiente de testes** para validar, e só então em produção.
- Para a parte de retenções em serviços tomados, veja *📋 EFD-Reinf*; para a guia de contribuições, *DCTFWeb*.

---

### As outras abas da tela

**📥 S-2200 Admissão**

<!-- print: eSocial_XML_S_2200_Admissao | 📥 S-2200 Admissão -->

**📤 S-2299 Desligamento**

<!-- print: eSocial_XML_S_2299_Desligamento | 📤 S-2299 Desligamento -->

**🚨 S-2210 CAT**

<!-- print: eSocial_XML_S_2210_CAT | 🚨 S-2210 CAT -->

**🩺 S-2220 ASO**

<!-- print: eSocial_XML_S_2220_ASO | 🩺 S-2220 ASO -->

**🏥 S-2230 Afastamento**

<!-- print: eSocial_XML_S_2230_Afastamento | 🏥 S-2230 Afastamento -->

**🌡️ S-2240 Condições Ambientais**

<!-- print: eSocial_XML_S_2240_Condicoes_Ambientais | 🌡️ S-2240 Condições Ambientais -->
