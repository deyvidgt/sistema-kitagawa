# 🌾 Lavoura — Chuvas, Colheita, Aplicações Aéreas, Granel e Foliar

> **📌 Em resumo:** registra as **chuvas** de cada fazenda (mm por dia, resumo por mês), a **colheita** (toneladas, ATR e AR por fazenda e frente), as **aplicações aéreas** de drone e avião e as **chegadas a granel** de adubo, calcário e gesso descarregados direto na área e o **prazo do foliar** de cada fazenda. Também importa o histórico dessas abas da planilha.
>
> **Quem usa:** responsável pelos insumos, encarregados e gestores. **Onde fica:** menu **🌾 Lavoura** (seção Operacional, ao lado de 🌱 Insumos Agrícolas).

<!-- print -->

Chuvas, colheita, aplicações aéreas, chegadas a granel e prazo do foliar das fazendas.

> A Lavoura usa o **mesmo banco e as mesmas fazendas** do 🌱 Insumos Agrícolas. Quem tem acesso ao Insumos
> (perfil 🌱 Insumos, gestor ou administrador) também lança na Lavoura; só administrador importa o histórico.

---

### As seções

Cinco seções no topo da tela. Em quase todas: filtro de **período** (padrão: ano atual) e **fazendas**, lista dos
registros e exportação para Excel, PDF e Word.

**Corrigir ou excluir:** clique na linha da lista e use **✏️ Editar** (abre os campos do registro para corrigir)
ou **🗑️ Excluir** (marque *Confirmar exclusão* antes). Tudo fica na auditoria do Insumos.

**Fazendas:** **➕ Nova fazenda** (ao lado do título e também em *Lançar chuva do dia*) cadastra sem sair da
Lavoura. Para **renomear, desativar ou juntar** fazendas duplicadas, use **🗂️ Gerenciar fazendas** (abre
🌱 Insumos Agrícolas → 🗂️ Cadastros).

**🌧️ Chuvas** — como na planilha: escolha o **dia** e preencha os milímetros de cada fazenda na grade (deixe em
branco quem não teve leitura) e clique em **💾 Salvar chuvas do dia**. Se o dia já tinha leitura, o valor é
**corrigido** (não duplica). Embaixo, para o período e as fazendas escolhidos:

- **Cartões**: mm no período, média mensal, mês mais chuvoso e leituras registradas.
- **Gráfico por mês**: barras com os mm do mês (mais escuras quanto mais choveu) e linha com a média por leitura
  com chuva.
- **📋 Histórico mensal completo**: total do mês, média por leitura, *leituras c/ chuva* (ex.: "6 de 9") e total
  de leituras, do mês mais recente para o mais antigo.
- Milímetros **por fazenda e mês** e a lista *Leituras por dia* (onde se edita ou exclui uma leitura).

Uma **leitura** é uma fazenda num dia. Com várias fazendas, os mm do mês e do período são a **média das
fazendas** (somar faria parecer que choveu mais); filtrando uma só fazenda, é o total dela.
Os valores têm uma casa decimal e são os mesmos nos cartões, na tabela e no gráfico; a **média mensal**
é o total do período dividido pelo número de meses com leitura.

**🚜 Colheita** — data, fazenda, frente, **toneladas**, **ATR** e **AR**. Se o resultado da usina ainda não saiu,
deixe ATR/AR em 0. O resumo por fazenda e por frente soma as toneladas e calcula o **ATR/AR médio ponderado
pelas toneladas** (os dias sem ATR ficam fora da média).

Embaixo do lançamento, para o período e as fazendas escolhidos:

- **Cartões**: toneladas colhidas (e dias de colheita), ATR médio, AR médio e o mês com mais colheita.
- **Gráfico por mês**: barras com as toneladas do mês (mais escuras quanto mais se colheu) e linha com o ATR médio
  (escala da direita, a partir do zero).
- **📋 Histórico mensal completo**: toneladas, ATR e AR médios, dias de colheita e lançamentos, do mês mais recente
  para o mais antigo. Mês sem resultado da usina mostra "—".
- Resumo **por fazenda** e **por frente** e a lista *Lançamentos* (onde se edita ou exclui).

**🛩️ Aplicações aéreas** — data, fazenda, **drone ou avião**, finalidade (maturador, pré-seca...), área,
produtos e doses, prestador/piloto. Embaixo: **cartões** (aplicações e dias, área aplicada, quantas de drone e
de avião, finalidade mais comum — num empate aparecem as duas), **gráfico** da área por mês separada em drone e
avião, **📋 Histórico mensal completo** (aplicações, área, drone, avião e fazendas), o resumo **por finalidade e
meio** e a lista *Lançamentos*.

**🚛 Chegadas a granel** — adubo, calcário, gesso etc. entregues **direto na área da fazenda**: produto
(ou cadastre um novo em KG ou T), quantidade, fazenda, talhão, responsável pelo recebimento, NF e fornecedor.
A chegada **conta no consumo da fazenda** (📈 Relatórios), mas **não mexe no saldo dos depósitos** nem gera
aviso de "acabou". Para corrigir, use ✏️ Editar / 🗑️ Excluir na lista. Embaixo: **cartões** (chegadas e dias,
quantidade recebida, produtos e fazendas atendidas), **gráfico** da quantidade por mês separada por produto,
**📋 Histórico mensal completo** e *Quanto chegou em cada fazenda*. Quantidades em **unidades diferentes** (kg e
t) **não são somadas**: aparecem lado a lado, e o gráfico tem a opção *Unidade do gráfico*.

> Produto que chegou num **depósito** (ex.: Barracão) não é granel: lance como **Entrada** em *🔄 Movimentar*.

**🍃 Foliar** — quando cada fazenda precisa da próxima aplicação de adubo foliar (era a planilha *FOLIAR
PRONTA*). Não tem lançamento próprio: conta como aplicação de foliar

- a **aplicação aérea** (drone ou avião) com finalidade **Fertilizante foliar**; e
- a **saída para a fazenda** (*🔄 Movimentar*) de produto da classe **Fertilizante / Foliar** — a aplicação com
  bomba. Chegada a granel não conta.

<!-- print: Lavoura_Foliar | 🍃 Foliar -->

A próxima vence **60 dias** depois da última e, faltando até **15 dias**, a fazenda fica como *vence em breve*
(o administrador muda os dois em **⚙️ Prazos**). Os **cartões** contam as fazendas **🔴 Vencidas**,
**🟡 Vence em breve**, **🟢 Em dia** e **⚪ Sem registro** (nenhuma aplicação de foliar); a tabela mostra a última
aplicação (meio e produtos), a próxima e os **dias restantes** — negativo é atraso — com a mais urgente no topo.
Use **Mostrar** para ver só uma situação. Embaixo, a lista das **aplicações de foliar** do período e das fazendas
escolhidas, e a exportação (Excel, PDF e Word) com o prazo e a lista.

> A fazenda aparece como *Sem registro* se o produto foliar não está com a classe **Fertilizante / Foliar** no
> cadastro (*🌱 Insumos Agrícolas → 📦 Estoque*, ficha do produto) ou se a aplicação aérea foi lançada com outra
> finalidade.

### Importar o histórico da planilha

```
🌾 Lavoura → 📥 Importar histórico   (só administrador)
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

### Dúvidas comuns

**A chegada de calcário não aparece no estoque.** Está certo: a chegada a granel vai direto para a área da
fazenda e só entra no consumo (📈 Relatórios e 🌾 Lavoura → Chegadas a granel).

**Não consigo excluir uma fazenda.** Ela tem chuvas, colheita ou aplicações registradas. Desative ou use
*🌱 Insumos Agrícolas → 🗂️ Cadastros → Mesclar duplicados* — os registros vão para a fazenda que fica (num dia com chuva nas duas, vale a leitura
da que fica).
