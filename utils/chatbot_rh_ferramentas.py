# -*- coding: utf-8 -*-
"""
utils/chatbot_rh_ferramentas.py — Chatbot RH: ferramentas que a IA pode chamar (tool calling)
Separado de utils/chatbot_rh.py. Chama os dados pelo módulo (_cr.nome): monkeypatch em
utils.chatbot_rh continua valendo.
"""
from __future__ import annotations

import json
from datetime import date

try:
    from utils import chatbot_rh as _cr
except ImportError:
    import chatbot_rh as _cr


_TOOLS: list[dict] = [
    {
        "name": "query_funcionarios",
        "description": (
            "Retorna dados cadastrais de um funcionário: cargo, função, equipe, turno, "
            "tipo de escala, data de admissão, matrícula e salário base."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string", "description": "Nome completo do funcionário."}
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_ponto",
        "description": (
            "Retorna resumo dos registros de ponto de um funcionário num mês. "
            "Informe mes (1-12) e ano (ex: 2026). Retorna total de dias e horas."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
                "mes":  {"type": "integer", "description": "Mês (1-12). Padrão: mês atual."},
                "ano":  {"type": "integer", "description": "Ano ex: 2026. Padrão: ano atual."},
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_banco_horas",
        "description": "Retorna saldo atual de banco de horas de um funcionário (em horas).",
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"}
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_ferias",
        "description": (
            "Retorna férias agendadas (futuras) e data de admissão de um funcionário. "
            "Útil para perguntas sobre período aquisitivo e próximas férias."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"}
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_holerite",
        "description": (
            "Retorna dados do holerite/folha de pagamento de um funcionário num mês: "
            "salário bruto, descontos INSS, IRRF, VT, VA, líquido a receber e benefícios. "
            "Use quando o funcionário perguntar sobre salário, holerite, contracheque, "
            "pagamento, descontos ou vale."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
                "mes":  {"type": "integer", "description": "Mês (1-12). Padrão: mês atual."},
                "ano":  {"type": "integer", "description": "Ano ex: 2026. Padrão: ano atual."},
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_beneficios",
        "description": (
            "Retorna os benefícios ativos de um funcionário: Vale Transporte, Vale Alimentação/Refeição. "
            "Mostra valor e desconto aplicado. Use quando perguntarem sobre VT, VA, VR, vale, benefício."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_alertas",
        "description": (
            "Retorna alertas de compliance do funcionário: CNH vencida, cursos NR vencidos, "
            "EPIs vencidos e férias com período aquisitivo vencido."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"}
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_ocorrencias",
        "description": (
            "Retorna ocorrências/advertências recentes de um funcionário: tipo, gravidade, "
            "data e status. Use quando perguntarem sobre advertências, ocorrências, disciplina."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome":  {"type": "string"},
                "limit": {"type": "integer", "description": "Máximo de registros (padrão 5)."},
            },
            "required": ["nome"],
        },
    },
    {
        "name": "query_epi",
        "description": (
            "Retorna EPIs entregues e ativos de um funcionário: tipo, CA, data de entrega e validade. "
            "Use quando perguntarem sobre equipamento de proteção, EPI, capacete, bota, luva etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
            },
            "required": ["nome"],
        },
    },
]


def _executar_ferramenta(tool_name: str, tool_input: dict, nome_ctx: str, nivel: str) -> str:
    """Executa a ferramenta solicitada pela API e retorna resultado como JSON string."""
    nome = tool_input.get("nome", nome_ctx)
    hoje = date.today()

    if tool_name == "query_funcionarios":
        d = _cr._dados_funcionario(nome)
        if nivel not in ("gestor", "admin") and nome != nome_ctx:
            d.pop("salario_base", None)
        return json.dumps(d or {"erro": "Funcionário não encontrado."}, ensure_ascii=False)

    if tool_name == "query_ponto":
        mes = tool_input.get("mes") or hoje.month
        ano = tool_input.get("ano") or hoje.year
        df  = _cr._ponto_mes(nome, mes=mes, ano=ano)
        if df.empty:
            return json.dumps({"dias": 0, "total_horas": 0.0, "mes": f"{ano:04d}-{mes:02d}"})
        total_h = round(df["total_horas"].sum(), 2) if "total_horas" in df.columns else 0.0
        return json.dumps({
            "mes": f"{ano:04d}-{mes:02d}",
            "dias_registrados": len(df),
            "total_horas": total_h,
        })

    if tool_name == "query_banco_horas":
        saldo = _cr._saldo_banco_horas(nome)
        return json.dumps({
            "saldo_horas": saldo,
            "situacao": "crédito" if saldo >= 0 else "débito",
        })

    if tool_name == "query_ferias":
        info = _cr._ferias_info(nome)
        return json.dumps(info, ensure_ascii=False)

    if tool_name == "query_alertas":
        alertas: list[dict] = []
        try:
            with _cr.get_connection() as conn:
                # CNH vencida
                row = conn.execute(
                    "SELECT validade FROM cnh_funcionarios WHERE nome_funcionario=? ORDER BY validade DESC LIMIT 1",
                    (nome,),
                ).fetchone()
                if row and row[0] and row[0] < str(hoje):
                    alertas.append({"tipo": "CNH vencida", "data": row[0]})

                # NR vencidos
                nrs = conn.execute(
                    "SELECT nr_nome, data_vencimento FROM cursos_nr WHERE nome_funcionario=? AND ativo=1 AND data_vencimento < ?",
                    (nome, str(hoje)),
                ).fetchall()
                for nr in nrs:
                    alertas.append({"tipo": f"Curso NR vencido: {nr[0]}", "data": nr[1]})

                # Férias: período aquisitivo vencido (admissão + 12 meses sem férias tiradas)
                row_adm = conn.execute(
                    "SELECT data_admissao FROM funcionarios WHERE nome=?", (nome,)
                ).fetchone()
                if row_adm and row_adm[0]:
                    try:
                        from datetime import datetime as _dt
                        adm = _dt.strptime(row_adm[0][:10], "%Y-%m-%d").date()
                        anos = (hoje - adm).days // 365
                        if anos >= 1:
                            # verifica última férias tirada
                            ult = conn.execute(
                                "SELECT MAX(data_fim) FROM ferias WHERE nome_funcionario=?", (nome,)
                            ).fetchone()
                            ult_fim = ult[0] if ult and ult[0] else None
                            if not ult_fim or (hoje - date.fromisoformat(ult_fim)).days > 365:
                                alertas.append({"tipo": "Férias — período aquisitivo vencido"})
                    except Exception:
                        pass
        except Exception as e:
            _cr.logger.warning("query_alertas: %s", e)

        return json.dumps({"alertas": alertas, "total": len(alertas)}, ensure_ascii=False)

    if tool_name == "query_holerite":
        mes = tool_input.get("mes") or hoje.month
        ano = tool_input.get("ano") or hoje.year
        periodo = f"{ano:04d}-{mes:02d}"
        resultado: dict = {"mes": periodo, "funcionario": nome}
        try:
            with _cr.get_connection() as conn:
                # Tenta folha_mensal fechada
                row_fm = conn.execute(
                    "SELECT salario_base, proventos_json, descontos_json, liquido FROM folha_mensal WHERE funcionario=? AND mes=? AND ano=? LIMIT 1",
                    (nome, int(mes), int(ano)),
                ).fetchone()
                if row_fm:
                    import json as _json_fm
                    _prov = _json_fm.loads(row_fm[1] or "{}")
                    _desc = _json_fm.loads(row_fm[2] or "{}")
                    resultado.update({
                        "bruto":    round(_prov.get("total_proventos", row_fm[0]) or 0, 2),
                        "desconto": round(_desc.get("total_descontos", 0) or 0, 2),
                        "liquido":  round(row_fm[3] or 0, 2),
                        "inss":     round(_desc.get("inss", 0) or 0, 2),
                        "irrf":     round(_desc.get("irrf", 0) or 0, 2),
                        "fonte":    "folha_fechada",
                    })
                else:
                    # Fallback: salário cadastrado + estimativas
                    row_sal = conn.execute(
                        "SELECT COALESCE(salario_base,0), cargo FROM funcionarios WHERE nome=?", (nome,)
                    ).fetchone()
                    sal = float(row_sal[0] if row_sal else 0)
                    inss = _cr._calcular_inss(sal)
                    _irrf_r = _cr._calcular_irrf(sal, deducao_inss=inss)
                    irrf = _irrf_r["irrf"] if isinstance(_irrf_r, dict) else float(_irrf_r)
                    resultado.update({
                        "bruto":    round(sal, 2),
                        "inss":     round(inss, 2),
                        "irrf":     round(max(irrf, 0), 2),
                        "desconto": round(inss + max(irrf, 0), 2),
                        "liquido":  round(sal - inss - max(irrf, 0), 2),
                        "fonte":    "estimativa_salario",
                    })
        except Exception as e:
            _cr.logger.warning("query_holerite: %s", e)
        return json.dumps(resultado, ensure_ascii=False)

    if tool_name == "query_beneficios":
        try:
            with _cr.get_connection() as conn:
                rows = conn.execute(
                    """SELECT bt.nome, bt.tipo, bt.valor_dia, bf.dias_uteis_mes, bf.percentual_desc
                       FROM beneficio_funcionario bf
                       JOIN beneficios_tipos bt ON bt.id = bf.tipo_id
                       WHERE bf.funcionario=? AND bf.ativo=1 AND bt.ativo=1""",
                    (nome,),
                ).fetchall()
            if not rows:
                return json.dumps({"beneficios": [], "aviso": "Nenhum benefício cadastrado."})
            lista = []
            for r in rows:
                valor_total = round(r[2] * r[3], 2)
                lista.append({
                    "beneficio":   r[0],
                    "tipo":        r[1],
                    "valor_mes":   valor_total,
                    "dias":        r[3],
                })
            return json.dumps({"beneficios": lista}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"erro": str(e)})

    if tool_name == "query_ocorrencias":
        limit = int(tool_input.get("limit") or 5)
        try:
            with _cr.get_connection() as conn:
                rows = conn.execute(
                    """SELECT tipo, gravidade, data_ocorrencia, status, descricao
                    FROM ocorrencias WHERE nome_funcionario = ?
                    ORDER BY data_ocorrencia DESC LIMIT ?""",
                    (nome, limit),
                ).fetchall()
            if not rows:
                return json.dumps({"ocorrencias": [], "aviso": "Nenhuma ocorrência registrada."})
            lista = [
                {"tipo": r[0], "gravidade": r[1], "data": r[2],
                 "status": r[3], "descricao": (r[4] or "")[:120]}
                for r in rows
            ]
            return json.dumps({"ocorrencias": lista, "total": len(lista)}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"erro": str(e)})

    if tool_name == "query_epi":
        try:
            with _cr.get_connection() as conn:
                rows = conn.execute(
                    """SELECT ep.nome, ep.ca_numero, ee.data_entrega,
                              ee.data_validade, ee.quantidade
                    FROM entrega_epi ee
                    JOIN epis ep ON ep.id = ee.epi_id
                    WHERE ee.funcionario = ? AND ee.devolvido = 0
                    ORDER BY ee.data_entrega DESC""",
                    (nome,),
                ).fetchall()
            if not rows:
                return json.dumps({"epis": [], "aviso": "Nenhum EPI ativo registrado."})
            lista = [
                {"tipo": r[0], "ca": r[1], "entrega": r[2],
                 "vencimento": r[3], "qtd": r[4]}
                for r in rows
            ]
            vencidos = [e for e in lista if e["vencimento"] and e["vencimento"] < str(hoje)]
            return json.dumps({
                "epis": lista, "total": len(lista),
                "vencidos": len(vencidos),
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"erro": str(e)})

    return json.dumps({"erro": f"Ferramenta desconhecida: {tool_name}"})
