# 🔔 Alertas — Central de Alertas e Notificações

> **📌 Em resumo:** junta numa tela só tudo o que precisa de atenção — férias vencendo ou vencidas, contrato de experiência no fim, horas extras demais, atestados frequentes, escala incompleta, CNH, cursos NR, EPI, Ordem de Serviço, vistoria do transporte, guia do FGTS, pedidos aguardando aprovação e a saúde do sistema (banco, backup). Cada cartão tem o botão **Resolver em … →**, que abre a tela certa.
>
> **Quem usa:** RH, gestores e administrador. **Onde fica:** menu lateral, logo abaixo de **🏠 Início** — o número ao lado de **🔔 Alertas** é a quantidade de alertas **críticos**.

<!-- print -->

---

### O que aparece na tela, de cima para baixo

1. **💾 Saúde do backup** (sempre no topo):
   - ✅ **Backup OK** — o último backup tem menos de 24 horas.
   - ⚠️ **Backup desatualizado** — entre 24 e 48 horas.
   - 🔴 **Backup crítico / Nenhum backup encontrado** — mais de 48 horas, ou nenhum.
   Quando não está OK, aparece o botão **💾 Backup agora**, que cria a cópia na hora.
2. **Contadores por gravidade:** 🔴 Críticos · 🟠 Altos · 🟡 Médios · 🔵 Baixos.
3. **Filtros:** *Filtrar por Severidade* e *Filtrar por Tipo* (vêm todos marcados — desmarque o que não quer ver).
4. **Cartões**, três por linha, do mais grave para o menos grave. Cada cartão mostra a gravidade, o tipo,
   o funcionário (ou *Empresa* / *Sistema*), a mensagem e a 💡 ação sugerida.
5. **📥 Exportar Alertas (CSV)** — gera a planilha com os alertas **filtrados**; clique depois em **⬇️ Baixar CSV**.

### Resolver um alerta

Clique em **Resolver em [tela] →** no cartão. O sistema abre a tela que resolve aquele caso e mostra no topo
uma faixa amarela **🔔 Resolvendo alerta**, com o nome do funcionário, a mensagem e a ação sugerida — assim você
não perde de vista o que veio fazer. Quando terminar, clique em **← Alertas** na faixa para voltar.

Se o alerta for de um funcionário e a tela for **Funcionários**, a busca já vem preenchida com o nome dele.
O botão só aparece se o seu perfil tiver acesso à tela de destino.

> O alerta **some sozinho** quando a situação é resolvida (ex.: as férias foram lançadas). A lista é recalculada
> a cada **5 minutos** — se acabou de resolver e ele ainda aparece, espere um pouco ou recarregue a página.
> Os **pedidos aguardando aprovação** são a exceção: somem na hora em que você aprova ou recusa.

### Todos os tipos de alerta

| Tipo | Quando aparece | Gravidade | Botão leva para |
|---|---|---|---|
| **Férias vencidas** | Um período aquisitivo passou do prazo de concessão (CLT art. 137 — risco de pagar em dobro) | 🔴 Crítica | Férias |
| **Férias pendentes** | Tem direito a férias e ainda não foram agendadas | 🟠 Alta se o prazo vence em até 180 dias; 🟡 Média depois | Férias |
| **Sem férias há 330 dias** | Mais de 330 dias desde as últimas férias | 🟠 Alta; 🔴 Crítica acima de 365 dias | Férias |
| **Experiência vencendo** | O contrato de experiência termina em até 15 dias | 🟠 Alta até 7 dias; 🟡 Média de 8 a 15 | Funcionários |
| **Experiência vencida** | O contrato de experiência já terminou e o funcionário segue sem efetivação | 🔴 Crítica | Funcionários |
| **Fim do 1º período (45 dias) / da experiência (90 dias)** | Para quem não tem a data de fim da experiência no cadastro: o sistema estima pelos 45 e 90 dias desde a admissão | 🟡 Média (45) / 🟠 Alta (90) | Funcionários |
| **Aniversário** | Aniversários que ainda vão acontecer no mês | 🔵 Baixa | Funcionários |
| **Horas extras em excesso** | Mais de 44 h extras no mês | 🟡 Média | Escala |
| **Atestados frequentes** | 3 ou mais atestados no mês | 🟡 Média | Atestados |
| **Escala incompleta** | Menos de 80% das escalas do mês preenchidas | 🟠 Alta | Escala |
| **Backup** | Último backup com mais de 24 h (alta) ou 48 h (crítica) | 🟠 / 🔴 | Gerenciar Backups |
| **Sistema** | Problema apontado pela **❤️ Saúde do Sistema**: banco do RH com defeito (corrompido, sem tabelas, migração pendente), disco cheio, banco de um **módulo de estoque fora do ar** e, na nuvem, **backup do Drive atrasado**. Verificado a cada 30 min | conforme o problema | Saúde do Sistema |
| **Previsão de falta (IA)** | O modelo de IA calcula 70% ou mais de chance de falta nos próximos 7 dias | conforme a chance | IA Avançada |
| **CNH** | CNH vencida ou vencendo em até 90 dias | 🔴 vencida ou até 30 dias; 🟠 de 31 a 90 | CNH |
| **Guia do FGTS** | Guia não paga vencida ou vencendo em até 15 dias | 🔴 vencida ou até 5 dias; 🟠 de 6 a 15 | Guia do FGTS |
| **Curso NR** | Treinamento NR vencido ou vencendo em até 90 dias | 🔴 vencido ou até 30 dias; 🟠 de 31 a 90 | Cursos NR |
| **Ordem de Serviço** | Funcionário sem Ordem de Serviço NR-01 | 🟠 Alta | Ordem de Serviço |
| **Vistoria do transporte** | Vistoria do veículo de transporte rural (NR-31) vencida ou vencendo em até 30 dias | 🔴 / 🟠 | Transporte Rural |
| **EPI** | EPI entregue (não devolvido) vencido ou vencendo em até 90 dias | 🔴 vencido ou até 30 dias; 🟠 de 31 a 90 | EPI |
| **Aprovação pendente** | Pedido do Portal (férias, hora extra, abono…) esperando resposta | 🟠 Alta se espera há 3 dias ou mais; 🟡 Média antes | Aprovações |

> Só aparecem os pedidos pendentes para quem tem acesso à tela **✅ Aprovações**.

---

### Dúvidas comuns

**O número no menu não bate com o total da tela.** O número do menu conta só os alertas **críticos**; a tela
mostra todos (críticos, altos, médios e baixos).

**Resolvi e o alerta continua.** A lista é recalculada a cada 5 minutos. Confira também se o dado foi gravado
na tela certa (ex.: férias lançadas em **🏖️ Férias**, não só combinadas com o funcionário).

**Não aparece o botão "Resolver".** O seu perfil não tem acesso à tela de destino, ou o alerta não tem uma tela
própria (ex.: alguns alertas de sistema). Peça ao administrador.

**Um funcionário demitido aparece nos alertas.** Confira o **status** dele em **👥 Funcionários** — só quem está
*Ativo* (ou sem status) entra nos alertas de férias e experiência.

**Quero receber os vencimentos no WhatsApp.** Use **📅 Vencimentos → Aviso semanal no WhatsApp do gestor**.
