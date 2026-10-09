"""Funções de apoio: normalização de nomes, leitura de quantidades, datas e classes."""
from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date, datetime

UNIDADES = ["L", "KG", "G", "ML", "DOSE", "UN", "BOMBONA", "BAG"]

EMBALAGENS = ["Bombona", "Bag", "Galão", "Frasco", "Saco", "Caixa", "Balde", "Tambor", "IBC", "Pacote"]

DOSE_UNIDADES = ["L/ha", "kg/ha", "g/ha", "mL/ha", "dose/ha"]

# Classificação toxicológica (ANVISA, RDC 294/2019)
CLASSES_TOXICOLOGICAS = [
    "Categoria 1 – Extremamente tóxico",
    "Categoria 2 – Altamente tóxico",
    "Categoria 3 – Moderadamente tóxico",
    "Categoria 4 – Pouco tóxico",
    "Categoria 5 – Improvável de causar dano agudo",
    "Não classificado",
]

CLASSES = [
    "Herbicida",
    "Inseticida",
    "Fungicida",
    "Acaricida",
    "Nematicida",
    "Biológico",
    "Fertilizante / Foliar",
    "Adjuvante",
    "Regulador / Hormônio",
    "Atendimento Especial",
    "Outros",
]


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def chave(texto) -> str:
    """Chave de comparação: sem acento, maiúscula, só letras e números ('TE-AX ' == 'te ax')."""
    if texto is None:
        return ""
    return re.sub(r"[^A-Z0-9]", "", sem_acento(str(texto)).upper())


def limpar_nome(texto) -> str:
    """Nome para exibição: sem espaços sobrando, em maiúsculas."""
    if texto is None:
        return ""
    return re.sub(r"\s+", " ", str(texto)).strip().upper()


def texto_ou_none(valor):
    if valor is None:
        return None
    s = re.sub(r"\s+", " ", str(valor)).strip()
    return s or None


# ---------------------------------------------------------------- quantidades

_RE_QTD = re.compile(r"(-?\d+(?:[.,]\d+)*)\s*([A-Za-zÀ-ú]*)")

_UNIDADE_ALIAS = {
    "L": ("L", 1), "LT": ("L", 1), "LTS": ("L", 1), "LITRO": ("L", 1), "LITROS": ("L", 1),
    "ML": ("L", 0.001),
    "KG": ("KG", 1), "KGS": ("KG", 1), "K": ("KG", 1), "QUILO": ("KG", 1), "QUILOS": ("KG", 1),
    "G": ("KG", 0.001), "GR": ("KG", 0.001), "GRS": ("KG", 0.001), "GRAMAS": ("KG", 0.001),
    "UN": ("UN", 1), "UND": ("UN", 1), "UNID": ("UN", 1), "UNIDADE": ("UN", 1), "UNIDADES": ("UN", 1),
    "DOSE": ("DOSE", 1), "DOSES": ("DOSE", 1), "DS": ("DOSE", 1),
    "BOMBONA": ("BOMBONA", 1), "BOMBONAS": ("BOMBONA", 1), "BB": ("BOMBONA", 1),
    "BAG": ("BAG", 1), "BAGS": ("BAG", 1), "BIGBAG": ("BAG", 1),
    "CX": ("UN", 1), "PC": ("UN", 1), "PCT": ("UN", 1), "SC": ("UN", 1), "SACO": ("UN", 1),
}


def _numero_br(s: str) -> float:
    if "," in s:  # vírgula decimal: 1.234,5 / 2,8 / 1,500
        return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):  # 1.500 = mil e quinhentos
        return float(s.replace(".", ""))
    return float(s)


def ler_quantidade(valor) -> tuple[float | None, str | None]:
    """'2,8 KG ' -> (2.8, 'KG'); '700 G' -> (0.7, 'KG'); '500 ML' -> (0.5, 'L'); 40 -> (40.0, None)."""
    if valor is None:
        return None, None
    if isinstance(valor, (int, float)):
        return float(valor), None
    s = str(valor).strip().upper()
    if not s:
        return None, None
    m = _RE_QTD.search(s)
    if not m:
        return None, None
    try:
        numero = _numero_br(m.group(1))
    except ValueError:
        return None, None
    sufixo = sem_acento(m.group(2)).upper()
    if sufixo in _UNIDADE_ALIAS:
        unidade, fator = _UNIDADE_ALIAS[sufixo]
        return round(numero * fator, 4), unidade
    return numero, None


# ---------------------------------------------------------------- datas

def _fim_do_mes(ano: int, mes: int) -> date:
    return date(ano, mes, calendar.monthrange(ano, mes)[1])


def _ano(a: str) -> int:
    n = int(a)
    return n + 2000 if n < 100 else n


def ler_data(valor) -> date | None:
    """Datas de lançamento: datetime, 'dd/mm/aaaa', 'dd/mm/aa'."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", str(valor))
    if not m:
        return None
    try:
        d = date(_ano(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return d if 2000 <= d.year <= 2100 else None


def ler_validade(valor) -> tuple[date | None, str | None]:
    """Validade como aparece na planilha. Retorna (data, observação original).

    '09/27' -> 30/09/2027; '27/12/25 (VENCIDO)' -> 27/12/2025; 'VENCIDO' -> (None, 'VENCIDO');
    '5 L 06/26  3L 08/25' -> a mais próxima (08/2025).
    """
    if valor is None:
        return None, None
    if isinstance(valor, datetime):
        return valor.date(), None
    if isinstance(valor, date):
        return valor, None
    if isinstance(valor, (int, float)):
        return None, None  # número solto na coluna de validade não é data
    s = str(valor).strip().upper()
    if not s:
        return None, None
    datas = []
    for m in re.finditer(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s):
        try:
            datas.append(date(_ano(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            pass
    if not datas:
        for m in re.finditer(r"(?<![\d/])(\d{1,2})/(\d{2,4})(?![\d/])", s):
            mes = int(m.group(1))
            if 1 <= mes <= 12:
                datas.append(_fim_do_mes(_ano(m.group(2)), mes))
    obs = s if (not datas or not re.fullmatch(r"[\d/ ]+", s)) else None
    return (min(datas) if datas else None), obs


# ---------------------------------------------------------------- classes

_REGRAS_CLASSE = [
    ("HERBIC", "Herbicida"),
    ("24 D", "Herbicida"),
    ("INSET", "Inseticida"),
    ("ATRATIVO", "Inseticida"),
    ("ACARIC", "Acaricida"),
    ("ACAREC", "Acaricida"),
    ("NEMAT", "Nematicida"),
    ("FUNG", "Fungicida"),
    ("BACT", "Biológico"),
    ("RIZOBAC", "Biológico"),
    ("BIOLOG", "Biológico"),
    ("ADJUV", "Adjuvante"),
    ("OLEO", "Adjuvante"),
    ("ESPUMANTE", "Adjuvante"),
    ("PERFORMA", "Adjuvante"),
    ("REGUL", "Regulador / Hormônio"),
    ("MATURADOR", "Regulador / Hormônio"),
    ("HORMON", "Regulador / Hormônio"),
    ("CRECIMENTO", "Regulador / Hormônio"),
    ("CRESCIMENTO", "Regulador / Hormônio"),
    ("FERTIL", "Fertilizante / Foliar"),
    ("FOLIAR", "Fertilizante / Foliar"),
    ("FOSFORO", "Fertilizante / Foliar"),
    ("POTASSIO", "Fertilizante / Foliar"),
]


def normalizar_classe(texto) -> str | None:
    """'INSETECIDA /ACARECIDA ' -> 'Inseticida'; 'fertilizante orgânico' -> 'Fertilizante / Foliar'."""
    if texto is None:
        return None
    s = sem_acento(str(texto)).upper().strip()
    if not s or re.fullmatch(r"[\d/ ]+", s):
        return None
    for trecho, classe in _REGRAS_CLASSE:
        if trecho in s:
            return classe
    return "Outros"


def fmt_moeda(valor) -> str:
    """1234.5 -> 'R$ 1.234,50'."""
    try:
        if valor is None or valor != valor:  # None ou NaN
            return ""
        txt = f"{float(valor):,.2f}"
    except (TypeError, ValueError):
        return ""
    return "R$ " + txt.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_qtd(valor: float | None, unidade: str | None = None) -> str:
    if valor is None:
        return "-"
    txt = f"{valor:,.3f}".rstrip("0").rstrip(".")
    txt = txt.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{txt} {unidade}" if unidade else txt
