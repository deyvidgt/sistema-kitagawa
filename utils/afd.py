"""AFD — Arquivo-Fonte de Dados do ponto eletrônico (Portaria 671/2021 do MTE).

Gera o AFD no leiaute versão **003**, formato **REP-A** (Sistema de Registro
Alternativo de Controle de Jornada), a partir dos registros de ponto já
existentes no sistema.

⚠️ AFD RECONSTITUÍDO — não é a captura de um REP homologado. As marcações são
reconstruídas dos registros consolidados por dia (tabela ``registros``, campos
entrada / almoço-ida / almoço-retorno / saída) e das batidas individuais
(``registros_app``). O NSR é gerado sequencialmente no momento da exportação,
pois o banco não armazena NSR imutável. Serve para conferência e atendimento a
pedido de fiscalização sobre os dados de jornada; não substitui um REP
certificado quando este for legalmente exigido.

Referência: Portaria MTP nº 671/2021, Anexo — Leiaute do AFD.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cpf_cripto import decifrar_cpf
except ImportError:
    from cpf_cripto import decifrar_cpf


VERSAO_LEIAUTE = "003"
FUSO_HORARIO = "-0300"  # Horário de Brasília (sem horário de verão)
_TEXTO_ASSINATURA = "ASSINATURA_DIGITAL_EM_ARQUIVO_P7S"
_NUM_ACORDO_AUSENTE = "99999999999999999"  # 17 dígitos — REP-A sem acordo coletivo


# ── Formatação de campos ─────────────────────────────────────────────────────


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

def _so_digitos(valor: Optional[str]) -> str:
    return "".join(ch for ch in str(valor or "") if ch.isdigit())


def _num(valor, tamanho: int) -> str:
    """Campo numérico: apenas dígitos, zero-preenchido à esquerda."""
    s = _so_digitos(valor)
    return s[-tamanho:].zfill(tamanho)


def _alfa(valor, tamanho: int) -> str:
    """Campo alfanumérico: à esquerda, espaço à direita, codificação ISO-8859-1."""
    s = str(valor or "").encode("latin-1", "replace").decode("latin-1")
    return s[:tamanho].ljust(tamanho)


def _dh(dt: datetime) -> str:
    """Data e hora no formato ``AAAA-MM-ddThh:mm:00ZZZZZ`` (24 caracteres)."""
    return dt.strftime("%Y-%m-%dT%H:%M:00") + FUSO_HORARIO


def _data(d: date) -> str:
    """Data no formato ``AAAA-MM-dd`` (10 caracteres)."""
    return d.strftime("%Y-%m-%d")


def _crc16_kermit(dados: bytes) -> str:
    """CRC-16/KERMIT (CCITT-TRUE) — 4 caracteres hexadecimais maiúsculos.

    Confere com o exemplo do leiaute: ``"123456789"`` → ``"2189"``.
    """
    crc = 0x0000
    for byte in dados:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return f"{crc:04X}"


def _com_crc(registro: str) -> str:
    """Anexa o CRC-16 calculado sobre o conteúdo do registro (tipos 1 a 5)."""
    return registro + _crc16_kermit(registro.encode("latin-1", "replace"))


# ── Construtores de registro ─────────────────────────────────────────────────

def _registro_1(empresa: dict, data_ini: date, data_fim: date,
                gerado_em: datetime) -> str:
    r = (
        "000000000"                              # 001-009
        + "1"                                    # 010
        + empresa["tipo_id"]                     # 011
        + _num(empresa["cnpj_cpf"], 14)          # 012-025
        + _num(empresa.get("cno_caepf"), 14)     # 026-039
        + _alfa(empresa["razao"], 150)           # 040-189
        + _num(_NUM_ACORDO_AUSENTE, 17)          # 190-206
        + _data(data_ini)                        # 207-216
        + _data(data_fim)                        # 217-226
        + _dh(gerado_em)                         # 227-250
        + VERSAO_LEIAUTE                         # 251-253
        + empresa["tipo_id_dev"]                 # 254
        + _num(empresa["cnpj_dev"], 14)          # 255-268
        + _alfa("", 30)                          # 269-298 (modelo — só REP-C)
    )
    return _com_crc(r)


def _registro_2(nsr: int, empresa: dict, gravado_em: datetime,
                cpf_resp: str, local: str) -> str:
    r = (
        _num(nsr, 9)                             # 001-009
        + "2"                                    # 010
        + _dh(gravado_em)                        # 011-034
        + _num(cpf_resp, 14)                     # 035-048
        + empresa["tipo_id"]                     # 049
        + _num(empresa["cnpj_cpf"], 14)          # 050-063
        + _num(empresa.get("cno_caepf"), 14)     # 064-077
        + _alfa(empresa["razao"], 150)           # 078-227
        + _alfa(local, 100)                      # 228-327
    )
    return _com_crc(r)


def _registro_5(nsr: int, gravado_em: datetime, cpf_emp: str,
                nome_emp: str, cpf_resp: str) -> str:
    r = (
        _num(nsr, 9)                             # 001-009
        + "5"                                    # 010
        + _dh(gravado_em)                        # 011-034
        + "I"                                    # 035 (inclusão)
        + _num(cpf_emp, 12)                      # 036-047
        + _alfa(nome_emp, 52)                    # 048-099
        + _alfa("", 4)                           # 100-103 (demais dados)
        + _num(cpf_resp, 11)                     # 104-114
    )
    return _com_crc(r)


def _registro_3(nsr: int, dt_marca: datetime, cpf_emp: str) -> str:
    r = (
        _num(nsr, 9)                             # 001-009
        + "3"                                    # 010
        + _dh(dt_marca)                          # 011-034
        + _num(cpf_emp, 12)                      # 035-046
    )
    return _com_crc(r)


def _registro_9(qt2: int, qt3: int, qt4: int, qt5: int,
                qt6: int, qt7: int) -> str:
    return (
        "999999999"                              # 001-009
        + _num(qt2, 9) + _num(qt3, 9) + _num(qt4, 9)
        + _num(qt5, 9) + _num(qt6, 9) + _num(qt7, 9)
        + "9"                                    # 064
    )


def _assinatura() -> str:
    return _alfa(_TEXTO_ASSINATURA, 100)


# ── Coleta de marcações ──────────────────────────────────────────────────────

@dataclass
class Marcacao:
    dt: datetime
    cpf: str
    nome: str


def _parse_marca(data_str: str, hora_str: Optional[str]) -> Optional[datetime]:
    """Combina data ``AAAA-MM-dd`` + hora ``HH:MM`` em datetime. None se inválido."""
    if not hora_str:
        return None
    digitos = _so_digitos(hora_str)
    if len(digitos) < 3:
        return None
    digitos = digitos[:4].zfill(4)
    try:
        return datetime.strptime(f"{data_str} {digitos[:2]}:{digitos[2:4]}",
                                 "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _mapa_cpf(conn) -> dict:
    """nome (maiúsculo/strip) → cpf (11 dígitos). CPF descriptografado."""
    mapa = {}
    for nome, cpf_enc in conn.execute("SELECT nome, cpf FROM funcionarios").fetchall():
        if not nome:
            continue
        cpf = _so_digitos(decifrar_cpf(cpf_enc)) if cpf_enc else ""
        mapa[nome.strip().upper()] = cpf
    return mapa


def coletar_marcacoes(mes: int, ano: int) -> tuple[list, set]:
    """Retorna (marcações com CPF ordenadas por data/hora, nomes sem CPF)."""
    ini = f"{ano:04d}-{mes:02d}-01"
    fim = f"{ano:04d}-{mes:02d}-31"
    marcs: list = []
    sem_cpf: set = set()

    with get_connection() as conn:
        cpf_por_nome = _mapa_cpf(conn)

        def resolver(nome: str) -> Optional[str]:
            cpf = cpf_por_nome.get((nome or "").strip().upper())
            if not cpf:
                sem_cpf.add((nome or "").strip())
                return None
            return cpf

        # Registros consolidados por dia → decompõe em batidas
        rows = conn.execute(
            "SELECT COALESCE(funcionario, nome) AS nm, data, "
            "entrada, almoco_ida, almoco_retorno, saida "
            "FROM registros WHERE data BETWEEN ? AND ?",
            (ini, fim),
        ).fetchall()
        for nm, data_str, entrada, alm_ida, alm_ret, saida in rows:
            cpf = resolver(nm)
            if not cpf:
                continue
            for hora in (entrada, alm_ida, alm_ret, saida):
                dt = _parse_marca(data_str, hora)
                if dt:
                    marcs.append(Marcacao(dt, cpf, nm))

        # Batidas individuais do app/QR (já são eventos únicos)
        try:
            app_rows = conn.execute(
                "SELECT nome, timestamp FROM registros_app "
                "WHERE substr(timestamp,1,7) = ?",
                (f"{ano:04d}-{mes:02d}",),
            ).fetchall()
        except Exception:
            app_rows = []
        for nome, ts in app_rows:
            cpf = resolver(nome)
            if not cpf:
                continue
            try:
                dt = datetime.strptime(str(ts)[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            marcs.append(Marcacao(dt, cpf, nome))

    marcs.sort(key=lambda m: (m.dt, m.nome))
    return marcs, sem_cpf


# ── Montagem do arquivo (pura, testável sem banco) ───────────────────────────

def montar_afd(marcacoes: list, empresa: dict, cpf_responsavel: str,
               local: str, gerado_em: Optional[datetime] = None) -> tuple[str, dict]:
    """Monta o texto completo do AFD a partir de uma lista de ``Marcacao``."""
    gerado_em = gerado_em or datetime.now()
    cpf_resp = _so_digitos(cpf_responsavel)

    if marcacoes:
        data_ini = min(m.dt for m in marcacoes).date()
        data_fim = max(m.dt for m in marcacoes).date()
    else:
        data_ini = data_fim = gerado_em.date()

    # Empregados distintos (mantém primeiro nome visto por CPF), ordenados por nome
    empregados: dict = {}
    for m in marcacoes:
        empregados.setdefault(m.cpf, m.nome)
    empregados_ord = sorted(empregados.items(), key=lambda kv: kv[1])

    linhas = [_registro_1(empresa, data_ini, data_fim, gerado_em)]

    nsr = 1
    linhas.append(_registro_2(nsr, empresa, gerado_em, cpf_resp, local))
    nsr += 1
    for cpf, nome in empregados_ord:
        linhas.append(_registro_5(nsr, gerado_em, cpf, nome, cpf_resp))
        nsr += 1
    for m in marcacoes:
        linhas.append(_registro_3(nsr, m.dt, m.cpf))
        nsr += 1

    linhas.append(_registro_9(1, len(marcacoes), 0, len(empregados_ord), 0, 0))
    linhas.append(_assinatura())

    texto = "\r\n".join(linhas) + "\r\n"
    meta = {
        "marcacoes": len(marcacoes),
        "empregados": len(empregados_ord),
        "data_ini": data_ini,
        "data_fim": data_fim,
    }
    return texto, meta


def gerar_afd(mes: int, ano: int, empresa: dict, cpf_responsavel: str,
              local: str) -> tuple[str, dict]:
    """Coleta as marcações do mês e monta o AFD. Retorna (texto, meta)."""
    marcs, sem_cpf = coletar_marcacoes(mes, ano)
    texto, meta = montar_afd(marcs, empresa, cpf_responsavel, local)
    meta["sem_cpf"] = sorted(n for n in sem_cpf if n)
    return texto, meta


def nome_arquivo_afd(empresa: dict) -> str:
    """Nome do arquivo AFD para REP-A: ``AFD`` + CNPJ/CPF + ``REP_A``."""
    return f"AFD{_so_digitos(empresa.get('cnpj_cpf'))}REP_A.txt"


# ── UI (Streamlit) ───────────────────────────────────────────────────────────

def _config(chave: str, padrao: str = "") -> str:
    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT valor FROM configuracoes WHERE chave = ?", (chave,)
            ).fetchone()
        return r[0] if r and r[0] else padrao
    except Exception:
        return padrao


def aba_afd_aej() -> None:
    """Tela única "AFD / AEJ (671/2021)": as batidas (AFD) e a jornada apurada (AEJ), em abas."""
    import streamlit as st
    try:
        from utils.ui_estilo import cabecalho_pagina
        from utils.aej import aba_aej
    except ImportError:
        from ui_estilo import cabecalho_pagina
        from aej import aba_aej
    cabecalho_pagina(
        "AFD / AEJ — Portaria 671/2021",
        subtitulo="Arquivos legais do ponto para o MTE: AFD com as marcações e AEJ com a jornada apurada.",
        icone="🕓",
    )
    tab_afd, tab_aej = st.tabs(["🕓 AFD — marcações de ponto", "🗓️ AEJ — jornada apurada"])
    with tab_afd:
        aba_afd(com_cabecalho=False)
    with tab_aej:
        aba_aej(com_cabecalho=False)


def aba_afd(com_cabecalho: bool = True) -> None:
    import streamlit as st

    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    try:
        from utils.download_utils import exibir_erro as _exibir_erro
        from utils.download_utils import download_button as _dl
    except ImportError:
        _dl = st.download_button

        def _exibir_erro(e, ctx="operação", **kw):
            st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

    if com_cabecalho:
        cabecalho_pagina(
            "AFD — Arquivo-Fonte de Dados (Portaria 671/2021)",
            subtitulo="Exporta as marcações de ponto no leiaute legal do MTE (REP-A, versão 003).",
            icone="🕓",
        )
    else:
        st.caption("Arquivo-Fonte de Dados: as marcações de ponto no leiaute legal do MTE (REP-A, versão 003).")

    st.warning(
        "⚠️ **AFD reconstituído** a partir dos registros de ponto do sistema — para "
        "conferência e atendimento à fiscalização. Não substitui um REP homologado "
        "quando este for legalmente exigido."
    )

    hoje = date.today()
    c1, c2 = st.columns(2)
    with c1:
        mes = int(st.selectbox("Mês de referência", list(range(1, 13)),
                               index=hoje.month - 1, format_func=MESES_DICT.get, key="afd_mes"))
    with c2:
        ano = int(st.number_input("Ano", value=hoje.year, min_value=2015,
                                  max_value=hoje.year, step=1, key="afd_ano"))

    st.divider()
    c3, c4 = st.columns([1, 3])
    with c3:
        tipo_id_lbl = st.selectbox("Identificador do empregador", ["CNPJ", "CPF"],
                                   key="afd_tipo_id")
    with c4:
        cnpj_emp = st.text_input(f"{tipo_id_lbl} do empregador",
                                 value=_config("empresa_cnpj"),
                                 placeholder="00.000.000/0001-00", key="afd_cnpj")

    razao = st.text_input("Razão social / nome do empregador",
                          value=_config("empresa_nome"), key="afd_razao")

    c5, c6 = st.columns(2)
    with c5:
        cno_caepf = st.text_input("CNO / CAEPF (opcional)", key="afd_cno")
    with c6:
        cpf_resp = st.text_input("CPF do responsável pela geração",
                                 placeholder="Somente números", key="afd_resp")

    local = st.text_input("Local de prestação de serviços",
                          value=_config("empresa_endereco"), key="afd_local")

    if not _so_digitos(cnpj_emp):
        st.info("ℹ️ Informe o CNPJ/CPF do empregador para gerar o AFD.")
        return

    empresa = {
        "tipo_id": "1" if tipo_id_lbl == "CNPJ" else "2",
        "cnpj_cpf": cnpj_emp,
        "cno_caepf": cno_caepf,
        "razao": razao,
        "tipo_id_dev": "1" if tipo_id_lbl == "CNPJ" else "2",
        "cnpj_dev": cnpj_emp,  # sistema gerido pelo próprio empregador (REP-A)
    }

    if st.button("🕓 Gerar AFD do mês", type="primary",
                 width="stretch", key="afd_gerar"):
        try:
            texto, meta = gerar_afd(mes, ano, empresa, cpf_resp, local)
        except Exception as e:
            _exibir_erro(e, ctx="gerar o arquivo AFD")
            return

        if meta["marcacoes"] == 0:
            st.warning(f"Nenhuma marcação de ponto encontrada em {mes:02d}/{ano}.")
            return

        st.success(
            f"✅ {meta['marcacoes']} marcação(ões) de {meta['empregados']} "
            f"empregado(s) — período {meta['data_ini']} a {meta['data_fim']}."
        )
        if meta["sem_cpf"]:
            with st.expander(f"⚠️ {len(meta['sem_cpf'])} funcionário(s) sem CPF "
                             "(excluídos do AFD)", expanded=False):
                st.write(", ".join(meta["sem_cpf"]))
                st.caption("O AFD exige CPF do empregado. Cadastre o CPF na ficha "
                           "para incluí-los no arquivo.")

        _dl("⬇️ Baixar AFD (.txt)",
            data=texto.encode("latin-1", errors="replace"),
            file_name=nome_arquivo_afd(empresa),
            mime="text/plain",
            key="afd_dl")
