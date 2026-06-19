# 🏛️ e-Social XML

## O que é
Geração de arquivos XML para envio ao **e-Social** (versão S-1.3): admissão (S-2200) e demissão (S-2299).

## Eventos suportados
| Evento | Descrição |
|--------|-----------|
| **S-2200** | Cadastramento inicial do vínculo (admissão) |
| **S-2299** | Desligamento do vínculo (demissão) |

## Como gerar
1. Acesse **e-Social XML**
2. Selecione o funcionário e o tipo de evento
3. Revise os dados obrigatórios (PIS/PASEP, categoria, CBO)
4. Selecione o ambiente: **Produção** ou **Teste**
5. Clique em **Gerar XML**
6. Baixe o arquivo `.xml` para envio via portal eSocial

## Dados obrigatórios no cadastro do funcionário
- PIS/PASEP
- CBO da função
- Categoria e-Social (padrão: `01` — empregado CLT)

Preencha em **Funcionários → Editar → aba Obrigações Legais**.

## Atenção
Este módulo gera os arquivos — o envio ao portal e-Social é feito manualmente pelo contador/DP.
