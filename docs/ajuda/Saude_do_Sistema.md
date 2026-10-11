# ❤️ Saúde do Sistema

> **📌 Em resumo:** um **check-up** do sistema com um clique: verifica o banco (existe? está íntegro? responde rápido?), o tamanho dos arquivos, o backup mais recente, o espaço em disco, os pacotes instalados e as tabelas legais. Mostra também os **endereços de acesso** e mede a **latência** do banco.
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
| **Latência do banco** | uma consulta simples leva mais de **500 ms** | o banco não responde |
| **Tamanho do banco** | passa de **100 MB** | passa de **500 MB** |
| **Arquivo WAL** | passa de **50 MB** | — |
| **Backup recente** | último backup há mais de **24 h** (ou nenhum) | mais de **72 h** |
| **Espaço em disco** | menos de **2 GB** livres | menos de **0,5 GB** |
| **Dependências** | — | falta um pacote essencial |
| **Dados iniciais** | nenhum funcionário cadastrado | erro ao consultar |
| **Tabelas Legais** | arquivo das tabelas ausente ou sem INSS/IRRF | arquivo ilegível |

> ☁️ **Sistema na nuvem:** *Banco de dados*, *Tamanho*, *Arquivo WAL* e *Backup recente* olham o **arquivo local** do servidor. Por isso o *Backup recente* pode acusar "Nenhum backup encontrado" mesmo com o backup da nuvem em dia — confira o backup real em **💾 Gerenciar Backups → ☁️ Nuvem**.

---

## 🌐 Acesso à Rede

Mostra os dois endereços do sistema instalado: **localhost:8501** (no próprio computador) e **IP:8501** (para outros computadores e celulares do mesmo Wi-Fi). No sistema na nuvem, use o endereço da nuvem de sempre.

---

## ⏱️ Latência do banco

**📡 Medir latência** faz 5 consultas e mostra **Mediana**, **Mínimo** e **Máximo** em milissegundos. Cada tela faz várias consultas, então:

- até ~**50 ms**: ótimo;
- acima de **50 ms**: o banco provavelmente está numa região longe do servidor — as telas ficam mais lentas.

---

## O que fazer em cada problema

| Aviso | O que fazer |
|---|---|
| Integridade ❌ | **⚙️ Configurações → 🚑 Recuperação de Emergência** |
| Backup recente ⚠️/❌ | Faça um backup em **💾 Gerenciar Backups** |
| Espaço em disco ⚠️/❌ | Libere espaço; em **💾 Gerenciar Backups → 🧹 Limpar Antigos** apague backups velhos |
| Tabelas Legais ⚠️ | Atualize em **📋 Tabelas Legais** |
| Latência ⚠️ | Feche e abra o sistema; se continuar, chame o suporte |

Suporte: **Deyvid Gustavo — (34) 99774-8166**
