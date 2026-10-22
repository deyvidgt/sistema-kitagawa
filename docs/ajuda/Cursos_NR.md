# 🎓 Cursos e Treinamentos NR

> **📌 Em resumo:** controla os **treinamentos de cada funcionário** — os obrigatórios das **Normas Regulamentadoras** (NR-31, NR-12, NR-35, NR-06…) e outros cursos (direção defensiva, integração…). Calcula o **vencimento** de cada um, avisa quem está vencido ou vencendo (inclusive no Início), mostra a **conformidade por NR**, gera o **histórico em PDF** e importa treinamentos coletivos em lote. O curso **NR-31** daqui também é conferido pelo módulo de **Insumos** antes de alguém aplicar agrotóxico.
>
> **Quem usa:** técnico de segurança e RH. **Onde fica:** menu **🎓 Cursos NR** (ou o botão 🎓 no cartão do funcionário).

<!-- print -->

| Aba | Para que serve |
|---|---|
| 📝 **Registrar** | Lançar um treinamento (NR ou outro) |
| 🔍 **Consultar** | Filtrar por funcionário, tipo, NR e status; corrigir ou inativar registro |
| 👤 **Por Funcionário** | Cartões com todos os cursos de uma pessoa e PDF do histórico |
| 🚨 **Alertas** | Vencidos e vencendo nos próximos 60 dias |
| 📊 **Conformidade** | Situação de cada NR na equipe e resumo dos outros treinamentos |
| 📦 **Importar em Lote** | Treinamento coletivo: planilha ou vários certificados |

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
  - Tipo: 📋 Norma Regulamentadora (NR)  ou  🚗 Outros Treinamentos
  - Funcionário *
  - Norma Regulamentadora * e Treinamento *   (em "Outros": Nome do curso *)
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

Ao anexar um certificado durante o registro, o arquivo vai sozinho para a pasta **Cursos NR** do funcionário (Google Drive na nuvem, ou disco no computador). Ele também aparece em **📋 Ficha do Funcionário → 🗂️ Ficha Detalhada → 🎓 Cursos**.

Treinamentos **sem vencimento** (ex.: integração) mostram *"Sem vencimento — treinamento permanente"*.

Para corrigir ou tirar um registro lançado errado: **🔍 Consultar** → embaixo da tabela, **✏️ Corrigir ou inativar um treinamento** (passo a passo em *Corrigir ou inativar*, abaixo).

---

## Consultar Treinamentos

<!-- print: Cursos_NR_Consultar | 🔍 Consultar -->

```
🎓 Cursos NR → "🔍 Consultar"
  Filtros disponíveis:
    👤 Funcionário — todos ou individual
    📋 Norma      — todas ou NR específica
    🔴 Status     — Vencidos / Críticos / Atenção / Válidos
```

### Corrigir ou inativar
Embaixo da tabela, Abra **✏️ Corrigir ou inativar um treinamento**, escolha o registro em **Registro**, corrija data de realização, validade (meses; 0 = não vence), instrutor, instituição, carga horária, nº do certificado ou observação e clique em **💾 Salvar alterações**. O **vencimento é recalculado** sozinho. Treinamento não se apaga: para tirar um lançamento errado das contas, desmarque **Registro ativo** e salve.

### Status de Vencimento

| Símbolo | Significado                    |
|---------|--------------------------------|
| 🟢      | Válido — mais de 60 dias       |
| 🟡      | Atenção — vence em até 60 dias |
| 🟠      | Crítico — vence em até 30 dias |
| 🔴      | Vencido                        |

---

## Alertas na Página Inicial

<!-- print: Cursos_NR_Alertas | 🚨 Alertas -->

O sistema monitora automaticamente todos os treinamentos e exibe alertas proativos na **🏠 Página Inicial** e no **📊 Dashboard → Alertas**:

| Situação | Severidade | Ação sugerida |
|----------|-----------|--------------|
| Treinamento vencido | 🔴 Crítica | Agendar reciclagem imediatamente |
| Vence em até 30 dias | 🔴 Crítica | Agendar reciclagem com urgência |
| Vence em até 90 dias | 🟠 Alta | Planejar reciclagem |

(Na própria tela de Cursos NR, a aba 🚨 Alertas mostra os vencidos e os que vencem em até **60 dias**.)

Não é necessário abrir a aba de Cursos NR para saber quem está com treinamento vencido.

---

## Histórico por Funcionário

<!-- print: Cursos_NR_Por_Funcionario | 👤 Por Funcionário -->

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

## Importar em lote (treinamento coletivo)

<!-- print: Cursos_NR_Importar_em_Lote | 📦 Importar em Lote -->

- **📊 Via Planilha**: **⬇️ Baixar modelo Excel** → preencha uma linha por participante → **📎 Upload da planilha** → **💾 Importar N curso(s)**.
- **📎 Arquivo por Arquivo**: envie vários certificados; para cada um informe funcionário, código da NR, nome do curso, data, validade e carga horária → **💾 Salvar**.

---

## Integração com outros módulos

- **🌱 Insumos Agrícolas**: ao registrar uma saída de agrotóxico, o sistema confere o **NR-31** do aplicador aqui e avisa se não tem curso, se venceu ou se vence em 30 dias.
- **📋 PGRTR / PCMSO / LTCAT**: os treinamentos exigidos pelo PGRTR (NR-31) são os mesmos registrados aqui.

Para ver a matriz completa de treinamentos exigidos pelo PGRTR vigente, acesse **📋 PGRTR / PCMSO / LTCAT**.

---

### As outras abas da tela

**📊 Conformidade**

<!-- print: Cursos_NR_Conformidade | 📊 Conformidade -->
