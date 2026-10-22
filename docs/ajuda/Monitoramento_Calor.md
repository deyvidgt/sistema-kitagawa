# 🌡️ Monitoramento de Calor (WBGT / IBUTG)

> **📌 Em resumo:** registra as **medições de calor** de cada frente de trabalho, calcula o **WBGT/IBUTG** sozinho a partir das temperaturas do termômetro e diz se o trabalho pode ser **contínuo** ou se precisa de **pausas** (45/15, 30/30, 15/45 minutos), conforme o tipo de esforço. Guarda o histórico e mostra a tabela de limites.
>
> **Quem usa:** técnico de segurança e encarregados. **Onde fica:** menu **🌡️ Monitoramento de Calor**.

<!-- print -->

---

## As 3 abas

| Aba | Para que serve |
|---|---|
| 🌡️ **Lançar Leitura** | Registrar uma medição |
| 📊 **Histórico** | Medições dos últimos N dias; registro em PDF; corrigir ou excluir |
| 📖 **Tabela NR-15** | Os limites usados pelo sistema |

---

## Lançar uma leitura (passo a passo)

1. **Data**, **Local / Frente** e **Medido por**.
2. **Regime de trabalho**: *Leve* (sentado, movimentos leves), *Moderado* (em pé, caminhada, máquinas leves) ou *Pesado* (corte de cana, carga pesada).
3. Marque **Com radiação solar (campo aberto)** se for ao ar livre.
4. Informe **Bulbo Úmido (°C)**, **Globo Negro (°C)** e **Bulbo Seco (°C)** do termômetro de globo.
5. O sistema mostra na hora: ✅ **OK** (contínuo permitido) ou ⚠️ **ALERTA** com o regime de pausas recomendado.
6. **💾 Registrar Leitura**.

### Fórmulas
- Com sol (campo aberto): **WBGT = 0,7 × bulbo úmido + 0,2 × globo + 0,1 × bulbo seco**
- Sem sol (ambiente coberto): **WBGT = 0,7 × bulbo úmido + 0,3 × globo**

### Limites usados (°C)
| Regime | Contínuo | 45/15 | 30/30 | 15/45 |
|---|---|---|---|---|
| Leve | 30,5 | 31,4 | 32,2 | 33,0 |
| Moderado | 26,7 | 28,0 | 29,0 | 30,0 |
| Pesado | 25,0 | 25,9 | 27,9 | 30,0 |

(minutos de trabalho / minutos de descanso por hora)

> ℹ️ O sistema usa a tabela clássica do Anexo 3 da NR-15 (leve/moderado/pesado). Desde 2019 o Anexo 3 avalia pela **taxa metabólica** da atividade — confirme os limites com o responsável técnico (PGR/PGRTR) para laudos oficiais.

---

## Histórico

<!-- print: Monitoramento_Calor_Historico | 📊 Histórico -->

Ajuste o **Período (dias)** para ver as medições, com WBGT, regime e status de cada uma.

- **📄 Baixar registro das leituras (PDF)** ou **🖨️ Imprimir** — as leituras do período, para o PGRTR e a fiscalização.
- Abra **✏️ Corrigir ou excluir uma leitura**, escolha o registro em **Registro**, corrija data, hora, local, quem mediu, regime, radiação solar ou as três temperaturas e clique em **💾 Salvar alterações**. O **WBGT e o status são recalculados** sozinhos. Para apagar, marque **Confirmar exclusão deste registro** → **🗑️ Excluir**.

---

## No dia a dia

- Meça nos **horários mais quentes** e quando o tempo mudar.
- Com ⚠️ ALERTA: organize as pausas, reforce **água** e sombra, e fale do assunto no **💬 DDS** do dia.
- Registre no **🌾 NR-31 Rural** a disponibilidade de água e pausas.

---

### As outras abas da tela

**📖 Tabela NR-15**

<!-- print: Monitoramento_Calor_Tabela_NR_15 | 📖 Tabela NR-15 -->
