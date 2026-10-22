# 🌱 Insumos Agrícolas — Defensivos, Fertilizantes e Biológicos

> **📌 Em resumo:** controla o estoque de **herbicidas, inseticidas, fungicidas, fertilizantes e biológicos**: entradas, saídas para as fazendas, saldo por local, **validades**, **carência e reentrada** das aplicações e relatórios de consumo. Chuvas, colheita, aplicações aéreas e chegadas a granel ficam na aba vizinha **🌾 Lavoura**. Os funcionários são ligados ao **cadastro do RH**, o sistema **avisa quando o aplicador não tem NR-31 válida**, e os avisos de estoque/validade aparecem no **🏠 Início**.
>
> **Quem usa:** responsável pelos insumos, encarregados e gestores. **Onde fica:** menu **🌱 Insumos Agrícolas** (categoria Estoque).

<!-- print -->

Controle do estoque de herbicidas, inseticidas, fungicidas, fertilizantes e biológicos: saldo por local,
saídas para as fazendas, validades, carência e relatórios de consumo.

> O Insumos tem **banco de dados próprio**, separado do RH. O login é o mesmo do RH.

---

### Quem pode usar

| Perfil no RH | No Insumos |
|---|---|
| Administrador / Gestor | Administrador do módulo (inclui Auditoria e Importar/Backup) |
| 🌱 Insumos | Operador: lançamentos, consultas e relatórios |
| Outros perfis | Não veem a aba |

---

### Avisos importantes

Na **primeira entrada do dia**, abre sozinho no topo o quadro de **avisos importantes**, com quatro contadores —
**🔴 Estoque crítico / acabou**, **⛔ Vencidos com saldo**, **⏰ Vencem em 30 dias** e **🚷 Carência / reentrada** — e
os detalhes de cada grupo:

- **Estoque crítico ou acabou** — produto, saldo e a **sugestão de compra**;
- **Produtos vencidos ainda em estoque** — produto, depósito, quantidade e quando venceu;
- **Vencem nos próximos 30 dias** — produto, depósito, data e quantidade;
- **Aplicações com restrição** — aplicações ainda dentro da carência ou da reentrada.

Clique em **Ver todos os avisos** para abrir a aba completa ou em **Fechar** para seguir. Depois disso o quadro não
aparece mais naquele dia: os avisos ficam sempre na aba **🔔 Avisos**, que mostra o total no nome (ex.:
*🔔 Avisos (6)*). As telas do módulo ficam nas abas logo abaixo.

---

### Telas

| Tela | Para quê |
|---|---|
| 📊 Painel | Cartões coloridos (produtos com saldo, saídas em 30 dias, abaixo do mínimo, vencidos, vencendo em 90 dias — ficam vermelhos/laranja só quando há algo a resolver; passe o mouse para ver o cálculo), consumo mensal por classe, produtos mais usados, alertas de mínimo e validade |
| 🔔 Avisos | Lista completa dos avisos acima; no fim, *⚙️ Regras dos avisos e do estoque mínimo* (administrador) |
| 📦 Estoque | Cartões com quantos produtos estão ok, abaixo do mínimo, negativos e zerados (seguem a busca e os filtros); saldo de cada produto em cada local, coluna **📄 Bula** (link da bula achado sozinho na internet), ficha (saldo por local em cartões, bula e extrato do produto) |
| ⏰ Validades | Cartões por situação, na cor da urgência (vencido, 30, 60 e 90 dias, no prazo, sem data); vencidos e vencendo em 30/90 dias |
| 🔄 Movimentar | Saída para fazenda (vários produtos de uma vez, com cultura, talhão, área), entrada, transferência, devolução, ajuste com motivo e contagem de inventário |
| 📜 Histórico | Cartões com o total e a quantidade de cada tipo (entradas, saídas, transferências...) nos filtros escolhidos; todos os lançamentos com filtros, ✏️ Editar / 🗑️ Excluir, exportação para Excel, PDF e Word |
| 📈 Relatórios | Cartões com saídas, produtos, litros e quilos; consumo por produto, fazenda, classe, mês (meses em português, o mais recente primeiro) e funcionário; filtros por safra |
| 🗂️ Cadastros | Produtos (princípio ativo, dose/ha, carência, reentrada, embalagem), locais, fazendas e funcionários; **mesclar nomes duplicados** |
| 🛡️ Auditoria | Só administrador — quem lançou, alterou, excluiu ou acessou |
| 💾 Importar / Backup | Só administrador — importar planilha, exportar tudo para Excel, backup e restauração |

---

### 📄 Bula dos produtos

Ao abrir o **📦 Estoque**, o sistema procura sozinho na internet a bula de cada produto que ainda não tem — herbicidas, inseticidas, fungicidas, acaricidas, nematicidas, biológicos, adjuvantes e reguladores (adubo e calcário não têm bula). Dá preferência ao **PDF oficial da Adapar** e ao **PDF do fabricante**. O link aparece na coluna **📄 Bula** da tabela em poucos instantes.

O link achado é uma **sugestão**: na **🔎 Ficha do produto** aparece *🔎 achada na internet — confira se é a certa*.
- **✔️ Está certa** — passa a *✅ conferida*.
- **🔎 Ver opções** — mostra as outras bulas achadas para escolher (**Usar esta**).
- **✏️ Colar link** — para colocar o link certo à mão.
- **🗑️ Tirar** — remove o link.

Essas ações ficam na **🛡️ Auditoria**. Se a internet ou o site de busca estiver fora, o sistema tenta de novo depois, sozinho.

### Registrar uma saída para a fazenda

```
🌱 Insumos Agrícolas → 🔄 Movimentar → Saída

  Local de origem:  de onde sai o produto
  Fazenda:          destino
  Produtos:         um ou vários, com a quantidade de cada
  Cultura / talhão / área (ha): usados nos relatórios e no cálculo de dose
  Funcionário:      quem aplicou
```

> O sistema avisa se a dose por hectare passar da recomendada no cadastro do produto.

> 👷 Ao escolher o funcionário, o sistema confere o curso **NR-31** dele no RH (*🎓 Cursos NR*) e avisa se ele **não tem o curso**, se **venceu** ou se **vence nos próximos 30 dias** — a NR-31 exige capacitação para quem aplica agrotóxico. A tela *🔔 Avisos › Aplicações* também lista quem aplicou nos últimos 90 dias sem NR-31 válida.

---

### Funcionários ligados ao RH

A lista de funcionários do Insumos passa a seguir o **cadastro do RH**:

1. Na primeira vez, o administrador abre **🗂️ Cadastros › 👷 Funcionários › 👥 Funcionários do RH** (o módulo mostra um aviso lembrando).
2. O relatório mostra quantos nomes **já batem**, quem está **só no RH**, **demitidos a inativar** e quem está **só no Insumos** (terceiros).
3. Para **nomes parecidos** (ex.: *JOÃO SILVA* no RH e *JOÃO DA SILVA* no Insumos), escolha se é a mesma pessoa — o cadastro do Insumos passa a usar o nome do RH e **o histórico continua junto**.
4. Clique em **✅ Confirmar e ligar ao RH**.

Depois disso, a cada entrada no módulo: **admitidos no RH entram** na lista, **demitidos ficam inativos** e quem voltou é **reativado**. O histórico de lançamentos não muda, e terceiros (que não existem no RH) continuam na lista.

### Avisos no Início do RH

Para quem tem acesso ao módulo, o **🏠 Início** do RH mostra o quadro *🌱 Insumos Agrícolas* com insumos acabando/abaixo do mínimo, vencidos ou vencendo e aplicações com alerta, e o botão **Abrir Insumos Agrícolas**.

---

### Dúvidas comuns

**O saldo está diferente da planilha.** O saldo é calculado a partir das movimentações. Confira o extrato do
produto em *📦 Estoque* e, se precisar, faça uma **contagem de inventário** em *Movimentar*.

**O mesmo produto aparece com dois nomes.** Use *🗂️ Cadastros → Mesclar duplicados* — o sistema já sugere os
pares parecidos e junta o histórico.

**Como é calculado o estoque mínimo?** Se não houver mínimo digitado no cadastro, vale **5% do total que
chegou**. O percentual e os prazos dos avisos mudam em *🔔 Avisos → ⚙️ Regras dos avisos e do estoque mínimo*.
