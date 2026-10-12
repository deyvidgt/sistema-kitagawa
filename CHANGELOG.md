# Changelog — Sistema Kitagawa

## Não lançado
### Adicionado
- **Tela de login**: botão ☀️/🌙 para trocar entre login escuro e claro — o sistema abre no tema escolhido (só nessa sessão; o padrão de todos continua o de Configurações); aviso *Esqueceu a senha? Procure um administrador do sistema*
- **Bloqueio por IP**: 5 senhas erradas bloqueiam o endereço por **10 minutos** em todas as sessões (antes: 60 s só naquela aba, e recarregar a página zerava). Fica no log de acessos como `LOGIN_BLOQUEIO_IP`
- **⛽ Abastecimento** (`modulos/abastecimento`, categoria Estoque): o app separado de Gestão de Abastecimento virou aba do RH, **no mesmo banco Supabase de antes** (Secrets `[abastecimento]` ou `[supabase]`, `url`/`key`). Login, perfil e tema são os do RH (admin/gestor = administrador do módulo; novo perfil RH **⛽ Abastecimento** = operador); nada é gravado na tabela de usuários do abastecimento. Telas: Dashboard, Frota, Custos, Novo Registro, Registros, Importar Planilhas, Veículos, Condutores, Log de Importações, Histórico (admin) e Backup. No modo demonstração usa dados de exemplo. App original arquivado em `../_apps_antigos/abastecimento`

### Corrigido
- **Login**: o texto digitado nos campos ficava invisível (branco sobre fundo claro na 1.65); com senha errada, usuário e senha agora voltam vazios
- **Tema 🌙 Escuro**: no Início, os nomes nos cartões de alerta e os aniversariantes ficavam invisíveis; o título do expander *⚙️ Ações do sistema* (e de qualquer expander) aberto e os avisos flutuantes ficavam brancos sobre fundo claro

## 2026.10.3 (2026-10-12)
### Alterado
- **Adicional noturno rural** (`calculos_pagamento.regra_noturno`): a regra virou configuração da empresa (Configurações → ⚖️ Legais → 🌙 Adicional Noturno). Padrão novo: **rural lavoura, 21h–5h, +25%** (Lei 5.889/73); opções rural pecuária (20h–4h, +25%) e urbana (22h–5h, +20%, o cálculo anterior). Vale para o valor nos relatórios de ponto, fechamento, Folha Mensal e Assistente de Folha; o Recálculo em Lote agora também reconta as horas noturnas
- **DSR sobre horas extras** (`calcular_dsr_mensal`): passa a ser **valor das extras do mês (com 50%/100%) ÷ dias úteis × domingos e feriados do mês**. Antes usava as horas extras × hora normal, sem o adicional, e dava valor menor
- **Ajustes gravados no banco** em vez de arquivo no servidor (no Streamlit Cloud o disco volta ao original a cada reinício): tabelas legais (`constantes_trabalhistas.salvar_tabelas_legais`), ordem do menu, favoritos e tema padrão. O arquivo continua como cópia e fallback. Tabelas salvas passam a valer **na hora** (antes só depois de reiniciar)

### Corrigido
- **Limpeza de funcionários/ponto na nuvem apagava os dados reais** com backup só do arquivo local: agora faz backup do Turso antes (e do Drive, se configurado) e **cancela** se ele falhar. Reset total e backup/exportar/restaurar de arquivo ficam ocultos na nuvem (Configurações), com aviso para a guia ☁️ Nuvem
- **Recuperação de Emergência** avisa na nuvem que trata só do arquivo local
- **Auditoria**: com a busca vazia, o log de acessos e o log do sistema sumiam
- **Saúde do Sistema na nuvem**: "Backup recente" olhava a pasta local e acusava falta de backup; agora confere o histórico de backups da nuvem
- **Ajuda**: as últimas 12 páginas reescritas (grupo Sistema, Primeiros Passos, Tutorial) e as páginas afetadas pelas mudanças acima

## 2026.10.2 (2026-10-07)
### Adicionado
- **Backup do banco na nuvem dentro do app** (`utils/backup_turso.py`, guia "☁️ Nuvem (dados reais)" em Gerenciar Backups): copia o Turso inteiro para um `.zip` sob demanda (download e/ou Google Drive). Antes o backup do app só copiava o arquivo local, que na nuvem não tem os dados reais
- **Backup automático diário no Google Drive** (`utils/backup_scheduler.py`): no modo Turso checa de hora em hora — e logo ao acordar da hibernação do Streamlit Cloud — se o backup do dia já está em `backups_turso/`; mantém os 14 mais recentes
- **Restaurar backup pelo app** (guia ☁️ Nuvem, só admin/gestor): arquivo do computador ou do Drive; confirmação com caixa + digitar RESTAURAR; salva automaticamente o estado atual antes; restaura tabela a tabela com reconexão e conferência de contagem se o stream do Turso cair
- **Testes** (`tests/test_backup_turso.py`, +11)

### Corrigido
- **App travando na nuvem enquanto tarefas de fundo rodavam**: o driver do Turso (`libsql`) segura o GIL do Python durante cada consulta, inclusive esperando a rede — qualquer thread de fundo consultando o banco congelava as telas de todos os usuários. Sincronização do ponto e backup automático agora rodam num processo separado (`utils/processo_isolado.py`, só com Turso); alertas re-aquecem a cada 30 min (eram 5); notificações de desktop não consultam mais o banco fora do Windows
- **Sincronização do app de ponto disparava a cada clique** (`app.py`): o controle "1× por hora" ficava no topo do `app.py`, que o Streamlit reexecuta a cada rerun — zerava sempre. Cada clique iniciava outra sincronização completa em paralelo (planilha + GAS + 90 dias de ponto + extras), deixando o app pesado. Agora vive em `st.cache_resource`
- **Batidas do app não chegavam ao ponto oficial na nuvem** (`registros_app.sincronizar_para_ponto_oficial`): os 90 dias eram gravados numa única transação longa; o Turso a derrubava ("stream idle for too long" → "stream not found") e todas as gravações falhavam. Agora grava em lotes de 20 com conexão nova, refaz o lote se cair, e no auto-sync grava só os dias que mudaram
- **Horas não calculadas para admissão gravada com barra** (`2023/12/28`): afetava BRUNO GOMES MACHADO e PAULO OTAVIO DA SILVA NEVES — as batidas do app entravam sem horas normais/extras. Aceita AAAA-MM-DD, AAAA/MM/DD e DD/MM/AAAA
- **Tabelas de usuários recriadas a cada clique** (`auth_ui.exigir_login`): 3 idas ao Turso por clique em qualquer aba; agora 1× por sessão
- **Importação de horas extras**: lançamentos novos gravados num único INSERT por funcionário (era 1 conexão por lançamento)
- **F5 deslogava**: o cookie de sessão era injetado junto com o `st.rerun()` do login e o rerun o descartava antes do navegador executar o JS — agora é gravado no render seguinte, já autenticado
- **Limpeza de cache da escala nunca executava**: três `invalidar(...)` estavam colados no fim de uma linha de comentário (`abas/escala.py`, `abas/escala_exportar.py`)
- **Upload ao Drive acima de 5 MB** falharia (upload simples) — agora usa upload resumable (`storage_drive.py`)

### Performance
- **Escala**: grid, calendário e modelo Excel cacheados — o modelo Excel (openpyxl, célula a célula) era refeito a cada clique só para o botão de download; rerun ~250ms → ~45ms. "Gerar Agora" passou de 1 consulta por célula (~1.100 idas ao Turso) para uma leitura + gravação em lote
- **Previsão de faltas (ML)**: `predict_proba` numa única chamada em vez de uma por funcionário/dia — 7,75s → 0,53s, resultado idêntico. Era o grosso do tempo dos alertas da tela inicial
- **Dashboard e Alertas** usam a fonte cacheada de alertas da home em vez de recalcular (~17 conexões por clique → 0–4)
- **Configurações** (`db_config.get_configuracao`): todas as chaves numa consulta, cache de 60s invalidado por `set_configuracao` (a aba Férias abria 7 conexões por clique)
- **Ficha do Funcionário**: uma conexão por clique em vez de uma por consulta (19 → 5), sem cache — dados continuam frescos após upload
- **Funcionários**: Excel de ativos/demitidos cacheados

- **Funcionários paginado** (12 por página): cada cartão (foto, popover de PDF, botões) custava widgets do Streamlit a cada clique; busca e filtros valem para a lista inteira e voltam à página 1 ao mudar. Rerun ~310ms → ~170ms
- **Dashboard**: as 10 figuras principais cacheadas pelo conteúdo dos dados + data de hoje (`_fig_cacheada`) — montar figura Plotly era o grosso do clique; resumo do comparativo mensal cacheado 120s. "Análise Avançada" só monta os gráficos com a chave "Carregar análise avançada" ligada (o Streamlit executa o expander mesmo fechado). Rerun ~625ms → ~325ms, figuras idênticas
- **Início**: contagens do topo numa conexão e cacheadas 60s; sazonalidade (24 meses) cacheada 5 min; tabela de períodos criada 1× por processo — 5 → 1 consulta por clique

### Removido
- `obter_status_salvo_escala` em `abas/relatorios.py` (código morto)

## 2026.10.1 (2026-10-06)
### Adicionado
- **IRRF pela Lei 15.191/2025** (isenção até R$ 2.428,80, novas deduções) + redutor da Lei 15.270/2025 em `calculos_trabalhistas`, constantes e `tabelas_legais.json`; DIRF e rescisão ajustadas
- **Tutorial Completo** na Central de Ajuda; docs de regras de cálculo e tabelas INSS/IRRF revisadas
- **Versão automática ano.mês.contador** (`atualizar_versao.py`): `GERAR_EXE.bat` sobe a versão antes de compilar; `VERSION` é a fonte única (instalador, Configurações, Ajuda, AEJ)

### Corrigido
- **F5 derrubava o login e a aba aberta**: token também gravado em cookie e lido no servidor via `st.context.cookies`; aba ativa retomada via `?aba=`

### Alterado
- Divididos os 5 arquivos com mais de 1000 linhas (importar, dashboard_graficos, exportacao_excel, launcher, escala) — nomes antigos continuam importáveis
- Menu lateral legível em tema claro e escuro

## 2026.32 (2026-07-08)
### Adicionado
- **Banco na nuvem com Turso (libSQL) — persistência real** (`utils/db_core.py`): `get_connection()` passa a usar o Turso remoto quando `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` existem (Secrets do Streamlit Cloud); sem credenciais, cai no SQLite local (dev/testes/desktop). Antes, na nuvem, o disco era efêmero e o banco resetava para o `.db` do repositório a cada reboot, perdendo tudo que era lançado. Produção agora é 100% web
- **`migrar_para_turso.py`**: sobe o banco local → Turso uma vez (`--dry-run`, `--force`); abre o local em somente-leitura
- **`baixar_do_turso.py`**: backup real do Turso → `backups/backup_turso_DATA.db` (INSERT multi-linha + reconexão automática se o stream cair). O `backup.py` do app copia só o arquivo local, inútil na nuvem
- **Login/usuários persistentes no Turso** (`utils/auth_core.py`, Opção B): `_conn()` virou context manager e usa o Turso quando há credenciais — criar-usuário/trocar-senha/RBAC deixam de se perder no reboot. Sem Turso, mantém o arquivo dedicado `kitagawa_usuarios.db`. Todos os consumidores (`auth_ui`, `rbac_config_ui`, `audit`) passam pelo mesmo `_conn()`
- **Testes** (`tests/test_migracao_turso.py`, +10): helpers de schema/contagem/cópia dos scripts de migração e backup, mais round-trip migrar→baixar (usando dois sqlite, sem rede)

### Corrigido
- **Boot do banco incompatível com o Turso** (`utils/db.py`, `app.py`): `migrar_banco()` usava `SAVEPOINT` + conexão longa e o stream HTTP do Turso caía (`stream not found`), derrubando a inicialização. Backfill agora não re-levanta `ROLLBACK` sobre stream morto e `migrar_banco()` honra o docstring (nunca interrompe o boot); em `app.py` cada etapa de init (init_db / migrar_banco / inicializar_banco_otimizado) é isolada
- **Painel 360° da ficha quebrava no Turso** (`utils/ficha_funcionario.py`): `_p360_query` usava `conn.row_factory`, atributo que a conexão libsql/Turso não expõe → as ~11 queries falhavam e o painel vinha vazio. Passa a montar os dicts via `cursor.description` (compatível com sqlite3 e libsql). `lastrowid`, `executemany` e `executescript` foram verificados e funcionam no Turso
- **Detecção de usuário duplicado no Turso** (`utils/auth_core.py`): o libsql não levanta `sqlite3.IntegrityError` na violação de `UNIQUE` — `criar_usuario` passa a detectar pela mensagem, mantendo o retorno "já existe"
- **UserWarning ruidoso do pandas com Turso** (`app.py`): a conexão DBAPI2 do libsql gera aviso "pandas only supports SQLAlchemy" em todo `read_sql` (funciona, mas polui o log) — filtrado no boot

### Performance
- **Menu lento na nuvem** (`utils/auth_core.py`, `utils/rbac_config_ui.py`): `pode_acessar_aba` é chamada ~90x por render (o menu testa cada item) e, após o login no Turso, cada chamada virava uma ida à rede — lentidão sentida sobretudo ao entrar/sair da tela Início. O perfil do usuário passa a ser cacheado em `st.session_state` (1 consulta por sessão em vez de 90 por render), invalidado no logout e na troca de perfil

## 2026.31 (2026-07-06)
### Corrigido
- **Tela inicial (home) lenta — maior gargalo de performance** (`abas/home_v2.py`, `app.py`): a home chamava `GeradorAlertasRH().gerar_todos_alertas()` (~6s, varre todos os funcionários) em **três pontos sem cache** — `_kpi_bar`, `_faixa_alertas` e a sidebar via `_contar_alertas_criticos` — em caches separados, fazendo a home levar ~12-18s pra abrir no login e **a cada navegação entre abas**. Nova fonte única cacheada `_alertas_rh_cached()` (TTL 5min) compartilhada pelos três: `gerar_todos_alertas` roda 1x por 5min em todo o app; reruns/navegação caem para ~0ms
- **Lista de funcionários lenta ao digitar na busca** (`utils/funcionarios_listagem.py`, `utils/cache.py`): a listagem relia `SELECT *` (com os BLOBs de foto de todos os funcionários) do banco a cada tecla digitada. Query movida para `_carregar_lista_funcionarios()` cacheada (TTL 120s), invalidada em toda edição/exclusão via `_limpar_funcionarios`
- **Painel 360° da ficha lento** (`utils/ficha_funcionario.py`): `_p360_query` (11 queries por render) agora cacheada (TTL 60s), invalidada em edições de funcionário
- **Expanders aninhados quebravam em runtime** (`StreamlitAPIException`): `banco_horas_ui` (expander "Detalhes" dentro de "Fechamento Automático de Mês" — quebrava no caminho de sucesso) e `registro` (expander de erro dentro de "Gerar Registros do Mês" — mascarava o erro real). Interno → `st.markdown`
- **Correção cadastral do portal ficava ilegível no RH** (`utils/aprovacao.py`): solicitações tipo `correcao_cadastral` (aba Meus Dados do portal) apareciam com rótulo cru e sem mostrar campo/valor no painel de Aprovações. Adicionado a `_TIPOS` ("✏️ Correção Cadastral") + branch de renderização com campo e valor correto
- **Stall de rede no dashboard/feriados**: timeout da busca de clima (`abas/dashboard.py`) 5s→2s e `API_TIMEOUT` de feriados (`abas/feriados.py`) 10s→5s — evitam travar o rerun até o timeout quando a rede falha

### Alterado
- KPI da home: "👥 Ativos" → "👥 Funcionários ativos"

## 2026.30 (2026-07-04)
### Adicionado
- **Logo Kitagawa em TODOS os Excel** — helpers compartilhados em `excel_helpers.py`: `inserir_logo()` (reusa `pdf_base.get_logo_path()`) para relatórios estilizados com faixa de título (custo por equipe, turnover, absenteísmo, funcionários ativos/demitidos, consolidado índice+resumo); e `banner_logo_topo()` que insere faixa de título com logo no topo das exportações de dados crus, empurrando os dados uma linha para baixo (atestados, EPI, ocorrências, uniformes, cursos NR, RAIS, CAGED, PCMSO e o export genérico de `export_utils.exportar_excel`). Logo inserida uma vez por relatório na aba principal (turnover caiu de ~578KB para ~152KB). Décimo/DRE já embutia logo próprio
- **Testes de geração de Excel** (`tests/test_excel_geradores.py`, +21 testes): smoke test de todos os geradores de .xlsx — valida assinatura ZIP `PK` + abertura no openpyxl, com dados normais e vazios. Cobre atestados, EPI, ocorrências, uniformes, cursos NR, export genérico, custo por equipe, absenteísmo, turnover, décimo/DRE, PCMSO, RAIS, funcionários ativos/demitidos e CAGED
- **Harness de geração de Excel** (`gerar_excel_teste.py`): gera todos os principais .xlsx com dados fake em `_excel_teste/` para conferência manual de abas/colunas/logo; um crash num gerador não interrompe os demais
- **Crachá lote — verso sem espelho + nomes grandes** (`utils/cracha.py`): removido o espelhamento horizontal do verso (montagem sem dobra — corta e cola as costas; linha do meio relabelada de DOBRAR para CORTAR); nome grande agora cabe via fonte adaptativa (`_fit_size`) + quebra em 2 linhas na frente e na caixa "Nome" do verso

### Corrigido
- **Crachá — código de barras da frente** (`utils/cracha.py`): subido ~3mm e travado com teto no `BC_Y` para não vazar do cartão quando o nome longo (2 linhas) empurra o conteúdo; foto reduzida 30→26mm para recuperar o espaço vertical
- **Crachá quebrava com `NameError` em produção** (`utils/cracha_ui.py`): `aba_cracha` chamava `gerar_cracha_pdf`/`gerar_cracha_lote` sem importá-los de `utils.cracha` — a tela derrubava ao clicar em "Gerar Crachá". Import adicionado (padrão try/except flat)
- **Texto vazando/transbordando em vários PDFs** — leva de ajustes de layout, todos cirúrgicos (sem tocar lógica de negócio):
  - **Espelho de ponto** (`utils/pdf.py`): o nome do funcionário ocupava só 85mm e era coberto pela coluna Matrícula → nome passa a ocupar a linha inteira (170mm); demais campos reorganizados
  - **Ficha de EPI** (`utils/epi_pdf.py`): a coluna "DATA ADM: dd/mm/aaaa" transbordava para fora da página (era 20mm) → rebalanceada para 38mm; linha de assinatura reescrita em duas células explícitas (DATA | ASSINATURA) a partir da margem esquerda
  - **Contrato CLT** (`utils/contrato_pdf.py`): fontes e espaçamento enxutos; linha em branco vira espaçador de 2.5mm em vez de consumir uma linha inteira de 7mm — cabe mais conteúdo por página
  - **Holerite / espelho** (`utils/pdf_folha.py`): removido `rowHeights` fixo do cabeçalho — a linha cresce quando o nome quebra, sem o texto vazar por cima da linha de baixo; logo padrão garantido em todos os holerites/espelhos via `_resolver_logo` mesmo quando o chamador não passa um
  - **Timeline de atividades** (`utils/historico_atividades.py`): nome longo agora quebra com `multi_cell` em vez de estourar a largura da página
- **Logo Kitagawa no cabeçalho do histórico de cursos NR** (`utils/cursos_nr.py`) e do **termo de advertência** (`utils/ocorrencias_pdf.py`) — completa a cobertura de logo iniciada em 2026.28

### Adicionado
- **Harness visual de geração de PDFs** (`gerar_pdfs_teste.py`): gera todos os principais PDFs do sistema com dados normais **e de stress** (nome enorme, 31 linhas de ponto, acentos, valores zerados) em `_pdfs_teste/` para conferência manual de paginação/espaçamento/acentos; um crash num gerador não interrompe os demais

## 2026.29 (2026-07-04)
### Adicionado
- **Portal do Colaborador — 3 novas abas** (`utils/portal_colaborador.py`):
  - **📅 Apontamento** — calendário do mês com as folgas/escala do colaborador (Folga/Trabalho/Férias/Atestado/Falta/Dispensa em cores) e contador de folgas. Fonte: tabela `escala` (`_escala_do_mes`)
  - **💰 Benefícios** — benefícios ativos (VT/VR/plano) com valor total, desconto do funcionário e total descontado no mês, reusando `beneficios.calcular_beneficios_folha` filtrado pelo nome (`_beneficios_do_funcionario`)
  - **📢 Comunicados** — avisos publicados pelo RH; um comunicado em destaque aparece fixado no topo do portal. Nova tabela `comunicados_rh` (**migração 4.11**) + seção admin na aba de links para publicar/remover/destacar (`criar_comunicado`, `listar_comunicados_ativos`, `desativar_comunicado`)
- **Portal — histórico de solicitações** (`_historico_solicitacoes`): o colaborador acompanha o status das próprias solicitações (🟡 Pendente / 🟢 Aprovado / 🔴 Negado) via `aprovacao.listar_solicitacoes(funcionario=…)`
- **Portal — solicitar correção de dados** na aba Meus Dados: cria solicitação tipo `correcao_cadastral` no fluxo de Aprovações
- **Fuso horário de Brasília** (`utils/tz.py`): `aplicar_fuso_brasil()` fixa `TZ=America/Sao_Paulo` (+`time.tzset()`, no-op no Windows) no boot de `app.py`, `launcher.py` e `api/run.py`. Corrige de uma vez as ~148 chamadas de `datetime.now()` e `datetime('now','localtime')` que saíam em UTC no servidor de deploy. +3 testes (`tests/test_tz.py`)

### Alterado
- **Portal — aba Holerite** agora oferece só as competências com registros de ponto e **até o mês atual** (selectbox de competências disponíveis, sem meses futuros — `_competencias_disponiveis`); logo Kitagawa no cabeçalho do portal
- **`CURRENT_TIMESTAMP` → `datetime('now','localtime')`** em todo o código de produção (78 ocorrências em 21 arquivos: 63 `DEFAULT` de coluna + 15 usos avulsos em INSERT/UPDATE/COALESCE). O SQLite grava `CURRENT_TIMESTAMP` sempre em UTC ignorando o fuso do processo; passa a gravar em horário de Brasília, complementando o fix de `utils/tz.py`
- +5 testes de portal (`tests/test_portal_colaborador.py`): competências, escala do mês e CRUD de comunicados

## 2026.28 (2026-07-03)
### Corrigido
- **Crash de cold-start na Streamlit Cloud (`KeyError` ao importar auth)** — `from utils.auth import …` falhava no boot do deploy por reentrância do importlib (o módulo era removido do `sys.modules` a meio do import) e o fallback flat `from auth_core import` nunca funciona na cloud. Import agora é resiliente em três frentes: `utils/auth.py` (auth_core/auth_ui via `importlib` com retry e limpeza do estado parcial), `app.py` (mesmo padrão para `utils.auth`). +13 smoke tests (`tests/test_smoke_imports_ui.py`)
- **Sistema de migração** — removido bloco de função órfão dentro de `migrar_para_2_6` (fazia fall-through gravando `schema_version=4.10` prematuramente em bancos legados) e o orquestrador paralelo incompleto `migrations_runner.py` (parava na 2.7; redundante no `app.py`). Fluxo único: `init_db → migrar_banco → inicializar_banco_otimizado → executar_migracoes`
- **Nomes de mês/dia em português independente do locale** — `strftime('%B')`/`'%A'` saíam em inglês na cloud ("July", "Thursday"); troca por `MESES_PT`/`DIAS_SEMANA_PT` em aniversariantes (home_v2), dashboard, chatbot e outros
- **`duckduckgo-search` → `ddgs`** (pacote renomeado; requirements + import tolerante aos dois nomes)

### Alterado
- **Aba unificada "Usuários & Permissões"** — junta num só lugar: cadastro de usuários (CRUD), perfis por usuário, mapa de acesso, reset de emergência (break-glass) e tempo de sessão (TTL). Substitui o item de menu "Permissões RBAC" e remove as duplicações: sub-aba "Usuários" em Configurações e o card de gestão de usuários. Configurações → aba "🔐 Sessão" removida (TTL migrou)
- **Logo Kitagawa em praticamente todos os PDFs** — helper `pdf_base.inserir_logo()`; aplicado a contrato, advertência, CAT, ordem de serviço, PPP, afastamento, holerite (path robusto), DIRF, GFIP, folha, espelho, histórico, custo por equipe, relatório executivo/turnover e no botão genérico de exportar. Única exceção: grade de Escala
- **Crachá** — removida a sub-aba duplicada em Funcionários (acesso único pelo item de menu)

### Adicionado
- **Portal do Colaborador — aba "👤 Meus Dados"** (somente leitura: nome, CPF mascarado, cargo, setor, admissão, contato, gestor, status) e **solicitação de documentos** (declaração de vínculo, comprovante de rendimentos, declaração de horário, nada consta) que cai no fluxo de Aprovações do RH (tipo "documento")

## 2026.27 (2026-07-02)
### Adicionado
- **Portal do Colaborador — autoatendimento por link pessoal** (`utils/portal_colaborador.py`): funcionário acessa por link pessoal `?portal=<token>` (token HMAC-SHA256 estável, reusa a chave secreta do sistema) **sem login de admin** — `processar_portal_se_presente()` roda no boot antes de `exigir_login()`, espelhando o padrão do QR Ponto. No portal o colaborador vê o **próprio holerite** (PDF, reusa `tab_holerite._gerar_pdf`), **espelho de ponto** do mês, **saldos** (banco de horas + férias) e abre **solicitações de férias/abono** que caem no workflow de Aprovações (`criar_solicitacao`). Toda consulta é escopada ao nome validado pelo token — sem acesso a dados de terceiros. Aba admin (menu, restrita a RH) gera os links pessoais. Validação de token com `hmac.compare_digest`. +7 testes (`tests/test_portal_colaborador.py`)
- **DCTFWeb — apuração previdenciária para conferência** (`utils/dctfweb.py`): nova aba em Obrigações Legais que calcula por competência os valores que compõem a DCTFWeb (INSS segurados + CPP patronal 20% + RAT + terceiros), com KPIs e detalhe por funcionário, para conferir antes de transmitir no eCAC. Reusa `gfip.calcular_gfip_mes()` (base/patronal/RAT) e soma o INSS dos segurados via `calcular_inss`; alíquota de terceiros configurável (padrão 5,8%). Deixa claro que a DCTFWeb é montada no eCAC a partir do eSocial + EFD-Reinf — este relatório não transmite. `compor_apuracao()` é função pura testável. +4 testes (`tests/test_dctfweb.py`)
- **AEJ — Arquivo Eletrônico de Jornada (Portaria 671/2021)** (`utils/aej.py`): par do AFD — a jornada *apurada* no leiaute legal do MTE (**versão 001**, formato delimitado por pipe `|`, ISO-8859-1, CR+LF, sem CRC). Registros 01 (cabeçalho), 02 (REP-A), 03 (vínculos), 04 (horário contratual), 05 (marcações com tpMarc E/S, sequência de par entrada/saída e fonte), 08 (identificação do PTRP) e 99 (trailer). Reconstrói pares entrada/saída dos registros consolidados + batidas do app; sequência resetada por dia; código do horário contratual na primeira entrada. Usa um **horário contratual padrão único** editável na tela (o sistema não guarda horário contratual formal por funcionário). +9 testes (`tests/test_aej.py`)
  - **AEJ reconstituído** — não substitui um PTRP homologado; funcionários sem CPF são excluídos
- **OCR de folha de ponto por foto — ligado à UI** (`abas/registro_importacao.py`): o motor de OCR (`utils/ocr_ponto_melhorado.py`, easyocr) já existia e estava completo, mas nenhum entrypoint estava conectado a um botão alcançável — o feature ficava morto. Nova seção `_secao_ocr_foto()` em Registrar Ponto: seleciona o funcionário, faz upload de uma ou mais fotos, grava cada imagem em arquivo temporário, chama `processar_folha_ponto()`, agrega totais (lidos/salvos/duplicados) e invalida o cache. Mensagem amigável quando `easyocr` não está instalado. +4 testes (`tests/test_ocr_foto_wiring.py`)
- **Validação de Cadastro pré-obrigações** (`utils/validacao_cadastro.py`): nova aba (primeiro item de Obrigações Legais) que aponta quais funcionários estão sem os campos obrigatórios (CPF, PIS/PASEP, CBO, nascimento, admissão, CTPS, categoria eSocial) para gerar AFD, RAIS, GFIP, eSocial, DIRF e CAGED. Mostra prontidão por obrigação (barra %), pendências por funcionário (tabela filtrável + export CSV) e sinaliza se os dados da empresa não estão configurados, com atalho para o Wizard. `avaliar_linha()` é função pura testável
  - **Dados da empresa centralizados** (`utils/db_config.py`): `dados_empresa()` e `empresa_configurada()` — fonte única lida do `configuracoes` (gravado pelo Wizard)
  - +9 testes (`tests/test_validacao_cadastro.py`)
- **AFD — Arquivo-Fonte de Dados do ponto (Portaria 671/2021)** (`utils/afd.py`): nova aba em Obrigações Legais que exporta as marcações de ponto no leiaute legal do MTE (**versão 003, formato REP-A**). Reconstrói as batidas a partir dos registros consolidados por dia (`registros`) e das batidas individuais (`registros_app`); decompõe cada dia em entrada/almoço-ida/almoço-retorno/saída; gera NSR sequencial na exportação; CPF do empregado descriptografado via `decifrar_cpf`. Registros tipo 1 (cabeçalho), 2 (empregador), 5 (empregado), 3 (marcação) e 9 (trailer) com larguras de byte exatas do anexo; CRC-16/KERMIT nos tipos 1–5 (validado contra o exemplo oficial `"123456789"` → `2189`); codificação ISO-8859-1, terminador CR+LF; nome do arquivo `AFD{cnpj}REP_A.txt`
  - **AFD reconstituído** para conferência/fiscalização — não substitui um REP homologado quando legalmente exigido; funcionários sem CPF cadastrado são reportados e excluídos do arquivo
  - +10 testes (`tests/test_afd.py`)

### Corrigido
- **Portal — saldo de férias sempre vazio** (`utils/portal_colaborador.py`): `_ferias_do_funcionario` consultava `WHERE nome = ?`, mas a tabela `ferias` usa a coluna `nome_funcionario`; o try/except mascarava o erro e o saldo aparecia sempre vazio. Corrigido para a coluna real + colunas exibidas ajustadas (`periodo_numero`/`observacao`). Bug encontrado na verificação end-to-end com dados reais; +1 teste de regressão
- **OCR — download do modelo quebrava no Windows** (`utils/ocr_ponto_melhorado.py`): a barra de progresso do easyocr usa caractere de bloco (█) que levanta `UnicodeEncodeError` no console cp1252; adicionado `verbose=False` no `Reader`. Também blindado o log de processamento com `CREATE TABLE IF NOT EXISTS logs_processamento` antes do INSERT (a tabela podia não existir se o `OCRProcessor` falhasse antes de `criar_tabelas`). Verificado: pipeline OCR executa ponta-a-ponta

### Removido
- **Código morto de OCR** (auditoria de módulos): removidos `utils/integracao_ocr_kitagawa.py` (versão legada com `extrair_dados()` stub e retorno simulado) e `utils/interface_ocr_ponto.py` (UI tkinter com chamadas comentadas), ambos não roteados; e as funções mortas `processar_pasta_folhas()` e `processar_foto_ponto()` em `app.py` (nunca chamadas; a primeira referenciava função não importada). Import órfão `OCRConfig` removido de `app.py`; smoke tests dos módulos deletados removidos de `tests/test_ui_smoke.py`. O motor em uso (`ocr_ponto_melhorado.py`) permanece intacto

---

## 2026.26 (2026-06-30)
### Técnico
- **Split de 5 módulos grandes** (facade pattern — mesmo padrão de `banco_horas`, `cursos_nr`, `ocorrencias`): arquivos >900 linhas que misturavam lógica de banco com camada Streamlit foram divididos em pares lógica + UI:
  - `dashboard_alertas.py` (911 → 682) + `dashboard_alertas_ui.py` (259): `AlertaRH`, `GeradorAlertasRH` e `alertas_experiencia_vencendo` ficam no módulo lógico; 8 importadores (`funcionarios`, `health`, `notificacao_desktop`, `previsao_ml`, `relatorio_executivo`, `dashboard`, `home`, `home_v2`) não carregam mais Streamlit via dependência transitiva
  - `custo_equipe.py` (975 → 502) + `custo_equipe_ui.py` (510): coleta de dados por equipe e exportações Excel/PDF separadas da aba Plotly com KPIs e gráficos
  - `cracha.py` (994 → 785) + `cracha_ui.py` (241): geração PDF do crachá separada do fluxo de seleção/configuração Streamlit
  - `qrponto.py` (1051 → 719) + `qrponto_ui.py` (365): tokens HMAC, validação e registro separados do painel QR (`@st.fragment`) e da aba principal
  - `pcmso.py` (1063 → 557) + `pcmso_ui.py` (538): tabelas DB, cálculo de vigência e exportação Excel separados das seções de upload, funções e médico
- Todos os 4993 testes continuam passando (0 regressões)

---

## 2026.25 (2026-06-30)
### Adicionado
- **Pasta Digital → Google Drive** (`utils/storage_drive.py`, `utils/ficha_funcionario.py`, `utils/arquivo_digital.py`): botão "Criar pasta" cria `exports/funcionarios/{nome}` no Drive quando credenciais estão configuradas em `st.secrets`; botão "Abrir pasta" vira `st.link_button` abrindo diretamente a pasta no Google Drive; URL cacheada em `session_state` para não repetir chamada de API em cada rerun; fallback silencioso para filesystem local sem credenciais
  - Novas funções em `storage_drive.py`: `garantir_pasta_funcionario_drive(nome_san)` → folder_id; `url_pasta_funcionario_drive(nome_san)` → webViewLink

### Corrigido
- **Menu acordeão — recolhimento automático**: `st.expander` ignora `expanded=` após interação do usuário — gerador de sufixo invisível no label não era suficiente; substituído por `st.button` para headers de categoria com `_cats_open` em `session_state`; recolhimento ao trocar de categoria funciona de forma confiável (`app.py`)
- **`KeyError: 'utils.auth_core'` no Python 3.12**: `utils/auth.py` e `utils/auth_ui.py` faziam imports diretos sem try/except; adicionado `except (ImportError, KeyError)` (mesmo padrão aplicado anteriormente para `utils.download_utils` e `utils.db`)
- **Aba Ajuda — texto sumia ao rolar**: nav da esquerda (`col_nav`) estendia a página com muitos botões enquanto `col_conteudo` tinha container fixo de 650px; ambas as colunas agora em `st.container(height=650, border=True)` com scroll independente — página não precisa mais rolar
- **"Convocação Urgente" removido do sidebar**: item isolado era duplicata da sub-aba "Convocação de Urgência" dentro de WhatsApp (mesma função `aba_convocacao_urgencia()`); removido de `app.py` (_ROTAS), `menu_config.py` (lista + categoria) e `rbac.py` (permissões)
- **`kaleido==0.2.1`** fixado em `requirements.txt`; `kaleido>=0.2.1` puxava v1.3.0 incompatível com Plotly 5.24.1 (`fig.write_image()` quebrava no Streamlit Cloud)

---

## 2026.24 (2026-06-27)
### Corrigido
- **Race condition — `registros_app`**: `importar_do_sheets()` fazia INSERT antes de chamar `_garantir_tabela()`; adicionado `_garantir_tabela()` no início da função
- **Race condition — `transporte_nr31`**: `_criar_tabelas()` silenciada por try/except no import; `listar_veiculos()` e `alertas_vistoria_vencendo()` podiam falhar se migrações ainda não tivessem rodado; adicionado `_criar_tabelas()` defensivo no início de ambas
- **Race condition — `gerenciar_backups`**: `_historico_db()` fazia SELECT em `backup_history` sem garantir que a tabela existia; adicionado `CREATE TABLE IF NOT EXISTS backup_history (...)` antes do SELECT
- **UI duplicada — Convocação Urgente**: "Convocação Urgente" aparecia como item independente no menu (index 15 do `menu_ordem.json`) E como sub-aba em WhatsApp; removido do menu (90 itens agora); feature mantida como sub-aba em `abas/whatsapp.py`
- **UI duplicada — QR Ponto**: atalho na Home navegava para rota "QR Ponto" (standalone), porém existe apenas como sub-aba em "Registrar Ponto"; atalho alterado para destino "Registrar Ponto"

### Adicionado
- **+12 arquivos `.md` de ajuda** em `docs/ajuda/`: `Ficha_do_Funcionario.md`, `Onboarding.md`, `Transporte_Rural.md`, `Assistente_de_Folha.md`, `Calculadora_de_Rescisao.md`, `Ponto_App_Movel.md`, `CNAB_Retorno.md`, `RAIS.md`, `EFD_Reinf.md`, `Pesquisa_de_Clima.md`, `Configuracao_Inicial.md`, mais `Heatmap_Absenteismo.md` já existente
- **Central de Ajuda** (`abas/ajuda.py`): expandida de 87 → **99 seções** com novos grupos em Colaboradores, Financeiro, Ponto, Análise, Operacional, Obrigações Legais e Sistema

### Técnico
- **`estrutura do programa.txt`** atualizada: v2026.27, MIGRATION_VERSION 4.10, 90 itens de menu, 4993 testes, todos os novos módulos registrados (`banco_horas_ui`, `chatbot_rh_ui`, `setup_wizard`, `assistente_folha`, etc.)

---

## 2026.23 (2026-06-27)
### Técnico
- **Split `banco_horas.py`** (facade pattern): lógica DB + `_listar_funcionarios_ativos` + constantes permanecem em `banco_horas.py` (329 linhas); toda camada Streamlit movida para `utils/banco_horas_ui.py` (725 linhas); `aba_banco_horas()` em `banco_horas.py` é stub facade; `chatbot_rh.py` já tinha split concluído (`chatbot_rh_ui.py` 377 linhas)
- **Testes**: 4993 passed, 0 falhas após split

---

## 2026.22 (2026-06-27)
### Adicionado
- **Wizard de Configuração Inicial** (`utils/setup_wizard.py`): 3 passos guiados (Empresa → Jornada → Confirmar); persiste `empresa_nome`, `empresa_cnpj`, `empresa_endereco`, `jornada_padrao`, `horario_inicio/fim`, `intervalo_almoco_min` em `configuracoes`; `wizard_concluido()` detecta estado; rota "Configuração Inicial" no menu
- **Assistente de Lançamento de Folha** (`utils/assistente_folha.py`): agrega registros de ponto do mês (`apurar_ponto()`), calcula prévia completa (`calcular_previa()`) via `calcular_folha_funcionario()`, persiste em `folha_mensal` como rascunho (`lancar_folha()`); ajustes individuais por funcionário (periculosidade, insalubridade, VT, outros); rota "Assistente de Folha" no menu após "Folha Mensal"
- **Banner de setup no Início** (`abas/home_v2.py`): aparece para admin/rh quando `wizard_concluido() == False`; botão "Iniciar Configuração" navega direto para o wizard

### Corrigido
- **`contrato_pdf.py` — cursor fpdf2**: `multi_cell(0, 7, txt)` sem `new_x/new_y` explícitos deixava cursor na borda direita após cada linha; `FPDFException: Not enough horizontal space`; corrigido com `new_x="LMARGIN", new_y="NEXT"`
- **`contrato_pdf.py` — em-dash**: `—` em `_TIPOS_CONTRATO` e cláusulas causava `FPDFUnicodeEncodingException` (Helvetica core / latin-1); substituído por `-`
- **`backup.py` — contaminação de teste**: `_registrar_historico` abria banco de produção via `get_connection()` global; substituído por `sqlite3.connect(str(self.db_path))`; eliminou 13 erros de teardown
- **`health.py:210` — SQL injection**: `f"SELECT COUNT(*) FROM {tabela}"` sem validação; adicionado `_validar_identificador()` antes do execute

### Técnico
- **Migração 4.10**: índice `idx_hist_usuario` em `historico_alteracoes(usuario, timestamp|data_alteracao)`; detecta coluna via `PRAGMA table_info` (compatível com schema legado); `MIGRATION_VERSION = "4.10"`
- **BOM removido**: 19 arquivos Python com UTF-8 BOM corrigidos — `abas/dashboard.py`, `abas/ferias.py`, `abas/home.py`, `abas/registro.py`, `abas/relatorios.py`, `abas/whatsapp.py` e 13 em `utils/`
- **Testes**: `test_previsao_folha.py` (26), `test_pcmso.py` (24), `test_contrato_pdf.py` (24), `test_setup_wizard.py` (18), `test_assistente_folha.py` (18) — **+110 testes**; baseline atualizado para **4993 passando**

---

## 2026.21 (2026-06-25)
### Adicionado
- **Backup History** (`utils/gerenciar_backups.py`): aba reestruturada em 3 tabs — Histórico (lê `backup_history` do DB), Arquivos, Restaurar; métricas de backups realizados com tipo/tamanho/status
- **RBAC — Ativar/Desativar usuário** (`utils/rbac.py`): botões Desativar/Reativar com `_toggle_ativo()`; usuários inativos em expander separado; data de criação exibida por usuário
- **PWA universal**: `pwa.py` sempre tenta copiar `manifest.json` + ícones para `static/` e patchar `index.html`; `service worker` registrado via JS; Blob URL mantido como fallback em ambientes read-only (cloud)
- **Log backup manual**: `backup.py` registra entrada em `backup_history` após cada backup manual bem-sucedido

### Corrigido
- **QR Ponto — API FastAPI**: auto-iniciar porta 8001 junto com Streamlit; URL usa domínio público no Streamlit Cloud via `Host` header; fallback para Streamlit se FastAPI não responder
- **QR Ponto — celular**: `st.camera_input` removido da confirmação (travava); QR some automaticamente após scan; timer decrescente via JS puro (não dependia de rerun Streamlit)
- **QR Ponto — fuso**: batidas registradas em UTC-3 (Brasília), não UTC
- **Chatbot RH — folha_mensal**: colunas `nome_funcionario→funcionario`, `competencia→mes/ano`, `total_bruto/desconto/liquido→JSON parsing` corrigidas
- **fpdf2 deprecation**: `ln=True/False` substituído por `new_x/new_y` em toda base de PDFs
- **Tema — dark mode automático**: removido; tema sempre inicia como Claro; usuário controla via seletor manual

### Técnico
- **Migração 4.8**: garante tabelas ausentes em bancos cloud (`entrega_epi`, `solicitacoes_aprovacao`, `transporte_veiculos/viagens`) — schema idempotente
- **Migração 4.9**: tabela `backup_history` (arquivo, tipo, tamanho_bytes, status, usuario, criado_em) + 2 índices; `MIGRATION_VERSION = "4.9"`
- **SQLite PRAGMAs** (`db_core.py`): `synchronous=NORMAL`, `cache_size=-16000` (16 MB), `temp_store=MEMORY`, `ANALYZE` na primeira conexão por processo
- **data_layer cache**: TTL process-local em 8 funções de leitura (60–1800 s) + `clear_cache()`; `test_data_layer` isola cache entre testes
- Cobertura adicionada para 6 módulos críticos sem testes

---

## 2026.20 (2026-06-24)
### Adicionado
- **RAIS** (`utils/rais.py`): geração GDRAIS Genérico (tab-delimitado) + Excel de revisão
- **CNAB 240 Retorno** (`utils/cnab_retorno.py`): leitura e processamento de arquivo de retorno bancário
- **EFD-Reinf** (`utils/efd_reinf.py`): R-1000 (contribuinte), R-2010 (serviços tomados), R-9001 (fechamento)
- **Pesquisa de Clima** (`utils/pesquisa_clima.py`): NPS organizacional com ciclos, questões configuráveis e respostas anônimas
- **Google Sheets — integração de ponto**: leitura, importação e exportação de registros de ponto; auto-sync a cada 5 min + botão manual com reset de cache; push de funcionários e banco de horas para GAS
- **Horímetro** (`api/main.py`): campo `maquina`/`horimetro` no app de ponto; endpoint `GET /funcionarios/ativos` público; `registros_app` sincronizados ao ponto oficial com cálculo de horas normais/extras
- **OCR — Histórico de processamento**: `logs_processamento` gravados no DB; histórico exibido na UI de OCR
- **Status do Sistema**: movido do sidebar para aba dedicada "Saúde do Sistema"

### Técnico
- **Migração 4.6**: tabelas `pesquisa_clima`, `pesquisa_questoes`, `pesquisa_respostas` + 3 índices
- **Migração 4.7**: tabela `registros_app` (ponto móvel + horímetro: nome, tipo, maquina, horimetro, frente, origem) + 3 índices
- QR Ponto removido de `menu_ordem.json` — é sub-aba de Registrar Ponto (83 itens)

---

## 2026.19 (2026-06-23)
### Adicionado
- **e-Social S-1200** (`utils/esocial.py`): novo evento XML de remuneração mensal; estrutura `evtRemun/v01_00/ideEstab/ideVinculo/dmDev/infoPerApur/infoIRRF`; nova aba `tab_rem` na UI; download direto por funcionário/competência
- **CAT → e-Social**: botão "🏛️ XML S-2210 (e-Social)" no histórico de CAT navega para aba e-Social via `st.session_state["_navegar_para_aba"]`
- **Chatbot RH — 2 novas ferramentas**: `query_ocorrencias` (tipo/gravidade/data/status/descrição) e `query_epi` (JOIN `entrega_epi`+`epis`, destaca vencidos por `data_validade < hoje`)
- **Export Burnout + Retenção**: botões Excel/CSV/PDF adicionados em `burnout_detector.py` e `retencao_proativa.py`
- **Sidebar — badge aprovações pendentes**: contagem em azul HTML ao lado do item "Aprovações" atualizada a cada renderização
- **Sidebar — seção "🕐 Recentes"**: até 5 funcionários visitados recentemente (LIFO via `_func_recentes`); clique em "📁" na listagem registra o nome
- **Dashboard drill-down KPIs**: 6 botões `→ [Aba]` abaixo dos KPIs em `_kpis_dia()` navegam diretamente para Funcionários/Escala/Férias/Atestados/Banco de Horas/Folha Mensal
- **Transporte Rural** (`utils/transporte_nr31.py`): controle de frota NR-31 art. 28 — cadastro de veículos com vistoria obrigatória (6 meses), registro de viagens com multiselect de passageiros (validação de capacidade), semáforo de compliance; `alertas_vistoria_vencendo()` integrado ao dashboard
- **Organograma — download PNG**: botão "⬇️ Baixar PNG" via `fig.to_image("png", width=1400, height=700, scale=2)`
- **Alertas dashboard**: alerta EPI vencendo (CRÍTICA ≤30d, ALTA ≤90d) + alerta vistoria de veículo vencendo integrados ao `dashboard_alertas.py`

### Técnico
- **Migração 4.5**: tabelas `transporte_veiculos` (placa UNIQUE, tipo, capacidade, motorista, vistoria) + `transporte_viagens` (passageiros JSON, km_inicial/final, FK veículo) + 2 índices; `config.py` → `MIGRATION_VERSION = "4.5"`
- Menu: rota "Transporte Rural" em SST / Compliance; `menu_ordem.json` atualizado
- Baseline: **4796 passando, 0 falhas** (+68 vs versão anterior)

---

## 2026.18 (2026-06-22)
### Qualidade de código — classes PDF
- 9 classes PDF extraídas de dentro de funções para nível de módulo (regra: nunca definir classes dentro de funções):
  - `cursos_nr.py`: `_PDF` → `_CursosNrHistoricoPDF`
  - `escala_pdf.py`: `EscalaConsolidada` → `_EscalaConsolidadaPDF` (`n_funcs`, `ultimo_dia`)
  - `export_utils.py`: `_PDF` → `_ExportTabelaPDF` (`titulo`, `subtitulo`)
  - `exportacao_pdf.py`: `PDF` → `_ConsolidadoPDF` (`has_logo`, `logo_path`, `nome_mes`, `ano`)
  - `ocorrencias_pdf.py`: `PDF` → `_TermoOcorrenciaPDF`; `Boletinho` → `_BoletinhoPDF` (`logo_path`)
  - `ordem_servico.py`: `_PDF` → `_OrdemServicoPDF`; constantes `EMPRESA`/`CNPJ` → `_OS_EMPRESA`/`_OS_CNPJ` de módulo
  - `relatorio_executivo.py`: `_PDF` → `_RelatorioExecutivoPDF` (`empresa`, `mes`, `ano`); `_MESES` → `_MESES_NOMES`
  - `relatorios_espelho.py`: `_PDF` → `_EspelhoPDF`

### UX sidebar
- Botão `🏥 Saúde do Sistema` removido da seção "Ações do Sistema" (redundante com a aba dedicada no menu)

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.17 (2026-06-22)
### Corrigido
- **RBAC — 17 abas sem permissão**: perfil `rh_estrategico` ganhou acesso a 14 abas órfãs (QR Ponto, NR-31 Rural, Ferramentas Rastreáveis, Monitoramento de Calor, DDS, Convocação Urgente, Crachá, Importar Funcionários, Arquivo Digital, Histórico Salarial, Custo por Equipe, KPIs de RH, Retenção Proativa, Changelog); `rh_operacional` +10; `financeiro` +4; `operador` +1
- **menu_ordem.json encoding**: arquivo reescrito em UTF-8 puro — corrige encoding duplo que exibia caracteres incorretos nos nomes acentuados (ex: `FuncionÃ¡rios` → `Funcionários`); 84 → 83 itens (QR Ponto removido do menu lateral — é sub-aba de Registrar Ponto)
- Gerenciar Backups / Saúde do Sistema / Permissões RBAC mantidos bloqueados para perfis não-admin/gestor

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.16 (2026-06-22)
### Documentação — Central de Ajuda
- **16 novos arquivos docs/ajuda/**: Uniformes, Afastamentos, Advertencias, CAGED, CAT, PPP, Compliance_SST, NR31_Rural, Ferramentas_Rastreaveis, Monitoramento_Calor, DDS, Folha_Mensal, Tabelas_Legais, Permissoes_RBAC, Saude_do_Sistema, Changelog_Sistema
- **Login_e_Usuários.md** atualizado: tabela de 3 níveis → 6 perfis RBAC (admin, gestor, rh_estrategico, rh_operacional, financeiro, operador) com escopo de acesso por perfil
- **Permissoes_RBAC.md**: tabela completa módulo × perfil para todas as categorias (Colaboradores, Ponto, Financeiro, SST, Obrigações Legais, RH Estratégico, Análise, Sistema)
- **abas/ajuda.py**: 22 novas entradas — 88 seções mapeadas (era 71); grupos Colaboradores, Financeiro, RH, Operacional e Sistema expandidos

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.15 (2026-06-22)
### Adicionado
- **DDS — Diálogo Diário de Segurança** (`utils/dds.py`): registro obrigatório NR-31 art. 87; 14 temas sugeridos; multiselect de participantes por turno/frente/condutor; histórico filtrado por tema/data; evidência legal para fiscalização SRTE

### Corrigido (bugs produção)
- **retencao_proativa.py**: `calcular_scores()` não existe em `turnover_risco` → corrigido para `_coletar_features()` + `calcular_score_risco()`; `"score"` → `"score_risco"` na filtragem
- **importar.py** `aba_importar()`: `NameError: st` — `streamlit` não importado no escopo da função → `import streamlit as st` adicionado
- **ferramentas.py** `devolver_ferramenta()`: `UPDATE...ORDER BY...LIMIT` inválido no SQLite → subquery `WHERE id=(SELECT...ORDER BY...LIMIT 1)`
- **dirf.py**: CPF exibido sem formatação (ex: `12345678900`) na tabela e no PDF → `formatar_cpf()` aplicado

### Testes (78 novos → baseline 4728)
- `test_nr31.py`: 8 constantes (27 itens, 6 categorias, código facão) + 4 DB (idempotência, múltiplos turnos, observação, carregar inspeção)
- `test_wbgt.py`: fórmulas ISO 7243 (com/sem sol), limites NR-15 Quadro 3, avaliação OK/ALERTA/CRÍTICO, DB registro/listagem com data atual
- `test_dds.py`: temas, registro (JSON participantes, IDs incrementais, observações), listagem (limit, order, qtd_part)
- `test_ferramentas.py`: cadastro + UNIQUE, número upcase, entrega→Em uso, devolução→Disponível/Manutenção, histórico por funcionário, contar_por_status

### Técnico
- **Migração 4.4**: tabela `dds` + 2 índices; `config.py` → `MIGRATION_VERSION = "4.4"`
- Menu: DDS adicionado em SST / Compliance; 82 itens em `menu_ordem.json`
- Baseline: **4728 passando, 0 falhas**

---

## 2026.14 (2026-06-22)
### Adicionado — Pacote Campo / Cana-de-Açúcar
- **NR-31 Rural** (`utils/nr31.py`): checklist de conformidade NR-31 (Portaria MTE 86/2005) com 27 itens em 6 categorias (Água, Sanitários, Transporte, EPIs Rurais, Saúde, Segurança); registro diário por turno/frente/responsável; histórico colorido com % conformidade; alerta de não-conformes antes do turno
- **Ferramentas Rastreáveis** (`utils/ferramentas.py`): cadastro de facões e equipamentos cortantes com número gravado (exigência NR-31); vinculação ferramenta↔funcionário; entrega/devolução com condição; histórico completo; inventário por status (Disponível/Em uso/Em manutenção/Extraviado/Descartado)
- **Monitoramento de Calor WBGT** (`utils/wbgt.py`): registro diário de temperatura bulbo úmido/seco/globo; cálculo automático WBGT (ISO 7243); limites NR-15 Anexo 3 por regime de trabalho (Leve/Moderado/Pesado); regime recomendado de pausas; alertas OK/ALERTA/CRÍTICO; aba de referência com tabela NR-15 e fórmulas; registro essencial para defesa em ações trabalhistas

### Técnico
- **Migração 4.3**: 3 novas tabelas (`nr31_checklist`, `ferramentas`, `ferramentas_historico`, `monitoramento_calor`) + 8 índices; `config.py` → `MIGRATION_VERSION = "4.3"`
- Menu: 3 novas rotas em categoria "SST / Compliance"; 81 itens em `menu_ordem.json`
- Baseline: **4650 passando, 0 falhas**

---

## 2026.13 (2026-06-22)
### Corrigido
- **cnab.py**: `_data_cnab` definida duas vezes (linhas 40 e 233 com nomes de parâmetro distintos) — duplicata na linha 233 removida
- **provisoes.py**: lógica invertida no cálculo do 13º — `frac_mes=0` (funcionário novo) gerava `salario/12` em vez de 0; `frac_mes=12` dava mesmo resultado errado; corrigido com `meses_decimo = frac_mes if frac_mes > 0 else (12 if meses > 0 else 0)`
- **dirf.py**: WHERE tautológico `status != 'Ativo' OR status = 'Ativo'` (sempre TRUE) → `WHERE status = 'Ativo'`
- **gfip.py**: colunas `pis_pasep` e `categoria_esocial` sem `COALESCE` causavam crash em bancos sem migração 4.0 aplicada
- **folha_mensal.py + afastamentos.py**: `calcular_inss`/`calcular_irrf` importados de `constantes_trabalhistas` (módulo errado → stub de 9% flat); corrigido para `calculos_trabalhistas`; `calcular_irrf` retorna dict — extraído `irrf_result["irrf"]`
- **decimo_pdf.py**: classes `PDF` definidas dentro de funções (violação CLAUDE.md) — extraídas para `_RescisaoPDF` e `_DecimoPDF` em nível de módulo

### Deduplicação
- **FGTS_ALIQUOTA**: literais `* 0.08` substituídos por `* FGTS_ALIQUOTA` em `calculos_trabalhistas.py` (3 ocorrências), `chatbot_rh.py` e `dashboard_graficos.py`
- **chatbot_rh.py**: tabelas INSS/IRRF inline de 2024 (~15 linhas) removidas; usa `calculos_trabalhistas.calcular_inss/calcular_irrf` com extração do dict
- **decimo_pdf.py**: `_pdf_safe` e `_get_logo_path` locais removidos; importados de `utils/pdf_base`

### Limpeza
- **abas/home_v3.py** deletado (837 linhas, zero imports em produção, zero testes)
- **config/menu_ordem.json**: 33 rotas órfãs adicionadas (47 → 80 itens) — todos os módulos das sessões 9–10 agora acessíveis via menu

### Adicionado
- **Filtros rápidos — 5 telas**:
  - `funcionarios_listagem.py`: selectbox Função/Cargo na linha de filtros (junto com Status e Equipe)
  - `banco_horas.py` (Visão Geral): pills Positivo ▲ / Negativo ▼ / Zerado ◆ / Todos + Equipe + busca por nome
  - `ocorrencias_ui.py` (Consultar): filtros Gravidade (Baixa/Média/Alta/Info), Status (Ativo/Cumprido/Cancelado) e Responsável (texto)
  - `folha_mensal.py` (Histórico): filtros Ano e Status da folha (Aberto/Pago/Cancelado)
  - `ferias.py` (Listagem): selectbox Funcionário + pills Futuras / Em andamento / Passadas

### Técnico
- Baseline: **4650 passando, 0 falhas** (13 skipped, 4 xfailed pré-existentes)

---

## 2026.12 (2026-06-20)
### Corrigido
- **Sidebar mobile na web**: bloco `@media (max-width: 1024px)` era injetado em todos os ambientes, espremendo o conteúdo em coluna estreita no celular; agora só injetado quando `KITAGAWA_EXE=1` (launcher pywebview)
- **PWA na web**: `inicializar_pwa()` não tenta mais escrever no `static/` read-only do Streamlit Cloud; erro `Permission denied` eliminado
- **Threads sem contexto Streamlit**: `notificar_aniversarios` e `notificar_alertas_criticos` usavam `st.session_state` e `st.toast` em threads daemon — warnings `missing ScriptRunContext` eliminados; substituídos por flags de módulo
- **Backup no Streamlit Cloud**: backups eram perdidos ao reiniciar container; `backup_automatico_diario()` agora sincroniza para Google Drive quando `GDRIVE_*` secrets configurados

### Adicionado
- **PWA web via Blob URL**: `_injetar_manifest_web()` injeta `<link rel="manifest">` no `document.head` da página via Blob URL (mesmo origem, sem escrita em disco)
- **CNAB 240 no Fechamento de Mês**: nova aba "🏦 CNAB 240" gera remessa bancária para crédito de salários diretamente da tela de fechamento (BB, CEF, Bradesco, Itaú)
- **Testes ppp.py** (21 casos): cobertura completa das funções de DB e geração PDF do PPP
- **Testes recuperacao_emergencia.py** (20 casos): verificação de integridade, backup zip/db, restauração automática e diagnóstico completo

### Técnico
- `abas/configuracoes_tema.py`: `bloco_sidebar_fixa` calculado antes do `return`; condicionado a `os.environ.get("KITAGAWA_EXE")`
- `utils/pwa.py`: `_injetar_manifest_web()` via `st.components.v1.html` com Blob URL; early return em ambiente web sem KITAGAWA_EXE
- `utils/notificacao_desktop.py`: `_aniversarios_data_notificada: str` e `_alertas_criticos_notificados: bool` como flags de módulo
- `utils/backup.py`: `storage_drive.salvar(f"backups/{nome}", bytes)` chamado após backup bem-sucedido quando `_modo_drive()` ativo
- `utils/fechamento_mes.py`: 3ª aba com `gerar_cnab240()` lendo `salario_base/agencia_banco/conta_banco/banco_codigo` do banco
- Baseline: **4695 passando, 0 falhas**

---

## 2026.11 (2026-06-20)
### Adicionado
- **Cobertura de testes — infraestrutura e negócio**: 10 novos arquivos de teste cobrindo módulos de cálculo, utilitários e CRUD
- **205 novos casos de teste** — baseline: 4654 passando, 0 falhas

### Técnico
- `test_folha_mensal.py`: `calcular_folha_funcionario` — HE50/100, periculosidade 30%, insalubridade (mínimo/médio/máximo), desconto falta, VT teto 6%, FGTS 8%, líquido
- `test_constantes_trabalhistas.py`: FAIXAS_INSS (4 faixas), FAIXAS_IRRF (5 faixas), `faixas_inss_vigentes()`, `faixas_irrf_vigentes()`, `salario_minimo_vigente()`
- `test_turnover_calculos.py`: `calcular_headcount_mensal`, `calcular_distribuicao_motivos`, `calcular_por_equipe` (custo × fator reposição), `calcular_kpis`
- `test_quota_social.py`: `_pct_pcd_obrigatorio` (5 faixas Lei 8.213/91) + `calcular_quotas` com DB mock
- `test_simulador_reajuste.py`: `calcular_impacto` — reajuste positivo/negativo/zero, não muta original
- `test_uploads_nomes.py`: `_sanitizar`, `gerar_nome_aso/folha_ponto/guia_fgts/ordem_servico/periodico/cnh` (7 funções puras)
- `test_relatorios_calculos.py`: `calcular_metricas_presenca`, `converter_str_para_time` (NaN/None/FOLGA), `aplicar_ferias_no_ponto`
- `test_migrations_runner.py`: `_versao_tuple`, `obter_versao_banco`, `listar_migracoes_pendentes`, validação de sequência crescente
- `test_onboarding.py`: CRUD completo com DB mock — `criar_checklist` (TEMPLATES), `atualizar_tarefa`, `adicionar_tarefa`, `deletar_tarefas_funcionario`
- `test_sucessao.py`: `salvar_entrada` (upsert via INSERT OR REPLACE), `listar_plano`, `remover_entrada` — DB mock com UNIQUE constraint

---

## 2026.10 (2026-06-20)
### Adicionado
- **Cobertura de testes expandida**: 10 novos arquivos de teste cobrindo lógica de negócio crítica — RBAC, provisões CLT, jornada 12x36, nine-box, PDI, avaliação 360°, heatmap absenteísmo, NLP offline, CAGED formatação, CAT
- **181 novos casos de teste** — baseline: 4449 passando, 0 falhas

### Técnico
- `test_rbac.py`: `pode_acessar`, `eh_admin`, `perfil_efetivo`, `label_perfil` — todos os 6 perfis testados
- `test_provisoes.py`: `calcular_provisoes_funcionario` — FGTS, multa 40%, férias proporcionais, 13º, arredondamento 2 casas
- `test_jornada_12x36.py`: `gerar_escala_12x36` (colunas, horas, dias do mês) + `validar_escala_12x36` (alertas CLT 180h e 36h mínimo)
- `test_nine_box.py`: `_escala_3` (limites exatos 1/2/3) + `coletar_nine_box` (DB mock)
- `test_pdi.py`: CRUD completo — `criar_pdi`, `adicionar_acao`, `atualizar_status_acao`, `listar_pdis`, `listar_acoes`
- `test_avaliacao_desempenho.py`: `criar_ciclo`, `salvar_resposta` (nota_geral calculada, upsert), `resultado_ciclo`, `listar_ciclos`
- `test_heatmap_absenteismo.py`: `montar_heatmap` — percentuais 0%/50%/100%, pivot shape, NaN ausentes
- `test_ocorrencias_nlp.py`: tier offline `_classificar_regras` — 9 categorias + fallback + case insensitive
- `test_caged.py`: 7 funções puras de formatação CAGED (salário 12 chars, CPF/PIS 11 chars, nome 40 chars uppercase sem acento, data DDMMAAAA, CBO, tipo emprego)
- `test_cat.py`: `registrar_cat`, `listar_cats` (filtros), `obter_cat`, `atualizar_status_cat` (DB mock)

---

## 2026.9 (2026-06-20)
### Adicionado
- **PWA instalável**: sistema agora pode ser instalado como app no Chrome/Edge via botão "Instalar"
- Ícone 192×192 (any) e 512×512 (any + maskable com padding 20% para Android)
- Funciona em modo servidor (`KITAGAWA.exe --servidor`) e dev local

### Técnico
- `pwa/manifest.json`: display `standalone`, theme `#1e5099`, lang `pt-BR`, 3 ícones
- `pwa/icon-192.png`, `pwa/icon-512.png`, `pwa/icon-512-maskable.png`: gerados via PIL do logo original
- `utils/pwa.py`: `inicializar_pwa()` — copia `pwa/*` para `streamlit/static/`, patcha `index.html` com `<link rel="manifest">` + `<meta theme-color>` + `<link apple-touch-icon>`; idempotente (só opera se arquivo ausente ou mais novo); suporte a PyInstaller `_MEIPASS`
- `app.py`: chama `inicializar_pwa()` no início de `main()` via try/except com fallback flat-import

---

## 2026.8 (2026-06-20)
### Adicionado
- **9 arquivos de teste P0** cobrindo módulos sem cobertura: aprovação, benefícios, export_utils, gestão de contratos, cargos e salários, agenda de exames, advertências, afastamentos, organograma
- 157 novos casos de teste — baseline: 4268 passando, 0 falhas

### Corrigido
- `utils/export_utils.py`: `exportar_pdf_tabela()` retornava `ZeroDivisionError` ao receber DataFrame sem colunas — adicionado early return `if not cols: return None`
- `utils/epi_pdf.py`: classe `PDF(FPDF)` definida dentro de função — extraída para nível de módulo como `_EpiPDF` (regra: nunca definir classes dentro de funções)

---

## 2026.7 (2026-06-20)
### Adicionado
- **Audit trail completo**: alterações em funcionários, EPI, aprovações e entregas agora são registradas automaticamente na Auditoria
- **Validação de PIS/PASEP**: dígito verificador validado antes de salvar
- **Validação de CNPJ**: dígitos verificadores com algoritmo oficial
- **Export multi-formato**: todos os relatórios agora oferecem botões Excel, CSV e PDF
- **RBAC — nível Admin**: novo perfil `admin` acima de `gestor`, com acesso completo incluindo usuários e sistema
- **Mobile responsivo**: CSS adaptativo para telas até 640px — toque mínimo 44px, inputs sem zoom, tabelas com scroll horizontal
- **Saúde do Sistema**: tela dedicada acessível pelo menu (categoria Sistema)
- **Changelog**: esta tela — histórico de versões do sistema

### Técnico
- `utils/export_utils.py`: helper `botoes_exportar(df, nome, key_prefix)` reutilizável
- `utils/cpf_cripto.py`: funções `validar_pis()` e `validar_cnpj()` adicionadas
- `utils/rbac.py`: perfil `admin` + função `eh_admin()`
- `utils/auth_core.py`: `NIVEIS` inclui `"admin"`; fallback `nivel_acesso` reconhece `admin`
- Testes P0: `test_esocial.py` (26), `test_cnab.py` (20), `test_dirf.py` (26), `test_gfip.py` (22) — 94 testes novos

---

## 2026.6 (2026-06-17 / Sessão 10)
- Tela inicial redesenhada (`home_v2.py`) com KPI bar, 5 grupos de atalhos e clima
- 9 módulos órfãos registrados no menu (QR Ponto, Custo por Equipe, KPIs RH, Crachá etc.)
- 28 novos arquivos de ajuda em `docs/ajuda/`
- Baseline: 3912 testes passando

## 2026.5 (2026-06-17 / Sessão 9)
- Migração 4.0: 13 tabelas novas (PDI, 9-Box, CNAB, e-Social, GFIP, DIRF etc.)
- Novos módulos: simulador de reajuste, provisões, turnover, sucessão, heatmap absenteísmo, jornada 12x36, contrato PDF, e-Social XML, DIRF, GFIP/SEFIP, CNAB 240, cotas sociais, cargos e salários, avaliação 360°, PDI, 9-box, gestão de contratos, agenda de exames, benefícios VT/VA, previsão de folha, relatório executivo

## 2026.4 (2026-06-16 / Sessão 8)
- Onboarding automático ao cadastrar funcionário
- Auto-rescisão: banner com link direto ao salvar status "Demitido"
- Alertas de férias vencidas (+330 dias)
- Favoritos no menu (até 5 itens)
- Tour guiado de 5 passos

## 2026.3 (2026-06-15 / Sessão 7)
- Migração 3.9: tabela `solicitacoes_aprovacao` + `gestor_direto`
- Módulo de aprovações (férias, hora extra, abono, troca de escala)
- Organograma interativo: treemap, sunburst, gestor
- Sidebar redesenhado com grupos/categorias
- 4 novos temas: Solarized, Oceano, Pôr do Sol, Midnight

## 2026.2 (2026-06-14 / Sessão 6)
- Integração Groq (LLM gratuito) como 4° tier do chatbot e analytics
- `utils/llm_local.py`: `chamar_groq()`, `verificar_groq()`, `buscar_web()`
- Bug fixes: importar_relatorio_fgts.py (TypeError), dashboard_alertas.py (meses negativos)

## 2026.1 (2026-06-13 / Sessões 1–5)
- Auditoria de profissionalismo completa (FASE 1–5)
- FastAPI REST (`api/main.py`) com X-API-Key e 7 endpoints
- Chatbot RH com tool calling multi-turn
- Migração 3.7: 6 índices de performance
- Migração 3.8: uniformes (catálogo + entregas)
- Launcher standalone (PyInstaller) com modo servidor
- Baseline: 3834 testes passando

## 2026.0 (Primeiro commit)
- Estrutura inicial do sistema com ponto eletrônico, funcionários, escala, banco de horas, férias, atestados, EPIs, ocorrências, relatórios básicos
