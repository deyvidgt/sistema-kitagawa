"""Dados de exemplo do módulo: usados pelo modo demonstração (modo_demo.py) e pelos testes de tela.

Fica no pacote (não em tests/) porque a cópia de demonstração não leva a pasta tests/."""
from datetime import date, timedelta

from . import auth
from . import db
from . import lavoura


PRODUTOS = [
    # nome, classe, princípio ativo, unidade, mínimo, dose/ha
    ("ROUNDUP ORIGINAL", "Herbicida", "Glifosato", "L", 200, 3.0),
    ("ZETHAMAXX", "Herbicida", "Imazetapir + Flumioxazina", "KG", 20, 0.5),
    ("XEQUE MATE", "Herbicida", "Haloxifope-P-metílico", "L", 40, 0.5),
    ("ENGEO PLENO S", "Inseticida", "Tiametoxam + Lambda-cialotrina", "L", 30, 0.25),
    ("PREMIO", "Inseticida", "Clorantraniliprole", "L", 10, 0.05),
    ("FOX XPRO", "Fungicida", "Bixafem + Protioconazol + Trifloxistrobina", "L", 40, 0.5),
    ("ELATUS", "Fungicida", "Azoxistrobina + Benzovindiflupir", "KG", 10, 0.2),
    ("AUREO", "Adjuvante", "Éster metílico de óleo de soja", "L", 50, 0.25),
    ("BIOMAX FOLIAR", "Fertilizante / Foliar", "Extrato de algas + micronutrientes", "L", 30, 1.0),
]
LOCAIS = [("DEPÓSITO CENTRAL", "Sede"), ("GALPÃO SANTA RITA", "Fazenda Santa Rita")]
FAZENDAS = ["SANTA RITA", "BOA VISTA", "VASCONCELOS", "SÃO JOÃO"]
FUNCIONARIOS = ["JOÃO SILVA", "MARIA SOUZA", "PEDRO LIMA"]
CULTURAS = ["Soja", "Milho", "Soja", "Algodão"]


def _popular():
    """Cadastros e oito meses de movimentações, terminando hoje."""
    hoje = date.today()
    auth.criar("admin", "Administrador (demo)", "demo", "admin")
    auth.criar("operador", "Operador (demo)", "demo", "operador")
    for nome, desc in LOCAIS:
        db.salvar_simples("locais", nome, descricao=desc)
    for nome in FAZENDAS:
        db.salvar_simples("fazendas", nome)
    for nome in FUNCIONARIOS:
        db.salvar_simples("funcionarios", nome)
    pids = [db.salvar_produto({"nome": n, "classe": c, "principio_ativo": pa, "unidade": un,
                               "estoque_minimo": minimo, "dose_ha": dose,
                               "dose_unidade": "kg/ha" if un == "KG" else "L/ha"})
            for n, c, pa, un, minimo, dose in PRODUTOS]
    with db.conectado() as con:
        loc = [r[0] for r in con.execute("SELECT id FROM locais ORDER BY id").fetchall()]
        faz = [r[0] for r in con.execute("SELECT id FROM fazendas ORDER BY nome").fetchall()]
        fun = [r[0] for r in con.execute("SELECT id FROM funcionarios ORDER BY nome").fetchall()]

    inicio = hoje - timedelta(days=240)
    with db.transacao() as con:
        for i, pid in enumerate(pids):
            minimo, dose = PRODUTOS[i][4], PRODUTOS[i][5]
            # saídas para as fazendas, metade de cada local
            saidas, n = [], 6 + (i % 4) * 2
            for s in range(n):
                area = 40 + 15 * ((s + i) % 5)
                saidas.append((inicio + timedelta(days=80 + s * (150 // n) + i), loc[s % 2], (i + s) % len(faz),
                               s, area, round(area * dose, 2)))
            usado = sum(q for *_, q in saidas)
            usado_galpao = sum(q for _, l, *_, q in saidas if l == loc[1])
            # saldo que sobra: uns produtos acabando ou abaixo do mínimo, para o Painel e os Avisos
            sobra = minimo * {1: 0.4, 2: 0, 4: 0.6}.get(i, 1.5 + (i % 3) * 0.5)
            total = usado + sobra
            inventario = round(total * 0.3, 2)
            # saldo inicial e uma compra com validade (um produto vencido e um vencendo, para a tela Validades)
            db.registrar(con, data=inicio, tipo="INVENTARIO", produto_id=pid, quantidade=inventario,
                         local_id=loc[0], origem="demo", usuario="admin")
            validade = (hoje - timedelta(days=10) if i == 6 else
                        hoje + timedelta(days=20) if i == 4 else hoje + timedelta(days=400 + 30 * i))
            db.registrar(con, data=inicio + timedelta(days=30 + i), tipo="ENTRADA", produto_id=pid,
                         quantidade=round(total - inventario, 2), local_id=loc[0], validade=validade,
                         lote=f"L2026{i:03d}", nota_fiscal=f"{48100 + i}", fornecedor="AGRO DISTRIBUIDORA EXEMPLO",
                         valor_unitario=round(25 + 18 * i, 2), origem="demo", usuario="admin")
            db.registrar(con, data=inicio + timedelta(days=40 + i), tipo="TRANSFERENCIA", produto_id=pid,
                         quantidade=round(usado_galpao + sobra * 0.3, 2), local_id=loc[0], local_destino_id=loc[1],
                         origem="demo", usuario="admin")
            for dia, local, f, s, area, qtd in saidas:
                db.registrar(con, data=dia, tipo="SAIDA", produto_id=pid, quantidade=qtd, local_id=local,
                             fazenda_id=faz[f], funcionario_id=fun[s % len(fun)], cultura=CULTURAS[f],
                             talhao=f"T{(s % 6) + 1:02d}", area_ha=area, origem="demo", usuario="operador")
        # uma devolução e um ajuste de contagem
        db.registrar(con, data=hoje - timedelta(days=12), tipo="DEVOLUCAO", produto_id=pids[0], quantidade=20,
                     local_id=loc[0], fazenda_id=faz[1], origem="demo", usuario="operador")
        db.registrar(con, data=hoje - timedelta(days=5), tipo="AJUSTE", produto_id=pids[7], quantidade=-5,
                     local_id=loc[0], motivo="Avaria", observacao="Bombona furada", origem="demo",
                     usuario="admin")
        # lavoura: chuvas dos últimos 60 dias, colheita, aplicações aéreas e chegadas a granel
        for d in range(0, 60, 4):
            for f, fid in enumerate(faz):
                if (d + f) % 3:
                    lavoura.gravar_chuva(con, hoje - timedelta(days=d), fid, 5 + (d * 7 + f * 11) % 40,
                                         origem="demo", usuario="operador")
        for d in range(5):
            lavoura.gravar_colheita(con, hoje - timedelta(days=20 - d), faz[d % len(faz)], 450 + 90 * d, "FRENTE 67",
                                    155 + d, 0.55 + d / 100, origem="demo", usuario="operador")
        lavoura.gravar_aplicacao(con, hoje - timedelta(days=30), faz[0], "Drone", "Maturador", 42,
                                 "Triplex 1,05 L/ha", origem="demo", usuario="admin")
        lavoura.gravar_aplicacao(con, hoje - timedelta(days=15), faz[1], "Avião", "Pré-seca", 120,
                                 origem="demo", usuario="admin")
        calcario = db.obter_ou_criar_produto(con, "CALCÁRIO DOLOMÍTICO", unidade="KG")
        for d, f, kg in ((25, 0, 48440), (25, 0, 47000), (18, 1, 55060)):
            lavoura.gravar_granel(con, hoje - timedelta(days=d), calcario, kg, faz[f], talhao="Soqueira",
                                  origem="demo", usuario="operador")
