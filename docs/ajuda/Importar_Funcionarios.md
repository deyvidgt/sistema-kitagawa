# 📥 Importar Funcionários

## O que é
Wizard de importação em lote de funcionários a partir de planilha Excel (.xlsx) ou CSV (.csv).

## Formato esperado da planilha
Colunas obrigatórias (ordem não importa, detectadas por nome):
- `nome` — nome completo
- `cargo` — cargo/função
- `setor` — setor/departamento
- `data_admissao` — formato DD/MM/AAAA ou AAAA-MM-DD
- `salario_base` — valor numérico (ponto ou vírgula decimal)

Colunas opcionais: `cpf`, `telefone`, `status`, `escala`, `gestor_direto`

## Passos do wizard
1. **Upload** — selecione o arquivo
2. **Preview** — revise os primeiros 10 registros detectados
3. **Validação** — sistema aponta erros (CPF inválido, data incorreta)
4. **Importar** — confirme para gravar no banco

## Como usar
1. Acesse **Importar Funcionários**
2. Faça upload da planilha
3. Siga os passos do wizard

## Dicas
- Baixe o **modelo de planilha** no wizard (botão "Baixar Modelo")
- Funcionários com CPF duplicado são ignorados (não sobrescrevem)
- Após importar, verifique em **Funcionários** → lista completa
