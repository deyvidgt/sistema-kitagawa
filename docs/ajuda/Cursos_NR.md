# Cursos e Treinamentos NR

## O que é

O módulo **Cursos e Treinamentos NR** controla os treinamentos obrigatórios das **Normas Regulamentadoras** do Ministério do Trabalho e Emprego por colaborador. Registra data de realização, vencimento e emite alertas antes do prazo expirar — inclusive na Página Inicial do sistema.

---

## Normas Regulamentadoras Suportadas

| NR    | Tema                                                     | Validade Padrão |
|-------|----------------------------------------------------------|-----------------| 
| NR-01 | Disposições Gerais e Gerenciamento de Riscos Ocupacionais | 24 meses        |
| NR-06 | Equipamentos de Proteção Individual (EPI)                | 12 meses        |
| NR-07 | PCMSO — Programa de Controle Médico de Saúde Ocupacional | 12 meses        |
| NR-11 | Transporte, Movimentação e Manuseio de Materiais         | 36 meses        |
| NR-12 | Segurança no Trabalho em Máquinas e Equipamentos         | 12 meses        |
| NR-17 | Ergonomia                                                | 24 meses        |
| NR-23 | Proteção Contra Incêndios                                | 12 meses        |
| NR-26 | Sinalização de Segurança                                 | 24 meses        |
| NR-31 | Segurança e Saúde no Trabalho na Agricultura e Pecuária  | 36 meses        |
| NR-35 | Trabalho em Altura                                       | 24 meses        |

> A validade pode ser ajustada por registro caso a empresa ou instrução normativa específica defina prazo diferente.

---

## Registrar Treinamento

```
🎓 Cursos NR → "📝 Registrar"
  - Funcionário *
  - Norma Regulamentadora *
  - Data de Realização *
  - Validade em meses (preenchida automaticamente, ajustável)
  - Instrutor / Responsável
  - Carga Horária
  - Nº do Certificado
  - Instituição Formadora
  - Observações
  - Certificado PDF/imagem (opcional — armazenado no banco)
  → "💾 Salvar Treinamento"
```

O sistema calcula e exibe a **data de vencimento automaticamente** ao preencher a data de realização e o prazo de validade.

### Salvamento automático do certificado

Ao anexar um certificado PDF durante o registro, o arquivo é salvo automaticamente em:

```
exports/funcionarios/{Nome}/Cursos NR/{nome_do_arquivo}.pdf
```

O arquivo fica disponível para acesso direto pelo Windows Explorer, sem nenhuma ação extra. A ficha também fica acessível em **📁 Arquivo Digital → selecione o funcionário → aba 🎓 Cursos**.

---

## Consultar Treinamentos

```
🎓 Cursos NR → "🔍 Consultar"
  Filtros disponíveis:
    👤 Funcionário — todos ou individual
    📋 Norma      — todas ou NR específica
    🔴 Status     — Vencidos / Críticos / Atenção / Válidos
```

### Status de Vencimento

| Símbolo | Significado                    |
|---------|--------------------------------|
| 🟢      | Válido — mais de 60 dias       |
| 🟡      | Atenção — vence em até 60 dias |
| 🟠      | Crítico — vence em até 30 dias |
| 🔴      | Vencido                        |

---

## Alertas na Página Inicial

O sistema monitora automaticamente todos os treinamentos e exibe alertas proativos na **🏠 Página Inicial** e no **📊 Dashboard → Alertas**:

| Situação | Severidade | Ação sugerida |
|----------|-----------|--------------|
| Treinamento vencido | 🔴 Alta | Agendar reciclagem imediatamente |
| Vence em até 15 dias | 🔴 Alta | Agendar treinamento com urgência |
| Vence em até 30 dias | 🟠 Média | Planejar reciclagem |

Não é necessário abrir a aba de Cursos NR para saber quem está com treinamento vencido.

---

## Histórico por Funcionário

```
🎓 Cursos NR → "👤 Por Funcionário"
  → Selecione o colaborador
  → Visualize todos os treinamentos em cards com status visual
  → "📄 Gerar PDF do Histórico" — relatório completo com espaço para assinatura
```

---

## Exportação

| Formato | Conteúdo |
|---------|----------|
| **Excel** | Todos os registros filtrados com status de vencimento |
| **PDF por funcionário** | Histórico completo com espaço para assinatura |
| **Certificado original** | Download do arquivo anexado no registro |

---

## Integração com PGRTR / PCMSO

Os treinamentos cadastrados aqui são os mesmos exigidos pelo **PGRTR** (NR-31) da Fazenda Santo Amaro. As NRs obrigatórias para a colheita de cana estão pré-configuradas com os prazos corretos.

Para ver a matriz completa de treinamentos exigidos pelo PGRTR vigente, acesse **📋 PGRTR / PCMSO / LTCAT**.
