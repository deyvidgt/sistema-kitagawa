# 📲 Ponto App Móvel (ponto + horímetro)

> **📌 Em resumo:** recebe o que é registrado no **aplicativo de ponto do celular** — entrada/saída do funcionário e **leitura do horímetro** das máquinas. Os dados chegam por uma planilha Google, entram no sistema **sozinhos a cada 1 hora** e viram o **ponto oficial** do funcionário. Aqui você confere, filtra, exporta e força a sincronização.
>
> **Quem usa:** RH e encarregados de campo. **Onde fica:** menu **📲 Ponto App Móvel**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 📋 **Registros** | Batidas vindas do app, com filtros, exportação Excel e envio ao ponto oficial |
| ⏱️ **Horímetro por Máquina** | Última leitura de horímetro (entrada e saída) de cada máquina |
| 📊 **Google Sheets** | Ver a planilha do app e importar na hora |

---

## Conferir os registros (passo a passo)

1. Abra **📋 Registros**.
2. Escolha o período (**De** / **Até**), e se quiser filtre por **Máquina** e **Funcionário**.
3. A tabela mostra as batidas e o total de registros. **⬇️ Excel** baixa a lista.
4. Clique em **🔄 Sincronizar com Ponto Oficial** para transformar as batidas do período em registros de ponto (os mesmos de *Registrar Ponto* e *Relatórios de Ponto*).

## Importar da planilha na hora

1. Abra **📊 Google Sheets**.
2. **👁️ Visualizar planilha** mostra o que está lá (quantas linhas).
3. **⬇️ Importar agora** traz os registros novos — os que já existiam são ignorados — e já sincroniza com o ponto oficial.

Atalho em qualquer tela: barra lateral › **⚙️ Ações do sistema** › **📱 Sincronizar App de Ponto** (mostra também o horário da última sincronização automática).

---

## O que o sistema faz sozinho

- 🔄 **A cada 1 hora** importa a planilha do app e atualiza o ponto oficial (sem você abrir a tela).
- 🚫 **Não duplica**: batida que já foi importada é ignorada.
- 👥 Envia ao app a **lista de funcionários ativos**, para o celular mostrar os nomes certos (só no sistema em nuvem).
- ⏱️ Guarda a última leitura de horímetro de cada máquina.

---

## Perguntas comuns

**A batida feita no app não apareceu.** Espere a sincronização automática (até 1h) ou clique em **⬇️ Importar agora**. Depois confira em *Relatórios de Ponto*.

**Funcionário novo não aparece no app.** A lista é enviada na sincronização; confirme que o cadastro está **Ativo**.

**Posso trocar a planilha do app?** O endereço da planilha é fixo no sistema; a troca precisa ser feita pelo suporte.

> ⚠️ No **modo demonstração** nada é enviado nem recebido da planilha real.

---

### As outras abas da tela

**⏱️ Horímetro por Máquina**

<!-- print: Ponto_App_Movel_Horimetro_por_Maquina | ⏱️ Horímetro por Máquina -->

**📊 Google Sheets**

<!-- print: Ponto_App_Movel_Google_Sheets | 📊 Google Sheets -->
