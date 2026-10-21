# CLAUDE.md — módulos de estoque (`modulos/`)

Carregado quando a sessão mexe em `modulos/`. Regras gerais no CLAUDE.md da raiz.

## Módulos de estoque (`modulos/`, unificados em 2026-10-08; abastecimento em 2026-10-12)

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
