"""Portal do Colaborador — autoatendimento por link pessoal (token HMAC).

Cada funcionário acessa por um link pessoal ``?portal=<token>`` (token
HMAC-SHA256 estável, reusando a chave secreta do sistema — mesmo padrão do
QR Ponto). O acesso ocorre **antes** do login de admin: `processar_portal_se_presente()`
é chamado no boot do app (como `processar_qr_se_presente`) e, havendo token
válido, renderiza o portal do colaborador e encerra o script (`st.stop`).

No portal o colaborador vê o próprio holerite e espelho de ponto, seus saldos
(banco de horas + férias) e pode abrir solicitações de férias/abono que caem no
workflow de Aprovações. Toda consulta é escopada ao nome validado pelo token —
não há como acessar dados de outro funcionário.

A aba `aba_portal_colaborador()` (menu, restrita a admin/RH) gera e distribui os
links pessoais.
"""

from __future__ import annotations

import base64
import calendar
import functools
import hashlib
import hmac
import io
import time
from datetime import date
from typing import Optional

import pandas as pd

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.qrponto import _chave_secreta
except ImportError:
    from qrponto import _chave_secreta

try:
    from utils.formatadores import formatar_data
except ImportError:
    from formatadores import formatar_data


def _fmt_data(v) -> str:
    """Data no padrão dd-mm-aaaa para exibição no portal."""
    return formatar_data(v, "%d-%m-%Y")


# ── Token pessoal (estável, sem estado no banco) ─────────────────────────────

def _chave() -> bytes:
    """Chave secreta como bytes, com fallback determinístico.

    Blinda contra `_chave_secreta()` retornar algo não-bytes (ex.: `st.secrets`
    substituído por Mock em testes) — nesse caso usa o hostname.
    """
    try:
        k = _chave_secreta()
        if isinstance(k, (bytes, bytearray)):
            return bytes(k)
    except Exception:
        pass
    import socket
    return hashlib.sha256(b"kitagawa-portal-" + socket.gethostname().encode()).digest()[:32]


def _assinatura(nome_norm: str, versao: int = 1) -> str:
    """Versão 1 = assinatura original (links já distribuídos continuam valendo);
    a partir da 2 ("Gerar link novo" no RH) a versão entra na assinatura e o link antigo morre."""
    msg = nome_norm if versao <= 1 else f"{nome_norm}|v{versao}"
    return hmac.new(_chave(), msg.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _versao_link(nome_norm: str) -> int:
    try:
        from utils.portal_acesso import versao
    except ImportError:
        from portal_acesso import versao
    return versao(nome_norm)


def gerar_token_portal(nome: str) -> str:
    """Token = base64url(nome) + '.' + HMAC-SHA256(chave, nome[+versão])[:32]."""
    nome_norm = nome.strip()
    corpo = base64.urlsafe_b64encode(nome_norm.encode("utf-8")).decode().rstrip("=")
    return f"{corpo}.{_assinatura(nome_norm, _versao_link(nome_norm))}"


def validar_token_portal(token: str) -> Optional[str]:
    """Retorna o nome se o token for íntegro, senão None."""
    if not token or "." not in token:
        return None
    corpo, sig = token.rsplit(".", 1)
    try:
        pad = corpo + "=" * (-len(corpo) % 4)
        nome = base64.urlsafe_b64decode(pad.encode()).decode("utf-8")
    except Exception:
        return None
    if hmac.compare_digest(sig, _assinatura(nome.strip(), _versao_link(nome.strip()))):
        return nome
    return None


def _base_url() -> str:
    try:
        import streamlit as st
        u = str(st.secrets.get("APP_BASE_URL", "") or "")
        if u:
            return u.rstrip("/")
    except Exception:
        pass
    return ""


def _qr_png(texto: str) -> bytes:
    """QR code (PNG) do link pessoal — vazio se a biblioteca qrcode não estiver instalada."""
    try:
        import io
        import qrcode
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
        qr.add_data(texto)
        qr.make(fit=True)
        buf = io.BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return b""


def url_portal(nome: str) -> str:
    tok = gerar_token_portal(nome)
    base = _base_url()
    return f"{base}/?portal={tok}" if base else f"?portal={tok}"


# ── Dados (escopados ao nome validado) ───────────────────────────────────────

# ── Leituras guardadas enquanto o Portal é desenhado ─────────────────────────
# Cada clique no Portal refaz a tela inteira (as 10 abas) e, no Turso, cada consulta é uma ida pela
# internet: medido 35 conexões / 222 comandos SQL por clique. Dentro do Portal (só quando
# _painel_colaborador liga "_portal_memo" na sessão) as leituras valem por _TTL_PORTAL segundos;
# depois de uma ação do colaborador a memória é esvaziada. Telas do RH e testes leem sempre do banco.
_TTL_PORTAL = 60


def _memo_portal():
    try:
        import streamlit as st
        memo = st.session_state.get("_portal_memo")
    except Exception:
        return None
    return memo if isinstance(memo, dict) else None  # streamlit simulado nos testes devolve outra coisa


def _no_portal(fn):
    @functools.wraps(fn)
    def _lido(*args, **kw):
        memo = _memo_portal()
        if memo is None:
            return fn(*args, **kw)
        chave = (fn.__qualname__, repr(args), repr(sorted(kw.items())))
        agora = time.monotonic()
        g = memo.get(chave)
        if g is None or agora - g[0] > _TTL_PORTAL:
            g = (agora, fn(*args, **kw))
            memo[chave] = g
        v = g[1]
        if isinstance(v, pd.DataFrame):
            return v.copy()
        return dict(v) if isinstance(v, dict) else (list(v) if isinstance(v, list) else v)
    return _lido


@_no_portal
def cadastro(nome: str) -> dict:
    try:
        from abas.tab_holerite import _dados_cadastrais
    except ImportError:
        from tab_holerite import _dados_cadastrais
    return _dados_cadastrais(nome) or {}


@_no_portal
def registros_ponto(nome: str, comp: str) -> pd.DataFrame:
    try:
        from abas.tab_holerite import _registros_ponto
    except ImportError:
        from tab_holerite import _registros_ponto
    return _registros_ponto(nome, comp)


@_no_portal
def batidas(nome: str, data_iso: str) -> dict:
    try:
        from utils.aprovacao import batidas_do_dia
    except ImportError:
        from aprovacao import batidas_do_dia
    return batidas_do_dia(nome, data_iso)


@_no_portal
def assinaturas_pendentes(nome: str) -> list:
    try:
        from utils.assinaturas import listar
    except ImportError:
        from assinaturas import listar
    return listar(status="pendente", funcionario=nome)


@_no_portal
def saldo_banco_horas(nome: str):
    try:
        from utils.banco_horas import obter_saldo
    except ImportError:
        from banco_horas import obter_saldo
    return obter_saldo(nome)


@_no_portal
def _ferias_do_funcionario(nome: str) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT * FROM ferias WHERE UPPER(TRIM(nome_funcionario))=UPPER(TRIM(?)) "
                "ORDER BY rowid DESC", conn, params=[nome],
            )
    except Exception:
        return pd.DataFrame()


@_no_portal
def _competencias_disponiveis(nome: str) -> list[str]:
    """Competências (``AAAA-MM``) trabalhadas pelo funcionário, até o mês atual,
    mais recentes primeiro. Base da aba Holerite — nada de meses futuros.

    Une duas fontes: meses com registro de ponto (``registros``) e meses com
    folha processada (``folha_mensal``), para que meses anteriores sem ponto
    batido mas com salário lançado também gerem holerite."""
    limite = date.today().strftime("%Y-%m")
    comps: set[str] = set()
    try:
        with get_connection() as conn:
            for (c,) in conn.execute(
                "SELECT DISTINCT substr(data,1,7) FROM registros "
                "WHERE nome=? AND substr(data,1,7) <= ?",
                (nome, limite),
            ).fetchall():
                if c:
                    comps.add(c)
            for (c,) in conn.execute(
                "SELECT DISTINCT printf('%04d-%02d', ano, mes) AS comp "
                "FROM folha_mensal WHERE funcionario=? AND comp <= ?",
                (nome, limite),
            ).fetchall():
                if c:
                    comps.add(c)
    except Exception:
        pass
    return sorted(comps, reverse=True)


@_no_portal
def _escala_do_mes(nome: str, ano: int, mes: int) -> dict[int, str]:
    """Mapa {dia_do_mês: status} da escala do funcionário.

    Replica a precedência do "Calendário Completo de Escalas" (aba Escala):
    férias (tabela ``ferias``) > override manual (tabela ``escala``) > ciclo
    computado (``verificar_status_escala`` a partir de ``tipo_escala`` +
    ``data_admissao``). Ler só a tabela ``escala`` perderia os dias que a aba
    Escala calcula pelo ciclo — que é o que a maioria dos funcionários tem.
    """
    try:
        from utils.calculos import verificar_status_escala
    except ImportError:
        try:
            from calculos import verificar_status_escala
        except ImportError:
            verificar_status_escala = None

    overrides: dict[str, str] = {}
    tipo_escala = data_admissao = None
    ferias_periodos: list = []

    try:
        with get_connection() as conn:
            try:
                row = conn.execute(
                    "SELECT tipo_escala, data_admissao FROM funcionarios "
                    "WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) LIMIT 1", (nome,),
                ).fetchone()
                if row:
                    tipo_escala, data_admissao = row[0], row[1]
            except Exception:
                pass
            try:
                for data_str, status in conn.execute(
                    "SELECT data, status FROM escala "
                    "WHERE UPPER(TRIM(nome))=UPPER(TRIM(?)) AND data LIKE ?",
                    (nome, f"{ano}-{mes:02d}%"),
                ).fetchall():
                    s = (status or "").strip()
                    if s and s.lower() not in ("nan", "none"):
                        overrides[str(data_str)[:10]] = s
            except Exception:
                pass
            try:
                for di, df in conn.execute(
                    "SELECT data_inicio, data_fim FROM ferias "
                    "WHERE UPPER(TRIM(nome_funcionario))=UPPER(TRIM(?))", (nome,),
                ).fetchall():
                    try:
                        ferias_periodos.append(
                            (date.fromisoformat(str(di)[:10]),
                             date.fromisoformat(str(df)[:10])))
                    except (ValueError, TypeError):
                        continue
            except Exception:
                pass
    except Exception:
        return {}

    ndias = calendar.monthrange(ano, mes)[1]
    out: dict[int, str] = {}
    for dia in range(1, ndias + 1):
        d = date(ano, mes, dia)
        status = None
        for d_i, d_f in ferias_periodos:            # 1) férias
            if d_i <= d <= d_f:
                status = "Férias"
                break
        if status is None:                          # 2) override manual
            status = overrides.get(d.strftime("%Y-%m-%d"))
        if status is None and verificar_status_escala is not None:  # 3) ciclo
            try:
                res = verificar_status_escala(d, data_admissao, tipo_escala)
                status = res if res not in (None, "", "nan") else "Folga"
            except Exception:
                status = None
        if status:
            out[dia] = status
    return out


@_no_portal
def _beneficios_do_funcionario(nome: str) -> pd.DataFrame:
    """Benefícios ativos do funcionário com valor e desconto no mês corrente."""
    try:
        try:
            from utils.beneficios import calcular_beneficios_folha
        except ImportError:
            from beneficios import calcular_beneficios_folha
        df = calcular_beneficios_folha()
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty or "funcionario" not in df.columns:
        return pd.DataFrame()
    return df[df["funcionario"].astype(str).str.strip().str.upper()
              == nome.strip().upper()].copy()


@_no_portal
def _solicitacoes_do_funcionario(nome: str) -> pd.DataFrame:
    """Histórico de solicitações abertas pelo próprio funcionário."""
    try:
        try:
            from utils.aprovacao import listar_solicitacoes
        except ImportError:
            from aprovacao import listar_solicitacoes
        return listar_solicitacoes(funcionario=nome, limite=100)
    except Exception:
        return pd.DataFrame()


# ── Comunicados do RH ────────────────────────────────────────────────────────

def _garantir_comunicados() -> None:
    """Cria comunicados_rh se ausente (resiliência caso a migração não tenha rodado)."""
    try:
        with get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS comunicados_rh (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    titulo     TEXT NOT NULL,
                    mensagem   TEXT NOT NULL,
                    destaque   INTEGER NOT NULL DEFAULT 0,
                    ativo      INTEGER NOT NULL DEFAULT 1,
                    criado_em  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
                )
            """)
    except Exception:
        pass


@_no_portal
def listar_comunicados_ativos() -> pd.DataFrame:
    _garantir_comunicados()
    try:
        with get_connection() as conn:
            return pd.read_sql(
                "SELECT id, titulo, mensagem, destaque, criado_em FROM comunicados_rh "
                "WHERE ativo=1 ORDER BY destaque DESC, criado_em DESC", conn,
            )
    except Exception:
        return pd.DataFrame()


def criar_comunicado(titulo: str, mensagem: str, destaque: bool = False) -> int:
    _garantir_comunicados()
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO comunicados_rh (titulo, mensagem, destaque) VALUES (?,?,?)",
            (titulo.strip(), mensagem.strip(), 1 if destaque else 0),
        )
        return cur.lastrowid or 0


def desativar_comunicado(id_: int) -> None:
    _garantir_comunicados()
    with get_connection() as conn:
        conn.execute("UPDATE comunicados_rh SET ativo=0 WHERE id=?", (int(id_),))


@functools.lru_cache(maxsize=1)
def _icones_pwa() -> tuple[str, str]:
    """Ícones 192/512 do app em data: URL, compactados (64 cores) para não pesar no celular."""
    from pathlib import Path
    from PIL import Image
    pasta = Path(__file__).resolve().parent.parent / "pwa"
    saida = []
    for arq, lado in (("icon-192.png", 192), ("icon-512.png", 512)):
        img = Image.open(pasta / arq).convert("RGBA").resize((lado, lado))
        buf = io.BytesIO()
        img.quantize(colors=64, method=Image.Quantize.FASTOCTREE).save(buf, "PNG", optimize=True)
        saida.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())
    return saida[0], saida[1]


def _resumo_solicitacao(tipo: str, dados: dict) -> str:
    """Texto curto do pedido para o aviso: qual documento, que período, que data."""
    if tipo == "documento":
        return dados.get("documento", "")
    if tipo == "ajuste_ponto":
        return _fmt_data(dados.get("data"))
    if tipo == "documento_pessoal":
        return dados.get("documento", "")
    if tipo == "adiantamento":
        return f"R$ {float(dados.get('valor') or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if tipo == "folha_ponto":
        papel = "papel entregue" if dados.get("folha_fisica") == "recebida" else "entregue o papel ao RH"
        return f"{int(dados.get('mes', 0)):02d}/{dados.get('ano', '')} · {papel}"
    if tipo == "epi":
        return f"{dados.get('quantidade', 1)}x {dados.get('epi', '')} ({dados.get('tamanho', '')})"
    if tipo == "correcao_cadastral":
        rotulos = [c.get("rotulo") or c.get("campo", "") for c in dados.get("correcoes") or []]
        return ", ".join(rotulos) or dados.get("campo", "")
    ini = dados.get("data_inicio") or dados.get("inicio") or dados.get("data_original") or dados.get("data")
    fim = dados.get("data_fim") or dados.get("fim") or dados.get("data_nova")
    if ini and fim and fim != ini:
        return f"{_fmt_data(ini)} a {_fmt_data(fim)}"
    return _fmt_data(ini) if ini else ""


@_no_portal
def _consulta(sql: str, params: list) -> pd.DataFrame:
    """SELECT → DataFrame (via cursor.description: libsql não tem row_factory); vazio se a tabela não existir."""
    try:
        with get_connection() as conn:
            cur = conn.execute(sql, params)
            cols = [d[0] for d in cur.description] if cur.description else []
            return pd.DataFrame(cur.fetchall(), columns=cols)
    except Exception:
        return pd.DataFrame()


def _prazo(data_txt, hoje: date) -> str:
    """'🔴 vencido há 3 dias' / '🟡 vence em 20 dias' / '🟢 em dia' / '' sem data."""
    try:
        d = pd.to_datetime(str(data_txt)[:10], errors="coerce")
        if pd.isna(d):
            return ""
        dias = (d.date() - hoje).days
    except Exception:
        return ""
    if dias < 0:
        return f"🔴 vencido há {-dias} dia{'s' if dias != -1 else ''}"
    if dias <= 30:
        return "🟡 vence hoje" if dias == 0 else f"🟡 vence em {dias} dia{'s' if dias != 1 else ''}"
    return "🟢 em dia"


# Cores por status da escala (fundo, texto)
_STATUS_CORES = {
    "folga":    ("#3b82f6", "#ffffff"),
    "f":        ("#3b82f6", "#ffffff"),
    "trabalho": ("#e5e7eb", "#111827"),
    "férias":   ("#f59e0b", "#111827"),
    "ferias":   ("#f59e0b", "#111827"),
    "atestado": ("#f97316", "#ffffff"),
    "falta":    ("#ef4444", "#ffffff"),
    "dispensa": ("#9ca3af", "#111827"),
}


def _feriados_do_mes(ano: int, mes: int) -> dict[int, str]:
    """{dia: nome do feriado} cadastrados na aba Feriados para o mês."""
    df = _consulta("SELECT data, descricao FROM feriados WHERE data LIKE ?", [f"{ano}-{mes:02d}%"])
    out = {}
    for _, r in df.iterrows():
        try:
            out[int(str(r["data"])[8:10])] = str(r["descricao"] or "Feriado")
        except (ValueError, TypeError):
            continue
    return out


_MESES_NOME = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
               "Setembro", "Outubro", "Novembro", "Dezembro"]


def _fonte_png(tamanho: int, negrito: bool = False):
    """Fonte TrueType com acentos (a padrão do Pillow não tem "á", "é"...): Vera do reportlab,
    DejaVu do matplotlib ou, em último caso, a padrão."""
    from pathlib import Path
    from PIL import ImageFont
    candidatos = []
    try:
        import reportlab
        pasta = Path(reportlab.__file__).parent / "fonts"
        candidatos.append(pasta / ("VeraBd.ttf" if negrito else "Vera.ttf"))
    except Exception:
        pass
    try:
        import matplotlib
        pasta = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
        candidatos.append(pasta / ("DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf"))
    except Exception:
        pass
    for arq in candidatos:
        if arq.is_file():
            return ImageFont.truetype(str(arq), tamanho)
    return ImageFont.load_default(size=tamanho)


def _calendario_png(nome: str, ano: int, mes: int, escala: dict[int, str],
                    feriados: dict[int, str], dia_hoje: int | None) -> bytes:
    """Calendário do mês em PNG (mesmas cores da tela; hoje contornado; feriados marcados)."""
    from PIL import Image, ImageDraw, ImageFont
    cel_w, cel_h, marg, topo = 130, 96, 24, 118
    semanas = calendar.monthcalendar(ano, mes)
    larg = marg * 2 + cel_w * 7
    alt = topo + cel_h * len(semanas) + 70
    img = Image.new("RGB", (larg, alt), "#ffffff")
    d = ImageDraw.Draw(img)
    f_tit, f_sub, f_dia, f_txt, f_peq = (_fonte_png(s, s in (26, 22)) for s in (26, 16, 22, 14, 12))

    d.text((marg, 18), f"Apontamento — {_MESES_NOME[mes - 1]}/{ano}", font=f_tit, fill="#1a3550")
    d.text((marg, 54), nome.title(), font=f_sub, fill="#4b5563")
    for i, sem in enumerate(["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]):
        d.text((marg + i * cel_w + cel_w / 2, topo - 18), sem, font=f_txt, fill="#6b7280", anchor="mm")

    for li, semana in enumerate(semanas):
        for ci, dia in enumerate(semana):
            if not dia:
                continue
            x0, y0 = marg + ci * cel_w + 4, topo + li * cel_h + 4
            x1, y1 = x0 + cel_w - 8, y0 + cel_h - 8
            status = escala.get(dia, "")
            bg, fg = _STATUS_CORES.get(status.lower(), ("#f3f4f6", "#111827")) if status else ("#f9fafb", "#9ca3af")
            hoje_cel = dia == dia_hoje
            d.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=bg,
                                outline="#1e5099" if hoje_cel else "#e5e7eb", width=4 if hoje_cel else 1)
            d.text((x0 + 10, y0 + 8), str(dia), font=f_dia, fill=fg)
            if status:
                d.text(((x0 + x1) / 2, y0 + 50), status[:12], font=f_txt, fill=fg, anchor="mm")
            if dia in feriados:
                d.text(((x0 + x1) / 2, y1 - 14), feriados[dia][:16], font=f_peq, fill="#b91c1c", anchor="mm")
            if hoje_cel:
                d.text((x1 - 10, y0 + 10), "HOJE", font=f_peq, fill="#1e5099", anchor="ra")

    d.text((marg, alt - 44), "Folga (azul) · Trabalho (cinza) · Férias (amarelo) · Atestado (laranja) · "
                             "Falta (vermelho) · nome em vermelho = feriado · contorno azul = hoje",
           font=f_peq, fill="#6b7280")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _calendario_pdf(nome: str, ano: int, mes: int, png: bytes) -> bytes:
    """O mesmo calendário do PNG numa página A4 deitada, com o cabeçalho padrão do sistema."""
    try:
        from utils.pdf_base import KitagawaPDF
    except ImportError:
        from pdf_base import KitagawaPDF
    pdf = KitagawaPDF(titulo=f"APONTAMENTO — {_MESES_NOME[mes - 1].upper()}/{ano}", subtitulo=nome.title())
    pdf.orientacao = "L"
    pdf.alias_nb_pages()
    pdf.add_page(orientation="L")
    largura = pdf.w - 2 * pdf.margem
    pdf.image(io.BytesIO(png), x=pdf.margem, y=pdf.get_y() + 2, w=largura)
    return bytes(pdf.output())


def _gerar_ics_escala(nome: str, ano: int, mes: int, escala: dict[int, str]) -> bytes:
    """Gera um .ics (iCalendar) com a escala do mês como eventos de dia inteiro.

    Exclui dias normais de 'Trabalho' para não poluir a agenda pessoal — mantém
    folgas, férias, atestados, dispensas e faltas. Importável no Google Agenda,
    Apple Calendar e Outlook.
    """
    def _esc(t: str) -> str:
        return (t.replace("\\", "\\\\").replace(";", "\\;")
                 .replace(",", "\\,").replace("\n", "\\n"))

    stamp = date.today().strftime("%Y%m%d") + "T000000Z"
    linhas = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//Kitagawa//Portal do Colaborador//PT-BR",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
    ]
    for dia in sorted(escala):
        status = escala[dia]
        if status.lower() in ("trabalho", "t"):
            continue
        try:
            ini = date(ano, mes, dia)
        except ValueError:
            continue
        from datetime import timedelta
        fim = ini + timedelta(days=1)
        linhas += [
            "BEGIN:VEVENT",
            f"UID:kitagawa-{abs(hash(nome)) % 10**8}-{ini.strftime('%Y%m%d')}@kitagawa",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{ini.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{fim.strftime('%Y%m%d')}",
            f"SUMMARY:{_esc(status)} — Escala Kitagawa",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    linhas.append("END:VCALENDAR")
    return ("\r\n".join(linhas) + "\r\n").encode("utf-8")


def _telefone_funcionario(nome: str) -> str:
    try:
        try:
            from abas.tab_holerite import _dados_cadastrais
        except ImportError:
            from tab_holerite import _dados_cadastrais
        return str((_dados_cadastrais(nome) or {}).get("telefone") or "")
    except Exception:
        return ""


def links_whatsapp_portal(nome: str, link: str, telefone: str = "") -> tuple[str, str]:
    """(app, web) com a mensagem do link pessoal. Sem telefone, o WhatsApp abre para escolher o contato."""
    from urllib.parse import quote
    primeiro = (nome.split() or [nome])[0].title()
    texto = quote(
        f"Olá, {primeiro}! Este é o seu link pessoal do Portal do Colaborador Kitagawa:\n{link}\n\n"
        "No primeiro acesso você cria um PIN, confirmando os 4 últimos dígitos do seu CPF. "
        "Não compartilhe este link."
    )
    d = "".join(c for c in telefone if c.isdigit())
    if len(d) in (10, 11):  # DDD + número, sem o 55
        d = "55" + d
    if len(d) not in (12, 13):
        d = ""
    app = f"https://wa.me/{d}?text={texto}" if d else f"https://wa.me/?text={texto}"
    web = (f"https://web.whatsapp.com/send?phone={d}&text={texto}" if d
           else f"https://web.whatsapp.com/send?text={texto}")
    return app, web


# ── Interface (Streamlit) — implementação em utils/portal_colaborador_ui.py ──

def processar_portal_se_presente() -> bool:
    """Facade — implementação em utils/portal_colaborador_ui.py."""
    try:
        from utils.portal_colaborador_ui import processar_portal_se_presente as _fn
    except ImportError:
        from portal_colaborador_ui import processar_portal_se_presente as _fn
    return _fn()


def aba_portal_colaborador() -> None:
    """Facade — implementação em utils/portal_colaborador_ui.py."""
    try:
        from utils.portal_colaborador_ui import aba_portal_colaborador as _fn
    except ImportError:
        from portal_colaborador_ui import aba_portal_colaborador as _fn
    _fn()
