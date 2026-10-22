# 🕓 AFD / AEJ — Arquivos do ponto (Portaria 671/2021)

> **📌 Em resumo:** gera os dois arquivos legais do ponto que a fiscalização do trabalho pode pedir: o **AFD** (Arquivo-Fonte de Dados — todas as batidas, no leiaute do REP-A versão 003) e o **AEJ** (Arquivo Eletrônico de Jornada — a jornada apurada, leiaute versão 001). Os dois são montados a partir dos registros de ponto do sistema, mês a mês.
>
> **Quem usa:** RH e departamento pessoal, quando a fiscalização ou o contador pedir. **Onde fica:** menu lateral → **Obrigações Legais → 🕓 AFD / AEJ (671/2021)**.

<!-- print -->

> ⚠️ **Arquivos reconstituídos:** são gerados a partir dos registros de ponto do sistema, para **conferência e
> atendimento à fiscalização**. Não substituem um **REP homologado** (AFD) nem um **PTRP homologado** (AEJ)
> quando a lei exigir um.

---

### Aba 🕓 AFD — marcações de ponto

O AFD traz **cada batida** de cada empregado no mês (as do ✏️ Registrar Ponto e as do 📲 App de ponto).

1. Escolha o **Mês de referência** e o **Ano**.
2. Confira os dados do empregador (vêm da **🚀 Configuração Inicial**, onde ficam o CNPJ, a razão social e o endereço):
   - **Identificador do empregador** — CNPJ ou CPF (produtor rural pessoa física usa CPF).
   - **CNPJ/CPF do empregador** e **Razão social / nome do empregador**.
   - **CNO / CAEPF** — opcional (obra ou produtor rural com CAEPF).
   - **CPF do responsável pela geração** — quem está gerando o arquivo.
   - **Local de prestação de serviços** — o endereço da fazenda/empresa.
3. Clique em **🕓 Gerar AFD do mês**. A mensagem verde mostra quantas marcações e de quantos empregados entraram,
   e o período.
4. Clique em **⬇️ Baixar AFD (.txt)**.

> **Funcionários sem CPF ficam fora do arquivo** — aparece o aviso *⚠️ N funcionário(s) sem CPF (excluídos do
> AFD)* com os nomes. Cadastre o CPF na ficha e gere de novo. A tela **☑️ Validação de Cadastro** mostra antes
> quem está sem CPF.

<!-- print: AFD_AEJ_AEJ | AEJ — jornada apurada -->

### Aba 🗓️ AEJ — jornada apurada

O AEJ é o "par" do AFD: em vez das batidas cruas, traz a **jornada tratada** de cada dia, comparada com o
horário contratual.

1. Escolha o **Mês de referência** e o **Ano**.
2. **Empregador:** identificador (CNPJ/CPF), número e razão social.
3. **Horário contratual padrão (aplicado a todos):** Entrada, Saída almoço, Volta almoço, Saída e **Jornada
   (min)**. Vêm da configuração da jornada; o sistema não guarda um horário contratual diferente para cada
   funcionário, então este é usado para todos.
4. **E-mail do responsável/desenvolvedor** — exigido no registro do PTRP do arquivo.
5. Clique em **🗓️ Gerar AEJ do mês** e depois em **⬇️ Baixar AEJ (.txt)**.

---

### Dúvidas comuns

**Aparece "Nenhuma marcação de ponto encontrada".** Não há batida registrada no mês escolhido. Confira em
**📄 Relatórios de Ponto**.

**Aparece "Informe o CNPJ/CPF do empregador".** O campo do empregador está vazio. Preencha aqui ou, para vir
preenchido sempre, na **🚀 Configuração Inicial** (dados da empresa).

**O fiscal pediu o arquivo assinado.** O AFD sai com a marca `ASSINATURA_DIGITAL_EM_ARQUIVO_P7S` no lugar da
assinatura, como o leiaute prevê quando ela vai num arquivo separado. Assine o .txt com o certificado digital da
empresa (gera o arquivo .p7s) e entregue os dois juntos.

**Em que formato sai?** Texto (.txt) no padrão ISO-8859-1, como pede a Portaria — não abra e salve no Bloco de
Notas, para não mudar a codificação.
