# -*- coding: utf-8 -*-
"""
gerar_excel_teste.py — Harness de geração de planilhas Excel
============================================================
Gera todos os principais .xlsx do sistema com dados fake e salva em
``_excel_teste/`` para conferência de abas/colunas/formatação.

Uso:
    python tests/gerar_excel_teste.py

O que faz:
  • roda cada gerador de Excel com dados representativos (normais + vazios);
  • salva cada arquivo em _excel_teste/;
  • reporta OK/FALHA, tamanho em KB e nº de abas de cada um;
  • um crash em um gerador não interrompe os demais.

Depois é só abrir a pasta _excel_teste/ e conferir os arquivos.
"""
from __future__ import annotations

import io
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import patch

try:  # console do Windows costuma ser cp1252 — força UTF-8 para emojis/acentos
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent  # este script fica em tests/
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else (RAIZ / "_excel_teste")
SAIDA.mkdir(parents=True, exist_ok=True)

_ok = 0
_falhas: list[str] = []


def _num_abas(dados: bytes) -> str:
    try:
        from openpyxl import load_workbook
        return str(len(load_workbook(io.BytesIO(dados)).sheetnames))
    except Exception:
        return "?"


def run(nome_arquivo: str, func) -> None:
    """Executa um gerador, salva o .xlsx e reporta o resultado."""
    global _ok
    try:
        dados = func()
        assert isinstance(dados, bytes) and dados[:2] == b"PK", "não é um .xlsx válido (PK)"
        destino = SAIDA / f"{nome_arquivo}.xlsx"
        destino.write_bytes(dados)
        kb = len(dados) / 1024
        print(f"  ✅ {nome_arquivo:<40} {kb:6.1f} KB  · {_num_abas(dados)} aba(s)")
        _ok += 1
    except Exception as e:
        print(f"  ❌ {nome_arquivo:<40} FALHA: {e}")
        _falhas.append(nome_arquivo)


# ─────────────────────────────────────────────────────────────────────────────
# DADOS FAKE
# ─────────────────────────────────────────────────────────────────────────────

_DF_SIMPLES = pd.DataFrame({
    "Nome": ["ANA SOUZA", "JOÃO LIMA", "MARIA DAS DORES DA CONCEIÇÃO"],
    "Valor": [1234.56, 78.90, 0.0],
    "Data": ["01/03/2026", "02/03/2026", "03/03/2026"],
})


@contextmanager
def _conn_mem(seed_sql: str = "", seed_rows: list | None = None):
    """Banco em memória com tabela funcionarios completa + seeds opcionais."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, matricula TEXT, funcao TEXT, turno TEXT, equipe TEXT,
            tipo_escala TEXT, cpf TEXT, pis TEXT, telefone TEXT,
            data_admissao TEXT, data_demissao TEXT, salario_base REAL,
            contratado_proprietario TEXT, tipo_contrato TEXT,
            municipio_ibge TEXT, grau_instrucao TEXT, status TEXT
        );
    """)
    if seed_rows:
        for cols, vals in seed_rows:
            ph = ",".join("?" * len(vals))
            conn.execute(f"INSERT INTO funcionarios ({cols}) VALUES ({ph})", vals)
    conn.commit()
    try:
        yield conn
    finally:
        conn.close()


def _ctx_de(conn):
    @contextmanager
    def _c():
        yield conn
    return _c


# ─────────────────────────────────────────────────────────────────────────────
# GERADORES
# ─────────────────────────────────────────────────────────────────────────────

def _g_atestados():
    from utils.atestados import _df_to_excel
    return _df_to_excel(_DF_SIMPLES)


def _g_epi():
    from utils.epi_db import _df_to_excel
    return _df_to_excel(_DF_SIMPLES, sheet="EPI")


def _g_ocorrencias():
    from utils.ocorrencias_db import _df_to_excel
    return _df_to_excel(_DF_SIMPLES)


def _g_uniformes():
    from utils.uniformes import _df_to_excel
    return _df_to_excel(_DF_SIMPLES, sheet="Uniformes")


def _g_cursos_nr():
    from utils.cursos_nr import _exportar_excel
    return _exportar_excel(_DF_SIMPLES)


def _g_export_generico():
    from utils.export_utils import exportar_excel
    return exportar_excel(_DF_SIMPLES, colunas_moeda=["Valor"])


def _g_custo_equipe():
    from utils.custo_equipe import _exportar_excel
    # Colunas cruas (minúsculas) que o gerador espera renomear internamente
    df_resumo = pd.DataFrame({
        "equipe": ["A", "B"], "headcount": [10, 8],
        "salario_base_total": [30000.0, 24000.0], "salario_medio": [3000.0, 3000.0],
        "h_normal": [1600.0, 1280.0], "h_extra_50": [40.0, 20.0],
        "h_extra_100": [0.0, 0.0], "custo_extras": [900.0, 450.0],
        "custo_total": [33000.0, 26000.0], "custo_por_colaborador": [3300.0, 3250.0],
        "pct_extras_folha": [3.0, 1.7], "dias_atestado": [2, 1],
        "dias_falta": [1, 0], "total_ausencias": [3, 1], "taxa_absenteismo": [1.5, 0.5],
    })
    df_evol = pd.DataFrame({
        "equipe": ["A", "B"], "mes_label": ["01/2026", "01/2026"],
        "custo_extras": [900.0, 450.0], "dias_ausencia": [3, 1], "headcount": [10, 8],
    })
    return _exportar_excel(df_resumo, df_evol)


def _g_absenteismo():
    from utils.relatorio_absenteismo import _exportar_excel_periodo
    df = pd.DataFrame({
        "Funcionário": ["ANA", "BRUNO"], "Equipe": ["A", "B"],
        "Faltas s/ Justif.": [2, 0], "Atestados (dias)": [1, 3],
        "Taxa Absenteísmo %": [4.5, 1.2],
    })
    return _exportar_excel_periodo(df, date(2026, 3, 1), date(2026, 3, 31))


def _g_turnover():
    from utils.relatorio_turnover import exportar_excel
    df_headcount = pd.DataFrame({
        "mes_label": ["Jan", "Fev"], "ativos_inicio": [50, 51],
        "admitidos": [3, 2], "desligados": [2, 1], "taxa_turnover": [4.0, 2.0]})
    df_motivos = pd.DataFrame({"motivo": ["Pedido", "Justa causa"],
                               "total": [2, 1], "percentual": [66.7, 33.3]})
    df_equipe = pd.DataFrame({"equipe": ["A", "B"], "desligamentos": [2, 1],
                              "tempo_medio_meses": [14.5, 8.0],
                              "custo_estimado": [12000.0, 6000.0]})
    df_demitidos = pd.DataFrame({
        "nome": ["CARLOS", "DÉBORA"], "equipe": ["A", "B"],
        "funcao": ["OPERADOR", "AUX"],
        "data_admissao": [pd.Timestamp("2024-01-10"), pd.Timestamp("2025-06-01")],
        "data_demissao": [pd.Timestamp("2026-03-15"), pd.Timestamp("2026-03-20")],
        "meses_empresa": [26.0, 9.5], "motivo_saida": ["Pedido", "Justa causa"],
        "salario_base": [2200.0, 1800.0]})
    return exportar_excel(df_demitidos, df_headcount, df_motivos, df_equipe,
                          kpis={}, ano=2026)


def _g_decimo():
    from utils.decimo_excel import gerar_excel_dre_provisoes
    resumos = [{
        "nome": "ANA SOUZA", "funcao": "OPERADOR", "equipe": "A",
        "salario_base": 3000.0, "custo_total_mensal": 4200.0,
        "percentual_encargos": 40.0, "total_encargos": 1200.0,
        "provisao_13": 250.0, "provisao_13_terco": 83.3,
        "provisao_ferias": 250.0, "provisao_ferias_terco": 83.3,
        "provisao_fgts": 240.0, "provisao_inss_patronal": 600.0,
        "provisao_multa_fgts": 96.0, "provisao_rat_terceiros": 174.0,
    }]
    return gerar_excel_dre_provisoes(resumos, mes=3, ano=2026)


def _g_pcmso():
    from utils.pcmso import _exportar_periodicidade_excel
    funcoes = [{
        "funcao": "OPERADOR", "setor": "Produção", "cbo": "7842-05",
        "exames": ["Audiometria", "Espirometria"], "frequencia_meses": 12,
        "total_masc": 5, "total_fem": 2, "tipos_exame": ["AD", "PR"],
        "aposentadoria_especial": False,
    }]
    return _exportar_periodicidade_excel(funcoes)


def _g_rais():
    from utils.rais import gerar_rais_excel
    df = pd.DataFrame([{
        "nome": "ANA SOUZA", "cpf": "12345678909", "pis_pasep": "12345678901",
        "cbo": "784205", "data_admissao": "2024-01-10", "data_demissao": "",
        "salario_base": 3000.0, "pcd": 0, "status": "ativo"}])
    return gerar_rais_excel(df, cnpj_empresa="12345678000199", ano_base=2026,
                            municipio_ibge="3550308", grau_instrucao_padrao="7",
                            raca_padrao="1", tipo_vinculo_padrao="10")


def _g_func_ativos():
    seed = [("nome,matricula,funcao,turno,equipe,tipo_escala,cpf,telefone,"
             "data_admissao,salario_base,contratado_proprietario,tipo_contrato,status",
             ("ANA SOUZA", "001", "OPERADOR", "T.A", "A", "5x2", "", "11999998888",
              "2024-01-10", 3000.0, "Não", "CLT", "ativo"))]
    with _conn_mem(seed_rows=seed) as conn:
        import utils.funcionarios_exportacao as fe
        with patch.object(fe, "get_connection", _ctx_de(conn)):
            return fe._gerar_excel_ativos()


def _g_func_demitidos():
    seed = [("nome,matricula,funcao,turno,equipe,tipo_escala,cpf,telefone,"
             "data_admissao,data_demissao,salario_base,contratado_proprietario,status",
             ("BRUNO COSTA", "002", "AUX", "T.B", "B", "5x2", "", "11888887777",
              "2023-05-01", "2026-03-20", 2100.0, "Não", "demitido"))]
    with _conn_mem(seed_rows=seed) as conn:
        import utils.funcionarios_exportacao as fe
        with patch.object(fe, "get_connection", _ctx_de(conn)):
            return fe._gerar_excel_demitidos()


def _g_caged():
    seed = [("nome,cpf,pis,data_admissao,salario_base,funcao,municipio_ibge,tipo_contrato,status",
             ("ANA SOUZA", "12345678909", "12345678901", "2026-03-05", 3000.0,
              "OPERADOR", "3550308", "CLT", "ativo"))]
    with _conn_mem(seed_rows=seed) as conn:
        import utils.db as _db
        with patch.object(_db, "get_connection", _ctx_de(conn)):
            from utils.caged import gerar_excel_conferencia
            return gerar_excel_conferencia(mes=3, ano=2026)


# ─────────────────────────────────────────────────────────────────────────────
# EXECUÇÃO
# ─────────────────────────────────────────────────────────────────────────────

_GERADORES = [
    ("atestados",                _g_atestados),
    ("epi_ficha",                _g_epi),
    ("ocorrencias",              _g_ocorrencias),
    ("uniformes",                _g_uniformes),
    ("cursos_nr",                _g_cursos_nr),
    ("export_generico",          _g_export_generico),
    ("custo_por_equipe",         _g_custo_equipe),
    ("absenteismo_periodo",      _g_absenteismo),
    ("turnover",                 _g_turnover),
    ("decimo_dre_provisoes",     _g_decimo),
    ("pcmso_periodicidade",      _g_pcmso),
    ("rais",                     _g_rais),
    ("funcionarios_ativos",      _g_func_ativos),
    ("funcionarios_demitidos",   _g_func_demitidos),
    ("caged_conferencia",        _g_caged),
]


def main() -> int:
    print(f"\nGerando planilhas de teste em: {SAIDA}\n")
    for nome, fn in _GERADORES:
        run(nome, fn)
    print(f"\nConcluído: {_ok} OK · {len(_falhas)} falha(s)")
    if _falhas:
        print("  Falharam:", ", ".join(_falhas))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
