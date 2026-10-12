# 📁 Arquivo Digital — documentos do funcionário

> **📌 Em resumo:** é o **arquivo de documentos** de cada colaborador: RG, CPF, CTPS, contrato, ASOs, atestados, fichas de EPI, certificados de curso, termos de advertência… Cada documento fica **no banco** (para consulta e alerta de validade) **e na pasta do funcionário** (Google Drive na nuvem, ou disco no computador), organizado por categoria e com nome padronizado.
>
> **Quem usa:** RH. **Onde fica:** menu **📋 Ficha do Funcionário**, abas **📤 Upload de Documentos**, **⚠️ Validade Próxima**, **📂 Pastas por Categoria** e **🗄️ Pastas Globais**.

<!-- print -->

---

## Enviar um documento (passo a passo)

1. Abra **📤 Upload de Documentos**.
2. Escolha o **Funcionário** e o **Tipo de Documento** — o tipo define a pasta onde o arquivo vai.
3. Se quiser, escreva uma **Descrição** e a **Validade** (ex.: CNH, ASO, certificado).
4. Escolha o **Arquivo** (PDF, JPG ou PNG, até 10 MB).
5. Clique em **📤 Salvar Documento**. A mensagem diz onde foi salvo (banco + Google Drive, ou banco + disco).

Em **📋 N documento(s) já cadastrado(s)** você vê, baixa ou exclui (pede confirmação) os documentos já enviados.

---

## Pastas de cada funcionário

```
funcionarios/
  NOME DO FUNCIONÁRIO/
    ASO/                  ← exames ocupacionais (nome padronizado)
    Atestados Médicos/    ← atestados de afastamento
    EPI/                  ← fichas de entrega de EPI
    Cursos NR/            ← certificados
    Ocorrências/          ← documentos de advertência/suspensão
    Documentos Pessoais/  ← RG, CTPS, contrato…
    Histórico/            ← termos formais
```

O sistema cria essas pastas sozinho para todos os cadastrados. Documentos gerados em outras telas (ASO em *Atestados*, ficha em *EPI*, certificado em *Cursos NR*, anexo em *Ocorrências*) vão direto para a pasta certa.

### Nomes padronizados dos ASOs
| Tipo | Exemplo |
|---|---|
| Admissional | `Vitor_ASO_adm.pdf` |
| Periódico | `Vitor_ASO_per.pdf` |
| Demissional | `Vitor_ASO_dem.pdf` |
| Retorno ao Trabalho | `Vitor_ASO_ret.pdf` |
| Mudança de Função | `Vitor_ASO_mdf.pdf` |

Se já existir um arquivo com o mesmo nome, o novo ganha um número no fim (`_1`, `_2`…) — **nada é sobrescrito**.

---

## Validade próxima

Em **⚠️ Validade Próxima**, ajuste no controle deslizante quantos dias à frente quer olhar. Aparecem os documentos que vencem nesse prazo (ou *"✅ Nenhum documento vencendo"*).

## Pastas globais da empresa

Em **🗄️ Pastas Globais** ficam documentos que não são de um funcionário só: 🌿 AMBIENTAL, 🚗 CNH, 🗓️ folha de ponto, 🏦 GUIA DO FGTS, 📋 ORDEM DE SERVIÇO e 🩺 PERIODICOS.

1. Escolha a **📁 Pasta** e, se for o caso, o **👤 Funcionário**.
2. Envie o arquivo, confira o **📝 Nome do arquivo** sugerido e clique em **💾 Salvar em (pasta)**.
3. A lista mostra o que já está lá; **📂 Abrir no Drive** abre a pasta.

---

## Perguntas comuns

**O limite de 10 MB é por arquivo?** Sim, por arquivo. Não há limite por funcionário.

**Os documentos entram no backup?** Os que estão no banco, sim (backup da nuvem). Os do Google Drive ficam guardados no próprio Drive.

**Coloquei um arquivo direto no Drive/pasta.** Ele aparece na pasta, mas sem validade cadastrada não entra nos alertas. Prefira enviar pelo sistema.
