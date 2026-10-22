# 📅 Vencimentos — tudo o que vence, numa lista só

> **📌 Em resumo:** junta numa única lista o que vence ou já venceu: **ASO**, **cursos NR**, **CNH**, **contrato de experiência**, **EPI entregue**, **CA do EPI** e **documentos do Arquivo Digital** com validade. Mostra quantos estão vencidos, quantos vencem em até 15 dias e quem está **sem ASO registrado**, e pode mandar um **resumo semanal no WhatsApp do gestor**.
>
> **Quem usa:** RH e segurança do trabalho. **Onde fica:** menu lateral → **Saúde Ocupacional → 📅 Vencimentos**.

<!-- print -->

---

### Passo a passo

1. Em **Mostrar o que vence em até**, escolha a janela: **15, 30, 60** (padrão), **90** ou **180 dias**.
   O que já venceu aparece sempre, qualquer que seja a janela.
2. Confira os **cartões**:
   - **🔴 Vencidos** — já passou da data.
   - **🟠 Até 15 dias** — vence nas próximas duas semanas.
   - **🟡 Até N dias** — o restante dentro da janela escolhida.
   - **⚠️ Sem ASO registrado** — funcionários ativos sem nenhum exame lançado.
3. Use os **filtros** da lista: **Tipo** (ASO, NR, CNH, Experiência, EPI, CA do EPI, Documento), **Situação**
   (vencido / até 15 dias / atenção) e **Funcionário** (busca pelo nome).
4. A lista mostra **Situação, Tipo, Funcionário, O quê, Vencimento e Dias**. Em *Dias*, número **negativo** é há
   quantos dias venceu. A ordem é do mais atrasado para o mais distante.
5. Para resolver, abra a tela de origem do item:

| Tipo | Onde se resolve |
|---|---|
| ASO | 🩺 Atestados (exames) / 📅 Agenda de Exames |
| NR | 🎓 Cursos NR |
| CNH | 🚗 CNH |
| Experiência | 👥 Funcionários (efetivar ou desligar) / 🔄 Gestão de Contratos |
| EPI e CA do EPI | 🦺 EPI (trocar o EPI ou atualizar o CA) |
| Documento | 🗂️ Ficha do Funcionário → Arquivo Digital |

> A lista fica guardada por **5 minutos**. Depois de resolver algo, clique em **🔄 Atualizar** para ver na hora.

### Aviso semanal no WhatsApp do gestor

No fim da tela, em **📲 Aviso semanal no WhatsApp do gestor**:

1. Ligue **Enviar toda semana**, escolha o **Dia** e informe o **Telefone do gestor (com DDD)** — é o mesmo
   número usado no aviso de férias.
2. Clique em **💾 Salvar aviso**.

O resumo (vencidos, os que vencem em até 15 dias e até 25 itens, um por linha) sai pela **API oficial do WhatsApp**,
configurada na tela **💬 WhatsApp**, uma vez por semana, quando alguém abre o sistema a partir do dia escolhido.

> **Importante:** a Meta só entrega mensagem de texto se o gestor tiver escrito para o número da empresa nas
> **últimas 24 horas**. Se não chegar, use os botões:
> - **💬 Abrir resumo no WhatsApp** — abre o WhatsApp com o texto pronto, para você enviar.
> - **🤖 Enviar agora pela API** — tenta enviar na hora e mostra se deu certo.
> - **Ver o texto do resumo** — mostra a mensagem completa.

---

### Dúvidas comuns

**Aparece "Não foi possível ler: …".** Uma das fontes (ex.: CNH ou EPI) deu erro ao carregar. A lista mostra o
resto, mas fica **incompleta** — clique em **🔄 Atualizar**; se continuar, veja **❤️ Saúde do Sistema**.

**Um funcionário não aparece no "Sem ASO".** Ele tem pelo menos um exame lançado (mesmo que vencido — nesse caso
aparece na lista como ASO vencido) ou não está ativo.

**Qual a diferença para a tela 🔔 Alertas?** Os **Alertas** cobrem tudo o que pede ação (férias, horas extras,
backup, pedidos…). **Vencimentos** é só o que tem **data de validade**, numa lista única que dá para filtrar e
mandar ao gestor.
