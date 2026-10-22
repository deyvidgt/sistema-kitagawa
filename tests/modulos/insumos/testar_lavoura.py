"""Lavoura: chuvas, colheita, aplicações aéreas, chegadas a granel e a importação do histórico da planilha.

Uso:  python testar_lavoura.py             (SQLite de teste)
      python testar_lavoura.py --postgres  (PostgreSQL local de teste, igual ao Supabase; precisa do pgserver)

A planilha de importação é montada aqui (não usa a planilha real do cliente) com os casos difíceis encontrados
nela: título "DEZEMBRO 2023" com datas digitadas em 2024, bloco de mês sem datas, datas malformadas
('16,12,2024', '29/112024'), TOTAL digitado errado, caminhões iguais no mesmo dia, toneladas misturadas com kg
e descarga no barracão.
"""
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import base
from base import checa, espera_erro, secao

base.preparar(postgres="--postgres" in sys.argv)

import openpyxl  # noqa: E402

import avisos  # noqa: E402
import db  # noqa: E402
import importar_lavoura as IL  # noqa: E402
import lavoura  # noqa: E402

db.iniciar()


def contar(tabela):
    return db.escalar(f"SELECT COUNT(*) FROM {tabela}")


# ------------------------------------------------------------------ chuvas, colheita, aplicações
secao("Lançamentos da lavoura")
with db.transacao() as con:
    F1 = db.obter_ou_criar_fazenda(con, "Santal")
    F2 = db.obter_ou_criar_fazenda(con, "Santal Velha")
    F3 = db.obter_ou_criar_fazenda(con, "Nova Esperança")
    L1 = db.obter_ou_criar_local(con, "SFS BARRACÃO")
D = date(2026, 10, 1)
_, nova = lavoura.salvar_chuva(D, F1, 12)
checa(nova and contar("chuvas") == 1, "chuva do dia gravada")
_, nova = lavoura.salvar_chuva(D, F1, 15.5)
checa(not nova and contar("chuvas") == 1 and float(lavoura.chuvas()["milimetros"].iloc[0]) == 15.5,
      "relançar o mesmo dia corrige em vez de duplicar")
espera_erro("chuva negativa", lavoura.salvar_chuva, D, F1, -1)
lavoura.salvar_chuva(D, F2, 30)
lavoura.salvar_chuva(D + timedelta(days=1), F2, 8)
C1 = lavoura.salvar_colheita(D, F2, 691, "FRENTE 67", 162, 0.54)
lavoura.salvar_colheita(D + timedelta(days=1), F2, 309, "FRENTE 67", None, None)
espera_erro("colheita sem toneladas", lavoura.salvar_colheita, D, F2, 0)
r = lavoura.resumo_colheita(lavoura.colheitas(), "fazenda").iloc[0]
checa(r["toneladas"] == 1000 and round(r["atr_medio"], 1) == 162.0,
      "resumo: soma as toneladas e o ATR médio ignora o dia sem ATR")
A1 = lavoura.salvar_aplicacao(D, F2, "Drone", "Maturador", 40, "Triplex 1,05 L/ha", "Piloto X")
checa(contar("aplicacoes_aereas") == 1, "aplicação aérea gravada")
checa(len(lavoura.chuvas(D, D, [F2])) == 1, "filtro por período e fazenda")

secao("Corrigir registros")
def _alteracoes():
    aud = db.auditoria()
    return len(aud[(aud["acao"] == "ALTERAR") & aud["entidade"].isin(["chuva", "colheita", "aplicação aérea"])])


n_alt = _alteracoes()
CH = int(lavoura.chuvas(D, D, [F1])["id"].iloc[0])
lavoura.atualizar("chuvas", CH, {"milimetros": 18, "observacao": "  relido  "})
r = lavoura.chuvas(D, D, [F1]).iloc[0]
checa(float(r["milimetros"]) == 18 and r["observacao"] == "relido", "corrigir os mm e a observação da chuva")
espera_erro("chuva no mesmo dia e fazenda de outra leitura", lavoura.atualizar, "chuvas", CH, {"fazenda_id": F2})
espera_erro("chuva negativa na correção", lavoura.atualizar, "chuvas", CH, {"milimetros": -2})
CX = int(lavoura.colheitas().sort_values("id")["id"].iloc[-1])
lavoura.atualizar("colheitas", CX, {"toneladas": 320, "atr": 158, "frente": "FRENTE 70", "fazenda_id": F3})
r = lavoura.colheitas().set_index("id").loc[CX]
checa(r["toneladas"] == 320 and r["atr"] == 158 and r["frente"] == "FRENTE 70" and r["fazenda_id"] == F3,
      "corrigir toneladas, ATR, frente e fazenda da colheita")
espera_erro("colheita com zero toneladas na correção", lavoura.atualizar, "colheitas", CX, {"toneladas": 0})
lavoura.atualizar("aplicacoes_aereas", A1, {"meio": "Avião", "area_ha": 55, "campo_invalido": "x"})
r = lavoura.aplicacoes().set_index("id").loc[A1]
checa(r["meio"] == "Avião" and r["area_ha"] == 55, "corrigir meio e área da aplicação (campo estranho ignorado)")
checa(_alteracoes() == n_alt + 3, "cada correção fica na auditoria (as recusadas não)")
lavoura.atualizar("colheitas", CX, {"fazenda_id": F2})  # volta, para os testes de mesclar abaixo

secao("Chegadas a granel")
with db.transacao() as con:
    P = db.obter_ou_criar_produto(con, "CALCÁRIO", unidade="KG")
    lavoura.gravar_granel(con, date.today(), P, 47000, F1)
    espera_erro("granel sem fazenda", lavoura.gravar_granel, con, date.today(), P, 1, None)
checa(len(lavoura.granel()) == 1, "chegada registrada")
saldo = db.saldo_total_por_produto().set_index("produto_id").loc[P, "saldo"]
checa(saldo == 0, "chegada a granel não mexe no saldo dos depósitos")
checa(float(db.consumo()["consumo"].sum()) == 47000, "chegada a granel conta no consumo da fazenda")
checa(P not in set(avisos.produtos_acabando()["produto_id"]), "chegada a granel não gera aviso de estoque")

secao("Prazo do foliar")
HOJE = date(2026, 10, 20)
AF = lavoura.salvar_aplicacao(date(2026, 8, 1), F1, "Drone", lavoura.FINALIDADE_FOLIAR, 30)  # vence 30/09
with db.transacao() as con:
    F4 = db.obter_ou_criar_fazenda(con, "Sem Foliar")
    PF = db.obter_ou_criar_produto(con, "BIOMAX FOLIAR", unidade="L", classe=lavoura.CLASSE_FOLIAR)
    db.registrar(con, data=date(2026, 8, 1), tipo="ENTRADA", produto_id=PF, quantidade=100, local_id=L1)
    db.registrar(con, data=date(2026, 10, 10), tipo="SAIDA", produto_id=PF, quantidade=20, local_id=L1,
                 fazenda_id=F2)  # bomba: vence 09/12
    db.registrar(con, data=date(2026, 8, 25), tipo="SAIDA", produto_id=PF, quantidade=10, local_id=L1,
                 fazenda_id=F3)  # vence 24/10
    db.registrar(con, data=date(2026, 10, 15), tipo="SAIDA", produto_id=P, quantidade=5, local_id=L1,
                 fazenda_id=F4)  # calcário não é foliar
    lavoura.gravar_granel(con, date(2026, 10, 15), PF, 50, F4)  # granel não é aplicação
fol = lavoura.aplicacoes_foliar()
checa(len(fol) == 3 and set(fol["meio"]) == {"Drone", lavoura.MEIO_BOMBA},
      "foliar: aérea foliar + saídas de produto foliar (maturador, calcário e granel ficam fora)")
checa(len(lavoura.aplicacoes_foliar(fazenda_ids=[F2])) == 1, "foliar: filtro por fazenda")
sit = lavoura.situacao_foliar(HOJE).set_index("fazenda_id")
checa(sit.loc[F1, "situacao"] == lavoura.VENCIDA and sit.loc[F1, "dias"] == -20, "vencida: 20 dias de atraso")
checa(sit.loc[F3, "situacao"] == lavoura.EM_BREVE and sit.loc[F3, "dias"] == 4, "vence em breve: faltam 4 dias")
checa(sit.loc[F2, "situacao"] == lavoura.EM_DIA and sit.loc[F2, "meio"] == lavoura.MEIO_BOMBA, "em dia (bomba)")
checa(sit.loc[F4, "situacao"] == lavoura.SEM_REGISTRO, "fazenda sem foliar")
checa(list(lavoura.situacao_foliar(HOJE)["fazenda_id"])[:3] == [F1, F3, F2], "ordem: mais urgente primeiro")
checa(lavoura.situacao_foliar(date(2026, 8, 10)).set_index("fazenda_id").loc[F2, "situacao"]
      == lavoura.SEM_REGISTRO, "aplicação futura não conta como a última")
db.salvar_config("foliar_intervalo", 90)
checa(lavoura.situacao_foliar(HOJE).set_index("fazenda_id").loc[F1, "situacao"] == lavoura.EM_BREVE,
      "intervalo configurável (90 dias)")
db.salvar_config("foliar_intervalo", 60)
db.desativar_cadastros("fazendas", [F4])
checa(F4 not in set(lavoura.situacao_foliar(HOJE)["fazenda_id"]), "fazenda desativada sai da lista")
lavoura.excluir("aplicacoes_aereas", AF)  # o backup abaixo conta as aplicações

secao("Fazendas: excluir, mesclar e apagar tudo")
espera_erro("excluir fazenda com chuva", db.excluir_cadastro, "fazendas", F2)
db.mesclar("fazendas", F1, [F2])
ch = lavoura.chuvas()
checa(len(ch) == 2 and set(ch["fazenda_id"]) == {F1}, "mesclar leva as chuvas para a fazenda que fica")
checa(float(ch[ch["data"] == "2026-10-01"]["milimetros"].iloc[0]) == 18,
      "no dia com leitura nas duas, vale a da fazenda que fica")
checa(set(lavoura.colheitas()["fazenda_id"]) == {F1} and set(lavoura.aplicacoes()["fazenda_id"]) == {F1},
      "mesclar leva colheita e aplicações")
lavoura.excluir("colheitas", C1)
checa(contar("colheitas") == 1, "excluir colheita")
espera_erro("excluir de tabela desconhecida", lavoura.excluir, "movimentos", 1)

secao("Backup com a lavoura")
copia = db.exportar_tudo(com_auditoria=False)
checa(len(copia["chuvas"]) == 2 and len(copia["aplicacoes_aereas"]) == 1, "o backup leva chuvas e aplicações")
db.importar_tudo(copia, motivo="teste de restauração")
checa(contar("chuvas") == 2 and contar("colheitas") == 1 and contar("aplicacoes_aereas") == 1,
      "restaurar o backup traz a lavoura de volta")
antigo = {k: v for k, v in copia.items() if k not in db.TABELAS_LAVOURA}
db.importar_tudo(antigo, motivo="backup de antes da lavoura")
checa(contar("chuvas") == 0, "backup antigo (sem as tabelas novas) restaura sem erro")
db.importar_tudo(copia, motivo="volta")
db.apagar_tudo()
checa(contar("chuvas") == 2 and F1 in set(db.fazendas(False)["id"].astype(int)),
      "apagar tudo (reimportar o estoque) mantém as chuvas e as fazendas delas")

# ------------------------------------------------------------------ importação da planilha
secao("Importar histórico da planilha")
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "CHUVAS SFS 2024"
linhas = [
    ["  CHUVAS DE DEZEMBRO 2024"],
    ["CHUVAS ", "02/12/2024", "16,12,2024", "30.12.2024", "Coluna 11", "TOTAL"],
    ["SANTAL", 10, 20, None, None, 30],
    ["NOVA ESPERANÇA", 5, None, 7, 3, 99],          # TOTAL errado; 3 mm numa coluna sem data
    [None],
    ["CHUVAS DO MES DE NOVEMBRO 2024"],
    ["CHUVAS", "29/112024", "TOTAL"],
    ["SANTAL", 40, 40],
    ["CHUVAS DO MES DE DEZEMBRO 2023"],             # datas digitadas com 2024 sob o título de 2023
    ["CHUVA", datetime(2024, 12, 4), datetime(2024, 12, 6), "TOTAL"],
    ["SANTAL", 8, 9, 17],
    ["ABRIL", None, None, "TOTAL"],                  # bloco sem datas: não importa
    ["SANTAL", 50, None, 50],
    ["MÊS 10/26"],
    ["DATA", datetime(2026, 10, 4), "TOTAL"],
    ["SANTAL", 12, 12],
    ["ISRRAEL", 3, 3],                               # erro de digitação de 'ISRAEL' (mais usado abaixo)
]
for linha in linhas:
    ws.append(linha)
ws2 = wb.create_sheet("CHUVAS 2025")
ws2.append(["JANEIRO", datetime(2025, 1, 4), datetime(2025, 1, 11), "TOTAL"])
for _ in range(3):
    ws2.append(["ISRAEL", 1, 2, 3])
ws3 = wb.create_sheet("Página48")
ws3.append(["FRENTE 67", "Data", "Tonelada Colhidas", "ATR", "AR"])
ws3.append(["ANDRÉ 38023", datetime(2024, 10, 14), 691, 162, 0.54])
ws3.append(["ANDRÉ 38023", datetime(2024, 10, 27), 244, 0, 0])
ws4 = wb.create_sheet("VOOS DRONE E AVIAO ")
ws4.append(["APLICAÇÕES", datetime(2024, 4, 9), datetime(2025, 2, 14)])
ws4.append(["SANTAL", "PRE SECA ", None])
ws4.append(["ISRAEL", None, "MATURADOR  1.05 DE TRIPLEX"])
ws5 = wb.create_sheet("CHEGADA DE PRODUTOS ROÇA 2026")
ws5.append(["                  CHEGADA"])
ws5.append(["DATA DE CHEGADA ", "PRODUTOS", "QUANTIDADE T", "ARÉA DESCARREGADA ", "RESPONSÁVEL"])
ws5.append([datetime(2026, 4, 22), "CALCARIO ", 55.06, "SANTAL (SOQUEIRA)", "PEDRO"])
ws5.append([datetime(2026, 4, 22), "K-FORT", 47000, "SANTAL", "PEDRO"])
ws5.append([datetime(2026, 4, 22), "K-FORT", 47000, "SANTAL", "PEDRO"])   # segundo caminhão igual
ws5.append([datetime(2026, 9, 3), "EURO TRIX", 1550, "BARRACÃO S.F.S", "PEDRO"])
ws5.append([datetime(2026, 4, 30), "ECOCANA", 100, "SANTAL", "PEDRO"])
ws6 = wb.create_sheet("chegada de DIEESEL ")
ws6.append(["DATA ", "QUANTIDADE ", "FROTA DESCARREGADA ", "RESPONSAVEL PELO RECEB"])
ws6.append([datetime(2025, 12, 25), 50000, None, "GERSION"])
arquivo = Path(tempfile.mkdtemp()) / "planilha.xlsx"
wb.save(arquivo)

dados = IL.ler(arquivo)
leituras, conflitos = IL.chuvas_sem_repeticao(dados)
por_dia = {(r["fazenda"], r["data"]): r["mm"] for r in leituras}
checa(por_dia.get(("SANTAL", date(2024, 12, 16))) == 20 and por_dia.get(("NOVA ESPERANÇA", date(2024, 12, 30))) == 7,
      "datas '16,12,2024' e '30.12.2024'")
checa(por_dia.get(("SANTAL", date(2024, 11, 29))) == 40, "data malformada '29/112024'")
checa(por_dia.get(("SANTAL", date(2023, 12, 4))) == 8 and ("SANTAL", date(2024, 12, 4)) not in por_dia,
      "título 'DEZEMBRO 2023' corrige o ano das datas digitadas como 2024")
checa(("NOVA ESPERANÇA", date(2024, 12, 2)) in por_dia, "fazenda com nome que começa como mês (NOVA) é lida")
checa(not any(r["mm"] == 50 for r in leituras), "bloco ABRIL sem datas não vira leitura de outro mês")
checa(any("ABRIL" in a and "sem data" in a for a in dados["avisos"]), "aviso do bloco sem datas")
checa(any("coluna sem data" in a for a in dados["avisos"]) and any("TOTAL" in a for a in dados["avisos"]),
      "avisos de valor sem data e de TOTAL que não bate")
checa(len([r for r in leituras if r["fazenda"] == "ISRAEL"]) == 2 and not conflitos,
      "mesma leitura repetida na planilha vira uma só")
col = dados["colheita"]
checa(len(col) == 2 and col[0]["fazenda"] == "ANDRÉ" and col[0]["observacao"] == "Código 38023"
      and col[0]["frente"] == "FRENTE 67" and col[1]["atr"] is None, "colheita: fazenda, código, frente e ATR 0 vazio")
checa([v["finalidade"] for v in dados["voos"]] == ["Pré-seca", "Maturador"]
      and dados["voos"][1]["produtos"] == "1.05 DE TRIPLEX", "voos: finalidade e produtos")
gr = dados["granel"]
checa(len(gr) == 4, "granel: barracão e diesel ficam de fora")
checa(gr[0]["kg"] == 55060 and gr[0]["talhao"] == "Soqueira" and gr[0]["fazenda"] == "SANTAL",
      "granel: toneladas viram kg e '(SOQUEIRA)' vira o talhão")
checa(any("BARRAC" in a for a in dados["avisos"]) and any("ECOCANA" in a for a in dados["avisos"]),
      "avisos: descarga no barracão e quantidade duvidosa")
sug = IL.sugerir_fazendas(dados["fazendas"])
checa(sug["ISRRAEL"] == "ISRAEL", "sugere juntar ISRRAEL com ISRAEL (nome mais usado)")
checa(sug["SANTAL"] == F1, "reconhece a fazenda já cadastrada")
checa(sug["NOVA ESPERANÇA"] is None, "fazenda apagada no 'apagar tudo' volta a ser cadastrada")

r1 = IL.aplicar(dados, sug, usuario="teste")
checa(r1.get("granel") == 4, "importa os dois caminhões iguais do mesmo dia")
checa(r1.get("chuvas") == len(leituras), "importa todas as chuvas")
isr = db.escalar("SELECT id FROM fazendas WHERE nome = 'ISRAEL'")
checa(db.escalar("SELECT fazenda_id FROM fazenda_apelidos WHERE chave = 'ISRRAEL'") == isr,
      "ISRRAEL vira apelido de ISRAEL")
r2 = IL.aplicar(IL.ler(arquivo), IL.sugerir_fazendas(IL.ler(arquivo)["fazendas"]), usuario="teste")
checa(not any(r2.get(k) for k in ("chuvas", "colheita", "voos", "granel")), "reimportar não duplica nada")
ok, _ = db.verificar_auditoria()
checa(ok, "auditoria íntegra")

base.terminar()
