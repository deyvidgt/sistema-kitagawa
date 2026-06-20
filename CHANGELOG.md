# Changelog — Sistema Kitagawa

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
