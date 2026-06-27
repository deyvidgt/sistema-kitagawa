# EFD-Reinf

Gera os eventos da Escrituração Fiscal Digital de Retenções e Outras Informações Fiscais, obrigatória para empresas que contratam serviços com retenção de INSS ou IRRF.

## Eventos suportados

| Evento | Conteúdo |
|--------|----------|
| **R-1000** | Informações do contribuinte (cadastro da empresa) |
| **R-2010** | Serviços tomados com retenção (NFs de serviços contratados) |
| **R-9001** | Fechamento do período de apuração |

## Como gerar

1. Acesse **EFD-Reinf**
2. Selecione o **período de apuração** (competência mês/ano)
3. Selecione o evento desejado
4. Clique em **📄 Gerar XML** — o arquivo XML é criado no formato exigido pela Receita Federal
5. Transmita o XML via **e-CAC** ou pelo sistema do contador

## R-1000 (Contribuinte)

Enviado apenas na abertura da empresa no e-Social/EFD-Reinf e sempre que houver alteração cadastral. Inclui CNPJ, razão social, regime tributário e indicador de optante pelo Simples.

## R-2010 (Serviços tomados)

Informar NFs de prestadores de serviços sujeitos à retenção de INSS (11% ou 3,5%) ou IRRF. Cada NF vira um registro com CNPJ do prestador, valor bruto e valor retido.

## R-9001 (Fechamento)

Fecha o período declarado. Após o envio, nenhum evento do mês pode ser alterado sem retificação.

## Periodicidade

Mensal, até o dia **15** do mês seguinte ao da apuração.

## Dica

A EFD-Reinf substitui a GFIP para empresas com serviços com retenção de INSS. Se a empresa só recolhe FGTS e INSS patronal da própria folha, continue usando GFIP/SEFIP.
