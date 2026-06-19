# 🚗 CNH — Carteira Nacional de Habilitação

## O que é

Módulo de rastreamento de CNH dos funcionários que operam veículos e equipamentos. Garante que todos os motoristas estejam com habilitação válida e na categoria correta para as funções exercidas.

---

## Categorias relevantes na Kitagawa

| Categoria | Autoriza |
|---|---|
| **B** | Veículos leves até 3.500 kg |
| **C** | Caminhões e veículos pesados sem passageiros |
| **D** | Ônibus e vans com 8+ passageiros |
| **E** | Combinações — carretas, treminhão, bi-trem |

Motoristas de comboio, ônibus de funcionários e tratoristas de transbordo exigem categoria **D** ou **E**.

---

## Funcionalidades

**Listagem com status visual:**
- 🟢 Válida — mais de 90 dias para vencer
- 🟡 Atenção — vence em até 90 dias
- 🔴 Crítico — vence em até 30 dias ou já vencida

**Cadastro / Atualização:**
- Número de registro, categoria, validade, data de emissão e 1ª habilitação
- Upload do arquivo da CNH (PDF ou foto JPG/PNG)
- Salvamento automático em `exports/CNH/` e `exports/funcionarios/{Nome}/CNH/`

**Alertas automáticos:**
- Aparece no **Dashboard → Alertas** quando a CNH vence em ≤ 90 dias
- Nível crítico (🔴) quando vence em ≤ 30 dias

---

## Como cadastrar

1. Acesse **CNH** no menu lateral
2. Aba **Cadastrar / Atualizar**
3. Selecione o funcionário
4. Preencha categoria e validade
5. Faça upload da foto ou PDF da CNH
6. Clique **Salvar CNH**

---

## Importação em lote

Para cadastrar várias CNHs de uma vez, use o script:

```
python utils/importar_cnh_lote.py           # mostra o que fará
python utils/importar_cnh_lote.py --commit  # grava no banco
```

Edite a lista `CNHS` no topo do script com os dados de cada habilitação.

---

## Boas práticas

- Fotografar a CNH no ato da contratação e renovar o arquivo a cada emissão
- Verificar a listagem **mensalmente** — CNH vencida impede o exercício legal da função
- Motoristas de ônibus (cat. D) devem realizar reciclagem periódica obrigatória pelo DETRAN
