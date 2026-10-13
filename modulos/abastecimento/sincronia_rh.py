# =================================================================
# SINCRONIA_RH.PY — dados do RH que o Abastecimento usa (só leitura)
# =================================================================
"""O módulo tem banco próprio e não importa o RH: o integracao.py liga estes ganchos.
  • fonte_pessoas() -> {"ativos": [...], "demitidos": [...]}
  • fonte_cnh(nome) -> ("ok" | "vence" | "vencido" | "sem", validade AAAA-MM-DD ou None)
Sem ganchos (testes do módulo sozinho) tudo responde vazio."""

fonte_pessoas = None
fonte_cnh = None


def funcionarios_ativos() -> list[str]:
    if fonte_pessoas is None:
        return []
    try:
        return list(fonte_pessoas().get("ativos", []))
    except Exception:
        return []


def situacao_cnh(nome) -> tuple[str, str | None]:
    if fonte_cnh is None:
        return "sem", None
    try:
        return fonte_cnh(nome)
    except Exception:
        return "sem", None


def texto_cnh(nome) -> str:
    """Rótulo curto para listas: '✅ válida até 10/03/2027', '🔴 vencida em ...', '— sem CNH no RH'."""
    st, venc = situacao_cnh(nome)
    data = f"{venc[8:10]}/{venc[5:7]}/{venc[:4]}" if venc else ""
    return {"ok": f"✅ válida até {data}", "vence": f"🟡 vence em {data}",
            "vencido": f"🔴 vencida em {data}"}.get(st, "— sem CNH no RH")
