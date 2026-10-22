# ❤️ Saúde do Sistema

> **📌 Em resumo:** um **check-up** do sistema com um clique: verifica o banco (existe? está íntegro? responde rápido?), o tamanho dos arquivos, o backup mais recente, o espaço em disco, os pacotes instalados, as tabelas legais e a **conexão dos módulos de estoque** (Peças, Insumos, Abastecimento). Mostra também os **endereços de acesso** e mede a **latência** do banco.
>
> **Quem usa:** administrador / gestor, quando o sistema está lento ou estranho, ou de vez em quando para prevenção. **Onde fica:** menu **❤️ Saúde do Sistema**.

<!-- print -->

---

## Como usar

1. Clique em **🔄 Verificar agora**.
2. Veja o resultado geral no topo: **✅ Sistema saudável**, **⚠️ Atenção necessária** ou **❌ Problemas críticos detectados**.
3. Abaixo, cada verificação aparece com ✅, ⚠️ ou ❌ e uma explicação. Em **📋 problema(s) detalhados** ficam só os itens com aviso ou erro.

---

## O que é verificado

| Verificação | ⚠️ Atenção quando… | ❌ Problema quando… |
|---|---|---|
| **Banco de dados** | — | o arquivo do banco não existe |
| **Integridade do banco** | — | o teste do banco encontra dano |
| **Estrutura do banco** | falta alguma tabela esperada | erro ao ler a estrutura |
| **Versão do banco** | falta aplicar uma migração (reinicie o sistema) | erro ao ler a versão |
| **Latência do banco** | uma consulta simples leva mais de **500 ms** | o banco não responde |
| **Tamanho do banco** | passa de **100 MB** | passa de **500 MB** |
| **Arquivo WAL** | passa de **50 MB** | — |
| **Backup recente** | último backup há mais de **24 h** (ou nenhum) | mais de **72 h** |
| **Espaço em disco** | menos de **2 GB** livres | menos de **0,5 GB** |
| **Dependências** | — | falta um pacote essencial |
| **Dados iniciais** | nenhum funcionário cadastrado | erro ao consultar |
| **Tabelas Legais** | tabelas (salvas no banco ou no arquivo) ausentes ou sem INSS/IRRF | arquivo ilegível |
| **🔧 Estoque de Peças**, **🌱 Insumos Agrícolas**, **⛽ Abastecimento** | banco não configurado, ou guardado em arquivo local com o sistema na nuvem (some a cada reinício) | o banco do módulo não responde |

> ☁️ **Sistema na nuvem:** o *Backup recente* confere o último backup dos **dados da nuvem** (o automático do Google Drive ou um feito em **💾 Gerenciar Backups → ☁️ Nuvem**). *Banco de dados* mostra **Turso (nuvem)**; *Tamanho* e *Arquivo WAL* não se aplicam (não existe arquivo local de verdade).

---

## ☁️ Testar recursos da nuvem

No topo da tela, **▶️ Testar agora** roda, no próprio servidor onde o sistema está, os testes do que só a nuvem mostra:

| Teste | O que confere |
|---|---|
| 🗄️ Banco de dados | Tempo de 5 consultas (cada uma é uma ida pela internet ao banco) |
| 🧠 Memória do servidor | Pico de memória usada — a nuvem dá cerca de 1 GB |
| 📄 Leitura de PDF | Importação de ponto por PDF e folha de ponto mandada pelo Portal |
| 🌐 Busca na internet | Fotos das peças e bulas dos insumos |
| ☁️ Backup no Google Drive | Credencial funcionando e o backup mais recente na pasta |
| 🔎 Leitura de folha de ponto (OCR) | Lê uma imagem com horários — **o mais demorado**: na primeira vez baixa os modelos e pode levar alguns minutos |

Cada linha mostra ✅ ou ❌, o detalhe e quanto tempo levou. Um teste com erro não impede os outros.

## 🌐 Acesso à Rede

Mostra os dois endereços do sistema instalado: **localhost:8501** (no próprio computador) e **IP:8501** (para outros computadores e celulares do mesmo Wi-Fi). No sistema na nuvem, use o endereço da nuvem de sempre.

---

## ⏱️ Latência do banco

**📡 Medir latência** faz 5 consultas e mostra **Mediana**, **Mínimo** e **Máximo** em milissegundos. Cada tela faz várias consultas, então:

- até ~**50 ms**: ótimo;
- acima de **50 ms**: o banco provavelmente está numa região longe do servidor — as telas ficam mais lentas.

---

## Avisos na Central de Alertas

Sem precisar abrir esta tela, os problemas mais graves aparecem na **🚨 Central de Alertas** e no **🏠 Início** como alerta **SISTEMA**. O check-up roda sozinho a cada 30 minutos e cobre:
- banco do RH com problema;
- disco cheio;
- banco de um módulo de estoque fora do ar (módulo que a empresa não usa, sem banco configurado, não gera aviso);
- na nuvem, backup do Drive atrasado.

## O que fazer em cada problema

| Aviso | O que fazer |
|---|---|
| Integridade ❌ | **⚙️ Configurações → 🚑 Recuperação de Emergência** |
| Backup recente ⚠️/❌ | Faça um backup em **💾 Gerenciar Backups** |
| Espaço em disco ⚠️/❌ | Libere espaço; em **💾 Gerenciar Backups → 🧹 Limpar Antigos** apague backups velhos |
| Tabelas Legais ⚠️ | Atualize em **📋 Tabelas Legais** |
| Versão do banco ⚠️ | Feche e abra o sistema (as migrações rodam na abertura); se continuar, chame o suporte |
| Módulo de estoque ⚠️/❌ | Confira os dados de conexão do módulo nos **Secrets** (veja *📦 Módulos de estoque* em **⚙️ Configurações → Sobre o Sistema**) |
| Latência ⚠️ | Feche e abra o sistema; se continuar, chame o suporte |

Suporte: **Deyvid Gustavo — (34) 99774-8166**
