# Ponto App Móvel

Exibe e gerencia os registros de ponto enviados pelo aplicativo móvel (Google Apps Script / planilha).

## Como funciona

O aplicativo instalado no celular dos funcionários (ou supervisores) registra:
- Entrada e saída do turno
- Leitura de horímetro de máquinas
- Frente de serviço e propriedade

Os dados chegam via **Google Sheets** e são importados automaticamente para o banco local a cada sincronização.

## Sincronização manual

1. Acesse **Ponto App Móvel**
2. Clique em **⬇️ Sincronizar agora** para forçar a importação imediata
3. Os novos registros aparecem na tabela com a coluna **Origem = app**

## Filtros disponíveis

- Período (data inicial e final)
- Nome do funcionário
- Máquina / equipamento
- Frente de serviço

## Horímetro

A aba **Horímetro** mostra a última leitura de entrada e saída de cada máquina, com o total de horas trabalhadas por equipamento no período.

## Configuração da planilha

Para conectar uma nova planilha Google Sheets:
1. Vá em **Configurações** → **Integrações**
2. Cole a URL pública da planilha GAS no campo **URL do Ponto App**
3. Salve — a sincronização automática ocorre a cada 5 minutos

## Dicas

- Os registros importados do app são marcados como `origem = app` e ficam separados dos registros feitos manualmente em **Registrar Ponto**.
- Use **Relatórios de Ponto** para consolidar registros do app com os manuais em um único relatório.
