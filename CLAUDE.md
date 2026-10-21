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

```text
1. [Passo] → verificar: [checagem]
2. [Passo] → verificar: [checagem]
```

Após cada mudança significativa: `pytest tests/ --tb=short -q`.

---

## Stack técnica

| Item | Valor |
| ------ | ------- |
| Framework UI | Streamlit **1.65.0** (no `main` desde 2026-10-09; o executável desktop em `_internal/` ainda leva a 1.40 — precisa ser regerado) |
| Banco | SQLite com WAL mode |
| Conexão DB | `get_connection()` de `utils/db.py` (context manager) |
| Python | 3.11+ |
| Testes | pytest — baseline **0 falhas / 5304 passando** (14 skipped — os testes da API pulam sem fastapi) |
| Banco em produção | **Turso** (libSQL remoto) na nuvem; SQLite local só em dev/testes/desktop |
| Versão migrations | `4.20` — definida em `config.py` como `MIGRATION_VERSION` |

---

## Regras do banco de dados

- **Coluna de salário**: `salario_base` (nunca `salario` — não existe em produção). Sempre use `COALESCE(salario_base, 0)` em queries.
- Schema versionado via tabela `schema_version` em `migrations.py`.
- `migrations.py` é **monolítico por design** — nunca divida.
- Flag `_migracoes_executadas` em `migrations.py` impede re-execução.
- Ao criar nova migração: incrementar `MIGRATION_VERSION` e `SCHEMA_VERSION` em `config.py`, adicionar função `migrar_para_X_Y()` e chamá-la no fim de `executar_migracoes()`.
- **Identificadores SQL**: `_validar_identificador()` em `utils/db.py` protege contra SQL injection via concatenação. Nunca concatenar nomes de tabela/coluna sem passar por essa função. Tipos SQL válidos: `_TIPOS_SQL_VALIDOS` (frozenset).
- **PRAGMA foreign_keys**: ativado em `get_connection()` de `db_core.py`. FKs enforçadas em toda conexão nova.
- **Backfill transacional**: `migrar_banco()` usa `SAVEPOINT _backfill` — rollback atômico se qualquer UPDATE do backfill falhar.
- **Timestamps em horário de Brasília**: nunca use `CURRENT_TIMESTAMP` (o SQLite grava sempre em UTC). Para default de coluna use `DEFAULT (datetime('now','localtime'))`; em INSERT/UPDATE use `datetime('now','localtime')`. O fuso do processo é fixado por `utils/tz.py::aplicar_fuso_brasil()` no boot de `app.py`/`launcher.py`/`api/run.py`.
- **Cálculos trabalhistas**: `calcular_inss()` e `calcular_irrf()` vêm de `calculos_trabalhistas`, não de `constantes_trabalhistas` (que tem stub 9%). `calcular_irrf()` retorna dict — usar `irrf_result["irrf"] if isinstance(irrf_result, dict) else irrf_result`.
- **FGTS_ALIQUOTA**: importar de `constantes_trabalhistas` — nunca usar literal `0.08`.
- **Adicional noturno**: horário e percentual vêm de `calculos_pagamento.regra_noturno()` (configuração `regra_noturno`, padrão rural lavoura 21h–5h/25%) — nunca usar literal `0.20` nem `time(22, 0)`.
- **Ajustes que o usuário salva** (tabelas legais, menu, favoritos, tema, regras): gravar no banco via `db_config.set_json_config`/`set_configuracao` — arquivo no servidor volta ao original a cada reinício do Streamlit Cloud. Tabelas legais: `constantes_trabalhistas.carregar_tabelas_do_json()` / `salvar_tabelas_legais()`.

### Turso / Nuvem (produção 100% web desde 2026-07-08)

- **`get_connection()` (db_core)** usa **Turso** (libSQL remoto) quando `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` existem (em `st.secrets` ou env); senão cai no SQLite local. Em produção as credenciais ficam nos **Secrets do Streamlit Cloud** (não no `secrets.toml` local — local/dev/testes continuam em arquivo).
- **Incompatibilidades libsql que já queimaram** (validadas contra o Turso real):
  - `conn.row_factory` **NÃO existe** no libsql → montar dicts via `cursor.description` (ver `ficha_funcionario._p360_query`). `lastrowid`, `executemany`, `executescript` **funcionam**.
  - O cursor do libsql **não é iterável**: `for r in conn.execute(...)` dá `TypeError` → sempre `.fetchall()`. (As migrações 4.10/4.12 gravaram a versão sem criar nada por isso; a 4.14 refaz.)
  - Violação de `UNIQUE` **não** levanta `sqlite3.IntegrityError` — detectar pela mensagem (`"unique"`/`"constraint failed"`). Ver `criar_usuario`.
  - Streams HTTP do Turso caem em operações longas → migração/backup usam INSERT multi-linha + reconexão; `migrar_banco()` nunca interrompe o boot.
- **Auth no Turso (Opção B)**: `auth_core._conn()` usa Turso quando há credenciais (usuários persistentes), senão o arquivo dedicado `kitagawa_usuarios.db`. **NÃO** fazer `git rm --cached ponto_funcionarios.db` — ele é a semente de login no ramo local/desktop.
- **Performance**: cada `get_connection()` é uma ida à rede. `pode_acessar_aba` (chamada ~90x/render pelo menu) cacheia o perfil em `st.session_state["_rbac_perfil_cache"]` (invalidado no logout / troca de perfil). Ao adicionar queries em hot paths, cachear.
- **Planilha do app de ponto**: `registros_app.py` tem a URL do Google Apps Script FIXA no código e o app.py sincroniza em segundo plano. O envio da lista de funcionários só sai com Turso ativo; ainda assim, ao rodar o app em cópias/testes, bloqueie a rede de saída e confira os logs por "enviados".
- **Modo demonstração**: `modo_demo.py` / `testar (modo demonstracao).bat` (porta 8502, `admin`/`demo123`) roda numa cópia temporária com dados de exemplo. `KITAGAWA_DEMO=1` faz RH, mecânica, insumos, abastecimento e a planilha do ponto recusarem banco/serviço remoto — novo acesso remoto deve respeitar essa variável.
- **Backup**: `backup.py` copia só o ARQUIVO LOCAL — inútil na nuvem. Backup real do Turso = `utils/backup_turso.py` (no app: guia ☁️ Nuvem em Gerenciar Backups + automático 1×/dia no Drive `backups_turso/` via `backup_scheduler`) ou `baixar_do_turso.py` na linha de comando. Restaurar = `migrar_para_turso.py --force --db <backup>`.

### Módulos de estoque (`modulos/`, unificados em 2026-10-08; abastecimento em 2026-10-12)

Os antigos apps separados viraram abas do RH (categoria **Estoque**), **cada um no seu banco** — nunca misturar com o banco do RH:

| Aba | Pacote | Banco (secrets) | Fallback local |
| --- | --- | --- | --- |
| Estoque de Peças | `modulos/mecanica/` | `[turso]` `TURSO_DATABASE_URL`/`TURSO_AUTH_TOKEN` (Turso **próprio** da mecânica, ≠ das chaves Turso de nível superior do RH) | `modulos/mecanica/dados/estoque_local.db` |
| Insumos Agrícolas | `modulos/insumos/` | `[banco] url` (Supabase/PostgreSQL) ou env `DATABASE_URL` | `modulos/insumos/kitagawa_insumos.db` |
| Abastecimento | `modulos/abastecimento/` | `[abastecimento]` (ou `[supabase]`) `url`/`key` — cliente REST do Supabase, banco **próprio** | nenhum: sem secrets mostra "não configurado"; `KITAGAWA_DEMO=1` usa `modo_demo.py` (dados em memória) |

- Entrada: `integracao.py` de cada pacote (`aba_estoque_pecas()` / `aba_insumos()` / `aba_abastecimento()`). Login é o do RH; o usuário do RH é ligado ao usuário de mesmo login no banco do módulo (criado na 1ª entrada). Perfil vem do RBAC: `admin`/`gestor` → admin do módulo; perfis RH `almoxarifado`, `mecanico`, `insumos`, `abastecimento`. O abastecimento **não** cria usuário no banco dele (só `st.session_state["usuario"]` com o login do RH); senha/usuários/tema do app antigo foram removidos da tela.
- Imports internos são **relativos** (`from . import db`) — os nomes `utils`, `auth`, `db`, `importar` colidiriam com os do RH.
- Navegação interna por `st.session_state` (`_mec_pagina` / `_ins_pagina` / `_abs_pagina`), sem `st.navigation`. O tema é o do RH (o `aplicar_aparencia` da mecânica mudava o tema do servidor inteiro — não chamar).
- Testes: `tests/test_modulos_estoque.py` (no RH, bancos temporários); suítes próprias ficam em `tests/modulos/` e rodam **separadas**: `pytest tests/modulos/mecanica`, `pytest tests/modulos/abastecimento` (modo demonstração), `python tests/modulos/insumos/testar_banco.py`, `testar_lavoura.py` (chuvas, colheita, voos, granel e a importação do histórico) e `testar_telas.py` (abre todas as janelas, edita/exclui); os dois primeiros aceitam `--postgres` (precisa do `pgserver`). `pytest.ini` exclui `modulos` da coleta recursiva do RH (os conftests da mecânica/insumos registram apelidos como `utils` que esconderiam os do RH).
- Apps originais (com `.git` e histórico) arquivados em `../_apps_antigos/`.

## Regras de imports

Todo import de `utils.*` em módulos de produção deve usar o padrão try/except:

```python
try:
    from utils.modulo import funcao
except ImportError:
    from modulo import funcao
```

## Regras do Streamlit 1.65

O código **exige a 1.65** (não roda mais na 1.40: `width=` em botões e `st.iframe` não existem lá). Testes e app local rodam num ambiente com a 1.65.

- Largura: use `width="stretch"` / `width="content"` — **nunca** `use_container_width` (obsoleto; gera aviso). Os wrappers `download_utils.download_button`/`plotly_chart` aceitam `width`.
- HTML com JS: use `st.iframe(html, ...)` — **nunca** `st.components.v1.html` (obsoleto). O iframe é srcdoc same-origin: o JS acessa a página por `window.parent`.
  - Script invisível: `st.iframe(html, height=1, alt="kit-script")` — `height=0` é inválido no `st.iframe`; o CSS do `app.py` colapsa iframes com título `kit-script`.
  - Conteúdo visível: prefira `height="content"` (ajusta ao conteúdo; o `st.iframe` sempre permite rolagem, então altura fixa menor que o conteúdo mostra barra).
- `st.text_area(height=N)` com `N < 68` levanta `StreamlitAPIException`.
- Expanders aninhados dentro de outros expanders — substituir o inner por `st.markdown("**título**")`.
- HTML que mudou na 1.65 (CSS antigo para de funcionar sem erro): abas são `[role="tab"]` (não `button[data-baseweb="tab"]`); rótulo de botão fica num `div` centralizado e corta com "…" (o `ui_estilo` força quebra de linha). Conferir CSS no navegador, não só no AppTest.
- Altair 6: `alt.condition` aninhado não funciona — usar `alt.when(...).then(...).otherwise(...)`.

### Design system (desde 2026-10-21)

- **Tema nativo primeiro**: fonte Inter, tamanhos de título (`headingFontSizes`), valor do `st.metric`, cantos, cores de status (`greenColor`…) e de gráfico ficam no `.streamlit/config.toml`. O "Salvar como padrão" regrava esse arquivo pelo `_CONFIG_TOML_TEMPLATE` + `_STATUS_NATIVO` de `abas/configuracoes_tema.py` — chave nova de tema vai nos **dois** lugares (`tests/test_design_system.py` confere). Os 8 temas por sessão continuam via CSS vars.
- **CSS só em `utils/ui_estilo.py`** (tokens `--kit-*`, componentes). Telas usam `cabecalho_pagina`, `card_metrica`, `divisor_secao` e `with caixa(titulo, variante=...)` — não injetar `<style>` novo nas telas.
- **Ícones**: Material Symbols (`":material/nome:"`, estilo Rounded) em código novo; os helpers aceitam também emoji.

## Regras de testes

- **Nunca quebre testes que já passavam.** Se uma mudança quebrar um teste, corrija antes de prosseguir.
- Baseline: **0 falhas / 5304 passando** — qualquer saída com falhas é regressão. Os 14 `skipped` (inclui os testes da API, que pulam sem `fastapi`) são pré-existentes.
- `_resolve_src()` nos testes busca em `utils/` e `abas/` além da raiz.
- `sincronizar_funcionarios_ponto` só existe no `sys.modules` com nome flat. Monkeypatch: `import sincronizar_funcionarios_ponto as _m; monkeypatch.setattr(_m, "get_connection", ...)` — nunca via string `"utils.sincronizar_funcionarios_ponto.get_connection"`.

---

## Arquitetura — Padrões estabelecidos

### Facade pattern (lazy import)

Módulos grandes com UI pesada são divididos em:

- `modulo.py` — constantes, lógica de DB, funções públicas puras + stub facade
- `modulo_ui.py` — toda a camada Streamlit (widgets, seções, `aba_*`)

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

| Original | UI extraída |
| ---------- | ------------- |
| `uploads_manager.py` | `ficha_funcionario.py` |
| `cursos_nr.py` | `cursos_nr_ui.py` |
| `ocorrencias.py` | `ocorrencias_ui.py` |
| `banco_horas.py` | `banco_horas_ui.py` |
| `chatbot_rh.py` | `chatbot_rh_ui.py` |
| `dashboard_alertas.py` | `dashboard_alertas_ui.py` |
| `custo_equipe.py` | `custo_equipe_ui.py` |
| `cracha.py` | `cracha_ui.py` |
| `qrponto.py` | `qrponto_ui.py` |
| `pcmso.py` | `pcmso_ui.py` |
| `importar.py` | `importar_ui.py` |
| `abas/dashboard_graficos.py` | `abas/dashboard_graficos_avancado.py` (re-export lazy via `__getattr__`) |
| `exportacao_excel.py` | `exportacao_excel_abas.py` (re-export lazy via `__getattr__`) |
| `launcher.py` | `launcher_janela.py` (HTML/JS; não pode importar `launcher`, que roda como `__main__`) |
| `abas/escala.py` | `abas/escala_exportar.py` (seções mural + edição via Excel) |
| `portal_colaborador.py` | `portal_colaborador_ui.py` (telas do colaborador + aba admin) |

**Módulos que NÃO devem ser divididos:**

- `app.py` — já usa `_lazy()` pattern internamente
- `utils/migrations.py` — monolítico por design

### Cache de queries

```python
@st.cache_data(ttl=120, show_spinner=False)
def listar_treinamentos(...) -> pd.DataFrame: ...
```

TTLs: registros do dia **60–120s** | cadastros **300s** | dados externos **1800s**

Funções já com cache (não duplique): `_contar_alertas_criticos()`, `get_ip()` em `app.py`; `_alertas_rh_cached()`, `_kpi_bar` (via cache) em `abas/home_v2.py`; `_buscar_clima()`, `_aniversariantes_mes()` em `abas/dashboard.py`; `listar_treinamentos()` em `cursos_nr.py`; `listar_nomes_funcionarios_ativos()` em `cache.py`; `_carregar_lista_funcionarios()` em `funcionarios_listagem.py`; `_p360_query()` em `ficha_funcionario.py`; múltiplas em `abas/dashboard_dados.py`.

**Gargalo de alertas RH**: `GeradorAlertasRH().gerar_todos_alertas()` custa ~6s (varre todos os funcionários). NUNCA chame direto no render — use `home_v2._alertas_rh_cached()` (fonte única cacheada, TTL 5min). `app._contar_alertas_criticos()` funila por ela.

### Padrão `_exibir_erro`

```python
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
```

Chamada: `_exibir_erro(e, ctx="salvar o funcionário")`.

### Confirmação de ação destrutiva

```python
st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
confirmar = st.checkbox("Confirmar exclusão ...", key="chave_unica_conf")
if st.button("🗑️ Remover", key="chave_unica_btn", type="secondary", disabled=not confirmar):
    # executar deleção
```

### Classes PDF

- **Nunca definir classes dentro de funções** — mover para nível de módulo com prefixo `_`.
- PDFs novos em `cursos_nr.py`: usar `_KitagawaPDF.criar()` como fábrica base.
- Closures de closures resolvidas via `__init__` com parâmetros explícitos.

### Regras de domínio

**NLP (`ocorrencias_nlp.py`)** — `classificar_ocorrencia()` retorna `{tipo, gravidade, acao_recomendada, justificativa, fonte}`.
Tipos: `acidente_trabalho | quase_acidente | comportamental | desempenho | faltas_atrasos | conflito_interpessoal | dano_patrimonio | epi_seguranca | saude_higiene | outros`. Gravidades: `baixa | media | alta | critica`.

**Benefícios (`beneficios.py`)** — VT: desconto = `min(salario * 0.06, valor_total_vt)` (Lei 7.418/85). Tabelas: `beneficios_tipos` + `beneficio_funcionario` (UNIQUE funcionario+tipo_id).

**Previsão de Folha (`previsao_folha.py`)** — Ridge Regression, features: `idx, mes_seno, mes_cos, headcount, var_head, folha_lag1, folha_lag2`. IC ±7% hardcoded. Fonte primária: `folha_mensal`; fallback: salários × 1.30.

---

## Estrutura de arquivos relevante

```text
programa/
├── app.py                      # Entrada principal; _lazy() + _ROTAS (66+ abas)
├── config.py                   # MIGRATION_VERSION, SCHEMA_VERSION, constantes
├── api/
│   ├── main.py                 # FastAPI REST (port 8001, X-API-Key, rate limit 120/60s)
│   └── run.py                  # uvicorn startup
├── abas/                       # Telas do Streamlit
│   ├── home_v2.py              # Tela inicial ativa (KPIs, alertas, atalhos)
│   ├── dashboard.py / dashboard_graficos.py / dashboard_dados.py
│   ├── compliance.py           # Dashboard SST
│   ├── rescisao.py             # Calculadora de rescisão
│   ├── ferias.py / escala.py / registro.py
│   └── ...
├── utils/
│   ├── db.py                   # get_connection() — única forma de acessar SQLite
│   ├── db_core.py              # PRAGMA FK + _obter_db_path()
│   ├── migrations.py           # Schema + migrações (monolítico, versão 4.20)
│   ├── cache.py                # listar_nomes_funcionarios_ativos(), invalidar()
│   ├── rbac.py                 # pode_acessar(), eh_admin() — 6 perfis
│   ├── auth_core.py            # JWT, secret key mín 32 chars, NIVEIS
│   ├── export_utils.py         # botoes_exportar() — Excel/CSV/PDF
│   ├── audit.py                # Registro de ações destrutivas
│   ├── constantes_trabalhistas.py  # SALARIO_MINIMO, FAIXAS_INSS/IRRF, FGTS_ALIQUOTA
│   ├── calculos_trabalhistas.py    # calcular_inss(), calcular_irrf() (fonte correta)
│   ├── cpf_cripto.py           # validar_cpf/pis/cnpj, criptografar
│   ├── pdf_base.py             # _pdf_safe(), _get_logo_path(), base FPDF
│   │
│   ├── # — Colaboradores —
│   ├── funcionarios.py / funcionarios_cadastro.py / funcionarios_listagem.py
│   ├── ficha_funcionario.py    # UI ficha digital + painel 360°
│   │                           # "Abrir pasta": st.link_button (Drive) ou os.startfile (local)
│   ├── onboarding.py           # Checklist auto-trigger no cadastro
│   ├── aprovacao.py            # Workflow aprovações: ferias/hora_extra/abono_falta/troca_escala/documento/correcao_cadastral/ajuste_ponto/epi/folha_ponto/atestado/documento_pessoal/adiantamento
│   ├── organograma.py          # Organograma Plotly: treemap/sunburst/gestor; PNG download via kaleido
│   ├── advertencia.py / afastamentos.py / atestados.py
│   ├── historico_salarial.py / cnh.py
│   ├── cracha.py               # Geração PDF crachá (lógica) + facade aba_cracha()
│   ├── cracha_ui.py            # UI Streamlit aba_cracha()
│   │
│   ├── # — Ponto e Jornada —
│   ├── banco_horas.py          # DB layer + constantes + facade aba_banco_horas()
│   ├── banco_horas_ui.py       # UI Streamlit (visão geral, extrato, lançamento, excluir)
│   ├── jornada_12x36.py
│   ├── sincronizar_funcionarios_ponto.py  # flat module (ver regra monkeypatch)
│   ├── qrponto.py              # QR code ponto: tokens HMAC, validação, registro + facade aba_qr_ponto()
│   ├── qrponto_ui.py           # UI Streamlit (_painel_qr_ativo, aba_qr_ponto)
│   ├── folha_ponto_foto.py     # Folha de ponto por foto/PDF no Portal → RH confere (OCR × ponto) e lança; controle do papel
│   ├── envio_leve.py           # Componente (st.components.v2): foto compactada no celular + fila no IndexedDB, sai quando a internet voltar; dedup por envio_id
│   ├── documentos_portal.py    # Atestado e documento pessoal mandados pelo Portal (envio leve) → Atestados / Arquivo Digital
│   ├── portal_recursos.py      # Portal: Meu dia, Para assinar (gov.br), holerite comparado, 🔊 ouvir, modo fácil, textos/links de WhatsApp
│   │
│   ├── # — Folha & Financeiro —
│   ├── folha_mensal.py / decimo_terceiro.py / beneficios.py
│   ├── provisoes.py / simulador_reajuste.py / previsao_folha.py
│   ├── custo_equipe.py         # Coleta/exporta dados de custo por equipe + facade aba_custo_por_equipe()
│   ├── custo_equipe_ui.py      # UI Streamlit aba_custo_por_equipe() (Plotly, KPIs, exportações)
│   │
│   ├── # — Obrigações Legais —
│   ├── cnab.py                 # CNAB 240 — remessa bancária (BB/CEF/Bradesco/Itaú)
│   ├── cnab_retorno.py         # CNAB 240 — processa arquivo de retorno do banco
│   ├── contrato_pdf.py         # Contratos CLT PDF: experiência/determinado/temporário/indeterminado
│   ├── dirf.py                 # DIRF — informe de rendimentos + IRRF anual
│   ├── gfip.py                 # GFIP/SEFIP — guia FGTS + INSS patronal + .SEF
│   ├── esocial.py              # e-Social: S-1200, S-2200, S-2210 CAT, S-2230, S-2240, S-2299
│   ├── efd_reinf.py            # EFD-Reinf: R-1000 (contribuinte), R-2010 (serv. tomados), R-9001 (fechamento)
│   ├── rais.py                 # RAIS — GDRAIS Genérico (tab-delimitado) + Excel de revisão
│   ├── caged.py / cat.py / ppp.py / quota_social.py
│   │
│   ├── # — RH Estratégico —
│   ├── cargos_salarios.py / avaliacao_desempenho.py / pdi.py / nine_box.py
│   ├── sucessao.py / turnover_risco.py / heatmap_absenteismo.py
│   ├── relatorio_turnover.py   # DB/cálculos turnover (UI em relatorio_turnover_ui.py)
│   ├── relatorio_turnover_ui.py # Gráficos Plotly + aba_turnover()
│   ├── gestao_contratos.py     # Contratos RH: alertas 30/60/90d, renovação automática
│   ├── pesquisa_clima.py       # Pesquisa de clima + NPS; tabelas pesquisa_clima/questoes/respostas
│   ├── burnout_detector.py / retencao_proativa.py / analytics_ia.py
│   ├── chatbot_rh.py           # Tool calling (9 ferramentas) + facade aba_chatbot_rh()
│   ├── chatbot_rh_ui.py        # UI Streamlit (_painel_cid_analise, aba_chatbot_rh)
│   ├── llm_local.py            # chamar_groq(), buscar_web()
│   ├── ocorrencias_nlp.py      # 3 tiers: Claude → Groq → regras
│   ├── dashboard_alertas.py    # AlertaRH, GeradorAlertasRH, alertas_experiencia_vencendo + facade aba_alertas()
│   ├── dashboard_alertas_ui.py # UI Streamlit (cards, filtros, export CSV, aba_alertas)
│   │
│   ├── # — SST / Compliance —
│   ├── epi.py / cursos_nr.py / cursos_nr_ui.py
│   ├── pcmso.py                # DB PGRTR/PCMSO/LTCAT + facade aba_pcmso()
│   ├── pcmso_ui.py             # UI Streamlit (seções de upload, vigência, funções, aba_pcmso)
│   ├── ocorrencias.py / ocorrencias_db.py / ocorrencias_pdf.py / ocorrencias_ui.py
│   ├── nr31.py / wbgt.py / dds.py / ferramentas.py
│   ├── transporte_nr31.py / agenda_exames.py
│   │
│   ├── # — Infraestrutura —
│   ├── backup.py / gerenciar_backups.py / recuperacao_emergencia.py
│   ├── storage_drive.py        # Google Drive: backup + pasta digital funcionários
│   │                           # garantir_pasta_funcionario_drive(nome_san) → folder_id
│   │                           # url_pasta_funcionario_drive(nome_san) → webViewLink
│   ├── changelog_ui.py         # Leitor CHANGELOG.md com expanders por versão
│   ├── pwa.py                  # PWA manifest + service worker; fallback Blob URL no cloud
│   ├── health.py               # Painel saúde do sistema; _validar_identificador() nas queries
│   ├── setup_wizard.py         # Wizard 3 passos (empresa → jornada → confirmar); wizard_concluido()
│   ├── assistente_folha.py     # Assistente folha via ponto: apurar_ponto(), calcular_previa(), lancar_folha()
│   └── menu_config.py          # ABAS_CATEGORIAS, favoritos, construir_menu_agrupado()
└── config/
    └── menu_ordem.json         # 90 itens, UTF-8 puro
```

---

## Modos de execução

| Modo | Como iniciar | Bind | Caso de uso |
| ------ | ------------- | ------ | ------------- |
| Desktop | `KITAGAWA.exe` | 127.0.0.1 | 1 PC, janela nativa pywebview |
| Servidor | `KITAGAWA.exe --servidor` | 0.0.0.0 | Múltiplos PCs via navegador |
| Servidor + boot | `KITAGAWA.exe --servidor --startup` | 0.0.0.0 | Auto-inicia com Windows |

Porta: **8501** (fixa). `iniciar_streamlit_thread()` roda Streamlit in-process via `streamlit.web.bootstrap.run()`. `_internal/` contém Python runtime completo — nenhuma instalação no cliente.
