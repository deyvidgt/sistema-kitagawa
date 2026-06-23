## CAGED — Cadastro Geral de Empregados e Desempregados

Geração do arquivo de movimentação mensal de empregados conforme **Portaria SEPRT 1.127/2019**.

---

### O que é o CAGED

O CAGED registra **admissões e desligamentos** de empregados com carteira assinada (CLT). Deve ser entregue mensalmente ao **Ministério do Trabalho** até o dia **7 do mês seguinte** ao da movimentação.

> Desde 2020 o CAGED foi integrado ao **eSocial** — a entrega via arquivo texto ainda é aceita para empresas que optam pelo leiaute legado.

---

### Movimentações Registradas

| Tipo | Código | Quando gerar |
|------|--------|-------------|
| Admissão | 10 | Novo contrato CLT |
| Desligamento | 20 | Rescisão de qualquer tipo |
| Transferência | 30 | Mudança de CNPJ/filial |
| Reintegração | 40 | Retorno por decisão judicial |

---

### Gerar Arquivo CAGED

```
⚖️ CAGED → aba "📤 Gerar Arquivo"

  Competência:   mês/ano de referência (ex: 06/2026)
  CNPJ:          da empresa (preenche de Configurações)
  CEI/CAEPF:     quando aplicável (obra ou produtor rural)

  → "📥 Gerar CAGED" — baixa arquivo .txt no formato leiaute legado
```

O sistema busca automaticamente as admissões e desligamentos do período a partir dos registros de funcionários.

---

### Campos do Arquivo

Cada linha de movimentação contém:

| Campo | Formato | Origem |
|-------|---------|--------|
| PIS/PASEP | 11 dígitos | Cadastro do funcionário |
| CPF | 11 dígitos | Cadastro do funcionário |
| Nome | 40 chars (sem acentos) | Cadastro do funcionário |
| Data nascimento | DDMMAAAA | Cadastro do funcionário |
| CBO | 6 dígitos | Cadastro do funcionário |
| Salário | 12 chars (com centavos) | `salario_base` |
| Tipo emprego | 1 char | Categoria eSocial |
| Tipo movimentação | 2 chars | Admissão/Desligamento |

---

### Checklist antes de Gerar

- [ ] PIS/PASEP preenchido em todos os funcionários com movimentação
- [ ] CBO preenchido (código de 6 dígitos da CBO 2002)
- [ ] `salario_base` correto na data da admissão/desligamento
- [ ] Data de admissão ou data de demissão correta
- [ ] Categoria eSocial correta (empregado padrão = `101`)

---

### Onde Entregar

O arquivo gerado deve ser submetido no portal **eSocial (esocial.gov.br)** ou importado no sistema da empresa no INSS.

---

### Multa por Atraso

Entrega fora do prazo (após dia 7): **R$ 425,43** por movimentação não informada (acrescido de juros SELIC após 30 dias).
