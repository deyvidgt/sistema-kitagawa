import io
from datetime import date, timedelta

import pandas as pd
import pytest

from modulos.abastecimento import avisos
from modulos.abastecimento import backup
from modulos.abastecimento.export_utils import (datas_de_verdade, df_to_excel_multi, df_to_pdf, fmt_brl,
                          numero_br, numero_compacto)
from modulos.abastecimento.paginas.pg_novo_registro import _parse_data


def test_numeros_no_padrao_brasileiro():
    assert numero_br(1234.5) == "1.234,50"
    assert fmt_brl(1234567.891) == "R$ 1.234.567,89"
    assert fmt_brl(6.199, 3) == "R$ 6,199"
    assert numero_compacto(59000) == "59.000"
    assert numero_compacto(1234.5) == "1.234,5"


@pytest.mark.parametrize("texto, iso", [
    ("25/05/2025", "2025-05-25"), ("25-05-2025", "2025-05-25"),
    ("25052025", "2025-05-25"), ("2025-05-25", "2025-05-25"), ("25/05/25", "2025-05-25"),
])
def test_data_do_lancamento_manual(texto, iso):
    assert _parse_data(texto)[0] == iso


@pytest.mark.parametrize("texto", [
    "31/02/2025", "3/10/202", "abc", "01/02/0025",
    (date.today() + timedelta(days=40)).strftime("%d/%m/%Y"),   # no futuro
])
def test_data_do_lancamento_manual_invalida(texto):
    iso, _, erro = _parse_data(texto)
    assert iso is None and erro


def test_aviso_de_horimetro():
    ant = {"horimetro": 1500, "data": "2025-01-10", "produto": "DIESEL", "responsavel": "JOAO"}
    assert "menor que o anterior" in avisos.aviso_horimetro(ant, 1400)
    assert avisos.aviso_horimetro(ant, 1600) is None
    assert avisos.aviso_horimetro(ant, 0) is None       # não informado
    assert avisos.aviso_horimetro(None, 10) is None
    assert "10/01/2025" in avisos.referencia_horimetro(ant)


def test_backup_ida_e_volta():
    tabelas = {"registros": [{"id": 1, "valor": 10.5, "data": "2025-01-01"}],
               "usuarios": [{"usuario": "admin", "senha_hash": "$2b$x"}]}
    manifesto, lidas = backup.ler_zip(backup.gerar_zip(tabelas))
    assert lidas == tabelas and manifesto["tabelas"] == {"registros": 1, "usuarios": 1}
    with pytest.raises(ValueError):
        backup.ler_zip(b"nao e zip")


def test_excel_do_backup_nao_tem_senhas():
    xls = backup.gerar_excel({"usuarios": [{"usuario": "admin", "senha_hash": "$2b$x"}]})
    assert "senha_hash" not in pd.read_excel(io.BytesIO(xls), sheet_name="usuarios").columns


def test_datas_de_verdade_no_excel():
    df = datas_de_verdade(pd.DataFrame({"Data": ["06/10/2025", "01/02/2024"], "Placa": ["A", "B"]}))
    assert pd.api.types.is_datetime64_any_dtype(df["Data"])
    assert df["Data"].iloc[0] == pd.Timestamp("2025-10-06")
    assert df["Placa"].dtype != "datetime64[ns]"


def test_pdf_e_excel_sao_gerados():
    df = pd.DataFrame({"Data": ["01/01/2025"] * 3, "Valor R$": [1.0, 2.0, 3.5],
                       "Litros": [1.0, 2.0, 3.0]})
    assert df_to_pdf(df, "TESTE").startswith(b"%PDF")
    assert df_to_excel_multi({"Aba": df})[:2] == b"PK"


def test_total_do_pdf_soma_todas_as_linhas(monkeypatch):
    """Com mais de 500 linhas o PDF mostra só 500, mas o TOTAL era só delas."""
    from modulos.abastecimento import export_utils
    celulas = []
    original = export_utils._fmt_celula
    monkeypatch.setattr(export_utils, "_fmt_celula",
                        lambda c, v: celulas.append((c, v)) or original(c, v))
    df = pd.DataFrame({"Placa": ["A"] * 600, "Valor R$": [10.0] * 600})
    export_utils.df_to_pdf(df, "TESTE")
    assert ("Valor R$", 6000.0) in celulas
