# 🔗 Portal do Colaborador

> **📌 Em resumo:** é o **autoatendimento do funcionário pelo celular**. O RH entrega um **link pessoal** (ou o **QR code** dele); no primeiro acesso o funcionário cria um **PIN** e passa a ver **só os próprios dados**: holerite, espelho de ponto, escala/folgas, benefícios, saldos, documentos, exames/cursos/EPIs e comunicados. Pelo portal ele também pede **férias, abono de falta, ajuste de ponto, documentos, EPI e correção de cadastro** — e recebe a resposta ali mesmo.
>
> **Quem usa:** o RH gera os links, publica comunicados e acompanha quem deu ciência; o funcionário usa o portal. **Onde fica:** menu **🔗 Portal do Colaborador**.

<!-- print -->

---

## Entregar o link a um funcionário (passo a passo)

1. Abra **🔗 Portal do Colaborador** e escolha o **Funcionário**.
2. O **Link pessoal** aparece completo, pronto para copiar. Ao lado aparece o **QR code** do link.
3. Envie o link por WhatsApp, **ou** clique em **⬇️ Baixar QR code (PNG)** para imprimir/mandar a imagem — o funcionário aponta a câmera do celular e o portal abre.
4. Logo abaixo do link aparece a situação do acesso: **✅ PIN criado** ou **⏳ ainda não criou o PIN**, se está **🔒 bloqueado** e a versão do link.

> 📱 Se aparecer o aviso *"Este endereço só abre neste computador"*, você abriu o sistema por `localhost`. Abra pelo endereço da rede (ex.: `http://192.168.x.x:8501`) ou configure `APP_BASE_URL` nos *secrets* — no sistema em nuvem isso não acontece.

> 📲 O funcionário que bate ponto pelo **📱 QR Ponto** também encontra o botão **Abrir meu Portal do Colaborador** na confirmação da batida.

---

## Primeiro acesso e PIN (funcionário)

1. Ao abrir o link pela primeira vez, o portal pede os **4 últimos dígitos do CPF** e um **PIN de 4 a 6 números** (digitado duas vezes).
2. Nos próximos acessos ele digita só o **PIN**.
3. Deixando marcado **Lembrar este aparelho por 30 dias**, o celular entra direto, sem pedir o PIN. O botão **Sair** faz o aparelho deixar de ser lembrado.
4. Errando o PIN **5 vezes**, o acesso fica **bloqueado por 15 minutos**.

> 🔒 O link é assinado — não dá para trocar o nome no endereço e ver outra pessoa. E, mesmo que alguém pegue o link, sem o PIN não entra.

### 📅 No topo do portal

- **🔎 Letras maiores** — liga letras e botões maiores; fica salvo para a pessoa.
- **📅 Meu dia** — hoje (trabalho/folga e horário), as **batidas de hoje** ("entrada 07:02"), aviso se **ontem ficou faltando** entrada ou saída (com o atalho para pedir o ajuste), quantos **documentos para assinar** e o que está **vencendo** (exame, curso NR, troca de EPI). O botão **🔊 Ouvir** lê tudo em voz alta.
- **✍️ Para assinar** — documentos que o RH mandou para assinatura gov.br (ficha de EPI, contrato, advertência, OS NR-01): **⬇️ Baixar o PDF** → **✍️ Abrir o assinador gov.br** (assina com a conta gov.br) → baixar o arquivo assinado e **enviar aqui**. O sistema confere a assinatura e o CPF sozinho e arquiva na pasta digital; se algo não bater, aparece o motivo.
- Comunicados também têm **🔊 Ouvir**.

### 📶 Mandar fotos com internet fraca

Folha de ponto, atestado e documento pessoal usam o **envio leve**: a foto é **compactada no próprio celular** (de 3–12 MB para algumas centenas de KB) e fica **guardada no aparelho** antes de sair. Se a internet cair ou estiver fraca, aparece *📵 Sem internet — guardado no celular* e o envio **sai sozinho** quando a conexão voltar ou na próxima vez que o portal for aberto com internet — não precisa mandar de novo. Ao chegar, aparece *✅ … chegou ao RH*. O portal em si precisa de internet para abrir.

As abas do portal ficam em **duas linhas** no celular (sem rolar de lado), com área de toque maior e a aba aberta destacada.

### 📲 Instalar como app no celular

No fim do portal, depois das abas, aparece **📲 Instale o Portal no celular → Instalar**. No Android/Chrome abre a instalação direto (se não abrir, use os **três pontinhos ⋮ → Instalar app** — instala o mesmo *Meu Portal*); no iPhone o portal mostra o passo a passo (Safari → **Compartilhar** → **Adicionar à Tela de Início**). O ícone **Meu Portal** abre direto no portal da pessoa.

---

## O que o funcionário vê (10 abas)

| Aba | O que tem |
|---|---|
| 📄 **Holerite** | **📊 Comparar com o mês anterior** mostra o que mudou (horas extras, adicional, DSR, descontos). Escolhe a competência, clica em **Gerar holerite** e **⬇️ Baixar holerite (PDF)** (disponível quando há ponto no mês). Tem o botão **✍️ Li e estou ciente do holerite** |
| 🕓 **Espelho** | Registros de ponto do mês e **📄 Baixar espelho em PDF** |
| 📅 **Apontamento** | Calendário do mês com folgas, trabalho, férias, atestado, falta e dispensa; **feriados** (🎉) e o **dia de hoje** (contorno azul); total de folgas; **📄 Baixar PDF**, **🖼️ Baixar imagem (PNG)** e **📅 Adicionar à minha agenda (.ics)** para o Google Agenda/celular |
| 💰 **Benefícios** | Benefícios ativos e **total descontado no mês** |
| 📊 **Saldos** | 🕐 Horas no mês · ⏱️ Horas extras · 🏦 Banco de horas · férias registradas |
| 📁 **Documentos** | Baixa sem pedir ao RH: **💰 Informe de rendimentos** (IR), **🎄 13º salário** (demonstrativo) e **🏖️ comprovante de cada férias**; mais os **documentos entregues pelo RH** em pedidos aprovados |
| 🦺 **Saúde e Segurança** | 🩺 Exames (ASO) previstos e o último feito · 🎓 Cursos NR com vencimento · 🦺 EPIs recebidos e data de troca — cada um com 🟢 em dia / 🟡 vence em X dias / 🔴 vencido |
| 📢 **Comunicados** | Avisos publicados pelo RH, cada um com **✍️ Li e estou ciente** |
| 📝 **Solicitar** | Pedidos de **Férias**, **Abono de falta**, **Ajuste de ponto** (corrige os horários de um dia), **Folha de ponto** (foto ou PDF da folha do mês para o RH conferir — depois entregue o papel), **Atestado médico** (foto do atestado, primeiro dia e quantos dias), **Documento pessoal** (foto de RG, CPF, CNH, CTPS, comprovante de endereço, certificado de curso...), **Adiantamento / vale** (valor e motivo — aprovado, é descontado na folha), **Documento** (declaração de vínculo, declaração de horário, comprovante de rendimentos, nada consta/outros) ou **EPI** (qual, tamanho, quantidade e motivo) e o histórico dos pedidos |
| 👤 **Meus Dados** | Cadastro (CPF mascarado) e **✏️ Solicitar correção de dados** |

Depois de dar ciência, o botão vira **✅ Ciente em dd-mm-aaaa às hh:mm**.

---

## Pedidos e respostas

1. Os pedidos e correções caem em **✅ Aprovações**, para o RH/gestor aprovar ou recusar.
2. Ao aprovar:
   - **Ajuste de ponto** → o ponto do dia é corrigido e recalculado.
   - **Correção de dados** → o cadastro é atualizado.
   - **Documento** → o sistema gera o PDF já preenchido (declaração de vínculo, declaração de horário, comprovante de rendimentos). Dá para conferir a prévia ou anexar uma versão assinada; **Nada consta / Outros** exigem anexo.
3. No próximo acesso, o funcionário vê no topo **🔔 N resposta(s) nova(s) do RH** (aprovada ou negada, com a observação do gestor e o botão de baixar o documento). O aviso some quando ele clica em **Ok, entendi**.

---

## Telas do RH

### 🔐 Segurança do acesso

Ligue **🔐 Mostrar opções de segurança do acesso** (abaixo do link):

- **🔄 Gerar link novo** — use se o funcionário perdeu o celular ou o link vazou. O link e o QR antigos **param de funcionar** e os aparelhos lembrados saem. Marque a confirmação antes; depois entregue o link/QR novo.
- **🔑 Resetar PIN** — para quem esqueceu o PIN. No próximo acesso ele cria outro (confirmando os 4 últimos dígitos do CPF).

### 📢 Comunicados

1. Escreva **Título** e **Mensagem**.
2. Marque **Fixar em destaque** para aparecer no topo do portal de todos.
3. Clique em **Publicar comunicado**. Para tirar do ar, **Remover**.

### ✅ Ciência dos colaboradores

No fim da tela, escolha **Comunicado** ou **Holerite** (e qual competência) para ver a lista de funcionários com a **data e hora** em que cada um deu **Li e estou ciente** — e quem ainda não deu.

---

## O que o sistema faz sozinho

- 🔐 Mostra a cada funcionário **somente os dados dele**, protegidos por PIN.
- 🧾 Gera holerite, espelho, apontamento e documentos a partir do ponto, da escala e da folha.
- 📨 Leva pedidos para o fluxo de **Aprovações** e devolve a resposta ao portal.
- ⏰ Avisa no portal os exames, cursos NR e EPIs que estão vencendo.

---

## Perguntas comuns

**O funcionário pode bater ponto pelo portal?** Não. Para bater ponto use o **📱 QR Ponto** ou o **app de ponto**; o portal é para consulta e pedidos.

**O funcionário esqueceu o PIN.** Abra o funcionário em **🔗 Portal do Colaborador** → **🔐 Mostrar opções de segurança** → **🔑 Resetar PIN**.

**O celular foi perdido / o link vazou.** Use **🔄 Gerar link novo**: o link antigo para de funcionar na hora e o aparelho perdido sai.

**Aparece "Muitas tentativas erradas".** O PIN foi errado 5 vezes; o portal libera sozinho em 15 minutos (ou resete o PIN).

**O holerite não aparece.** Ele só fica disponível depois que houver registros de ponto naquele mês.
