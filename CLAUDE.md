# CLAUDE.md — Sistema Kitagawa

Regras de comportamento para este projeto. Leia antes de qualquer implementação.

---

## 1. Pensar antes de codar

**Não assuma. Não esconda confusão. Exponha tradeoffs.**

- Declare assunções explicitamente. Se incerto, pergunte.
- Se há múltiplas interpretações, apresente-as — não escolha em silêncio.
- Se existe uma abordagem mais simples, diga. Questione quando necessário.
- Se algo não está claro, pare. Nomeie o que está confuso. Pergunte.

## 2. Simplicidade primeiro

**Mínimo de código que resolve o problema. Nada especulativo.**

- Nenhuma feature além do que foi pedido.
- Nenhuma abstração para código de uso único.
- Nenhuma "flexibilidade" que não foi solicitada.
- Nenhum tratamento de erro para cenários impossíveis.
- Se você escreveu 200 linhas e poderia ser 50, reescreva.

## 3. Mudanças cirúrgicas

**Toque apenas o necessário. Limpe apenas a própria bagunça.**

- Não "melhore" código adjacente, comentários ou formatação.
- Não refatore coisas que não estão quebradas.
- Mantenha o estilo existente, mesmo que você faria diferente.
- Se notar código morto não relacionado, mencione — não delete.
- Remova apenas imports/variáveis que AS SUAS mudanças tornaram desnecessários.

## 4. Execução orientada a objetivos

**Defina critérios de sucesso. Execute até verificar.**

Para tarefas de múltiplos passos, declare um plano breve:
```
1. [Passo] → verificar: [checagem]
2. [Passo] → verificar: [checagem]
```
Após cada mudança significativa: `pytest tests/ --tb=short -q`.

---

## Stack técnica

| Item | Valor |
|------|-------|
| Framework UI | Streamlit **1.40.0** |
| Banco | SQLite com WAL mode |
| Conexão DB | `get_connection()` de `utils/db.py` (context manager) |
| Python | 3.11+ |
| Testes | pytest — baseline **0 falhas / 4111 passando** |
| Versão migrations | `4.2` — definida em `config.py` como `MIGRATION_VERSION` |

---

## Regras do banco de dados

- **Coluna de salário**: `salario_base` (nunca `salario` — não existe em produção).
  Sempre use `COALESCE(salario_base, 0)` em queries.
- Schema versionado via tabela `schema_version` em `migrations.py`.
- `migrations.py` é **monolítico por design** — nunca divida.
- Flag `_migracoes_executadas` em `migrations.py` impede re-execução.
- **Migração 3.7** (2026-06-13): 6 índices de performance adicionados via `migrar_para_3_7()`.
- **Migração 3.8** (2026-06-13): tabelas de uniformes adicionadas via `migrar_para_3_8()` — `catalogo_uniformes` (id, nome, tipo, tamanho, cor, custo, ativo) e `entrega_uniforme` (id, funcionario_nome, uniforme_id, data_entrega, quantidade, condicao, observacoes). Ao criar nova migração, incrementar `MIGRATION_VERSION` e `SCHEMA_VERSION` em `config.py`.
- **Migração 3.9** (2026-06-15): fluxo de aprovação adicionado via `migrar_para_3_9()` — tabela `solicitacoes_aprovacao` (id, tipo, funcionario, gestor, status, dados_json, observacao, criado_em, resolvido_em) + coluna `gestor_direto TEXT` em `funcionarios`. Tipos: `ferias|hora_extra|abono_falta|troca_escala`. Status: `pendente|aprovado|rejeitado`. 3 índices: `idx_aprov_status`, `idx_aprov_funcionario`, `idx_aprov_gestor`.
- **Identificadores SQL**: `_validar_identificador()` em `utils/db.py` protege `PRAGMA table_info` e `ALTER TABLE ADD COLUMN` de injeção via concatenação. Nunca concatenar nomes de tabela/coluna sem passar por essa função. Tipos SQL válidos: `_TIPOS_SQL_VALIDOS` (frozenset).
- **PRAGMA foreign_keys**: ativado em `get_connection()` de `db_core.py`. FKs são enforçadas em toda conexão nova.
- **Backfill transacional**: `migrar_banco()` usa `SAVEPOINT _backfill` — rollback atômico se qualquer UPDATE do backfill falhar.

## Regras de imports

Todo import de `utils.*` em módulos de produção deve usar o padrão try/except:

```python
try:
    from utils.modulo import funcao
except ImportError:
    from modulo import funcao
```

## Regras do Streamlit 1.40.0

APIs que **NÃO existem** nesta versão — não use:
- `st.button(width=...)` / `st.download_button(width=...)` — use `use_container_width=True`
- `st.dataframe(width='stretch')` — use `use_container_width=True`
- `st.columns(gap=...)` com valores inválidos
- `st.html(unsafe_allow_javascript=True)` — parâmetro não existe; use `st.components.v1.html(html, height=0)` (roda em iframe → JS deve usar `window.parent.location` em vez de `window.location`)
- `st.text_area(height=N)` com `N < 68` — mínimo é 68px; usar valor menor levanta `StreamlitAPIException`
- Expanders aninhados dentro de outros expanders (`StreamlitAPIException: Expanders may not be nested`); substituir o inner por `st.markdown("**título**")`

## Regras de testes

- **Nunca quebre testes que já passavam.** Se uma mudança quebrar um teste, corrija antes de prosseguir.
- O baseline é **0 falhas / 4111 passando** — qualquer saída com falhas é regressão. Os 27 `ERROR at teardown`, 13 `skipped` e 4 `xfailed` são pré-existentes e não são regressões.
- Quando um teste usa `_src()` para ler o fonte de um módulo e o módulo foi dividido em `*_ui.py`, atualize `_src()` para incluir ambos os arquivos.
- `_resolve_src()` nos testes deve buscar em `utils/` e `abas/` além da raiz — arquivos de produção vivem em subdirs.
- `sincronizar_funcionarios_ponto` só existe no `sys.modules` com nome flat (nunca como `utils.sincronizar_funcionarios_ponto`). Monkeypatch deve usar `import sincronizar_funcionarios_ponto as _m; monkeypatch.setattr(_m, "get_connection", ...)` — nunca a string `"utils.sincronizar_funcionarios_ponto.get_connection"`.

---

## Arquitetura — Padrões estabelecidos

### Facade pattern (lazy import)

Módulos grandes com UI pesada são divididos em:
- `modulo.py` — constantes, lógica de DB, funções públicas puras + **stub facade**
- `modulo_ui.py` — toda a camada Streamlit (widgets, seções, `aba_*`)

O stub em `modulo.py`:
```python
def aba_exemplo() -> None:
    """Facade — implementação em utils/modulo_ui.py."""
    try:
        from utils.modulo_ui import aba_exemplo as _fn
    except ImportError:
        from modulo_ui import aba_exemplo as _fn
    _fn()
```

**Módulos já divididos (não redivida):**

| Original | UI extraída | O que ficou no original |
|----------|-------------|------------------------|
| `uploads_manager.py` | `ficha_funcionario.py` | Tudo exceto `widget_ficha_funcionario` e `widget_painel_360` |
| `cursos_nr.py` | `cursos_nr_ui.py` | Constantes + DB helpers + `alertas_cursos_nr` |
| `ocorrencias.py` | `ocorrencias_ui.py` | Re-exports de `ocorrencias_db`/`ocorrencias_pdf` + stub |

### Cache de queries

Use `@st.cache_data(ttl=N, show_spinner=False)` para funções que só leem o banco:

```python
@st.cache_data(ttl=120, show_spinner=False)
def listar_treinamentos(...) -> pd.DataFrame:
    ...
```

TTLs recomendados:
- Dados que mudam frequentemente (registros do dia): **60–120s**
- Dados de cadastro (funcionários, EPIs): **300s**
- Dados climáticos / externos: **1800s**

**Funções já com cache — não adicione duplicado:**
- `_contar_alertas_criticos()` em `app.py` → ttl=300
- `get_ip()` em `app.py` → ttl=300
- `_buscar_clima()` em `abas/dashboard.py` → ttl=1800
- `_aniversariantes_mes()` em `abas/dashboard.py` → ttl=300
- `listar_treinamentos()` em `utils/cursos_nr.py` → ttl=120
- `listar_nomes_funcionarios_ativos()` em `utils/cache.py` → ttl=300
- Múltiplas funções em `abas/dashboard_dados.py`

### Padrão `_exibir_erro`

Todo módulo que realiza IO (banco, arquivos, PDF) deve importar o helper com fallback inline:

```python
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
```

Chamada: `_exibir_erro(e, ctx="salvar o funcionário")`.  
Quando o `except` não captura a exceção (ex: `pcmso.py` com try interno), use mensagem específica + "Verifique os logs do sistema."

### Confirmação de ação destrutiva

Padrão obrigatório para qualquer deleção permanente:

```python
st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
confirmar = st.checkbox("Confirmar exclusão ...", key="chave_unica_conf")
if st.button("🗑️ Remover", key="chave_unica_btn", type="secondary", disabled=not confirmar):
    # executar deleção
```

O botão fica desabilitado até o checkbox ser marcado — elimina clique acidental.

### Classe `_KitagawaPDF`

PDFs de relatórios usam `_KitagawaPDF.criar()` em `utils/cursos_nr.py` como fábrica FPDF com cabeçalho e rodapé padrão Kitagawa. Ao criar novos PDFs no módulo, use este factory em vez de subclassear FPDF diretamente. Padrão geral: nunca definir classes dentro de funções — move para nível de módulo com prefixo `_`.

### Módulos que NÃO devem ser divididos

- `app.py` — já usa `_lazy()` pattern internamente
- `utils/migrations.py` — monolítico por design, cada migração é autocontida

---

## Estrutura de arquivos relevante

```
programa/
├── app.py                      # Entrada principal; usa _lazy() para carregar abas
├── config.py                   # Configurações centralizadas
├── api/
│   ├── main.py                 # FastAPI REST API (port 8001, X-API-Key auth)
│   └── run.py                  # uvicorn startup helper
├── abas/
│   ├── dashboard.py            # Inclui _aniversariantes_mes() cacheada
│   ├── dashboard_dados.py      # Múltiplas queries cacheadas
│   ├── compliance.py           # Dashboard SST/compliance
│   └── rescisao.py             # Calculadora de rescisão
└── utils/
    ├── db.py                   # get_connection() — única forma de acessar SQLite
    ├── migrations.py           # Schema + migrações (monolítico)
    ├── cache.py                # get_funcionarios_cached(), listar_nomes_funcionarios_ativos(), invalidar()
    ├── uploads_manager.py      # Stubs: widget_ficha_funcionario, widget_painel_360
    ├── ficha_funcionario.py    # UI: ficha digital + painel 360° do funcionário
    ├── cursos_nr.py            # DB/lógica NR + stub aba_cursos_nr
    ├── cursos_nr_ui.py         # UI: seções e aba de cursos NR
    ├── ocorrencias.py          # Re-exports + stub aba_ocorrencias
    ├── ocorrencias_db.py       # Constantes, schema, helpers de banco
    ├── ocorrencias_pdf.py      # Geração de PDFs de ocorrências
    ├── ocorrencias_ui.py       # UI: seções e aba de ocorrências
    ├── uniformes.py            # Controle de uniformes (catálogo + entregas)
    ├── aprovacao.py            # Fluxo de aprovação: criar_solicitacao(), listar_solicitacoes(), resolver_solicitacao(), aba_aprovacoes()
    ├── organograma.py          # Organograma: treemap/sunburst/gestor via Plotly — aba_organograma()
    ├── chatbot_rh.py           # RAG chatbot + tool calling (7 ferramentas: ponto, banco_horas, férias, alertas, holerite, benefícios, funcionarios)
    ├── llm_local.py            # Backend LLM gratuito: chamar_groq(), verificar_groq(), buscar_web()
    ├── ocorrencias_nlp.py      # NLP classificação: classificar_ocorrencia() — 3 tiers: Claude → Groq → regras
    ├── relatorio_executivo.py  # Dashboard executivo PDF: gerar_relatorio_executivo_pdf() — KPIs, headcount, folha, alertas
    ├── previsao_folha.py       # ML previsão de folha: prever_proximos_meses() — Ridge Regression
    ├── beneficios.py           # VT/VA/VR: calcular_vt_funcionario(), calcular_beneficios_folha() — desconto 6% legal
    ├── simulador_reajuste.py   # Simulador reajuste salarial em lote
    ├── provisoes.py            # Provisões automáticas (13º, férias, rescisão)
    ├── turnover_risco.py       # Predição de risco de turnover por funcionário (score 0-100)
    ├── sucessao.py             # Planejamento de sucessão — tabela plano_sucessao
    ├── heatmap_absenteismo.py  # Mapa de calor de absenteísmo por dia/semana
    ├── jornada_12x36.py        # Controle de jornada 12x36 com validação CLT
    ├── contrato_pdf.py         # Geração de contratos CLT em PDF (4 tipos)
    ├── esocial.py              # e-Social XML: S-2200 (admissão), S-2299 (demissão) — versão S-1.3
    ├── dirf.py                 # DIRF — informe de rendimentos anual com IRRF/INSS
    ├── gfip.py                 # GFIP/SEFIP — guia FGTS + INSS patronal + arquivo SEF
    ├── cnab.py                 # CNAB 240 — arquivo bancário de pagamento (BB, CEF, Bradesco, Itaú)
    ├── quota_social.py         # Cotas PCD (Lei 8.213/91) + aprendiz (Lei 10.097/00)
    ├── cargos_salarios.py      # Plano de cargos e salários com compa-ratio
    ├── avaliacao_desempenho.py # Avaliação 360° com ciclos configuráveis
    ├── pdi.py                  # PDI — Plano de Desenvolvimento Individual com ações
    ├── nine_box.py             # 9-Box matrix (potencial × desempenho)
    ├── gestao_contratos.py     # Gestão de contratos com alertas 30/60/90 dias
    └── agenda_exames.py        # Agenda de exames ocupacionais ASO + WhatsApp + geração automática
```

---

## Última auditoria de profissionalismo

**Data:** 2026-06-20  
**Estado:** FASE 2 (código), FASE 3 (DB), FASE 4 (UI) e FASE 5 (features + testes) concluídas.

**Sessão 1 (auditoria base):**
- Docstrings completas e type hints adicionados nos módulos principais
- `listar_nomes_funcionarios_ativos()` centralizado em `cache.py`
- `_KitagawaPDF` extraído para nível de módulo em `cursos_nr.py`
- Migração 3.7: 6 índices de performance
- `_exibir_erro` com fallback inline padronizado em todos os módulos de IO
- Confirmação de checkbox antes de deleção em `historico_salarial.py`

**Sessão 2 (features):**
- `api/main.py` + `api/run.py`: FastAPI REST API (autenticação X-API-Key, 7 endpoints)
- `utils/chatbot_rh.py`: tool calling multi-turn (5 ferramentas, max 5 iterações)
- `utils/importar.py`: wizard de importação com preview/validação (`secao_wizard_importar`)
- `utils/uniformes.py` + migração 3.8: controle de uniformes (catálogo + entregas)
- `abas/rescisao.py`: calculadora de rescisão (FGTS, aviso, férias, 13º proporcional)
- `abas/compliance.py`: dashboard SST/compliance (NRs, EPIs, CNH, atestados)
- `abas/escala.py`: escala automática por IA (`gerar_escala_automatica`)
- Carta ponto PDF com espelho de ponto

**Sessão 3 (correção de 54 falhas → 0):**
- `_resolve_src()` em 5 arquivos de teste: busca adicionada em `utils/` e `abas/`
- `_src()` em `test_ui_logica_pura.py::TestConfiguracoesTema`: mesma correção
- `TestArquivosMdExistem` / `TestConteudoMd`: busca em `docs/ajuda/`
- `utils/capslock_detector.py`: `_SESSION_KEY = "_kit_capslock_ativo"` adicionado
- `test_smoke_modulos_restantes.py::TestSmokeApp._APP`: path hardcoded Linux → pathlib
- `test_sincronizar_capslock_ajuda.py::_patch()`: monkeypatch direto no objeto de módulo flat
- `utils/auth_core.py`: 3× `st.html(unsafe_allow_javascript=True)` → `st.components.v1.html(height=0)`
- `app.py`: 2× `st.html(unsafe_allow_javascript=True)` → `_stcv1.html(height=0)` + import `_stcv1`

**Sessão 4 (hardening profissional — 2026-06-13):**
- Streamlit 1.40.0: `width='stretch'/'content'` → `use_container_width=True` em 21 arquivos (`download_utils.py` também corrigido para não usar `width=`)
- Streamlit 1.40.0: `st.text_area(height=60)` → `height=68` em `pcmso.py` (mínimo 68px)
- Streamlit 1.40.0: expanders aninhados removidos em `analytics_ia.py` e `analytics_ia_avancado.py`
- `utils/db_core.py`: `PRAGMA foreign_keys = ON` adicionado; `_obter_db_path()` determinístico com log
- `utils/auth_core.py`: `time.time() > exp` → `>=`; IP fallback `"desconhecido"` → `"0.0.0.0"`; `conn.close()` movido para bloco `finally`; mínimo secret key 16 → **32 chars** (com warning se menor)
- `utils/db.py`: `_validar_identificador()` + `_IDENT_RE` + `_TIPOS_SQL_VALIDOS` — defesa contra SQL injection via identificadores concatenados; SAVEPOINT `_backfill` para rollback atômico
- `api/main.py`: CORS corrigido (`allow_credentials` só quando origins explícitas via `KITAGAWA_CORS_ORIGINS`); middleware de log de requests com timing + headers `X-Request-ID`/`X-Response-Time`; startup warning quando API key é padrão; `_validar_nome()` aplicado em `/ponto`, `/banco_horas`, `/ferias`; null check em `_row_to_dict()`
- 5 novos arquivos de teste (~68 testes): `test_uniformes.py`, `test_compliance_rescisao.py`, `test_db_core.py`, `test_api_main.py`, `test_relatorios_turnover_calculos.py`
- Baseline final: **3832 passando, 0 falhas**

**Sessão 5 (standalone + modo servidor — 2026-06-13):**
- `launcher.py`: Streamlit roda **in-process em thread daemon** (`iniciar_streamlit_thread`). Elimina dependência de `python.exe` externo — `_internal/` do PyInstaller já embute o runtime completo. Branch `streamlit_worker` removido do `__main__`.
- `launcher.py`: `main_servidor()` + `_obter_ip_local()` + `_registrar_startup_windows()` adicionados. Uso: `KITAGAWA.exe --servidor [--startup]`.
- `KITAGAWA.spec`: hiddenimports adicionados: `streamlit.web.bootstrap`, `streamlit.runtime.*`, `winreg`.
- `KITAGAWA_INSTALLER.nsi`: seção Python/pip **removida** (cliente não instala nada). Atalho "Kitagawa Servidor" adicionado ao menu Iniciar. Uninstall remove startup HKCU.
- `GERAR_EXE.bat`: gera `iniciar_servidor.bat` automaticamente no final do build.
- Novo `iniciar_servidor.bat`: atalho direto para `KITAGAWA.exe --servidor`.

**Sessão 6 (Groq + auditoria de bugs — 2026-06-14):**
- `utils/llm_local.py` criado: `chamar_groq()` + `verificar_groq()` + `buscar_web()` (DuckDuckGo, sem API key)
- `utils/chatbot_rh.py`: 4º tier adicionado (`_chamar_groq_rh()`); badge 🚀 Groq quando responde via Groq
- `utils/analytics_ia.py`: fallback Groq em `_prever_faltas_ia()` quando sem ANTHROPIC_API_KEY
- `requirements.txt`: `duckduckgo-search>=6.0` adicionado
- `.streamlit/secrets.toml`: template `GROQ_API_KEY` adicionado (obter em console.groq.com)
- Bug fix: `utils/importar_relatorio_fgts.py` linha 172 — TypeError SQL (vírgula extra em f-string)
- Bug fix: `utils/dashboard_alertas.py` — mensagem com meses negativos (total_meses=11 → 'há -1 meses')
- Import fix: 6 arquivos `abas/` convertidos para padrão try/except: `ajuda.py`, `configuracoes.py`, `configuracoes_tema.py`, `dashboard_dados.py`, `dashboard_graficos.py`, `relatorios_extra.py`
- Auditoria alertas vencimentos: CNH/EPI/NR/ASO todos 30d crítico / 90d atenção — correto per NR-7
- Baseline: **3831 passando, 0 falhas** (1 passou→skipped, pré-existente)

**Sessão 7 (UI redesign + fluxo de aprovação + organograma — 2026-06-15):**
- `abas/home.py`, `abas/registro.py`, `abas/whatsapp.py`: `cabecalho_pagina()` aplicado nas 3 telas restantes
- `utils/menu_config.py`: sidebar redesenhado — `ABAS_CATEGORIAS` + `CATEGORIAS_MENU` + `construir_menu_agrupado()`; 3 itens faltando adicionados (Uniformes, Calculadora de Rescisão, Compliance SST)
- `config/menu_ordem.json`: 37 itens; Aprovações e Organograma adicionados; "Vencimentos" (orphaned) removido
- `app.py`: sidebar nativo com `st.expander()` + `st.button()` (substituiu `streamlit_option_menu`); seleção via `st.session_state["_menu_escolha"]`; busca/filtro inline; `_ROTAS` com Aprovações e Organograma lazy-loaded
- `abas/configuracoes_tema.py` + `abas/config_secoes.py`: 4 novos temas — ☕ Solarized, 🌊 Oceano, 🌅 Pôr do Sol, 🖤 Midnight; layout 4 temas/linha (2 linhas)
- `utils/ui_estilo.py`: `_STATUS_POR_TEMA` expandido para 8 temas
- `utils/migrations.py`: migração 3.9 — `solicitacoes_aprovacao` + `gestor_direto`
- `config.py`: `MIGRATION_VERSION`/`SCHEMA_VERSION` → `"3.9"`
- `utils/aprovacao.py` criado: DB helpers + UI 3-tabs (Nova Solicitação / Pendentes / Histórico)
- `utils/organograma.py` criado: 3 visualizações Plotly (treemap setor, sunburst, treemap gestor) + tabela resumo + lista completa
- Baseline: **3834 passando, 0 falhas** (27 teardown errors + 15 skipped + 4 xfailed são pré-existentes)

**Sessão 8 (UX — onboarding automático, auto-rescisão, alertas férias, favoritos, tour, widgets — 2026-06-16):**
- `utils/funcionarios_cadastro.py`: onboarding auto-trigger — `criar_checklist()` chamado automaticamente após cadastro de novo funcionário; toast confirma criação
- `utils/funcionarios_listagem.py`: auto-rescisão — ao salvar status "Demitido", banner com botão "🧮 Calcular Rescisão" aparece no topo da listagem na próxima renderização
- `utils/dashboard_alertas.py`: `verificar_ferias_atrasadas_330()` — alerta CRÍTICA/ALTA para funcionários sem férias há >330 dias (verifica `MAX(data_fim)` na tabela `ferias`); chamado em `gerar_todos_alertas()`
- `utils/menu_config.py`: `carregar_favoritos()` + `salvar_favoritos()` + `alternar_favorito()` — persiste em `config/favoritos_{username}.json`
- `app.py`: seção "⭐ Favoritos" no topo do sidebar (acima do menu principal); tour guiado JS (5 passos, localStorage `kit_tour_v1_concluido`); atalhos Alt+H/F/D/R via campo de busca
- `abas/home.py`: "🎛️ Personalizar Início" no sidebar — 5 checkboxes controlam visibilidade de Alertas, Aniversários, Período Operacional, Insights Sazonalidade e Grade de Atalhos
- `abas/configuracoes.py`: nova aba "⭐ Favoritos" com lista de todas as abas + toggle ⭐/☆ (limite 5)

**Sessão 9 (mega-expansão RH estratégico + obrigações legais — 2026-06-17):**
- `utils/migrations.py`: migração **4.0** — 13 tabelas novas + 10 colunas em `funcionarios` (`pcd`, `tipo_cota`, `pis_pasep`, `agencia_banco`, `conta_banco`, `banco_codigo`, `categoria_esocial`, `cbo`, `matricula`, `telefone`)
- `config.py`: `MIGRATION_VERSION`/`SCHEMA_VERSION` → `"4.0"`
- `utils/simulador_reajuste.py`: simulador de reajuste salarial em lote com preview Plotly e confirmação
- `utils/provisoes.py`: provisões automáticas (13º, férias proporcionais, FGTS, multa 40%, aviso prévio)
- `utils/turnover_risco.py`: predição de risco por funcionário (score 0-100, 6 features, sem API externa)
- `utils/sucessao.py`: planejamento de sucessão — CRUD + prontidão (imediato/12m/24m/desenvolvimento)
- `utils/heatmap_absenteismo.py`: mapa de calor absenteísmo por dia da semana × semana do mês
- `utils/jornada_12x36.py`: controle de jornada 12x36 com validação CLT (180h/mês, folga mínima 36h)
- `utils/contrato_pdf.py`: geração de contrato CLT em PDF (experiência/determinado/temporário/indeterminado)
- `utils/esocial.py`: XML S-2200 (admissão) + S-2299 (demissão), versão S-1.3, ambientes prod/teste
- `utils/dirf.py`: DIRF com tabela IRPF 2025, informe de rendimentos PDF individual
- `utils/gfip.py`: GFIP/SEFIP — guia FGTS + INSS patronal + arquivo .SEF para importação
- `utils/cnab.py`: CNAB 240 — arquivo bancário de salários (BB/CEF/Bradesco/Itaú), linha 240 chars exata
- `utils/quota_social.py`: cotas PCD (Lei 8.213/91) + aprendiz (Lei 10.097/00) com dashboard compliance
- `utils/cargos_salarios.py`: plano de cargos com faixas salariais e compa-ratio (salário/mid×100)
- `utils/avaliacao_desempenho.py`: avaliação 360° — ciclos configuráveis, avaliador/avaliado/pares, resultados Plotly
- `utils/pdi.py`: PDI com ações, responsáveis, prazos e controle de status por ação
- `utils/nine_box.py`: 9-box matrix (potencial × desempenho) — scatter plot com 9 quadrantes coloridos
- `utils/gestao_contratos.py`: gestão de contratos com alertas 30/60/90 dias e renovação automática
- `utils/agenda_exames.py`: agenda ASO + geração automática periódica por risco NR-7 + lembrete WhatsApp
- `utils/alertas_whatsapp.py`: `verificar_banco_horas_critico()` + `secao_alertas_banco_horas()` — alerta banco de horas configurável
- `api/main.py`: webhooks — POST/GET/DELETE `/webhooks`, `_disparar_webhooks()` assíncrono + HMAC-SHA256, log de disparos
- `utils/relatorio_executivo.py`: relatório PDF executivo mensal (KPIs, headcount por setor, folha, alertas críticos)
- `utils/ocorrencias_nlp.py`: `classificar_ocorrencia()` — 3 tiers: Claude API → Groq → regras offline; widget embed
- `utils/previsao_folha.py`: previsão de folha ML (Ridge Regression) com IC ±7%, fallback estimativa estática
- `utils/beneficios.py`: VT/VA/VR — cálculo desconto 6% legal (Lei 7.418/85), relatório por mês, simulador
- `utils/chatbot_rh.py`: 2 novas ferramentas: `query_holerite` (folha_mensal + estimativa INSS/IRRF) e `query_beneficios`
- `utils/menu_config.py`: 21 novos itens, categorias `RH Estratégico` + `Obrigações Legais` adicionadas
- `app.py`: 19 novas rotas lazy em `_ROTAS`
- Baseline: **3835 passando, 0 falhas**

**Sessão 10 (home redesign + 9 módulos órfãos registrados + ajuda expandida — 2026-06-17):**
- `abas/home_v2.py` criado: tela inicial redesenhada — KPI bar (6 métricas), faixa de alertas, 5 grupos de atalhos por categoria, coluna direita com período/aniversários/sazonalidade, layout `[5,3]`; clima via `_buscar_clima()` + `_WMO_DESC` (Open-Meteo)
- `abas/home_v3.py` criado (referência apenas, não ativado): navegação horizontal sem sidebar, 2 tiers de nav, layout `[8,4]`
- `app.py`: rota `"Início"` → `aba_home_v2`; infra/logs movidos para `st.expander("Status do Sistema ⚙️", expanded=False)`; CSS colapsa iframes `height=0` com `position:absolute`; logo com detecção dual PyInstaller (`sys.executable.parent` + `sys._MEIPASS`)
- `utils/auth_core.py` (`_injetar_leitor_cookie`): `location.replace` → `history.replaceState + dispatchEvent(PopStateEvent)` (iframe sandbox bloqueava navegação)
- **9 módulos órfãos registrados** em `app.py._ROTAS` + `utils/menu_config.py`:
  - `qrponto.aba_qr_ponto` — direto
  - `convocacao_urgencia.aba_convocacao_urgencia` — direto
  - `cracha.aba_cracha` — direto
  - `custo_equipe.aba_custo_por_equipe` — direto
  - `historico_salarial.aba_historico_salarial` — wrapper thin adicionado
  - `retencao_proativa.aba_retencao_proativa` — wrapper: carrega `calcular_scores()` → filtra score ≥ 50
  - `dashboard_kpis_rh.aba_dashboard_kpis_rh` — wrapper: chama 4 funções `_kpi_*`
  - `importar.aba_importar` — wrapper: `st.file_uploader` + `secao_wizard_importar()`
  - `gerenciar_backups.aba_gerenciar_backups` — wrapper Streamlit completo substituindo `menu_interativo()` CLI
- `tests/test_registro.py`: `test_qr_ponto_nao_esta_em_abas_menu` → `test_qr_ponto_esta_em_abas_menu` (QR Ponto promovido a rota standalone)
- `docs/ajuda/` — 28 novos `.md` criados para todos os módulos de sessão 9+10
- `abas/ajuda.py` GRUPOS + `_SECAO_PARA_ARQUIVO`: 2 novos grupos (`🚀 RH Estratégico`, `⚖️ Obrigações Legais`), 28 novas seções em grupos existentes e novos
- Baseline: **3912 passando, 0 falhas**

**Sessão 11 (export multi-formato, audit trail completo, rate limiting, paginação — 2026-06-20):**
- `utils/export_utils.py` criado: `botoes_exportar(df, nome, key_prefix, ...)` — Excel (openpyxl) + CSV (UTF-8 BOM) + PDF (FPDF2); plugado em 15 módulos: gfip, dirf, provisoes, turnover_risco (3×), simulador_reajuste, gestao_contratos, nine_box, agenda_exames, cargos_salarios (2×), organograma (2×), beneficios (2×), avaliacao_desempenho (2×), heatmap_absenteismo, jornada_12x36, rescisao
- `utils/changelog_ui.py` criado: exibe CHANGELOG.md com expanders por versão + download
- `CHANGELOG.md` criado: histórico 2026.0–2026.9
- `utils/cpf_cripto.py`: `validar_pis()` (módulo-11, pesos [3,2,9,8,7,6,5,4,3,2]) e `validar_cnpj()` (dois DV sequenciais)
- `utils/rbac.py`: perfil `admin` + `eh_admin(perfil)`; `utils/auth_core.py`: `NIVEIS = ("admin", "gestor", "operador")`
- `utils/ui_estilo.py`: `@media (max-width: 640px)` + `(641-1024px)` — toque mínimo 44px, scroll horizontal tabelas, inputs sem zoom iOS
- `app.py` + `utils/menu_config.py`: rotas Saúde do Sistema e Changelog (categoria Sistema)
- Testes P0: `test_esocial.py` (26), `test_cnab.py` (20), `test_dirf.py` (26), `test_gfip.py` (22) — 94 testes novos
- `utils/audit.py` auditoria expandida: `abas/ferias.py` (INSERT+DELETE), `utils/historico_salarial.py` (INSERT+DELETE), `utils/uniformes.py` (catalogo INSERT, entrega INSERT, devolução UPDATE), `utils/ocorrencias_ui.py` (INSERT, UPDATE status, DELETE)
- `api/main.py`: `_RateLimiter` sliding-window em memória — 120 req/60s por chave (configurável: `KITAGAWA_RATE_WINDOW`, `KITAGAWA_RATE_LIMIT`); HTTP 429 + `Retry-After`
- `utils/funcionarios_listagem.py`: `LIMIT 1000` na query principal + aviso no caption se atingido
- `utils/db_registros.py`: `listar_registros_ponto(limite=5000)` — era sem LIMIT
- `utils/organograma.py`: `st.spinner` em `_carregar_funcionarios()` e gráficos Plotly
- `abas/home_v2.py`: `st.spinner` no `_kpi_bar()` (múltiplas queries DB)
- Baseline: **4111 passando, 0 falhas**

**Sessão 12 (testes P0 para 9 módulos + 2 bug fixes — 2026-06-20):**
- 9 novos arquivos de teste, 157 casos — cobertura P0 para módulos sem teste da sessão 9:
  - `test_aprovacao.py`: criar/listar/resolver solicitações, `_contar_pendentes`
  - `test_beneficios.py`: `calcular_vt_funcionario` (lei 7.418/85), CRUD tipos e vínculos
  - `test_export_utils.py`: CSV UTF-8 BOM, XLSX magic bytes, PDF tabela, `_TIMESTAMP`
  - `test_gestao_contratos.py`: alertas 30/60/90 dias, `salvar_contrato`, `encerrar_contrato`
  - `test_cargos_salarios.py`: CRUD plano, `analise_posicao_faixa`, compa-ratio, semáforo
  - `test_agenda_exames.py`: alertas NR-7 (`alerta_dias`), `agendar_exame`, `marcar_realizado`
  - `test_advertencia.py`: `registrar_advertencia`, listar/filtrar, `atualizar_status`
  - `test_afastamentos.py`: schema `afastamentos_inss` completo, CRUD, filtros por func/tipo
  - `test_organograma.py`: `_carregar_funcionarios` com coluna `funcao`, smoke das 3 visualizações
- Bug fix: `utils/export_utils.py` — `exportar_pdf_tabela(df_vazio)` causava `ZeroDivisionError` → retorna `None`
- Bug fix: `utils/epi_pdf.py` — `class PDF` definida dentro de função → extraída para `_EpiPDF` nível de módulo (conforme regra de não definir classes dentro de funções)
- Baseline: **4268 passando, 0 falhas**

**Sessão 13 (PWA instalável — 2026-06-20):**
- `pwa/manifest.json`: name, short_name, display `standalone`, theme `#1e5099`, lang `pt-BR`
- `pwa/icon-192.png`: logo 192×192 `any`, gerada via PIL do `logo.png` original
- `pwa/icon-512.png`: logo 512×512 `any`
- `pwa/icon-512-maskable.png`: logo 512×512 `maskable` com padding 20% (safe area Android)
- `utils/pwa.py`: `inicializar_pwa()` — copia `pwa/*` para `streamlit/static/`, patcha `index.html` com `<link rel="manifest">` + `<meta theme-color>` + `<link apple-touch-icon>`; idempotente (só atua se arquivo ausente ou mais novo); funciona em dev e frozen (detecta `_MEIPASS`)
- `app.py`: chama `inicializar_pwa()` no início de `main()` via try/except com fallback flat-import
- `KITAGAWA.spec`: pasta `pwa/` adicionada aos `datas` do PyInstaller
- Efeito: botão "Instalar" aparece no Chrome/Edge ao acessar `http://IP:8501`; sem service worker (Streamlit requer servidor Python — offline real não é viável)
- Baseline: **4268 passando, 0 falhas** (inalterado — sem novos testes)

**Sessão 14 (cobertura de testes — lógica de negócio — 2026-06-20):**
- `tests/test_rbac.py` (31 testes): `pode_acessar`, `eh_admin`, `perfil_efetivo`, `label_perfil` — todos os 6 perfis
- `tests/test_provisoes.py` (15 testes): `calcular_provisoes_funcionario` — FGTS, multa 40%, férias, 13º, arredondamento
- `tests/test_jornada_12x36.py` (14 testes): `gerar_escala_12x36` + `validar_escala_12x36` (alertas CLT 180h/36h mínimo)
- `tests/test_nine_box.py` (12 testes): `_escala_3` (limites 1/2/3) + `coletar_nine_box` (DB mock)
- `tests/test_pdi.py` (19 testes): CRUD `criar_pdi`, `adicionar_acao`, `atualizar_status_acao`, `listar_pdis`, `listar_acoes`
- `tests/test_avaliacao_desempenho.py` (16 testes): `criar_ciclo`, `salvar_resposta` (nota_geral, upsert), `resultado_ciclo`
- `tests/test_heatmap_absenteismo.py` (9 testes): `montar_heatmap` — percentuais, pivot, NaN ausentes
- `tests/test_ocorrencias_nlp.py` (23 testes): `_classificar_regras` — 9 categorias + fallback + case insensitive
- `tests/test_caged.py` (26 testes): 7 funções puras de formatação CAGED (salário 12 chars, CPF/PIS 11 chars, nome 40 chars sem acento, data DDMMAAAA, CBO, tipo emprego)
- `tests/test_cat.py` (16 testes): `registrar_cat`, `listar_cats` (filtros), `obter_cat`, `atualizar_status_cat`
- `CHANGELOG.md`: versões 2026.8, 2026.9, 2026.10 adicionadas
- Baseline: **4449 passando, 0 falhas**

**Sessão 15 (cobertura de testes — módulos de infraestrutura e negócio — 2026-06-20):**
- `tests/test_folha_mensal.py` (20 testes): `calcular_folha_funcionario` — HE50/100, periculosidade 30%, insalubridade (minimo/medio/maximo), desconto_falta, VT teto 6%, FGTS 8%, liquido
- `tests/test_constantes_trabalhistas.py` (18 testes): `SALARIO_MINIMO`, `FAIXAS_INSS` (4 faixas), `FAIXAS_IRRF` (5 faixas), `faixas_inss_vigentes()`, `faixas_irrf_vigentes()`, `salario_minimo_vigente()`
- `tests/test_turnover_calculos.py` (16 testes): `calcular_headcount_mensal` (12 meses, admitidos/desligados por mês), `calcular_distribuicao_motivos`, `calcular_por_equipe` (custo_estimado × fator), `calcular_kpis`
- `tests/test_quota_social.py` (14 testes): `_pct_pcd_obrigatorio` (todas as 5 faixas Lei 8.213/91) + `calcular_quotas` com DB mock (0/50/100 funcionários, deficit, conforme_pcd)
- `tests/test_simulador_reajuste.py` (9 testes): `calcular_impacto` — reajuste 0/+/-, salario_novo, diferenca, não-muta original
- `tests/test_uploads_nomes.py` (21 testes): `_sanitizar`, `gerar_nome_aso` (admissional/periodico/demissional), `gerar_nome_folha_ponto`, `gerar_nome_guia_fgts`, `gerar_nome_ordem_servico`, `gerar_nome_periodico`, `gerar_nome_cnh`
- `tests/test_relatorios_calculos.py` (17 testes): `calcular_metricas_presenca` (total/trabalhados/folgas/ferias), `converter_str_para_time` (valida/FOLGA/FÉRIAS/None/NaN/inválido), `aplicar_ferias_no_ponto` (marca datas)
- `tests/test_migrations_runner.py` (13 testes): `_versao_tuple`, `obter_versao_banco` (sem tabela→"0.0"), `listar_migracoes_pendentes`, `SEQUENCIA_MIGRACOES` (versões crescentes)
- `tests/test_onboarding.py` (11 testes): `criar_checklist` (TEMPLATES count), `listar_tarefas`, `atualizar_tarefa`, `adicionar_tarefa`, `deletar_tarefas_funcionario` — DB mock
- `tests/test_sucessao.py` (11 testes): `salvar_entrada` (INSERT OR REPLACE upsert), `listar_plano`, `remover_entrada` — DB mock com UNIQUE(cargo_critico, titular, substituto)
- Baseline: **4654 passando, 0 falhas**

**Sessão 16 (bug fixes produção + testes ppp/recuperacao + backup Drive + PWA web + CNAB fechamento — 2026-06-20):**
- `abas/configuracoes_tema.py`: `_css_para_tema()` — bloco `@media (max-width: 1024px)` extraído para `bloco_sidebar_fixa`; só injetado quando `KITAGAWA_EXE=1`; na web Streamlit gerencia sidebar responsivamente no mobile
- `utils/pwa.py`: `inicializar_pwa()` skip total na web/cloud (sem tentativa de escrita no static/ read-only); nova `_injetar_manifest_web()` — injeta manifest via Blob URL no `document.head` da página pai (`st.components.v1.html`, mesmo origem)
- `utils/notificacao_desktop.py`: `notificar_aniversarios()` e `notificar_alertas_criticos()` removidas dependências de `st.session_state` e `st.toast` (chamadas em threads daemon sem ScriptRunContext); substituídas por flags de módulo `_aniversarios_data_notificada` e `_alertas_criticos_notificados`
- `utils/backup.py`: `backup_automatico_diario()` agora chama `storage_drive.salvar(f"backups/{nome}", bytes)` após criar o backup quando credenciais `GDRIVE_*` disponíveis — backups sobrevivem restart de container no Streamlit Cloud
- `tests/test_ppp.py` (21 testes): `_tabelas_existentes`, `_buscar_dados_funcionario`, `_buscar_epis`, `_buscar_aso`, `_buscar_riscos`, `_gerar_ppp` (com epis/asos/riscos/obs/data_saida/vazio)
- `tests/test_recuperacao_emergencia.py` (20 testes): `verificar_integridade` (válido/corrompido/pequeno/ausente), `verificar_backup` (db/zip/sem-db), `listar_backups_validos`, `restaurar_backup` (preserva banco corrompido), `restaurar_ultimo_valido`, `diagnostico_completo`
- `utils/fechamento_mes.py`: nova aba "🏦 CNAB 240" — lê salários do banco, gera remessa bancária `gerar_cnab240()`, oferece download direto da tela de fechamento
- Baseline: **4695 passando, 0 falhas**

**Sessão 17 (audit de bugs, deduplicação, limpeza e filtros rápidos — 2026-06-22):**
- Bug fix: `utils/cnab.py` — `_data_cnab` definida 2× (linha 40 e 233); duplicata removida
- Bug fix: `utils/provisoes.py` — lógica invertida 13º: `frac_mes=0` gerava `salario/12` em vez de 0; `frac_mes=12` dava mesmo valor errado; corrigido com `meses_decimo = frac_mes if frac_mes > 0 else (12 if meses > 0 else 0)`; `_FGTS_ALIQ` local substituído por import de `FGTS_ALIQUOTA`
- Bug fix: `utils/dirf.py` — WHERE tautológico `status != 'Ativo' OR status = 'Ativo'` → `WHERE status = 'Ativo'`; `FGTS_ALIQUOTA` importado de `constantes_trabalhistas`
- Bug fix: `utils/gfip.py` — `COALESCE` adicionado em `pis_pasep` e `categoria_esocial` (crash sem migração 4.0)
- Bug fix: `utils/folha_mensal.py` + `utils/afastamentos.py` — `calcular_inss`/`calcular_irrf` importados do módulo errado (`constantes_trabalhistas` → stub 9%); corrigido para `calculos_trabalhistas`; `calcular_irrf` retorna dict — `irrf = irrf_result["irrf"] if isinstance(irrf_result, dict) else irrf_result`
- Bug fix: `utils/decimo_pdf.py` — classes `PDF` definidas dentro de 2 funções (violação CLAUDE.md); extraídas para `_RescisaoPDF` e `_DecimoPDF` em nível de módulo; `_pdf_safe`/`_get_logo_path` locais substituídos por imports de `pdf_base`
- Deduplicação `FGTS_ALIQUOTA`: literais `0.08` em `calculos_trabalhistas.py` (3×), `chatbot_rh.py`, `dashboard_graficos.py` → `FGTS_ALIQUOTA`
- Deduplicação `chatbot_rh.py`: tabelas INSS/IRRF inline de 2024 removidas; usa `calculos_trabalhistas.calcular_inss/calcular_irrf`
- Limpeza: `abas/home_v3.py` deletado (837 linhas, zero imports em produção, zero testes)
- `config/menu_ordem.json`: 33 rotas órfãs adicionadas (47 → 80 itens) — todos os módulos das sessões 9–10 acessíveis via menu
- Filtros rápidos `utils/funcionarios_listagem.py`: selectbox Função/Cargo na linha de filtros (4 cols: busca + status + equipe + função)
- Filtros rápidos `utils/banco_horas.py` (Visão Geral): pills Positivo ▲/Negativo ▼/Zerado ◆/Todos + Equipe + busca nome; early return se filtro esvazia
- Filtros rápidos `utils/ocorrencias_ui.py` (Consultar): Gravidade (Baixa/Média/Alta/Info), Status (Ativo/Cumprido/Cancelado), Responsável (texto)
- Filtros rápidos `utils/folha_mensal.py` (Histórico): Ano (`number_input`) + Status da folha (Aberto/Pago/Cancelado)
- Filtros rápidos `abas/ferias.py` (Listagem): selectbox Funcionário + pills Futuras/Em andamento/Passadas; ordenação `data_inicio DESC`
- Baseline: **4650 passando, 0 falhas**

**Sessão 18 (módulos cana-de-açúcar: NR-31, facões, WBGT — 2026-06-22):**
- `utils/nr31.py` criado: checklist NR-31 com 27 itens em 6 categorias (água, sanitários, transporte, EPIs rurais, saúde, segurança); registro por turno/frente/responsável; histórico com % conformidade; idempotente — regravar substitui inspeção do mesmo dia/turno
- `utils/ferramentas.py` criado: cadastro de ferramentas cortantes com número individual (facão NR-31); ciclo entrega→devolução com condição; histórico por funcionário; inventário com contagem por status
- `utils/wbgt.py` criado: `calcular_wbgt(tbu, tg, tbs, com_sol)` — fórmula ISO 7243; `avaliar_exposicao(wbgt, regime)` — limites NR-15 Quadro 3 (Leve/Moderado/Pesado); resultado inclui `status`, `regime_recomendado`, `mensagem`; aba com preview em tempo real antes de salvar; tabela de referência NR-15
- **Migração 4.3**: tabelas `nr31_checklist`, `ferramentas`, `ferramentas_historico`, `monitoramento_calor` + 8 índices
- `config.py`: `MIGRATION_VERSION`/`SCHEMA_VERSION` → `"4.3"`
- 3 rotas adicionadas em `app.py._ROTAS` + `utils/menu_config.py` + `config/menu_ordem.json` (categoria SST / Compliance)
- Baseline: **4650 passando, 0 falhas** (inalterado)

**Sessão 19 (DDS + testes + bug fixes produção — 2026-06-22):**
- `utils/dds.py` criado: DDS — Diálogo Diário de Segurança; 14 temas sugeridos; multiselect participantes; histórico com filtros; NR-31 art. 87
- **Migração 4.4**: tabela `dds` + 2 índices; `config.py` → `"4.4"`
- 78 novos testes: `test_nr31.py`, `test_wbgt.py`, `test_dds.py`, `test_ferramentas.py` — baseline **4728 passando, 0 falhas**
- Bug fix `utils/retencao_proativa.py`: `calcular_scores()` → `_coletar_features()` + `calcular_score_risco()`; `"score"` → `"score_risco"`
- Bug fix `utils/importar.py` `aba_importar()`: NameError `st` — adicionado `import streamlit as st`
- Bug fix `utils/ferramentas.py` `devolver_ferramenta()`: `UPDATE...ORDER BY...LIMIT` inválido → subquery
- Bug fix `utils/dirf.py`: CPF sem formatação → `formatar_cpf()` aplicado na tabela e no PDF

**Sessão 22 (qualidade de código — classes PDF + UX sidebar — 2026-06-22):**
- `app.py`: botão `🏥 Saúde do Sistema` removido da seção "Ações do Sistema" (redundante com a aba dedicada); caption do expander atualizado para apontar para a aba canônica
- 9 classes PDF extraídas de dentro de funções para nível de módulo (CLAUDE.md: nunca definir classes dentro de funções). Closures resolvidas via `__init__` com parâmetros explícitos:
  - `cursos_nr.py`: `_PDF` → `_CursosNrHistoricoPDF` (sem closures)
  - `escala_pdf.py`: `EscalaConsolidada` → `_EscalaConsolidadaPDF` (`n_funcs`, `ultimo_dia`)
  - `export_utils.py`: `_PDF` → `_ExportTabelaPDF` (`titulo`, `subtitulo`)
  - `exportacao_pdf.py`: `PDF` → `_ConsolidadoPDF` (`has_logo`, `logo_path`, `nome_mes`, `ano`)
  - `ocorrencias_pdf.py`: `PDF` → `_TermoOcorrenciaPDF` (sem closures); `Boletinho` → `_BoletinhoPDF` (`logo_path`)
  - `ordem_servico.py`: `_PDF` → `_OrdemServicoPDF`; `EMPRESA`/`CNPJ` promovidos a constantes de módulo `_OS_EMPRESA`/`_OS_CNPJ`
  - `relatorio_executivo.py`: `_PDF` → `_RelatorioExecutivoPDF` (`empresa`, `mes`, `ano`); `_MESES` → `_MESES_NOMES` constante de módulo
  - `relatorios_espelho.py`: `_PDF` → `_EspelhoPDF` (usa `NOME_EMPRESA`/`CNPJ_EMPRESA` já existentes no módulo)
- Baseline: **4728 passando, 0 falhas** (inalterado)

**Sessão 21 (fix RBAC gaps + encoding menu_ordem.json — 2026-06-22):**
- `utils/rbac.py`: 17 abas sem permissão corrigidas — `rh_estrategico` +14 abas (QR Ponto, NR-31 Rural, Ferramentas Rastreáveis, Monitoramento de Calor, DDS, Convocação Urgente, Crachá, Importar Funcionários, Arquivo Digital, Histórico Salarial, Custo por Equipe, KPIs de RH, Retenção Proativa, Changelog); `rh_operacional` +10; `financeiro` +4 (Custo por Equipe, KPIs de RH, Histórico Salarial, Changelog); `operador` +1 (Changelog)
- `config/menu_ordem.json`: reescrito em UTF-8 puro — corrige encoding duplo que exibia lixo nos nomes acentuados (`FuncionÃƒÂ¡rios` → `Funcionários`); 84→83 itens (QR Ponto removido — sub-aba de Registrar Ponto, não aparece no menu lateral)
- Gerenciar Backups / Saúde do Sistema / Permissões RBAC: mantidos bloqueados para perfis não-admin/gestor — comportamento correto
- Baseline: **4728 passando, 0 falhas** (inalterado)

**Sessão 20 (aba ajuda: 16 novos .md + RBAC completo — 2026-06-22):**
- `docs/ajuda/`: 16 novos arquivos criados — `Uniformes.md`, `Afastamentos.md`, `Advertencias.md`, `CAGED.md`, `CAT.md`, `PPP.md`, `Compliance_SST.md`, `NR31_Rural.md`, `Ferramentas_Rastreaveis.md`, `Monitoramento_Calor.md`, `DDS.md`, `Folha_Mensal.md`, `Tabelas_Legais.md`, `Permissoes_RBAC.md` (tabela módulo × perfil para todos os 6 perfis), `Saude_do_Sistema.md`, `Changelog_Sistema.md`
- `docs/ajuda/Login_e_Usuários.md`: tabela de 3 níveis → 6 perfis RBAC completos com descrição de acesso por módulo; seção "Boas Práticas de Segurança" adicionada
- `abas/ajuda.py`: 22 novas entradas em `GRUPOS`, `_SECAO_PARA_ARQUIVO` e `SECAO_PARA_ABA` — **88 seções mapeadas** (era 71); grupos atualizados: Colaboradores (+Uniformes), Financeiro (+Folha Mensal, +Tabelas Legais), RH (+Advertências, +Afastamentos, +CAT, +PPP, +Compliance SST), Operacional (+CAGED, +NR-31 Rural, +Ferramentas Rastreáveis, +Monitoramento de Calor, +DDS), Sistema (+Permissões RBAC, +Saúde do Sistema, +Changelog)
- Baseline: **4728 passando, 0 falhas** (inalterado)

**Sessão 23 (features RH + SST — 2026-06-23):**
- `utils/esocial.py`: `gerar_s1200()` adicionado — XML S-1200 (remuneração mensal); nova aba `tab_rem` na UI; estrutura evtRemun/v01_00/ideEstab/ideVinculo/dmDev/infoPerApur/infoIRRF; download direto por funcionário/competência
- `utils/cat.py`: `_tab_historico()` — coluna `col_esocial` adicionada; botão "🏛️ XML S-2210 (e-Social)" navega para aba e-Social via `st.session_state["_navegar_para_aba"]`
- `utils/chatbot_rh.py`: 2 novas ferramentas — `query_ocorrencias` (tipo/gravidade/data/status/descricao, tabela `ocorrencias`) e `query_epi` (JOIN `entrega_epi`+`epis`, mostra vencidos por `data_validade < hoje`)
- `utils/burnout_detector.py`: export Excel/CSV/PDF via `botoes_exportar` após tab_visao (score, nível, top indicador, recomendação)
- `utils/retencao_proativa.py`: export Excel/CSV/PDF via `botoes_exportar` após `st.dataframe`
- `app.py` sidebar: badge aprovações pendentes (azul HTML, `_contar_pendentes()`) + seção "🕐 Recentes" (até 5 funcionários visitados recentemente via `_func_recentes`)
- `utils/funcionarios_listagem.py`: clique em "📁" ficha registra nome em `st.session_state["_func_recentes"]` (LIFO, max 5)
- `utils/dashboard_alertas.py`: alerta EPI vencendo (`EPI_VENCIMENTO` — CRÍTICA ≤30d, ALTA ≤90d, JOIN `entrega_epi`+`epis`) + alerta `TRANSPORTE_VISTORIA` via `alertas_vistoria_vencendo()` do módulo transporte_nr31
- `utils/organograma.py`: `_grafico_treemap`, `_grafico_sunburst`, `_grafico_gestor` refatorados para `return fig`; `aba_organograma()` exibe fig + botão "⬇️ Baixar PNG" via `fig.to_image("png", width=1400, height=700, scale=2)`
- `abas/dashboard_graficos.py`: drill-down KPIs — 6 botões `→ [Aba]` abaixo dos KPIs em `_kpis_dia()` navegam para Funcionários/Escala/Férias/Atestados/Banco de Horas/Folha Mensal
- `utils/transporte_nr31.py` criado: controle frota NR-31 art. 28 — cadastro veículos com vistoria obrigatória (6 meses), registro viagens com multiselect passageiros (validação capacidade), compliance semáforo vistoria; `alertas_vistoria_vencendo()` integrado ao dashboard
- **Migração 4.5**: tabelas `transporte_veiculos` (placa UNIQUE, tipo, capacidade, motorista, vistoria) + `transporte_viagens` (passageiros JSON, km_inicial/final, FK veículo) + 2 índices; `config.py` → `"4.5"`
- Rota `"Transporte Rural"` em `app.py._ROTAS`, `utils/menu_config.py` (categoria SST/Compliance), `config/menu_ordem.json`
- Baseline: **4796 passando, 0 falhas** (+68 vs sessão 22)

### Regras de NLP (ocorrencias_nlp.py)

`classificar_ocorrencia(descricao)` → `{tipo, gravidade, acao_recomendada, justificativa, fonte}`
- Tipos válidos: `acidente_trabalho | quase_acidente | comportamental | desempenho | faltas_atrasos | conflito_interpessoal | dano_patrimonio | epi_seguranca | saude_higiene | outros`
- Gravidades: `baixa | media | alta | critica`
- Embed na UI via `widget_classificar_ocorrencia(descricao_key)`

### Regras de Benefícios (beneficios.py)

- VT: desconto = `min(salario * 0.06, valor_total_vt)` — Lei 7.418/85
- VA/VR: desconto configurável por `percentual_desc` no vínculo
- Cálculo: `valor_total = valor_dia * dias_uteis_mes`
- Tabelas: `beneficios_tipos` (id, nome, tipo, valor_dia, operadora) + `beneficio_funcionario` (UNIQUE funcionario+tipo_id)

### Previsão de Folha (previsao_folha.py)

- Modelo: `sklearn.linear_model.Ridge(alpha=1.0)` com `StandardScaler`
- Features: `idx, mes_seno, mes_cos, headcount, var_head, folha_lag1, folha_lag2`
- Fonte primária: `folha_mensal`; fallback: salários × 1.30 encargos
- IC: ±7% hardcoded (modelo não produz variância real sem dados suficientes)

## Modos de execução

| Modo | Como iniciar | Bind | Caso de uso |
|------|-------------|------|-------------|
| Desktop | `KITAGAWA.exe` | 127.0.0.1 | 1 PC, janela nativa pywebview |
| Servidor | `KITAGAWA.exe --servidor` | 0.0.0.0 | Múltiplos PCs via navegador |
| Servidor + boot | `KITAGAWA.exe --servidor --startup` | 0.0.0.0 | Auto-inicia com Windows |

Porta: **8501** (fixa). Outros PCs acessam `http://<IP-do-servidor>:8501`.

## Arquitetura standalone

`_internal/` contém Python runtime + streamlit + todos os pacotes (PyInstaller `--onedir`). Nenhuma instalação de Python no cliente. `iniciar_streamlit_thread()` chama `streamlit.web.bootstrap.run()` diretamente no processo do exe.
