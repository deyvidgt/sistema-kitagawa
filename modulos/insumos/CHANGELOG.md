# Histórico de versões — Sistema Kitagawa · Controle de Insumos

A versão aparece no menu lateral e na tela de login. Formato: **MAIOR.MENOR.CORREÇÃO**.

## 1.13.1 — 08/10/2026
- **Recuperação automática durante atualizações:** quando o Streamlit Cloud instala uma versão nova com o
  sistema aberto, às vezes aparecia um erro técnico (`KeyError: 'db'`, `'auth'`, `'popup_avisos'`...) e era
  preciso fazer *Reboot*. Agora o sistema mostra “Recarregando em instantes...” e volta sozinho. Se não
  conseguir depois de 3 tentativas, mostra uma mensagem explicando o que fazer e um botão **Tentar de novo**.
- Testes automáticos: nova etapa que simula esse erro de atualização.

## 1.13.0 — 08/10/2026
- **Cópias automáticas (proteção contra perder tudo):** antes de **Substituir tudo** pela planilha ou de
  **restaurar um backup**, o sistema guarda sozinho uma cópia completa dos cadastros, lançamentos e usuários.
  A cópia fica no próprio banco, então vale também no Supabase (antes isso só existia no banco local do
  computador). Em 💾 Importar / Backup › **🕒 Cópias automáticas** dá para baixar uma cópia ou **voltar** para
  ela; voltar também guarda antes o que existe, então dá para desfazer. Ficam as 10 mais recentes.
- **Validade na transferência:** ao transferir um produto, a validade e o lote do mais antigo na origem vão
  junto (dá para trocar). O produto passa a aparecer em ⏰ Validades e nos avisos também no local de destino.
  Se a quantidade for maior que o lote mais antigo, a tela avisa para lançar em duas transferências.
- **Relatórios:** a pizza “Nº de saídas por classe” não conta mais as devoluções.

## 1.12.0 — 08/10/2026
- **Corrigir fornecedor e preço:** a janela ✏️ Editar de uma entrada agora mostra **Fornecedor** e **Valor
  unitário (R$)**. Não é mais preciso excluir e lançar de novo para corrigir um preço. A quantidade 0 continua
  aceita (por exemplo, quando ainda não chegou a nota).

Revisão de todas as janelas. Correções:
- **Validades:** um lote antigo vencido continuava aparecendo como “vencido com saldo” enquanto houvesse
  qualquer saldo do produto no local, mesmo depois de usado e substituído por um lote novo. Isso dava alarme
  falso no Painel, nos Avisos e na janela de avisos ao entrar. Agora o sistema estima quanto resta de cada lote
  (sai primeiro o que chegou antes). A tela mostra **Resta deste lote** e **Total no local**.
- **Relatórios e Painel:** produtos em DOSE, BOMBONA, BAG e outras unidades sumiam das tabelas por fazenda,
  classe, mês e funcionário, e do gráfico mensal. Agora cada unidade tem a sua coluna e a sua opção no gráfico.
- **Usuários:** editar um usuário com uma senha que não confere salvava o nome e o perfil mesmo assim, e depois
  mostrava o erro. Agora nada é salvo. Também não aceita mais nome vazio.
- Testes automáticos: agora abrem também cada janela (editar e excluir lançamento, produto, fazenda, usuário,
  avisos) e conferem usuários, bloqueio por senha errada e validades. Saída mais limpa.

## 1.11.0 — 08/10/2026
- **Testes automáticos:** `testar (antes de publicar).bat` simula o uso do sistema (cadastrar, editar,
  excluir, movimentar, mesclar, renomear, importar, backup) e abre todas as telas clicando nos botões. Roda no
  SQLite e num PostgreSQL de teste igual ao Supabase, em bancos temporários: os dados reais nunca são tocados.
  Termina com **TUDO CERTO** ou com a lista do que falhou.
- **Nomes antigos recuperados:** produtos, fazendas e funcionários renomeados antes da 1.10.1 ganham o nome
  antigo como apelido automaticamente (o sistema recupera pela auditoria). Se o cadastro foi mesclado depois, o
  apelido vai para o que ficou.
- **Restaurar backup:** antes de confirmar, a tela mostra quantos produtos, movimentações e usuários o backup
  tem e avisa quais usuários atuais não estão nele (e perderiam o acesso), inclusive se for você.
- Modo demonstração: a janela de abertura mostra o login certo (admin / demo ou operador / demo).

## 1.10.1 — 08/10/2026
Nova revisão em busca de erros, com simulações de cadastrar, editar, excluir, movimentar e mesclar (no SQLite e
no PostgreSQL). Correções:
- **Renomear produto, fazenda ou funcionário:** o nome antigo se perdia. Na próxima importação da planilha
  (que ainda usa o nome antigo) o sistema cadastrava de novo e **duplicava as saídas históricas**. Agora o nome
  antigo vira apelido do cadastro, como já acontece na mesclagem.
- **Importação ("Atualizar sem apagar nada"):** ao ligar um nome desconhecido da planilha a um produto que já
  tem aquelas saídas, elas eram lançadas de novo. Agora as saídas que já existem são puladas.
- **Produtos:** dava para cadastrar um produto novo com o nome antigo de um produto mesclado, e a importação
  passava a mandar os lançamentos para o produto errado. Agora o sistema avisa qual é o cadastro certo (igual
  às fazendas e funcionários).
- **Mesclar duplicados:** se o cadastro já tinha sido mesclado em outra aba ou por outra pessoa, aparecia um
  erro (TypeError). Agora ele é ignorado, ou aparece um aviso para atualizar a página.
- **Histórico:** a coluna Origem aparecia vazia nos lançamentos do modo demonstração.

## 1.10.0 — 07/10/2026
- **Modo demonstração:** `testar (modo demonstracao).bat` abre o sistema com dados de exemplo (produtos,
  fazendas, funcionários, compras, saídas, transferências, um produto vencido e outros acabando), para
  mostrar ou testar sem mexer nos dados reais. Login **admin** / **demo** ou **operador** / **demo**.
  - Usa um banco temporário recriado a cada abertura; o Supabase e o banco local nunca são usados.
  - O login fica separado: entrar ou sair na demonstração não afeta o programa normal no mesmo navegador.
- **Validades:** as colunas Anotação, Lote e Classe vazias aparecem em branco, e não como "None".

## 1.9.0 — 06/10/2026
- **Apelidos para fazendas e funcionários:** ao mesclar (ex.: "VASCOCELOS" em "VASCONCELOS"), o nome antigo
  passa a ser reconhecido. Na próxima importação da planilha ele não é cadastrado de novo e as saídas vão para
  o cadastro certo, como já acontecia com os produtos.
  - As mesclagens de fazendas e funcionários feitas antes desta versão também viram apelidos
    automaticamente (o sistema recupera os nomes pela auditoria).
  - A importação não duplica uma saída que já existe só porque a planilha usa o nome antigo da fazenda.
  - Cadastrar uma fazenda ou funcionário com um nome antigo avisa qual é o cadastro certo.
  - Os apelidos entram no backup.

## 1.8.2 — 06/10/2026
Revisão geral do sistema em busca de erros. Correções:
- **Importação ("Atualizar sem apagar nada"):** quando dois nomes da planilha eram ligados ao mesmo produto
  (ex.: "XEQUE MATE" e "XEQUE MATTE") no mesmo local, o saldo era ajustado errado e podia até zerar. Agora os
  dois nomes são somados antes de comparar com o sistema.
- **Saída para fazenda:** o mesmo produto em duas linhas não somava as quantidades na hora de conferir o
  saldo, e podia deixar o estoque negativo sem avisar. Agora avisa.
- **Contagem do local inteiro:** apagar o número de um produto lançava uma perda de todo o estoque dele. Agora
  célula vazia significa "não contei" e não gera ajuste.
- **Permissões:** se um administrador vira operador (ou muda o nome), isso vale na hora, sem precisar sair e
  entrar de novo.
- **Auditoria:** dois lançamentos gravados no mesmo instante (por exemplo, duas pessoas) podiam fazer a
  verificação de integridade acusar adulteração por engano. Agora eles entram na fila.
- **Estoque:** um local desativado que ainda tem saldo continua aparecendo na tabela.

## 1.8.1 — 06/10/2026
- **Correção:** apertar F5 (recarregar a página) no sistema publicado voltava para a tela de login. Agora você
  continua conectado, na mesma página, pelo tempo escolhido no login (30 dias com "Manter conectado", ou 12
  horas). Depois de clicar em **Sair**, o F5 não entra de novo.

## 1.8.0 — 06/10/2026
- **Mesclar duplicados mais fácil:** agora é uma lista com caixinhas. Você marca os cadastros que são a mesma
  coisa, escolhe qual nome fica e clica em **Mesclar**. Dá para juntar vários de uma vez.
  - Campo **Procurar** para achar os nomes; os itens marcados continuam marcados quando você muda a busca.
  - Clicar numa **sugestão** marca os dois itens na lista.
  - O sistema já sugere manter o cadastro com mais lançamentos (dá para trocar).
  - Botão **Limpar marcações**.

## 1.7.3 — 06/10/2026
- **Correção:** depois de salvar algo (por exemplo, uma mesclagem em *Cadastros → Mesclar duplicados*), a tela
  voltava sozinha para a primeira aba. Agora ela continua na aba em que você estava. Vale para Cadastros,
  Movimentar e Configurações.

## 1.7.2 — 06/10/2026
- **Correção:** a tela *Cadastros → Mesclar duplicados* dava erro (TypeError) quando ficava selecionado um
  cadastro que não existia mais (por exemplo, logo depois de uma mesclagem). Agora essas seleções são
  descartadas sozinhas.
- Cada opção da mesclagem mostra o número do cadastro (#id), para não confundir dois cadastros com o
  mesmo nome.

## 1.7.1 — 05/10/2026
- **Correção:** o sistema dava erro ao abrir quando não havia nenhuma saída no período de consumo
  (janela de avisos / produtos acabando).

## 1.7.0 — 05/10/2026
- **Janela de avisos importantes** ao entrar (uma vez por dia): estoque crítico ou que acabou (com sugestão de
  compra), produtos vencidos ainda em estoque, produtos que vencem em 30 dias e aplicações fora da carência ou
  com reentrada proibida. Pode ser reaberta pelo botão 🔔 no menu.
- **Logo animada na tela de login**: entra girando, flutua com um brilho verde. Quem usa "reduzir movimento"
  no aparelho vê a logo parada.
- **Importação melhorada**, agora em 3 passos (*analisar → conferir → importar*); nada é gravado antes de
  você confirmar:
  - mostra os produtos novos e os já cadastrados, as diferenças de saldo por local, as saídas novas e as
    linhas ignoradas;
  - **reconhece nomes parecidos** (ex.: "XEQUE MATTE" → "XEQUE MATE") e deixa escolher o produto certo.
    O nome fica ligado ao produto para as próximas importações;
  - **"Atualizar sem apagar nada"** ajusta os saldos para a contagem da planilha (ajuste "Contagem de
    inventário", com histórico) e adiciona só as saídas que ainda não existem, sem duplicar;
  - "Substituir tudo" continua disponível. Barra de progresso e registro na auditoria.

## 1.6.0 — 05/10/2026
- **Nova página ⚙️ Configurações**, com quatro partes:
  - **Aparência:** tema Claro / Escuro / Automático. A escolha fica salva no usuário e vale em qualquer aparelho.
  - **Minha conta:** trocar senha e desconectar os aparelhos conectados.
  - **Avisos e estoque mínimo:** os parâmetros saíram da página Avisos (só administrador altera).
  - **Sobre:** versão e histórico de mudanças.
- **Botão 🌙 Modo escuro / ☀️ Modo claro** no menu lateral, que troca o tema com um clique.
- **O login continua ativo ao recarregar a página** (F5). Opção "Manter conectado neste aparelho (30 dias)".
  Sem ela, a sessão dura 12 horas. Sair encerra a sessão. Trocar a senha desconecta os outros aparelhos.

## 1.5.0 — 05/10/2026
- **Modo claro e modo escuro** com as cores da Kitagawa. Cada pessoa escolhe no menu ⋮ (canto superior
  direito) › Settings: claro, escuro ou o tema do computador/celular.
- Tudo legível nos dois temas: textos com cor fixa passaram a seguir o tema, cores das classes nos gráficos
  revisadas (contraste mínimo de 3:1 nos dois fundos) e gráficos com número no padrão brasileiro.

## 1.4.0 — 05/10/2026
- **Relatórios em PDF e Word (.docx)** em todos os lugares que já exportavam Excel: cabeçalho com logo,
  título, data/hora e quem gerou, tabela com linhas alternadas e numeração de páginas.
- **Números no padrão brasileiro** nas tabelas (`2.700`, `1,5`), nos gráficos, no Excel, no PDF e no Word.
  Quantidades com até 3 casas decimais (kg e litros).
- **Moeda em R$** (`R$ 1.234,56`): valor unitário e valor total no histórico e nos relatórios, e total da
  entrada mostrado antes de registrar.
- Correção: travamento `DeadlockDetected` quando o sistema abria em dois lugares ao mesmo tempo
  (Streamlit Cloud + computador). A estrutura do banco agora tem número de versão e só é alterada quando muda.
- Compatível com o Streamlit 1.65: sem avisos de funções antigas (`use_container_width`, `components.html`).

## 1.3.1 — 05/10/2026
- Senha do Supabase com caracteres especiais (`@ # / ? %`) funciona sem precisar trocar.
- Quando a conexão falha, a tela explica o motivo e como resolver: região errada, Direct connection,
  senha incorreta etc. A senha nunca aparece.

## 1.3.0 — 05/10/2026
- **Banco na nuvem (Supabase/PostgreSQL)** e publicação no **Streamlit Cloud** (veja `PUBLICAR.md`).
  Sem configuração, continua usando o banco local (SQLite).
- Proteção RLS em todas as tabelas, e a auditoria é bloqueada contra alteração/exclusão também no PostgreSQL.
- Backup e restauração em arquivo `.zip`, que vale para os dois bancos.
- Script `migrar_para_supabase.py` para levar os dados locais para a nuvem.

## 1.2.0 — 05/10/2026
- Cadastro do produto: classe toxicológica, grupo químico, modo de ação, dose por hectare, carência,
  reentrada, embalagem (bombona, bag...) e as categorias "Atendimento Especial" e unidades g, ml, dose.
- Saída com dados da aplicação (cultura, talhão, área, colheita prevista, hora). Alertas de **fora da
  carência**, **reentrada em andamento** e **dose acima da recomendada**.
- Estoque **crítico** (abaixo de 50% do mínimo) e validade em **30/60/90 dias**.
- **Auditoria inalterável** com verificação de integridade.
- Ajustes de inventário com motivo: perda, avaria, vazamento, amostra grátis, vencido...
- Entrada lançada em número de embalagens.

## 1.1.0 — 05/10/2026
- Tela de login com usuários (administrador/operador), bloqueio após 5 senhas erradas e aviso de Caps Lock.
- Avisos de produto acabando (pelo consumo médio) e estoque mínimo automático de 5% do total que chegou.
- EPIs fora do controle.
- Botões ✏️ Editar e 🗑️ Excluir em todos os cadastros e históricos.

## 1.0.0 — 05/10/2026
- Primeira versão: importação da planilha *Estoque Kitagawa 2026*, estoque por local, saídas para fazendas,
  entradas, transferências, devoluções, ajustes, histórico, validades, relatórios de consumo, cadastros,
  mesclagem de nomes duplicados, exportação para Excel e backup.
