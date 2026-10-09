# Changelog

Todas as mudanças importantes do Sistema Kitagawa ficam registradas aqui.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões usam
o padrão `ANO.MÊS.REVISÃO`.

## [Não lançado]

### Corrigido
- A planilha de controle do almoxarifado enviada em **Importar planilha** (a lista simples) lia só a primeira aba
  (saídas) e mostrava todas as linhas com erro. Agora o sistema percebe que é a planilha de várias abas e abre
  a importação certa ali mesmo. A coluna PRODUTO também passa a valer como nome da peça na lista simples.
- Importação de planilha: célula de quantidade (ou mínimo/custo) vazia numa peça já cadastrada **zerava** o saldo
  (com ajuste de inventário) e o mínimo dela.
- **F5 voltava para a tela de login** com "manter conectado" marcado (principalmente com o banco na nuvem,
  que deixa a página mais lenta): o código do cookie era trocado no banco antes de o navegador receber o
  novo, e o antigo era apagado na hora. Agora o código anterior ainda vale por 10 minutos depois da troca,
  o cookie é regravado até o navegador confirmar, e códigos que nunca chegaram ao navegador são limpos.
  Sair do sistema e "desconectar os outros aparelhos" encerram também esses códigos anteriores.
- **Estorno feito por duas pessoas ao mesmo tempo** devolvia a peça duas vezes; agora o segundo é recusado.
- **Recebimento do mesmo pedido por duas pessoas ao mesmo tempo** podia dar entrada em dobro no estoque; e
  receber/cancelar/enviar ao mesmo tempo podia receber num pedido já cancelado. Agora a segunda ação é
  recusada com aviso para abrir de novo e conferir.
- **Usuário desativado ou excluído** continuava usando o sistema aberto por até 8 horas, e mudança de perfil
  só valia depois de entrar de novo. Agora a sessão confere o usuário a cada 30 segundos.
- Tentativas de senha errada feitas ao mesmo tempo (outra aba/aparelho) não se perdem mais na contagem do bloqueio.
- **O.S.:** duas pessoas abrindo a tela no mesmo segundo geravam o mesmo número, e a segunda não conseguia
  gravar; agora ganha outro número. "Últimas O.S." (PDF), Indicadores e Pneus ordenavam a data como texto
  (31/01 aparecia depois de 01/02).
- Renomear máquina, pessoa ou fazenda para um nome que já existe mostrava erro técnico; agora avisa.
  Fazendas/setores cadastrados em *Máquinas e Pessoas* ficam em maiúsculas, como nas saídas.
- Importação da planilha: datas gravadas como número do Excel ou com hora ("05/10/2026 08:30") eram ignoradas.
- Importação da planilha (conferida com *Estoque Kitagawa 2026.xlsx*):
  - Aba com **mais de uma seção** (ex.: *ALMOXARIFADO SFS* com "ROLAMENTOS" e depois "PEÇAS VARIADAS"): o
    cabeçalho do meio virava uma peça com erro e as peças sem código da segunda seção (bomba hidráulica,
    contator, diafragma...) se perdiam. Agora cada seção é lida com o próprio cabeçalho.
  - **Rolamentos** perdiam a marca e o nome (ficavam só com o código, na categoria "Outros"), e o mesmo
    rolamento de duas marcas era contado uma vez só. Agora: "ROLAMENTO 6204-2RS", marca TIMKEM, categoria
    Rolamentos, uma peça por marca; marca e código digitados trocados são desvirados.
  - Código e marca na mesma célula ("R10020 DELA ROSA") são separados; só a marca na coluna de código
    ("AGCO", "TUROTEST") vira a marca; aspas soltas no código ("CZ'120") são removidas.
  - Na aba de lubrificantes, nomes como "15 W 40", "SPIRAX" ou "433" viram "OLEO 15W40", "OLEO SPIRAX",
    "OLEO 433" (o código gerado continua o mesmo, para não duplicar quem já importou).
  - Com "cadastrar os produtos das saídas" ligado, produto que batia com mais de uma peça (ex.: "OLEO 85W140",
    três óleos no estoque) virava peça nova; agora fica pendente para você escolher qual é.
  - Aba de retirada sem nenhuma data (ex.: *LUBRIFICANTE SÃO FRANCISCO*, que só lista os óleos já contados no
    estoque) aparece desmarcada com o aviso "controle ainda não preenchido".
- Mensagem de lançamento mostra o saldo realmente gravado; baixa de O.S., edição/exclusão de peça e
  fornecedores desfazem a operação inteira se der erro no meio.

### Alterado
- **Código da peça não é mais obrigatório** (cadastro e importação de planilha): sem código, o sistema cria um
  automático (SC-00001, SC-00002...). Na planilha, linha sem código com o mesmo nome de uma peça já cadastrada
  atualiza essa peça. Só o nome continua obrigatório.
- Importação de planilha: quantidade, mínimo, máximo e custo **em branco** não são erro: ficam 0 na peça nova e
  não mudam na peça que já existe.
- Importação da planilha: a chave *Cadastrar também os produtos das saídas que não estão nas abas de estoque*
  vem ligada, para todo o histórico de saídas entrar (os produtos novos ficam com saldo zero).
- Código reorganizado em módulos menores (nenhum passa de 1000 linhas): `database.py` agora reúne
  `banco_conexao`, `banco_estrutura`, `banco_estoque`, `banco_configuracoes`, `banco_usuarios` e
  `banco_pedidos`; as telas de `estoque.py` foram para `telas_comum`, `telas_consulta`, `telas_compras` e
  `telas_cadastro`. Nada muda para quem usa o sistema.

## [2026.10.7] — 2026-10-05

### Adicionado
- **Almoxarifados (estoque por cidade):** cadastre os locais em *Configurações → Regras do estoque*. Cada peça tem
  saldo e estoque mínimo em cada almoxarifado; o primeiro cadastrado recebe o estoque que já existia.
  - Seletor **📍** no topo: escolha uma cidade para ver e lançar só nela, ou **Todos** para ver tudo somado (a
    Consulta mostra a coluna *Por almoxarifado* e a ficha da peça o saldo/mínimo de cada local).
  - Início, Consulta, Reposição, Histórico, Relatórios e o aviso de "em falta" seguem a cidade escolhida.
  - **🔁 Transferência** entre almoxarifados (o total não muda; não é estornada, faz-se a de volta).
  - Estorno volta no mesmo almoxarifado do lançamento; saída sem saldo naquele local é bloqueada.
- **Importação da planilha do almoxarifado** (*Cadastrar Peça → 📒 Planilha do almoxarifado*): reconhece as abas
  de estoque (SFS/Barretos, lubrificantes, filtros) e de saídas pelo cabeçalho; entende quantidades como
  "2 [40L]", "[18KG] 1", "1 PACOTE DE 100 PEÇAS", "500 ML"; limpa códigos (traços, CNPJ, lote) e marcas
  ("JHONN DEERE" → "JOHN DEERE"); junta a mesma peça de abas diferentes com o saldo de cada cidade; liga cada
  saída à peça pelo código ou nome (com escolha manual para os casos duvidosos) e refaz o histórico com as
  datas da planilha, terminando no saldo das abas de estoque. Frotas, pessoas, fazendas e fornecedores
  entram nas listas do sistema. Tudo é gravado de uma vez (ou nada).
- **Fazenda / setor de destino e lote** nas saídas (tela de saída, histórico, busca e Excel); lista de
  *Fazendas e Setores* em *Máquinas e Pessoas*; relatório de **retiradas por fazenda/setor**.
- Ficha da peça: **onde foi usada** (por máquina, fazenda/setor e pessoa) e **quando chegou** (entradas com
  fornecedor, NF, quem recebeu e quem lançou).
- Recebimento de pedido, recebimento por planilha, lista de compras e O.S. perguntam **em qual almoxarifado**
  quando o topo está em "Todos" (com uma cidade escolhida, lançam nela).

### Corrigido (revisão antes de usar)
- Importação: peça digitada duas vezes na mesma aba (linhas vizinhas iguais, ex.: RE195491 6 + 6) era somada
  em dobro; agora conta uma vez, e a prévia lista **todas** as peças repetidas para você decidir uma a uma.
- Importação: categoria pela palavra que vem primeiro ("MANGUEIRA ... ÓLEO" é mangueira, não lubrificante;
  "BOMBA HIDRÁULICA" é hidráulica, não motor) e aviso de "quantidade em embalagens" só para óleo/graxa.
- Com uma cidade escolhida, a ficha da peça mostrava o saldo total; agora mostra o daquela cidade. O histórico
  mostra o saldo no almoxarifado ao lado do total, e o PDF diz de qual almoxarifado é.
- Ajuste de inventário pode contar peça que ainda não existe na cidade escolhida.
- Em "Todos", o estoque mínimo da peça (soma das cidades) fica travado na edição; muda-se o de cada cidade.

## [2026.10.6] — 2026-10-04

### Adicionado
- **Quantidade com vírgula para produtos a granel:** peças em **L, kg ou m** aceitam valores como 2,5 L de óleo
  ou 0,5 kg de graxa em entradas, saídas, inventário, O.S., pedidos, importação e planilha de recebimento.
  Peças contadas (un, pç, jg, kit, cx) continuam só com números inteiros, e o sistema avisa se vier vírgula.
- **Embalagem de compra:** no cadastro da peça, informe como o fornecedor vende (ex.: *caixa com 100 pç*,
  *balde de 20 L*). A lista de compras, o pedido de compra (tela, WhatsApp e PDF) e a planilha de recebimento
  passam a sair em embalagens fechadas ("3 cx c/ 100 pç", com o preço da caixa), e o estoque continua na unidade.
- **Entrada em embalagens:** na Entrada, peças com embalagem permitem digitar "chegaram 2 caixas a R$ 500" e o
  sistema converte para 200 pç a R$ 5,00.
- **Unidade e embalagem automáticas pelo nome:** no cadastro (opção *Automático*) e na importação de planilha,
  "Óleo 15W40 balde 20 L" vira unidade L com embalagem balde de 20; "Parafuso M8" vira pç.

### Corrigido
- Peça com saldo fracionado (ex.: 0,5 L) aparecia como **🔴 Em falta**.
- Estorno de lançamento fracionado: 0,5 L dizia "nada a estornar" e 2,5 L estornava só 2.
- No Histórico, selecionar um lançamento com quantidade fracionada travava a tela.
- Pedido com 0,5 L faltando não mostrava mais a área de recebimento.
- Saldos e quantidades com vírgula eram truncados nas telas, no PDF e nas mensagens (2,5 L aparecia como 2).

### Alterado
- Totais de "unidades" que somavam litros com peças (Histórico, Consulta, PDF) foram trocados por contagem
  de lançamentos/peças, que fazem sentido com unidades diferentes.

## [2026.10.5] — 2026-10-03

### Adicionado
- **Atalho para cadastrar código desconhecido:** ao ler pela câmera (ou buscar na Consulta) um código que não
  existe, aparece o botão **➕ Cadastrar esta peça**, que abre o cadastro com o código já preenchido. Vindo da
  tela de Entrada e Saída, depois de cadastrar o sistema volta para o lançamento com a peça selecionada.

### Corrigido
- **Dados de exemplo voltavam sozinhos:** se todas as máquinas, pessoas ou peças fossem apagadas, os exemplos
  eram recriados quando o servidor reiniciava. Agora os exemplos entram uma única vez, só num banco totalmente
  vazio; apagar depois não traz nada de volta (nem o "voltar ao padrão" das Configurações).
- O aviso de código não cadastrado sumia ao clicar em qualquer coisa; agora fica até escolher uma peça.

## [2026.10.4] — 2026-10-03

### Adicionado
- **Pedidos de Compra** (Gestão → Pedidos de Compra):
  - criação manual (já sugere as peças do fornecedor que estão no mínimo) ou pela **Reposição**, com o botão
    *Gerar pedidos de compra* (um pedido por fornecedor);
  - numeração sequencial (PC-0001…), situação *Aberto → Enviado → Recebido em parte → Recebido* (ou *Cancelado*)
    e histórico de tudo o que aconteceu no pedido;
  - envio ao fornecedor com texto pronto, botão de WhatsApp e **PDF do pedido** (dados do fornecedor, itens,
    total e assinaturas), registrando a previsão de entrega;
  - **recebimento em partes** pela tela ou pela planilha do pedido: dá entrada no estoque com a NF e atualiza
    o pedido na mesma operação; não deixa receber mais do que falta;
  - aviso de **pedidos atrasados** e não enviados na tela inicial;
  - **pontualidade dos fornecedores** (prazo real e % de entregas no prazo) e **histórico de preços** por peça.
- A lista de compras **desconta o que já foi pedido** e ainda não chegou (coluna *Já pedido*), para não comprar em dobro.
- Ficha da peça mostra quanto está em pedido e o histórico de preços pagos.
- **Testes de navegador** no repositório (`tests/navegador`) e **testes automáticos no GitHub Actions** a cada envio.
- `.streamlit/config.toml` com proteção XSRF, limite de upload e menu do Streamlit escondido.
- README com o passo a passo para acesso pela internet com **HTTPS** (Cloudflare Tunnel, certificado ou proxy).

### Alterado
- Cookie de "manter conectado" reforçado: `SameSite=Strict`, `Secure` automático em HTTPS, **código trocado a
  cada entrada automática** e **válido só no mesmo tipo de navegador/aparelho** (cookie copiado é recusado).

### Corrigido
- **Lançamentos simultâneos:** duas pessoas lançando a mesma peça ao mesmo tempo podiam perder uma das
  baixas. Agora a gravação só acontece se o saldo não mudou desde a leitura; senão relê e tenta de novo
  (testado com 8 lançamentos em paralelo).

### Removido
- Pastas `api/` e `pwa/` (aplicativo antigo que gravava em CSV e não funcionava mais com o banco atual).

## [2026.10.3] — 2026-10-03

### Adicionado
- **Relatório de estoque em PDF** (Relatórios → 📄 Relatório em PDF), com cabeçalho com logo, empresa,
  data de emissão, quem gerou e numeração "Página X de Y". Escolha as seções:
  - **Resumo geral:** cartões (peças, unidades, valor, em falta, abaixo do mínimo, em dia) e gráficos de
    valor por categoria e das peças com mais dinheiro parado;
  - **Posição do estoque:** agrupada por categoria ou por localização, com subtotais, total geral e
    situação colorida (em falta / repor / OK);
  - **O que comprar:** lista de reposição por fornecedor com quantidade sugerida e total estimado;
  - **Movimentações do período** (30/90/180/365 dias): entradas, saídas, ajustes, peças mais consumidas
    e gasto por máquina;
  - **Curva ABC do consumo;**
  - **Folha de inventário** ordenada por prateleira, com caixas para anotar a contagem, campos de
    assinatura e opção de contagem às cegas (sem mostrar o saldo do sistema).
  - Filtros: todas as peças, só em falta/abaixo do mínimo, só com saldo e por categoria.
- Botão **📄 PDF desta lista** na tela Consultar (gera o PDF exatamente com a busca/filtros aplicados).

## [2026.10.2] — 2026-10-03

### Adicionado
- **Manter conectado:** ao atualizar a página (F5) a pessoa continua logada, por 30 dias por padrão
  (ajustável em Configurações → Segurança). O navegador guarda só um código aleatório; o banco guarda o hash dele.
  Sair, trocar a senha, ter a senha redefinida ou ser desativado desconecta os aparelhos.
- **Minha conta → Aparelhos conectados:** lista de onde a conta está aberta e botão para desconectar os outros.
- **Planilha de recebimento:** baixe um modelo com as peças pedidas (ou as que estão para repor, ou todas),
  preencha a quantidade que chegou, o custo e a nota fiscal, envie o arquivo e dê entrada em tudo de uma vez.
  Disponível em *Entrada e Saída* e em *Reposição*. Linhas em branco são ignoradas e as com erro são apontadas
  antes de lançar; o lote entra inteiro ou não entra.
- **Configurações → Segurança:** dias do "manter conectado", tempo de inatividade, tentativas e tempo de bloqueio.

### Alterado
- **Menu do topo redesenhado:** barra compacta (logo, alertas clicáveis que abrem a Reposição, modo escuro,
  usuário), seções em pílulas e telas como abas sublinhadas, todas com ícone.
- No celular a barra fica em duas linhas e as seções/abas rolam para o lado.
- Botão "Deploy" e o menu ⋮ do Streamlit escondidos.

### Corrigido
- Abas "Entrada e Saída" e "Consultar" se sobrepunham em telas mais estreitas.
- Aba ativa ficava desalinhada das outras.
- Abrir o endereço `/inicio` mostrava "Page not found".
- Aviso de Caps Lock ficava por cima da dica "Press Enter to submit form".
- Cache da conexão e das configurações não diferenciava o banco em uso (parâmetros com `_` são ignorados
  pelo cache do Streamlit).

## [2026.10.1] — 2026-10-03

### Adicionado
- **Tela de login** com logo animado, aviso de **Caps Lock ativado** nos campos de senha e dica de primeiro acesso.
- **Usuários:** criar, editar, desativar, excluir, definir nova senha e desbloquear; registro de acessos
  (logins, recusas, bloqueios, alterações de usuários).
- **Perfis de acesso:** 👑 Administrador, 📦 Almoxarifado, 🔧 Mecânico (só saídas, O.S. e pneus) e
  👁️ Somente consulta. Menus e botões aparecem conforme o perfil.
- **Segurança:** senhas com hash PBKDF2 (nunca guardadas em texto), troca obrigatória da senha provisória,
  bloqueio após tentativas erradas, saída automática por inatividade e proteção do último administrador.
- **Minha conta:** cada pessoa troca a própria senha.
- **Configurações:** tema **claro / escuro / automático**, cor de destaque, botões grandes (tablet/luva),
  nome da empresa, regras da reposição (dias de consumo, margem, prazo padrão), mínimo padrão,
  aviso de variação de custo, exigência de responsável na saída, backup e informações do sistema.
- Chave **🌙 Modo escuro** no cabeçalho para trocar o tema com um toque.
- O histórico mostra **quem lançou** cada movimentação (usuário logado).

### Alterado
- **Menu horizontal no topo** (sem menu lateral), com seções Estoque, Gestão, Oficina e Sistema;
  alertas de estoque e o usuário logado ficam no cabeçalho.
- Gráficos acompanham o tema claro/escuro.
- O campo "quem retirou/recebeu" já vem marcado com a pessoa logada, quando ela está na lista.

### Corrigido
- PDF da oficina quebrava com emojis no status da O.S. (ex.: "🔧 Em Manutenção"); o texto agora é
  limpo antes de ir para o PDF, mantendo os acentos. Fonte "Arial" (descontinuada no fpdf2) trocada por "helvetica".
- Servidor já aberto não criava as tabelas novas após atualização (cache da preparação do banco ignorava
  a versão da estrutura); agora a estrutura tem número de versão e a migração roda de novo quando muda.

## [2026.10.0] — 2026-10-03

O sistema passa a ser centrado no **estoque de peças**, com as telas da oficina integradas a ele.

### Adicionado
- **Menu lateral** com três grupos: 📦 Estoque, 📑 Gestão e 🔧 Oficina.
- **Início:** números do dia (peças, valor em estoque, em falta, abaixo do mínimo, lançamentos),
  botões grandes de ação rápida, lista "Precisa de atenção", últimos lançamentos e guia de primeiros passos.
- **Entrada e Saída** em 3 passos:
  - entrada com fornecedor, nota fiscal e recálculo do **custo médio ponderado**;
  - saída com responsável obrigatório, máquina de destino e **bloqueio de saldo negativo**;
  - **ajuste de inventário** a partir da contagem física, com motivo.
- **Consultar Estoque:** busca sem acento por nome, código, marca, prateleira, fornecedor ou máquina;
  filtros por categoria, máquina e situação; leitura de código de barras pela câmera; exportação para Excel.
- **Ficha da peça:** saldo, mínimo/máximo, custo, localização, máquinas que usam a peça, gráfico da
  evolução do saldo, últimos lançamentos, edição e arquivamento.
- **Reposição / Compras:** lista sugerida com três motivos (em falta, abaixo do mínimo, acaba antes do
  prazo de entrega do fornecedor), quantidades editáveis, pedido por fornecedor com texto pronto,
  botão de WhatsApp, planilha do pedido e **entrada do pedido recebido de uma só vez**.
- **Histórico de movimentações** com filtros por período, tipo e texto, totais de entradas/saídas,
  exportação e **estorno** de lançamentos (cria o lançamento inverso, sem apagar nada).
- **Cadastro de peças** com categoria, unidade, localização, estoque mínimo/máximo, custo, fornecedor,
  máquinas compatíveis e observações; **importação de planilha** Excel/CSV com prévia e validação;
  lista de peças arquivadas com opção de restaurar.
- **Fornecedores:** cadastro com contato, telefone, e-mail, CNPJ e prazo de entrega.
- **Relatórios:** valor por categoria, consumo semanal, gasto por máquina, peças mais retiradas,
  retiradas por responsável, **curva ABC**, **itens parados** e giro anual estimado; exportação completa.
- **Banco de dados:** tabelas `movimentacoes_estoque` (kardex), `fornecedores` e `compatibilidade_pecas`.
- **Modo local (SQLite)** quando o Turso não está configurado: o sistema funciona sem internet.
- **Catálogo de demonstração** (32 peças, 6 fornecedores, 120 dias de histórico) criado só em banco vazio.
- **51 testes automatizados** (banco, regras de negócio e telas) e `README.md`.

### Alterado
- A **Ordem de Serviço** registra no histórico do estoque a baixa de cada peça aplicada, com O.S.,
  máquina e mecânico.
- As telas da oficina foram movidas para `oficina.py`; o estoque fica em `estoque.py`, as regras em
  `estoque_logica.py` e o banco em `database.py`.
- A antiga aba "Estoque de Peças" foi substituída pelas telas novas.
- A exportação Excel da oficina inclui as abas de movimentações e fornecedores.
- **Excluir peça** passou a ser **arquivar**; a exclusão definitiva só é permitida para peças sem histórico.
- Renomear ou excluir uma máquina atualiza também as compatibilidades das peças.

### Corrigido
- O arquivo `gitignore` não tinha o ponto inicial e era ignorado pelo git; agora é `.gitignore`, e o
  `secrets.toml` com o token do Turso deixa de correr o risco de ser enviado ao GitHub.
- Bancos existentes são migrados automaticamente (só acrescenta colunas, sem perder dados).

## [2026.9.0] — 2026-09-04
### Removido
- Arquivos CSV antigos (`estoque_pecas.csv`, `lista_maquinas.csv`, `lista_mecanicos.csv`), substituídos
  pelo banco de dados.

## [2026.7.0] — 2026-07-17
### Adicionado
- Painel de indicadores de manutenção com gráficos Plotly.
- Alertas de estoque baixo e em falta na O.S. e na barra lateral.
- Histórico de horímetro para cálculo de horas rodadas dos pneus.

### Alterado
- Armazenamento migrado de CSV para o banco **Turso (SQL)**.
- Código separado em `database.py` e `utils.py`.
- Horários fixados no fuso de Brasília.

### Corrigido
- Ordem do `st.set_page_config`, exportação do PDF com fpdf2 e função de validação do banco ausente.
