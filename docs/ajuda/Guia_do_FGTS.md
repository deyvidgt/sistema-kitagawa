# 🏦 Guia do FGTS Digital (GFD)

## O que é

Módulo de gestão das Guias do FGTS Digital — rastreamento de recolhimentos mensais, alertas de vencimento e histórico financeiro do FGTS da empresa.

O FGTS corresponde a **8% da remuneração** de cada trabalhador, depositado mensalmente pelo empregador na Caixa Econômica Federal. O vencimento é sempre no **dia 20 do mês seguinte** à competência.

---

## Dois documentos importantes

| Documento | O que é | Onde fica |
|---|---|---|
| **GFD (boleto)** | Guia de pagamento com QR Code PIX | `exports/GUIA DO FGTS/FGTS_YYYY-MM.pdf` |
| **Relatório de Detalhe** | Lista todos os 35 funcionários com salário e FGTS individual | `exports/GUIA DO FGTS/Relatorio_GFD_YYYY-MM.pdf` |

---

## Funcionalidades

**Histórico de guias:**
- Todas as competências registradas com valor, trabalhadores e status
- 🟢 Pago | 🟡 Vence em breve | 🔴 Vencida

**Marcar como paga:**
- Selecione a competência pendente, informe a data de pagamento e confirme

**Registrar nova guia:**
- Formulário com competência, valor, vencimento e upload do PDF
- Salvamento automático em `exports/GUIA DO FGTS/`

**Dashboard:**
- Gráfico de evolução mensal do FGTS (mensal + rescisório)
- Resumo por ano com total recolhido e média de trabalhadores

**Alertas automáticos:**
- Guias com vencimento em ≤ 15 dias aparecem no **Dashboard → Alertas**
- Nível crítico (🔴) quando vence em ≤ 5 dias ou já vencida

---

## Importação em lote

Para registrar uma guia via script:

```
python utils/importar_fgts_lote.py           # dry-run
python utils/importar_fgts_lote.py --commit  # grava
```

Para importar o relatório de detalhe com salários de todos os funcionários:

```
python utils/importar_relatorio_fgts.py           # dry-run
python utils/importar_relatorio_fgts.py --commit  # grava
```

O relatório de detalhe atualiza automaticamente o salário e o histórico salarial de cada funcionário.

---

## Informações da empresa Kitagawa

| Campo | Valor |
|---|---|
| CPF/CNPJ Empregador | 251.417.548-80 |
| Nome | MARCELO KITAGAWA |
| Trabalhadores | 35 (competência 04/2026) |
| Valor guia 04/2026 | R$ 7.703,58 |
| Vencimento | 20/05/2026 |

---

## Base legal

- Lei 8.036/1990 — Lei do FGTS
- Circular CEF 860/2015 — regras de recolhimento
- Multa por atraso: 0,07% ao dia + correção monetária TR
