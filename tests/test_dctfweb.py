"""Testes da apuração DCTFWeb (composição previdenciária)."""

import pandas as pd

from utils import dctfweb


def _df_base():
    return pd.DataFrame({
        "nome": ["ANA", "BRUNO"],
        "salario_base": [2000.0, 3000.0],
        "inss_patronal": [400.0, 600.0],   # 20%
        "rat": [60.0, 90.0],               # 3%
    })


def test_terceiros_aritmetica():
    df, tot = dctfweb.compor_apuracao(_df_base(), 0.058)
    # 2000*0.058=116 ; 3000*0.058=174 ; soma=290
    assert list(df["terceiros"]) == [116.0, 174.0]
    assert tot["terceiros"] == 290.0


def test_totais_composicao():
    df, tot = dctfweb.compor_apuracao(_df_base(), 0.058)
    assert tot["base"] == 5000.0
    assert tot["cpp_patronal"] == 1000.0
    assert tot["rat"] == 150.0
    assert tot["total_previdenciario"] == round(
        tot["inss_segurados"] + 1000.0 + 150.0 + 290.0, 2)


def test_inss_segurado_calculado():
    df, tot = dctfweb.compor_apuracao(_df_base(), 0.058)
    assert "inss_segurado" in df.columns
    assert (df["inss_segurado"] > 0).all()      # salários positivos → INSS > 0
    assert tot["inss_segurados"] == round(float(df["inss_segurado"].sum()), 2)


def test_df_vazio_retorna_zeros():
    df, tot = dctfweb.compor_apuracao(pd.DataFrame(), 0.058)
    assert tot["total_previdenciario"] == 0.0
    assert tot["base"] == 0.0
