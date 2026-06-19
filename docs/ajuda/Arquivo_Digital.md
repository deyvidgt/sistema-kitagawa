## Pasta Digital do Funcionário

Ficha completa e integrada de cada colaborador — reúne dados cadastrais, ASOs, EPI, cursos NR, ocorrências, documentos pessoais e arquivos em disco em uma única visão. Tudo linkado automaticamente: cada documento salvo em qualquer aba do sistema aparece aqui.

---

### Como Acessar

```
📁 Arquivo Digital → selecione o colaborador
```

> Ao abrir o módulo, o sistema cria automaticamente a pasta em disco para todos os funcionários cadastrados — não é necessária nenhuma ação manual.

---

### Estrutura da Ficha (7 abas)

| Aba | O que mostra |
|-----|-------------|
| **👤 Dados** | Cargo, setor, admissão, CPF, RG, salário e status |
| **🏥 ASO & Saúde** | ASOs em disco + atestados registrados no banco (total de dias de afastamento) |
| **🦺 EPI** | Entregas ativas com status de validade (🟢 regular / 🔴 vencido) |
| **🎓 Cursos NR** | Treinamentos com status de vencimento e carga horária |
| **⚠️ Ocorrências** | Advertências, suspensões e elogios com gravidade e status |
| **📁 Documentos** | RG, CTPS, contratos e outros documentos do banco |
| **💾 Arquivos em Disco** | Todos os arquivos físicos organizados por categoria, com download |

---

### Estrutura de Pastas em Disco

Cada funcionário tem sua pasta em `exports/funcionarios/{Nome}/` com 7 subcategorias:

```
exports/
  funcionarios/
    Vitor Manoel Maciel de Jesus Barbosa/
      ASO/                → Vitor_ASO_adm.pdf, Vitor_ASO_per.pdf …
      Atestados Médicos/  → atestados de afastamento
      EPI/                → ficha_epi_Vitor_2025-09-05.pdf
      Cursos NR/          → certificados NR-35, NR-31 …
      Ocorrências/        → documentos de advertência/suspensão
      Documentos Pessoais/→ RG, CTPS, contrato …
      Histórico/          → termos de advertência formais
```

> **Integração automática:** ao registrar um ASO em Atestados, salvar uma ficha de EPI, emitir um certificado em Cursos NR ou anexar um arquivo em Ocorrências, o documento vai automaticamente para a pasta correta do funcionário — sem ação extra.

---

### Padrão de Nomes para ASOs

Os ASOs são salvos com nomenclatura padronizada:

| Tipo | Nome do arquivo |
|------|----------------|
| ASO Admissional | `Vitor_ASO_adm.pdf` |
| ASO Periódico | `Vitor_ASO_per.pdf` |
| ASO Demissional | `Vitor_ASO_dem.pdf` |
| ASO Retorno ao Trabalho | `Vitor_ASO_ret.pdf` |
| ASO Mudança de Função | `Vitor_ASO_mdf.pdf` |

Conflitos de nome (dois arquivos com o mesmo nome) são resolvidos automaticamente com sufixo numérico: `Vitor_ASO_adm_1.pdf`.

---

### Como Adicionar Documentos

**Via upload na aba Pasta Digital:**

1. Acesse **📁 Arquivo Digital → 📤 Upload de Documentos**.
2. Selecione o colaborador.
3. Escolha o **tipo de documento** — o sistema inferirá a pasta correta.
4. Informe descrição e validade opcionais.
5. Faça o upload do arquivo (PDF, JPG, PNG — máx 10 MB).
6. Clique em **"📤 Salvar Documento"**.

O arquivo é salvo simultaneamente no banco de dados (para consulta online) e em disco (para acesso via Windows Explorer).

**Via upload direto na ficha (aba ASO & Saúde):**

Na aba 🏥 ASO & Saúde da ficha, há um expander **"➕ Adicionar ASO em disco"** para upload rápido com nomeação automática.

---

### Como Baixar Arquivos

- **Da ficha (aba 💾 Arquivos em Disco):** clique em ⬇️ ao lado do arquivo.
- **Abrindo a pasta:** clique em **"📂 Abrir pasta"** no cabeçalho da ficha — abre o Windows Explorer diretamente na pasta do funcionário.
- **Via download do banco:** aba 📁 Documentos → botão ⬇️.

---

### Tipos de Documento

**ASOs:**  
ASO Admissional · ASO Periódico · ASO Demissional · ASO Retorno ao Trabalho · ASO Mudança de Função

**Afastamentos:**  
Médico · Odontológico · Psicológico · Acidente de Trabalho · Maternidade/Paternidade · Acompanhamento Familiar

**Documentos pessoais:**  
RG / Identidade · CPF · CTPS · Contrato de Trabalho · Declaração de Residência · Outros

**SST:**  
Ficha de EPI · Certificado de Treinamento · Termo de Advertência

**Formatos aceitos:** PDF, PNG, JPG, JPEG (até 10 MB por arquivo).

---

### Armazenamento Duplo

| Local | Finalidade | Backup |
|-------|-----------|--------|
| **Banco SQLite** (BLOB) | Acesso online, consulta, alertas de validade | Incluído no backup automático do sistema |
| **Disco** `exports/funcionarios/` | Acesso direto via Explorer, compartilhamento, auditoria offline | Incluído no backup completo (ZIP com banco + pastas) |

> O backup completo (⚙️ Configurações e Backup → "💾 Criar Backup Agora") inclui tanto o banco quanto as pastas `uploads/` e `exports/funcionarios/`.

---

### Alertas de Validade

Documentos com data de validade são monitorados automaticamente:

- 🔴 **Vencido** — data de validade já passou
- 🟡 **Vence em breve** — dentro de 30 dias
- 🟢 **Regular** — válido com margem confortável

Acesse **📁 Arquivo Digital → ⚠️ Validade Próxima** para ver todos os documentos vencendo ou vencidos.

> Alertas críticos de EPI e ASO também aparecem na **🏠 Página Inicial** do sistema.

---

### Relação com Outras Abas

| Módulo | Integração |
|--------|-----------|
| **🏥 Atestados** | ASOs e atestados registrados aparecem na aba ASO & Saúde |
| **🦺 EPI** | Fichas de EPI geradas são salvas automaticamente na pasta EPI/ |
| **🎓 Cursos NR** | Certificados anexados vão para Cursos NR/ |
| **⚠️ Ocorrências** | Documentos anexados vão para Ocorrências/ ou Histórico/ |
| **⚙️ Backup** | Backup completo inclui banco + todas as pastas de arquivos |

---

### Perguntas Frequentes

**O limite de 10 MB é por arquivo ou por funcionário?**  
Por arquivo individual. Não há limite total por funcionário.

**Os documentos aparecem no backup?**  
Sim. O backup cobre tanto o banco SQLite (documentos em BLOB) quanto as pastas em disco (`exports/` e `uploads/`).

**Posso substituir um ASO desatualizado?**  
Sim. Na aba 🏥 ASO & Saúde, faça o upload do novo arquivo com o mesmo tipo — o sistema adiciona sufixo numérico para não sobrescrever. Para substituir completamente, marque **"Sobrescrever"** no upload.

**Como vejo os documentos sem abrir o sistema?**  
Pelo Windows Explorer, navegue até `[pasta do sistema]/exports/funcionarios/{Nome}/`. A estrutura de pastas reflete exatamente o que está no sistema.

**Os documentos do banco e os do disco ficam sincronizados?**  
O sistema salva nos dois lugares ao mesmo tempo no upload. Se um arquivo for adicionado manualmente no disco (via Explorer), ele não aparecerá no banco — use sempre o upload pelo sistema para manter a sincronia.
