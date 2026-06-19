## PGRTR · PCMSO · LTCAT — Programas Técnicos de SST

Módulo centralizado para gestão dos três programas técnicos obrigatórios de Segurança e Saúde no Trabalho da empresa Irmãos Kitagawa Ltda.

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

Exibe e exporta a tabela de periodicidade de exames no formato do PCMSO oficial:

- Visualização por função com exames, riscos e frequências
- Colunas AD / PR / RT / MR / DM marcadas por função
- Exportação em **Excel (.xlsx)** formatado e pronto para arquivamento

```
📋 Planilha de Periodicidade → "📥 Exportar Planilha (.xlsx)"
```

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
No banco SQLite do sistema (incluídos no backup automático) e copiados automaticamente para `uploads/PGRTR,PCMSO,LTCAT/` em disco.

**Posso ter mais de um PCMSO ativo?**
O sistema armazena todos — o painel de vigência exibe sempre o mais recente. Versões antigas ficam disponíveis para download no histórico.

**O sistema avisa quando o prazo está vencendo?**
Sim. Os alertas do dashboard (🔔 Alertas) incluem documentos SST com vencimento próximo.
