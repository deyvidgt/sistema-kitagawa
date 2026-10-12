# ⛽ Abastecimento — Combustível e Custos da Frota

> **📌 Em resumo:** registra os **abastecimentos e as manutenções** de caminhões, caminhonetes, tratores e drones, importa as **planilhas do posto**, mostra o **consumo (km/l ou L/h)** e o **custo por veículo**, e guarda o histórico de quem alterou cada lançamento.
>
> **Quem usa:** responsável pela frota, encarregados e gestores. **Onde fica:** menu **⛽ Abastecimento** (categoria Estoque).

<!-- print -->

Controle de combustível e despesas da frota: lançamentos manuais, importação de planilhas, consumo e
custos por veículo.

> O Abastecimento tem **banco de dados próprio** (Supabase), separado do RH. O login é o mesmo do RH.

---

### Quem pode usar

| Perfil no RH | No Abastecimento |
|---|---|
| Administrador / Gestor | Administrador do módulo (inclui Histórico de alterações e Backup) |
| ⛽ Abastecimento | Operador: lançamentos, cadastros, consultas e importação |
| Outros perfis | Não veem a aba |

---

### Telas

| Tela | Para que serve |
|---|---|
| 📊 **Dashboard** | Investimento total, litros, preço médio por litro, manutenção e gráficos do período |
| 🚛 **Frota** | Custo, litros e consumo de cada veículo, com o histórico do veículo escolhido |
| 💰 **Custos** | Manutenção e despesas por veículo e por categoria |
| ➕ **Novo Registro** | Lança um abastecimento ou uma manutenção. Avisa (sem bloquear) se o horímetro for menor que o do lançamento anterior do veículo |
| 🧾 **Registros** | Pesquisa por placa, produto, período e categoria; edita ou exclui lançamentos |
| 📥 **Importar Planilhas** | Envia planilhas Excel (.xlsx/.xls) do posto; lançamentos repetidos são ignorados |
| 🚗 **Veículos** | Cadastro de veículos, máquinas e equipamentos |
| 👷 **Condutores** | Cadastro de motoristas e operadores |
| 📤 **Log de Importações** | Arquivos importados, com inseridos, duplicados e erros |
| 🕘 **Histórico** | *(só administradores)* quem criou, editou, excluiu ou importou cada lançamento |
| ⚙️ **Configurações** | *(administradores)* backup completo (.zip e Excel) e restauração |

---

### Login, senha e tema

São os do sistema RH. A aba segue o tema claro/escuro do RH, e quem cria usuários e define perfis é
**🔐 Usuários & Permissões**. As telas de senha, usuários e tema do app antigo não aparecem aqui.

---

### Configuração (administrador do sistema)

O banco fica nos **Secrets** do sistema, na seção `[abastecimento]` (`url` e `key` do Supabase, os mesmos
do app de abastecimento antigo; a seção `[supabase]` copiada do app antigo também serve). Sem ela, a aba mostra **🔌 Banco de abastecimento não configurado**
com as instruções. No **🧪 Modo Demonstração** a aba usa dados de exemplo e não grava nada.
