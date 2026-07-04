# 🔗 Portal do Colaborador

Autoatendimento do funcionário por **link pessoal**, sem login de administrador. Cada colaborador acessa apenas os **próprios** dados.

## Como funciona

1. No menu, abra **Portal do Colaborador** (acesso restrito ao RH)
2. Selecione o funcionário e copie o **link pessoal** gerado
3. Envie o link ao colaborador (WhatsApp, e-mail, etc.)
4. Ao abrir o link, ele entra direto no portal — **sem senha**

> 🔒 O link é pessoal e funciona sem senha: quem tiver o link acessa o portal daquele funcionário. Distribua com cuidado. O token é assinado (HMAC) e não permite ver dados de outra pessoa.

## O que o colaborador vê

| Aba | Função |
|-----|--------|
| 📄 **Holerite** | Gera e baixa o holerite do mês em PDF |
| 🕓 **Espelho de ponto** | Consulta os registros de ponto do mês (somente leitura) |
| 📊 **Saldos** | Banco de horas e férias |
| 📝 **Solicitar** | Abre pedidos de **Férias**, **Abono de falta** ou **Documento** |
| 👤 **Meus Dados** | Vê o próprio cadastro (nome, CPF mascarado, cargo, setor, admissão, contato). Somente leitura — correções via RH |

### Solicitação de documentos
No **📝 Solicitar → Documento**, o colaborador pede: declaração de vínculo empregatício, comprovante de rendimentos, declaração de horário de trabalho ou nada consta/outros. O pedido cai no painel de **Aprovações** do RH.

## Bater ponto
O registro de ponto **não** é feito pelo portal — use o **QR Ponto** ou o **app móvel**. No portal, o espelho é apenas para consulta.

## Configuração
- Para gerar a URL completa do link, configure `APP_BASE_URL` em `st.secrets`. Sem isso, o link é relativo (prefixe com o endereço do sistema).
