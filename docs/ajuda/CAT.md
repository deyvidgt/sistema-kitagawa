# 📋 CAT — Comunicação de Acidente de Trabalho

> **📌 Em resumo:** registra o **acidente de trabalho** (típico, de trajeto ou doença ocupacional) com todos os dados que a CAT exige — acidentado, data/hora, local, parte do corpo, agente causador, afastamento, CID e médico — gera o **PDF da CAT**, leva ao **XML S-2210 do eSocial** e controla se ela já foi **comunicada ao INSS** (prazo: 1º dia útil seguinte; morte: imediato).
>
> **Quem usa:** técnico de segurança e RH. **Onde fica:** menu **📋 CAT**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| ➕ **Nova CAT** | Registrar o acidente |
| 📋 **Histórico** | PDF, XML S-2210, status, nº da CAT no INSS; corrigir ou anular |
| 📊 **Painel** | Números de acidentes e aviso das CATs **não comunicadas** |

---

## Registrar (passo a passo)

1. **Tipo de CAT**: *Inicial* (primeiro registro), *Reabertura* (agravamento/recidiva) ou *Comunicação de Óbito*.
2. **Funcionário Acidentado** — em **Dados do acidentado** vêm cargo, setor, PIS e admissão do cadastro (confira).
3. **Tipo de Acidente**: *Típico* (no trabalho), *Trajeto* (casa ↔ trabalho) ou *Doença Ocupacional*.
4. **Data do Acidente**, **Hora** e **Local** (ex.: *Galpão 2 – setor colheita*).
5. **Descrição do Acidente** (obrigatória): o que a pessoa fazia, o que aconteceu, como.
6. **Parte do Corpo Atingida** e **Agente Causador**.
7. Marque **Houve afastamento?** (informe início e dias) e **Houve óbito?**, se for o caso.
8. Dados médicos: **CID**, **médico**, **CRM**, **local de atendimento** e **diagnóstico**.
9. **💾 Registrar CAT** — aparece o ID interno.

## Depois de registrar

Na aba **📋 Histórico**, escolha a CAT pelo ID:
- **📄 Gerar PDF** — para arquivo e assinatura (com **🖨️ Imprimir** ao lado);
- **🏛️ XML S-2210 (e-Social)** — abre o eSocial na aba do evento S-2210 para gerar o XML;
- **✏️ Atualizar status / N° INSS** — mude para *✅ Comunicada ao INSS* e informe o **número da CAT**; ao final, *🔒 Encerrada*.

O **📊 Painel** avisa quantas CATs ainda não foram comunicadas ao INSS.

### Corrigir ou anular
Abra **✏️ Corrigir ou anular uma CAT**, escolha o registro em **Registro**, corrija tipo de CAT, tipo de acidente, data, hora, local, parte do corpo, agente causador, afastamento, óbito, dados médicos ou observações e clique em **💾 Salvar alterações**. A CAT **não é apagada** (é documento legal): para invalidar, escreva o **Motivo da anulação**, marque **Confirmar anulação deste registro** e clique em **🚫 Anular** — fica marcada como *Anulada*, com o motivo nas observações. Toda alteração fica na *🔍 Auditoria*, com o valor de antes e o de depois.

---

## Regras importantes

| Item | Regra |
|---|---|
| Prazo | Até o **1º dia útil** após o acidente; **imediato** em caso de morte (Lei 8.213/91, art. 22) |
| Quem emite | A empresa; se não emitir, podem emitir o próprio acidentado, dependentes, sindicato, médico ou autoridade |
| Envio | Pelo **eSocial** (evento S-2210) |
| Estabilidade | 12 meses após o retorno de afastamento acidentário com auxílio do INSS (art. 118) |

---

## Ligações com outras telas

- **⚠️ Ocorrências › 📋 Boletinho de Acidente** — o relatório interno do acidente;
- **📋 Afastamentos** — registre o afastamento (B91) após a CAT;
- **🏛️ e-Social XML** — evento S-2210;
- **🩺 Atestados** — ASO de retorno ao trabalho.

---

### As outras abas da tela

**📋 Histórico**

<!-- print: CAT_Historico | 📋 Histórico -->

**📊 Painel**

<!-- print: CAT_Painel | 📊 Painel -->
