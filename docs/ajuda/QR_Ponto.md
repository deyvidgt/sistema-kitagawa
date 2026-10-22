# 📱 QR Ponto — batida pelo celular

> **📌 Em resumo:** o gestor gera um **QR Code** para o funcionário e o tipo de batida (☀️ entrada, 🍽️ saída para almoço, 🔁 retorno do almoço ou 🌙 saída). O funcionário aponta a câmera do celular, a página abre no navegador e o ponto é registrado na hora, **com o horário do servidor** (não do celular). Não precisa instalar nada. Cada QR vale **30 minutos** e **só pode ser usado uma vez**.
>
> **Quem usa:** gestor/RH gera; funcionário escaneia. **Onde fica:** menu **Ponto & Escala → 📱 QR Ponto** (também em *✏️ Registrar Ponto › aba 📱 QR Ponto*).

<!-- print -->

---

## As 4 abas

| Aba | Para que serve |
|---|---|
| 🔑 **Individual** | QR de um funcionário e um tipo de batida |
| 👥 **Toda a Equipe** | QR de todos de uma vez (com filtro por equipe) — bom para imprimir/mostrar no início do turno |
| 📜 **Histórico do Dia** | Batidas feitas por QR hoje |
| 📺 **Quiosque** | Tela fixa num tablet/TV na entrada, com QR que se renova sozinho |

---

## Gerar o QR de um funcionário (passo a passo)

1. Abra **Registrar Ponto › 📱 QR Ponto › 🔑 Individual**.
2. Escolha o **👤 Funcionário** e o **Tipo de batida**.
3. Clique em **🔄 Gerar QR — (tipo)**. O QR aparece com um relógio mostrando quanto tempo ainda vale.
4. O funcionário escaneia com a câmera do celular e toca no link que aparece.
5. No celular aparece a confirmação: ícone, nome, **hora registrada** e "✅ Ponto registrado com sucesso".

> Se trocar o funcionário ou o tipo, o QR antigo some — gere outro.

## Toda a equipe

<!-- print: QR_Ponto_Toda_a_Equipe | 👥 Toda a Equipe -->

1. Em **👥 Toda a Equipe**, escolha o tipo de batida e clique em **📋 Gerar para todos**.
2. Aparecem os QR de todos os ativos, em 3 colunas, com a validade restante. Use **🏭 Filtrar por equipe** para mostrar só uma turma.
3. Quando o lote expira, aparece "⌛ Lote expirado — gere novamente."

## Modo quiosque (tablet na entrada)

<!-- print: QR_Ponto_Quiosque | 📺 Quiosque -->

1. Em **📺 Quiosque**, escolha o funcionário (ou *Rotativo*) e o tipo de batida padrão.
2. Ligue **🟢 Ativar modo quiosque** e deixe a aba aberta no tablet/TV.
3. O QR é **renovado sozinho a cada 25 minutos**, antes de vencer.

---

## No celular do funcionário

- Depois da batida, o botão **📅 Ver meu histórico de ponto deste mês** abre uma página só de leitura com os dias registrados, total de horas e horas extras do mês.
- Funciona **fora da rede da empresa** (4G/5G ou outro Wi-Fi) quando o sistema está na nuvem: o link usa o mesmo endereço pelo qual o QR foi aberto.

> ℹ️ No sistema instalado só no computador da empresa (modo servidor, sem nuvem), o celular precisa estar no **mesmo Wi-Fi** da empresa para abrir o QR e o histórico.

---

## O que o sistema faz sozinho

- 🔐 Cada QR tem um código assinado (HMAC) que vale 30 minutos e **é invalidado após o primeiro uso** — tirar foto do QR do colega e usar depois não funciona.
- 🏖️ Confere se o funcionário está de **férias** antes de registrar.
- 🧮 Ao registrar a **saída**, recalcula as horas do dia (normais, extras, noturnas).
- 🔍 Tudo fica na **Auditoria**, com origem "QR Ponto".

---

## Perguntas comuns

**Apareceu "❌ QR Code inválido ou expirado".** Passaram os 30 minutos ou o QR já foi usado. Gere um novo.

**Apareceu "⚠️ Não foi possível registrar".** Verifique se o funcionário está de férias ou com cadastro inativo; tente de novo pelo computador em *Registrar Ponto*.

**O link do histórico não abre no celular.** Atualize o sistema (corrigido em 10/2026: antes o link usava o endereço interno da rede e não funcionava fora dela).

**O horário está errado?** O horário é sempre o do servidor (Brasília), nunca o do celular.

---

### As outras abas da tela

**📜 Histórico do Dia**

<!-- print: QR_Ponto_Historico_do_Dia | 📜 Histórico do Dia -->
