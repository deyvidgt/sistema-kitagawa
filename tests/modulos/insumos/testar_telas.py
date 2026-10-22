"""Abre todas as telas com os dados do modo demonstração, clica nos botões e faz lançamentos pela tela.

Uso:  python testar_telas.py   (SQLite de teste; leva 1–2 minutos)
"""

import base
from base import checa, secao

base.preparar()

import auth  # noqa: E402
import db  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import dados_exemplo  # noqa: E402

db.iniciar()
dados_exemplo._popular()
with db.conectado() as con:
    ADMIN = auth._dados_usuario(con.execute("SELECT * FROM usuarios WHERE usuario = 'admin'").fetchone())

PAGINAS = ["painel", "avisos", "estoque", "validades", "movimentar", "historico", "relatorios", "lavoura",
           "cadastros", "auditoria", "dados"]


def roda_pagina(nome, pasta):
    import importlib
    import sys

    sys.path.insert(0, pasta)
    from modulos.insumos import conexao

    conexao.url_postgres = lambda: None
    importlib.import_module(f"modulos.insumos.paginas.{nome}").pagina()


def abrir(nome, aba=None):
    at = AppTest.from_function(roda_pagina, args=(nome, str(base.PROGRAMA)), default_timeout=90)
    at.session_state["usuario"] = ADMIN
    if aba:  # Cadastros só monta a aba aberta
        at.session_state["aba_cadastros_ativa"] = aba
    at.run()
    return at


def sem_erro(at, msg):
    checa(not at.exception, msg)
    for e in at.exception:
        print("        ", e.message)


def widget(lista, rotulo, n=0):
    achados = [w for w in lista if w.label == rotulo or rotulo in (w.label or "")]
    return achados[n]


def n_mov():
    return db.escalar("SELECT COUNT(*) FROM movimentos")


secao("Abrir cada tela e clicar em cada botão")
ABAS_CADASTROS = ["🏠 Locais de estoque", "🌾 Fazendas", "👷 Funcionários", "🔗 Mesclar duplicados"]
for p, aba in [(p, None) for p in PAGINAS] + [("cadastros", a) for a in ABAS_CADASTROS]:
    at = abrir(p, aba)
    sem_erro(at, f"abrir {p}" + (f" › {aba}" if aba else ""))
    rotulos = [b.label for b in at.button if not b.disabled]
    for i, rotulo in enumerate(rotulos):
        if "Sair" in rotulo or "Desconectar" in rotulo:
            continue
        at = abrir(p, aba)
        botoes = [b for b in at.button if not b.disabled]
        if i >= len(botoes) or botoes[i].label != rotulo:
            continue
        botoes[i].click().run()
        sem_erro(at, f"{p}: clicar '{rotulo}'")

secao("Lavoura › Foliar")
at = AppTest.from_function(roda_pagina, args=("lavoura", str(base.PROGRAMA)), default_timeout=90)
at.session_state["usuario"] = ADMIN
at.session_state["_ins_lavoura"] = "foliar"
at.run()
sem_erro(at, "abrir lavoura › foliar")
checa(any("Foliar" in h.value for h in at.subheader) and len(at.dataframe) >= 1, "prazo do foliar por fazenda")
widget(at.button, "Salvar").click().run()
sem_erro(at, "salvar os prazos do foliar")

L1 = int(db.escalar("SELECT id FROM locais ORDER BY id"))
L2 = int(db.escalar("SELECT id FROM locais ORDER BY id DESC"))
P = int(db.escalar("SELECT id FROM produtos WHERE nome = 'PREMIO'"))

secao("Lançamentos pela tela Movimentar")
at = abrir("movimentar")
s0 = db.saldo(P, L1)
widget(at.selectbox, "Produto", 0).select(P).run()
widget(at.number_input, "Quantidade", 0).set_value(12.5).run()
widget(at.button, "Registrar entrada").click().run()
sem_erro(at, "entrada")
checa(db.saldo(P, L1) == round(s0 + 12.5, 4), "entrada soma no saldo")

at = abrir("movimentar")
s1, s2 = db.saldo(P, L1), db.saldo(P, L2)
widget(at.selectbox, "Produto", 1).select(P).run()
widget(at.selectbox, "Para (destino)").select(L2).run()
widget(at.number_input, "Quantidade", 1).set_value(2).run()
widget(at.button, "Registrar transferência").click().run()
sem_erro(at, "transferência")
checa(db.saldo(P, L1) == round(s1 - 2, 4) and db.saldo(P, L2) == round(s2 + 2, 4), "transferência move o saldo")
ultima = db.consulta("SELECT validade FROM movimentos WHERE tipo = 'TRANSFERENCIA' ORDER BY id DESC LIMIT 1")
checa(ultima.iloc[0]["validade"] is not None, "transferência leva a validade do lote da origem")

at = abrir("movimentar")
antes = n_mov()
widget(at.selectbox, "Produto", 1).select(P).run()
widget(at.selectbox, "Para (destino)").select(L2).run()
widget(at.number_input, "Quantidade", 1).set_value(999999).run()
widget(at.button, "Registrar transferência").click().run()
checa(n_mov() == antes and any("insuficiente" in e.value for e in at.error), "transferência sem saldo é bloqueada")

at = abrir("movimentar")
s1 = db.saldo(P, L1)
widget(at.selectbox, "Produto", 2).select(P).run()
widget(at.number_input, "Quantidade", 2).set_value(3).run()
widget(at.button, "Registrar devolução").click().run()
sem_erro(at, "devolução")
checa(db.saldo(P, L1) == round(s1 + 3, 4), "devolução soma no saldo")

at = abrir("movimentar")
s1 = db.saldo(P, L1)
widget(at.selectbox, "Motivo").select("Perda").run()
widget(at.selectbox, "Produto", 3).select(P).run()
[n for n in at.number_input if n.label == "Quantidade"][-1].set_value(1).run()
widget(at.button, "Registrar ajuste").click().run()
sem_erro(at, "ajuste (perda)")
checa(db.saldo(P, L1) == round(s1 - 1, 4), "perda desconta do saldo")

secao("Mesclar pela tela (sugestão)")
db.salvar_simples("fazendas", "Boa Vista 2")
at = abrir("cadastros", "🔗 Mesclar duplicados")
widget(at.radio, "O que mesclar").set_value("fazendas").run()
sugestao = [b for b in at.button if "⟷" in b.label and "BOA VISTA" in b.label]
checa(bool(sugestao), "sugere BOA VISTA e BOA VISTA 2 como duplicados")
if sugestao:
    sugestao[0].click().run()
    antes = db.escalar("SELECT COUNT(*) FROM fazendas")
    widget(at.button, "🔗 Mesclar").click().run()
    sem_erro(at, "mesclar")
    checa(db.escalar("SELECT COUNT(*) FROM fazendas") == antes - 1, "fazenda duplicada foi juntada")
    at.run()
    sem_erro(at, "tela depois de mesclar")

secao("Janelas (editar, excluir, cadastrar, usuários, avisos)")


def roda_codigo(codigo, pasta):
    import sys

    sys.path.insert(0, pasta)
    from modulos.insumos import conexao

    conexao.url_postgres = lambda: None
    exec(codigo, {})


def janela(codigo):
    """Abre uma janela (st.dialog) chamando a função dela direto, como se o botão tivesse sido clicado."""
    at = AppTest.from_function(roda_codigo, args=(codigo, str(base.PROGRAMA)), default_timeout=90)
    at.session_state["usuario"] = ADMIN
    at.run()
    return at


def clicar(at, rotulo):
    widget(at.button, rotulo).click().run()


# depois de salvar/excluir a tela recarrega: no sistema a janela fecha; aqui só reabre se o registro existe
MOV = "import db, lancamentos\nq = db.movimentos().query('id == {}')\nif len(q): lancamentos.{}(q.iloc[0].to_dict())"

with db.transacao() as con:
    m_ent = db.registrar(con, data=db.date.today(), tipo="ENTRADA", produto_id=P, quantidade=4, local_id=L1,
                         fornecedor="AGRO X", valor_unitario=50.0)
    m_tr = db.registrar(con, data=db.date.today(), tipo="TRANSFERENCIA", produto_id=P, quantidade=1, local_id=L1,
                        local_destino_id=L2)
at = janela(MOV.format(m_ent, "dialogo_editar"))
sem_erro(at, "abrir 'Editar lançamento' (entrada)")
widget(at.text_input, "Fornecedor").input("AGRO NOVA")
widget(at.number_input, "Valor unitário").set_value(61.9)
widget(at.number_input, "Quantidade").set_value(0)
clicar(at, "Salvar correção")
sem_erro(at, "salvar correção")
r = db.consulta("SELECT quantidade, fornecedor, valor_unitario FROM movimentos WHERE id = ?", (m_ent,)).iloc[0]
checa(r["fornecedor"] == "AGRO NOVA" and r["valor_unitario"] == 61.9 and r["quantidade"] == 0,
      "editar entrada: fornecedor, preço e quantidade 0")

at = janela(MOV.format(m_tr, "dialogo_editar"))
widget(at.selectbox, "Destino").select(L1)  # dentro do formulário: vale só ao clicar em Salvar
clicar(at, "Salvar correção")
checa(any("mesmo local" in e.value for e in at.error)
      and db.escalar("SELECT local_destino_id FROM movimentos WHERE id = ?", (m_tr,)) == L2,
      "editar transferência com origem = destino é recusado")

at = janela(MOV.format(m_tr, "dialogo_excluir"))
clicar(at, "Sim, excluir")
sem_erro(at, "excluir lançamento")
checa(not db.escalar("SELECT COUNT(*) FROM movimentos WHERE id = ?", (m_tr,)), "lançamento excluído pela janela")

at = janela("import paginas.cadastros as c\nc.dialogo_produto(None)")
widget(at.text_input, "Nome comercial").input("Produto da Janela")
clicar(at, "Salvar")
sem_erro(at, "novo produto pela janela")
checa(db.escalar("SELECT COUNT(*) FROM produtos WHERE chave = 'PRODUTODAJANELA'") == 1, "produto criado pela janela")

pid_j = db.escalar("SELECT id FROM produtos WHERE chave = 'PRODUTODAJANELA'")
at = janela(f"import db, paginas.cadastros as c\nc.dialogo_produto(db.produtos().query('id == {pid_j}').iloc[0].to_dict())")
widget(at.text_input, "Nome comercial").input("Premio")
clicar(at, "Salvar")
checa(any("Já existe" in e.value for e in at.error), "editar produto para nome repetido mostra erro")

at = janela("import paginas.cadastros as c\nc.dialogo_simples('fazendas', None)")
widget(at.text_input, "Nome").input("Fazenda Janela")
clicar(at, "Salvar")
checa(db.escalar("SELECT COUNT(*) FROM fazendas WHERE chave = 'FAZENDAJANELA'") == 1, "fazenda criada pela janela")
at = janela("import paginas.cadastros as c\nc.dialogo_simples('fazendas', None)")
widget(at.text_input, "Nome").input("Boa Vista 2")  # nome antigo (mesclado acima)
clicar(at, "Salvar")
checa(any("nome antigo" in e.value for e in at.error), "fazenda com nome antigo mostra qual é a certa")

reg = f"[{{'id': {P}, 'nome': 'PREMIO', 'n': 5, 'ativo': 1}}]"
at = janela(f"import paginas.cadastros as c\nc.dialogo_excluir('produtos', {reg})")
checa(any("Não é possível excluir" in e.value for e in at.error), "excluir produto com lançamentos oferece desativar")
fz_j = db.escalar("SELECT id FROM fazendas WHERE chave = 'FAZENDAJANELA'")
at = janela(f"import paginas.cadastros as c\nc.dialogo_excluir('fazendas', [{{'id': {fz_j}, 'nome': 'FAZENDA JANELA', 'n': 0}}])")
clicar(at, "Sim, excluir")
checa(not db.escalar("SELECT COUNT(*) FROM fazendas WHERE id = ?", (fz_j,)), "excluir fazenda sem lançamentos")
db.salvar_simples("fazendas", "Multi A")
db.salvar_simples("fazendas", "Multi B")
fz_a = db.escalar("SELECT id FROM fazendas WHERE chave = 'MULTIA'")
fz_b = db.escalar("SELECT id FROM fazendas WHERE chave = 'MULTIB'")
regs = f"[{{'id': {fz_a}, 'nome': 'MULTI A', 'n': 0}}, {{'id': {fz_b}, 'nome': 'MULTI B', 'n': 0}}]"
at = janela(f"import paginas.cadastros as c\nc.dialogo_excluir('fazendas', {regs})")
clicar(at, "Sim, excluir 2")
checa(not db.escalar("SELECT COUNT(*) FROM fazendas WHERE id IN (?, ?)", (fz_a, fz_b)),
      "excluir 2 fazendas marcadas de uma vez")

at = janela("import popup_avisos as p\np.mostrar(p.coletar())")
sem_erro(at, "abrir a janela de avisos importantes")

secao("Relatórios com produtos em outras unidades (DOSE)")
pdose = db.salvar_produto({"nome": "Bio Dose", "unidade": "DOSE", "classe": "Biológico"})
fz_any = db.escalar("SELECT id FROM fazendas ORDER BY id")
with db.transacao() as con:
    db.registrar(con, data=db.date.today(), tipo="ENTRADA", produto_id=pdose, quantidade=50, local_id=L1)
    db.registrar(con, data=db.date.today(), tipo="SAIDA", produto_id=pdose, quantidade=7, local_id=L1,
                 fazenda_id=fz_any)
at = abrir("relatorios")
sem_erro(at, "relatórios com unidade DOSE")
checa(any("DOSE" in d.value.columns for d in at.dataframe), "consumo em DOSE aparece nas tabelas por fazenda/classe")
at = abrir("painel")
sem_erro(at, "painel com unidade DOSE")

secao("Cópias automáticas (Importar / Backup)")
db.importar_tudo(db.exportar_tudo(False), motivo="teste")  # mesmos dados: só para existir uma cópia
n_copias, n_mov0 = len(db.copias()), n_mov()
at = abrir("dados")
sem_erro(at, "tela com cópias automáticas")
checa(any(s.label == "Cópia" for s in at.selectbox), "lista as cópias automáticas")
widget(at.button, "Preparar download").click().run()
sem_erro(at, "baixar uma cópia")
at = abrir("dados")
widget(at.checkbox, "Quero voltar os dados").check().run()
widget(at.button, "Voltar para esta cópia").click().run()
sem_erro(at, "voltar para uma cópia")
checa(len(db.copias()) == n_copias + 1 and n_mov() == n_mov0, "voltar para a cópia (e guardar a de antes)")

secao("Restaurar backup (aviso)")
import importlib  # noqa: E402
import sys  # noqa: E402

dados_pg = importlib.import_module("modulos.insumos.paginas.dados")
auth.criar("visitante", "Visitante", "1234")
backup = db.exportar_tudo()
backup["usuarios"] = [u for u in backup["usuarios"] if u["usuario"] != "visitante"]


def tela_aviso(dados, pasta):
    import sys

    sys.path.insert(0, pasta)
    from modulos.insumos import conexao

    conexao.url_postgres = lambda: None
    from modulos.insumos.paginas.dados import aviso_restaurar

    aviso_restaurar(dados)


at = AppTest.from_function(tela_aviso, args=(backup, str(base.PROGRAMA)))
at.session_state["usuario"] = ADMIN
at.run()
sem_erro(at, "aviso de restaurar")
checa(any("visitante" in e.value for e in at.error), "avisa quem não está no backup")
checa(dados_pg.ler_backup(b"isto nao e zip") is None, "arquivo inválido é recusado")

ok, _ = db.verificar_auditoria()
checa(ok, "auditoria íntegra")
base.terminar()
