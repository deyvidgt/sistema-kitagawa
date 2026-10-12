"""Simula o uso do sistema direto no banco: cadastrar, editar, excluir, movimentar, mesclar, importar e backup.

Uso:  python testar_banco.py             (SQLite de teste)
      python testar_banco.py --postgres  (PostgreSQL local de teste, igual ao Supabase; precisa do pgserver)
"""
import sys
from datetime import date

import base
from base import checa, espera_erro, secao

base.preparar(postgres="--postgres" in sys.argv)

import db  # noqa: E402
import importar  # noqa: E402

db.iniciar()


def contar(sql, params=()):
    return db.escalar(f"SELECT COUNT(*) FROM {sql}", params)


# ------------------------------------------------------------------ cadastros
secao("Cadastros")
db.salvar_simples("locais", "Depósito", descricao="Sede")
db.salvar_simples("locais", "Galpão")
L1, L2 = [int(i) for i in db.locais()["id"]]
espera_erro("local com nome repetido", db.salvar_simples, "locais", "depósito")
pA = db.salvar_produto({"nome": "Roundup Original", "classe": "Herbicida", "unidade": "L"})
pB = db.salvar_produto({"nome": "Roundup Orig.", "unidade": "L", "principio_ativo": "GLIFOSATO"})
pC = db.salvar_produto({"nome": "Engeo", "unidade": "L"})
espera_erro("produto igual com pontuação diferente", db.salvar_produto, {"nome": "ROUNDUP-ORIGINAL"})
espera_erro("produto sem nome", db.salvar_produto, {"nome": "  "})
for n in ("Santa Rita", "Vascocelos", "Vasconcelos"):
    db.salvar_simples("fazendas", n)
for n in ("João", "R. Cunha", "Ronaldo Cunha"):
    db.salvar_simples("funcionarios", n)
espera_erro("fazenda repetida", db.salvar_simples, "fazendas", "santa  rita")
F = {n: int(i) for n, i in zip(db.fazendas()["nome"], db.fazendas()["id"])}
FU = {n: int(i) for n, i in zip(db.funcionarios()["nome"], db.funcionarios()["id"])}
db.salvar_produto({"nome": "Engeo Pleno", "unidade": "L", "estoque_minimo": 5}, pC)
checa(db.escalar("SELECT nome FROM produtos WHERE id = ?", (pC,)) == "ENGEO PLENO", "editar nome do produto")
db.salvar_simples("fazendas", "Santa Rita", F["SANTA RITA"], ativo=False)
checa(contar("fazendas WHERE ativo = 0") == 1, "desativar fazenda")
db.salvar_simples("fazendas", "Santa Rita", F["SANTA RITA"], ativo=True)

# ------------------------------------------------------------------ movimentações
secao("Movimentações e saldo")
with db.transacao() as con:
    db.registrar(con, data=date(2026, 1, 1), tipo="ENTRADA", produto_id=pA, quantidade=100, local_id=L1)
    db.registrar(con, data=date(2026, 1, 2), tipo="ENTRADA", produto_id=pB, quantidade=50, local_id=L1)
    db.registrar(con, data=date(2026, 1, 3), tipo="SAIDA", produto_id=pA, quantidade=30, local_id=L1,
                 fazenda_id=F["VASCOCELOS"], funcionario_id=FU["R. CUNHA"])
    db.registrar(con, data=date(2026, 1, 3), tipo="SAIDA", produto_id=pB, quantidade=10, local_id=L1,
                 fazenda_id=F["VASCONCELOS"], funcionario_id=FU["RONALDO CUNHA"])
    db.registrar(con, data=date(2026, 1, 4), tipo="TRANSFERENCIA", produto_id=pA, quantidade=20, local_id=L1,
                 local_destino_id=L2)
    db.registrar(con, data=date(2026, 1, 5), tipo="DEVOLUCAO", produto_id=pA, quantidade=5, local_id=L1,
                 fazenda_id=F["VASCOCELOS"])
    db.registrar(con, data=date(2026, 1, 5), tipo="SAIDA", produto_id=pA, quantidade=7, local_id=L1,
                 afeta_estoque=False, origem="planilha")  # histórico da planilha: não mexe no saldo
    m_aj = db.registrar(con, data=date(2026, 1, 6), tipo="AJUSTE", produto_id=pA, quantidade=-2, local_id=L1,
                        motivo="Perda")
checa(db.saldo(pA, L1) == 53, f"saldo A no depósito = 100-30-20+5-2 ({db.saldo(pA, L1)})")
checa(db.saldo(pA, L2) == 20, f"transferência chegou no galpão ({db.saldo(pA, L2)})")
checa(db.saldo(pB, L1) == 40, f"saldo B ({db.saldo(pB, L1)})")
cons = db.consumo(date(2026, 1, 1), date(2026, 1, 31))
checa(round(cons["consumo"].sum(), 4) == 30 + 10 + 7 - 5, "consumo = saídas (inclusive planilha) - devoluções")
db.atualizar_movimento(m_aj, {"quantidade": -5, "motivo": "Avaria"})
checa(db.saldo(pA, L1) == 50, "editar lançamento recalcula o saldo")
db.excluir_movimento(m_aj)
checa(db.saldo(pA, L1) == 55, "excluir lançamento recalcula o saldo")
with db.transacao() as con:
    m_ent = db.registrar(con, data=date(2026, 1, 7), tipo="ENTRADA", produto_id=pC, quantidade=10, local_id=L1,
                         fornecedor="AGRO X", valor_unitario=50.0)
db.atualizar_movimento(m_ent, {"fornecedor": "AGRO Y", "valor_unitario": 55.5})
r = db.consulta("SELECT fornecedor, valor_unitario FROM movimentos WHERE id = ?", (m_ent,)).iloc[0]
checa(r["fornecedor"] == "AGRO Y" and r["valor_unitario"] == 55.5, "corrigir fornecedor e preço de uma entrada")
db.atualizar_movimento(m_ent, {"quantidade": 0})
checa(db.saldo(pC, L1) == 0, "lançamento com quantidade 0 é aceito (sem efeito no saldo)")
db.excluir_movimento(m_ent)

# ------------------------------------------------------------------ exclusão de cadastros
secao("Excluir cadastros")
espera_erro("excluir produto com lançamentos", db.excluir_cadastro, "produtos", pA)
espera_erro("excluir local que é destino de transferência", db.excluir_cadastro, "locais", L2)
pD = db.salvar_produto({"nome": "Produto Teste"})
db.excluir_cadastro("produtos", pD)
checa(contar("produtos WHERE id = ?", (pD,)) == 0, "excluir produto sem lançamentos")

# ------------------------------------------------------------------ mesclar
secao("Mesclar duplicados")
db.mesclar("produtos", pA, [pB])
checa(db.saldo(pA, L1) == 95, "saldos somados após mesclar produtos")
checa(db.escalar("SELECT principio_ativo FROM produtos WHERE id = ?", (pA,)) == "GLIFOSATO",
      "mesclar aproveita o princípio ativo do removido")
db.mesclar("fazendas", F["VASCONCELOS"], [F["VASCOCELOS"]])
db.mesclar("funcionarios", FU["RONALDO CUNHA"], [FU["R. CUNHA"]])
with db.transacao() as con:
    checa(db.achar_produto(con, "roundup orig") == pA, "nome do produto mesclado vira apelido")
    checa(db.obter_ou_criar_fazenda(con, "vascocelos") == F["VASCONCELOS"], "apelido de fazenda")
    checa(db.obter_ou_criar_funcionario(con, "R CUNHA") == FU["RONALDO CUNHA"], "apelido de funcionário")
db.mesclar("fazendas", F["SANTA RITA"], [F["VASCONCELOS"]])
with db.transacao() as con:
    checa(db.obter_ou_criar_fazenda(con, "vascocelos") == F["SANTA RITA"], "apelido segue mesclagem em cadeia")
db.mesclar("fazendas", F["SANTA RITA"], [F["VASCONCELOS"]])  # já mesclado (outra aba): não pode dar erro
checa(True, "mesclar cadastro que já tinha sido mesclado")
espera_erro("mesclar num cadastro que não existe mais", db.mesclar, "fazendas", F["VASCONCELOS"], [F["SANTA RITA"]])
espera_erro("fazenda nova com nome antigo", db.salvar_simples, "fazendas", "Vascocelos")
espera_erro("produto novo com nome antigo", db.salvar_produto, {"nome": "Roundup Orig"})

# ------------------------------------------------------------------ renomear
secao("Renomear")
pE = db.salvar_produto({"nome": "Xeque Matte"})
fz = F["SANTA RITA"]
with db.transacao() as con:
    db.registrar(con, data=date(2026, 2, 1), tipo="SAIDA", produto_id=pE, quantidade=3, local_id=L1,
                 fazenda_id=fz, afeta_estoque=False, origem="planilha")
db.salvar_produto({"nome": "Xeque Mate"}, pE)
db.salvar_simples("fazendas", "Sta Rita", fz)
with db.transacao() as con:
    checa(db.achar_produto(con, "Xeque Matte") == pE, "nome antigo do produto renomeado é reconhecido")
    checa(db.obter_ou_criar_fazenda(con, "Santa Rita") == fz, "nome antigo da fazenda renomeada é reconhecido")
db.salvar_produto({"nome": "Xeque Matte"}, pE)  # volta ao nome antigo
db.salvar_produto({"nome": "Xeque Mate"}, pE)
checa(contar("produtos WHERE id = ?", (pE,)) == 1, "renomear de volta e de novo")
outro = db.salvar_produto({"nome": "Outro"})
espera_erro("renomear outro produto para um nome antigo", db.salvar_produto, {"nome": "Xeque Matte"}, outro)

# ------------------------------------------------------------------ importação
secao("Importação da planilha (atualizar)")
saida = {"data": date(2026, 2, 1), "chave": "XEQUEMATTE", "qtd": 3.0, "unidade": None, "tipo": "SAIDA",
         "fazenda": "SANTA RITA", "funcionario": None, "obs": None}
dados = {"catalogo": {"XEQUEMATTE": {"nome": "XEQUE MATTE", "unidade": "L", "unidades": {}}},
         "estoques": [], "saidas": [saida], "avisos": [], "saidas_ignoradas": 0}
checa(len(importar.analisar(dados)["saidas_novas"]) == 0, "planilha com nomes antigos não repete saídas")
dados2 = {**dados, "catalogo": {"XEQMATE": {"nome": "XEQ MATE", "unidade": "L", "unidades": {}}},
          "saidas": [{**saida, "chave": "XEQMATE"}]}
antes = contar("movimentos")
importar.aplicar(dados2, importar.analisar(dados2), {"XEQMATE": pE}, atualizar_saldos=False,
                 importar_saidas=True, data_inventario=date.today())
checa(contar("movimentos") == antes, "nome desconhecido ligado a produto existente não duplica saídas")
with db.transacao() as con:
    checa(db.achar_produto(con, "XEQ MATE") == pE, "nome ligado na importação vira apelido")
dados3 = {"catalogo": {"ENGEOPLENO": {"nome": "ENGEO PLENO", "unidade": "L", "unidades": {}}},
          "estoques": [{"local": "SFS BARRACÃO", "chave": "ENGEOPLENO", "qtd": 12.0, "unidade": "L",
                        "validade": None, "validade_obs": None}], "saidas": [], "avisos": [], "saidas_ignoradas": 0}
importar.aplicar(dados3, importar.analisar(dados3), {}, atualizar_saldos=True, importar_saidas=False,
                 data_inventario=date.today())
barracao = db.escalar("SELECT id FROM locais WHERE nome = 'SFS BARRACÃO'")
checa(db.saldo(pC, barracao) == 12, "importação ajusta o saldo para a contagem da planilha")

# ------------------------------------------------------------------ nomes antigos pela auditoria
secao("Recuperar nomes antigos de renomeações (versões antigas)")
g = db.salvar_produto({"nome": "Gama Velho"})
db.salvar_produto({"nome": "Gama Novo"}, g)
h = db.salvar_produto({"nome": "Delta"})
db.salvar_produto({"nome": "Delta 2"}, h)
db.mesclar("produtos", g, [h])  # renomeado e depois mesclado
with db.transacao() as con:  # simula banco de antes da 1.10.1: renomeações sem apelido
    con.execute("DELETE FROM produto_apelidos WHERE chave IN ('GAMAVELHO', 'DELTA')")
    db._apelidos_de_renomeacoes_antigas(con)
    checa(db.achar_produto(con, "Gama Velho") == g, "nome antigo recuperado da auditoria")
    checa(db.achar_produto(con, "Delta") == g, "nome antigo de cadastro mesclado vai para o que ficou")

# ------------------------------------------------------------------ validades
secao("Validades (quanto resta de cada lote)")
pv = db.salvar_produto({"nome": "Validade Teste"})
with db.transacao() as con:
    velho = db.registrar(con, data=date(2025, 1, 1), tipo="ENTRADA", produto_id=pv, quantidade=10, local_id=L1,
                         validade=date(2025, 6, 30))
    db.registrar(con, data=date(2025, 3, 1), tipo="SAIDA", produto_id=pv, quantidade=8, local_id=L1)
    novo = db.registrar(con, data=date(2026, 1, 1), tipo="ENTRADA", produto_id=pv, quantidade=20, local_id=L1,
                        validade=date(2027, 12, 31))
v = db.validades().set_index("id")
checa(v.loc[velho, "saldo"] == 2, f"lote velho: sobram 2 de 10 ({v.loc[velho, 'saldo']})")
checa(v.loc[novo, "saldo"] == 20 and v.loc[novo, "saldo_local"] == 22, "lote novo inteiro; total no local 22")
with db.transacao() as con:
    db.registrar(con, data=date(2026, 2, 1), tipo="SAIDA", produto_id=pv, quantidade=5, local_id=L1)
v = db.validades().set_index("id")
checa(v.loc[velho, "saldo"] == 0, "lote vencido já usado não aparece mais como vencido com saldo")
checa(v.loc[novo, "saldo"] == 17, f"lote novo desconta o que saiu além do velho ({v.loc[novo, 'saldo']})")
info = db.validade_para_transferir(pv, L1)
checa(info and info["validade"] == date(2027, 12, 31) and info["resta"] == 17,
      "transferência sugere a validade do lote mais antigo que ainda tem saldo")
with db.transacao() as con:
    tr = db.registrar(con, data=date(2026, 3, 1), tipo="TRANSFERENCIA", produto_id=pv, quantidade=5, local_id=L1,
                      local_destino_id=L2, validade=info["validade"])
v = db.validades().set_index("id")
checa(tr in v.index and v.loc[tr, "local_id"] == L2 and v.loc[tr, "saldo"] == 5,
      "validade vai junto para o local de destino (5 no galpão)")
checa(v.loc[novo, "saldo"] == 12, f"lote na origem diminui com a transferência ({v.loc[novo, 'saldo']})")

# ------------------------------------------------------------------ usuários
secao("Usuários")
import auth  # noqa: E402

u1 = auth.criar("chefe", "Chefe", "1234", "admin")
u2 = auth.criar("ajudante", "Ajudante", "1234")
espera_erro("usuário repetido", auth.criar, "Chefe", "Outro", "1234")
espera_erro("editar usuário com nome vazio", auth.atualizar, u2, "  ", "operador", True)
espera_erro("tirar o único administrador", auth.atualizar, u1, "Chefe", "operador", True)
espera_erro("senha curta", auth.validar_senha, "12", "12")
checa(auth.autenticar("chefe", "1234")["id"] == u1, "login com senha certa")
for _ in range(auth.MAX_TENTATIVAS):
    try:
        auth.autenticar("ajudante", "errada")
    except auth.ErroLogin:
        pass
try:
    auth.autenticar("ajudante", "1234")
    checa(False, "bloqueia depois de várias senhas erradas")
except auth.ErroLogin as e:
    checa("bloqueado" in str(e), "bloqueia depois de várias senhas erradas")
auth.desbloquear(u2)
checa(auth.autenticar("ajudante", "1234")["id"] == u2, "desbloquear libera o login")

# ------------------------------------------------------------------ backup, auditoria, apagar
secao("Backup e auditoria")
db.salvar_simples("funcionarios", "Fulano")
db.salvar_simples("funcionarios", "Fulano Silva")
fa = db.escalar("SELECT id FROM funcionarios WHERE chave = 'FULANO'")
fb = db.escalar("SELECT id FROM funcionarios WHERE chave = 'FULANOSILVA'")
db.mesclar("funcionarios", fb, [fa])
db.excluir_cadastro("funcionarios", fb)
checa(contar("funcionario_apelidos WHERE funcionario_id = ?", (fb,)) == 0, "excluir cadastro apaga os apelidos")
tudo = db.exportar_tudo()
db.importar_tudo(tudo)
checa(contar("movimentos") == len(tudo["movimentos"]), "backup: lançamentos voltam iguais")
checa(contar("produto_apelidos") == len(tudo["produto_apelidos"]), "backup: apelidos voltam iguais")
checa(db.saldo(pA, L1) == 95, "backup: saldos voltam iguais")
ok, linha = db.verificar_auditoria()
checa(ok, f"auditoria íntegra (sem adulteração){'' if ok else f' — linha {linha}'}")

secao("Cópias automáticas (antes de substituir tudo / restaurar)")
antes_mov, antes_prod = contar("movimentos"), contar("produtos")
n_copias = len(db.copias())
db.apagar_tudo()
checa(db.banco_vazio(), "substituir tudo apaga cadastros e lançamentos")
checa(len(db.copias()) == n_copias + 1, "cópia automática guardada antes de apagar")
copia = db.ler_copia(int(db.copias().iloc[0]["id"]))
checa(len(copia["movimentos"]) == antes_mov, "a cópia tem todos os lançamentos")
db.importar_tudo(copia, motivo="voltar para uma cópia automática")
checa(contar("movimentos") == antes_mov and contar("produtos") == antes_prod, "voltar para a cópia recupera tudo")
checa(db.saldo(pA, L1) == 95, "voltar para a cópia recupera os saldos")
n_copias = len(db.copias())
db.importar_tudo(copia, motivo="voltar para uma cópia automática")  # agora com dados: guarda o que existia
checa(len(db.copias()) == n_copias + 1, "voltar para a cópia também guarda uma cópia do que existia")
for _ in range(db.COPIAS_GUARDADAS + 2):
    with db.transacao() as con:
        db.guardar_copia(con, "teste")
checa(len(db.copias()) == db.COPIAS_GUARDADAS, f"guarda só as {db.COPIAS_GUARDADAS} mais recentes")
ok, linha = db.verificar_auditoria()
checa(ok, "auditoria íntegra depois de apagar e restaurar")
db.apagar_tudo()
n = len(db.copias())
db.apagar_tudo()
checa(len(db.copias()) == n, "banco vazio não gera cópia (nada a guardar)")

base.terminar()
