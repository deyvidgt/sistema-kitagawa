## Changelog — Histórico de Versões

Registro de todas as atualizações do Sistema Kitagawa.

---

### Como Acessar o Changelog Completo

```
⚙️ Sistema → "Changelog"
```

A tela de Changelog exibe o arquivo `CHANGELOG.md` com todas as versões, organizadas por data, com botão de download para referência offline.

---

### Versões Recentes

#### v2026.19 (2026-06-22)
- DDS — Diálogo Diário de Segurança com 14 temas e lista de participantes
- Migração 4.4: tabela `dds` + 2 índices
- Bug fix: `retencao_proativa.py` — `calcular_scores()` renomeado para `calcular_score_risco()`
- Bug fix: `importar.py` — NameError `st` corrigido
- Bug fix: `ferramentas.py` — `UPDATE...ORDER BY...LIMIT` → subquery
- Bug fix: `dirf.py` — CPF sem formatação corrigido

#### v2026.18 (2026-06-22)
- NR-31 Rural: checklist 27 itens, 6 categorias, histórico com % conformidade
- Ferramentas Rastreáveis: cadastro individual, ciclo entrega/devolução, inventário
- Monitoramento de Calor: WBGT (ISO 7243), limites NR-15 Quadro 3, preview antes de salvar
- Migração 4.3: 4 tabelas + 8 índices

#### v2026.17 (2026-06-22)
- Bug fixes: cnab.py (função duplicada), provisoes.py (13º invertido), dirf.py (WHERE tautológico)
- Bug fix: folha_mensal.py + afastamentos.py — calcular_inss/irrf importados do módulo correto
- Deduplicação FGTS_ALIQUOTA em 5 arquivos
- Filtros rápidos: funcionários, banco de horas, ocorrências, folha mensal, férias

#### v2026.16 (2026-06-20)
- Export multi-formato: Excel + CSV + PDF em 15 módulos
- Audit trail expandido: férias, histórico salarial, uniformes, ocorrências
- Rate limiting API: 120 req/60s por chave (sliding window)
- CNAB 240 integrado ao Fechamento de Mês
- PWA web: manifest via Blob URL (compatível com Streamlit Cloud)
- Testes: test_ppp.py (21) + test_recuperacao_emergencia.py (20)

#### v2026.15 (2026-06-20)
- 10 novos arquivos de teste (161 casos): provisões, jornada 12x36, 9-Box, PDI, avaliação 360°, heatmap, ocorrencias_nlp, CAGED, CAT, sucessão, onboarding, turnover, quota social, simulador, uploads, relatorios, migrations, folha mensal, constantes trabalhistas

#### v2026.14 (2026-06-20)
- 9 novos arquivos de teste (157 casos): aprovação, benefícios, export_utils, gestão de contratos, cargos e salários, agenda de exames, advertências, afastamentos, organograma

#### v2026.13 (2026-06-20)
- PWA instalável: manifest.json, ícones 192/512/512-maskable, service registration
- Botão "Instalar" no Chrome/Edge ao acessar via rede

#### v2026.11 (2026-06-20)
- Export multi-formato, changelog UI, CNPJ/CPF/PIS validação, RBAC admin
- CSS responsivo mobile (touch 44px, tabelas scroll horizontal)
- 94 testes novos: e-Social, CNAB, DIRF, GFIP

#### v2026.10 (2026-06-17)
- 9 módulos órfãos registrados, tela inicial redesenhada (home_v2)
- 28 novos arquivos de ajuda

#### v2026.9 (2026-06-17)
- 21 novos módulos RH Estratégico e Obrigações Legais
- Migração 4.0: 13 tabelas + 10 colunas em funcionários

---

> Para histórico completo de todas as versões, acesse **⚙️ Sistema → Changelog** no menu lateral.
