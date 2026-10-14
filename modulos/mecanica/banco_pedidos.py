"""Banco: pedidos de compra, fornecedores e funções usadas pela oficina (O.S.)."""
import math
import re
import unicodedata
import uuid

import pandas as pd

from .banco_conexao import (
    ENTRADA,
    SAIDA,
    SAIDA_OS,
    PecaNaoEncontrada,
    agora_iso,
    executar_sql_escrita,
    get_db_connection,
    ler_df,
)
from .banco_estoque import _SELECT_PECAS, _fmt, registrar_movimentacao
from .banco_usuarios import usuario_logado_login
from .estoque_logica import fator_embalagem, numero_qtd, qtd_permitida
from .utils import agora_brasilia


# ---------------------------------------------------------------------------
# Pedidos de compra
# ---------------------------------------------------------------------------

PED_ABERTO = "Aberto"            # criado, ainda não enviado ao fornecedor
PED_ENVIADO = "Enviado"          # aguardando entrega
PED_PARCIAL = "Recebido em parte"
PED_RECEBIDO = "Recebido"
PED_CANCELADO = "Cancelado"
STATUS_PEDIDO = [PED_ABERTO, PED_ENVIADO, PED_PARCIAL, PED_RECEBIDO, PED_CANCELADO]
STATUS_PENDENTES = (PED_ABERTO, PED_ENVIADO, PED_PARCIAL)


def numero_pedido(numero):
    return f"PC-{int(numero):04d}"


def _evento_pedido(conn, id_pedido, evento, detalhe="", usuario=None):
    conn.execute(
        "INSERT INTO eventos_pedido (ID, ID_Pedido, Data_Hora, Usuario, Evento, Detalhe) VALUES (?, ?, ?, ?, ?, ?)",
        (uuid.uuid4().hex, id_pedido, agora_iso(), usuario if usuario is not None else usuario_logado_login(), evento, str(detalhe)),
    )


def _custo_informado(valor):
    """Custo digitado, ou None quando ficou em branco (célula apagada na tabela vira NaN)."""
    if valor is None or valor == "":
        return None
    custo = float(valor)
    return None if math.isnan(custo) else custo


def _normalizar_itens_pedido(conn, itens):
    """Valida e junta itens repetidos.

    `quantidade` e `custo` estão na unidade do estoque (o custo é por unidade). A embalagem de compra vem do
    cadastro da peça. Devolve lista de (codigo, nome, unidade, qtd, custo, embalagem, qtd_por_embalagem).
    """
    juntos = {}
    for item in itens:
        codigo = str(item.get("codigo", "") or "").strip().upper()
        if not codigo:
            continue
        try:
            qtd = numero_qtd(item.get("quantidade", 0) or 0)
        except (TypeError, ValueError):
            raise ValueError(f"Quantidade inválida para {codigo}.")
        if qtd <= 0:
            continue
        linha = conn.execute(
            "SELECT Codigo, Nome, COALESCE(NULLIF(Unidade, ''), 'un'), COALESCE(Custo_Unitario, 0), "
            "COALESCE(Embalagem_Compra, ''), COALESCE(Qtd_Por_Embalagem, 1) FROM estoque_pecas WHERE upper(Codigo) = ?",
            (codigo,),
        ).fetchall()
        if not linha:
            raise PecaNaoEncontrada(f"Peça '{codigo}' não está cadastrada.")
        codigo_real, nome, unidade, custo_atual, embalagem, fator = linha[0]
        if not qtd_permitida(qtd, unidade):
            raise ValueError(f"{codigo}: a unidade '{unidade}' só aceita quantidade inteira.")
        custo = _custo_informado(item.get("custo"))
        custo = float(custo_atual or 0) if custo is None else custo
        if custo < 0:
            raise ValueError(f"Custo inválido para {codigo}.")
        if codigo_real in juntos:
            juntos[codigo_real][3] = numero_qtd(juntos[codigo_real][3] + qtd)
        else:
            juntos[codigo_real] = [codigo_real, nome, unidade, qtd, custo, str(embalagem or ""), fator_embalagem(fator)]
    if not juntos:
        raise ValueError("O pedido precisa de pelo menos uma peça com quantidade.")
    return [tuple(v) for v in juntos.values()]


def criar_pedido(fornecedor, itens, previsao=None, observacao="", usuario=None):
    """Cria um pedido (situação 'Aberto'). `itens`: lista de {codigo, quantidade, custo?}."""
    fornecedor = str(fornecedor or "").strip()
    if not fornecedor:
        raise ValueError("Escolha o fornecedor do pedido.")
    quem = usuario if usuario is not None else usuario_logado_login()
    conn = get_db_connection()
    try:
        linhas = _normalizar_itens_pedido(conn, itens)
        id_pedido = uuid.uuid4().hex
        for _tentativa in range(10):  # número sequencial; se duas pessoas criarem juntas, tenta o próximo
            numero = int(conn.execute("SELECT COALESCE(MAX(Numero), 0) + 1 FROM pedidos_compra").fetchall()[0][0])
            try:
                conn.execute(
                    "INSERT INTO pedidos_compra (ID, Numero, Fornecedor, Status, Criado_Em, Criado_Por, Previsao_Entrega, Observacao) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (id_pedido, numero, fornecedor, PED_ABERTO, agora_iso(), quem, str(previsao or ""), str(observacao or "").strip()),
                )
                break
            except Exception as erro:
                if "UNIQUE" not in str(erro).upper():
                    raise
        else:
            raise RuntimeError("Não foi possível numerar o pedido. Tente de novo.")
        conn.executemany(
            "INSERT INTO itens_pedido (ID, ID_Pedido, Codigo, Nome_Peca, Unidade, Qtd_Pedida, Qtd_Recebida, Custo_Unitario, "
            "Embalagem, Qtd_Por_Embalagem) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)",
            [(uuid.uuid4().hex, id_pedido, c, n, u, q, p, e, f) for c, n, u, q, p, e, f in linhas],
        )
        total = sum(q * p for _, _, _, q, p, _, _ in linhas)
        _evento_pedido(conn, id_pedido, "Pedido criado", f"{len(linhas)} item(ns) · total R$ {total:.2f}", usuario=quem)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"ID": id_pedido, "Numero": numero}


def obter_pedidos(status=None, fornecedor=None):
    """Pedidos com totais calculados (valor total, valor pendente, % recebido, atraso)."""
    condicoes, params = [], []
    if status:
        lista = [status] if isinstance(status, str) else list(status)
        condicoes.append(f"p.Status IN ({', '.join('?' for _ in lista)})")
        params += lista
    if fornecedor:
        condicoes.append("p.Fornecedor = ?")
        params.append(fornecedor)
    filtro = (" WHERE " + " AND ".join(condicoes)) if condicoes else ""
    df = ler_df(
        "SELECT p.ID, p.Numero, p.Fornecedor, p.Status, p.Criado_Em, COALESCE(p.Criado_Por, '') AS Criado_Por, "
        "COALESCE(p.Enviado_Em, '') AS Enviado_Em, COALESCE(p.Previsao_Entrega, '') AS Previsao_Entrega, "
        "COALESCE(p.Concluido_Em, '') AS Concluido_Em, COALESCE(p.Observacao, '') AS Observacao, "
        "COUNT(i.ID) AS Itens, COALESCE(SUM(i.Qtd_Pedida), 0) AS Qtd_Pedida, COALESCE(SUM(i.Qtd_Recebida), 0) AS Qtd_Recebida, "
        "COALESCE(SUM(i.Qtd_Pedida * i.Custo_Unitario), 0) AS Valor_Total, "
        "COALESCE(SUM((i.Qtd_Pedida - i.Qtd_Recebida) * i.Custo_Unitario), 0) AS Valor_Pendente "
        f"FROM pedidos_compra p LEFT JOIN itens_pedido i ON i.ID_Pedido = p.ID{filtro} "
        "GROUP BY p.ID ORDER BY p.Numero DESC",
        params,
    )
    for coluna in ("Numero", "Itens"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0).astype(int)
    for coluna in ("Qtd_Pedida", "Qtd_Recebida"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0).astype(float)
    for coluna in ("Valor_Total", "Valor_Pendente"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0)
    df.loc[df["Status"] == PED_CANCELADO, "Valor_Pendente"] = 0.0
    hoje = agora_brasilia().strftime("%Y-%m-%d")
    df["Atrasado"] = df["Status"].isin([PED_ENVIADO, PED_PARCIAL]) & (df["Previsao_Entrega"] != "") & (df["Previsao_Entrega"] < hoje)
    df["Percentual_Recebido"] = [
        int(round(100 * r / p)) if p else 0 for r, p in zip(df["Qtd_Recebida"], df["Qtd_Pedida"])
    ]
    df["Numero_Formatado"] = df["Numero"].map(numero_pedido)
    return df


def obter_pedido(id_pedido):
    df = obter_pedidos()
    linha = df[df["ID"] == id_pedido]
    return None if linha.empty else linha.iloc[0].to_dict()


def obter_itens_pedido(id_pedido):
    df = ler_df(
        "SELECT ID, Codigo, Nome_Peca, Unidade, Qtd_Pedida, Qtd_Recebida, Custo_Unitario, "
        "COALESCE(Embalagem, '') AS Embalagem, COALESCE(Qtd_Por_Embalagem, 1) AS Qtd_Por_Embalagem FROM itens_pedido "
        "WHERE ID_Pedido = ? ORDER BY Nome_Peca",
        (id_pedido,),
    )
    for coluna in ("Qtd_Pedida", "Qtd_Recebida"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0.0).astype(float).round(3)
    df["Custo_Unitario"] = pd.to_numeric(df["Custo_Unitario"], errors="coerce").fillna(0.0)
    df["Qtd_Por_Embalagem"] = pd.to_numeric(df["Qtd_Por_Embalagem"], errors="coerce").fillna(1.0).map(fator_embalagem)
    df["Pendente"] = (df["Qtd_Pedida"] - df["Qtd_Recebida"]).clip(lower=0).round(3)
    df["Total"] = (df["Qtd_Pedida"] * df["Custo_Unitario"]).round(2)
    from .estoque_logica import unidade_de_compra

    compra = [unidade_de_compra(e, f, u) for e, f, u in zip(df["Embalagem"], df["Qtd_Por_Embalagem"], df["Unidade"])]
    df["Unidade_Compra"] = [c[0] for c in compra]
    df["Qtd_Por_Embalagem"] = [c[1] for c in compra]
    df["Qtd_Compra"] = (df["Qtd_Pedida"] / df["Qtd_Por_Embalagem"]).round(3)
    df["Pendente_Compra"] = (df["Pendente"] / df["Qtd_Por_Embalagem"]).round(3)
    df["Custo_Compra"] = (df["Custo_Unitario"] * df["Qtd_Por_Embalagem"]).round(4)
    return df


def obter_eventos_pedido(id_pedido):
    return ler_df(
        "SELECT Data_Hora, Usuario, Evento, Detalhe FROM eventos_pedido WHERE ID_Pedido = ? ORDER BY Data_Hora DESC, rowid DESC",
        (id_pedido,),
    )


def _status_atual(conn, id_pedido):
    linha = conn.execute("SELECT Status, Numero FROM pedidos_compra WHERE ID = ?", (id_pedido,)).fetchall()
    if not linha:
        raise ValueError("Pedido não encontrado.")
    return linha[0]


def _mudar_status(conn, id_pedido, status_lido, novo_status, extras=None):
    """Grava a nova situação só se o pedido ainda estiver na situação lida (outra pessoa pode ter
    recebido, cancelado ou enviado o mesmo pedido ao mesmo tempo)."""
    extras = dict(extras or {})
    definicoes = ", ".join(["Status = ?"] + [f"{c} = ?" for c in extras])
    cursor = conn.execute(
        f"UPDATE pedidos_compra SET {definicoes} WHERE ID = ? AND Status = ?",
        (novo_status, *extras.values(), id_pedido, status_lido),
    )
    if cursor.rowcount != 1:
        raise ValueError("O pedido foi alterado por outra pessoa ao mesmo tempo. Abra de novo e confira.")


def marcar_pedido_enviado(id_pedido, previsao=None, usuario=None):
    conn = get_db_connection()
    try:
        status, _ = _status_atual(conn, id_pedido)
        if status != PED_ABERTO:
            raise ValueError(f"Só pedidos 'Aberto' podem ser marcados como enviados (este está '{status}').")
        _mudar_status(conn, id_pedido, status, PED_ENVIADO,
                      {"Enviado_Em": agora_iso(), "Previsao_Entrega": str(previsao or "")})
        _evento_pedido(conn, id_pedido, "Enviado ao fornecedor", f"previsão de entrega: {previsao or 'não informada'}", usuario)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def alterar_previsao_pedido(id_pedido, previsao, usuario=None):
    conn = get_db_connection()
    try:
        status, _ = _status_atual(conn, id_pedido)
        if status not in STATUS_PENDENTES:
            raise ValueError("Este pedido já foi concluído.")
        conn.execute("UPDATE pedidos_compra SET Previsao_Entrega = ? WHERE ID = ?", (str(previsao or ""), id_pedido))
        _evento_pedido(conn, id_pedido, "Previsão alterada", f"nova previsão: {previsao or 'não informada'}", usuario)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def substituir_itens_pedido(id_pedido, itens, usuario=None):
    """Edita os itens de um pedido que ainda não foi enviado."""
    conn = get_db_connection()
    try:
        status, _ = _status_atual(conn, id_pedido)
        if status != PED_ABERTO:
            raise ValueError("Só dá para editar itens de pedidos que ainda não foram enviados.")
        linhas = _normalizar_itens_pedido(conn, itens)
        _mudar_status(conn, id_pedido, status, status)  # garante que ninguém enviou/recebeu nesse meio-tempo
        conn.execute("DELETE FROM itens_pedido WHERE ID_Pedido = ?", (id_pedido,))
        conn.executemany(
            "INSERT INTO itens_pedido (ID, ID_Pedido, Codigo, Nome_Peca, Unidade, Qtd_Pedida, Qtd_Recebida, Custo_Unitario, "
            "Embalagem, Qtd_Por_Embalagem) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)",
            [(uuid.uuid4().hex, id_pedido, c, n, u, q, p, e, f) for c, n, u, q, p, e, f in linhas],
        )
        _evento_pedido(conn, id_pedido, "Itens alterados", f"{len(linhas)} item(ns)", usuario)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cancelar_pedido(id_pedido, motivo="", usuario=None):
    """Cancela o que falta receber (o que já chegou continua no estoque)."""
    conn = get_db_connection()
    try:
        status, _ = _status_atual(conn, id_pedido)
        if status not in STATUS_PENDENTES:
            raise ValueError(f"Este pedido já está '{status}'.")
        _mudar_status(conn, id_pedido, status, PED_CANCELADO,
                      {"Concluido_Em": agora_iso(), "Motivo_Cancelamento": str(motivo or "").strip()})
        detalhe = str(motivo or "").strip() or "sem motivo informado"
        if status == PED_PARCIAL:
            detalhe += " · o que já foi recebido continua no estoque"
        _evento_pedido(conn, id_pedido, "Pedido cancelado", detalhe, usuario)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def receber_pedido(id_pedido, recebimentos, nota_fiscal="", responsavel="", usuario=None, almoxarifado=None):
    """Dá entrada no estoque do que chegou e atualiza o pedido, tudo numa única transação.

    `recebimentos`: lista de {codigo, quantidade, custo?}. Quantidade acima do pendente é recusada.
    Retorna dict com a nova situação e totais.
    """
    conn = get_db_connection()
    try:
        status, numero = _status_atual(conn, id_pedido)
        if status not in (PED_ENVIADO, PED_PARCIAL, PED_ABERTO):
            raise ValueError(f"Este pedido está '{status}' e não pode receber mercadoria.")
        fornecedor = conn.execute("SELECT Fornecedor FROM pedidos_compra WHERE ID = ?", (id_pedido,)).fetchall()[0][0]
        itens = {
            str(c).upper(): {"id": i, "pedida": float(p or 0), "recebida": float(r or 0), "lido": r, "custo": float(cu or 0)}
            for i, c, p, r, cu in conn.execute(
                "SELECT ID, Codigo, Qtd_Pedida, Qtd_Recebida, Custo_Unitario FROM itens_pedido WHERE ID_Pedido = ?", (id_pedido,)
            ).fetchall()
        }
        lancados, unidades, valor = 0, 0, 0.0
        for rec in recebimentos:
            codigo = str(rec.get("codigo", "") or "").strip().upper()
            qtd = numero_qtd(rec.get("quantidade", 0) or 0)
            if qtd <= 0:
                continue
            if codigo not in itens:
                raise ValueError(f"A peça {codigo} não faz parte do pedido {numero_pedido(numero)}.")
            item = itens[codigo]
            pendente = numero_qtd(item["pedida"] - item["recebida"])
            if qtd > pendente + 1e-9:
                raise ValueError(f"{codigo}: chegaram {_fmt(qtd)}, mas só faltam {_fmt(pendente)} neste pedido.")
            custo = _custo_informado(rec.get("custo"))
            custo = item["custo"] if custo is None else custo
            if custo < 0:
                raise ValueError(f"Custo inválido para {codigo}.")
            registrar_movimentacao(
                conn, codigo, ENTRADA, qtd, custo_unitario=custo,
                documento=str(nota_fiscal or "").strip() or numero_pedido(numero), fornecedor=fornecedor,
                responsavel=responsavel, motivo=f"Recebimento do pedido {numero_pedido(numero)}", usuario=usuario,
                almoxarifado=almoxarifado,
            )
            # Só soma se ninguém recebeu este item nesse meio-tempo (senão entraria em dobro no estoque).
            cursor = conn.execute(
                "UPDATE itens_pedido SET Qtd_Recebida = ?, Custo_Unitario = ? WHERE ID = ? AND Qtd_Recebida = ?",
                (numero_qtd(item["recebida"] + qtd), custo, item["id"], item["lido"]),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    f"{codigo}: outra pessoa registrou um recebimento deste pedido ao mesmo tempo. Abra de novo e confira."
                )
            item["lido"] = numero_qtd(item["recebida"] + qtd)
            item["recebida"] = numero_qtd(item["recebida"] + qtd)
            lancados += 1
            unidades = numero_qtd(unidades + qtd)
            valor += qtd * custo
        if not lancados:
            raise ValueError("Informe a quantidade que chegou de pelo menos uma peça.")
        completo = all(i["recebida"] >= i["pedida"] - 1e-9 for i in itens.values())
        novo_status = PED_RECEBIDO if completo else PED_PARCIAL
        _mudar_status(conn, id_pedido, status, novo_status, {"Concluido_Em": agora_iso() if completo else ""})
        conn.execute(
            "UPDATE pedidos_compra SET Enviado_Em = ? WHERE ID = ? AND COALESCE(Enviado_Em, '') = ''",
            (agora_iso(), id_pedido),
        )
        _evento_pedido(
            conn, id_pedido, "Mercadoria recebida",
            f"{lancados} item(ns), {_fmt(unidades)} unidade(s), R$ {valor:.2f}" + (f" · NF {nota_fiscal}" if nota_fiscal else "")
            + (" · pedido completo" if completo else " · ainda falta receber"),
            usuario,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": novo_status, "itens": lancados, "unidades": unidades, "valor": round(valor, 2)}


def em_pedido_por_peca():
    """Quantidade já pedida e ainda não recebida, por código (pedidos pendentes)."""
    df = ler_df(
        "SELECT upper(i.Codigo) AS Codigo, SUM(i.Qtd_Pedida - i.Qtd_Recebida) AS Pendente FROM itens_pedido i "
        "JOIN pedidos_compra p ON p.ID = i.ID_Pedido "
        f"WHERE p.Status IN ({', '.join('?' for _ in STATUS_PENDENTES)}) GROUP BY upper(i.Codigo)",
        STATUS_PENDENTES,
    )
    return {c: numero_qtd(q) for c, q in zip(df["Codigo"], pd.to_numeric(df["Pendente"], errors="coerce").fillna(0)) if q > 1e-9}


def historico_precos(codigo):
    """Entradas (compras) de uma peça: data, fornecedor, custo unitário, quantidade e documento."""
    df = ler_df(
        "SELECT Data_Hora, Fornecedor, Custo_Unitario, Quantidade, Documento FROM movimentacoes_estoque "
        "WHERE upper(Codigo) = ? AND Tipo = ? AND COALESCE(Estornado, 0) = 0 AND Custo_Unitario > 0 ORDER BY Data_Hora",
        (str(codigo).strip().upper(), ENTRADA),
    )
    df["Custo_Unitario"] = pd.to_numeric(df["Custo_Unitario"], errors="coerce").fillna(0.0)
    df["Quantidade"] = pd.to_numeric(df["Quantidade"], errors="coerce").fillna(0.0).astype(float).round(3)
    df["Data_Hora_dt"] = pd.to_datetime(df["Data_Hora"], errors="coerce")
    return df


def desempenho_fornecedores():
    """Prazo real de entrega e pontualidade por fornecedor (pedidos concluídos)."""
    pedidos = obter_pedidos(status=[PED_RECEBIDO])
    colunas = ["Fornecedor", "Pedidos", "Prazo_Medio_Dias", "No_Prazo_Percentual", "Valor_Comprado"]
    if pedidos.empty:
        return pd.DataFrame(columns=colunas)
    p = pedidos.copy()
    enviado = pd.to_datetime(p["Enviado_Em"], errors="coerce")
    concluido = pd.to_datetime(p["Concluido_Em"], errors="coerce")
    previsao = pd.to_datetime(p["Previsao_Entrega"], errors="coerce")
    p["Dias"] = (concluido - enviado).dt.total_seconds() / 86400
    p["No_Prazo"] = (previsao.isna()) | (concluido.dt.normalize() <= previsao)
    resumo = p.groupby("Fornecedor").agg(
        Pedidos=("ID", "count"), Prazo_Medio_Dias=("Dias", "mean"), No_Prazo_Percentual=("No_Prazo", "mean"),
        Valor_Comprado=("Valor_Total", "sum"),
    ).reset_index()
    resumo["Prazo_Medio_Dias"] = resumo["Prazo_Medio_Dias"].round(1)
    resumo["No_Prazo_Percentual"] = (100 * resumo["No_Prazo_Percentual"]).round(0)
    return resumo[colunas]


def resumo_banco():
    """Contagem de registros por tabela, para a tela 'Sobre'."""
    tabelas = {
        "Peças": "estoque_pecas", "Movimentações": "movimentacoes_estoque", "Fornecedores": "fornecedores",
        "Ordens de serviço": "registro_manutencao", "Máquinas": "lista_maquinas", "Pessoas": "lista_mecanicos",
        "Usuários": "usuarios", "Pedidos de compra": "pedidos_compra",
    }
    return {nome: int(ler_df(f"SELECT COUNT(1) AS n FROM {tabela}").loc[0, "n"]) for nome, tabela in tabelas.items()}


# ---------------------------------------------------------------------------
# Fornecedores
# ---------------------------------------------------------------------------

def obter_fornecedores():
    df = ler_df(
        "SELECT ID, Nome, COALESCE(CNPJ, '') AS CNPJ, COALESCE(Telefone, '') AS Telefone, COALESCE(Email, '') AS Email, "
        "COALESCE(Contato, '') AS Contato, COALESCE(Prazo_Entrega_Dias, 7) AS Prazo_Entrega_Dias, "
        "COALESCE(Observacoes, '') AS Observacoes FROM fornecedores ORDER BY Nome"
    )
    df["Prazo_Entrega_Dias"] = pd.to_numeric(df["Prazo_Entrega_Dias"], errors="coerce").fillna(7).astype(int)
    return df


def salvar_fornecedor(dados, id_fornecedor=None):
    nome = str(dados.get("Nome", "") or "").strip()
    if not nome:
        raise ValueError("Informe o nome do fornecedor.")
    valores = (
        nome,
        str(dados.get("CNPJ", "") or "").strip(),
        str(dados.get("Telefone", "") or "").strip(),
        str(dados.get("Email", "") or "").strip(),
        str(dados.get("Contato", "") or "").strip(),
        int(dados.get("Prazo_Entrega_Dias", 7) or 0),
        str(dados.get("Observacoes", "") or "").strip(),
    )
    conn = get_db_connection()
    try:
        repetido = conn.execute(
            "SELECT ID FROM fornecedores WHERE lower(Nome) = lower(?) AND ID <> ?", (nome, id_fornecedor or "")
        ).fetchone()
        if repetido:
            raise ValueError(f"Já existe um fornecedor chamado '{nome}'.")
        if id_fornecedor:
            antigo = conn.execute("SELECT Nome FROM fornecedores WHERE ID = ?", (id_fornecedor,)).fetchone()
            conn.execute(
                "UPDATE fornecedores SET Nome = ?, CNPJ = ?, Telefone = ?, Email = ?, Contato = ?, "
                "Prazo_Entrega_Dias = ?, Observacoes = ? WHERE ID = ?",
                (*valores, id_fornecedor),
            )
            # O nome novo vale em tudo: peças, pedidos e lançamentos antigos
            if antigo and antigo[0] != nome:
                for tabela in ("estoque_pecas", "pedidos_compra", "movimentacoes_estoque"):
                    conn.execute(f"UPDATE {tabela} SET Fornecedor = ? WHERE Fornecedor = ?", (nome, antigo[0]))
        else:
            conn.execute(
                "INSERT INTO fornecedores (ID, Nome, CNPJ, Telefone, Email, Contato, Prazo_Entrega_Dias, Observacoes, Criado_Em) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, *valores, agora_iso()),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def excluir_fornecedor(id_fornecedor):
    conn = get_db_connection()
    try:
        linha = conn.execute("SELECT Nome FROM fornecedores WHERE ID = ?", (id_fornecedor,)).fetchone()
        if linha:
            conn.execute("UPDATE estoque_pecas SET Fornecedor = '' WHERE Fornecedor = ?", (linha[0],))
        conn.execute("DELETE FROM fornecedores WHERE ID = ?", (id_fornecedor,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Funções usadas pela parte de oficina (O.S.)
# ---------------------------------------------------------------------------

# Pessoas do cadastro do RH. Dentro do RH, o integracao.py liga aqui uma função sem
# argumentos que devolve {"ativos": [...], "demitidos": [...]}; sozinho, fica None.
fonte_pessoas_rh = None


def _chave_pessoa(nome):
    texto = unicodedata.normalize("NFKD", str(nome or ""))
    return re.sub(r"[^A-Z0-9]", "", "".join(c for c in texto if not unicodedata.combining(c)).upper())


def mesclar_pessoas(rh, extras):
    """Funcionários ativos do RH + nomes da lista do módulo que não são do RH (terceiros).

    Quem está no RH aparece com o nome do RH (sem duplicar grafias diferentes) e quem foi
    demitido no RH sai da lista. O histórico guarda o nome como texto e não muda.
    """
    ativos = [str(n) for n in rh.get("ativos") or []]
    do_rh = {_chave_pessoa(n) for n in ativos} | {_chave_pessoa(n) for n in rh.get("demitidos") or []}
    terceiros = [str(n) for n in extras if _chave_pessoa(n) and _chave_pessoa(n) not in do_rh]
    return sorted(set(ativos) | set(terceiros), key=_chave_pessoa)


# Frota do Abastecimento. Dentro do RH, o integracao.py liga aqui uma função sem argumentos
# que devolve ["PLACA — MODELO", ...]; sozinho, fica None.
fonte_frota = None


# Última leitura de horímetro/km de cada placa no Abastecimento ({PLACA: {"horimetro", "data"}}).
fonte_horimetros = None


def horimetro_da_frota(maquina):
    """(leitura, "dd/mm/aaaa") do Abastecimento para uma máquina da frota ("PLACA — MODELO"), ou None."""
    if fonte_horimetros is None or not maquina:
        return None
    try:
        r = fonte_horimetros().get(str(maquina).split(" — ")[0].strip().upper())
    except Exception:  # Abastecimento indisponível
        return None
    return (r["horimetro"], r["data"]) if r else None


# Gastos lançados no Abastecimento por placa: (data_ini, data_fim) -> {PLACA: {"litros", "valor"}}.
fonte_gastos_frota = None


def _chave_maquina(maquina):
    """"ABC1234 — VOLVO" -> "ABC1234" (a placa liga a máquina ao Abastecimento); outros nomes ficam como estão."""
    return str(maquina or "").split(" — ")[0].strip().upper()


def custo_por_maquina(data_ini, data_fim):
    """Peças que saíram para cada máquina (saídas e O.S., sem estornos) + o lançado para a mesma
    placa no Abastecimento, de data_ini a data_fim (AAAA-MM-DD). Maior total primeiro."""
    movs = ler_df("SELECT Maquina, Valor_Total, Tipo, Estornado FROM movimentacoes_estoque "
                  "WHERE Data_Hora >= ? AND Data_Hora <= ?", (f"{data_ini} 00:00:00", f"{data_fim} 23:59:59"))
    nomes, pecas = {}, {}
    if not movs.empty:
        movs = movs[(pd.to_numeric(movs["Estornado"], errors="coerce").fillna(0) == 0)
                    & movs["Tipo"].isin([SAIDA, SAIDA_OS]) & (movs["Maquina"].fillna("").str.strip() != "")]
        for maquina, valor in movs.groupby("Maquina")["Valor_Total"].sum().items():
            k = _chave_maquina(maquina)
            nomes.setdefault(k, maquina)
            pecas[k] = pecas.get(k, 0.0) + abs(float(pd.to_numeric(valor, errors="coerce") or 0))
    gastos = {}
    if fonte_gastos_frota is not None:
        try:
            gastos = fonte_gastos_frota(str(data_ini), str(data_fim))
        except Exception:  # Abastecimento indisponível: mostra só as peças
            gastos = {}
        try:
            for rotulo in (fonte_frota() if fonte_frota else []):
                nomes.setdefault(_chave_maquina(rotulo), rotulo)
        except Exception:
            pass
    linhas = [{"Máquina": nomes.get(k, k), "Peças (R$)": pecas.get(k, 0.0),
               "Abastecimento (R$)": gastos.get(k, {}).get("valor", 0.0),
               "Litros": gastos.get(k, {}).get("litros", 0.0)}
              for k in set(pecas) | set(gastos)]
    df = pd.DataFrame(linhas, columns=["Máquina", "Peças (R$)", "Abastecimento (R$)", "Litros"])
    df["Total (R$)"] = df["Peças (R$)"] + df["Abastecimento (R$)"]
    return df.sort_values("Total (R$)", ascending=False, ignore_index=True)


def mesclar_frota(frota, maquinas):
    """Máquinas do módulo + veículos da frota do Abastecimento (sem repetir a mesma grafia).
    O histórico guarda o nome como texto e não muda."""
    vistos = {_chave_pessoa(m) for m in maquinas}
    da_frota = [str(v) for v in frota or [] if _chave_pessoa(v) and _chave_pessoa(v) not in vistos]
    return sorted(set(maquinas) | set(da_frota), key=_chave_pessoa)


def obter_lista(tipo):
    if tipo == "mecanicos":
        df = ler_df("SELECT Nome FROM lista_mecanicos ORDER BY Nome")
        extras = df["Nome"].astype(str).tolist()
        if fonte_pessoas_rh is None:
            return extras
        try:
            return mesclar_pessoas(fonte_pessoas_rh(), extras)
        except Exception:  # RH indisponível: segue só com a lista do módulo
            return extras
    elif tipo == "maquinas":
        df = ler_df("SELECT Maquina FROM lista_maquinas ORDER BY Maquina")
        maquinas = df["Maquina"].astype(str).tolist()
        if fonte_frota is None:
            return maquinas
        try:
            return mesclar_frota(fonte_frota(), maquinas)
        except Exception:  # Abastecimento indisponível: segue só com a lista do módulo
            return maquinas
    elif tipo == "destinos":
        df = ler_df("SELECT Nome FROM lista_destinos ORDER BY Nome")
        return df["Nome"].astype(str).tolist()
    return []


# Onde cada nome das listas aparece: renomear troca em tudo, inclusive nos lançamentos e O.S. antigos.
_USOS_DO_NOME = {
    "lista_maquinas": [("compatibilidade_pecas", "Maquina"), ("controle_pneus", "Maquina"), ("plano_revisoes", "Maquina"),
                       ("registro_manutencao", "Maquina"), ("movimentacoes_estoque", "Maquina")],
    "lista_mecanicos": [("registro_manutencao", "Mecanico"), ("movimentacoes_estoque", "Responsavel")],
    "lista_destinos": [("movimentacoes_estoque", "Destino")],
}
_COLUNA_LISTA = {"lista_maquinas": "Maquina", "lista_mecanicos": "Nome", "lista_destinos": "Nome"}


def renomear_item_lista(tabela, antigo, novo):
    """Renomeia máquina, pessoa ou fazenda/setor na lista e em todos os registros que usam o nome."""
    coluna = _COLUNA_LISTA[tabela]
    novo = str(novo or "").strip()
    if tabela == "lista_destinos":
        novo = re.sub(r"\s+", " ", novo).upper()
    if not novo:
        raise ValueError("Informe o nome.")
    if novo == antigo:
        return novo
    conn = get_db_connection()
    try:
        if conn.execute(f"SELECT 1 FROM {tabela} WHERE {coluna} = ?", (novo,)).fetchall():
            raise ValueError(f"Já existe '{novo}' na lista.")
        conn.execute(f"UPDATE {tabela} SET {coluna} = ? WHERE {coluna} = ?", (novo, antigo))
        for outra, col in _USOS_DO_NOME[tabela]:
            conn.execute(f"UPDATE OR REPLACE {outra} SET {col} = ? WHERE {col} = ?", (novo, antigo))
        if tabela == "lista_maquinas":  # horímetro e pneus seguem a máquina (senão as horas rodadas somem)
            conn.execute("UPDATE OR REPLACE historico_horimetros SET Maquina = ? WHERE Maquina = ?", (novo, antigo))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return novo


def adicionar_destino(nome):
    """Fazenda/setor de destino das saídas (lista usada nas telas)."""
    nome = re.sub(r"\s+", " ", str(nome or "")).strip().upper()
    if nome:
        executar_sql_escrita("INSERT OR IGNORE INTO lista_destinos (Nome) VALUES (?)", (nome,))
    return nome


def remover_destino(nome):
    executar_sql_escrita("DELETE FROM lista_destinos WHERE Nome = ?", (nome,))


def buscar_ultimo_fabricante_modelo(nome_peca):
    nome_busca = str(nome_peca or "").strip().lower()
    if not nome_busca:
        return "", ""

    df_est = ler_df(
        "SELECT Marca, Modelo_Medidas FROM estoque_pecas WHERE lower(Nome) = ? ORDER BY rowid DESC LIMIT 1",
        (nome_busca,),
    )
    if not df_est.empty:
        ultima = df_est.iloc[0]
        return str(ultima.get("Marca", "") or ""), str(ultima.get("Modelo_Medidas", "") or "")

    df_pec = ler_df(
        "SELECT Marca, Modelo_Medidas FROM pecas_utilizadas WHERE lower(Nome_Peca) = ? ORDER BY rowid DESC LIMIT 1",
        (nome_busca,),
    )
    if not df_pec.empty:
        ultima = df_pec.iloc[0]
        return str(ultima.get("Marca", "") or ""), str(ultima.get("Modelo_Medidas", "") or "")

    return "", ""


def atualizar_ultimo_horimetro(maquina, horimetro, conn=None):
    own_conn = conn is None
    if own_conn:
        conn = get_db_connection()

    conn.execute(
        "INSERT OR REPLACE INTO historico_horimetros (Maquina, Ultimo_Horimetro, Data_Atualizacao) VALUES (?, ?, ?)",
        (maquina, int(horimetro), agora_brasilia().strftime("%d/%m/%Y %H:%M:%S")),
    )

    if own_conn:
        conn.commit()
        conn.close()


def obter_estoque_item(chave):
    if not chave or not str(chave).strip():
        return None
    df = ler_df(
        _SELECT_PECAS + " WHERE upper(Codigo) = ? OR lower(Nome) = ? LIMIT 1",
        (str(chave).strip().upper(), str(chave).strip().lower()),
    )
    if df.empty:
        return None
    return df.iloc[0].to_dict()
