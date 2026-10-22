# 🌿 Gestão Ambiental

> **📌 Em resumo:** guarda os **comprovantes de devolução de embalagens vazias** de agrotóxicos (logística reversa obrigatória) e as **fotos do Kit de Mitigação Ambiental** (contenção de derramamento), organizados na pasta *AMBIENTAL* — prontos para mostrar em fiscalização. A **Visão Geral** resume o que já foi arquivado e baixa as fotos em ZIP.
>
> **Quem usa:** responsável pelos insumos, técnico de segurança. **Onde fica:** menu **🌿 Ambiental** (abas *📦 Devolução de Embalagens*, *📸 Kit Mitigação Ambiental*, *🌿 Visão Geral*).

<!-- print -->

## O que é

Módulo de gestão de documentos e registros ambientais da fazenda — focado em duas obrigações legais principais:

1. **Devolução de embalagens** de agroquímicos (logística reversa obrigatória)
2. **Registro fotográfico** do Kit de Mitigação Ambiental

---

## Estrutura de pastas

```
exports/AMBIENTAL/
├── DEVOLUÇÃO DE EMBALAGENS/   ← comprovantes de devolução
└── KIT - MITIGAÇÃO AMBIENTAL (FOTOS)/  ← fotos do kit
```

---

## Devolução de Embalagens

### Por que é obrigatório

A **Lei 7.802/1989** (Lei dos Agrotóxicos) e o **Decreto 4.074/2002** estabelecem a logística reversa obrigatória: toda embalagem vazia de agroquímico deve ser devolvida ao ponto de coleta em até **um ano** após a compra.

O **comprovante de devolução** deve ser guardado por **5 anos** para comprovação em fiscalizações do IBAMA, MAPA e IEF.

### Como arquivar

1. Acesse **Ambiental** no menu lateral
2. Aba **Devolução de Embalagens**
3. Informe produto, quantidade, local e data de devolução
4. Faça upload do comprovante (PDF, foto do recibo)
5. Clique **Salvar comprovante**

Os arquivos recebem prefixo de data automático para ordenação cronológica:
`2026-05-15_Devolucao_Roundup.pdf`

---

## Kit de Mitigação Ambiental

### O que é

Conjunto de equipamentos e materiais para **contenção de derramamentos** de agroquímicos em campo — obrigatório para equipamentos de pulverização e aplicação.

Geralmente inclui: absorventes, pás, sacos para resíduos, EPC de contenção.

### Como registrar fotos

1. Aba **Kit Mitigação Ambiental**
2. Descreva o local/equipamento (ex: "Trator John Deere 6110J, Fazenda Aldeia")
3. Selecione as fotos (múltiplas ao mesmo tempo)
4. Clique **Salvar fotos**

As fotos ficam em `exports/AMBIENTAL/KIT - MITIGAÇÃO AMBIENTAL (FOTOS)/`

---

## Boas práticas

- Fotografar o kit **no início de cada safra** para comprovar disponibilidade
- Arquivar comprovantes de devolução **no mesmo dia** da entrega
- Verificar a aba **Visão Geral** mensalmente para conferir se há lacunas no registro
- Em caso de fiscalização, todos os comprovantes dos últimos 5 anos devem estar disponíveis

---

## Base legal

- Lei 7.802/1989 — Lei dos Agrotóxicos
- Decreto 4.074/2002 — regulamenta a logística reversa de embalagens
- IN IBAMA 13/2012 — procedimentos para devolução de embalagens vazias
- NR-31 — Segurança e Saúde no Trabalho na Agricultura

---

### As outras abas da tela

**📸 Kit Mitigação Ambiental**

<!-- print: Ambiental_Kit_Mitigacao_Ambiental | 📸 Kit Mitigação Ambiental -->

**🌿 Visão Geral**

<!-- print: Ambiental_Visao_Geral | 🌿 Visão Geral -->
