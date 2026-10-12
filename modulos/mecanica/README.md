# 📦 Sistema Kitagawa — Estoque de Peças

Controle de almoxarifado para oficina de frota (colheita de cana): entradas, saídas, inventário,
lista de compras, fornecedores e relatórios, integrado às ordens de serviço da oficina.

## Como iniciar

- **Windows:** dê dois cliques em `iniciar programa1.bat`.
- **Manual:** `pip install -r requirements.txt` e depois `streamlit run app.py`.

### Banco de dados

| Situação | Onde os dados ficam |
|---|---|
| `.streamlit/secrets.toml` com `[turso]` `TURSO_DATABASE_URL` e `TURSO_AUTH_TOKEN` | Nuvem (Turso), compartilhado entre computadores |
| Sem Turso configurado | Arquivo local `dados/estoque_local.db` (funciona sem internet) |

Num banco **novo e vazio**, o sistema cria **uma única vez** um catálogo de exemplo (32 peças, 6 fornecedores e
120 dias de histórico) para você explorar. Pode apagar à vontade: os exemplos não voltam. Num banco que já
tem dados, nada de exemplo é inserido: as tabelas antigas só ganham as colunas novas, sem perder dados.

## Acesso

No primeiro acesso entre com usuário **admin** e senha **admin**: o sistema pede uma senha nova na hora.
Depois, em **⚙️ Sistema → Usuários**, crie um usuário para cada pessoa com o perfil adequado:

| Perfil | Pode |
|---|---|
| 👑 Administrador | Tudo, inclusive usuários e configurações |
| 📦 Almoxarifado | Todo o estoque e a oficina, menos usuários e configurações |
| 🔧 Mecânico | Consultar peças, registrar saídas, O.S. e pneus |
| 👁️ Somente consulta | Ver estoque, histórico e relatórios |

Errar a senha 5 vezes bloqueia o usuário por 5 minutos (ajustável em Configurações).
Marque **Manter conectado** no login para continuar logado ao atualizar a página (não use em computador compartilhado).

## Acesso pela internet (HTTPS)

Na rede da oficina o sistema funciona como está. **Antes de liberar o acesso de fora** (celular no 4G, outra
fazenda), coloque HTTPS, para que senhas e o cookie de "manter conectado" trafeguem criptografados. Quando a
página está em HTTPS, o cookie passa a ser marcado como `Secure` automaticamente.

**Opção 1: Cloudflare Tunnel (mais simples, gratuito, sem abrir portas no roteador)**
1. Instale o `cloudflared` (https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/).
2. Com o sistema rodando, execute: `cloudflared tunnel --url http://localhost:8501`
3. Ele mostra um endereço `https://...trycloudflare.com`. Para um endereço fixo com seu domínio, crie um
   túnel nomeado na conta Cloudflare (Zero Trust → Tunnels) e, se quiser, uma regra de acesso por e-mail.

**Opção 2: certificado direto no Streamlit**
Coloque `cert.pem` e `key.pem` na pasta `certificados/` e descomente as linhas `sslCertFile`/`sslKeyFile`
em `.streamlit/config.toml`. O endereço passa a ser `https://IP-DO-SERVIDOR:8501`.

**Opção 3: proxy reverso (Caddy ou Nginx)** na frente da porta 8501, com certificado Let's Encrypt.
Lembre de repassar WebSocket (o Streamlit usa `/_stcore/stream`).

Proteções já ativas: senhas com hash PBKDF2, bloqueio após tentativas erradas, saída por inatividade,
cookie `SameSite=Strict` trocado a cada entrada automática e válido só no mesmo tipo de navegador/aparelho,
proteção XSRF nos formulários.

## Telas

**📦 Estoque**
- **Início:** números do dia, botões grandes de ação rápida, o que precisa de atenção e os últimos lançamentos.
- **Entrada e Saída:** passo a passo (1. peça → 2. detalhes → 3. conferir). Entrada calcula o custo médio;
  saída exige responsável e bloqueia saldo negativo; ajuste de inventário corrige o saldo pela contagem.
- **Consultar Estoque:** busca sem acento por nome, código, marca, prateleira ou máquina; leitura de código
  de barras pela câmera; ficha da peça com gráfico do saldo, edição e arquivamento.
- **Reposição / Compras:** lista sugerida (em falta, abaixo do mínimo ou que acaba antes da entrega do
  fornecedor), pedido por fornecedor com texto pronto e botão de WhatsApp, e entrada do pedido recebido de uma vez.
- **Recebimento por planilha:** em *Entrada e Saída* ou *Reposição*, baixe o modelo com as peças pedidas,
  preencha o que chegou (quantidade, custo, NF) e envie: tudo entra de uma vez.
- **Almoxarifados (cidades):** cadastre em *Configurações → Regras do estoque* (ex.: São Francisco e Barretos).
  Cada peça passa a ter saldo e mínimo em cada local. No topo da tela escolha **📍 São Francisco**, **📍 Barretos**
  ou **📍 Todos** (soma de tudo, com o detalhe por cidade). Lançamentos acontecem no almoxarifado escolhido, e a
  **🔁 Transferência** leva peças de um para o outro.
- **Saída com destino e lote:** além da máquina e de quem retirou, a saída guarda a **fazenda/setor** (COLHEITA,
  MECÂNICA, SANTAL...) e o **lote**. A ficha da peça mostra **onde foi usada** (máquina, fazenda, pessoa) e
  **quando chegou** (entradas com fornecedor, NF e quem recebeu).
- **Histórico:** todas as movimentações, com filtros, exportação para Excel e **estorno** de lançamentos errados.
- **Cadastrar Peça:** formulário, importação de planilha Excel/CSV (reconhece colunas como *código, descrição,
  qtd, preço*) e restauração de peças arquivadas. A aba **📒 Planilha do almoxarifado** importa a planilha de controle
  com várias abas (estoque de cada cidade + saídas com data, frota, fazenda e responsável), refazendo o histórico. Unidades **L, kg e m** aceitam vírgula (2,5 L); a
  **embalagem de compra** (ex.: caixa com 100, balde de 20 L) faz a lista de compras e o pedido saírem em
  embalagens fechadas. Com a unidade em *Automático*, o sistema escolhe pelo nome da peça.

**⚙️ Sistema** — Configurações (tema claro/escuro, cor, botões grandes, regras da reposição, backup), Usuários e Minha conta.

**📑 Gestão** — **Pedidos de Compra** (criar, enviar com WhatsApp/PDF, acompanhar atrasos e receber em partes;
peças já pedidas não voltam a ser sugeridas), Fornecedores (contatos e prazos) e Relatórios (**relatório em PDF** com resumo, posição do
estoque, reposição, movimentações, curva ABC e folha de inventário; valor por categoria, consumo, itens parados,
giro e exportação completa em Excel).

**🔧 Oficina** — Ordem de Serviço (as peças aplicadas saem do estoque automaticamente), Pneus e Lagartas,
Indicadores, Máquinas e Pessoas, Exportação.

## Testes

```
pip install -r requirements-dev.txt
python -m pytest tests                     # testes rápidos (banco, regras e telas)

python -m playwright install chromium      # uma vez só
RODAR_NAVEGADOR=1 python -m pytest tests/navegador   # testes num navegador de verdade
```

No GitHub, os testes rodam sozinhos a cada envio (aba **Actions**), inclusive os de navegador.

## Histórico de versões

Veja o [CHANGELOG.md](../../CHANGELOG.md). Versão atual: **2026.10.7**.
