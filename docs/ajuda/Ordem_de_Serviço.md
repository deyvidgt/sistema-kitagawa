# 📋 Ordem de Serviço — Segurança e Medicina do Trabalho

## O que é

A Ordem de Serviço (OS) de SST é **obrigatória por lei** para todos os funcionários — NR-01, item 1.7, letra "b", Portaria MTE 3.214/78. Deve ser elaborada pelo empregador, assinada pelo funcionário e arquivada.

> _"Constitui ato faltoso a recusa injustificada do empregado ao cumprimento desta Ordem de Serviço, sujeito a medidas disciplinares."_

---

## O que contém a OS Kitagawa

- **Responsabilidades do funcionário** — uso de EPI, submissão a exames, cumprimento das NRs
- **Proibições** — lista de condutas vedadas no trabalho
- **Riscos inerentes à função** — físicos, químicos, ergonômicos e de acidentes
- **Medidas preventivas** — EPIs obrigatórios listados por função
- **Punições** — advertência verbal → advertência escrita → suspensão → justa causa
- **Medicina do Trabalho** — obrigação de submissão aos exames periódicos
- **Termo de recebimento** — assinatura e data do funcionário

---

## Funcionalidades

**Listagem:**
- Todas as OS por funcionário e data
- Filtro por funcionário
- Indicação de assinada / não assinada

**Cadastro:**
- Vinculada a funcionário, função e obra/setor
- Upload do PDF assinado
- Salvo em `exports/ORDEM DE SERVIÇO/{Nome}/` e `exports/funcionarios/{Nome}/Ordem de Serviço/`

**Aba Pendentes:**
- Lista funcionários ativos **sem nenhuma OS registrada** — situação de risco legal
- Alerta para OS com mais de 365 dias (pode indicar mudança de função não registrada)

---

## Quando emitir nova OS

- **Admissão** — obrigatório antes do início das atividades
- **Mudança de função** — nova OS com os riscos da nova função
- **Mudança de obra / setor** — quando os riscos forem diferentes
- **Anualmente** — como boa prática, mesmo sem mudanças

---

## Importação em lote

```
python utils/importar_os_lote.py           # dry-run
python utils/importar_os_lote.py --commit  # grava
```

---

## Base legal

- NR-01, item 1.7, letra "b" — Portaria MTE 3.214/1978
- CLT, Art. 157 — obrigações do empregador em segurança do trabalho
- CLT, Art. 462 — descontos por danos causados pelo funcionário
