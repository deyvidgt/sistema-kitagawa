# 🔧 Estoque de Peças — Almoxarifado e Oficina

> **📌 Em resumo:** controla as **peças da oficina da frota**: entradas (com custo médio), saídas (quem retirou, para qual máquina), inventário, transferência entre cidades, **lista de compras** e **pedidos** a fornecedores, **ordens de serviço** (as peças aplicadas saem do estoque sozinhas), pneus e relatórios. Os mecânicos e responsáveis vêm do **cadastro do RH**, e as peças em falta aparecem no **🏠 Início**.
>
> **Quem usa:** almoxarifado, mecânicos e gestores. **Onde fica:** menu **🔧 Estoque de Peças** (categoria Estoque).

<!-- print -->

Controle do almoxarifado da oficina da frota: entradas, saídas, inventário, lista de compras,
fornecedores, pedidos e relatórios, ligado às ordens de serviço da oficina.

> O Estoque de Peças tem **banco de dados próprio**, separado do RH. O login é o mesmo do RH.

---

### Quem pode usar

O acesso vem do **perfil do usuário no RH** (⚙️ Configurações → Usuários & Permissões):

| Perfil no RH | No Estoque de Peças |
|---|---|
| Administrador / Gestor | Tudo, inclusive configurações do módulo |
| 📦 Almoxarifado | Todo o estoque e a oficina, menos configurações |
| 🔧 Mecânico | Consultar peças, registrar saídas, O.S., pneus e o plano de revisões |
| Outros perfis | Não veem a aba |

---

### Como a tela é organizada

```
📦 Estoque de Peças (menu lateral, categoria Estoque)

No topo:  📦 Estoque · 📑 Gestão · 🔧 Oficina
Logo abaixo: as telas do grupo escolhido
Canto direito: resumo "X em falta · Y repor" (clique para ver a lista de compras)
```

---

### 📦 Estoque

> Os números de cada tela (Início, Consultar, Reposição, Histórico, Pedidos, Relatórios, O.S. e
> Revisões) aparecem em **cartões coloridos**: **vermelho** e **amarelo** só quando há algo a resolver (peça em
> falta, abaixo do mínimo, pedido atrasado, revisão vencida); quando está tudo em dia, o cartão fica verde.

- **Início:** números do dia, botões grandes de ação rápida ("Chegou peça", "Retirar peça", "Procurar uma
  peça"...), o que precisa de atenção e os últimos lançamentos.
- **Entrada e Saída:** passo a passo — 1. peça → 2. detalhes → 3. conferir.
  - Entrada calcula o **custo médio**.
  - Saída exige **quem retirou**, guarda máquina, fazenda/setor e lote, e **não deixa o saldo ficar negativo**.
  - **Ajuste de inventário** corrige o saldo pela contagem física.
  - **🔁 Transferência** leva peças de um almoxarifado (cidade) para outro.
- **Consultar:** busca sem acento por nome, código, marca, prateleira ou máquina; leitura de código de barras
  pela câmera; ficha da peça com gráfico do saldo, **onde foi usada** e **quando chegou**.
- **Reposição:** lista sugerida (em falta, abaixo do mínimo ou que acaba antes da entrega do fornecedor) e
  pedido por fornecedor com texto pronto e botão de WhatsApp.
- **Histórico:** todas as movimentações, com filtros, exportação para Excel e **estorno** de lançamento errado.
- **Cadastrar Peça:** formulário, importação de planilha Excel/CSV, restauração de peças arquivadas e,
  para o administrador, a aba **📍 Almoxarifados**.

> Recebimento por planilha: em *Entrada e Saída* ou *Reposição*, baixe o modelo com as peças pedidas,
> preencha o que chegou (quantidade, custo, NF) e envie — tudo entra de uma vez.

---

### 📑 Gestão

- **Pedidos de Compra:** criar, enviar por WhatsApp/PDF, acompanhar atrasos e receber em partes. Peças já
  pedidas não voltam a ser sugeridas na reposição.
- **Fornecedores:** contatos e prazos de entrega.
- **Relatórios:** relatório em PDF (resumo, posição do estoque, reposição, movimentações, curva ABC e folha de
  inventário), valor por categoria, consumo, itens parados, giro e exportação completa em Excel.

### 🔧 Oficina

- **Ordem de Serviço:** as peças aplicadas na O.S. **saem do estoque automaticamente**.
- **Pneus e Lagartas**, **Indicadores**, **Máquinas e Pessoas** (listas usadas nos lançamentos) e **Exportação**.
- **Horímetro do Abastecimento:** para máquina da frota, a O.S. já abre com a **última leitura lançada no ⛽ Abastecimento** (confira antes de gravar). As horas rodadas dos pneus usam a leitura mais nova entre a O.S. e o Abastecimento.
- **🗓️ Revisões** (plano de manutenção preventiva por horas): cadastre, para cada máquina, o **serviço** (troca de óleo, filtros...) e **a cada quantas horas**. A tela mostra a situação de cada uma: 🔴 vencida, 🟡 perto (faltam até 10% do intervalo), 🟢 em dia ou ⚪ sem horímetro. O horímetro atual é o mais novo entre a última O.S. e o ⛽ Abastecimento. Para registrar que foi feita, grave uma **O.S. Preventiva** e marque o serviço em *Revisões do plano feitas nesta O.S.*, ou use *Registrar revisão feita*. As vencidas e as que estão perto aparecem no **🏠 Início** do RH. Admin, gestor, almoxarifado e mecânicos mexem no plano.
- **💰 Custo por máquina** (em Indicadores): no período escolhido, soma as **peças** que saíram para cada máquina (saídas e O.S., sem estornos) com o que foi lançado para a **mesma placa no Abastecimento** (combustível, ARLA, filtros...).

### Ajustes do administrador

Não há mais uma página de configurações: cada ajuste fica na tela onde é usado.

| Ajuste | Onde fica |
|---|---|
| Regras da reposição (dias de consumo, margem, prazo) e dos lançamentos (mínimo sugerido, aviso de custo, exigir quem retirou); *voltar ao padrão* | **Reposição → ⚙️ Regras da reposição e dos lançamentos** |
| Almoxarifados (cidades) | **Cadastrar Peça → 📍 Almoxarifados** |
| Nome da empresa nos pedidos aos fornecedores | **Pedidos de Compra → 🏢 Nome da empresa nos pedidos** |
| Backup (Excel e arquivo do banco local) | **Exportar → 💾 Backup do estoque de peças** |

A versão do módulo aparece no menu do usuário (👤), no canto direito.

---

### Almoxarifados (cidades)

Cadastre as cidades em *Cadastrar Peça → 📍 Almoxarifados*. Cada peça passa a ter saldo e
mínimo em cada local. No topo da tela escolha a cidade ou **📍 Todos** (soma de tudo, com o detalhe por cidade).
Os lançamentos acontecem no almoxarifado escolhido.

---

### Dúvidas comuns

**A saída não deixa gravar.** O saldo ficaria negativo. Confira a quantidade ou faça antes um ajuste de
inventário com a contagem real.

**Lancei errado.** Em *Histórico*, use **estorno** no lançamento — o saldo volta e fica registrado quem estornou.

**A máquina não aparece.** Os veículos da **frota do ⛽ Abastecimento** entram nas listas sozinhos como *PLACA — MODELO* (menos os marcados como *Inativo*). Máquinas que não estão lá são cadastradas em *🔧 Oficina → Máquinas e Pessoas*.

**O nome do mecânico não aparece.** Os funcionários **ativos do RH** entram nas listas sozinhos (e os demitidos saem). Confira se a pessoa está **Ativa** em *👥 Funcionários*. Terceiros (prestador, mecânico de concessionária) são cadastrados em *🔧 Oficina → Máquinas e Pessoas*.

**Onde vejo as peças em falta sem abrir o módulo?** No **🏠 Início** do RH aparece um quadro *🔧 Estoque de Peças* com as peças em falta e a repor (para quem tem acesso ao módulo), com o botão **Abrir Estoque de Peças**.

**A peça está sem foto.** O sistema procura uma foto na internet sozinho depois de cadastrar ou importar e na primeira vez que a ficha abre. Se a internet ou o site de busca estiver fora, ele espera uns 10 minutos e tenta de novo depois — a peça não fica marcada como "sem foto". Se a busca funcionou e não achou nada, a busca automática não insiste: abra a ficha e use **🖼️ Foto** para buscar de novo, enviar um arquivo ou tirar com a câmera.
