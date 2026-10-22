# 💾 Gerenciar Backups

> **📌 Em resumo:** é onde você **faz, baixa, confere e restaura backups**. No sistema na nuvem, a guia **☁️ Nuvem (dados reais)** copia o banco inteiro para um `.zip` e guarda **uma cópia por dia no Google Drive** sozinha. No sistema instalado no computador, os backups são cópias do arquivo do banco na pasta `backups/`.
>
> **Quem usa:** administrador / gestor. **Onde fica:** menu **💾 Gerenciar Backups**.

<!-- print -->

---

## As guias

| Guia | Para que serve |
|---|---|
| ☁️ **Nuvem (dados reais)** | Só aparece no sistema na nuvem. Backup e restauração dos **dados de verdade** |
| 📜 **Histórico** | Lista dos backups feitos: total, data do último e tamanho acumulado |
| 📁 **Arquivos em Disco** | Backups do **arquivo local** (pasta `backups/`) |
| ♻️ **Restaurar** | Volta o **arquivo local** para um backup da pasta |

> ☁️ No sistema na nuvem, **📁 Arquivos em Disco** e **♻️ Restaurar** mexem só no arquivo local do servidor — os dados reais estão na guia **☁️ Nuvem**.

---

## ☁️ Fazer backup dos dados da nuvem

1. Abra **☁️ Nuvem (dados reais)**. O aviso no topo diz se o **backup automático** está ativo (1 por dia no Google Drive, pasta `backups_turso`, guardando os **14** mais recentes) ou se o Drive não está configurado.
2. Deixe marcado **Enviar também ao Google Drive** se quiser a cópia lá.
3. Clique em **💾 Gerar backup completo agora** (pode levar até 1 minuto).
4. Clique em **📥 Baixar backup (.zip)** e guarde o arquivo em lugar seguro.

A mensagem mostra quantos registros foram copiados. Se aparecer *"Contagem divergente"*, gere de novo.

> ⚠️ Sem Google Drive configurado **não há backup automático** — baixe um backup manualmente com frequência (por exemplo, toda sexta).

**📦 Módulos de estoque:** o 🔧 Estoque de Peças, o 🌱 Insumos e o ⛽ Abastecimento têm bancos próprios, fora do backup acima. Na nuvem, cada um ganha **1 backup por dia** no Drive (pasta `backups_modulos`, guardando os 14 mais recentes de cada). A guia **☁️ Nuvem** mostra o último de cada módulo. Para restaurar, use o backup dentro do próprio módulo: o `.zip` do Drive é o mesmo arquivo do botão de backup dele. Módulo que, na nuvem, está gravando em arquivo local fica de fora, porque esse arquivo não é o dado de verdade.

---

## ☁️ Restaurar os dados da nuvem

Somente **admin** e **gestor**.

1. Em **♻️ Restaurar um backup**, escolha a origem: **💻 Arquivo do computador** (envie o `.zip` ou `.db`) ou **☁️ Backup do Google Drive** (escolha e clique em **📥 Carregar este backup**).
2. Confira o resumo: quantos funcionários, tabelas e registros o backup tem.
3. Marque *"Entendo que os dados atuais da nuvem serão substituídos"* e digite **RESTAURAR**.
4. Clique em **♻️ Restaurar agora** e **não feche a página** até terminar.

Antes de restaurar, o sistema **salva sozinho o estado atual** (botão **📥 Baixar o estado anterior**). Se algo der errado, dá para voltar com esse arquivo.

> ⚠️ Tudo que foi lançado depois da data do backup é perdido.

---

## 📁 Backups do arquivo local (sistema instalado no computador)

- **💾 Criar Backup Agora** — copia o banco para `backups/backup_ponto_DATA.db`.
- **🧹 Limpar Antigos** — mantém só os **10** backups mais recentes e apaga o resto.
- **📊 Estatísticas** — quantidade, tamanho e datas dos backups.
- A tabela **📋 Backups em Disco** lista os arquivos.
- O sistema faz **1 backup automático por dia, às 02:00**, se estiver aberto nesse horário.

<!-- print: Gerenciar_Backups_Arquivos_em_Disco | 📁 Arquivos em Disco -->

A guia **📜 Histórico** registra cada backup feito: arquivo, tipo, tamanho, situação, quem fez e quando:

<!-- print: Gerenciar_Backups_Historico | 📜 Histórico -->

<!-- print: Gerenciar_Backups_Restaurar | ♻️ Restaurar -->

**Restaurar:** na guia **♻️ Restaurar**, marque *"Confirmo que desejo restaurar um backup"*, escolha o arquivo e clique em **♻️ Restaurar Selecionado**. Depois **feche e abra o sistema**. Se o banco estiver corrompido, prefira **⚙️ Configurações → 🚑 Recuperação de Emergência**.

---

## ❓ Perguntas frequentes

**Onde ficam os backups automáticos da nuvem?**
No Google Drive da empresa, pasta `backups_turso`. Aparecem também em **☁️ Nuvem → Backups no Google Drive**.

**O backup inclui os documentos (PDFs, fotos)?**
Inclui o que está guardado no banco. Os arquivos que ficam nas pastas do Google Drive dos funcionários continuam no próprio Drive.

Suporte: **Deyvid Gustavo — (34) 99774-8166**
