# 🪪 Gerador de Crachá

Gere crachás profissionais prontos para plastificar — com foto, cargo, equipe, matrícula e QR Code.

## Como usar

### Crachá Individual
1. Acesse **Crachá** no menu lateral
2. Selecione o funcionário
3. Informe o nome da empresa
4. Marque se deseja incluir QR Code
5. Clique em **Gerar Crachá**
6. Baixe o PDF gerado

### Lote por Equipe
1. Na aba **Lote por Equipe**, selecione a equipe
2. Clique em **Gerar Lote de Crachás**
3. O PDF gerado contém 4 crachás por página A4 — imprima e corte

## Informações do Crachá
- **Foto**: exibida se cadastrada na ficha do funcionário
- **Cargo**: função cadastrada no sistema
- **Equipe**: equipe do colaborador
- **Matrícula**: número de registro
- **QR Code**: codifica `KITAGAWA|matrícula|nome|cargo` para leitura por leitores

## Dicas
- Para incluir foto no crachá, cadastre-a na aba **Funcionários** → campo *Foto do Funcionário*
- O crachá segue o tamanho padrão ISO 7810 (85,6 × 54 mm — mesmo tamanho de cartão de crédito)
- Para QR Code, instale: `pip install qrcode[pil]`
