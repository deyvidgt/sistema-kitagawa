# Changelog

Mudanças do Sistema Kitagawa — Gestão de Abastecimento.

## [12.5.2] — 2026-10-06

### Corrigido
- **F5 ainda voltava para a tela de login** quando a página demorava a carregar (Dashboard e Registros com muitos dados). O acesso só era guardado no navegador depois de a página terminar de carregar; trocar de aba ou apertar F5 antes disso cancelava a gravação. Agora é guardado logo depois de entrar.

## [12.5.1] — 2026-10-06

### Corrigido
- **F5 no site publicado voltava para a tela de login** mesmo com "Lembrar neste dispositivo" marcado: no Streamlit Cloud o cookie não chegava ao sistema. Agora o navegador também guarda o acesso no armazenamento local, e a tela de login o usa para entrar direto.

### Alterado
- **F5 continua na mesma tela** (ex.: Registros) em vez de voltar ao Dashboard. A tela aberta fica no endereço (`?pagina=registros`).
- "Lembrar neste dispositivo" já vem marcado. Desmarque em computador compartilhado.

## [12.5.0] — 2026-10-06

### Adicionado
- **"Lembrar neste dispositivo (30 dias)"** na tela de login. Marcado, o sistema continua conectado ao apertar F5 ou reabrir o navegador, sem pedir a senha de novo. "Sair" esquece o dispositivo. Trocar a senha ou desativar o usuário desconecta os outros dispositivos lembrados (o dispositivo onde a senha foi trocada continua lembrado).
- O navegador agora oferece **salvar a senha** e preenche usuário e senha na tela de login.

## [12.4.1] — 2026-10-03

### Removido
- **"Alterar minha senha" na tela de login.** Para trocar a própria senha, entre no sistema e use **Configurações → Minha conta**. Quem esqueceu a senha pede a um administrador para resetá-la.

## [12.4.0] — 2026-10-03

### Adicionado
- **Aviso "Caps Lock está ativado"** na tela de login, abaixo do campo de senha (e também em "Alterar minha senha"). Aparece enquanto o Caps Lock estiver ligado e o cursor estiver num campo de senha.

## [12.3.1] — 2026-10-03

### Corrigido
- **Dashboard, Gestão de Frota e Centro de Custos mostravam no máximo 1000 lançamentos.** O Supabase entrega até 1000 linhas por consulta; com períodos longos ("Tudo", "1ano") os mais antigos ficavam de fora dos totais e gráficos sem aviso. Agora os lançamentos são lidos em lotes. Vale também para "Mostrar 2000/10000" em Registros.
- **Consumo (km/L) exagerado** quando algum abastecimento do veículo estava sem horímetro (0): a conta considerava o veículo rodando desde o zero.
- **Veículos → Editar:** ao trocar o veículo escolhido, os campos continuavam com os dados do primeiro (placa, modelo, tipo, status), e salvar podia gravar o modelo errado.
- Veículos → Cadastrar: o ID gerado para drone/máquina passava por cima da placa digitada depois de trocar o tipo.
- **Novo Registro exigia litros até para manutenção** (filtro, pneu, peça); agora litros só é obrigatório para abastecimento.
- Novo Registro recusa datas no futuro e anos antes de 2000 (erros de digitação como 01/02/0025), e a data volta para hoje depois de salvar.
- **Data de "hoje" adiantada à noite:** o servidor roda no horário UTC, então depois das 21h o sistema já considerava o dia seguinte (data padrão do lançamento, filtros de período, mês atual do Dashboard). Agora usa o horário de Brasília.
- PDF com mais de 500 linhas: a linha TOTAL somava só as 500 exibidas; agora soma todas.

### Alterado
- Os botões PDF/Excel geram o arquivo só no clique (antes eram montados a cada interação na página, deixando as telas lentas com muitos lançamentos).

### Adicionado
- Testes automáticos em `streamlit/tests/` (importação, consumo, banco, relatórios, backup e todas as telas no modo demonstração). Para rodar, na pasta `streamlit`: `pip install pytest` e `python -m pytest tests`.

## [12.3.0] — 2026-10-03

### Adicionado
- **Aviso de horímetro menor que o anterior** no Novo Registro e na edição em Registros. Mostra o último horímetro cadastrado do veículo (valor, data, produto e condutor) e **não bloqueia** o salvamento. Compara com o lançamento anterior à data escolhida (funciona para lançamentos com data passada); horímetro 0 (não informado) não gera aviso.
- Abaixo do campo Horímetro, uma linha discreta com o horímetro anterior para referência.

## [12.2.0] — 2026-10-03

### Corrigido
- **Importação trocava dia e mês** quando a planilha tinha datas de verdade do Excel e o dia era até 12 (01/06/2025 era gravado como 06/01/2025). Isso bagunçava a ordem por data e os totais por mês. A leitura foi corrigida e também aceita datas como número de série do Excel.
- **Para corrigir o que já foi importado:** Importar Planilhas → aba **Corrigir datas antigas** (só administradores). Reenvie as mesmas planilhas; só os lançamentos com data trocada são corrigidos, nada é importado de novo nem apagado, e cada correção fica no Histórico.
- Ordenar por data ao clicar no título da coluna ordenava pelo dia (texto) no Centro de Custos, na Frota ("Último") e no Histórico ("Quando"); agora ordena pela data.
- Excel exportado tinha as datas como texto; agora são datas de verdade (ordenam e filtram certo).
- Lançamentos do mesmo dia aparecem sempre na mesma ordem (o mais novo primeiro).

### Adicionado
- Condutores: **editar** (renomeia também nos lançamentos) e **excluir** (os lançamentos mantêm o nome).
- Tela Histórico explica como criar a tabela quando ela ainda não existe no banco.

## [12.1.0] — 2026-10-03

### Adicionado
- **Histórico de alterações** (menu Sistema → Histórico, só administradores): quem criou, editou ou excluiu lançamentos, veículos, condutores e usuários, e quando; importações de planilha e restaurações de backup também aparecem. Filtros por período, usuário, ação e tipo; clique numa linha para ver todos os campos antes e depois; exportação em PDF/Excel.
- Na edição de um lançamento: "Lançado por … em … · última alteração por …".
- **PDF e Excel por veículo** na Gestão de Frota → Por veículo, com resumo (custo, abastecimento, manutenção, litros, preço médio, consumo) e total.
- Modo demonstração (`testar (modo demonstracao).bat`): abre com dados de exemplo, sem banco, senha `demo`.
- Tabela `historico` no `supabase_schema.sql` (rode no Supabase).

### Alterado
- **Senhas com bcrypt.** As senhas antigas (SHA-256) continuam funcionando e são convertidas para bcrypt automaticamente no primeiro login de cada usuário — ninguém precisa trocar a senha.
- Litros com 2 casas decimais em todas as telas, tabelas e relatórios; preço por litro com 3 casas; horímetro mostra a casa decimal quando existe.
- PDFs e Excel com as cores da marca e fundo claro (o Excel tinha linhas pretas).

### Corrigido
- O login guardava o hash da senha na sessão do navegador.
- Totais e tabelas arredondavam litros (50,25 L aparecia como 50,3 L ou 50 L).

## [12.0.0] — 2026-10-03

Versão anterior: v11 (2026.8).

### Adicionado
- **Identidade visual Kitagawa:** novos temas "Kitagawa" (escuro, padrão) e "Kitagawa Claro" com as cores da logo (verde-limão e grafite), fontes Inter e Montserrat, logo na aba do navegador.
- Ícones de traço (Material Symbols) no lugar dos emojis em menus, botões, abas, títulos e cartões.
- Nova tela de login com fundo em degradê da marca e versão no rodapé.
- **Backup** em Configurações (somente administradores): baixar backup completo (.zip), exportar todas as tabelas para Excel e restaurar um backup (mescla, sem apagar nada; usuários/senhas só se marcado).
- Versão do sistema visível no login, no menu lateral, nas Configurações e no rodapé dos PDFs (`streamlit/versao.py`).
- Botão **☀️ Tema claro / 🌙 Tema escuro** na tela de login e no menu lateral. O tema escolhido no login vira a preferência do usuário.
- Configurações em abas: **Aparência**, **Minha conta** (trocar a própria senha) e **Usuários** (só administradores: criar usuário, definir senha, mudar perfil, ativar/desativar).
- Gestão de Frota com indicadores no topo e abas **Resumo** (tabela ordenável com participação no custo), **Gráficos** (custo por veículo e custo × litros por mês) e **Por veículo**.
- Registros: indicadores de total, filtro por categoria, escolha de quantas linhas mostrar, e edição/exclusão clicando na linha da tabela (a exclusão pede confirmação).
- PDFs com linha de **TOTAL** para valores e litros.
- Tabela `preferencias_usuario` no `supabase_schema.sql` (necessária para salvar o tema de cada usuário).

### Alterado
- Bibliotecas atualizadas: Streamlit 1.35 → 1.65, Supabase 2.4 → 2.32, pandas 2.2 → 3.0, Plotly 5 → 7, ReportLab 4 → 5, openpyxl 3.1.5.
- Barra do Streamlit ("Deploy", menu, faixa colorida) escondida.
- Valores em dinheiro no formato **R$ 1.234,56** nos PDFs, no Excel (formato de moeda na célula), no Dashboard, na Frota e nos Registros.
- PDFs com fundo claro, próprios para impressão; o título do relatório estava quase invisível.
- Dashboard com cartões de indicadores, gráfico de rosca por categoria e gráficos com valores em R$ no formato brasileiro.
- Volume e preço médio por litro agora consideram só abastecimentos (antes a manutenção entrava na conta do preço por litro).
- km/L calculado igual no Dashboard e na Frota, sem contar os litros do primeiro abastecimento.
- Menu lateral destaca a página atual, mostra o usuário logado e ganhou o grupo "Lançamentos".
- `iniciar programa.bat` roda o sistema só neste computador (`http://localhost:8501`).

### Corrigido
- Campos de texto vazios do banco (ex.: veículo sem modelo) apareciam como "nan" e travavam a Gestão de Frota com o pandas 3.
- Ambientes antigos ficavam com `websockets` 12, incompatível com o Supabase novo (agora fixado em 15.0.1).
- **Legibilidade:** textos secundários (legendas, subtítulos, rótulos dos cartões) estavam apagados demais nos 4 temas escuros; as cores foram ajustadas e todos os temas passam no padrão de contraste WCAG.
- Botões principais com letra branca sobre verde/âmbar claro (Dark Emerald e Dark Amber) eram difíceis de ler; agora usam letra escura.
- Tabelas continuavam com fundo preto nos temas claros.
- Tabelas mostravam valores no formato americano (R$ 2290.30); agora R$ 2.290,30, 370,0 L, 59.000.
- Nomes dos temas na pré-visualização das Configurações ficavam invisíveis.
- Importação travava quando uma linha da planilha tinha a data vazia.
- Se o banco cair, as páginas mostram "Sem conexão com o banco de dados" em vez da tela de erro do Python.
- **Segurança:** a tela de login permitia trocar a senha de qualquer usuário deixando a senha atual em branco.
- **Segurança:** operadores conseguiam criar administradores e resetar senhas em Configurações.
- O tema salvo do usuário nunca era carregado depois do login.
- Temas claros deixavam o texto claro sobre fundo claro.
- Gestão de Frota travava quando o período não tinha registros.
- Editar um registro trocava o produto para "DIESEL S10" sem avisar.
- Comparação "vs mês anterior" do Dashboard somava o mesmo mês de todos os anos.
- Os atalhos de período (7d, 30d, 1 ano...) voltavam ao padrão na próxima interação.
- Mensagem "Registro salvo!" do lançamento manual sumia antes de aparecer.
- Alterar a placa de um veículo para uma placa já existente movia os registros mesmo com o erro.
- Importação de planilhas gravava "NAN" em placa/condutor quando a célula estava vazia.
- Opção `ui.hideSidebarNav` descontinuada no `config.toml` (trocada por `client.showSidebarNavigation`).
