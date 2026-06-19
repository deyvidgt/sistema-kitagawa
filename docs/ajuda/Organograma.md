# 🔀 Organograma

## O que é
Visualização interativa da estrutura organizacional por setor, função e cadeia de gestores.

## Visualizações disponíveis
| Modo | Descrição |
|------|-----------|
| **Treemap Setor** | Área proporcional ao nº de funcionários por setor |
| **Sunburst** | Hierarquia radial setor → função |
| **Treemap Gestor** | Cadeia de gestão (requer `gestor_direto` preenchido) |

## Como usar
1. Acesse **Organograma** no menu
2. Escolha a visualização no seletor
3. Clique em um segmento para ver detalhes
4. Tabela resumo e lista completa abaixo do gráfico

## Pré-requisito para hierarquia de gestores
Preencha o campo **Gestor Direto** no cadastro de cada funcionário (aba Funcionários → editar). Sem esse dado, o treemap de gestor não mostrará hierarquia.

## Exportar
Passe o mouse sobre o gráfico Plotly → ícone 📷 no canto superior direito exporta PNG.
