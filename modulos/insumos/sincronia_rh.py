"""Funcionários do Insumos ligados ao cadastro do RH (só leitura do RH; grava no banco do Insumos).

Dentro do RH, o integracao.py preenche os ganchos abaixo; sozinho, o módulo funciona como antes.
  • fonte_pessoas() -> {"ativos": [...], "demitidos": [...]}
  • fonte_nr31(nome) -> ("ok" | "vence" | "vencido" | "sem", vencimento)

Primeira vez: o administrador confere o relatório (Cadastros › Funcionários), liga os nomes
parecidos e confirma. Depois disso, a cada entrada no módulo, quem foi admitido no RH entra na
lista, quem foi demitido sai (fica inativo) e quem voltou é reativado — o histórico não muda.
Nomes que não existem no RH (terceiros) continuam como estão.
"""
from __future__ import annotations

import difflib

import streamlit as st

from . import db
from .utils import chave

fonte_pessoas = None
fonte_nr31 = None

CHAVE_CONFIRMADO = "rh_pessoas_confirmado"


def _funcionarios() -> list[dict]:
    df = db.funcionarios(False)
    return [{"id": int(r["id"]), "nome": r["nome"], "chave": r["chave"], "ativo": bool(int(r["ativo"]))}
            for _, r in df.iterrows()]


def _apelidos() -> dict:
    df = db.consulta("SELECT chave, funcionario_id FROM funcionario_apelidos")
    return dict(zip(df["chave"], df["funcionario_id"].astype(int))) if len(df) else {}


def plano(rh: dict, funcionarios: list[dict], apelidos: dict | None = None) -> dict:
    """Compara o RH com a lista do Insumos (função pura, sem gravar nada).

    Devolve listas: iguais, novos (com sugestões de nomes parecidos), reativar, demitir, terceiros.
    """
    apelidos = apelidos or {}
    por_chave = {f["chave"]: f for f in funcionarios}
    por_id = {f["id"]: f for f in funcionarios}

    def achar(nome):
        k = chave(nome)
        return por_chave.get(k) or por_id.get(apelidos.get(k))

    usados, iguais, novos, reativar, demitir = set(), [], [], [], []
    for nome in rh.get("ativos") or []:
        f = achar(nome)
        if f:
            usados.add(f["id"])
            (iguais if f["ativo"] else reativar).append({"rh": nome, **f})
        else:
            novos.append({"rh": nome, "sugestoes": []})
    for nome in rh.get("demitidos") or []:
        f = achar(nome)
        if f and f["id"] not in usados:
            usados.add(f["id"])
            if f["ativo"]:
                demitir.append({"rh": nome, **f})
    terceiros = [f for f in funcionarios if f["id"] not in usados and f["ativo"]]

    # nomes do Insumos parecidos com quem só existe no RH ("JOÃO SILVA" x "JOÃO DA SILVA")
    for n in novos:
        k = chave(n["rh"])
        notas = [(difflib.SequenceMatcher(None, k, t["chave"]).ratio(), t) for t in terceiros]
        n["sugestoes"] = [t for nota, t in sorted(notas, key=lambda x: -x[0]) if nota >= 0.75][:3]
    return {"iguais": iguais, "novos": novos, "reativar": reativar, "demitir": demitir, "terceiros": terceiros}


def aplicar(p: dict, ligacoes: dict | None = None) -> dict:
    """Grava o plano. `ligacoes` = {nome no RH: id do Insumos} para nomes parecidos escolhidos na tela:
    o cadastro do Insumos passa a ter o nome do RH e o nome antigo vira apelido (importações seguem achando)."""
    ligacoes = ligacoes or {}
    feitos = {"ligados": 0, "criados": 0, "reativados": 0, "inativados": 0}
    for n in p["novos"]:
        fid = ligacoes.get(n["rh"])
        if fid:
            db.salvar_simples("funcionarios", n["rh"], registro_id=int(fid), ativo=True)
            feitos["ligados"] += 1
        else:
            db.salvar_simples("funcionarios", n["rh"])
            feitos["criados"] += 1
    for f in p["reativar"]:
        db.salvar_simples("funcionarios", f["nome"], registro_id=f["id"], ativo=True)
        feitos["reativados"] += 1
    for f in p["demitir"]:
        db.salvar_simples("funcionarios", f["nome"], registro_id=f["id"], ativo=False)
        feitos["inativados"] += 1
    return feitos


def sincronizar_automatico() -> None:
    """Depois da confirmação, roda ao entrar no módulo (no máximo a cada 5 min por sessão)."""
    import time
    # o relógio antes do banco: este teste roda a cada clique, e a configuração é uma ida à rede
    if fonte_pessoas is None or time.time() - st.session_state.get("_ins_rh_sync_ts", 0) < 300:
        return
    if db.config(CHAVE_CONFIRMADO) != "1":
        return
    st.session_state["_ins_rh_sync_ts"] = time.time()
    p = plano(fonte_pessoas(), _funcionarios(), _apelidos())
    if p["novos"] or p["reativar"] or p["demitir"]:
        aplicar(p)  # automático: sem ligar parecidos (isso só na tela, com confirmação)


def tela() -> None:
    """Relatório + confirmação (Cadastros › Funcionários, só administrador)."""
    if fonte_pessoas is None:
        return
    confirmado = db.config(CHAVE_CONFIRMADO) == "1"
    with st.expander("👥 Funcionários do RH" + ("" if confirmado else " — conferir e ligar"), expanded=not confirmado):
        if confirmado:
            st.caption("Ligado ao cadastro do RH: admitidos entram, demitidos saem da lista (o histórico fica). "
                       "Nomes que não são do RH (terceiros) continuam aqui.")
        else:
            st.info("Antes da primeira ligação, confira como os nomes do RH batem com a lista do Insumos.")
        p = plano(fonte_pessoas(), _funcionarios(), _apelidos())
        c = st.columns(4)
        c[0].metric("Já batem", len(p["iguais"]))
        c[1].metric("Só no RH", len(p["novos"]))
        c[2].metric("Demitidos a inativar", len(p["demitir"]))
        c[3].metric("Só no Insumos (terceiros)", len(p["terceiros"]))

        ligacoes = {}
        com_sugestao = [n for n in p["novos"] if n["sugestoes"]]
        if com_sugestao:
            st.markdown("**Nomes parecidos** — escolha se é a mesma pessoa (o cadastro do Insumos passa a usar o "
                        "nome do RH e o histórico continua junto):")
            for i, n in enumerate(com_sugestao):
                opcoes = [None] + [s["id"] for s in n["sugestoes"]]
                nomes = {s["id"]: s["nome"] for s in n["sugestoes"]}
                escolha = st.selectbox(
                    f"RH: **{n['rh']}**", opcoes, key=f"ins_rh_lig_{i}",
                    format_func=lambda v, nomes=nomes: "— pessoa diferente: criar novo —" if v is None
                    else f"é o mesmo que '{nomes[v]}' do Insumos")
                if escolha:
                    ligacoes[n["rh"]] = escolha
        if p["novos"]:
            st.caption("Só no RH (entram na lista): " + ", ".join(n["rh"] for n in p["novos"]))
        if p["demitir"]:
            st.caption("Demitidos no RH (ficam inativos no Insumos): " + ", ".join(f["nome"] for f in p["demitir"]))
        if p["reativar"]:
            st.caption("Voltam a ficar ativos: " + ", ".join(f["nome"] for f in p["reativar"]))

        rotulo = "✅ Confirmar e ligar ao RH" if not confirmado else "🔄 Aplicar agora"
        if st.button(rotulo, key="ins_rh_confirmar", type="primary",
                     disabled=confirmado and not (p["novos"] or p["reativar"] or p["demitir"])):
            feitos = aplicar(p, ligacoes)
            db.salvar_config(CHAVE_CONFIRMADO, "1")
            st.success(f"Pronto: {feitos['criados']} incluído(s), {feitos['ligados']} ligado(s) a nome parecido, "
                       f"{feitos['reativados']} reativado(s), {feitos['inativados']} inativado(s).")


def aviso_nr31(nome: str | None) -> str | None:
    """Texto de aviso se o aplicador não tem NR-31 válida no RH (None = ok ou sem dado)."""
    if fonte_nr31 is None or not nome:
        return None
    try:
        situacao, venc = fonte_nr31(nome)
    except Exception:
        return None
    venc_br = "/".join(reversed(venc.split("-"))) if venc else ""
    return {
        "sem": f"⚠️ **{nome}** não tem curso **NR-31** registrado no RH. A NR-31 exige capacitação "
               "para quem aplica agrotóxico.",
        "vencido": f"⚠️ O curso **NR-31** de **{nome}** venceu em {venc_br}. A NR-31 exige capacitação "
                   "válida para quem aplica agrotóxico.",
        "vence": f"ℹ️ O curso **NR-31** de **{nome}** vence em {venc_br}.",
    }.get(situacao)


def aplicadores_sem_nr31(dias: int = 90) -> list[tuple[str, str]]:
    """[(nome, situação)] de quem aplicou nos últimos `dias` sem NR-31 válida — para a tela de Avisos."""
    if fonte_nr31 is None:
        return []
    from datetime import date, timedelta
    df = db.consulta(  # data como parâmetro: vale no SQLite e no PostgreSQL (Supabase)
        "SELECT DISTINCT f.nome FROM movimentos m JOIN funcionarios f ON f.id = m.funcionario_id "
        "WHERE m.tipo = 'SAIDA' AND m.data >= ? ORDER BY f.nome",
        (db._iso(date.today() - timedelta(days=int(dias))),))
    saida = []
    for nome in df["nome"] if len(df) else []:
        try:
            situacao, _ = fonte_nr31(nome)
        except Exception:
            continue
        if situacao in ("sem", "vencido"):
            saida.append((nome, situacao))
    return saida
