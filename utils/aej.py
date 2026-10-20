"""AEJ — Arquivo Eletrônico de Jornada (Portaria 671/2021 do MTE).

Gera o AEJ no leiaute versão **001**, o arquivo de jornada *tratada* que
acompanha o AFD (o AFD são as batidas cruas; o AEJ é a jornada apurada, com
horário contratual e pares entrada/saída). Formato **delimitado por pipe `|`**,
ISO-8859-1, terminador CR+LF, sem CRC.

⚠️ AEJ RECONSTITUÍDO — como o AFD, é apurado dos registros de ponto do sistema
(consolidados por dia em ``registros`` + batidas de ``registros_app``), não a
saída de um PTRP homologado. O horário contratual usa um padrão único informado
na tela (o sistema não guarda horário contratual formal por funcionário).

Referência: Portaria MTP nº 671/2021, Anexo — Leiaute do AEJ.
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


VERSAO_LEIAUTE = "001"
FUSO_HORARIO = "-0300"
_TEXTO_ASSINATURA = "ASSINATURA_DIGITAL_EM_ARQUIVO_P7S"
_NUM_ACORDO_AUSENTE = "99999999999999999"  # REP-A sem acordo coletivo
_COD_HORARIO = "PADRAO"                     # código do horário contratual único


# ── Formatação ───────────────────────────────────────────────────────────────


try:
    from utils.formatadores import MESES_DICT
except ImportError:
    from formatadores import MESES_DICT

def _so_digitos(valor: Optional[str]) -> str:
    return "".join(ch for ch in str(valor or "") if ch.isdigit())


def _dh(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:00") + FUSO_HORARIO


def _data(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def _hora(hhmm: str) -> str:
    """Normaliza 'HH:MM' → 'hhmm' (4 dígitos). '' se inválido."""
    dig = _so_digitos(hhmm)
    if len(dig) < 3:
        return ""
    return dig[:4].zfill(4)


def _linha(*campos) -> str:
    """Une campos com delimitador pipe."""
    return "|".join("" if c is None else str(c) for c in campos)


# ── Coleta de jornada ────────────────────────────────────────────────────────

@dataclass
class MarcacaoJornada:
    cpf: str
    nome: str
    dt: datetime
    tp: str  # "E" (entrada) ou "S" (saída)


def _parse_marca(data_str: str, hora_str: Optional[str]) -> Optional[datetime]:
    if not hora_str:
        return None
    dig = _so_digitos(hora_str)
    if len(dig) < 3:
        return None
    dig = dig[:4].zfill(4)
    try:
        return datetime.strptime(f"{data_str} {dig[:2]}:{dig[2:4]}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _mapa_cpf(conn) -> dict:
    mapa = {}
    for nome, cpf_enc in conn.execute("SELECT nome, cpf FROM funcionarios").fetchall():
        if not nome:
            continue
        mapa[nome.strip().upper()] = _so_digitos(decifrar_cpf(cpf_enc)) if cpf_enc else ""
    return mapa


def coletar_jornada(mes: int, ano: int) -> tuple[list, set]:
    """Retorna (marcações E/S com CPF ordenadas por data/hora, nomes sem CPF)."""
    ini = f"{ano:04d}-{mes:02d}-01"
    fim = f"{ano:04d}-{mes:02d}-31"
    marcs: list = []
    sem_cpf: set = set()

    with get_connection() as conn:
        cpf_por_nome = _mapa_cpf(conn)

        def resolver(nome):
            cpf = cpf_por_nome.get((nome or "").strip().upper())
            if not cpf:
                sem_cpf.add((nome or "").strip())
                return None
            return cpf

        # Consolidado por dia → pares entrada/saída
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
            # (horário, tipo) na ordem natural do dia
            for hora, tp in ((entrada, "E"), (alm_ida, "S"),
                             (alm_ret, "E"), (saida, "S")):
                dt = _parse_marca(data_str, hora)
                if dt:
                    marcs.append(MarcacaoJornada(cpf, nm, dt, tp))

        # Batidas individuais do app (tipo indica E/S)
        try:
            app_rows = conn.execute(
                "SELECT nome, tipo, timestamp FROM registros_app "
                "WHERE substr(timestamp,1,7) = ?",
                (f"{ano:04d}-{mes:02d}",),
            ).fetchall()
        except Exception:
            app_rows = []
        for nome, tipo, ts in app_rows:
            cpf = resolver(nome)
            if not cpf:
                continue
            try:
                dt = datetime.strptime(str(ts)[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            tp = "S" if "sa" in str(tipo).lower() else "E"
            marcs.append(MarcacaoJornada(cpf, nome, dt, tp))

    marcs.sort(key=lambda m: (m.cpf, m.dt))
    return marcs, sem_cpf


# ── Montagem (pura, testável) ────────────────────────────────────────────────

def montar_aej(marcacoes: list, empresa: dict, contratual: dict, ptrp: dict,
               gerado_em: Optional[datetime] = None) -> tuple[str, dict]:
    """Monta o texto completo do AEJ a partir de marcações E/S."""
    gerado_em = gerado_em or datetime.now()

    if marcacoes:
        data_ini = min(m.dt for m in marcacoes).date()
        data_fim = max(m.dt for m in marcacoes).date()
    else:
        data_ini = data_fim = gerado_em.date()

    # Vínculos distintos por CPF → id sequencial
    vinculos: dict = {}
    for m in marcacoes:
        vinculos.setdefault(m.cpf, m.nome)
    ordenados = sorted(vinculos.items(), key=lambda kv: kv[1])
    id_por_cpf = {cpf: i for i, (cpf, _) in enumerate(ordenados, start=1)}

    linhas = []

    # 01 - Cabeçalho
    linhas.append(_linha(
        "01", empresa["tipo_id"], _so_digitos(empresa["cnpj_cpf"]),
        _so_digitos(empresa.get("caepf")), _so_digitos(empresa.get("cno")),
        empresa["razao"], _data(data_ini), _data(data_fim),
        _dh(gerado_em), VERSAO_LEIAUTE,
    ))

    # 02 - REP utilizado (REP-A)
    linhas.append(_linha("02", "1", "2", _NUM_ACORDO_AUSENTE))

    # 03 - Vínculos
    for cpf, nome in ordenados:
        linhas.append(_linha("03", id_por_cpf[cpf], cpf, nome))

    # 04 - Horário contratual (único)
    linhas.append(_linha(
        "04", _COD_HORARIO, contratual["dur_minutos"],
        _hora(contratual["entrada1"]), _hora(contratual["saida1"]),
        _hora(contratual.get("entrada2", "")), _hora(contratual.get("saida2", "")),
    ))

    # 05 - Marcações (seq entrada/saída resetada por dia)
    qt05 = 0
    from itertools import groupby
    chave = lambda m: (m.cpf, m.dt.date())
    for (cpf, _dia), grupo in groupby(marcacoes, key=chave):
        e_seq = 0
        for m in grupo:
            if m.tp == "E":
                e_seq += 1
                seq = e_seq
                cod = _COD_HORARIO if seq == 1 else ""
            else:
                seq = e_seq if e_seq >= 1 else 1
                cod = ""
            linhas.append(_linha(
                "05", id_por_cpf[cpf], _dh(m.dt), "1", m.tp, seq, "O", cod, "",
            ))
            qt05 += 1

    # 08 - Identificação do PTRP
    linhas.append(_linha(
        "08", ptrp["nome"], ptrp["versao"], ptrp["tipo_id_dev"],
        _so_digitos(ptrp["idt_dev"]), ptrp["razao_dev"], ptrp.get("email", ""),
    ))

    # 99 - Trailer
    linhas.append(_linha(
        "99", 1, 1, len(ordenados), 1, qt05, 0, 0, 1,
    ))

    # Assinatura
    linhas.append(_TEXTO_ASSINATURA.ljust(100))

    texto = "\r\n".join(linhas) + "\r\n"
    meta = {
        "marcacoes": qt05,
        "vinculos": len(ordenados),
        "data_ini": data_ini,
        "data_fim": data_fim,
    }
    return texto, meta


def gerar_aej(mes: int, ano: int, empresa: dict, contratual: dict,
              ptrp: dict) -> tuple[str, dict]:
    marcs, sem_cpf = coletar_jornada(mes, ano)
    texto, meta = montar_aej(marcs, empresa, contratual, ptrp)
    meta["sem_cpf"] = sorted(n for n in sem_cpf if n)
    return texto, meta


def nome_arquivo_aej(empresa: dict) -> str:
    return f"AEJ{_so_digitos(empresa.get('cnpj_cpf'))}.txt"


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


def aba_aej(com_cabecalho: bool = True) -> None:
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
            "AEJ — Arquivo Eletrônico de Jornada (Portaria 671/2021)",
            subtitulo="Jornada apurada (par do AFD) no leiaute legal do MTE — versão 001.",
            icone="🗓️",
        )
    else:
        st.caption("Arquivo Eletrônico de Jornada: a jornada apurada (par do AFD) no leiaute legal do MTE — versão 001.")

    st.warning(
        "⚠️ **AEJ reconstituído** a partir dos registros de ponto. Usa um horário "
        "contratual padrão (editável abaixo) — o sistema não guarda horário "
        "contratual formal por funcionário. Não substitui um PTRP homologado."
    )

    hoje = date.today()
    c1, c2 = st.columns(2)
    with c1:
        mes = int(st.selectbox("Mês de referência", list(range(1, 13)),
                               index=hoje.month - 1, format_func=MESES_DICT.get, key="aej_mes"))
    with c2:
        ano = int(st.number_input("Ano", value=hoje.year, min_value=2015,
                                  max_value=hoje.year, step=1, key="aej_ano"))

    st.divider()
    st.markdown("**Empregador**")
    c3, c4 = st.columns([1, 3])
    with c3:
        tipo_lbl = st.selectbox("Identificador", ["CNPJ", "CPF"], key="aej_tipo")
    with c4:
        cnpj = st.text_input(f"{tipo_lbl} do empregador",
                             value=_config("empresa_cnpj"),
                             placeholder="00.000.000/0001-00", key="aej_cnpj")
    razao = st.text_input("Razão social / nome",
                          value=_config("empresa_nome"), key="aej_razao")

    st.markdown("**Horário contratual padrão** (aplicado a todos)")
    h1, h2, h3, h4, h5 = st.columns(5)
    with h1:
        ent1 = st.text_input("Entrada", value=_config("horario_inicio", "08:00"), key="aej_e1")
    with h2:
        sai1 = st.text_input("Saída almoço", value="12:00", key="aej_s1")
    with h3:
        ent2 = st.text_input("Volta almoço", value="13:00", key="aej_e2")
    with h4:
        sai2 = st.text_input("Saída", value=_config("horario_fim", "17:00"), key="aej_s2")
    with h5:
        dur = int(st.number_input("Jornada (min)", value=int(float(_config("jornada_padrao", "8")) * 60),
                                  min_value=0, max_value=1440, step=30, key="aej_dur"))

    email_dev = st.text_input("E-mail do responsável/desenvolvedor (registro PTRP)",
                              value=_config("empresa_email"), key="aej_email")

    if not _so_digitos(cnpj):
        st.info("ℹ️ Informe o CNPJ/CPF do empregador para gerar o AEJ.")
        return

    empresa = {"tipo_id": "1" if tipo_lbl == "CNPJ" else "2",
               "cnpj_cpf": cnpj, "caepf": "", "cno": "", "razao": razao}
    contratual = {"dur_minutos": dur, "entrada1": ent1, "saida1": sai1,
                  "entrada2": ent2, "saida2": sai2}
    try:
        from config import Config as _Cfg
        _versao = _Cfg.VERSAO
    except Exception:
        _versao = "2026.10"
    ptrp = {"nome": "Sistema Kitagawa", "versao": _versao,
            "tipo_id_dev": "1" if tipo_lbl == "CNPJ" else "2",
            "idt_dev": cnpj, "razao_dev": razao, "email": email_dev}

    if st.button("🗓️ Gerar AEJ do mês", type="primary",
                 width="stretch", key="aej_gerar"):
        try:
            texto, meta = gerar_aej(mes, ano, empresa, contratual, ptrp)
        except Exception as e:
            _exibir_erro(e, ctx="gerar o arquivo AEJ")
            return

        if meta["marcacoes"] == 0:
            st.warning(f"Nenhuma marcação de ponto encontrada em {mes:02d}/{ano}.")
            return

        st.success(
            f"✅ {meta['marcacoes']} marcação(ões) de {meta['vinculos']} "
            f"vínculo(s) — período {meta['data_ini']} a {meta['data_fim']}."
        )
        if meta["sem_cpf"]:
            with st.expander(f"⚠️ {len(meta['sem_cpf'])} funcionário(s) sem CPF "
                             "(excluídos do AEJ)", expanded=False):
                st.write(", ".join(meta["sem_cpf"]))

        _dl("⬇️ Baixar AEJ (.txt)",
            data=texto.encode("latin-1", errors="replace"),
            file_name=nome_arquivo_aej(empresa),
            mime="text/plain",
            key="aej_dl")
