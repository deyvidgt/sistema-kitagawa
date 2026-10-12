# 📥 Importar Funcionários

> **📌 Em resumo:** cadastra **muitos funcionários de uma vez** a partir de uma planilha Excel (.xlsx) ou CSV. O sistema reconhece sozinho as colunas pelo nome (NOME, CARGO, ADMISSÃO, SALÁRIO, EQUIPE…), mostra quais colunas entendeu e quais vai ignorar, e só grava depois da sua confirmação. Quem já existe (mesmo nome) **não é duplicado**.
>
> **Quem usa:** RH, principalmente na implantação do sistema. **Onde fica:** menu **📥 Importar Funcionários** (também em *Funcionários › 📥 Importar Funcionários via Planilha Excel*).

<!-- print -->

---

## Passo a passo

1. Prepare a planilha com **uma linha por funcionário** e um cabeçalho na primeira linha. Só a coluna **NOME** é obrigatória.
2. Em **Selecione a planilha (.xlsx ou .csv)**, envie o arquivo.
3. Confira o resumo: quantas linhas foram encontradas, **✅ Colunas reconhecidas** e **⚠️ Colunas ignoradas**.
4. Clique em **✅ Confirmar e Importar**. Aparece quantos foram importados.
5. Para mandar outro arquivo, **↩️ Importar outro arquivo**.

---

## Colunas que o sistema reconhece

| Na planilha (qualquer uma destas) | Vira |
|---|---|
| NOME, NOME COMPLETO, FUNCIONÁRIO | Nome |
| CARGO, FUNÇÃO | Função |
| TURNO, HORÁRIO | Turno |
| ESCALA, TIPO ESCALA | Escala (5x2, 6x1, 12x36…) |
| ADMISSÃO, DATA ADMISSÃO, DATA DE ADMISSÃO | Data de admissão |
| MATRÍCULA | Matrícula |
| SALÁRIO, SALÁRIO BASE | Salário base |
| EQUIPE, TIME, SETOR | Equipe/setor |
| EMAIL, E-MAIL | E-mail |
| TELEFONE, FONE, CELULAR | Telefone |

Maiúsculas/minúsculas e acentos não importam. Datas em `DD/MM/AAAA` ou `AAAA-MM-DD`.

---

## O que o sistema faz sozinho

- 🔎 Mapeia as colunas pelo nome — não precisa seguir uma ordem.
- 🚫 **Ignora quem já está cadastrado com o mesmo nome** (conta como duplicado, não sobrescreve).
- Os importados entram como **Ativos** e já aparecem em todas as telas.

---

## Perguntas comuns

**Importou 0 funcionários.** Confira se existe a coluna **NOME** e se os nomes não estão todos já cadastrados.

**Quero atualizar dados de quem já existe.** A importação não altera cadastros existentes; edite em *👥 Funcionários › 📝 Editar*.

**Depois de importar, o que conferir?** Escala e *data de início da escala* de cada um — elas definem folgas e horas no ponto.
