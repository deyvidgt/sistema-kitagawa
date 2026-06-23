## PPP — Perfil Profissiográfico Previdenciário

Geração do PPP individual conforme **IN INSS 128/2022** e **Resolução CNPS 1.316/2017**.

---

### O que é o PPP

O PPP é o documento que comprova as condições de trabalho de cada colaborador ao longo do vínculo empregatício. É emitido obrigatoriamente:

- Na **rescisão** (independente do motivo)
- Quando o colaborador solicitar para instruir pedido de **aposentadoria especial**
- A qualquer momento mediante solicitação fundamentada do empregado

---

### Informações Contidas no PPP

| Seção | Dados |
|-------|-------|
| **Identificação** | Nome, CPF, NIT/PIS, data nascimento, data admissão/saída |
| **Atividades** | Função, CBO, setor, período de cada atividade exercida |
| **Agentes nocivos** | Agentes físicos, químicos, biológicos com intensidade/concentração |
| **EPIs utilizados** | Lista de EPIs por agente, com CA e eficácia |
| **Exames médicos** | ASOs realizados (admissional, periódico, demissional) |
| **Responsável técnico** | Médico do trabalho ou engenheiro de segurança (CREA/CRM) |

---

### Gerar PPP

```
📋 PPP → selecione o funcionário

  → O sistema preenche automaticamente:
    • Dados pessoais do cadastro
    • Histórico de funções e setores
    • EPIs entregues (módulo 🦺 EPI)
    • ASOs realizados (📅 Agenda de Exames)
    • Agentes de risco do LTCAT/PPRA (📋 PGRTR / PCMSO / LTCAT)

  → Revise e complete os campos não preenchidos automaticamente
  → "📄 Gerar PPP PDF"
```

---

### Pré-requisitos para PPP Completo

Para que o PPP seja gerado sem campos em branco, preencha com antecedência:

- [ ] **EPI**: todos os EPIs entregues ao colaborador cadastrados com CA
- [ ] **Agenda de Exames**: todos os ASOs do vínculo registrados
- [ ] **LTCAT/PPRA**: agentes de risco por setor/função cadastrados
- [ ] **Histórico Salarial**: registros de promoção/mudança de função com data

---

### Prazo de Entrega ao Colaborador

| Situação | Prazo |
|----------|-------|
| Rescisão | No ato da homologação / rescisão |
| Aposentadoria especial | Imediato após solicitação |
| Solicitação avulsa | Até **15 dias** da solicitação |

> Não emitir o PPP no prazo: **multa de R$ 1.812,87 por empregado** (NR aplicável + arts. 47 e 630 da CLT).

---

### Conservação

O empregador deve conservar cópia do PPP por **mínimo de 20 anos** após o desligamento.

---

### Integração com eSocial

A partir do **eSocial S-2240**, os dados de agentes nocivos são enviados diretamente ao INSS. O PPP gerado pelo sistema é compatível com os campos do evento S-2240.
