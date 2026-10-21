# -*- coding: utf-8 -*-
"""
utils/cpf_cripto.py
====================
✅ MEL — Criptografia de CPF com Fernet (LGPD art. 11).

A chave Fernet é gerada uma única vez e salva em .streamlit/secrets.toml.
Se o arquivo de secrets não existir ainda, a chave é criada automaticamente
e gravada em kitagawa.key na raiz do projeto (modo standalone/local).

Uso:
    from utils.cpf_cripto import cifrar_cpf, decifrar_cpf, cpf_para_exibicao

    # Ao salvar:
    cpf_enc = cifrar_cpf("123.456.789-09")   # → b64 string

    # Ao ler do banco:
    cpf_claro = decifrar_cpf(cpf_enc)        # → "123.456.789-09"

    # Exibição mascarada (sem decifrar):
    cpf_para_exibicao(cpf_enc)               # → "123.***.***-09"
"""

from __future__ import annotations
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Carregamento lazy da chave (evita erro de import se cryptography não instalado)
# ─────────────────────────────────────────────────────────────────────────────
_fernet = None
_aviso_chave_dado = False
_CRIPTO_DISPONIVEL = False

def _obter_fernet():
    """Retorna instância Fernet, criando chave se necessário.

    ✅ SUG 11: se 'cryptography' não estiver instalado, emite aviso na UI
    (via st.warning) além do log — o fallback de texto puro é silencioso demais
    para uma violação de LGPD potencial.
    """
    global _fernet, _CRIPTO_DISPONIVEL
    if _fernet is not None:
        return _fernet

    try:
        from cryptography.fernet import Fernet
    except ImportError:
        logger.warning(
            "cpf_cripto: 'cryptography' não instalado. "
            "CPFs serão armazenados em TEXTO PURO — violação potencial de LGPD. "
            "Execute: pip install cryptography==43.0.3"
        )
        # ✅ SUG 11: aviso visível na interface (contexto Streamlit)
        try:
            import streamlit as _st
            _st.warning(
                "⚠️ **ATENÇÃO — LGPD**: A biblioteca `cryptography` não está instalada. "
                "Os CPFs dos funcionários estão sendo armazenados em **texto puro** no banco. "
                "Execute `pip install cryptography==43.0.3` e reinicie o sistema.",
                icon="🔐",
            )
        except Exception:
            pass
        return None

    chave = _obter_ou_criar_chave()
    if chave:
        # Validar antes de instanciar: rejeita placeholders e chaves malformadas
        chave_str = chave.decode() if isinstance(chave, bytes) else chave
        _PLACEHOLDERS = {"COLE_AQUI", "sua_chave", "YOUR_KEY", "CHANGE_ME", "xxx", "sk-ant"}
        if any(p in chave_str for p in _PLACEHOLDERS):
            logger.error(
                "cpf_cripto: KITAGAWA_FERNET_KEY contém um placeholder ('%s'). "
                "Substitua por uma chave Fernet real gerada com: "
                "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' "
                "e configure em .streamlit/secrets.toml ou KITAGAWA_FERNET_KEY env var.",
                chave_str[:30],
            )
            try:
                import streamlit as _st
                _st.error(
                    "🔐 **Configuração necessária**: KITAGAWA_FERNET_KEY contém um placeholder inválido. "
                    "Gere uma chave real no terminal com: "
                    "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' "
                    "e configure em .streamlit/secrets.toml",
                    icon="🚨",
                )
            except Exception:
                pass
            return None
        try:
            _fernet = Fernet(chave)
            _CRIPTO_DISPONIVEL = True
        except Exception as e_fernet:
            logger.error(
                "cpf_cripto: Chave Fernet inválida — %s. "
                "Verifique KITAGAWA_FERNET_KEY em secrets.toml ou variável de ambiente.",
                e_fernet,
            )
            try:
                import streamlit as _st
                _st.error(
                    f"🔐 **Erro de criptografia**: Chave Fernet inválida (`{e_fernet}`). "
                    "Verifique `KITAGAWA_FERNET_KEY` em `.streamlit/secrets.toml`.",
                    icon="🚨",
                )
            except Exception:
                pass
    return _fernet


def _obter_ou_criar_chave() -> bytes | None:
    """
    Obtém a chave Fernet na seguinte ordem de prioridade:
    1. st.secrets["KITAGAWA_FERNET_KEY"]  (produção / Streamlit Cloud)
    2. Variável de ambiente KITAGAWA_FERNET_KEY
    3. Arquivo kitagawa.key na raiz do projeto (desenvolvimento local)
    """
    def _e_placeholder(val: str) -> bool:
        """Detecta chaves que são placeholders/templates, não chaves reais."""
        _RUINS = {"COLE_AQUI", "sua_chave", "YOUR_KEY", "CHANGE_ME",
                  "xxx", "sk-ant", "SEU_ID", "SEU_GID", "<", "COLE_"}
        return any(p in val for p in _RUINS)

    # 1. st.secrets (Streamlit Cloud ou secrets.toml local)
    try:
        import streamlit as st
        chave_str = st.secrets.get("KITAGAWA_FERNET_KEY", None)
        if chave_str and not _e_placeholder(str(chave_str)):
            return chave_str.encode() if isinstance(chave_str, str) else chave_str
    except Exception:
        pass

    # 2. Variável de ambiente
    chave_env = os.environ.get("KITAGAWA_FERNET_KEY")
    if chave_env and not _e_placeholder(chave_env):
        return chave_env.encode()

    # 3. Arquivo .key local — busca em múltiplos caminhos
    _candidatos_key = [
        Path(__file__).parent / "kitagawa.key",          # raiz flat (ao lado do módulo)
        Path(__file__).parent.parent / "kitagawa.key",   # pasta pai
        Path.cwd() / "kitagawa.key",                     # diretório de trabalho atual
    ]
    for key_path in _candidatos_key:
        if key_path.exists():
            k = key_path.read_bytes().strip()
            if k and not _e_placeholder(k.decode(errors="replace")):
                return k

    # 4. Arquivo kitagawa_secrets.env (chave KITAGAWA_FERNET_KEY= no .env)
    _candidatos_env = [
        Path(__file__).parent / "kitagawa_secrets.env",
        Path(__file__).parent.parent / "kitagawa_secrets.env",
        Path.cwd() / "kitagawa_secrets.env",
    ]
    for env_path in _candidatos_env:
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("KITAGAWA_FERNET_KEY=") and not line.startswith("#"):
                    val = line.split("=", 1)[1].strip()
                    # Ignorar placeholders — cair na auto-geração abaixo
                    if val and not _e_placeholder(val):
                        return val.encode()

    # Gera nova chave e salva localmente
    try:
        from cryptography.fernet import Fernet
        nova_chave = Fernet.generate_key()
        key_path.write_bytes(nova_chave)

        # Restringir permissões: somente o dono pode ler/escrever (Linux/macOS)
        # No Windows esta chamada é ignorada silenciosamente.
        try:
            import os as _os
            if _os.name == "posix":
                _os.chmod(str(key_path), 0o600)  # -rw------- (dono apenas)
        except Exception as _e_chmod:
            logger.debug("cpf_cripto: chmod 0o600 falhou em '%s': %s", key_path, _e_chmod)

        logger.warning(
            "cpf_cripto: Chave Fernet gerada em '%s' (permissão 600). "
            "IMPORTANTE: faça backup deste arquivo — sem ele os CPFs não podem ser decifrados. "
            "Para produção, mova para st.secrets['KITAGAWA_FERNET_KEY'] ou variável de ambiente.",
            key_path,
        )
        return nova_chave
    except Exception as e:
        logger.error("cpf_cripto: Falha ao gerar chave Fernet: %s", e)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# API pública
# ─────────────────────────────────────────────────────────────────────────────

def validar_configuracao_fernet() -> dict:
    """
    Valida a configuração da chave Fernet e retorna diagnóstico completo.

    Útil para chamar na inicialização ou na tela de configurações.

    Returns:
        dict com chaves:
            ok (bool)        — True se Fernet está funcional
            origem (str)     — fonte da chave (secrets, env, .key, .env, gerada, ausente)
            bits (int)       — comprimento da chave em bits (256 = correto)
            erro (str|None)  — mensagem de erro se não estiver ok
            aviso (str|None) — aviso não bloqueante (ex: chave gerada localmente)
    """
    resultado = {"ok": False, "origem": "ausente", "bits": 0, "erro": None, "aviso": None}
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        resultado["erro"] = "Biblioteca 'cryptography' não instalada. Execute: pip install cryptography"
        return resultado

    chave = _obter_ou_criar_chave()
    if not chave:
        resultado["erro"] = "Nenhuma chave Fernet encontrada ou chave inválida/placeholder."
        return resultado

    chave_str = chave.decode() if isinstance(chave, bytes) else chave

    # Detectar placeholder
    _PLACEHOLDERS = {"COLE_AQUI", "sua_chave", "YOUR_KEY", "CHANGE_ME"}
    if any(p in chave_str for p in _PLACEHOLDERS):
        resultado["erro"] = f"Chave é um placeholder. Configure uma chave real."
        return resultado

    # Detectar origem
    try:
        import streamlit as _st
        if _st.secrets.get("KITAGAWA_FERNET_KEY"):
            resultado["origem"] = "secrets.toml"
    except Exception:
        pass

    if resultado["origem"] == "ausente":
        import os
        if os.environ.get("KITAGAWA_FERNET_KEY"):
            resultado["origem"] = "variável de ambiente"
        elif any(
            p.exists()
            for p in [
                __import__("pathlib").Path(__file__).parent / "kitagawa.key",
                __import__("pathlib").Path.cwd() / "kitagawa.key",
            ]
        ):
            resultado["origem"] = "kitagawa.key (local — não recomendado para produção)"
            resultado["aviso"] = "Chave armazenada em arquivo local. Para produção, use secrets.toml ou variável de ambiente."
        elif any(
            p.exists()
            for p in [
                __import__("pathlib").Path(__file__).parent / "kitagawa_secrets.env",
                __import__("pathlib").Path.cwd() / "kitagawa_secrets.env",
            ]
        ):
            resultado["origem"] = "kitagawa_secrets.env (local)"
            resultado["aviso"] = "Chave lida de arquivo .env local. Para produção, use secrets.toml ou variável de ambiente."
        else:
            resultado["origem"] = "gerada automaticamente"
            resultado["aviso"] = "Chave gerada localmente. Faça backup do kitagawa.key — sem ele os CPFs não poderão ser decifrados."

    # Validar tamanho
    try:
        import base64
        decoded = base64.urlsafe_b64decode(chave_str + "==")
        resultado["bits"] = len(decoded) * 8
    except Exception:
        resultado["erro"] = "Chave não é um base64 válido."
        return resultado

    if resultado["bits"] != 256:
        resultado["erro"] = f"Chave com {resultado['bits']} bits (precisa ser 256 bits / 32 bytes)."
        return resultado

    # Teste funcional
    try:
        f = Fernet(chave)
        token = f.encrypt(b"teste")
        f.decrypt(token)
        resultado["ok"] = True
    except Exception as e:
        resultado["erro"] = f"Fernet inválido: {e}"

    return resultado


def rotacionar_chave(conn, nova_chave_b64: str) -> tuple[int, list[str]]:
    """
    Re-cifra todos os CPFs armazenados com uma nova chave Fernet.

    Processo seguro:
      1. Valida nova chave antes de qualquer alteração.
      2. Decifra cada CPF com a chave atual.
      3. Re-cifra com a nova chave.
      4. Salva no banco atomicamente (transação única).

    Args:
        conn: conexão SQLite aberta (get_connection() context manager).
        nova_chave_b64: nova chave Fernet em base64 (gerada com Fernet.generate_key()).

    Returns:
        (total_rotacionados, erros) — lista de nomes com falha na rotação.
    """
    from cryptography.fernet import Fernet, InvalidToken

    # Valida nova chave
    try:
        fernet_novo = Fernet(nova_chave_b64.encode() if isinstance(nova_chave_b64, str) else nova_chave_b64)
    except Exception as e:
        raise ValueError(f"Nova chave inválida: {e}") from e

    fernet_atual = _obter_fernet()
    if fernet_atual is None:
        raise RuntimeError("Chave Fernet atual não disponível — não é possível decifrar CPFs existentes.")

    rows = conn.execute("SELECT nome, cpf FROM funcionarios WHERE cpf IS NOT NULL AND cpf != ''").fetchall()
    erros = []
    atualizados = 0

    for nome, cpf_cifrado in rows:
        if not cpf_cifrado:
            continue
        try:
            cpf_puro = fernet_atual.decrypt(cpf_cifrado.encode()).decode()
            novo_cifrado = fernet_novo.encrypt(cpf_puro.encode()).decode()
            conn.execute("UPDATE funcionarios SET cpf = ? WHERE nome = ?", (novo_cifrado, nome))
            atualizados += 1
        except InvalidToken:
            # CPF pode estar em texto puro (instalação sem cripto prévia)
            try:
                novo_cifrado = fernet_novo.encrypt(cpf_cifrado.encode()).decode()
                conn.execute("UPDATE funcionarios SET cpf = ? WHERE nome = ?", (novo_cifrado, nome))
                atualizados += 1
            except Exception as e2:
                erros.append(f"{nome}: {e2}")
        except Exception as e:
            erros.append(f"{nome}: {e}")

    logger.info(
        "rotacionar_chave: %d CPFs re-cifrados, %d erros.",
        atualizados, len(erros),
    )
    return atualizados, erros


def validar_cpf_formato(cpf: str) -> bool:
    """Valida CPF: formato XXX.XXX.XXX-XX e dígitos verificadores (módulo 11).

    Função pública — use esta em vez de ``_validar_cpf_formato`` de outros módulos.

    Returns:
        True se o CPF for válido (formato + dígitos verificadores corretos).
    """
    import re as _re
    digits = _re.sub(r"[^0-9]", "", str(cpf) if cpf else "")  # \D aceitaria dígitos não-ASCII
    if len(digits) != 11 or len(set(digits)) == 1:   # todos iguais = inválido
        return False
    # Primeiro dígito verificador
    soma = sum(int(d) * (10 - i) for i, d in enumerate(digits[:9]))
    r1 = 0 if (soma * 10 % 11) >= 10 else (soma * 10 % 11)
    # Segundo dígito verificador
    soma = sum(int(d) * (11 - i) for i, d in enumerate(digits[:10]))
    r2 = 0 if (soma * 10 % 11) >= 10 else (soma * 10 % 11)
    return r1 == int(digits[9]) and r2 == int(digits[10])


def validar_pis(pis: str) -> bool:
    """Valida PIS/PASEP: 11 dígitos, dígito verificador módulo 11.

    Returns:
        True se o PIS for válido.
    """
    import re as _re
    digits = _re.sub(r"[^0-9]", "", str(pis) if pis else "")
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    pesos = [3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma = sum(int(d) * p for d, p in zip(digits[:10], pesos))
    resto = soma % 11
    dv = 0 if resto < 2 else 11 - resto
    return dv == int(digits[10])


def validar_cnpj(cnpj: str) -> bool:
    """Valida CNPJ: 14 dígitos, dois dígitos verificadores módulo 11.

    Returns:
        True se o CNPJ for válido.
    """
    import re as _re
    digits = _re.sub(r"[^0-9]", "", str(cnpj) if cnpj else "")
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(d) * p for d, p in zip(digits[:12], pesos1))
    r1 = soma1 % 11
    dv1 = 0 if r1 < 2 else 11 - r1
    if dv1 != int(digits[12]):
        return False
    soma2 = sum(int(d) * p for d, p in zip(digits[:13], pesos2))
    r2 = soma2 % 11
    dv2 = 0 if r2 < 2 else 11 - r2
    return dv2 == int(digits[13])


def cifrar_cpf(cpf: str | None) -> str | None:
    """
    Cifra o CPF e retorna string base64 para armazenar no banco.
    Retorna None se o CPF for vazio/None ou se criptografia não estiver disponível.
    """
    if not cpf or not str(cpf).strip():
        return None
    f = _obter_fernet()
    if f is None:
        raise RuntimeError(
            "Criptografia de CPF indisponível: instale 'cryptography' e reinicie o sistema. "
            "Execute: pip install cryptography==43.0.3"
        )
    try:
        return f.encrypt(cpf.strip().encode()).decode()
    except Exception as e:
        logger.error("cifrar_cpf: %s", e)
        raise RuntimeError(f"Erro ao cifrar CPF: {e}") from e



def _coletar_chaves_alternativas() -> list:
    """Coleta todas as chaves Fernet encontradas nos arquivos de configuração.
    Usado para decifrar CPFs cifrados com uma chave antiga (migração).
    """
    chaves = []
    try:
        # secrets.toml
        import streamlit as _st
        for nome in ("KITAGAWA_FERNET_KEY", "FERNET_KEY"):
            val = _st.secrets.get(nome, None)
            if val:
                chaves.append(val.encode() if isinstance(val, str) else val)
    except Exception:
        pass

    # Variável de ambiente
    import os as _os
    val_env = _os.environ.get("KITAGAWA_FERNET_KEY")
    if val_env:
        chaves.append(val_env.encode())

    # Todos os arquivos .key e .env nos candidatos
    _PH = {"COLE_AQUI", "sua_chave", "YOUR_KEY", "CHANGE_ME", "xxx", "COLE_"}
    def _ok(k: bytes) -> bool:
        s = k.decode(errors="replace")
        return bool(k) and not any(p in s for p in _PH)

    for p in [
        Path(__file__).parent / "kitagawa.key",
        Path(__file__).parent.parent / "kitagawa.key",
        Path.cwd() / "kitagawa.key",
    ]:
        if p.exists():
            k = p.read_bytes().strip()
            if k not in chaves and _ok(k):
                chaves.append(k)

    for env_path in [
        Path(__file__).parent / "kitagawa_secrets.env",
        Path(__file__).parent.parent / "kitagawa_secrets.env",
        Path.cwd() / "kitagawa_secrets.env",
    ]:
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("KITAGAWA_FERNET_KEY=") and not line.startswith("#"):
                    val = line.split("=", 1)[1].strip()
                    if val:
                        k = val.encode()
                        if k not in chaves and _ok(k):
                            chaves.append(k)
    return chaves


def decifrar_cpf(cpf_enc: str | None) -> str | None:
    """
    Decifra o CPF armazenado no banco.
    Retorna None se vazio. Se o valor não for cifrado (texto puro), retorna como está.

    Tenta todas as chaves Fernet disponíveis para suportar migrações de chave.
    """
    # Tratar NaN/float do pandas (e None, "", "nan", "None")
    if cpf_enc is None:
        return None
    try:
        cpf_str = str(cpf_enc).strip()
    except Exception:
        return None
    if not cpf_str or cpf_str.lower() in ("none", "nan", "nat", ""):
        return None
    valor = cpf_str

    # Sem criptografia disponível — retorna como está
    f = _obter_fernet()
    if f is None:
        return valor

    # Tentar com a chave principal
    try:
        return f.decrypt(valor.encode()).decode()
    except Exception:
        pass

    # Tentar com todas as chaves alternativas encontradas (migração)
    try:
        from cryptography.fernet import Fernet as _Fernet
        _alternativas = _coletar_chaves_alternativas()
        for chave_alt in _alternativas:
            try:
                return _Fernet(chave_alt).decrypt(valor.encode()).decode()
            except Exception:
                continue
    except Exception:
        pass

    global _aviso_chave_dado
    if valor.startswith("gAAAAA") and not _aviso_chave_dado:  # token Fernet que nenhuma chave abriu
        _aviso_chave_dado = True
        logger.warning("cpf_cripto: CPF cifrado com chave desconhecida — confira KITAGAWA_FERNET_KEY.")

    # Pode ser texto puro de antes da criptografia — retorna como está
    return valor


def cpf_para_exibicao(cpf_enc: str | None) -> str:
    """
    Retorna CPF mascarado para exibição: '123.***.***-09'.
    Decifra internamente, sem expor o valor completo na UI.
    """
    cpf = decifrar_cpf(cpf_enc)
    if not cpf:
        return "—"
    import re
    digitos = re.sub(r"\D", "", cpf)
    if len(digitos) == 11:
        return f"{digitos[:3]}.***.***-{digitos[9:]}"
    return cpf  # formato desconhecido: retorna como está


def buscar_por_cpf_cifrado(conn, cpf_buscado: str) -> list:
    """
    Busca funcionário por CPF no banco.
    Como o CPF está cifrado, precisa decifrar cada linha (ou usar índice hash).
    Para bancos pequenos (<500 funcionários) a varredura é aceitável.

    Returns:
        Lista de nomes que correspondem ao CPF.
    """
    resultados = []
    try:
        rows = conn.execute("SELECT nome, cpf FROM funcionarios WHERE cpf IS NOT NULL").fetchall()
        for nome, cpf_enc in rows:
            if decifrar_cpf(cpf_enc) == cpf_buscado.strip():
                resultados.append(nome)
    except Exception as e:
        logger.error("buscar_por_cpf_cifrado: %s", e)
    return resultados
