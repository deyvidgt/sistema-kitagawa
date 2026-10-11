# 📅 Feriados e Pontos Facultativos

> **📌 Em resumo:** cadastro dos feriados da empresa — nacionais, estaduais, **municipais** e pontos facultativos. Importa os nacionais automaticamente (BrasilAPI), busca os do **município** (IBGE), aceita cadastro manual e mostra a prévia do calendário do ano. Os feriados daqui aparecem na **Escala** (dia destacado, sugestão automática de escala).
>
> **Quem usa:** RH. **Onde fica:** menu **📅 Feriados**.

<!-- print -->

---

## A tela

| Parte | Para que serve |
|---|---|
| **Cadastro manual** (esquerda) | Incluir um feriado avulso (ex.: aniversário da cidade) |
| **Importação automática** (direita) | Trazer os feriados nacionais de um ano |
| 🏛️ **Importar Feriados por Município (IBGE)** | Buscar os feriados de uma cidade |
| 📅 **Prévia do Calendário** | Ver os feriados do ano escolhido |
| 📋 **Feriados Cadastrados** | Lista com filtros por ano e tipo, total e exclusão |

---

## Começo de ano (passo a passo)

1. Em **Importação automática**, informe o **Ano para importação** e clique em **📥 Importar Feriados de (ano)**. Se o ano já tem feriados, o botão vira **🔄 Atualizar Feriados de (ano)**.
2. Abra **🏛️ Importar Feriados por Município (IBGE)**, escolha o **Município**, clique em **🔍 Buscar Feriados** e depois em **💾 Importar N feriado(s) para o banco**. Os que já existiam são ignorados.
3. Complete o que faltar no **cadastro manual**: **Data do Feriado**, **Nome**, **Tipo** (*Local, Estadual, Nacional* ou *Ponto Facultativo*) e **💾 Salvar Feriado**.
4. Confira em **📅 Prévia do Calendário**.

Para excluir: **📋 Feriados Cadastrados** → botão de excluir na linha → confirme.

---

## Feriados nacionais (Lei 662/1949 e alterações)

| Data | Feriado |
|---|---|
| 01/01 | Confraternização Universal |
| móvel | Sexta-feira Santa (Paixão de Cristo) |
| 21/04 | Tiradentes |
| 01/05 | Dia do Trabalho |
| 07/09 | Independência |
| 12/10 | Nossa Senhora Aparecida |
| 02/11 | Finados |
| 15/11 | Proclamação da República |
| 20/11 | Dia Nacional de Zumbi e da Consciência Negra (Lei 14.759/2023) |
| 25/12 | Natal |

> Carnaval e Corpus Christi são **ponto facultativo** no calendário federal (podem ser feriado por lei estadual/municipal ou convenção coletiva). Cadastre-os como *Ponto Facultativo* ou *Local*, conforme o caso.

---

## Como os feriados entram no cálculo de horas

- O **cálculo das horas do ponto** (extra 100% em feriado trabalhado) usa o calendário oficial de feriados **nacionais e do estado** que já vem embutido no sistema.
- Os feriados **cadastrados nesta tela** (inclusive municipais) aparecem na **Escala** e na sugestão automática de escala.

> ⚠️ Feriado **municipal** trabalhado: confira as horas do dia em *Relatórios de Ponto* — hoje ele **não** vira extra 100% automaticamente no cálculo do ponto.

---

## Perguntas comuns

**A importação não trouxe nada.** A importação usa a internet (BrasilAPI/IBGE). Tente de novo mais tarde ou cadastre à mão.

**Cadastrei duas vezes o mesmo feriado.** Exclua um deles em *📋 Feriados Cadastrados*.
