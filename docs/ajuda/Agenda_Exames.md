# 📅 Agenda de Exames

## O que é
Agendamento de exames ocupacionais (ASO) com geração automática de periódicos por risco NR-7 e lembrete via WhatsApp.

## Tipos de exame
| Tipo | Quando |
|------|--------|
| Admissional | Antes do início das atividades |
| Periódico | Conforme periodicidade NR-7 |
| Demissional | Antes do afastamento definitivo |
| Retorno ao trabalho | Após 30+ dias de afastamento |
| Mudança de função | Ao trocar cargo com risco diferente |

## Periodicidade NR-7 (geração automática)
| Risco | Periodicidade |
|-------|--------------|
| Baixo | Anual (até 45 anos) / Semestral (acima) |
| Médio | Semestral |
| Alto | Trimestral ou conforme PCMSO |

## Como agendar
1. Acesse **Agenda de Exames**
2. **Novo Exame** → funcionário, tipo, data, clínica
3. Salve

## Geração automática de periódicos
Clique em **Gerar Periódicos** — o sistema cria agendamentos para todos os funcionários com base no risco do cargo (PCMSO).

## Lembrete WhatsApp
Configure o número da clínica em **Configurações → WhatsApp** para enviar lembretes 7 dias antes do exame.

## Banco de dados
Tabela `agenda_exames` (migração 4.0). Índices `idx_agenda_func` e `idx_agenda_prev`.
