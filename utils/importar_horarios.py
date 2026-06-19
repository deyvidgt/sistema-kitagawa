# -*- coding: utf-8 -*-
import pandas as pd
import logging
logger = logging.getLogger(__name__)
from datetime import datetime, time
from typing import Optional, Dict
from utils.db import get_connection, inserir_registro
from utils.calculos import calcular_detalhes_kitagawa

# =====================================================
# NORMALIZAÇÃO DE COLUNAS
# =====================================================

COLUNAS_MAPA = {
    "data": "Data",
    "dia": "Data",
    "entrada": "Entrada",
    "saida": "Saída",
    "saída": "Saída",
    "almoco saida": "Saída Intervalo",
    "almoço saída": "Saída Intervalo",
    "saida intervalo": "Saída Intervalo",
    "almoco retorno": "Retorno Intervalo",
    "almoço retorno": "Retorno Intervalo",
    "retorno intervalo": "Retorno Intervalo",
}


def normalizar_nome_coluna(nome: str) -> str:
    return COLUNAS_MAPA.get(nome.lower().strip(), nome.strip())


def detectar_colunas_excel(df: pd.DataFrame) -> Dict[str, str]:
    df.columns = [normalizar_nome_coluna(str(c)) for c in df.columns]

    colunas = {}
    for col in ["Data", "Entrada", "Saída", "Saída Intervalo", "Retorno Intervalo"]:
        if col in df.columns:
            colunas[col] = col

    return colunas


# =====================================================
# CONVERSÕES
# =====================================================


def converter_para_time(valor) -> Optional[time]:
    if pd.isna(valor):
        return None

    if isinstance(valor, time):
        return valor

    if isinstance(valor, datetime):
        return valor.time()

    if isinstance(valor, (int, float)):
        # ✅ FIX BUG #11: Excel representa horários como fração do dia (0.0=00:00, 0.5=12:00).
        # Valor 1.0 (ou > 0.9999) significa meia-noite do dia seguinte → 86400 segundos.
        # time(24, 0) levanta ValueError: "hour must be in 0..23".
        # Solução: valores >= 1.0 são tratados como meia-noite (time(0, 0)).
        # Valores negativos (erro de digitação ou fuso) também retornam None.
        if valor < 0:
            return None
        if valor >= 1.0:
            return time(0, 0)  # meia-noite do dia seguinte → 00:00
        segundos = int(valor * 86400)
        # Clamp extra para garantir que hora ≤ 23 e minuto ≤ 59
        hora   = min(segundos // 3600, 23)
        minuto = min((segundos % 3600) // 60, 59)
        return time(hora, minuto)

    if isinstance(valor, str):
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(valor.strip(), fmt).time()
            except ValueError:
                continue

    return None


def converter_para_date(valor):
    if pd.isna(valor):
        return None

    if isinstance(valor, datetime):
        return valor.date()

    try:
        return pd.to_datetime(valor, dayfirst=True).date()
    except Exception:
        return None


# =====================================================
# VALIDAÇÃO
# =====================================================


def validar_linha(data, entrada, saida, linha):
    if not data:
        return False, f"Linha {linha}: Data ausente"
    if not entrada:
        return False, f"Linha {linha}: Entrada ausente"
    if not saida:
        return False, f"Linha {linha}: Saída ausente"
    # ✅ FIX: saída anterior à entrada não era detectada — qualquer horário
    # invertido (ex: entrada=17:00, saída=08:00) era aceito silenciosamente,
    # gerando horas negativas no cálculo de jornada.
    # Exceção: turnos noturnos (saída < entrada) são tratados como virada de dia
    # — apenas quando a diferença for > 12h (ex: 22:00→06:00 = 8h, válido).
    from datetime import datetime as _dt
    if saida < entrada:
        delta_min = (_dt.combine(_dt.today(), entrada) -
                     _dt.combine(_dt.today(), saida)).seconds // 60
        if delta_min < 12 * 60:   # diferença < 12h → não é turno noturno → erro
            return False, f"Linha {linha}: Saída ({saida}) anterior à entrada ({entrada})"
    return True, ""  # string vazia = sem erro


# =====================================================
# FUNÇÃO PRINCIPAL (PÚBLICA)
# =====================================================


def importar_folha_ponto_excel(
    buffer_excel, nome_funcionario: str, banco_dados=None
) -> dict:
    """
    Importa folha de ponto a partir de Excel usando lógica Kitagawa.
    Compatível com chamadas antigas (3 parâmetros).

    Args:
        buffer_excel:    objeto de arquivo ou buffer BytesIO do .xlsx
        nome_funcionario: nome exato do funcionário no banco
        banco_dados:     ignorado — mantido apenas para compatibilidade retroativa.
                         A conexão é sempre obtida via get_connection().

    Returns:
        dict com chaves 'sucesso' (int), 'erros' (list[str]), 'total' (int)
    """
    # ✅ FIX BUG 33: banco_dados era aceito mas silenciosamente ignorado,
    # induzindo chamadores a acreditar que podiam passar a conexão.
    # Documentado explicitamente; get_connection() é sempre usado.
    if banco_dados is not None:
        logger.debug("importar_folha_ponto_excel: parâmetro banco_dados ignorado (deprecated)")

    resultado = {"sucesso": 0, "erros": [], "total": 0}

    try:
        df = pd.read_excel(buffer_excel)
        resultado["total"] = len(df)

        if df.empty:
            resultado["erros"].append("Planilha vazia")
            return resultado

        colunas = detectar_colunas_excel(df)

        for obrigatoria in ("Data", "Entrada", "Saída"):
            if obrigatoria not in colunas:
                return {
                    **resultado,
                    "erros": [f"Coluna obrigatória ausente: {obrigatoria}"],
                }

        with get_connection() as conn:
            info = pd.read_sql(
                """
                SELECT tipo_escala, data_inicio_escala, data_admissao
                FROM funcionarios WHERE nome = ?
                """,
                conn,
                params=[nome_funcionario],
            )

            if info.empty:
                resultado["erros"].append(
                    f"Funcionário '{nome_funcionario}' não encontrado"
                )
                return resultado

            info = info.iloc[0]

            for idx, row in df.iterrows():
                linha = idx + 1
                try:
                    data = converter_para_date(row[colunas["Data"]])
                    entrada = converter_para_time(row[colunas["Entrada"]])
                    saida = converter_para_time(row[colunas["Saída"]])

                    saida_intervalo = (
                        converter_para_time(row[colunas["Saída Intervalo"]])
                        if "Saída Intervalo" in colunas
                        else None
                    )

                    retorno_intervalo = (
                        converter_para_time(row[colunas["Retorno Intervalo"]])
                        if "Retorno Intervalo" in colunas
                        else None
                    )

                    valido, erro = validar_linha(data, entrada, saida, linha)
                    if not valido:
                        resultado["erros"].append(erro)
                        continue

                    res = calcular_detalhes_kitagawa(
                        data=data,
                        h_ent=entrada,
                        h_sai=saida,
                        h_alm_sai=saida_intervalo,
                        h_alm_ret=retorno_intervalo,
                        tipo_escala=info["tipo_escala"],
                        # ✅ FIX BUG 31: NaN é truthy em Python — 'nan or x' retorna nan,
                        # não x. pd.isna() é a forma correta de detectar NaN do pandas.
                        data_inicio_escala=(
                            info["data_inicio_escala"]
                            if not pd.isna(info["data_inicio_escala"])
                            else (
                                info["data_admissao"]
                                if not pd.isna(info["data_admissao"])
                                else None
                            )
                        ),
                    )

                    dados = {
                        "nome": nome_funcionario,
                        "data": data.strftime("%Y-%m-%d"),
                        "entrada": entrada.strftime("%H:%M"),
                        "saida": saida.strftime("%H:%M"),
                        "total_horas": res["total_liquido"],
                        "normal": res["h_normal"],
                        "extra_50": res["h_extra_50"],
                        "extra_100": res["h_extra_100"],
                        "adicional_noturno": res["adicional_noturno"],
                    }

                    if inserir_registro(conn, dados):
                        resultado["sucesso"] += 1
                        logger.info(
                            "%s | %s importado com sucesso", nome_funcionario, data
                        )
                    else:
                        resultado["erros"].append(
                            f"Linha {linha}: Falha ao inserir no banco"
                        )

                except Exception as e:
                    msg = f"Linha {linha}: {e}"
                    resultado["erros"].append(msg)
                    logger.error(msg)

        return resultado

    except Exception as e:
        logger.exception("Erro geral na importação de %s: %s", nome_funcionario, e)
        resultado["erros"].append(str(e))
        return resultado


# =====================================================
# COMPATIBILIDADE
# =====================================================


def importar_folha_ponto_excel_simples(buffer_excel, nome_funcionario):
    return importar_folha_ponto_excel(buffer_excel, nome_funcionario)["sucesso"]
