# 🔀 Organograma

> **📌 Em resumo:** desenha a **estrutura da empresa** a partir do cadastro de funcionários ativos: quantas pessoas há em cada setor e função, em gráfico de blocos (treemap), em círculos (sunburst) ou pela **cadeia de gestores**. Baixa a imagem em PNG e mostra a lista completa.
>
> **Quem usa:** RH e direção. **Onde fica:** menu **🔀 Organograma**.

<!-- print -->

---

## Passo a passo

1. Abra **🔀 Organograma**. No topo: **Funcionários ativos** e número de **Setores**.
2. Em **Visualização**, escolha:
   - **🌳 Treemap (setor/função)** — cada bloco é um setor; o tamanho é proporcional ao número de pessoas; dentro, as funções;
   - **☀️ Sunburst** — o mesmo em círculos: setor no centro, funções em volta;
   - **👤 Por Gestor Direto** — quem responde a quem.
3. Passe o mouse para ver os números; clique num bloco para "entrar" nele (clique de novo no topo para voltar).
4. **⬇️ Baixar PNG** salva a imagem; **📄 Lista completa** mostra a tabela.

---

## De onde vêm os dados

- **Setor** = campo *Equipe/Setor* do cadastro; **função** = *Cargo/Função*.
- Só entram funcionários **Ativos**.
- A visão **Por Gestor Direto** usa o campo *gestor direto* do cadastro. Se ninguém tem esse campo preenchido, aparece um aviso.

> ℹ️ O campo *gestor direto* hoje não aparece no formulário de *Funcionários*; ele é preenchido por importação/planilha. Sem ele, use as visões por setor/função.

---

## Perguntas comuns

**Um setor aparece duas vezes (ex.: "CAMPO" e "Campo").** O nome do setor está escrito diferente em cadastros diferentes; padronize em *Funcionários › Editar*.

**O PNG não baixa.** Precisa do componente de exportação de imagens instalado no servidor; se aparecer *"PNG indisponível"*, use o ícone de câmera 📷 no canto do gráfico.
