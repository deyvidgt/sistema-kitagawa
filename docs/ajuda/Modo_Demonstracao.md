# 🧪 Modo Demonstração — Testar sem Mexer nos Dados Reais

> **📌 Em resumo:** abre uma **cópia do sistema com dados de exemplo** (funcionários, ponto, estoque e insumos fictícios) para treinar pessoas, apresentar o sistema ou testar uma função **sem nenhum risco** — nada vai para o banco de verdade, para a nuvem ou para a planilha do app de ponto. Login: `admin` / `demo123`. Os prints desta Ajuda foram tirados nele.
>
> **Quem usa:** quem vai treinar, apresentar ou testar. **Onde fica:** atalho *testar (modo demonstracao).bat* na pasta do programa (abre em `http://localhost:8502`).

Abre o sistema inteiro (RH + Estoque de Peças + Insumos Agrícolas) com **dados de exemplo**, para treinar
pessoas, mostrar o sistema ou testar uma função sem risco.

> **Nada do que é feito na demonstração vai para o banco de verdade** — nem para a nuvem (Turso/Supabase),
> nem para os arquivos do programa, nem para a planilha do app de ponto.

---

### Como abrir

No computador onde o programa está instalado (com Python):

```
1. Abra a pasta do programa
2. Dê dois cliques em:  testar (modo demonstracao).bat
3. O navegador abre em  http://localhost:8502
4. Entre com:
     admin    / demo123   (administrador — vê tudo)
     operador / demo123   (operador — acesso de leitura)
```

O sistema de verdade continua na porta **8501**; os dois podem ficar abertos ao mesmo tempo.
Para encerrar, feche a janela preta do `.bat`.

---

### O que vem preenchido

| Parte | Dados de exemplo |
|---|---|
| RH | 13 funcionários fictícios, ponto dos últimos 30 dias, banco de horas, férias, atestados, cursos NR (válidos, vencendo e vencidos), EPIs e ocorrências |
| Estoque de Peças | Catálogo de peças, fornecedores e histórico de movimentações |
| Insumos Agrícolas | 9 produtos, locais, fazendas e 8 meses de movimentações |

Na tela de login e no menu lateral aparece o aviso **🧪 Modo demonstração**.

---

### Como funciona por dentro

- A cada abertura é criada uma **cópia do programa numa pasta temporária**, com bancos novos — os dados de
  exemplo somem ao abrir de novo.
- A cópia não leva os bancos, uploads, backups nem as senhas/chaves do sistema real.
- O sistema recusa qualquer conexão com bancos e serviços remotos enquanto está em demonstração.

---

### Dúvidas comuns

**Não abriu / deu erro de Python.** Rode antes o `iniciar programa.bat` uma vez, para instalar as bibliotecas.

**A porta 8502 está ocupada.** Já existe uma demonstração aberta — feche a janela preta dela e abra de novo.

**O executável (KITAGAWA.exe) tem modo demonstração?** Não. A demonstração é aberta pelo `.bat`.
