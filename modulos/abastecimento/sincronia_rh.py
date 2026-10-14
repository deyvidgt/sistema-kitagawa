# =================================================================
# SINCRONIA_RH.PY — dados do RH que o Abastecimento usa (só leitura)
# =================================================================
"""O módulo tem banco próprio e não importa o RH: o integracao.py liga estes ganchos.
  • fonte_pessoas() -> {"ativos": [...], "demitidos": [...]}
  • fonte_cnh(nome) -> ("ok" | "vence" | "vencido" | "sem", validade AAAA-MM-DD ou None)
Sem ganchos (testes do módulo sozinho) tudo responde vazio."""

import re
import unicodedata

fonte_pessoas = None
fonte_cnh = None


def funcionarios_ativos() -> list[str]:
    if fonte_pessoas is None:
        return []
    try:
        return list(fonte_pessoas().get("ativos", []))
    except Exception:
        return []


def chave(nome) -> str:
    """Comparação de nomes: sem acento, maiúscula, só letras e números ("José" = "JOSE")."""
    texto = unicodedata.normalize("NFKD", str(nome or ""))
    return re.sub(r"[^A-Z0-9]", "", "".join(c for c in texto if not unicodedata.combining(c)).upper())


def situacao_rh(nome) -> str | None:
    """"ativo" | "desligado" (demitido/inativo no RH) | "fora" (não está no RH: terceiro).
    None sem ligação com o RH (módulo sozinho) ou se o RH não respondeu."""
    if fonte_pessoas is None:
        return None
    try:
        p = fonte_pessoas()
    except Exception:
        return None
    k = chave(nome)
    if k in {chave(n) for n in p.get("ativos", [])}:
        return "ativo"
    if k in {chave(n) for n in p.get("demitidos", [])}:
        return "desligado"
    return "fora"


def texto_rh(nome) -> str:
    return {"ativo": "✅ ativo", "desligado": "🔴 desligado no RH",
            "fora": "— não está no RH (terceiro)"}.get(situacao_rh(nome), "")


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
