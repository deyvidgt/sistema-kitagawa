# Sistema Kitagawa · Controle de Insumos

**Versão atual: 1.13.1** — veja o que mudou em [CHANGELOG.md](../../CHANGELOG.md).

Controle de estoque de herbicidas, inseticidas, fungicidas, fertilizantes e biológicos.

## Como abrir
Dê dois cliques em **`iniciar programa.bat`**. Na primeira vez ele instala as bibliotecas e importa
automaticamente a planilha `Estoque Kitagawa 2026.xlsx`. O sistema abre em http://localhost:8501.

**Primeiro acesso:** a tela de login pede para criar o usuário **administrador**. Depois, o administrador
cadastra os demais em 🗂️ Cadastros › Usuários (perfil Administrador ou Operador).

**Modo demonstração:** `testar (modo demonstracao).bat` abre o sistema com dados de exemplo em
http://localhost:8502 (login **admin** / **demo** ou **operador** / **demo**). Ele usa um banco temporário,
recriado a cada abertura — nunca grava no Supabase nem no banco local de verdade.

**Testes automáticos:** `testar (antes de publicar).bat` simula cadastros, lançamentos, mesclagens,
importação e backup, e abre todas as telas (pasta `testes/`). Usa bancos temporários de teste (SQLite e um
PostgreSQL local igual ao Supabase). Rode antes de publicar uma versão nova: deve terminar com **TUDO CERTO**.

## Banco de dados
- **Supabase (PostgreSQL)**: quando houver `[banco] url` em `streamlit/.streamlit/secrets.toml` (ou a variável
  `DATABASE_URL`). É o modo para usar em vários computadores e no Streamlit Cloud.
- **SQLite local** (`streamlit/kitagawa_insumos.db`): quando não houver URL configurada.
- 👉 Passo a passo do Supabase e da publicação no Streamlit Cloud: **[PUBLICAR.md](PUBLICAR.md)**.

## O que o sistema faz
| Tela | Para quê |
|---|---|
| 🔐 Login | Usuário e senha (guardada criptografada), aviso de **Caps Lock ativado**, bloqueio de 5 min após 5 senhas erradas |
| 🔔 Avisos | **Estoque**: acabou, crítico, abaixo do mínimo ou acabando (previsão e lista de compras); **validade** em 30/60/90 dias; **aplicação fora da carência**, reentrada em andamento e dose acima da recomendada |
| 📊 Painel | Resumo: saídas do mês, consumo mensal por classe, produtos mais usados, alertas de mínimo e validade |
| 📦 Estoque | Saldo de cada produto em cada local (Barracão, Escritório, Bio Sala, Brejo, Rio Velho, Santo Antônio), ficha e extrato do produto |
| ⏰ Validades | Vencidos, vencendo em 30/90 dias |
| 🔄 Movimentar | Saída para fazenda (vários produtos de uma vez, com cultura, talhão, área e colheita prevista), entrada (também em bombonas/bags), transferência, devolução, ajuste com motivo (perda, avaria, vazamento, amostra grátis...) e contagem de inventário |
| 📜 Histórico | Todos os lançamentos com filtros, botões ✏️ Editar / 🗑️ Excluir (também no extrato do produto e no Painel), exportação para Excel, PDF e Word |
| 📈 Relatórios | Consumo por produto, fazenda, fazenda × produto, classe, mês e funcionário; filtros por safra |
| 🗂️ Cadastros | Produtos (categoria, princípio ativo, classe toxicológica, grupo químico, modo de ação, dose/ha, carência, reentrada, unidade e embalagem), locais, fazendas, funcionários e usuários com botões ➕ Novo / ✏️ Editar / 🗑️ Excluir; **mesclar nomes duplicados** |
| 🛡️ Auditoria (só admin) | Registro inalterável de quem lançou, alterou, excluiu ou acessou, com verificação de integridade |
| ⚙️ Configurações | Tema claro/escuro/automático (salvo por usuário), trocar senha, aparelhos conectados, parâmetros dos avisos (admin) e versão |
| 💾 Importar / Backup (só admin) | Assistente de importação (analisa antes, reconhece nomes parecidos, atualiza saldos e saídas sem apagar nada), reimportar do zero, exportar tudo para Excel, baixar e restaurar backup |

## Observações
- O saldo é calculado a partir das movimentações. Os saldos das abas da planilha entram como **saldo inicial**.
- As abas *Controle de saídas* entram como histórico: aparecem nos relatórios de consumo, mas não alteram o saldo.
- A planilha tem o mesmo produto escrito de formas diferentes (ex.: `VESSAYA`/`VESSARYA`, `R.CUNHA`/`RONALDO CUNHA`).
  Use **Cadastros › Mesclar duplicados**, que já sugere os pares parecidos.
- **Estoque mínimo automático = 5% do total que chegou** (saldo inicial + entradas). Se digitar um mínimo no
  cadastro do produto, vale o digitado. O percentual e os dias do aviso mudam em 🔔 Avisos › Configurar.
- EPIs não fazem parte do controle (o bloco de EPI da aba SFS Barracão é ignorado).
- Cada lançamento guarda quem o fez (coluna "Lançado por").
- A planilha `Estoque Kitagawa 2026.xlsx` e o banco `.db` têm dados reais e não vão para o Git. Para carregar a
  planilha numa instalação nova, coloque-a na pasta do sistema ou envie pela tela 💾.
- Faça backup pela tela 💾 (arquivo .zip, vale para os dois bancos).
