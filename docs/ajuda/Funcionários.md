## Gestão de Funcionários

Cadastro completo de todos os colaboradores da empresa, ativos e demitidos.

---

### Cadastrar um Novo Funcionário

```
👥 Funcionários → "➕ Adicionar Novo Funcionário"

Campos obrigatórios:
  Nome:          JOÃO DA SILVA (sempre maiúsculo)
  Função:        OPERADOR, TÉCNICO, SUPERVISOR...
  Turno:         T.A, T.B, T.C, ADM...
  Escala:        5x2, 6x1, 12x36, ADM...
  Data Admissão: dia/mês/ano da contratação
  Salário Base:  valor mensal em R$ (sem centavos se inteiro)

Campos opcionais (mas recomendados):
  CPF:              armazenado criptografado (LGPD)
  Matrícula:        código interno da empresa
  Telefone:         com DDD (ex.: 34 99999-9999)
  Equipe/Setor:     para agrupamento nos relatórios
  Tipo de contrato: CLT, PJ, Temporário...
  Contratado pelo proprietário: SIM/NÃO
```

---

### Seção "Documentos e Dados Complementares"

O formulário de edição inclui campos para o **Roteiro de Admissão**:

| Grupo | Campos |
|-------|--------|
| **CTPS / PIS** | RG, UF do RG, PIS/NIT, CTPS, Série, UF da CTPS |
| **Documentos** | Título de Eleitor, Zona, Seção |
| **Perfil** | Grau de Instrução, Estado Civil |
| **Trabalho** | Endereço, Horário de Trabalho, Sindicato |
| **Saúde / NR** | Agente Nocivo, qual agente, Dependentes (sal. família) |
| **Outros** | Reside em propriedade própria/alugada, Tipo de salário |

---

### Tipos de Escala Disponíveis

| Escala | Ciclo | Descrição |
|--------|-------|-----------|
| **5x2** | 7 dias | Seg.–sex. trabalha, sáb.–dom. folga (mais comum) |
| **6x1** | 7 dias | 6 dias trabalha, 1 folga |
| **4x2** | 6 dias | 4 dias trabalha, 2 folga |
| **12x36** | 2 dias | 12h trabalho, 36h folga |
| **24x48** | 3 dias | 24h trabalho, 48h folga |
| **ADM** | Fixo | Seg.–sex. normal, sáb.=H2, dom.=H3 |

---

### Editar um Funcionário

```
👥 Funcionários → localize o colaborador → "✏️ Editar"
  Altere os campos desejados → "💾 Salvar Alterações"
```

> Todas as edições são registradas na **Auditoria** com os valores anteriores e novos.

---

### Excluir um Funcionário

A exclusão usa **confirmação em 2 passos** para evitar acidentes:

```
1. Clique no ícone 🗑️ ao lado do colaborador
2. Aparece confirmação inline: "⚠️ Excluir NOME?"
3. Clique "✅ Sim, excluir" para confirmar
   ou "❌ Cancelar" para desistir
```

> Use **Demitir** (status) em vez de excluir para manter o histórico do colaborador.

---

### Demitir (Desativar) um Funcionário

```
👥 Funcionários → localize o colaborador → "🔴 Demitir"
  1. Informe a data de demissão
  2. Confirme a ação
```

O colaborador passa para o status "Demitido" e:
- Deixa de aparecer nas listas ativas
- Mantém todos os registros históricos
- Pode ser consultado em "Colaboradores Demitidos"

---

### Exportar Lista de Funcionários

```
Ativos:    👥 Funcionários → "📊 Exportar Ativos (Excel)"
Demitidos: "📊 Exportar Demitidos (Excel)"
Fichas:    "📄 Exportar Fichas PDF" → individual ou ZIP com todos
```

---

### Importar via Excel

```
👥 Funcionários → "📥 Importar via Excel"
  1. Clique em "📋 Baixar Modelo" para obter a planilha formatada
  2. Preencha com os dados de todos os colaboradores
  3. Faça upload → "🚀 Importar"
```

Colunas reconhecidas: nome, funcao, turno, tipo_escala, data_admissao, salario_base, equipe, matricula, telefone, cpf, cargo, salario, admissao (e variações com ou sem acento).

---

### Contratos em Experiência

O sistema alerta automaticamente quando um contrato de experiência está prestes a vencer (padrão: 7 dias antes). O alerta aparece na aba **Funcionários** e no **Dashboard**.
