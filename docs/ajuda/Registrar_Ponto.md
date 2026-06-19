## Registrar Ponto

O sistema oferece seis formas de lançamento de ponto. Escolha a que melhor se adapta à rotina da empresa.

---

### 1. Registro Manual (dia a dia)

Ideal para lançamentos pontuais ou correções.

```
✏️ Registrar Ponto
  1. Selecione o funcionário na lista
  2. Escolha a data
  3. Preencha os horários:
     Entrada:         08:00
     Almoço (ida):    12:00  (opcional)
     Almoço (ret.):   13:00  (opcional)
     Saída:           17:00
  4. Clique em "💾 Salvar Registro"
```

> 💡 Se o colaborador não faz intervalo de almoço, deixe os campos em branco. O sistema aplica desconto automático de 1h para jornadas ≥ 4h quando não há batida de intervalo.

---

### 2. Geração Automática do Mês Inteiro

Gera todos os registros do mês em um único clique, respeitando escalas, férias e feriados.

```
✏️ Registrar Ponto → "📅 Gerar Registros do Mês Automaticamente"
  1. Selecione mês e ano
  2. Defina os horários padrão
  3. Clique em "🚀 Gerar e Salvar Registros do Mês"
```

> ⚠️ Se já existem registros no mês, o sistema pergunta antes de sobrescrever. Faça backup antes.

---

### 3. Importação por Foto — OCR Inteligente

Digitaliza folhas de ponto físicas usando reconhecimento de texto (OCR).

```
✏️ Registrar Ponto → "📸 Importação por Foto ou Planilha"
  1. Selecione o funcionário
  2. Faça upload da foto (.png ou .jpg)
     Dicas para melhor resultado:
     ✓ Iluminação uniforme, sem flash direto
     ✓ Câmera paralela ao papel, sem inclinação
     ✓ Papel plano, sem dobras ou amassados
  3. Clique em "📸 Processar com OCR"
  4. Revise os horários detectados antes de confirmar
```

---

### 4. Importação via Planilha Excel

```
✏️ Registrar Ponto → "📸 Importação por Foto ou Planilha"
  1. Selecione o funcionário
  2. Faça upload do .xlsx formatado
  3. Clique em "📊 Processar Excel"
```

---

### 5. Sincronização com Google Forms

Ideal se os colaboradores registram o ponto via formulário no celular.

```
Configuração única:
  1. Google Sheets → Arquivo → Publicar na Web → CSV
  2. Copie o link e cole em .streamlit/secrets.toml:
     GOOGLE_SHEET_URL = "https://docs.google.com/..."

Uso diário:
  Rodapé da barra lateral → "🔄 Sincronizar Pontos"
```

> A sincronização importa somente registros **novos** — nunca duplica.

---

### 6. QR Code pelo Celular

Veja a seção **📱 QR Ponto** para detalhes completos.

---

### Como Corrigir um Registro Já Salvo

```
📄 Relatórios de Ponto
  1. Selecione o colaborador e o mês
  2. Anote o ID do registro na tabela (coluna ID)
  3. Expanda "✏️ Gerenciar Registro Específico"
  4. Informe o ID → "🔧 Editar"
  5. Corrija os horários → "💾 Salvar Alterações"
```

O sistema recalcula automaticamente: horas normais, extras 50%, extras 100% e adicional noturno.

---

### Como Excluir um Registro

```
📄 Relatórios de Ponto → "✏️ Gerenciar Registro" → "🗑️ Excluir"
  1. Informe o ID do registro
  2. Clique em "🗑️ Excluir"
  3. Confirme na caixa de diálogo
```

> ⚠️ Exclusões são registradas na **Auditoria** com os dados completos do registro excluído.
