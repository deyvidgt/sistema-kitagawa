# ❓ Perguntas Frequentes

> **📌 Em resumo:** as dúvidas mais comuns do dia a dia, com a resposta curta e a tela onde resolver. Cada página da Ajuda também tem suas próprias perguntas no final.
>
> **Quem usa:** todos. **Onde fica:** só aqui na Ajuda.

---

## 🔑 Acesso

**A senha não funciona, mesmo digitando certo.**
A senha diferencia maiúsculas de minúsculas. Na tela de login aparece um aviso ⇪ quando o **Caps Lock** está ligado. Se esqueceu, peça a um gestor para redefinir em **🔐 Usuários & Permissões**.

**Algumas telas sumiram do meu menu.**
O menu mostra só as telas do seu **perfil**. Peça ao administrador para conferir em **🔐 Usuários & Permissões → 🎭 Perfis por Usuário**. Depois de mudar o perfil, saia e entre de novo.

**O sistema pediu login de novo sozinho.**
A sessão expira depois de algumas horas sem uso (padrão 8 h). O administrador ajusta em **🔐 Usuários & Permissões → ⏱️ Tempo de Sessão**.

---

## 🕐 Ponto

**O dia saiu com 1 hora a menos.**
Em dias de 4 h ou mais **sem batida de almoço**, o sistema desconta 1 h de intervalo automaticamente. Ida e volta do almoço no mesmo horário também vira 1 h. Lance os horários reais do intervalo. Veja **🧮 Regras de Cálculo**.

**Como corrijo um dia lançado errado?**
Em **✏️ Registrar Ponto**, lance o **mesmo dia de novo** com os horários certos — o novo substitui o anterior. A alteração fica na **🔍 Auditoria**.

**Trabalhou no domingo/folga e não saiu 100%.**
Na escala 5x2 o domingo é sempre 100%. Nas escalas com ciclo (6x1, 12x36…), a folga é calculada a partir da **data de início da escala** no cadastro — se ela estiver errada ou vazia, o dia é tratado como dia útil. Feriados cadastrados em **📅 Feriados** são sempre 100%.

**Por que o sábado inteiro virou hora extra?**
Na escala 5x2 o sábado não faz parte da jornada: as 2 primeiras horas são 50% e o resto 100%.

---

## 👥 Funcionários

**Como cadastro vários funcionários de uma vez?**
Em **📥 Importar Funcionários**: baixe o modelo, preencha e envie. O sistema reconhece variações no nome das colunas (NOME, Funcionário…).

**O botão "Ver ficha de…" abriu a pessoa errada.**
O botão acompanha o funcionário escolhido na lista ao lado. Escolha a pessoa primeiro e depois clique.

---

## 💰 Folha e cálculos

**O IRRF de alguém zerou em 2026.**
Desde 01/01/2026 (Lei 15.270/2025), quem ganha até **R$ 5.000** brutos por mês não paga IR. O sistema aplica sozinho. Veja **📋 Tabelas INSS e IRRF**.

**O 13º proporcional zerou na rescisão por justa causa.**
Correto: na dispensa por justa causa não há 13º nem férias proporcionais — só as férias vencidas.

**A multa do FGTS veio com valor estranho na rescisão.**
O saldo do FGTS vem **estimado** (8% × salário × meses). Digite o saldo real do extrato da conta do funcionário.

**Como gero o holerite de um mês passado?**
Em **💰 Pagamentos e Trabalhistas → 🧾 Gerar Holerite PDF**, escolha o mês e o ano. Dá para gerar de um funcionário ou de todos (ZIP).

---

## 🦺 EPI

**Não consigo registrar a entrega de um EPI.**
O sistema não deixa entregar mais do que há em estoque (*"❌ Estoque insuficiente"*). Ajuste o estoque em **🦺 EPI → Catálogo**.

**O CA de um EPI venceu.**
Ele aparece em **🦺 EPI → ⚠️ Alertas** e nos alertas do Início. Providencie o item com CA válido antes de continuar entregando.

---

## 🤖 IA

**Os gráficos aparecem, mas o texto da análise não.**
Falta a chave de IA (Groq, gratuita, ou Claude). O administrador confere em **⚙️ Configurações → 🤖 IA**; as chaves ficam nos *secrets* do sistema.

**O risco de saída de um funcionário está alto, mas ele não pretende sair.**
O índice olha faltas, atrasos, atestados e banco de horas. É um **sinal para conversar**, não uma certeza.

---

## 💾 Backup e sistema

**Onde ficam os backups?**
No sistema na nuvem: no Google Drive (pasta `backups_turso`, 1 por dia, guardando 14) e em **💾 Gerenciar Backups → ☁️ Nuvem**, onde você também pode baixar um na hora. No sistema instalado no computador: na pasta `backups/` (1 por dia às 02:00, se o programa estiver aberto; guarde também cópias fora do computador).

**Como restauro um backup?**
Em **💾 Gerenciar Backups**: na nuvem, guia **☁️ Nuvem → ♻️ Restaurar um backup**; no computador, guia **♻️ Restaurar**. Antes de restaurar na nuvem o sistema salva o estado atual.

**Cliquei para baixar e nada aconteceu (programa instalado).**
No `KITAGAWA.exe` os arquivos são salvos na pasta **`exports/`** ao lado do programa e abertos com o programa padrão do Windows.

**O sistema está lento.**
Rode **❤️ Saúde do Sistema → 🔄 Verificar agora** e **📡 Medir latência**. Se o problema continuar, chame o suporte.

**Como vejo quem alterou um dado?**
Em **🔍 Auditoria**, filtre pela tabela, operação, usuário ou data e veja o *antes → depois*.

**Saiu tabela nova de INSS/IRRF. Onde atualizo?**
Em **📋 Tabelas Legais**.

---

Não achou a resposta? Registre em **⚙️ Configurações → ℹ️ Sobre o Sistema → 🐛 Bugs e sugestões** ou fale com o suporte: **Deyvid Gustavo — (34) 99774-8166**.
