"""Banco: movimentações (kardex), peças e almoxarifados.

Toda alteração de saldo passa por `registrar_movimentacao`, que grava o histórico
(kardex) com saldo anterior/novo, custo e responsável.
"""
import re
import uuid
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from .banco_conexao import (
    AJUSTE,
    ALMOX_TODOS,
    CATEGORIAS_PADRAO,
    CHAVE_SESSAO_ALMOX,
    ENTRADA,
    ESTORNO,
    EstoqueConcorrente,
    EstoqueInsuficiente,
    PecaNaoEncontrada,
    SAIDA,
    SAIDA_OS,
    TENTATIVAS_CONCORRENCIA,
    TRANSFERENCIA,
    agora_iso,
    executar_sql_escrita,
    get_db_connection,
    ler_df,
)
from .banco_usuarios import usuario_logado_login
from .estoque_logica import fator_embalagem, numero_qtd, qtd_permitida, unidade_fracionada
from .utils import agora_brasilia


# ---------------------------------------------------------------------------
# Movimentações de estoque (kardex)
# ---------------------------------------------------------------------------


def _fmt(valor):
    from .estoque_logica import fmt_qtd

    return fmt_qtd(valor)


def _validar_quantidades_unidade(dados, unidade):
    """Peças contadas não podem ter saldo/mínimo/máximo com vírgula; nada disso (nem o custo) pode ser negativo."""
    nomes = {"Quantidade_Atual": "saldo", "Quantidade_Minima": "estoque mínimo", "Estoque_Maximo": "estoque máximo"}
    for coluna, nome in {**nomes, "Custo_Unitario": "custo"}.items():
        if coluna in dados and numero_qtd(dados.get(coluna) or 0) < 0:
            raise ValueError(f"O {nome} não pode ser negativo.")
    if unidade_fracionada(unidade):
        return
    for coluna, nome in nomes.items():
        if coluna in dados and not qtd_permitida(dados.get(coluna) or 0, unidade):
            raise ValueError(
                f"O {nome} ({_fmt(dados.get(coluna))}) tem vírgula, mas a unidade '{unidade}' só aceita inteiros. "
                "Use L, kg ou m, ou corrija o valor."
            )

def registrar_movimentacao(
    conn,
    codigo,
    tipo,
    quantidade,
    *,
    modo="delta",
    custo_unitario=None,
    documento="",
    fornecedor="",
    maquina="",
    responsavel="",
    id_os="",
    motivo="",
    observacao="",
    limitar_em_zero=False,
    ref_estorno="",
    usuario=None,
    almoxarifado=None,
    data_hora=None,
    destino="",
    lote="",
):
    """Altera o saldo de uma peça e grava a movimentação. Não faz commit.

    modo="delta": `quantidade` é somada ao saldo (negativa para saídas).
    modo="saldo": `quantidade` é o novo saldo (ajuste de inventário).
    Com almoxarifados cadastrados, o lançamento acontece em um deles (`almoxarifado`, ou o escolhido na
    tela, ou o que tem a peça) e o saldo/ajuste vale para aquele local; o total da peça acompanha.
    `data_hora` permite gravar lançamentos antigos (importação de histórico).
    Retorna um dict com o lançamento gravado.
    """
    codigo_busca = str(codigo or "").strip().upper()
    quantidade = numero_qtd(quantidade)
    locais = _nomes_almoxarifados(conn)

    # Gravação "só se ninguém mexeu": o UPDATE só acontece se o saldo e o custo ainda forem os
    # que foram lidos. Se outra pessoa lançou nesse meio-tempo, relê e calcula de novo.
    for _tentativa in range(TENTATIVAS_CONCORRENCIA):
        linhas = conn.execute(
            "SELECT Codigo, Nome, COALESCE(Quantidade_Atual, 0), COALESCE(Custo_Unitario, 0), "
            "COALESCE(NULLIF(Unidade, ''), 'un') FROM estoque_pecas WHERE upper(Codigo) = ?",
            (codigo_busca,),
        ).fetchall()  # fetchall encerra a leitura (não deixa transação de leitura aberta no SQLite)
        if not linhas:
            raise PecaNaoEncontrada(f"Peça '{codigo}' não está cadastrada no estoque.")
        codigo_real, nome, anterior_bruto, custo_bruto, unidade = linhas[0]
        anterior, custo_atual = numero_qtd(anterior_bruto), float(custo_bruto or 0)
        if not qtd_permitida(quantidade, unidade):
            raise ValueError(
                f"'{nome}' é contada em '{unidade}' e só aceita número inteiro. "
                "Quantidade com vírgula só vale para L, kg ou m (mude a unidade da peça se for o caso)."
            )

        local = local_bruto = None
        base = anterior
        if locais:
            local = _resolver_almoxarifado(conn, codigo_real, almoxarifado, locais,
                                           saida=(modo != "saldo" and quantidade < 0))
            conn.execute(
                "INSERT OR IGNORE INTO saldos_almoxarifado (Codigo, Almoxarifado, Quantidade, Minimo) VALUES (?, ?, 0, 0)",
                (codigo_real, local),
            )
            local_bruto = conn.execute(
                "SELECT COALESCE(Quantidade, 0) FROM saldos_almoxarifado WHERE Codigo = ? AND Almoxarifado = ?",
                (codigo_real, local),
            ).fetchall()[0][0]
            base = numero_qtd(local_bruto)
        onde = f" em {local}" if local else ""

        if modo == "saldo":
            if quantidade < 0:
                raise ValueError("O saldo contado não pode ser negativo.")
            delta = numero_qtd(quantidade - base)
        else:
            delta = quantidade
            if numero_qtd(base + delta) < 0:
                if limitar_em_zero:
                    delta = -base
                else:
                    raise EstoqueInsuficiente(
                        f"Saldo insuficiente de '{nome}'{onde}: há {_fmt(base)} {unidade} e foram pedidos "
                        f"{_fmt(abs(quantidade))} {unidade}."
                    )
        novo = max(numero_qtd(anterior + delta), 0)
        novo_local = numero_qtd(base + delta)

        custo_mov = custo_atual
        novo_custo_medio = custo_atual
        if tipo == ENTRADA and delta > 0 and custo_unitario is not None and float(custo_unitario) > 0:
            custo_mov = float(custo_unitario)
            base = max(anterior, 0)
            novo_custo_medio = round((base * custo_atual + delta * custo_mov) / (base + delta), 6)

        momento = data_hora or agora_iso()
        if local:
            cursor = conn.execute(
                "UPDATE saldos_almoxarifado SET Quantidade = ? "
                "WHERE Codigo = ? AND Almoxarifado = ? AND COALESCE(Quantidade, 0) = ?",
                (novo_local, codigo_real, local, local_bruto),
            )
            if cursor.rowcount != 1:
                continue
        cursor = conn.execute(
            "UPDATE estoque_pecas SET Quantidade_Atual = ?, Custo_Unitario = ?, Atualizado_Em = ? "
            "WHERE Codigo = ? AND COALESCE(Quantidade_Atual, 0) = ? AND COALESCE(Custo_Unitario, 0) = ?",
            (novo, novo_custo_medio, agora_iso(), codigo_real, anterior_bruto, custo_bruto),
        )
        if cursor.rowcount == 1:
            break
        if local:  # o total mudou no meio do caminho: desfaz o saldo do local e tenta de novo
            conn.execute(
                "UPDATE saldos_almoxarifado SET Quantidade = ? WHERE Codigo = ? AND Almoxarifado = ?",
                (local_bruto, codigo_real, local),
            )
    else:
        raise EstoqueConcorrente(
            f"O saldo de '{codigo_busca}' foi alterado por outra pessoa ao mesmo tempo. Tente de novo."
        )

    registro = {
        "ID": uuid.uuid4().hex,
        "Data_Hora": momento,
        "Codigo": codigo_real,
        "Nome_Peca": nome,
        "Tipo": tipo,
        "Quantidade": delta,
        "Saldo_Anterior": anterior,
        "Saldo_Novo": novo,
        "Custo_Unitario": custo_mov,
        "Valor_Total": round(abs(delta) * custo_mov, 2),
        "Documento": str(documento or "").strip(),
        "Fornecedor": str(fornecedor or "").strip(),
        "Maquina": str(maquina or "").strip(),
        "Responsavel": str(responsavel or "").strip(),
        "ID_OS": str(id_os or "").strip(),
        "Motivo": str(motivo or "").strip(),
        "Observacao": str(observacao or "").strip(),
        "Estornado": 0,
        "Ref_Estorno": str(ref_estorno or ""),
        "Usuario": usuario if usuario is not None else usuario_logado_login(),
        "Almoxarifado": local or "",
        "Saldo_Local": novo_local if local else None,
        "Destino": str(destino or "").strip(),
        "Lote": str(lote or "").strip(),
    }
    colunas = ", ".join(registro.keys())
    marcadores = ", ".join("?" for _ in registro)
    conn.execute(f"INSERT INTO movimentacoes_estoque ({colunas}) VALUES ({marcadores})", tuple(registro.values()))
    return registro


def movimentar_estoque(codigo, tipo, quantidade, **kwargs):
    """Versão que abre a conexão, grava e faz commit (ou desfaz em caso de erro)."""
    conn = get_db_connection()
    try:
        registro = registrar_movimentacao(conn, codigo, tipo, quantidade, **kwargs)
        conn.commit()
        return registro
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def movimentar_lote(lancamentos):
    """Grava vários lançamentos numa única transação (tudo ou nada).

    `lancamentos` é uma lista de dicts com as chaves codigo, tipo, quantidade e
    os demais argumentos opcionais de `registrar_movimentacao`.
    """
    conn = get_db_connection()
    try:
        registros = []
        for item in lancamentos:
            item = dict(item)
            registros.append(
                registrar_movimentacao(conn, item.pop("codigo"), item.pop("tipo"), item.pop("quantidade"), **item)
            )
        conn.commit()
        return registros
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def estornar_movimentacao(id_movimentacao, responsavel=""):
    """Desfaz um lançamento criando o movimento inverso (o original fica marcado)."""
    conn = get_db_connection()
    try:
        mov = conn.execute(
            "SELECT Codigo, Tipo, Quantidade, COALESCE(Estornado, 0), Data_Hora, COALESCE(Almoxarifado, ''), "
            "COALESCE(Custo_Unitario, 0) FROM movimentacoes_estoque WHERE ID = ?",
            (id_movimentacao,),
        ).fetchone()
        if mov is None:
            raise ValueError("Lançamento não encontrado.")
        codigo, tipo, quantidade, estornado, data_hora, almoxarifado, custo_entrada = mov
        custo_entrada = float(custo_entrada or 0)
        if tipo == ESTORNO:
            raise ValueError("Um estorno não pode ser estornado.")
        if tipo == TRANSFERENCIA:
            raise ValueError("Transferência não é estornada: faça uma transferência de volta.")
        if int(estornado):
            raise ValueError("Este lançamento já foi estornado.")
        quantidade = numero_qtd(quantidade)
        if quantidade == 0:
            raise ValueError("Lançamento sem alteração de saldo; nada a estornar.")
        # Marca antes de lançar, só se ainda não estiver marcado: duas pessoas estornando ao mesmo
        # tempo não desfazem o lançamento duas vezes.
        marcado = conn.execute(
            "UPDATE movimentacoes_estoque SET Estornado = 1 WHERE ID = ? AND COALESCE(Estornado, 0) = 0",
            (id_movimentacao,),
        )
        if marcado.rowcount != 1:
            raise ValueError("Este lançamento já foi estornado.")

        registro = registrar_movimentacao(
            conn,
            codigo,
            ESTORNO,
            -quantidade,
            responsavel=responsavel,
            motivo=f"Estorno de {tipo}",
            observacao=f"Desfaz o lançamento de {data_hora}",
            ref_estorno=id_movimentacao,
            almoxarifado=almoxarifado or None,
        )
        if tipo == ENTRADA and quantidade > 0 and custo_entrada > 0:
            _desfazer_custo_da_entrada(conn, registro, quantidade, custo_entrada)
        conn.commit()
        return registro
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _desfazer_custo_da_entrada(conn, registro, quantidade, custo_entrada):
    """Tira do custo médio a entrada estornada (senão o preço errado de uma compra estornada fica valendo)."""
    restante = numero_qtd(registro["Saldo_Novo"])
    if restante <= 0:
        return  # sem saldo não há média para corrigir; a próxima compra define o custo
    linha = conn.execute(
        "SELECT COALESCE(Custo_Unitario, 0) FROM estoque_pecas WHERE Codigo = ?", (registro["Codigo"],)
    ).fetchall()
    custo_atual = float(linha[0][0] or 0) if linha else 0.0
    anterior = numero_qtd(registro["Saldo_Anterior"])
    custo = (anterior * custo_atual - quantidade * custo_entrada) / restante
    if custo > 0:
        conn.execute("UPDATE estoque_pecas SET Custo_Unitario = ? WHERE Codigo = ?", (round(custo, 6), registro["Codigo"]))


def atualizar_estoque(codigo, qtd_usada, conn=None, id_os="", maquina="", responsavel="", almoxarifado=None):
    """Baixa de peça aplicada em O.S. Peças fora do cadastro são ignoradas."""
    own_conn = conn is None
    if own_conn:
        conn = get_db_connection()
    try:
        qtd = numero_qtd(qtd_usada)
    except (TypeError, ValueError):
        qtd = 0
    try:
        if qtd > 0:
            registrar_movimentacao(
                conn,
                codigo,
                SAIDA_OS,
                -qtd,
                id_os=id_os,
                maquina=maquina,
                responsavel=responsavel,
                documento=f"O.S. {id_os}" if id_os else "",
                limitar_em_zero=True,
                almoxarifado=almoxarifado,
            )
        if own_conn:
            conn.commit()
    except PecaNaoEncontrada:
        pass
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


# ---------------------------------------------------------------------------
# Peças (cadastro)
# ---------------------------------------------------------------------------

_SELECT_PECAS = """
    SELECT Codigo, COALESCE(Nome, '') AS Nome, COALESCE(Marca, '') AS Marca,
           COALESCE(Modelo_Medidas, '') AS Modelo_Medidas,
           COALESCE(Quantidade_Atual, 0) AS Quantidade_Atual,
           COALESCE(Quantidade_Minima, 0) AS Quantidade_Minima,
           COALESCE(Estoque_Maximo, 0) AS Estoque_Maximo,
           COALESCE(NULLIF(Categoria, ''), 'Outros') AS Categoria,
           COALESCE(Localizacao, '') AS Localizacao,
           COALESCE(NULLIF(Unidade, ''), 'un') AS Unidade,
           COALESCE(Custo_Unitario, 0) AS Custo_Unitario,
           COALESCE(Fornecedor, '') AS Fornecedor,
           COALESCE(Observacoes, '') AS Observacoes,
           COALESCE(Ativo, 1) AS Ativo,
           COALESCE(Criado_Em, '') AS Criado_Em,
           COALESCE(Atualizado_Em, '') AS Atualizado_Em,
           COALESCE(Embalagem_Compra, '') AS Embalagem_Compra,
           COALESCE(Qtd_Por_Embalagem, 1) AS Qtd_Por_Embalagem
    FROM estoque_pecas
"""


# ---------------------------------------------------------------------------
# Almoxarifados (estoque separado por local/cidade)
# ---------------------------------------------------------------------------

def _nomes_almoxarifados(conn):
    return [str(l[0]) for l in conn.execute("SELECT Nome FROM almoxarifados ORDER BY Ordem, Nome").fetchall()]


def obter_almoxarifados():
    """Nomes dos almoxarifados na ordem de cadastro. Lista vazia = estoque único (sem separação)."""
    return ler_df("SELECT Nome FROM almoxarifados ORDER BY Ordem, Nome")["Nome"].astype(str).tolist()


def almoxarifado_atual():
    """Almoxarifado escolhido no topo da tela nesta sessão ('Todos' = soma de todos)."""
    try:
        valor = st.session_state.get(CHAVE_SESSAO_ALMOX)
    except Exception:
        return ALMOX_TODOS
    return str(valor or ALMOX_TODOS)


def _almox_filtro(almoxarifado, locais):
    """Qual local filtrar (None = todos). `almoxarifado=None` usa a escolha da sessão."""
    alvo = almoxarifado_atual() if almoxarifado is None else almoxarifado
    return alvo if alvo in locais else None


def _resolver_almoxarifado(conn, codigo, pedido, locais, saida=False):
    if pedido and pedido != ALMOX_TODOS:
        if pedido not in locais:
            raise ValueError(f"Almoxarifado '{pedido}' não existe.")
        return pedido
    sessao = almoxarifado_atual()
    if sessao in locais:
        return sessao
    # "Todos" na tela: usa o local onde a peça tem mais saldo (ou o primeiro almoxarifado).
    linhas = conn.execute(
        "SELECT Almoxarifado, COALESCE(Quantidade, 0) FROM saldos_almoxarifado WHERE Codigo = ?", (codigo,)
    ).fetchall()
    linhas = [(a, float(q or 0)) for a, q in linhas if a in locais]
    if linhas:
        return max(linhas, key=lambda l: (l[1], -locais.index(l[0])))[0]
    return locais[0]


def criar_almoxarifado(nome, conn=None):
    """Cadastra um almoxarifado. O primeiro recebe todo o estoque que já existia."""
    nome = re.sub(r"\s+", " ", str(nome or "")).strip()
    if not nome or nome == ALMOX_TODOS:
        raise ValueError("Informe um nome válido para o almoxarifado.")
    propria = conn is None
    conn = conn or get_db_connection()
    try:
        locais = _nomes_almoxarifados(conn)
        if nome.lower() in (l.lower() for l in locais):
            raise ValueError(f"O almoxarifado '{nome}' já existe.")
        ordem = conn.execute("SELECT COALESCE(MAX(Ordem), 0) + 1 FROM almoxarifados").fetchone()[0]
        conn.execute("INSERT INTO almoxarifados (Nome, Ordem) VALUES (?, ?)", (nome, ordem))
        if not locais:
            conn.execute(
                "INSERT OR IGNORE INTO saldos_almoxarifado (Codigo, Almoxarifado, Quantidade, Minimo) "
                "SELECT Codigo, ?, COALESCE(Quantidade_Atual, 0), COALESCE(Quantidade_Minima, 0) FROM estoque_pecas",
                (nome,),
            )
            conn.execute("UPDATE movimentacoes_estoque SET Almoxarifado = ? WHERE COALESCE(Almoxarifado, '') = ''", (nome,))
        if propria:
            conn.commit()
    except Exception:
        if propria:
            conn.rollback()
        raise
    finally:
        if propria:
            conn.close()
    return nome


def renomear_almoxarifado(antigo, novo):
    novo = re.sub(r"\s+", " ", str(novo or "")).strip()
    if not novo or novo == ALMOX_TODOS:
        raise ValueError("Informe um nome válido para o almoxarifado.")
    conn = get_db_connection()
    try:
        locais = _nomes_almoxarifados(conn)
        if antigo not in locais:
            raise ValueError(f"Almoxarifado '{antigo}' não existe.")
        # Só mudar maiúsculas/minúsculas do próprio nome é permitido ("centro" -> "Centro").
        if novo != antigo and novo.lower() in (l.lower() for l in locais if l != antigo):
            raise ValueError(f"O almoxarifado '{novo}' já existe.")
        conn.execute("UPDATE almoxarifados SET Nome = ? WHERE Nome = ?", (novo, antigo))
        conn.execute("UPDATE saldos_almoxarifado SET Almoxarifado = ? WHERE Almoxarifado = ?", (novo, antigo))
        conn.execute("UPDATE movimentacoes_estoque SET Almoxarifado = ? WHERE Almoxarifado = ?", (novo, antigo))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return novo


def excluir_almoxarifado(nome):
    """Só exclui almoxarifado sem saldo (transfira as peças antes). O histórico continua com o nome."""
    conn = get_db_connection()
    try:
        if nome not in _nomes_almoxarifados(conn):
            raise ValueError(f"Almoxarifado '{nome}' não existe.")
        total = conn.execute(
            "SELECT COUNT(1) FROM saldos_almoxarifado WHERE Almoxarifado = ? AND COALESCE(Quantidade, 0) <> 0", (nome,)
        ).fetchone()[0]
        if total:
            raise ValueError(f"'{nome}' ainda tem {total} peça(s) com saldo. Transfira ou zere antes de excluir.")
        afetadas = [c[0] for c in conn.execute(
            "SELECT Codigo FROM saldos_almoxarifado WHERE Almoxarifado = ? AND COALESCE(Minimo, 0) <> 0", (nome,)
        ).fetchall()]
        conn.execute("DELETE FROM saldos_almoxarifado WHERE Almoxarifado = ?", (nome,))
        conn.execute("DELETE FROM almoxarifados WHERE Nome = ?", (nome,))
        if _nomes_almoxarifados(conn):
            # o mínimo geral é a soma dos mínimos dos locais que sobraram
            conn.executemany(
                "UPDATE estoque_pecas SET Quantidade_Minima = (SELECT COALESCE(SUM(Minimo), 0) "
                "FROM saldos_almoxarifado WHERE Codigo = ?) WHERE Codigo = ?",
                [(c, c) for c in afetadas],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def saldos_por_almoxarifado(codigo=None):
    """Saldo e mínimo de cada peça em cada almoxarifado (na ordem dos almoxarifados)."""
    sql = (
        "SELECT s.Codigo, s.Almoxarifado, COALESCE(s.Quantidade, 0) AS Quantidade, COALESCE(s.Minimo, 0) AS Minimo "
        "FROM saldos_almoxarifado s JOIN almoxarifados a ON a.Nome = s.Almoxarifado"
    )
    params = ()
    if codigo:
        sql += " WHERE upper(s.Codigo) = ?"
        params = (str(codigo).strip().upper(),)
    df = ler_df(sql + " ORDER BY a.Ordem, a.Nome, s.Codigo", params)
    for coluna in ("Quantidade", "Minimo"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0).astype(float).round(3)
    return df


def transferir_entre_almoxarifados(codigo, origem, destino, quantidade, responsavel="", observacao=""):
    """Tira de um almoxarifado e põe no outro (dois lançamentos de Transferência, tudo ou nada)."""
    quantidade = numero_qtd(quantidade)
    if origem == destino:
        raise ValueError("Escolha almoxarifados diferentes para a transferência.")
    if quantidade <= 0:
        raise ValueError("Informe uma quantidade maior que zero.")
    conn = get_db_connection()
    try:
        locais = _nomes_almoxarifados(conn)
        for local in (origem, destino):
            if local not in locais:
                raise ValueError(f"Almoxarifado '{local}' não existe.")
        saida = registrar_movimentacao(conn, codigo, TRANSFERENCIA, -quantidade, almoxarifado=origem,
                                       responsavel=responsavel, motivo=f"Para {destino}", observacao=observacao)
        entrada = registrar_movimentacao(conn, codigo, TRANSFERENCIA, quantidade, almoxarifado=destino,
                                         responsavel=responsavel, motivo=f"De {origem}", observacao=observacao)
        conn.commit()
        return saida, entrada
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def obter_pecas(incluir_inativas=False, almoxarifado=None):
    """Peças ativas. Com almoxarifados, `almoxarifado` (ou o escolhido na tela) mostra só as peças daquele
    local, com o saldo e o mínimo de lá; em "Todos" o saldo é a soma e a coluna Por_Almoxarifado detalha."""
    filtro = "" if incluir_inativas else " WHERE COALESCE(Ativo, 1) = 1"
    df = ler_df(_SELECT_PECAS + filtro + " ORDER BY Nome")
    locais = obter_almoxarifados()
    if locais:
        saldos = saldos_por_almoxarifado()
        alvo = _almox_filtro(almoxarifado, locais)
        if alvo:
            local = saldos[saldos["Almoxarifado"] == alvo][["Codigo", "Quantidade", "Minimo"]]
            df = df.drop(columns=["Quantidade_Atual", "Quantidade_Minima"]).merge(local, on="Codigo", how="inner")
            df = df.rename(columns={"Quantidade": "Quantidade_Atual", "Minimo": "Quantidade_Minima"})
        else:
            from .estoque_logica import fmt_qtd

            detalhe = {}
            for codigo, almox, qtd in zip(saldos["Codigo"], saldos["Almoxarifado"], saldos["Quantidade"]):
                detalhe.setdefault(codigo, []).append(f"{almox}: {fmt_qtd(qtd)}")
            df["Por_Almoxarifado"] = df["Codigo"].map(lambda c: " · ".join(detalhe.get(c, [])))
    for coluna in ("Quantidade_Atual", "Quantidade_Minima", "Estoque_Maximo"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0).astype(float).round(3)
    df["Ativo"] = pd.to_numeric(df["Ativo"], errors="coerce").fillna(1).astype(int)
    df["Custo_Unitario"] = pd.to_numeric(df["Custo_Unitario"], errors="coerce").fillna(0.0)
    df["Qtd_Por_Embalagem"] = pd.to_numeric(df["Qtd_Por_Embalagem"], errors="coerce").fillna(1.0).map(fator_embalagem)
    df["Valor_Total"] = (df["Quantidade_Atual"].clip(lower=0) * df["Custo_Unitario"]).round(2)
    return df


def obter_peca(codigo):
    if not codigo or not str(codigo).strip():
        return None
    df = ler_df(_SELECT_PECAS + " WHERE upper(Codigo) = ? LIMIT 1", (str(codigo).strip().upper(),))
    if df.empty:
        return None
    return df.iloc[0].to_dict()


def peca_existe(codigo):
    return obter_peca(codigo) is not None


def cadastrar_peca(dados, maquinas=(), responsavel="", almoxarifado=None):
    """Cadastra uma peça nova. O saldo inicial entra como movimentação de entrada.

    Com almoxarifados, a peça passa a existir no `almoxarifado` informado (ou no escolhido na tela)."""
    conn = get_db_connection()
    try:
        codigo = _inserir_peca(conn, dados, maquinas)
        locais = _nomes_almoxarifados(conn)
        local = None
        if locais:
            local = _resolver_almoxarifado(conn, codigo, almoxarifado, locais)
            conn.execute(
                "INSERT OR IGNORE INTO saldos_almoxarifado (Codigo, Almoxarifado, Quantidade, Minimo) VALUES (?, ?, 0, ?)",
                (codigo, local, numero_qtd(dados.get("Quantidade_Minima", 0) or 0)),
            )
        saldo_inicial = numero_qtd(dados.get("Quantidade_Atual", 0) or 0)
        if saldo_inicial > 0:
            registrar_movimentacao(
                conn,
                codigo,
                ENTRADA,
                saldo_inicial,
                custo_unitario=float(dados.get("Custo_Unitario", 0) or 0),
                documento="Saldo inicial",
                fornecedor=str(dados.get("Fornecedor", "") or ""),
                responsavel=responsavel,
                motivo="Cadastro da peça",
                almoxarifado=local,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return codigo


def _proximo_codigo_automatico(conn):
    """Código para peça cadastrada sem código: SC-00001, SC-00002..."""
    numeros = [
        int(c[0][3:]) for c in conn.execute("SELECT Codigo FROM estoque_pecas WHERE upper(Codigo) LIKE 'SC-%'").fetchall()
        if re.fullmatch(r"SC-\d{5}", str(c[0]).upper())
    ]
    return f"SC-{max(numeros, default=0) + 1:05d}"


def _inserir_peca(conn, dados, maquinas=()):
    """Grava o cadastro de uma peça nova com saldo zero (sem commit). Retorna o código.

    Sem código, a peça ganha um automático (SC-00001...)."""
    codigo = str(dados.get("Codigo", "") or "").strip().upper()
    nome = str(dados.get("Nome", "") or "").strip()
    if not nome:
        raise ValueError("O nome da peça é obrigatório.")
    if not codigo:
        codigo = _proximo_codigo_automatico(conn)
    unidade = str(dados.get("Unidade", "") or "un").strip() or "un"
    _validar_quantidades_unidade(dados, unidade)
    if conn.execute("SELECT 1 FROM estoque_pecas WHERE upper(Codigo) = ?", (codigo,)).fetchone():
        raise ValueError(f"Já existe uma peça com o código {codigo}.")
    momento = agora_iso()
    conn.execute(
        "INSERT INTO estoque_pecas (Codigo, Nome, Marca, Modelo_Medidas, Quantidade_Atual, Quantidade_Minima, Categoria, "
        "Localizacao, Unidade, Custo_Unitario, Estoque_Maximo, Fornecedor, Observacoes, Ativo, Criado_Em, Atualizado_Em, "
        "Embalagem_Compra, Qtd_Por_Embalagem) "
        "VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
        (
            codigo,
            nome,
            str(dados.get("Marca", "") or "").strip(),
            str(dados.get("Modelo_Medidas", "") or "").strip(),
            numero_qtd(dados.get("Quantidade_Minima", 0) or 0),
            str(dados.get("Categoria", "") or "Outros").strip() or "Outros",
            str(dados.get("Localizacao", "") or "").strip().upper(),
            unidade,
            float(dados.get("Custo_Unitario", 0) or 0),
            numero_qtd(dados.get("Estoque_Maximo", 0) or 0),
            str(dados.get("Fornecedor", "") or "").strip(),
            str(dados.get("Observacoes", "") or "").strip(),
            momento,
            momento,
            str(dados.get("Embalagem_Compra", "") or "").strip(),
            fator_embalagem(dados.get("Qtd_Por_Embalagem", 1)),
        ),
    )
    _gravar_compatibilidade(conn, codigo, maquinas)
    return codigo


IMPORTACAO = "Importação da planilha"


def importar_planilha_almoxarifado(pecas, saidas=(), ajustar_existentes=False, listas=True):
    """Grava a importação da planilha do almoxarifado numa transação só (tudo ou nada).

    `pecas`: dicts do catálogo (Acao 'Nova'... ou 'Já cadastrada', Saldos {almox: qtd}, Minimos {almox: mín}).
    `saidas`: dicts com Codigo, Almoxarifado, Data_Hora, Quantidade (positiva), Tipo ('Saída'/'Devolução'),
    Maquina, Destino, Responsavel, Lote, Origem (só de peças novas).
    Para cada peça nova e almoxarifado o histórico é refeito: saldo inicial antes da primeira saída, as saídas
    nas datas da planilha e, no fim, o saldo fica igual ao da aba de estoque.
    """
    saidas = list(saidas)
    resultado = {"novas": 0, "ajustes": 0, "saidas": 0, "almoxarifados": 0, "listas": 0}
    conn = get_db_connection()
    try:
        locais = _nomes_almoxarifados(conn)
        precisos = []
        for peca in pecas:
            precisos += list(peca.get("Saldos") or {})
        precisos += [s["Almoxarifado"] for s in saidas]
        for nome in dict.fromkeys(a for a in precisos if a):
            if nome not in locais:
                criar_almoxarifado(nome, conn=conn)
                locais.append(nome)
                resultado["almoxarifados"] += 1

        por_peca = {}
        for saida in saidas:
            por_peca.setdefault((str(saida["Codigo"]).upper(), saida["Almoxarifado"]), []).append(saida)

        for peca in pecas:
            acao = str(peca.get("Acao", ""))
            saldos = {a: numero_qtd(q) for a, q in (peca.get("Saldos") or {}).items()}
            if acao.startswith("Nova"):
                minimos = peca.get("Minimos") or {}
                dados = {k: peca.get(k) for k in ("Codigo", "Nome", "Marca", "Categoria", "Unidade", "Fornecedor",
                                                  "Observacoes", "Embalagem_Compra", "Qtd_Por_Embalagem")}
                dados["Quantidade_Minima"] = numero_qtd(sum(numero_qtd(v) for v in minimos.values()))
                maquinas = [m.strip() for m in str(peca.get("Maquinas") or "").split(";") if m.strip()]
                codigo = _inserir_peca(conn, dados, maquinas)
                resultado["novas"] += 1
                locais_peca = list(dict.fromkeys(list(saldos) + [a for (c, a) in por_peca if c == codigo]))
                if not locais_peca and locais:
                    locais_peca = [locais[0]]
                for local in locais_peca:
                    conn.execute(
                        "INSERT OR IGNORE INTO saldos_almoxarifado (Codigo, Almoxarifado, Quantidade, Minimo) VALUES (?, ?, 0, ?)",
                        (codigo, local, numero_qtd(minimos.get(local, 0))),
                    )
                    resultado["saidas"] += _historico_importado(conn, codigo, local, saldos.get(local, 0),
                                                                por_peca.get((codigo, local), []))
            elif acao == "Já cadastrada" and ajustar_existentes:
                for local, qtd in saldos.items():
                    antes = conn.execute(
                        "SELECT COALESCE(Quantidade, 0) FROM saldos_almoxarifado WHERE upper(Codigo) = ? AND Almoxarifado = ?",
                        (str(peca["Codigo"]).upper(), local),
                    ).fetchall()
                    if not antes or numero_qtd(antes[0][0]) != qtd:
                        registrar_movimentacao(conn, peca["Codigo"], AJUSTE, qtd, modo="saldo", almoxarifado=local,
                                               motivo=IMPORTACAO, observacao="Saldo da planilha")
                        resultado["ajustes"] += 1

        if listas:
            for tabela, coluna, valores in (
                ("lista_maquinas", "Maquina", [s.get("Maquina") for s in saidas]),
                ("lista_mecanicos", "Nome", [s.get("Responsavel") for s in saidas]),
                ("lista_destinos", "Nome", [s.get("Destino") for s in saidas]),
            ):
                for valor in dict.fromkeys(v for v in valores if v):
                    if not conn.execute(f"SELECT 1 FROM {tabela} WHERE {coluna} = ?", (valor,)).fetchall():
                        conn.execute(f"INSERT INTO {tabela} ({coluna}) VALUES (?)", (valor,))
                        resultado["listas"] += 1
            for nome in dict.fromkeys(str(p.get("Fornecedor") or "").strip() for p in pecas if str(p.get("Acao", "")).startswith("Nova")):
                if nome and not conn.execute("SELECT 1 FROM fornecedores WHERE upper(Nome) = ?", (nome.upper(),)).fetchall():
                    conn.execute("INSERT INTO fornecedores (ID, Nome, Criado_Em) VALUES (?, ?, ?)",
                                 (uuid.uuid4().hex, nome, agora_iso()))
                    resultado["listas"] += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return resultado


def _historico_importado(conn, codigo, local, saldo_final, saidas):
    """Saldo inicial + saídas/devoluções da planilha + acerto final = saldo da aba de estoque."""
    saidas = sorted(saidas, key=lambda s: s["Data_Hora"])
    acumulado, pico = 0, 0
    for saida in saidas:
        acumulado += numero_qtd(saida["Quantidade"]) * (-1 if saida["Tipo"] == "Devolução" else 1)
        pico = max(pico, acumulado)
    inicial = numero_qtd(max(saldo_final + acumulado, pico, 0))
    if saidas:
        primeira = datetime.strptime(saidas[0]["Data_Hora"], "%Y-%m-%d %H:%M:%S")
        data_inicial = (primeira - timedelta(days=1)).replace(hour=8, minute=0, second=0).strftime("%Y-%m-%d %H:%M:%S")
        observacao = "Saldo da planilha somado às saídas registradas depois"
    else:
        data_inicial, observacao = None, "Saldo da planilha"
    if inicial > 0:
        registrar_movimentacao(conn, codigo, ENTRADA, inicial, almoxarifado=local, data_hora=data_inicial,
                               documento="Saldo inicial", motivo=IMPORTACAO, observacao=observacao)
    for saida in saidas:
        devolucao = saida["Tipo"] == "Devolução"
        registrar_movimentacao(
            conn, codigo, ENTRADA if devolucao else SAIDA,
            numero_qtd(saida["Quantidade"]) * (1 if devolucao else -1),
            almoxarifado=local, data_hora=saida["Data_Hora"], maquina=saida.get("Maquina", ""),
            destino=saida.get("Destino", ""), responsavel=saida.get("Responsavel", ""), lote=saida.get("Lote", ""),
            motivo="Devolução" if devolucao else IMPORTACAO, observacao=saida.get("Origem", ""),
        )
    atual = conn.execute(
        "SELECT COALESCE(Quantidade, 0) FROM saldos_almoxarifado WHERE Codigo = ? AND Almoxarifado = ?", (codigo, local)
    ).fetchall()[0][0]
    if numero_qtd(atual) != numero_qtd(saldo_final):
        registrar_movimentacao(conn, codigo, AJUSTE, numero_qtd(saldo_final), modo="saldo", almoxarifado=local,
                               motivo=IMPORTACAO, observacao="Acerto para o saldo da aba de estoque")
    return len(saidas)


def atualizar_peca(codigo, dados, maquinas=None, almoxarifado=None):
    """Atualiza os dados cadastrais (o saldo só muda via movimentação).

    Com almoxarifados e um local escolhido, o mínimo informado vale para aquele local; o mínimo
    geral da peça passa a ser a soma dos mínimos dos locais."""
    campos = [
        "Nome", "Marca", "Modelo_Medidas", "Quantidade_Minima", "Estoque_Maximo", "Categoria",
        "Localizacao", "Unidade", "Custo_Unitario", "Fornecedor", "Observacoes", "Embalagem_Compra", "Qtd_Por_Embalagem",
    ]
    valores = {c: dados[c] for c in campos if c in dados}
    atual = obter_peca(codigo)
    if atual is None:
        raise ValueError(f"Peça '{codigo}' não encontrada (pode ter sido excluída por outra pessoa).")
    unidade = str(valores.get("Unidade", atual["Unidade"]) or "un")
    _validar_quantidades_unidade(
        {"Quantidade_Atual": atual["Quantidade_Atual"],
         "Quantidade_Minima": valores.get("Quantidade_Minima", atual["Quantidade_Minima"]),
         "Estoque_Maximo": valores.get("Estoque_Maximo", atual["Estoque_Maximo"]),
         "Custo_Unitario": valores.get("Custo_Unitario", atual["Custo_Unitario"])},
        unidade,
    )
    for coluna in ("Quantidade_Minima", "Estoque_Maximo"):
        if coluna in valores:
            valores[coluna] = numero_qtd(valores[coluna] or 0)
    if "Qtd_Por_Embalagem" in valores:
        valores["Qtd_Por_Embalagem"] = fator_embalagem(valores["Qtd_Por_Embalagem"])
    if "Embalagem_Compra" in valores:
        valores["Embalagem_Compra"] = str(valores["Embalagem_Compra"] or "").strip()
    if "Nome" in valores and not str(valores["Nome"]).strip():
        raise ValueError("O nome da peça não pode ficar vazio.")
    if "Localizacao" in valores:
        valores["Localizacao"] = str(valores["Localizacao"] or "").strip().upper()
    valores["Atualizado_Em"] = agora_iso()

    conn = get_db_connection()
    try:
        locais = _nomes_almoxarifados(conn)
        local = _almox_filtro(almoxarifado, locais)
        if local and "Quantidade_Minima" in valores:
            conn.execute(
                "INSERT OR IGNORE INTO saldos_almoxarifado (Codigo, Almoxarifado, Quantidade, Minimo) VALUES (?, ?, 0, 0)",
                (atual["Codigo"], local),
            )
            conn.execute("UPDATE saldos_almoxarifado SET Minimo = ? WHERE Codigo = ? AND Almoxarifado = ?",
                         (valores["Quantidade_Minima"], atual["Codigo"], local))
            soma = conn.execute(
                "SELECT COALESCE(SUM(Minimo), 0) FROM saldos_almoxarifado WHERE Codigo = ?", (atual["Codigo"],)
            ).fetchone()[0]
            valores["Quantidade_Minima"] = numero_qtd(soma or 0)
        definicoes = ", ".join(f"{c} = ?" for c in valores)
        conn.execute(
            f"UPDATE estoque_pecas SET {definicoes} WHERE upper(Codigo) = ?",
            (*valores.values(), str(codigo).strip().upper()),
        )
        if maquinas is not None:
            _gravar_compatibilidade(conn, str(codigo).strip().upper(), maquinas)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def definir_ativo(codigo, ativo):
    executar_sql_escrita(
        "UPDATE estoque_pecas SET Ativo = ?, Atualizado_Em = ? WHERE upper(Codigo) = ?",
        (1 if ativo else 0, agora_iso(), str(codigo).strip().upper()),
    )


def excluir_peca_definitivo(codigo):
    """Só permitido para peças sem nenhuma movimentação registrada."""
    conn = get_db_connection()
    try:
        cod = str(codigo).strip().upper()
        if conn.execute("SELECT 1 FROM movimentacoes_estoque WHERE upper(Codigo) = ? LIMIT 1", (cod,)).fetchone():
            raise ValueError("Esta peça tem histórico de movimentações; use 'Arquivar' em vez de excluir.")
        # Pedido ainda não recebido com a peça: sem ela o recebimento do pedido daria erro.
        if conn.execute(
            "SELECT 1 FROM itens_pedido i JOIN pedidos_compra p ON p.ID = i.ID_Pedido "
            "WHERE upper(i.Codigo) = ? AND p.Status IN ('Aberto', 'Enviado', 'Recebido em parte') LIMIT 1",
            (cod,),
        ).fetchone():
            raise ValueError("Esta peça está num pedido de compra ainda não recebido; cancele o pedido ou use 'Arquivar'.")
        conn.execute("DELETE FROM compatibilidade_pecas WHERE upper(Codigo) = ?", (cod,))
        conn.execute("DELETE FROM saldos_almoxarifado WHERE upper(Codigo) = ?", (cod,))
        conn.execute("DELETE FROM imagens_pecas WHERE Codigo = ?", (cod,))
        conn.execute("DELETE FROM estoque_pecas WHERE upper(Codigo) = ?", (cod,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _gravar_compatibilidade(conn, codigo, maquinas):
    conn.execute("DELETE FROM compatibilidade_pecas WHERE upper(Codigo) = ?", (codigo.upper(),))
    unicos = sorted({str(m).strip() for m in (maquinas or []) if str(m).strip()})
    if unicos:
        conn.executemany(
            "INSERT OR IGNORE INTO compatibilidade_pecas (Codigo, Maquina) VALUES (?, ?)",
            [(codigo, m) for m in unicos],
        )


def obter_compatibilidade(codigo=None):
    if codigo:
        df = ler_df("SELECT Codigo, Maquina FROM compatibilidade_pecas WHERE upper(Codigo) = ? ORDER BY Maquina", (str(codigo).upper(),))
    else:
        df = ler_df("SELECT Codigo, Maquina FROM compatibilidade_pecas ORDER BY Maquina")
    return df


def obter_categorias():
    df = ler_df("SELECT DISTINCT Categoria FROM estoque_pecas WHERE COALESCE(Categoria, '') <> ''")
    existentes = [c for c in df["Categoria"].astype(str).tolist() if c not in CATEGORIAS_PADRAO]
    return CATEGORIAS_PADRAO[:-1] + sorted(existentes) + ["Outros"]


# ---------------------------------------------------------------------------
# Movimentações (consulta)
# ---------------------------------------------------------------------------

def obter_movimentacoes(codigo=None, data_inicio=None, data_fim=None, limite=None, almoxarifado=None):
    condicoes, params = [], []
    local = _almox_filtro(almoxarifado, obter_almoxarifados())
    if local:
        condicoes.append("Almoxarifado = ?")
        params.append(local)
    if codigo:
        condicoes.append("upper(Codigo) = ?")
        params.append(str(codigo).strip().upper())
    if data_inicio:
        condicoes.append("Data_Hora >= ?")
        params.append(f"{data_inicio} 00:00:00")
    if data_fim:
        condicoes.append("Data_Hora <= ?")
        params.append(f"{data_fim} 23:59:59")
    sql = "SELECT * FROM movimentacoes_estoque"
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY Data_Hora DESC, rowid DESC"
    if limite:
        sql += f" LIMIT {int(limite)}"
    df = ler_df(sql, params)
    for coluna in ("Quantidade", "Saldo_Anterior", "Saldo_Novo"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0).astype(float).round(3)
    if "Saldo_Local" in df.columns:
        df["Saldo_Local"] = pd.to_numeric(df["Saldo_Local"], errors="coerce").round(3)
    df["Estornado"] = pd.to_numeric(df["Estornado"], errors="coerce").fillna(0).astype(int)
    for coluna in ("Custo_Unitario", "Valor_Total"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0)
    df["Data_Hora_dt"] = pd.to_datetime(df["Data_Hora"], errors="coerce")
    return df


def _sql_almox(almoxarifado):
    local = _almox_filtro(almoxarifado, obter_almoxarifados())
    return (" AND Almoxarifado = ?", (local,)) if local else ("", ())


def consumo_por_peca(dias=90, almoxarifado=None):
    """Total de saídas (unidades positivas) por código nos últimos `dias` (no almoxarifado da tela)."""
    inicio = (agora_brasilia() - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S")
    filtro, extra = _sql_almox(almoxarifado)
    df = ler_df(
        "SELECT Codigo, -SUM(Quantidade) AS Consumo, MAX(Data_Hora) AS Ultima_Saida "
        f"FROM movimentacoes_estoque WHERE Tipo IN (?, ?) AND COALESCE(Estornado, 0) = 0 AND Data_Hora >= ?{filtro} GROUP BY Codigo",
        (SAIDA, SAIDA_OS, inicio, *extra),
    )
    df["Consumo"] = pd.to_numeric(df["Consumo"], errors="coerce").fillna(0.0).astype(float).round(3)
    return df


def ultima_saida_por_peca(almoxarifado=None):
    filtro, extra = _sql_almox(almoxarifado)
    return ler_df(
        "SELECT Codigo, MAX(Data_Hora) AS Ultima_Saida FROM movimentacoes_estoque "
        f"WHERE Tipo IN (?, ?) AND COALESCE(Estornado, 0) = 0{filtro} GROUP BY Codigo",  # saída estornada não conta
        (SAIDA, SAIDA_OS, *extra),
    )
