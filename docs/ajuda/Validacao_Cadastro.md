# ☑️ Validação de Cadastro — pronto para as obrigações legais?

> **📌 Em resumo:** confere, antes de gerar **AFD, RAIS, GFIP, eSocial, DIRF e CAGED**, se os funcionários têm os campos que esses arquivos exigem (CPF, PIS, CBO, nascimento, admissão, CTPS e categoria eSocial) e se os dados da empresa (CNPJ e razão social) estão preenchidos. Mostra a porcentagem de prontidão de cada obrigação e a lista de quem tem pendência.
>
> **Quem usa:** RH e contabilidade, antes de gerar qualquer arquivo legal. **Onde fica:** menu lateral → **Funcionários → ☑️ Validação de Cadastro**.

<!-- print -->

---

### Passo a passo

1. **Dados da empresa** (no topo):
   - ✅ verde com o nome e o CNPJ — tudo certo.
   - 🏢 vermelho *Dados da empresa não configurados* — clique em **⚙️ Concluir Configuração da Empresa**.
     **Todos** os arquivos legais precisam do CNPJ e da razão social.
2. Marque **Incluir funcionários inativos/demitidos** se for gerar algo que cobre o ano todo (ex.: RAIS e DIRF
   incluem quem saiu no ano). Por padrão, só os ativos entram.
3. Confira os **cartões**: total de funcionários, quantos têm **cadastro completo** e quantos têm **pendências**.
4. Em **Prontidão por obrigação**, cada barra mostra quantos funcionários estão prontos para aquele arquivo
   (ex.: *RAIS — 45/50 prontos (90%) · 5 pendente(s)*).
5. Em **Pendências por funcionário**, a tabela traz o nome, a matrícula, os **campos em falta**, quantos são e as
   **obrigações afetadas**. Use **Filtrar por obrigação afetada** para ver só quem trava, por exemplo, o eSocial.
6. Corrija os campos na **🗂️ Ficha do Funcionário** (ou em **👥 Funcionários**) e volte aqui para revalidar.
7. **⬇️ Baixar pendências (CSV)** gera a lista (com o filtro aplicado) para mandar a quem vai completar os dados.

### Que campo cada obrigação exige

| Campo | AFD | RAIS | GFIP | eSocial | DIRF | CAGED |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| CPF | ✔ | ✔ | | ✔ | ✔ | ✔ |
| PIS/PASEP | | ✔ | ✔ | ✔ | | ✔ |
| CBO | | ✔ | | ✔ | | ✔ |
| Data de nascimento | | | | ✔ | ✔ | |
| Data de admissão | | ✔ | | ✔ | | ✔ |
| CTPS | | | | ✔ | | |
| Categoria eSocial | | | | ✔ | | |

> Basta o PIS **ou** o PIS/PASEP estar preenchido.

---

### Dúvidas comuns

**Corrigi o cadastro e a pendência continua.** Confira se salvou a ficha. A tela lê o banco a cada vez que é
aberta — troque de tela e volte.

**O que acontece se eu gerar o arquivo com pendências?** O arquivo sai **incompleto ou inválido** para quem tem
campo faltando (ex.: o AFD deixa de fora quem não tem CPF). Corrija antes de transmitir.

**Onde descubro o CBO de uma função?** No site do Ministério do Trabalho (busca por CBO) ou com a contabilidade.
O CBO fica no cadastro do funcionário.
