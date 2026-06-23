## Afastamentos e Licenças

Registro de afastamentos com integração ao espelho de ponto e cálculo de benefícios INSS.

---

### Tipos de Afastamento

| Tipo | Base Legal | Pago por |
|------|-----------|----------|
| **Auxílio-doença** | CLT art. 476 + Lei 8.213/91 | INSS (a partir do 16º dia) |
| **Acidente de trabalho** | Lei 8.213/91 art. 86 | INSS (a partir do 1º dia) |
| **Licença-maternidade** | CLT art. 392 | INSS (120 dias) |
| **Licença-paternidade** | CF art. 7° XIX | Empresa (5 dias) |
| **Licença não remunerada** | CLT art. 476 | Não pago |
| **Afastamento disciplinar** | CLT art. 474 | Não pago (suspensão) |
| **Outros** | Campo livre | Configurável |

---

### Registrar Afastamento

```
📋 Afastamentos → aba "➕ Novo Afastamento"

  Funcionário:     selecione na lista
  Tipo:            escolha na lista acima
  Data de início:  primeiro dia do afastamento
  Data de retorno: data prevista (atualize quando souber a real)
  CID:             código CID-10 (se aplicável — atestado médico)
  Número B.:       número do benefício INSS (quando concedido)
  Observações:     detalhes adicionais

  Clique em "💾 Salvar"
```

> Para **acidente de trabalho** registre também a CAT em **CAT → Nova CAT** antes de registrar o afastamento.

---

### Impacto no Ponto e Folha

- Dias de afastamento ficam marcados automaticamente como "AFASTAMENTO" no espelho de ponto
- Absenteísmo: dias afastados **não** contam como falta para efeito de abono
- Folha: o sistema sinaliza o período para exclusão manual do cálculo (INSS paga diretamente)

---

### Acompanhar Afastamentos Ativos

```
📋 Afastamentos → aba "📋 Em andamento"

  Lista todos os afastamentos sem data de retorno ou com retorno futuro
  Filtros: por tipo, período, setor
  → "✅ Registrar Retorno" quando o colaborador voltar ao trabalho
```

---

### Histórico e Relatório

```
📋 Afastamentos → aba "🔍 Histórico"

  Filtros: colaborador, tipo, período
  → Exportar Excel com todos os campos
  → Visualizar duração total por colaborador
```

---

### Integração com outros módulos

| Módulo | Integração |
|--------|-----------|
| **CAT** | Acidente → registre CAT antes do afastamento |
| **PPP** | Afastamentos por doença ocupacional alimentam o PPP |
| **Folha Mensal** | Período afastado aparece como alerta no fechamento |
| **Auditoria** | Todo registro e alteração fica logado com usuário e data |
