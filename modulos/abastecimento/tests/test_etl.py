from datetime import datetime

import pandas as pd
import pytest

from modulos.abastecimento.etl_web import ProcessorETL, identify_category, km_por_litro


@pytest.mark.parametrize("bruto, esperado", [
    ("2025-06-01 00:00:00", datetime(2025, 6, 1)),   # Excel lido como texto
    ("2025-06-01", datetime(2025, 6, 1)),
    ("01/06/2025", datetime(2025, 6, 1)),
    ("01-06-2025", datetime(2025, 6, 1)),
    ("45809", datetime(2025, 6, 1)),                 # número de série do Excel
    (pd.Timestamp("2025-06-01"), datetime(2025, 6, 1)),
])
def test_parse_date_nao_troca_dia_e_mes(bruto, esperado):
    assert ProcessorETL.parse_date(bruto) == esperado


@pytest.mark.parametrize("bruto", [None, "", "   ", float("nan"), "abc"])
def test_parse_date_invalida(bruto):
    assert ProcessorETL.parse_date(bruto) is None


@pytest.mark.parametrize("bruto, esperado", [
    ("R$ 1.234,56", 1234.56), ("1,234.56", 1234.56), ("350,5", 350.5),
    ("1234.5", 1234.5), ("", 0.0), ("-", 0.0), (None, 0.0), ("xyz", 0.0),
])
def test_clean_numeric(bruto, esperado):
    assert ProcessorETL.clean_numeric(bruto) == pytest.approx(esperado)


def test_categoria():
    assert identify_category("DIESEL S10") == "ABASTECIMENTO"
    assert identify_category("filtro de óleo") == "MANUTENÇÃO"
    assert identify_category("ARLA 32") == "MANUTENÇÃO"


def test_detecta_colunas():
    m = ProcessorETL.detect_columns(["Data", "Placa", "Valor Total", "Litros", "KM"])
    assert m["DATA"] == "Data" and m["PLACA"] == "Placa"
    assert m["VALOR"] == "Valor Total" and m["QUANTIDADE"] == "Litros"


def _abast(*linhas):
    return pd.DataFrame([dict(categoria="ABASTECIMENTO", horimetro=h, quantidade=q)
                         for h, q in linhas])


def test_km_por_litro_ignora_o_primeiro_abastecimento():
    # 1000 → 1500 km com 50 L gastos depois da primeira leitura
    assert km_por_litro(_abast((1000, 80), (1200, 20), (1500, 30))) == pytest.approx(10)


def test_km_por_litro_ignora_horimetro_zerado():
    # Antes contava 0 → 1500 km e dava 30 km/L
    df = _abast((0, 40), (1000, 80), (1200, 20), (1500, 30))
    assert km_por_litro(df) == pytest.approx(10)


def test_km_por_litro_sem_dados_suficientes():
    assert km_por_litro(_abast((1000, 50))) == 0
    assert km_por_litro(_abast((0, 50), (0, 40))) == 0


def test_importacao_conta_inseridos_e_duplicados(tmp_path):
    arq = tmp_path / "frota.xlsx"
    pd.DataFrame({
        "Data": ["01/06/2025", "02/06/2025", "02/06/2025", ""],
        "Placa": ["ABC1234", "ABC1234", "ABC1234", "ABC1234"],
        "Produto": ["DIESEL S10", "FILTRO", "FILTRO", "DIESEL"],
        "Valor": ["500,00", "120,00", "120,00", "10"],
        "Litros": ["80", "0", "0", "1"],
    }).to_excel(arq, index=False)

    vistos = []

    class Banco:
        @staticmethod
        def inserir_registro(data, produto, resp, placa, frota, vl, qtd, hor,
                             categoria, origem, hv, historico=True):
            if hv in vistos:
                return False
            vistos.append(hv)
            assert data == "2025-06-01" or data == "2025-06-02"
            return True

    stats = ProcessorETL.process_uploaded_file(str(arq), "frota.xlsx", Banco)
    assert stats["inseridos"] == 2      # linha sem data é ignorada
    assert stats["duplicados"] == 1
