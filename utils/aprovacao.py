# -*- coding: utf-8 -*-
"""
utils/aprovacao.py — Fluxo de aprovação de solicitações RH
===========================================================
DB helpers + UI (aba_aprovacoes) em módulo único.

Tipos:
    ferias        — Período de férias
    hora_extra    — Autorização de hora extra
    abono_falta   — Abono de falta justificada
    troca_escala  — Troca de turno / escala
    documento     — Declaração / comprovante (entregue em PDF ao aprovar)
    ajuste_ponto  — Esqueci de bater / horário errado (ao aprovar grava no ponto e recalcula)
    correcao_cadastral — Correção de dado do cadastro

Ciclo: pendente → aprovado | rejeitado
Pedido de documento: ao aprovar, o documento (gerado preenchido por utils/documentos_rh.py
ou anexado pelo gestor) fica em solicitacoes_anexos e o funcionário baixa no Portal.
"""
from __future__ import annotations

import json
import logging
from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.ui_estilo import cabecalho_pagina, card_metrica, divisor_secao
except ImportError:
    from ui_estilo import cabecalho_pagina, card_metrica, divisor_secao

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

try:
    from utils.documentos_rh import DOCUMENTOS, GERAVEIS, DOC_RENDIMENTOS, gerar_documento
except ImportError:
    from documentos_rh import DOCUMENTOS, GERAVEIS, DOC_RENDIMENTOS, gerar_documento

try:
    from utils.db import _validar_identificador
except ImportError:
    from db import _validar_identificador

logger = logging.getLogger(__name__)

_ANEXO_MAX_MB = 5

# Correção cadastral: coluna do cadastro → rótulo. Ao aprovar, o valor novo é gravado no cadastro.
# Nome e CPF ficam de fora de propósito: mudam só pelo cadastro, conferindo o documento.
CAMPOS_CORRECAO: dict[str, str] = {
    "telefone": "Telefone",
    "endereco": "Endereço",
    "estado_civil": "Estado civil",
    "grau_instrucao": "Escolaridade",
    "rg": "RG",
    "rg_uf": "RG — UF",
    "pis": "PIS",
    "ctps": "CTPS — número",
    "ctps_serie": "CTPS — série",
    "ctps_uf": "CTPS — UF",
    "titulo_eleitor": "Título de eleitor",
    "zona_eleitoral": "Zona eleitoral",
    "secao_eleitoral": "Seção eleitoral",
    "banco_codigo": "Banco (código)",
    "agencia_banco": "Agência",
    "conta_banco": "Conta bancária",
    "dependentes_salario_familia": "Dependentes (salário-família)",
}

_TIPOS: dict[str, str] = {
    "ferias":       "🌴 Férias",
    "hora_extra":   "⏰ Hora Extra",
    "abono_falta":  "📋 Abono de Falta",
    "troca_escala": "🔄 Troca de Escala",
    "documento":    "📄 Documento",
    "correcao_cadastral": "✏️ Correção Cadastral",
    "ajuste_ponto": "🕓 Ajuste de Ponto",
}

_STATUS_LABEL: dict[str, str] = {
    "pendente":  "⏳ Pendente",
    "aprovado":  "✅ Aprovado",
    "rejeitado": "❌ Rejeitado",
}

_STATUS_COLOR: dict[str, str] = {
    "pendente":  "alerta",
    "aprovado":  "ok",
    "rejeitado": "perigo",
}


# ─── DB helpers ───────────────────────────────────────────────────────────────

def criar_solicitacao(
    tipo: str,
    funcionario: str,
    dados: dict,
    gestor: str | None = None,
) -> int:
    """Insere nova solicitação. Retorna o ID gerado."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO solicitacoes_aprovacao (tipo, funcionario, gestor, dados_json)
            VALUES (?, ?, ?, ?)
            """,
            (tipo, funcionario, gestor, json.dumps(dados, ensure_ascii=False)),
        )
        novo_id = cur.lastrowid or 0
    try:
        if _audit:
            _audit.registrar_criacao(
                "solicitacoes_aprovacao", novo_id,
                {"tipo": tipo, "funcionario": funcionario, "gestor": gestor, **dados},
            )
    except Exception:
        pass
    return novo_id


def listar_solicitacoes(
    status: str | None = None,
    funcionario: str | None = None,
    tipo: str | None = None,
    limite: int = 500,
) -> pd.DataFrame:
    """Retorna solicitações como DataFrame."""
    conds, params = [], []
    if status:
        conds.append("status = ?")
        params.append(status)
    if funcionario:
        conds.append("funcionario = ?")
        params.append(funcionario)
    if tipo:
        conds.append("tipo = ?")
        params.append(tipo)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    sql = f"SELECT * FROM solicitacoes_aprovacao {where} ORDER BY criado_em DESC LIMIT {int(limite)}"
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("listar_solicitacoes: %s", e)
        return pd.DataFrame()


def resolver_solicitacao(id_: int, novo_status: str, observacao: str = "") -> bool:
    """Aprova ou rejeita uma solicitação pendente. Retorna True em sucesso."""
    if novo_status not in ("aprovado", "rejeitado"):
        return False
    try:
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE solicitacoes_aprovacao
                SET status = ?,
                    observacao = ?,
                    resolvido_em = datetime('now','localtime')
                WHERE id = ? AND status = 'pendente'
                """,
                (novo_status, observacao, id_),
            )
        try:
            if _audit:
                _audit.registrar_edicao(
                    "solicitacoes_aprovacao", id_,
                    {"status": "pendente"},
                    {"status": novo_status, "observacao": observacao},
                )
        except Exception:
            pass
        return True
    except Exception as e:
        logger.error("resolver_solicitacao: %s", e)
        return False


def salvar_anexo(
    solicitacao_id: int,
    nome_arquivo: str,
    conteudo: bytes,
    mime: str = "application/pdf",
    origem: str = "gerado",
    usuario: str | None = None,
) -> None:
    """Grava (ou substitui) o documento entregue para a solicitação."""
    with get_connection() as conn:
        conn.execute("DELETE FROM solicitacoes_anexos WHERE solicitacao_id = ?", (int(solicitacao_id),))
        conn.execute(
            """INSERT INTO solicitacoes_anexos
                   (solicitacao_id, nome_arquivo, mime, conteudo, origem, criado_por)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (int(solicitacao_id), nome_arquivo, mime, bytes(conteudo), origem, usuario),
        )


def obter_anexo(solicitacao_id: int) -> dict | None:
    """Documento entregue: {nome_arquivo, mime, conteudo} ou None."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT nome_arquivo, mime, conteudo FROM solicitacoes_anexos WHERE solicitacao_id = ?",
                (int(solicitacao_id),),
            ).fetchone()
    except Exception as e:
        logger.error("obter_anexo: %s", e)
        return None
    if not row:
        return None
    return {"nome_arquivo": row[0], "mime": row[1], "conteudo": bytes(row[2])}


def ids_com_anexo(ids) -> set[int]:
    """Quais destas solicitações têm documento entregue (sem carregar os arquivos)."""
    ids = [int(i) for i in ids]
    if not ids:
        return set()
    try:
        with get_connection() as conn:
            marcas = ",".join("?" * len(ids))
            rows = conn.execute(
                f"SELECT solicitacao_id FROM solicitacoes_anexos WHERE solicitacao_id IN ({marcas})", ids
            ).fetchall()
        return {int(r[0]) for r in rows}
    except Exception as e:
        logger.error("ids_com_anexo: %s", e)
        return set()


def aprovar_com_documento(
    id_: int,
    nome_arquivo: str,
    conteudo: bytes,
    mime: str = "application/pdf",
    origem: str = "gerado",
    usuario: str | None = None,
    observacao: str = "",
) -> bool:
    """Grava o documento e aprova a solicitação. Sem documento gravado, não aprova."""
    try:
        salvar_anexo(id_, nome_arquivo, conteudo, mime, origem, usuario)
    except Exception as e:
        logger.error("aprovar_com_documento: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


def respostas_nao_vistas(funcionario: str) -> pd.DataFrame:
    """Pedidos do funcionário já aprovados/negados que ele ainda não viu no Portal."""
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT id, tipo, status, dados_json, observacao, resolvido_em
                   FROM solicitacoes_aprovacao
                   WHERE funcionario = ? AND status != 'pendente' AND COALESCE(visto_portal, 0) = 0
                   ORDER BY resolvido_em DESC""",
                conn, params=[funcionario],
            )
    except Exception as e:  # coluna ainda não migrada: sem avisos, sem erro
        logger.error("respostas_nao_vistas: %s", e)
        return pd.DataFrame()


def marcar_vistas(funcionario: str, ids) -> None:
    """Marca as respostas como vistas — só as do próprio funcionário."""
    ids = [int(i) for i in ids]
    if not ids:
        return
    marcas = ",".join("?" * len(ids))
    with get_connection() as conn:
        conn.execute(
            f"UPDATE solicitacoes_aprovacao SET visto_portal = 1 "
            f"WHERE funcionario = ? AND id IN ({marcas})",
            [funcionario, *ids],
        )


def valores_atuais(funcionario: str) -> dict:
    """Valores de hoje no cadastro para os campos corrigíveis que existem na tabela."""
    try:
        with get_connection() as conn:
            existentes = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            cols = [c for c in CAMPOS_CORRECAO if c in existentes]
            if not cols:
                return {}
            for c in cols:
                _validar_identificador(c, "valores_atuais")
            row = conn.execute(
                f"SELECT {', '.join(cols)} FROM funcionarios WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) LIMIT 1",
                (funcionario,),
            ).fetchone()
    except Exception as e:
        logger.error("valores_atuais: %s", e)
        return {}
    if not row:
        return {}
    return {c: ("" if v is None else str(v)) for c, v in zip(cols, row)}


def aplicar_correcoes(funcionario: str, correcoes: list[dict], usuario: str | None = None) -> None:
    """Grava no cadastro os valores novos (só campos de CAMPOS_CORRECAO). Levanta erro se falhar."""
    validas = [c for c in correcoes if c.get("campo") in CAMPOS_CORRECAO]
    if not validas:
        raise ValueError("Nenhum campo corrigível nesta solicitação.")
    with get_connection() as conn:
        existentes = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
        faltando = [c["campo"] for c in validas if c["campo"] not in existentes]
        if faltando:
            raise ValueError(f"Campo(s) inexistente(s) no cadastro: {', '.join(faltando)}")
        for c in validas:
            _validar_identificador(c["campo"], "aplicar_correcoes")
        sets = ", ".join(f"{c['campo']} = ?" for c in validas)
        cur = conn.execute(
            f"UPDATE funcionarios SET {sets} WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?))",
            [str(c.get("novo", "")).strip() for c in validas] + [funcionario],
        )
        if getattr(cur, "rowcount", 1) == 0:
            raise ValueError(f"Funcionário não encontrado: {funcionario}")
    try:
        if _audit:
            _audit.registrar_edicao(
                "funcionarios", 0,
                {c["campo"]: c.get("atual", "") for c in validas},
                {c["campo"]: c.get("novo", "") for c in validas},
                usuario,
            )
    except Exception:
        pass
    try:
        from utils.cache import invalidar
    except ImportError:
        try:
            from cache import invalidar
        except ImportError:
            invalidar = None
    if invalidar:
        try:
            invalidar("funcionarios")
        except Exception:
            pass


def aprovar_correcao(id_: int, funcionario: str, correcoes: list[dict],
                     usuario: str | None = None, observacao: str = "") -> bool:
    """Grava as correções no cadastro e aprova. Se a gravação falhar, a solicitação continua pendente."""
    try:
        aplicar_correcoes(funcionario, correcoes, usuario)
    except Exception as e:
        logger.error("aprovar_correcao: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


def formulario_correcoes(funcionario: str, prefixo: str) -> list[dict]:
    """Escolhe um ou mais campos e informa o valor correto. Devolve só o que mudou de verdade."""
    atuais = valores_atuais(funcionario)
    disponiveis = [c for c in CAMPOS_CORRECAO if c in atuais] or list(CAMPOS_CORRECAO)
    escolhidos = st.multiselect(
        "O que precisa corrigir?", disponiveis, format_func=lambda c: CAMPOS_CORRECAO[c],
        key=f"{prefixo}_campos", placeholder="Escolha um ou mais dados",
    )
    correcoes = []
    for campo in escolhidos:
        atual = atuais.get(campo, "")
        novo = st.text_input(
            f"{CAMPOS_CORRECAO[campo]} — valor correto",
            key=f"{prefixo}_novo_{campo}",
            help=f"Hoje no cadastro: {atual or '(vazio)'}",
            placeholder=f"Hoje: {atual}" if atual else "Hoje: (vazio)",
        )
        if novo.strip() and novo.strip() != atual.strip():
            correcoes.append({"campo": campo, "rotulo": CAMPOS_CORRECAO[campo],
                              "atual": atual, "novo": novo.strip()})
    return correcoes


def limpar_formulario(prefixos: tuple[str, ...], mensagem: str) -> None:
    """Pede para esvaziar os campos (chaves que começam com os prefixos) e guarda a mensagem de
    sucesso para depois do rerun — sem isso a observação continuava escrita depois de enviar.
    A limpeza é feita por mostrar_aviso_envio(), ANTES de os campos serem desenhados."""
    st.session_state["_limpar_campos"] = tuple(prefixos)
    st.session_state["_aviso_envio"] = mensagem
    st.rerun()


def mostrar_aviso_envio() -> None:
    """Esvazia os campos pedidos por limpar_formulario() e mostra (uma vez) a confirmação.
    Chamar no topo do formulário, antes dos widgets: só apagar a chave não basta (o navegador
    devolve o texto antigo); atribuir o valor vazio antes do widget existir, sim."""
    prefixos = st.session_state.pop("_limpar_campos", None)
    if prefixos:
        for chave in [k for k in list(st.session_state.keys()) if str(k).startswith(prefixos)]:
            valor = st.session_state[chave]
            if isinstance(valor, str):
                st.session_state[chave] = ""
            elif isinstance(valor, list):
                st.session_state[chave] = []
            elif isinstance(valor, date):
                st.session_state[chave] = date.today()
            else:
                del st.session_state[chave]
    msg = st.session_state.pop("_aviso_envio", None)
    if msg:
        st.success(msg)


# ─── Ajuste de ponto ─────────────────────────────────────────────────────────

HORARIOS_PONTO: tuple[tuple[str, str], ...] = (
    ("entrada", "Entrada"), ("almoco_ida", "Saída p/ almoço"),
    ("almoco_retorno", "Volta do almoço"), ("saida", "Saída"),
)


def _hora_ok(valor: str) -> bool:
    import re
    return not valor or bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", valor))


def batidas_do_dia(funcionario: str, data_iso: str) -> dict:
    """Horários gravados no ponto daquele dia ({campo: 'HH:MM' ou ''})."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT entrada, almoco_ida, almoco_retorno, saida FROM registros "
                "WHERE UPPER(TRIM(nome)) = UPPER(TRIM(?)) AND data = ? LIMIT 1",
                (funcionario, data_iso),
            ).fetchone()
    except Exception as e:
        logger.error("batidas_do_dia: %s", e)
        row = None
    return {c: (str(row[i])[:5] if row and row[i] else "") for i, (c, _) in enumerate(HORARIOS_PONTO)}


def formulario_ajuste_ponto(funcionario: str, prefixo: str) -> dict | None:
    """Dia + horários corretos (já preenchidos com o que está no ponto) + motivo.
    Devolve os dados do pedido, ou None se faltar algo (mostrando o erro)."""
    dia = st.date_input("Dia do ajuste", value=date.today(), max_value=date.today(),
                        format="DD/MM/YYYY", key=f"{prefixo}_dia")
    data_iso = dia.isoformat()
    atual = batidas_do_dia(funcionario, data_iso)
    st.caption("No ponto hoje: " + " · ".join(f"{rot} {atual[c] or '—'}" for c, rot in HORARIOS_PONTO))
    cols = st.columns(2)
    novos = {}
    for i, (campo, rotulo) in enumerate(HORARIOS_PONTO):
        with cols[i % 2]:
            novos[campo] = st.text_input(rotulo, value=atual[campo], placeholder="HH:MM", max_chars=5,
                                         key=f"{prefixo}_{campo}_{data_iso}").strip()
    motivo = st.text_input("Motivo", placeholder="Ex.: esqueci de bater a saída",
                           key=f"{prefixo}_motivo")
    return {"data": data_iso, "atual": atual, "horarios": novos, "motivo": motivo.strip()}


def validar_ajuste_ponto(dados: dict) -> str:
    """'' se o pedido está ok; senão a mensagem do problema."""
    novos, atual = dados.get("horarios") or {}, dados.get("atual") or {}
    ruins = [rot for c, rot in HORARIOS_PONTO if not _hora_ok(novos.get(c, ""))]
    if ruins:
        return f"Use o formato HH:MM em: {', '.join(ruins)}."
    if not (novos.get("entrada") and novos.get("saida")):
        return "Informe ao menos a entrada e a saída do dia."
    if all(novos.get(c, "") == atual.get(c, "") for c, _ in HORARIOS_PONTO):
        return "Nenhum horário mudou."
    if not dados.get("motivo"):
        return "Informe o motivo do ajuste."
    return ""


def aplicar_ajuste_ponto(funcionario: str, dados: dict) -> dict:
    """Grava os horários no ponto (registros e registros_ponto) e recalcula as horas do dia.
    Levanta erro se não conseguir; devolve as horas recalculadas."""
    erro = validar_ajuste_ponto({**dados, "motivo": dados.get("motivo") or "-"})
    if erro and erro != "Nenhum horário mudou.":
        raise ValueError(erro)
    try:
        from utils.db_registros import inserir_registro
        from utils.calculos_lote import recalcular_horas_dia
    except ImportError:
        from db_registros import inserir_registro
        from calculos_lote import recalcular_horas_dia
    horarios = {c: (dados["horarios"].get(c) or None) for c, _ in HORARIOS_PONTO}
    with get_connection() as conn:
        if not inserir_registro(conn, {"nome": funcionario, "data": dados["data"], **horarios}):
            raise ValueError("Não foi possível gravar os horários no ponto.")
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM registros WHERE nome = ? AND data = ?",
                           (funcionario, dados["data"])).fetchone()
    if not row:
        raise ValueError("Registro de ponto não encontrado depois de gravar.")
    horas = recalcular_horas_dia(int(row[0]))
    if horas is None:
        raise ValueError("Não foi possível recalcular as horas do dia.")
    try:
        from utils.cache import invalidar
    except ImportError:
        try:
            from cache import invalidar
        except ImportError:
            invalidar = None
    if invalidar:
        try:
            invalidar("registros")
        except Exception:
            pass
    return horas


def aprovar_ajuste_ponto(id_: int, funcionario: str, dados: dict, observacao: str = "") -> bool:
    """Grava o ajuste no ponto, recalcula e aprova. Se a gravação falhar, continua pendente."""
    try:
        aplicar_ajuste_ponto(funcionario, dados)
    except Exception as e:
        logger.error("aprovar_ajuste_ponto: %s", e)
        return False
    return resolver_solicitacao(id_, "aprovado", observacao)


def correcoes_da_solicitacao(dados: dict) -> list[dict]:
    """Lista de correções do pedido (formato novo) ou [] (pedido antigo, de um campo em texto livre)."""
    return [c for c in dados.get("correcoes") or [] if isinstance(c, dict)]


def _contar_pendentes() -> int:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM solicitacoes_aprovacao WHERE status = 'pendente'"
            ).fetchone()
            return row[0] if row else 0
    except Exception:
        return 0


# ─── UI ───────────────────────────────────────────────────────────────────────

def _secao_nova_solicitacao(usuario: str) -> None:
    with st.container(border=True):
        st.markdown("#### 📝 Nova Solicitação")
        mostrar_aviso_envio()
        nomes = listar_nomes_funcionarios_ativos()
        if not nomes:
            st.info("Nenhum funcionário ativo encontrado.")
            return

        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox(
                "Funcionário", nomes,
                index=nomes.index(usuario) if usuario in nomes else 0,
                key="aprov_func",
            )
        with c2:
            tipo_key = st.selectbox(
                "Tipo de solicitação",
                list(_TIPOS.keys()),
                format_func=lambda k: _TIPOS[k],
                key="aprov_tipo",
            )

        dados: dict = {}

        if tipo_key == "ferias":
            c3, c4 = st.columns(2)
            with c3:
                dados["inicio"] = str(st.date_input("Início", value=date.today(), key="aprov_ferias_ini"))
            with c4:
                dados["fim"] = str(st.date_input("Fim", value=date.today(), key="aprov_ferias_fim"))
            dados["dias"] = (
                (date.fromisoformat(dados["fim"]) - date.fromisoformat(dados["inicio"])).days + 1
            )

        elif tipo_key == "hora_extra":
            c3, c4 = st.columns(2)
            with c3:
                dados["data"] = str(st.date_input("Data", value=date.today(), key="aprov_he_data"))
            with c4:
                dados["horas"] = st.number_input("Horas extras", min_value=0.5, max_value=12.0,
                                                  value=1.0, step=0.5, key="aprov_he_h")

        elif tipo_key == "abono_falta":
            dados["data"] = str(st.date_input("Data da falta", value=date.today(), key="aprov_ab_data"))
            dados["motivo"] = st.text_input("Motivo", key="aprov_ab_motivo")

        elif tipo_key == "troca_escala":
            c3, c4 = st.columns(2)
            with c3:
                dados["data_original"] = str(st.date_input("Data original", key="aprov_te_orig"))
            with c4:
                dados["data_nova"] = str(st.date_input("Nova data", key="aprov_te_nova"))
            dados["substituto"] = st.text_input("Substituto (opcional)", key="aprov_te_sub")

        elif tipo_key == "documento":
            dados["documento"] = st.selectbox("Documento desejado", DOCUMENTOS, key="aprov_doc_tipo")

        elif tipo_key == "correcao_cadastral":
            dados["correcoes"] = formulario_correcoes(func, "aprov_cc")

        elif tipo_key == "ajuste_ponto":
            dados.update(formulario_ajuste_ponto(func, "aprov_ap"))

        observacao = st.text_area("Observação (opcional)", height=68, key="aprov_obs")
        if observacao:
            dados["observacao_solicitante"] = observacao

        if st.button("📤 Enviar Solicitação", type="primary", width="stretch",
                     key="aprov_btn_enviar"):
            if tipo_key == "correcao_cadastral" and not dados.get("correcoes"):
                st.error("Informe ao menos um valor correto diferente do atual.")
                return
            if tipo_key == "ajuste_ponto" and validar_ajuste_ponto(dados):
                st.error(validar_ajuste_ponto(dados))
                return
            try:
                novo_id = criar_solicitacao(tipo_key, func, dados)
            except Exception as e:
                _exibir_erro(e, "enviar a solicitação")
                return
            limpar_formulario(("aprov_obs", "aprov_ab_motivo", "aprov_te_sub", "aprov_cc_", "aprov_ap_motivo"),
                              f"✅ Solicitação #{novo_id} enviada. Aguardando aprovação do gestor.")


def _secao_pendentes(is_gestor: bool) -> None:
    df = listar_solicitacoes(status="pendente")
    n = len(df)

    with st.container(border=True):
        st.markdown(f"#### ⏳ Pendentes ({n})")
        if df.empty:
            st.success("Nenhuma solicitação pendente.")
            return

        for _, row in df.iterrows():
            dados = json.loads(row.get("dados_json") or "{}")
            tipo_label = _TIPOS.get(row["tipo"], row["tipo"])
            with st.expander(
                f"{tipo_label} — **{row['funcionario']}** · {row['criado_em'][:10]}",
                expanded=False,
            ):
                # Detalhes da solicitação
                if row["tipo"] == "ferias":
                    st.write(f"**Período:** {dados.get('inicio')} → {dados.get('fim')} "
                             f"({dados.get('dias', '?')} dias)")
                elif row["tipo"] == "hora_extra":
                    st.write(f"**Data:** {dados.get('data')} · **Horas:** {dados.get('horas')}")
                elif row["tipo"] == "abono_falta":
                    st.write(f"**Data:** {dados.get('data')} · **Motivo:** {dados.get('motivo', '—')}")
                elif row["tipo"] == "troca_escala":
                    st.write(f"**De:** {dados.get('data_original')} → **Para:** {dados.get('data_nova')}")
                    if dados.get("substituto"):
                        st.write(f"**Substituto:** {dados['substituto']}")
                elif row["tipo"] == "documento":
                    st.write(f"**Documento:** {dados.get('documento', '—')}")
                    if dados.get("motivo"):
                        st.write(f"**Observação:** {dados['motivo']}")
                elif row["tipo"] == "ajuste_ponto":
                    _dia = dados.get("data", "")
                    st.write(f"**Dia:** {_dia[8:10]}/{_dia[5:7]}/{_dia[:4]}" if len(_dia) == 10 else f"**Dia:** {_dia}")
                    for _c, _rot in HORARIOS_PONTO:
                        _a = (dados.get("atual") or {}).get(_c, "") or "—"
                        _n = (dados.get("horarios") or {}).get(_c, "") or "—"
                        st.write(f"{_rot}: {_a} → **{_n}**" if _a != _n else f"{_rot}: {_n}")
                    if dados.get("motivo"):
                        st.write(f"**Motivo:** {dados['motivo']}")
                elif row["tipo"] == "correcao_cadastral":
                    _corr = correcoes_da_solicitacao(dados)
                    for c in _corr:
                        st.write(f"**{c.get('rotulo') or c.get('campo')}:** {c.get('atual') or '(vazio)'} "
                                 f"→ **{c.get('novo')}**")
                    if not _corr:  # pedido antigo (texto livre): corrigir à mão no cadastro
                        st.write(f"**Campo:** {dados.get('campo', '—')} · "
                                 f"**Valor correto:** {dados.get('valor_correto', '—')}")
                        if is_gestor:
                            st.caption("Pedido antigo: aprovar não altera o cadastro — corrija em Funcionários.")
                if dados.get("observacao_solicitante"):
                    st.caption(f"💬 {dados['observacao_solicitante']}")

                if is_gestor and row["tipo"] == "documento":
                    _acoes_documento(row, dados)
                elif is_gestor and row["tipo"] == "correcao_cadastral" and correcoes_da_solicitacao(dados):
                    _acoes_correcao(row, dados)
                elif is_gestor and row["tipo"] == "ajuste_ponto" and dados.get("horarios"):
                    _acoes_ajuste_ponto(row, dados)
                elif is_gestor:
                    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{row['id']}")
                    c_ap, c_rej = st.columns(2)
                    with c_ap:
                        if st.button("✅ Aprovar", key=f"aprov_ok_{row['id']}",
                                     type="primary", width="stretch"):
                            if resolver_solicitacao(int(row["id"]), "aprovado", obs):
                                st.success("Aprovado.")
                                st.rerun()
                    with c_rej:
                        if st.button("❌ Rejeitar", key=f"aprov_rej_{row['id']}",
                                     width="stretch"):
                            if resolver_solicitacao(int(row["id"]), "rejeitado", obs):
                                st.warning("Rejeitado.")
                                st.rerun()
                else:
                    st.info("Aguardando decisão do gestor.")


def _acoes_documento(row, dados: dict) -> None:
    """Gestor: confere a prévia do documento gerado (ou anexa um arquivo) e aprova enviando-o."""
    sid = int(row["id"])
    doc = dados.get("documento", "")
    geravel = doc in GERAVEIS
    ano = None
    if doc == DOC_RENDIMENTOS:
        ano = int(st.number_input("Ano-calendário", min_value=2000, max_value=date.today().year,
                                  value=date.today().year - 1, step=1, key=f"aprov_doc_ano_{sid}"))

    if geravel:
        st.caption("O documento é gerado já preenchido com o cadastro. Se preferir, anexe uma versão "
                   "assinada — ela substitui a gerada.")
    else:
        st.caption("Este documento não tem modelo: anexe o arquivo para aprovar.")
    arquivo = st.file_uploader(
        "Anexar arquivo (opcional)" if geravel else "Anexar o documento",
        type=["pdf", "png", "jpg", "jpeg"], key=f"aprov_doc_arq_{sid}",
    )

    _chave_prev = f"_aprov_prev_{sid}"
    if geravel and arquivo is None:
        if st.button("👁️ Gerar prévia", key=f"aprov_doc_prev_{sid}"):
            try:
                st.session_state[_chave_prev] = gerar_documento(doc, row["funcionario"], ano)
            except Exception as e:
                _exibir_erro(e, "gerar o documento")
            if not st.session_state.get(_chave_prev):
                st.warning("Não há dados para gerar este documento. Anexe o arquivo.")
        _prev = st.session_state.get(_chave_prev)
        if _prev:
            st.download_button("⬇️ Baixar prévia", data=_prev[0], file_name=_prev[1],
                               mime="application/pdf", key=f"aprov_doc_baixar_prev_{sid}")

    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e enviar documento", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch", disabled=not (geravel or arquivo is not None)):
            if arquivo is not None:
                if arquivo.size > _ANEXO_MAX_MB * 1024 * 1024:
                    st.error(f"Arquivo maior que {_ANEXO_MAX_MB} MB.")
                    return
                entrega = (arquivo.name, arquivo.getvalue(), arquivo.type or "application/pdf", "anexado")
            else:
                try:
                    gerado = gerar_documento(doc, row["funcionario"], ano)
                except Exception as e:
                    _exibir_erro(e, "gerar o documento")
                    return
                if not gerado:
                    st.error("Não há dados para gerar este documento. Anexe o arquivo.")
                    return
                entrega = (gerado[1], gerado[0], "application/pdf", "gerado")
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            nome_arq, conteudo, mime, origem = entrega
            if aprovar_com_documento(sid, nome_arq, conteudo, mime, origem, usuario_logado(), obs):
                st.session_state.pop(_chave_prev, None)
                st.success("Aprovado. O documento já está no Portal do Colaborador.")
                st.rerun()
            else:
                st.error("Não foi possível gravar o documento. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_ajuste_ponto(row, dados: dict) -> None:
    """Gestor: aprovar grava os horários no ponto do dia e recalcula as horas."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os horários são gravados no ponto do dia e as horas são recalculadas.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e ajustar ponto", key=f"aprov_ok_{sid}", type="primary", width="stretch"):
            if aprovar_ajuste_ponto(sid, row["funcionario"], dados, obs):
                st.success("Aprovado. O ponto foi ajustado e recalculado.")
                st.rerun()
            else:
                st.error("Não foi possível ajustar o ponto. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _acoes_correcao(row, dados: dict) -> None:
    """Gestor: aprovar grava os valores novos no cadastro; rejeitar não muda nada."""
    sid = int(row["id"])
    st.caption("Ao aprovar, os valores novos são gravados no cadastro do funcionário.")
    obs = st.text_input("Observação (opcional)", key=f"aprov_obs_{sid}")
    c_ap, c_rej = st.columns(2)
    with c_ap:
        if st.button("✅ Aprovar e atualizar cadastro", key=f"aprov_ok_{sid}", type="primary",
                     width="stretch"):
            try:
                from utils.auth import usuario_logado
            except ImportError:
                from auth import usuario_logado
            if aprovar_correcao(sid, row["funcionario"], correcoes_da_solicitacao(dados),
                                usuario_logado(), obs):
                st.success("Aprovado. O cadastro foi atualizado.")
                st.rerun()
            else:
                st.error("Não foi possível atualizar o cadastro. A solicitação continua pendente.")
    with c_rej:
        if st.button("❌ Rejeitar", key=f"aprov_rej_{sid}", width="stretch"):
            if resolver_solicitacao(sid, "rejeitado", obs):
                st.warning("Rejeitado.")
                st.rerun()


def _secao_historico(usuario: str, is_gestor: bool) -> None:
    df = listar_solicitacoes() if is_gestor else listar_solicitacoes(funcionario=usuario)
    df = df[df["status"] != "pendente"] if not df.empty else df

    with st.container(border=True):
        st.markdown("#### 📜 Histórico")

        if df.empty:
            st.info("Nenhuma solicitação resolvida.")
            return

        # Filtros rápidos
        c1, c2 = st.columns(2)
        with c1:
            filtro_status = st.selectbox(
                "Status", ["Todos", "aprovado", "rejeitado"],
                format_func=lambda s: _STATUS_LABEL.get(s, s.capitalize()),
                key="hist_status_fil",
            )
        with c2:
            filtro_tipo = st.selectbox(
                "Tipo", ["Todos"] + list(_TIPOS.keys()),
                format_func=lambda k: _TIPOS.get(k, k.capitalize()),
                key="hist_tipo_fil",
            )

        if filtro_status != "Todos":
            df = df[df["status"] == filtro_status]
        if filtro_tipo != "Todos":
            df = df[df["tipo"] == filtro_tipo]

        if df.empty:
            st.info("Nenhum resultado para os filtros selecionados.")
            return

        colunas = {
            "id": "ID", "tipo": "Tipo", "funcionario": "Funcionário",
            "status": "Status", "criado_em": "Criado em", "resolvido_em": "Resolvido em",
            "observacao": "Obs. Gestor",
        }
        df_exib = df[[c for c in colunas if c in df.columns]].rename(columns=colunas)
        df_exib["Tipo"] = df_exib["Tipo"].map(lambda k: _TIPOS.get(k, k))
        df_exib["Status"] = df_exib["Status"].map(lambda s: _STATUS_LABEL.get(s, s))
        st.dataframe(df_exib, width="stretch", hide_index=True)

        _com_doc = sorted(ids_com_anexo(df["id"]), reverse=True)
        if _com_doc:
            _rotulo = {int(r["id"]): f"#{int(r['id'])} — {r['funcionario']} · "
                                     f"{json.loads(r.get('dados_json') or '{}').get('documento', 'Documento')}"
                       for _, r in df.iterrows()}
            c_doc, c_bx = st.columns([3, 1], vertical_alignment="bottom")
            with c_doc:
                _sel = st.selectbox("Documento entregue", _com_doc,
                                    format_func=lambda i: _rotulo.get(i, f"#{i}"), key="aprov_hist_doc")
            _anexo = obter_anexo(_sel) if _sel else None
            with c_bx:
                if _anexo:
                    st.download_button("⬇️ Baixar", data=_anexo["conteudo"], file_name=_anexo["nome_arquivo"],
                                       mime=_anexo["mime"], width="stretch", key="aprov_hist_doc_baixar")

        # Exportar
        try:
            from utils.export_utils import botoes_exportar
        except ImportError:
            from export_utils import botoes_exportar
        botoes_exportar(
            df_exib, nome="historico_aprovacoes", key_prefix="aprov_hist",
            titulo_pdf="Histórico de Aprovações",
        )


def aba_aprovacoes() -> None:
    """Aba principal do fluxo de aprovação."""
    cabecalho_pagina(
        "Fluxo de Aprovação",
        subtitulo="Solicitações de férias, hora extra, abono, troca de escala e documentos",
        icone="✅",
    )

    try:
        from utils.auth import usuario_logado, nivel_acesso
    except ImportError:
        try:
            from auth import usuario_logado, nivel_acesso
        except ImportError:
            usuario_logado = lambda: "Usuário"
            nivel_acesso = lambda: "operador"

    usuario = usuario_logado()
    is_gestor = nivel_acesso() == "gestor"

    # Métricas rápidas
    n_pend = _contar_pendentes()
    try:
        df_total = listar_solicitacoes()
        n_aprov = len(df_total[df_total["status"] == "aprovado"]) if not df_total.empty else 0
        n_rej = len(df_total[df_total["status"] == "rejeitado"]) if not df_total.empty else 0
    except Exception:
        n_aprov = n_rej = 0

    c1, c2, c3 = st.columns(3)
    with c1:
        card_metrica("Pendentes", str(n_pend), icone="⏳",
                     status="alerta" if n_pend > 0 else "ok")
    with c2:
        card_metrica("Aprovadas", str(n_aprov), icone="✅", status="ok")
    with c3:
        card_metrica("Rejeitadas", str(n_rej), icone="❌",
                     status="perigo" if n_rej > 0 else "")

    divisor_secao()

    tab_nova, tab_pend, tab_hist = st.tabs([
        "📝 Nova Solicitação", "⏳ Pendentes", "📜 Histórico",
    ])
    with tab_nova:
        _secao_nova_solicitacao(usuario)
    with tab_pend:
        _secao_pendentes(is_gestor)
    with tab_hist:
        _secao_historico(usuario, is_gestor)
