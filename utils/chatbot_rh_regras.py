# -*- coding: utf-8 -*-
"""
utils/chatbot_rh_regras.py — Chatbot RH: respostas por regra (sem IA)
Separado de utils/chatbot_rh.py. Chama os dados pelo módulo (_cr.nome): monkeypatch em
utils.chatbot_rh continua valendo.
"""
from __future__ import annotations

from datetime import date

try:
    from utils import chatbot_rh as _cr
except ImportError:
    import chatbot_rh as _cr


_PALAVRAS = {
    "banco_horas":       ["banco de horas", "saldo de horas", "horas extras", "banco hora",
                          "horas acumuladas", "compensar"],
    "ferias":            ["férias", "ferias", "descanso", "tirar folga", "dias de férias",
                          "próximas férias"],
    "escala":            ["escala", "minha escala", "folga", "trabalho quando", "meu turno",
                          "dias de trabalho"],
    "ponto":             ["ponto", "registros", "horas do mês", "batidas", "espelho de ponto",
                          "horas trabalhadas"],
    "dados":             ["meu cargo", "minha função", "equipe", "matrícula", "meu turno",
                          "admissão", "quando entrei"],
    "salario":           ["salário", "salario", "quanto ganho", "meu salário", "remuneração",
                          "histórico salarial", "aumento", "último reajuste"],
    "atestado":          ["atestado", "médico", "consulta", "licença médica", "afastamento",
                          "doença", "meu cid", "meus atestados"],
    "cid_analise":       ["padrão de cid", "análise de cid", "cid por setor", "cid por equipe",
                          "cid mais comum", "cid frequente", "doenças mais comuns",
                          "afastamentos por cid", "cid da equipe", "cid do setor",
                          "setor com mais atestados", "equipe com mais afastamentos",
                          "quais cid", "ranking de cid", "distribuição de cid",
                          "tendência de atestados", "analise cid", "analise de cid"],
    "ocorrencia":        ["ocorrência", "ocorrencia", "advertência", "advertencia", "suspensão",
                          "suspensao", "falta", "punição"],
    "aprovacao":         ["pedido", "solicitação", "solicitacao", "aprovação", "aprovacao",
                          "aprovações", "aprovacoes"],
    "saude":             ["exame", "aso", "curso", "treinamento", "nr-", "epi"],
    "alertas":           ["alerta", "urgente", "pendência", "pendencia", "vencid", "vencendo"],
    "ajuda":             ["ajuda", "help", "o que você sabe", "o que pode", "o que responde",
                          "menu", "opções"],
}


ATALHO_POR_INTENCAO: dict[str, str] = {
    "banco_horas": "Banco de Horas",
    "ferias":      "Férias",
    "escala":      "Escala",
    "ponto":       "Relatórios de Ponto",
    "dados":       "Ficha do Funcionário",
    "salario":     "Histórico Salarial",
    "atestado":    "Atestados",
    "cid_analise": "Atestados",
    "ocorrencia":  "Ocorrências",
    "aprovacao":   "Aprovações",
    "saude":       "Agenda de Exames",
    "alertas":     "Alertas",
}


def _detectar_intencao(pergunta: str) -> str:
    p = pergunta.lower()
    # Verifica cid_analise primeiro — frases compostas têm prioridade sobre "cid" simples
    # para evitar que "meu cid" (atestado pessoal) seja tratado como análise de setor
    for palavra in _PALAVRAS["cid_analise"]:
        if palavra in p:
            return "cid_analise"
    for intencao, palavras in _PALAVRAS.items():
        if intencao == "cid_analise":
            continue  # já verificado acima
        if any(w in p for w in palavras):
            return intencao
    return "geral"


def _resposta_regra(intencao: str, nome: str, nivel: str = "funcionario") -> str:
    hoje = date.today()

    if intencao == "banco_horas":
        saldo = _cr._saldo_banco_horas(nome)
        sinal = "+" if saldo >= 0 else ""
        sit   = "crédito" if saldo >= 0 else "débito"
        return (
            f"Seu **saldo atual de banco de horas** é de **{sinal}{saldo:.1f}h** ({sit}).\n\n"
            + (
                "Você tem horas para compensar como folga. Combine com seu gestor o melhor período."
                if saldo > 0 else
                "Você está com banco negativo — horas que precisarão ser repostas ou descontadas."
                if saldo < 0 else
                "Seu banco de horas está zerado."
            )
        )

    if intencao == "ferias":
        info = _cr._ferias_info(nome)
        if info["proximas"]:
            proxima = info["proximas"][0]
            ini = proxima["inicio"]
            fim = proxima["fim"]
            # Dias até o início
            try:
                dias_ate = (date.fromisoformat(ini) - hoje).days
            except Exception:
                dias_ate = None
            resposta = f"Suas próximas **férias agendadas** são de **{ini}** até **{fim}**."
            if dias_ate is not None and dias_ate >= 0:
                resposta += f"\n\nFaltam **{dias_ate} dias** para o início das suas férias."
            elif dias_ate is not None:
                resposta += "\n\nEssas férias já começaram!"
            return resposta
        else:
            return (
                "Não há férias agendadas para você no momento.\n\n"
                "Para agendar férias, fale com o RH ou com seu gestor."
            )

    if intencao == "escala":
        escala = _cr._escala_semana(nome)
        if not escala:
            return "Não encontrei registros de escala para esta semana. Consulte seu gestor."
        linhas = []
        dias_semana = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
        for e in escala:
            try:
                d = date.fromisoformat(e["data"])
                nome_dia = dias_semana[d.weekday()]
                status   = e["status"]
                obs      = f" ({e['obs']})" if e.get("obs") else ""
                linhas.append(f"- **{nome_dia} {d.strftime('%d/%m')}**: {status}{obs}")
            except Exception:
                linhas.append(f"- {e['data']}: {e['status']}")
        return "Sua **escala desta semana**:\n\n" + "\n".join(linhas)

    if intencao == "ponto":
        df = _cr._ponto_mes(nome)
        hoje_mes = f"{_cr._MESES_PT[hoje.month - 1]}/{hoje.year}"
        if df.empty:
            return f"Não encontrei registros de ponto para **{hoje_mes}** ainda."
        total_h = round(df["total_horas"].sum(), 2)
        dias = len(df)
        return (
            f"Em **{hoje_mes}** você tem **{dias} dias** registrados "
            f"com um total de **{total_h:.1f} horas** trabalhadas."
        )

    if intencao == "dados":
        d = _cr._dados_funcionario(nome)
        linhas = [
            f"- **Função:** {d.get('funcao') or d.get('cargo') or 'não informada'}",
            f"- **Equipe:** {d.get('equipe') or 'não informada'}",
            f"- **Turno:** {d.get('turno') or 'não informado'}",
            f"- **Tipo de escala:** {d.get('tipo_escala') or 'não informado'}",
            f"- **Admissão:** {d.get('data_admissao') or 'não informada'}",
            f"- **Matrícula:** {d.get('matricula') or 'não informada'}",
        ]
        return "Seus **dados cadastrais**:\n\n" + "\n".join(linhas)

    if intencao == "cid_analise":
        if nivel not in ("gestor", "admin"):
            # Colaborador redireciona para seus próprios atestados
            meus = _cr._meus_cids(nome)
            if not meus:
                return "Não há atestados com CID registrados para você."
            linhas = []
            for a in meus[:5]:
                desc = f" — {a['descricao']}" if a["descricao"] else ""
                linhas.append(
                    f"- **{a['data_inicio']}**: {a['dias']} dia(s), "
                    f"CID **{a['cid']}**{desc}"
                )
            return (
                "Seus **atestados com CID** registrados:\n\n"
                + "\n".join(linhas)
                + "\n\n_Para análise por setor, acesse com perfil de gestor._"
            )

        # Gestor: análise agregada
        dados = _cr._cid_agregado(meses=12)
        if dados["total_atestados"] == 0:
            return "Nenhum atestado registrado nos últimos 12 meses."

        linhas = [
            f"📊 **Análise de CID — últimos 12 meses**\n",
            f"- Total de atestados: **{dados['total_atestados']}**",
            f"- Total de dias de afastamento: **{dados['total_dias']}**",
            f"- Funcionários afetados: **{dados['funcionarios_afetados']}**\n",
            "**🏆 CIDs mais frequentes:**",
        ]
        for i, c in enumerate(dados["top_cids"][:5], 1):
            desc = f" — {c['descricao']}" if c["descricao"] else ""
            linhas.append(
                f"{i}. **{c['cid']}**{desc}: "
                f"{c['ocorrencias']} ocorrência(s), {c['dias']} dia(s) ({c['pct']}%)"
            )

        if dados["por_equipe"]:
            linhas.append("\n**📍 Por equipe (top 3):**")
            for eq in dados["por_equipe"][:3]:
                linhas.append(
                    f"- **{eq['equipe']}**: {eq['atestados']} atestado(s), "
                    f"{eq['dias']} dia(s), {eq['func_afetados']} funcionário(s)"
                )

        linhas.append(
            "\n_Use o painel **📊 Análise de CID** acima para filtros detalhados "
            "por equipe e período._"
        )
        return "\n".join(linhas)

    if intencao == "atestado":
        try:
            with _cr.get_connection() as conn:
                rows = conn.execute(
                    """SELECT data_inicio, data_fim, dias, tipo, cid
                    FROM atestados
                    WHERE nome_funcionario = ?
                    ORDER BY data_inicio DESC LIMIT 5""",
                    (nome,),
                ).fetchall()
            if not rows:
                return "Não encontrei atestados registrados para você nos últimos meses."
            total_dias = sum(r[2] or 0 for r in rows)
            linhas = []
            for r in rows:
                periodo = f"{r[0]}" + (f" a {r[1]}" if r[1] and r[1] != r[0] else "")
                cid_txt = f" (CID: {r[4]})" if r[4] else ""
                linhas.append(f"- **{periodo}**: {r[2] or '?'} dia(s) — {r[3] or 'Médico'}{cid_txt}")
            return (
                f"Seus **atestados registrados** ({total_dias} dia(s) no total):\n\n"
                + "\n".join(linhas)
                + "\n\n_Para entregar novos atestados, fale com o RH._"
            )
        except Exception as e:
            _cr.logger.warning("chatbot atestado: %s", e)
            return "Não consegui acessar os atestados agora. Tente mais tarde."

    if intencao == "salario":
        try:
            with _cr.get_connection() as conn:
                # Colunas corretas do historico_salarial:
                # salario_novo (valor após reajuste), data_reajuste, motivo
                rows = conn.execute(
                    """SELECT salario_novo, data_reajuste, motivo
                    FROM historico_salarial
                    WHERE nome_funcionario = ?
                    ORDER BY data_reajuste DESC LIMIT 3""",
                    (nome,),
                ).fetchall()
            if rows:
                atual = rows[0]
                linhas = [
                    f"- **{r[1]}**: {_cr.formatar_moeda(r[0])}" + (f" — _{r[2]}_" if r[2] else "")
                    for r in rows
                ]
                return (
                    f"Seu **salário atual** é de **{_cr.formatar_moeda(atual[0])}** "
                    f"(vigência: {atual[1]}).\n\n"
                    + ("**Histórico recente:**\n" + "\n".join(linhas) if len(rows) > 1 else "")
                )
            else:
                d = _cr._dados_funcionario(nome)
                sal = d.get("salario_base")
                if sal:
                    return f"Seu **salário base cadastrado** é de **{_cr.formatar_moeda(float(sal))}**."
                return "Não encontrei informações de salário. Consulte o RH."
        except Exception as e:
            _cr.logger.warning("chatbot salario: %s", e)
            return "Não consegui acessar os dados de salário agora. Tente mais tarde."

    if intencao == "ocorrencia":
        try:
            with _cr.get_connection() as conn:
                rows = conn.execute(
                    """SELECT tipo, data_ocorrencia, status, descricao
                    FROM ocorrencias
                    WHERE nome_funcionario = ?
                    ORDER BY data_ocorrencia DESC LIMIT 5""",
                    (nome,),
                ).fetchall()
            if not rows:
                return "✅ Não há ocorrências registradas para você."
            ativas = [r for r in rows if (r[2] or "").upper() == "ATIVO"]
            linhas = []
            for r in rows:
                status_emoji = "🔴" if (r[2] or "").upper() == "ATIVO" else "✅"
                linhas.append(
                    f"- {status_emoji} **{r[1]}** — {r[0]} "
                    f"({r[2] or 'sem status'})"
                )
            aviso = ""
            if ativas:
                aviso = f"\n\n⚠️ Você tem **{len(ativas)} ocorrência(s) ativa(s)**. Consulte seu gestor."
            return (
                f"Suas **ocorrências registradas** (últimas {len(rows)}):\n\n"
                + "\n".join(linhas) + aviso
            )
        except Exception as e:
            _cr.logger.warning("chatbot ocorrencia: %s", e)
            return "Não consegui acessar as ocorrências agora. Tente mais tarde."

    if intencao == "aprovacao":
        pedidos = _cr._pedidos_do_funcionario(nome)
        if not pedidos:
            return f"**{nome}** não tem pedidos registrados."
        rotulo = {"pendente": "⏳ pendente", "aprovado": "✅ aprovado", "rejeitado": "❌ negado"}
        linhas = [f"- {p['tipo'].replace('_', ' ')} — {rotulo.get(p['status'], p['status'])} "
                  f"(pedido em {str(p['criado_em'])[:10]})" for p in pedidos]
        return "Pedidos de **" + nome + "**:\n\n" + "\n".join(linhas)

    if intencao == "saude":
        s = _cr._saude_do_funcionario(nome)
        partes = []
        if s["exames_pendentes"]:
            partes.append("**Exames a fazer:**\n" + "\n".join(
                f"- {e['tipo_exame']} — previsto para {e['data_prevista']}" for e in s["exames_pendentes"]))
        if s["cursos_nr"]:
            partes.append("**Cursos NR:**\n" + "\n".join(
                f"- {c['nr_codigo']} {c['nr_nome'] or ''} — vence {c['data_vencimento'] or 'sem vencimento'}"
                for c in s["cursos_nr"]))
        if s["epis_em_uso"]:
            partes.append("**EPIs em uso:**\n" + "\n".join(
                f"- {e['epi']} — troca em {e['data_validade'] or 'sem validade'}" for e in s["epis_em_uso"]))
        return "\n\n".join(partes) if partes else f"Não há exames, cursos NR ou EPIs registrados para **{nome}**."

    if intencao == "alertas":
        meus = _cr._alertas_do_funcionario(nome)
        if not meus:
            return f"Nenhum alerta para **{nome}** no momento. A lista completa fica na tela **Alertas**."
        return f"Alertas de **{nome}**:\n\n" + "\n".join(
            f"- **{a['gravidade']}** · {a['mensagem']}" + (f" — 💡 {a['acao']}" if a["acao"] else "")
            for a in meus)

    if intencao == "ajuda":
        return (
            "Posso responder perguntas sobre:\n\n"
            "- 🕐 **Banco de horas** — saldo atual e situação\n"
            "- 🏖️ **Férias** — agendadas e próximas\n"
            "- 📋 **Escala** — sua escala desta semana\n"
            "- ✏️ **Ponto** — registros do mês atual\n"
            "- 👤 **Dados cadastrais** — cargo, equipe, admissão\n"
            "- 💰 **Salário** — valor atual e histórico de reajustes\n"
            "- 🏥 **Atestados** — atestados médicos registrados\n"
            "- ⚠️ **Ocorrências** — advertências e suspensões\n"
            "- 📨 **Pedidos** — férias, abono, documentos e a situação de cada um\n"
            "- 🦺 **Saúde e segurança** — exames, cursos NR e EPIs\n"
            "- 🔔 **Alertas** — o que está pendente ou vencendo\n\n"
            "Exemplos: *\"Qual meu saldo de banco de horas?\"*, "
            "*\"Tenho férias agendadas?\"*, *\"Meu último aumento foi quando?\"*"
        )

    return (
        "Não entendi completamente sua pergunta. Posso ajudar com:\n\n"
        "- Banco de horas, férias, escala, ponto e dados cadastrais.\n\n"
        "Tente reformular ou pergunte *\"ajuda\"* para ver o que posso responder."
    )
