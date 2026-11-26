# =================================================================
# ETL_WEB.PY — Motor ETL adaptado para Streamlit
# Processa st.UploadedFile em vez de caminhos de disco
# =================================================================
import re
import logging
import difflib
from datetime import datetime
import pandas as pd

COLUMN_ALIASES = {
    "DATA":        ["data","dt","date","dat","data lançamento","data abas",
                    "data do lançamento","data abastecimento","emissao","emissão"],
    "PRODUTO":     ["produto","combustivel","combustível","descricao","descrição",
                    "item","tipo combustivel","material"],
    "RESPONSAVEL": ["responsavel","responsável","motorista","condutor","driver",
                    "operador","nome","usuario","solicitante"],
    "PLACA":       ["placa","veiculo","veículo","placa veiculo","placa do veiculo",
                    "identificacao","identificação","tag","placa/frota"],
    "FROTA":       ["frota","nº frota","n frota","num frota","numero frota","fleet"],
    "VALOR":       ["valor","total","custo","r$","preco","preço","valor total",
                    "valor pago","custo total","vlr"],
    "QUANTIDADE":  ["quantidade","qtd","litros","volume","lts","qt",
                    "litros abastecidos","qty"],
    "HORIMETRO":   ["horimetro","horímetro","km","quilometragem","odometro",
                    "odômetro","hodometro","km atual","hora"],
}

DATE_FORMATS = ["%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%Y/%m/%d",
                "%d/%m/%y","%m/%d/%Y","%Y%m%d","%d.%m.%Y"]

# Até a versão 12.1 a importação trocava dia e mês quando o Excel entregava a
# data como "2025-06-01 00:00:00" e o dia era até 12 (01/06 virava 06/01).
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?$")
_EXCEL_EPOCA = datetime(1899, 12, 30)

MANUTENCAO_KW = ["OLEO","FILTRO","LUBRIFICANTE","PECA","PEÇA","PNEU",
                  "REVISAO","REVISÃO","ARLA","STP","LAVAGEM","BORRACHA",
                  "CORREIA","BATERIA","FREIO"]


def identify_category(product_name: str) -> str:
    return ("MANUTENÇÃO"
            if any(k in str(product_name).upper() for k in MANUTENCAO_KW)
            else "ABASTECIMENTO")


class ProcessorETL:

    @staticmethod
    def clean_numeric(value):
        if pd.isna(value) or str(value).strip() in ("","-","N/A","n/a"):
            return 0.0
        s = re.sub(r"[R$\s]", "", str(value).strip())
        if "," in s and "." in s:
            s = (s.replace(".","").replace(",",".")
                 if s.rfind(",") > s.rfind(".") else s.replace(",",""))
        elif "," in s:
            s = s.replace(",",".")
        try:    return float(s)
        except: return 0.0

    @staticmethod
    def parse_date(value):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return None
        if isinstance(value, pd.Timestamp): return value.to_pydatetime()
        if isinstance(value, datetime): return value
        s = str(value).strip()
        if not s:
            return None
        # Data do Excel lida como texto: "2025-06-01 00:00:00" (ano-mês-dia)
        m = _ISO.match(s)
        if m:
            try:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
        # Data do Excel como número de série (ex.: 45809 = 01/06/2025)
        try:
            n = float(s.replace(",", "."))
            if 20000 <= n <= 80000:
                return _EXCEL_EPOCA + pd.Timedelta(days=int(n)).to_pytimedelta()
        except ValueError:
            pass
        for fmt in DATE_FORMATS:
            try: return datetime.strptime(s, fmt)
            except ValueError: pass
        try:
            d = pd.to_datetime(s, dayfirst=True)
            # Texto vazio vira NaT, que quebrava o strftime da importação
            return None if pd.isna(d) else d.to_pydatetime()
        except Exception:
            return None

    @staticmethod
    def parse_date_antigo(value):
        """Leitura da versão 12.1 e anteriores (com o erro de dia/mês).
        Usada só para achar e corrigir lançamentos importados com data trocada."""
        if pd.isna(value): return None
        if isinstance(value, datetime): return value
        if isinstance(value, pd.Timestamp): return value.to_pydatetime()
        s = str(value).strip()
        for fmt in DATE_FORMATS:
            try: return datetime.strptime(s, fmt)
            except ValueError: pass
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                d = pd.to_datetime(s, dayfirst=True)
            return None if pd.isna(d) else d.to_pydatetime()
        except Exception:
            return None

    @classmethod
    def detect_columns(cls, raw_cols):
        mapping, raw_lower = {}, [str(c).lower().strip() for c in raw_cols]
        for canonical, aliases in COLUMN_ALIASES.items():
            best_score, best_raw = 0.0, None
            for rl, ro in zip(raw_lower, raw_cols):
                if rl in aliases:
                    best_raw, best_score = ro, 1.0; break
                m = difflib.get_close_matches(rl, aliases, n=1, cutoff=0.60)
                if m:
                    sc = difflib.SequenceMatcher(None, rl, m[0]).ratio()
                    if sc > best_score:
                        best_score, best_raw = sc, ro
            if best_raw: mapping[canonical] = best_raw
        return mapping

    @classmethod
    def find_header_row(cls, df_raw):
        all_aliases = [a for v in COLUMN_ALIASES.values() for a in v]
        best_row, best_hits = 0, 0
        for i, row in df_raw.head(20).iterrows():
            hits = sum(1 for cell in row if difflib.get_close_matches(
                str(cell).lower().strip(), all_aliases, n=1, cutoff=0.70))
            if hits > best_hits:
                best_hits, best_row = hits, i
        return best_row if best_hits >= 2 else 0

    @staticmethod
    def hash_registro(dv, placa, vl, hor, qtd) -> str:
        return f"{dv.strftime('%Y%m%d')}-{placa}-{vl:.2f}-{hor:.1f}-{qtd:.2f}"

    @classmethod
    def ler_linhas(cls, uploaded_file, filename, stats):
        """Gera (linha, col_map) de todas as abas com DATA e VALOR."""
        try:
            all_sheets = pd.read_excel(
                uploaded_file, sheet_name=None, header=None, dtype=str)
        except Exception as e:
            stats["detalhes"].append(f"[ERRO FATAL] {filename}: {e}")
            stats["erros"] += 1
            return

        for sheet_name, df_raw in all_sheets.items():
            if df_raw.empty: continue
            hr     = cls.find_header_row(df_raw)
            header = df_raw.iloc[hr].tolist()
            df     = df_raw.iloc[hr+1:].copy()
            df.columns = header
            df     = df.reset_index(drop=True)
            df.dropna(how="all", inplace=True)
            col_map = cls.detect_columns(df.columns.tolist())

            if "DATA" not in col_map or "VALOR" not in col_map:
                stats["detalhes"].append(f"[SKIP] '{sheet_name}': DATA/VALOR não detectados")
                continue
            stats["detalhes"].append(f"[OK] '{sheet_name}' → mapeado: {col_map}")

            for _, row in df.iterrows():
                yield row, col_map

    @classmethod
    def campos(cls, row, col_map, filename):
        def texto(campo, padrao):
            # Célula vazia vinha como "NAN"; usa o valor padrão
            v = row.get(col_map.get(campo, ""))
            if v is None or pd.isna(v) or not str(v).strip():
                return padrao
            return str(v).upper().strip()
        return dict(
            bruto_data = row.get(col_map.get("DATA")),
            vl      = cls.clean_numeric(row.get(col_map.get("VALOR",""), 0)),
            placa   = texto("PLACA", filename.split(".")[0].upper())[:20],
            produto = texto("PRODUTO", "DESCONHECIDO"),
            resp    = texto("RESPONSAVEL", "S/I"),
            frota   = texto("FROTA", "S/F"),
            qtd     = cls.clean_numeric(row.get(col_map.get("QUANTIDADE",""), 0)),
            hor     = cls.clean_numeric(row.get(col_map.get("HORIMETRO",""), 0)),
        )

    @classmethod
    def process_uploaded_file(cls, uploaded_file, filename, db_engine,
                               placas_conhecidas=None) -> dict:
        stats = {"inseridos": 0, "duplicados": 0, "erros": 0, "detalhes": []}
        for row, col_map in cls.ler_linhas(uploaded_file, filename, stats):
            c = cls.campos(row, col_map, filename)
            dv = cls.parse_date(c["bruto_data"])
            vl, placa, produto, resp, frota, qtd, hor = (
                c["vl"], c["placa"], c["produto"], c["resp"], c["frota"], c["qtd"], c["hor"])
            if dv is None or vl == 0: continue
            hv = cls.hash_registro(dv, placa, vl, hor, qtd)

            ok = db_engine.inserir_registro(
                dv.strftime("%Y-%m-%d"), produto, resp, placa, frota,
                vl, qtd, hor, identify_category(produto), filename, hv,
                historico=False)

            if ok:   stats["inseridos"]  += 1
            else:    stats["duplicados"] += 1

        return stats

    @classmethod
    def corrigir_datas_arquivo(cls, uploaded_file, filename, db_engine) -> dict:
        """Reenvio de uma planilha já importada: acha os lançamentos que a
        versão antiga gravou com dia e mês trocados e corrige a data.
        Não cria lançamentos novos."""
        stats = {"corrigidos": 0, "ja_certos": 0, "nao_encontrados": 0,
                 "erros": 0, "detalhes": []}
        for row, col_map in cls.ler_linhas(uploaded_file, filename, stats):
            c = cls.campos(row, col_map, filename)
            novo = cls.parse_date(c["bruto_data"])
            antigo = cls.parse_date_antigo(c["bruto_data"])
            if novo is None or antigo is None or c["vl"] == 0:
                continue
            if novo.date() == antigo.date():
                stats["ja_certos"] += 1
                continue
            hash_antigo = cls.hash_registro(antigo, c["placa"], c["vl"], c["hor"], c["qtd"])
            hash_novo = cls.hash_registro(novo, c["placa"], c["vl"], c["hor"], c["qtd"])
            r = db_engine.corrigir_data_registro(hash_antigo, novo.strftime("%Y-%m-%d"),
                                                 hash_novo)
            if r == "corrigido":
                stats["corrigidos"] += 1
                stats["detalhes"].append(
                    f"[OK] {c['placa']} {antigo:%d/%m/%Y} → {novo:%d/%m/%Y}")
            elif r == "nao_encontrado":
                stats["nao_encontrados"] += 1
            else:
                stats["erros"] += 1
                stats["detalhes"].append(f"[ERRO] {c['placa']} {antigo:%d/%m/%Y}: {r}")
        return stats


def km_por_litro(v: pd.DataFrame) -> float:
    """Consumo de um veículo (km ou horas por litro) pelos abastecimentos.

    O primeiro abastecimento não entra na conta: os litros dele foram
    gastos antes da primeira leitura do horímetro. Abastecimentos sem
    horímetro (0) ficam de fora: com eles o "rodado" contava desde o zero.
    """
    v = v[(v["categoria"] == "ABASTECIMENTO") & (v["horimetro"] > 0)].sort_values("horimetro")
    if len(v) < 2:
        return 0.0
    litros = v["quantidade"].iloc[1:].sum()
    rodado = v["horimetro"].max() - v["horimetro"].min()
    return rodado / litros if litros > 0 and rodado > 0 else 0.0


def detectar_anomalias_consumo(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identifica lançamentos de abastecimento com valores muito acima da média
    histórica do veículo (desvio > 40%), útil para auditoria e prevenção de fraudes.
    """
    if df.empty or "valor" not in df.columns or "placa" not in df.columns:
        return pd.DataFrame()
    abast = df[df["categoria"] == "ABASTECIMENTO"].copy()
    if abast.empty:
        return pd.DataFrame()
    media_placa = abast.groupby("placa")["valor"].transform("mean")
    desvio = (abast["valor"] - media_placa).abs() / media_placa.replace(0, 1)
    return abast[desvio > 0.40]


def detectar_anomalias_horimetro(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identifica leituras de horímetro regressivas (menores que a anterior)
    ou saltos irreais (> 5.000 unidades de diferença).
    """
    if df.empty or "horimetro" not in df.columns or "placa" not in df.columns:
        return pd.DataFrame()
    df_val = df[df["horimetro"] > 0].copy()
    if df_val.empty:
        return pd.DataFrame()
    df_val["data"] = pd.to_datetime(df_val["data"], errors="coerce")
    anomalias = []
    for placa, grupo in df_val.groupby("placa"):
        grupo = grupo.sort_values("data")
        h = grupo["horimetro"].values
        for i in range(1, len(h)):
            diff = h[i] - h[i-1]
            if diff < 0 or diff > 5000:
                anomalias.append(grupo.iloc[i])
    return pd.DataFrame(anomalias) if anomalias else pd.DataFrame()
