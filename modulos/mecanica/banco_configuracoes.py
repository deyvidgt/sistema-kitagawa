"""Banco: configurações do sistema."""
import streamlit as st

from .banco_conexao import configuracao_banco, executar_sql_escrita, executar_sql_escrita_many, ler_df


# ---------------------------------------------------------------------------
# Configurações do sistema
# ---------------------------------------------------------------------------

CONFIG_PADRAO = {
    # Aparência
    "tema": "auto",                 # auto | claro | escuro
    "cor_destaque": "Verde Kitagawa",
    "botoes_grandes": False,
    # Empresa
    "nome_empresa": "Oficina Kitagawa",
    # Regras do estoque
    "dias_consumo": 90,
    "margem_seguranca_dias": 3,
    "prazo_padrao_dias": 7,
    "minimo_padrao": 2,
    "exigir_responsavel_saida": True,
    "alerta_custo_percentual": 30,
    # Segurança
    "sessao_minutos": 480,          # sai sozinho após este tempo parado (0 = nunca)
    "tentativas_bloqueio": 5,       # erros de senha seguidos até bloquear (0 = nunca bloqueia)
    "minutos_bloqueio": 5,
    "lembrar_dias": 30,             # "manter conectado" vale por estes dias (0 = desligado)
}


def _converter_valor(texto, padrao):
    if isinstance(padrao, bool):
        return str(texto).strip().lower() in ("1", "true", "sim", "yes")
    if isinstance(padrao, int):
        try:
            return int(float(texto))
        except (TypeError, ValueError):
            return padrao
    return "" if texto is None else str(texto)


@st.cache_data(ttl=300, show_spinner=False)
def _ler_configuracoes(chave_banco):
    df = ler_df("SELECT Chave, Valor FROM configuracoes")
    return dict(zip(df["Chave"], df["Valor"]))


def obter_configuracoes():
    """Configurações salvas, completadas com os valores padrão."""
    try:
        salvas = _ler_configuracoes(configuracao_banco())
    except Exception:
        salvas = {}
    return {chave: _converter_valor(salvas[chave], padrao) if chave in salvas else padrao for chave, padrao in CONFIG_PADRAO.items()}


def salvar_configuracoes(valores):
    desconhecidas = set(valores) - set(CONFIG_PADRAO)
    if desconhecidas:
        raise ValueError(f"Configuração desconhecida: {', '.join(sorted(desconhecidas))}")
    linhas = []
    for chave, valor in valores.items():
        padrao = CONFIG_PADRAO[chave]
        if isinstance(padrao, bool):
            texto = "1" if valor else "0"
        elif isinstance(padrao, int):
            if int(valor) < 0:
                raise ValueError(f"'{chave}' não pode ser negativo.")
            texto = str(int(valor))
        else:
            texto = str(valor).strip()
        linhas.append((chave, texto))
    executar_sql_escrita_many("INSERT OR REPLACE INTO configuracoes (Chave, Valor) VALUES (?, ?)", linhas)
    _ler_configuracoes.clear()


def restaurar_configuracoes_padrao():
    # Só as configurações da tela; a marca de "banco já preparado" fica (senão os exemplos voltariam).
    chaves = list(CONFIG_PADRAO)
    executar_sql_escrita(f"DELETE FROM configuracoes WHERE Chave IN ({', '.join('?' for _ in chaves)})", chaves)
    _ler_configuracoes.clear()
