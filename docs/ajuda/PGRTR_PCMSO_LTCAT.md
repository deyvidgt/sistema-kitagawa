# 📋 PGRTR · PCMSO · LTCAT — Programas Técnicos de SST

> **📌 Em resumo:** guarda os **três documentos técnicos obrigatórios de SST** — **PGRTR** (riscos do trabalho rural, NR-31), **PCMSO** (exames médicos, NR-07) e **LTCAT** (laudo para aposentadoria especial) — com o PDF, a vigência e o responsável técnico; mostra no topo se cada um está **válido, vencendo ou vencido**; registra o médico e as **funções do PCMSO** (riscos, exames e periodicidade) e exporta a **planilha de periodicidade** em Excel.
>
> **Quem usa:** técnico/engenheiro de segurança, RH e médico do trabalho. **Onde fica:** menu **📋 PGRTR / PCMSO / LTCAT**.

<!-- print -->

---

### Documentos Gerenciados

| Programa | Base Legal | Validade | Responsável |
|----------|-----------|----------|-------------|
| **PGRTR** — Programa de Gerenciamento de Riscos no Trabalho Rural | NR-01 / Portaria SEPRT 6.730/2020 | 12 meses | Engenheiro de Segurança |
| **PCMSO** — Programa de Controle Médico e Saúde Ocupacional | NR-07 / Portaria 3.214/78 | 12 meses | Médico do Trabalho |
| **LTCAT** — Laudo Técnico das Condições Ambientais do Trabalho | Art. 58 Lei 8.213/91 | 12 meses | Engenheiro / Médico |

---

### Como Acessar

```
🩺 PGRTR / PCMSO / LTCAT (menu lateral)
```

---

### Painel de Vigência

Ao abrir o módulo, três cards mostram o status atual de cada documento:

| Cor / Ícone | Significado |
|-------------|------------|
| ✅ Verde | Válido — mais de 90 dias |
| ⚠️ Laranja | Atenção — vence em até 90 dias |
| 🔴 Vermelho | Crítico — vence em até 30 dias |
| ❌ Cinza/Vermelho escuro | Vencido |

---

### Tab 1 — Documentos

Para cada programa (PGRTR, PCMSO, LTCAT):

**Cadastrar novo documento:**
1. Clique na sub-aba **"➕ Novo [TIPO]"**
2. Informe: ano base, datas de início e fim da vigência
3. Informe o responsável técnico e registro profissional (CRM / CREA)
4. Faça upload do PDF
5. Clique em **"💾 Salvar"**

**Documentos cadastrados:**
- Visualize status de vigência de cada versão
- Baixe o PDF original com **"⬇️ Baixar"**
- Remova versões desatualizadas com **"🗑️ Remover"**

---

### Tab 2 — Dados do PCMSO

<!-- print: PGRTR_PCMSO_LTCAT_Dados_do_PCMSO | 🩺 Dados do PCMSO -->

Registra as informações estruturadas do PCMSO sem depender do PDF:

**Médico Responsável**
- Nome, CRM, telefone, e-mail e período de vigência do contrato

**Funções cobertas**
Para cada cargo (Tratorista, Operador de Colheitadeira, Mecânico etc.):
- Quantidade de colaboradores (Masc./Fem.)
- Riscos ocupacionais identificados
- Exames complementares obrigatórios
- Frequência dos periódicos (6, 12, 24 ou 36 meses)
- Tipos de exame aplicáveis (Admissional, Periódico, Retorno, Mudança, Demissional)

**Exames padrão disponíveis:**
Exame Clínico · Acuidade Visual · Audiometria · Espirometria · ECG · EEG · Glicemia · Hemograma · Chagas RFC

---

### Tab 3 — Planilha de Periodicidade

<!-- print: PGRTR_PCMSO_LTCAT_Planilha_de_Periodicidade | 📋 Planilha de Periodicidade -->

Exibe e exporta a tabela de periodicidade de exames no formato do PCMSO oficial:

- Visualização por função com exames, riscos e frequências
- Colunas AD / PR / RT / MR / DM marcadas por função
- Exportação em **Excel (.xlsx)** formatado e pronto para arquivamento

```
📋 Planilha de Periodicidade → "📥 Exportar Planilha (.xlsx)"
```

> Atalho: em **🩺 Dados do PCMSO › ⚡ Importar cargos padrão do PGRTR Kitagawa**, o botão **📋 Importar todos os cargos do PGRTR** pré-carrega os 8 cargos do PGRTR 2025/2026 com riscos e exames.

---

### Relação com Outras Abas

- **🩺 Atestados** — ASOs gerados a partir dos exames do PCMSO
- **🦺 EPI** — Fichas de EPI referenciadas no PGRTR
- **🎓 Cursos NR** — Treinamentos obrigatórios definidos no PGRTR/PCMSO
- **📁 Arquivo Digital** — Laudos PPRA/PCMSO também podem ser arquivados individualmente por colaborador
- **🔥 Burnout** — Dados de saúde mental complementam o PCMSO (NR-07 Riscos Psicossociais)

---

### Perguntas Frequentes

**Preciso cadastrar um novo documento todo ano?**
Sim. O PCMSO e o PGRTR têm vigência anual. Ao final do período, cadastre o documento renovado — os anteriores ficam no histórico para fins de auditoria trabalhista.

**Os documentos ficam salvos onde?**
No banco do sistema (incluídos no backup da nuvem) e, quando disponível, também numa cópia em disco/pasta do sistema.

**Posso ter mais de um PCMSO ativo?**
O sistema armazena todos — o painel de vigência exibe sempre o mais recente. Versões antigas ficam disponíveis para download no histórico.

**O sistema avisa quando o prazo está vencendo?**
Sim, no **painel de vigência no topo desta tela** (verde, laranja até 90 dias, vermelho até 30 dias, vencido). Esses documentos **não** entram nos alertas do Início nem no Compliance SST — abra esta tela todo mês.
