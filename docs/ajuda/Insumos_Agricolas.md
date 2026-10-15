# 🌱 Insumos Agrícolas — Defensivos, Fertilizantes e Biológicos

> **📌 Em resumo:** controla o estoque de **herbicidas, inseticidas, fungicidas, fertilizantes e biológicos**: entradas, saídas para as fazendas, saldo por local, **validades**, **carência e reentrada** das aplicações e relatórios de consumo. Na tela **🌾 Lavoura** ficam também as **chuvas** por fazenda, a **colheita** (toneladas, ATR, AR), as **aplicações aéreas** e as **chegadas a granel** de adubo e calcário. Os funcionários são ligados ao **cadastro do RH**, o sistema **avisa quando o aplicador não tem NR-31 válida**, e os avisos de estoque/validade aparecem no **🏠 Início**.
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

No topo da tela fica um único bloco **🔔 Avisos**, com o resumo no título (ex.: *4 produto(s) acabando ou abaixo do mínimo · 2 vencidos/vencendo*). Na primeira entrada do dia ele abre sozinho com os detalhes:

- **Estoque:** acabou, crítico, abaixo do mínimo ou acabando (com previsão e sugestão de compra)
- **Validade:** produtos vencidos ainda em estoque e vencendo em 30/60/90 dias
- **Aplicação:** fora da carência, reentrada em andamento e dose acima da recomendada

Use **Ver todos os avisos** para abrir a tela completa ou **Fechar** para seguir. Depois o bloco fica recolhido:
clique nele e em **🔔 Ver alertas importantes** para ver os detalhes de novo. O aviso de ligar os funcionários
ao RH também aparece dentro dele. As telas do módulo ficam nas abas logo abaixo do bloco.

---

### Telas

| Tela | Para quê |
|---|---|
| 📊 Painel | Saídas do mês, consumo mensal por classe, produtos mais usados, alertas de mínimo e validade |
| 🔔 Avisos | Lista completa dos avisos acima; no fim, *⚙️ Regras dos avisos e do estoque mínimo* (administrador) |
| 📦 Estoque | Saldo de cada produto em cada local, ficha e extrato do produto |
| ⏰ Validades | Vencidos e vencendo em 30/90 dias |
| 🔄 Movimentar | Saída para fazenda (vários produtos de uma vez, com cultura, talhão, área), entrada, transferência, devolução, ajuste com motivo e contagem de inventário |
| 📜 Histórico | Todos os lançamentos com filtros, ✏️ Editar / 🗑️ Excluir, exportação para Excel, PDF e Word |
| 📈 Relatórios | Consumo por produto, fazenda, classe, mês e funcionário; filtros por safra |
| 🌾 Lavoura | Chuvas por fazenda, colheita (t, ATR, AR), aplicações aéreas (drone/avião) e chegadas a granel |
| 🗂️ Cadastros | Produtos (princípio ativo, dose/ha, carência, reentrada, embalagem), locais, fazendas e funcionários; **mesclar nomes duplicados** |
| 🛡️ Auditoria | Só administrador — quem lançou, alterou, excluiu ou acessou |
| 💾 Importar / Backup | Só administrador — importar planilha de estoque, **importar o histórico da lavoura**, exportar tudo para Excel, backup e restauração |

---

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

### 🌾 Lavoura

Quatro seções no topo da tela. Em todas: filtro de **período** (padrão: ano atual) e **fazendas**, lista para
excluir um registro (clique na linha, marque *Confirmar exclusão*) e exportação para Excel, PDF e Word.

**🌧️ Chuvas** — como na planilha: escolha o **dia** e preencha os milímetros de cada fazenda na grade (deixe em
branco quem não teve leitura) e clique em **💾 Salvar chuvas do dia**. Se o dia já tinha leitura, o valor é
**corrigido** (não duplica). Embaixo: milímetros **por mês e fazenda**, total do período e gráfico.

**🚜 Colheita** — data, fazenda, frente, **toneladas**, **ATR** e **AR**. Se o resultado da usina ainda não saiu,
deixe ATR/AR em 0. O resumo por fazenda e por frente soma as toneladas e calcula o **ATR/AR médio ponderado
pelas toneladas** (os dias sem ATR ficam fora da média).

**🛩️ Aplicações aéreas** — data, fazenda, **drone ou avião**, finalidade (maturador, pré-seca...), área,
produtos e doses, prestador/piloto.

**🚛 Chegadas a granel** — adubo, calcário, gesso etc. entregues **direto na área da fazenda**: produto
(ou cadastre um novo em KG ou T), quantidade, fazenda, talhão, responsável pelo recebimento, NF e fornecedor.
A chegada **conta no consumo da fazenda** (📈 Relatórios), mas **não mexe no saldo dos depósitos** nem gera
aviso de "acabou". Para corrigir, use ✏️ Editar / 🗑️ Excluir na lista.

> Produto que chegou num **depósito** (ex.: Barracão) não é granel: lance como **Entrada** em *🔄 Movimentar*.

### Importar o histórico da lavoura

```
🌱 Insumos Agrícolas → 💾 Importar / Backup → 🌾 Importar histórico da lavoura
```

1. Envie a planilha (.xlsx) e clique em **🔍 Analisar planilha**. Nada é gravado ainda.
2. Confira os números e os **⚠️ avisos**: datas sem cabeçalho, TOTAL que não bate com os dias, ano corrigido
   pelo título do bloco (ex.: *DEZEMBRO 2023* com datas digitadas em 2024), descarga em depósito, quantidade
   duvidosa.
3. Na tabela **Fazendas da planilha**, confira a coluna **Ligar a**: nomes parecidos (ex.: *ISRRAEL* → *ISRAEL*)
   já vêm ligados. Troque se a sugestão estiver errada ou escolha *➕ Cadastrar como nova*.
4. Clique em **📥 Importar histórico da lavoura**.

O sistema lê as abas de **chuvas**, **colheita** (cabeçalho com *Tonelada* e *ATR*), **voos drone e avião** e
**chegadas de produtos da roça**. Na chegada a granel, valores **abaixo de 100 são toneladas** e os demais são
**kg** (tudo é gravado em kg, com o valor original na observação). Reimportar a mesma planilha **não duplica**,
e os nomes ligados viram apelidos: na próxima importação já são reconhecidos.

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

**A chegada de calcário não aparece no estoque.** Está certo: a chegada a granel vai direto para a área da
fazenda e só entra no consumo (📈 Relatórios e 🌾 Lavoura → Chegadas a granel).

**Não consigo excluir uma fazenda.** Ela tem chuvas, colheita ou aplicações registradas. Desative ou use
*Mesclar duplicados* — os registros vão para a fazenda que fica (num dia com chuva nas duas, vale a leitura
da que fica).

**Como é calculado o estoque mínimo?** Se não houver mínimo digitado no cadastro, vale **5% do total que
chegou**. O percentual e os prazos dos avisos mudam em *🔔 Avisos → ⚙️ Regras dos avisos e do estoque mínimo*.
