# -*- coding: utf-8 -*-
"""
Sistema de Importação de Dados - KITAGAWA V2
Importa funcionários, registros de ponto e calendários mensais do Excel

Autor: Sistema KITAGAWA
Versão: 2.1 - Refatorada e Otimizada
"""

import pandas as pd
import re
# ✅ SUG 9: import random removido — era usado apenas em distribuir_extras_resumo,
# que foi reescrita com distribuição proporcional determinística.
import logging
from datetime import datetime
from typing import Dict, List, Tuple, Optional, Any
try:
    from utils.db import DB_NAME, get_connection
except ImportError:
    from db import DB_NAME, get_connection
try:
    from config import Config
except ImportError:
    class _FinanceFallback:
        SALARIO_MINIMO_BR = 1518.00
    class Config:  # type: ignore
        class finance(_FinanceFallback): pass

logger = logging.getLogger(__name__)  # propaga ao logger raiz configurado em config.py


# =====================================================
# UTILITÁRIOS DE LIMPEZA E NORMALIZAÇÃO
# =====================================================


class DataCleaner:
    """Classe para limpeza e normalização de dados"""

    @staticmethod
    def limpar_texto(texto: Any) -> Optional[str]:
        """Remove espaços extras e normaliza texto"""
        if pd.isna(texto):
            return None
        texto = str(texto).strip()
        return texto if texto and texto.upper() != "NAN" else None

    @staticmethod
    def limpar_valor_monetario(valor: Any) -> float:
        """
        Limpa e converte valores monetários para float
        Exemplos: "R$ 1.500,00" -> 1500.00
        """
        if pd.isna(valor):
            return 0.0

        valor_str = str(valor).strip()
        valor_str = re.sub(r"[R\$\s]", "", valor_str)

        # Detecta formato brasileiro vs internacional
        if "," in valor_str and "." in valor_str:
            if valor_str.rfind(",") > valor_str.rfind("."):
                valor_str = valor_str.replace(".", "").replace(",", ".")
            else:
                valor_str = valor_str.replace(",", "")
        elif "," in valor_str:
            valor_str = valor_str.replace(",", ".")

        try:
            return float(valor_str)
        except (ValueError, TypeError):
            return 0.0

    @staticmethod
    def formatar_data(data: Any) -> Optional[str]:
        """Converte datas para formato YYYY-MM-DD"""
        if pd.isna(data):
            return None

        if isinstance(data, pd.Timestamp):
            return data.strftime("%Y-%m-%d")

        texto = str(data).strip()
        formatos = ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"]

        for fmt in formatos:
            try:
                dt = datetime.strptime(texto, fmt)
                return dt.strftime("%Y-%m-%d")
            except (ValueError, TypeError):
                continue

        return None


# =====================================================
# MAPEAMENTO DE COLUNAS
# =====================================================


class ColumnMapper:
    """Gerencia mapeamento de colunas do Excel para o banco"""

    FUNCIONARIOS_MAP = {
        "NOME": "nome",
        "NOME COMPLETO": "nome",
        "FUNCIONARIO": "nome",
        "FUNCIONÁRIO": "nome",
        "CARGO": "funcao",
        "FUNÇÃO": "funcao",
        "FUNCAO": "funcao",
        "TURNO": "turno",
        "HORARIO": "turno",
        "ESCALA": "tipo_escala",
        "TIPO ESCALA": "tipo_escala",
        "ADMISSAO": "data_admissao",
        "ADMISSÃO": "data_admissao",
        "DATA ADMISSAO": "data_admissao",
        "DATA DE ADMISSAO": "data_admissao",
        "MATRICULA": "matricula",
        "MATRÍCULA": "matricula",
        "SALARIO": "salario_base",
        "SALÁRIO": "salario_base",
        "SALARIO BASE": "salario_base",
        "SALÁRIO BASE": "salario_base",
        "EQUIPE": "equipe",
        "TIME": "equipe",
        "SETOR": "equipe",
        "EMAIL": "email",
        "E-MAIL": "email",
        "TELEFONE": "telefone",
        "FONE": "telefone",
        "CELULAR": "telefone",
    }

    @staticmethod
    def normalizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
        """Normaliza nomes de colunas do DataFrame"""
        df.columns = [str(c).strip().upper() for c in df.columns]
        return df.rename(columns=ColumnMapper.FUNCIONARIOS_MAP)


# =====================================================
# PROCESSADOR DE CALENDÁRIO MENSAL
# =====================================================


class CalendarioProcessor:
    """Processa abas de calendário mensal do Excel"""

    MESES = {
        "janeiro": 1,
        "fevereiro": 2,
        "marco": 3,
        "março": 3,
        "abril": 4,
        "maio": 5,
        "junho": 6,
        "julho": 7,
        "agosto": 8,
        "setembro": 9,
        "outubro": 10,
        "novembro": 11,
        "dezembro": 12,
    }

    MAPA_EVENTOS = {
        "FOLGA": "FOLGA",
        "F": "FOLGA",
        "DESC": "FOLGA",
        "ATESTADO": "ATESTADO",
        "A": "ATESTADO",
        "ATEST": "ATESTADO",
        "FALTA": "FALTA",
        "DISPENSA": "DISPENSA",
        "DISP": "DISPENSA",
    }

    def extrair_mes_ano(self, nome_aba: str) -> Tuple[Optional[int], Optional[int]]:
        """Extrai mês e ano do nome da aba"""
        nome_lower = nome_aba.lower().strip()

        mes = next((v for k, v in self.MESES.items() if k in nome_lower), None)

        match = re.search(r"20\d{2}", nome_lower)
        ano = int(match.group(0)) if match else datetime.now().year

        return mes, ano

    def processar_aba_mensal(self, df: pd.DataFrame, mes: int, ano: int) -> List[Dict]:
        """
        Processa aba de calendário mensal (formato horizontal com dias 1-31)

        LÓGICA:
        - Célula vazia ou "-" = TRABALHO (8h normais)
        - Texto (Folga, Atestado) = Evento especial (0h)
        - Número = Horas trabalhadas
        """
        registros = []

        # Remove linhas completamente vazias
        df = df.dropna(how="all")
        df.columns = df.columns.astype(str)

        # Identifica colunas que são dias (1 a 31)
        colunas_dias = [
            c for c in df.columns if c.strip().isdigit() and 1 <= int(c) <= 31
        ]

        # Primeira coluna é o nome do funcionário
        col_nome = df.columns[0]

        for _, row in df.iterrows():
            nome = str(row[col_nome]).strip().upper()

            # Ignora linhas sem nome válido
            if not nome or nome in ["NAN", "NONE", "TOTAL", "FUNCIONÁRIO"]:
                continue

            # Processa cada dia do mês
            for dia_str in colunas_dias:
                dia = int(dia_str)
                valor = row[dia_str]

                try:
                    data = datetime(ano, mes, dia).date()
                    registro = self._processar_valor_dia(nome, str(data), valor)

                    if registro:
                        registros.append(registro)

                except (ValueError, TypeError):
                    # Data inválida (ex: 31 de fevereiro)
                    continue

        return registros

    def _processar_valor_dia(self, nome: str, data: str, valor: Any) -> Optional[Dict]:
        """
        Processa o valor de uma célula do calendário

        REGRAS:
        - Vazio ou "-" = Trabalho (8h)
        - Folga/Atestado/Falta = 0h com observação
        - Número = Horas trabalhadas
        """
        # Normaliza o valor
        valor_str = str(valor).strip().upper() if pd.notna(valor) else ""

        # Célula vazia ou "-" = TRABALHO
        if valor_str in ["", "NAN", "-", "0"]:
            return {
                "nome": nome,
                "data": data,
                "entrada": "08:00",
                "saida": "17:00",
                "normal": 8.0,
                "extra_50": 0.0,
                "extra_100": 0.0,
                "adicional_noturno": 0.0,
                "total_horas": 8.0,
                "observacao": "Trabalho",
            }

        # Identifica eventos especiais
        evento = self.MAPA_EVENTOS.get(valor_str)

        if evento:
            return {
                "nome": nome,
                "data": data,
                "entrada": None,
                "saida": None,
                "normal": 0.0,
                "extra_50": 0.0,
                "extra_100": 0.0,
                "adicional_noturno": 0.0,
                "total_horas": 0.0,
                "observacao": evento,
            }

        # Verifica se é um número (horas trabalhadas)
        try:
            horas = float(valor_str.replace(",", "."))
            return {
                "nome": nome,
                "data": data,
                "entrada": "08:00",
                "saida": None,
                "normal": min(horas, 8.0),
                "extra_50": max(0.0, horas - 8.0),
                "extra_100": 0.0,
                "adicional_noturno": 0.0,
                "total_horas": horas,
                "observacao": "Trabalho",
            }
        except (ValueError, TypeError):
            # Valor desconhecido - ignora
            return None

    def distribuir_extras_resumo(
        self, df_resumo: pd.DataFrame, registros_mes: List[Dict]
    ) -> List[Dict]:
        """
        Distribui horas extras do resumo mensal nos dias de trabalho.

        Pega o total de "HORAS EXTRAS" da aba de resumo e distribui
        proporcionalmente nos dias de trabalho (quem trabalhou mais recebe mais).
        ✅ FIX: era random.choice() — distribuição aleatória e não determinística,
        o que gerava valores diferentes a cada recálculo (inaceitável para folha).
        """
        df_resumo.columns = [str(c).strip().upper() for c in df_resumo.columns]

        col_nome = "FUNCIONÁRIO" if "FUNCIONÁRIO" in df_resumo.columns else "NOME"
        col_extra = "HORAS EXTRAS"

        if col_extra not in df_resumo.columns:
            logger.warning("Coluna 'HORAS EXTRAS' não encontrada no resumo")
            return registros_mes

        for _, row in df_resumo.iterrows():
            nome_func = str(row.get(col_nome, "")).upper().strip()

            try:
                total_extra = float(row.get(col_extra, 0) or 0)
            except (ValueError, TypeError):
                total_extra = 0

            if total_extra <= 0:
                continue

            # Filtra dias de trabalho do funcionário
            dias_trabalho = [
                r
                for r in registros_mes
                if r["nome"] == nome_func and r["observacao"] == "Trabalho"
            ]

            if not dias_trabalho:
                logger.warning(
                    "Funcionário %s não tem dias de trabalho para distribuir extras",
                    nome_func,
                )
                continue

            # ✅ FIX: distribuição proporcional às horas normais (determinística)
            # em vez de random.choice() que gerava valores diferentes a cada recálculo.
            total_base = sum(float(d.get("total_horas", 0)) for d in dias_trabalho)
            extras_restantes = total_extra

            for i, dia in enumerate(dias_trabalho):
                horas_dia = float(dia.get("total_horas", 0))
                if i == len(dias_trabalho) - 1:
                    quota = round(extras_restantes, 2)
                else:
                    quota = round(
                        (horas_dia / total_base) * total_extra if total_base > 0
                        else total_extra / len(dias_trabalho),
                        2
                    )
                    extras_restantes -= quota
                dia["extra_50"] = round(dia.get("extra_50", 0) + quota, 2)
                dia["total_horas"] = round(dia.get("total_horas", 0) + quota, 2)

        return registros_mes


# =====================================================
# IMPORTADOR PRINCIPAL
# =====================================================


class ExcelImporter:
    """Classe principal para importação de dados Excel"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_NAME
        self.cleaner = DataCleaner()
        self.calendario_processor = CalendarioProcessor()

    def importar_funcionarios(self, arquivo_excel) -> Dict[str, Any]:
        """
        Importa funcionários de arquivo Excel
        Procura aba 'Funcionários' ou usa a primeira aba
        """
        resultado = {
            "sucesso": False,
            "total_linhas": 0,
            "importados": 0,
            "duplicados": 0,
            "erros": [],
        }

        try:
            # Tenta ler aba específica de funcionários
            try:
                df = pd.read_excel(arquivo_excel, sheet_name="Funcionários")
            except Exception:
                df = pd.read_excel(arquivo_excel, sheet_name=0)

            df = df.dropna(how="all")
            resultado["total_linhas"] = len(df)

            if resultado["total_linhas"] == 0:
                resultado["erros"].append("Arquivo vazio")
                return resultado

            # Normaliza colunas
            df = ColumnMapper.normalizar_colunas(df)

            # Processa dados
            df = self._processar_funcionarios(df)

            # Importa para o banco
            with get_connection() as conn:
                cursor = conn.cursor()

                for _, row in df.iterrows():
                    try:
                        # Verifica duplicados
                        cursor.execute(
                            "SELECT id FROM funcionarios WHERE nome=?", (row["nome"],)
                        )

                        if cursor.fetchone():
                            resultado["duplicados"] += 1
                        else:
                            # Prepara dados para inserção
                            dados = {
                                "nome": row["nome"],
                                "funcao": row.get("funcao", "OPERADOR"),
                                "turno": row.get("turno", "T.A"),
                                "tipo_escala": row.get("tipo_escala", "5X2"),
                                "data_admissao": row.get("data_admissao", "2025-01-01"),
                                "salario_base": row.get("salario_base", Config.finance.SALARIO_MINIMO_BR),
                                "equipe": row.get("equipe", "GERAL"),
                                "matricula": row.get(
                                    "matricula", f"MAT{hash(row['nome']) % 100000:05d}"
                                ),
                                "data_inicio_escala": row.get(
                                    "data_admissao", "2025-01-01"
                                ),
                                "status": "Ativo",
                            }

                            colunas = ",".join(dados.keys())
                            placeholders = ",".join(["?"] * len(dados))

                            # INSERT OR IGNORE — evita duplicatas silenciosas
                            # em re-imports da mesma planilha (chave UNIQUE: matricula)
                            sql = f"INSERT OR IGNORE INTO funcionarios ({colunas}) VALUES ({placeholders})"
                            cursor.execute(sql, list(dados.values()))
                            if cursor.rowcount:
                                resultado["importados"] += 1

                    except Exception as e:
                        resultado["erros"].append(
                            f"Erro ao importar {row.get('nome', 'desconhecido')}: {e}"
                        )

                # commit automático via get_connection()
                resultado["sucesso"] = True

        except Exception as e:
            resultado["erros"].append(f"Erro geral: {e}")

        return resultado

    def _processar_funcionarios(self, df: pd.DataFrame) -> pd.DataFrame:
        """Processa e limpa dados de funcionários"""
        # Limpa nome
        df["nome"] = df["nome"].apply(self.cleaner.limpar_texto)
        df = df[df["nome"].notna()]

        # Limpa outros campos
        if "funcao" in df.columns:
            df["funcao"] = df["funcao"].apply(self.cleaner.limpar_texto)

        if "salario_base" in df.columns:
            df["salario_base"] = df["salario_base"].apply(
                self.cleaner.limpar_valor_monetario
            )

        if "data_admissao" in df.columns:
            df["data_admissao"] = df["data_admissao"].apply(self.cleaner.formatar_data)

        return df

    def validar_estrutura_excel(self, df: pd.DataFrame) -> Tuple[bool, str]:
        """Valida se a planilha tem estrutura mínima esperada"""
        # ✅ FIX: faltava 'self' — método de instância sem o parâmetro causaria
        # TypeError ao chamar importer.validar_estrutura_excel(df).
        colunas_obrigatorias = ["nome"]

        colunas_presentes = df.columns.str.lower().str.strip()

        for col in colunas_obrigatorias:
            if col not in colunas_presentes:
                return False, f"Coluna obrigatória ausente: {col}"

        if df.empty:
            return False, "Planilha vazia"

        return True, "OK"

    def importar_planilha_completa(self, arquivo_excel, sobrescrever: bool = False) -> Dict[str, Any]:
        """
        Importa TODAS as abas do arquivo Excel

        Processa:
        1. Aba 'Funcionários': cadastro de funcionários
        2. Abas de meses (ex: 'outubro_2025'): calendário mensal
        3. Abas 'Dias Trabalhados': resumo com horas extras

        Args:
            sobrescrever: se True, registros duplicados são atualizados;
                          se False (padrão), registros existentes são preservados.
        """
        resultado = {
            "sucesso": False,
            "funcionarios_importados": 0,
            "registros_importados": 0,
            "registros_ignorados": 0,
            "abas_processadas": [],
            "erros": [],
        }

        try:
            with pd.ExcelFile(arquivo_excel) as xls:
                abas = xls.sheet_names

                # 1. FUNCIONÁRIOS
                if "Funcionários" in abas:
                    res_func = self.importar_funcionarios(arquivo_excel)
                    resultado["funcionarios_importados"] = res_func["importados"]
                    resultado["abas_processadas"].append("Funcionários")

                # 2. CALENDÁRIOS MENSAIS
                todos_registros = []
                abas_resumo = []

                for aba in abas:
                    if aba == "Funcionários":
                        continue

                    # Verifica se é aba de mês
                    mes, ano = self.calendario_processor.extrair_mes_ano(aba)

                    if mes:
                        logger.info("Processando calendário: %s", aba)
                        df = pd.read_excel(xls, sheet_name=aba)
                        registros = self.calendario_processor.processar_aba_mensal(
                            df, mes, ano
                        )
                        todos_registros.extend(registros)
                        resultado["abas_processadas"].append(aba)

                    # Guarda abas de resumo para depois
                    elif "DIAS TRABALHADOS" in aba.upper():
                        logger.info("Guardando resumo: %s", aba)
                        df_resumo = pd.read_excel(xls, sheet_name=aba)
                        abas_resumo.append(df_resumo)

                # 3. DISTRIBUI HORAS EXTRAS DO RESUMO
                if abas_resumo:
                    for df_resumo in abas_resumo:
                        todos_registros = (
                            self.calendario_processor.distribuir_extras_resumo(
                                df_resumo, todos_registros
                            )
                        )

                # 4. SALVA TODOS OS REGISTROS
                if todos_registros:
                    res_save = self._salvar_registros(todos_registros, sobrescrever=sobrescrever)
                    resultado["registros_importados"] = res_save["importados"]
                    resultado["registros_ignorados"] = res_save["ignorados"]

                resultado["sucesso"] = True

        except Exception as e:
            resultado["erros"].append(f"Erro ao processar arquivo: {e}")
            logger.error("Erro na importação: %s", e, exc_info=True)

        return resultado

    def _salvar_registros(self, registros: List[Dict], sobrescrever: bool = False) -> dict:
        """
        Salva lista de registros no banco.

        Args:
            registros: lista de dicts com dados de ponto
            sobrescrever: se True, sobrescreve registros existentes (UPSERT);
                          se False (padrão), pula registros já existentes sem aviso silencioso.
        Returns:
            dict com 'importados' e 'ignorados'
        """
        importados = 0
        ignorados = 0

        try:
            with get_connection() as conn:
                cursor = conn.cursor()

                for reg in registros:
                    try:
                        _params = (
                            reg["nome"], reg["data"], reg["entrada"], reg["saida"],
                            reg["normal"], reg["extra_50"], reg["extra_100"],
                            reg["adicional_noturno"], reg["total_horas"], reg["observacao"],
                        )
                        _cols = (
                            "nome, data, entrada, saida, normal, extra_50, extra_100, "
                            "adicional_noturno, total_horas, observacao"
                        )
                        _placeholders = "?, ?, ?, ?, ?, ?, ?, ?, ?, ?"
                        _update_set = (
                            "entrada=excluded.entrada, saida=excluded.saida, "
                            "normal=excluded.normal, extra_50=excluded.extra_50, "
                            "extra_100=excluded.extra_100, "
                            "adicional_noturno=excluded.adicional_noturno, "
                            "total_horas=excluded.total_horas, observacao=excluded.observacao"
                        )

                        if sobrescrever:
                            _sql = (
                                f"INSERT INTO {{t}} ({_cols}) VALUES ({_placeholders}) "
                                f"ON CONFLICT(nome, data) DO UPDATE SET {_update_set}"
                            )
                            # ✅ FIX: grava em ambas as tabelas para manter consistência.
                            # A versão anterior só escrevia em `registros`, deixando
                            # `registros_ponto` (consultada por relatórios legados e pelo
                            # fluxo de sincronização) com dados desatualizados após importação.
                            for t in ("registros", "registros_ponto"):
                                cursor.execute(_sql.format(t=t), _params)
                            importados += 1
                        else:
                            # INSERT OR IGNORE — não sobrescreve silenciosamente
                            _sql_ignore = (
                                f"INSERT OR IGNORE INTO {{t}} ({_cols}) VALUES ({_placeholders})"
                            )
                            cursor.execute(_sql_ignore.format(t="registros"), _params)
                            if cursor.rowcount > 0:
                                cursor.execute(_sql_ignore.format(t="registros_ponto"), _params)
                                importados += 1
                            else:
                                ignorados += 1

                    except Exception as e:
                        logger.error("Erro ao salvar registro de %s: %s", reg.get('nome'), e)
                        continue

                # commit automático via get_connection()

        except Exception as e:
            logger.error("Erro geral ao salvar registros: %s", e)

        return {"importados": importados, "ignorados": ignorados}


# =====================================================
# FUNÇÕES DE COMPATIBILIDADE (APP.PY)
# =====================================================


def importar_da_planilha(file_buffer) -> int:
    """
    Importa funcionários de uma planilha Excel — implementação canônica.

    Resolve aliases de colunas UMA VEZ antes do loop de linhas (sem custo por
    iteração). Suporta planilhas geradas por diferentes versões do modelo ou
    preenchidas manualmente com nomes de coluna ligeiramente diferentes.

    Aliases reconhecidos (após normalização NFKD + lowercase):
      • salário  → "salario base" | "salario_base" | "salario" | "sal" | "salario mensal"
      • admissão → "data_admissao" | "admissao" | "data admissao" | "dt_admissao" | "data de admissao"
      • escala   → "tipo_escala"  | "escala"  | "tipo escala" | "tipo de escala"
      • função   → "funcao" | "cargo" | "funcao cargo" | "funcao/cargo"

    Returns:
        int: número de funcionários inseridos/atualizados com sucesso.

    Note:
        Usa INSERT OR REPLACE para idempotência. CPF é cifrado via Fernet (LGPD)
        quando presente e válido. Commit gerenciado pelo context-manager de
        get_connection() — não chamar conn.commit() manualmente.
    """
    from utils.cpf_cripto import cifrar_cpf, validar_cpf_formato

    sucesso = 0

    _ALIASES: Dict[str, List[str]] = {
        "salario_base":  ["salario base", "salario_base", "salario", "sal", "salario mensal"],
        "data_admissao": ["data_admissao", "admissao", "data admissao", "dt_admissao", "data de admissao"],
        "tipo_escala":   ["tipo_escala",  "escala",  "tipo escala", "tipo de escala"],
        "funcao":        ["funcao", "cargo", "funcao cargo", "funcao/cargo"],
    }

    def _resolver(cols_set: set, aliases: List[str]) -> Optional[str]:
        """Retorna o primeiro alias presente nas colunas, ou None."""
        for alias in aliases:
            if alias in cols_set:
                return alias
        return None

    try:
        df = pd.read_excel(file_buffer)

        # Normalização NFKD + lowercase + colapso de espaços duplos
        df.columns = (
            df.columns.str.strip()
            .str.normalize("NFKD")
            .str.encode("ascii", errors="ignore")
            .str.decode("utf-8")
            .str.lower()
            .str.replace(r"\s+", " ", regex=True)
        )
        cols_set = set(df.columns)

        col_salario  = _resolver(cols_set, _ALIASES["salario_base"])
        col_admissao = _resolver(cols_set, _ALIASES["data_admissao"])
        col_escala   = _resolver(cols_set, _ALIASES["tipo_escala"])
        col_funcao   = _resolver(cols_set, _ALIASES["funcao"])

        logger.info(
            "importar_da_planilha: colunas detectadas → salário=%s, admissão=%s, "
            "escala=%s, função=%s",
            col_salario, col_admissao, col_escala, col_funcao,
        )

        with get_connection() as conn_imp:
            cursor = conn_imp.cursor()

            for _, row in df.iterrows():
                nome = str(row.get("nome", "")).upper().strip()
                _nome_raw = row.get("nome", "")
                if not nome or pd.isna(_nome_raw) or nome in ("NAN", "NONE", ""):
                    continue

                matricula = str(row.get("matricula", "S/M")).strip()

                funcao = (
                    str(row[col_funcao]).upper().strip()
                    if col_funcao else "OPERADOR"
                )
                turno  = str(row.get("turno", "T.A")).upper().strip()
                escala = (
                    str(row[col_escala]).upper().strip()
                    if col_escala else "5X2"
                )
                equipe   = str(row.get("equipe", "GERAL")).upper().strip()
                admissao = (
                    str(row[col_admissao]).strip()
                    if col_admissao and not pd.isna(row.get(col_admissao, float("nan")))
                    else "2025-01-01"
                )
                data_inicio = admissao

                # Salário — limpeza monetária (R$, pontos, vírgulas, nbsp)
                salario_raw = (
                    str(row[col_salario]).strip()
                    if col_salario and not pd.isna(row.get(col_salario, float("nan")))
                    else str(Config.finance.SALARIO_MINIMO_BR)
                )
                salario_limpo = (
                    salario_raw
                    .replace("R$", "").replace("r$", "")
                    .replace("\xa0", "")
                    .replace(".", "")
                    .replace(",", ".")
                    .strip()
                )
                try:
                    salario_final = float(salario_limpo)
                    if salario_final <= 0:
                        salario_final = Config.finance.SALARIO_MINIMO_BR
                except Exception:
                    salario_final = Config.finance.SALARIO_MINIMO_BR

                # CPF — cifrado via Fernet se válido (LGPD art. 11)
                cpf_raw = str(row.get("cpf", "") or "").strip()
                cpf_enc = cifrar_cpf(cpf_raw) if cpf_raw and validar_cpf_formato(cpf_raw) else None

                cursor.execute(
                    """
                    INSERT OR REPLACE INTO funcionarios
                    (nome, funcao, turno, tipo_escala, data_admissao, salario_base,
                     equipe, matricula, data_inicio_escala, cpf, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (nome, funcao, turno, escala,
                     admissao, salario_final, equipe, matricula, data_inicio, cpf_enc, "Ativo"),
                )
                sucesso += 1
            # commit gerenciado pelo context-manager de get_connection()

        try:
            from utils.cache import invalidar
            invalidar("funcionarios")
        except Exception:
            pass

        return sucesso

    except Exception as e:
        logger.exception("importar_da_planilha: erro inesperado — %s", e)
        return sucesso


def importar_dados_excel(arquivo_excel, banco_dados=None):
    """Função de compatibilidade - importa funcionários"""
    importer = ExcelImporter(banco_dados)
    return importer.importar_funcionarios(arquivo_excel)


def processar_planilha_completa(arquivo_excel, banco_dados=None):
    """Importa todas as abas do arquivo Excel"""
    importer = ExcelImporter(banco_dados)
    return importer.importar_planilha_completa(arquivo_excel)


# =====================================================
# GERADOR DE TEMPLATE
# =====================================================


def gerar_template_excel(tipo: str = "funcionarios") -> pd.DataFrame:
    """
    Gera template Excel para importação

    Args:
        tipo: 'funcionarios' ou 'calendario'

    Returns:
        DataFrame com estrutura exemplo
    """
    if tipo == "funcionarios":
        return pd.DataFrame(
            {
                "NOME": ["João Silva", "Maria Santos"],
                "MATRICULA": ["12345", "12346"],
                "CARGO": ["Operador", "Supervisor"],
                "EQUIPE": ["Equipe A", "Equipe B"],
                "TURNO": ["T.A", "T.B"],
                "ESCALA": ["5X2", "6X1"],
                "ADMISSAO": ["01/01/2020", "15/03/2021"],
                "SALARIO BASE": [2500.00, 3500.00],
            }
        )
    else:
        # Template de calendário mensal
        return pd.DataFrame(
            {
                "Funcionário": ["João Silva", "Maria Santos"],
                "1": ["", ""],  # Dia 1
                "2": ["Folga", ""],  # Dia 2
                "3": ["", "Atestado"],  # Dia 3
                # ... até dia 31
            }
        )


# =====================================================
# EXECUÇÃO DIRETA (TESTE)
# =====================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        arquivo = sys.argv[1]

        print("=" * 60)
        print("🚀 IMPORTAÇÃO COMPLETA - KITAGAWA V2")
        print("=" * 60)
        print(f"📁 Arquivo: {arquivo}\n")

        importer = ExcelImporter()
        resultado = importer.importar_planilha_completa(arquivo)

        print("\n📊 RESULTADO:")
        print(f"  ✅ Funcionários importados: {resultado['funcionarios_importados']}")
        print(f"  ✅ Registros importados: {resultado['registros_importados']}")
        print(f"  📋 Abas processadas: {', '.join(resultado['abas_processadas'])}")

        if resultado["erros"]:
            print(f"\n  ❌ Erros ({len(resultado['erros'])}):")
            for erro in resultado["erros"][:5]:
                print(f"    • {erro}")

        print("\n" + "=" * 60)
    else:
        print("Uso: python importar.py <arquivo.xlsx>")


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE 7 — Função pública de importação de funcionários para a UI
# ─────────────────────────────────────────────────────────────────────────────

def importar_funcionarios_excel(arquivo_excel) -> dict:
    """
    Importa lista de funcionários de um arquivo .xlsx.
    Wrapper público para uso direto na aba Funcionários.

    Returns:
        dict com 'importados', 'duplicados', 'total_linhas', 'erros'
    """
    importer = ExcelImporter()
    return importer.importar_funcionarios(arquivo_excel)


def validar_preview_importacao(arquivo) -> dict:
    """
    Lê as primeiras 10 linhas do arquivo e retorna um resumo de validação.
    Puro — sem chamadas Streamlit.

    Returns dict com:
        ok: bool
        total_linhas: int
        preview: DataFrame (até 10 linhas)
        colunas_reconhecidas: dict {coluna_original: campo_interno}
        colunas_ignoradas: list
        erros: list[str]
    """
    resultado: dict = {
        "ok": False,
        "total_linhas": 0,
        "preview": None,
        "colunas_reconhecidas": {},
        "colunas_ignoradas": [],
        "erros": [],
    }
    try:
        df_full = pd.read_excel(arquivo)
        df_full = df_full.dropna(how="all")
        resultado["total_linhas"] = len(df_full)
        resultado["preview"] = df_full.head(10)

        cols_upper = {str(c).strip().upper(): c for c in df_full.columns}
        for col_orig_upper, col_orig in cols_upper.items():
            if col_orig_upper in ColumnMapper.FUNCIONARIOS_MAP:
                resultado["colunas_reconhecidas"][col_orig] = ColumnMapper.FUNCIONARIOS_MAP[col_orig_upper]
            else:
                resultado["colunas_ignoradas"].append(col_orig)

        if "nome" not in resultado["colunas_reconhecidas"].values():
            resultado["erros"].append("Coluna 'NOME' obrigatória não encontrada.")
        if resultado["total_linhas"] == 0:
            resultado["erros"].append("Planilha sem dados.")

        resultado["ok"] = len(resultado["erros"]) == 0
    except Exception as e:
        resultado["erros"].append(f"Erro ao ler arquivo: {e}")
    return resultado


def secao_wizard_importar(arquivo, key_prefix: str = "wiz") -> None:
    """
    Wizard de importação de funcionários com preview e confirmação.
    Mostra 10 linhas + resumo de validação; exige clique em Confirmar antes de importar.

    Args:
        arquivo: objeto de arquivo retornado pelo st.file_uploader
        key_prefix: prefixo único para as chaves de session_state/widgets
    """
    import streamlit as st

    step_key = f"_{key_prefix}_step"
    fname_key = f"_{key_prefix}_fname"

    # Reinicia wizard se o arquivo mudou
    arquivo_nome = getattr(arquivo, "name", str(arquivo))
    if st.session_state.get(fname_key) != arquivo_nome:
        st.session_state[fname_key] = arquivo_nome
        st.session_state[step_key] = 0

    step = st.session_state.get(step_key, 0)

    if step == 0:
        # ── Etapa 1: Preview + validação ──────────────────────────────────────
        with st.spinner("Lendo arquivo…"):
            info = validar_preview_importacao(arquivo)

        if info["erros"]:
            for err in info["erros"]:
                st.error(f"❌ {err}")
            return

        st.caption(
            f"**{info['total_linhas']} linha(s)** encontradas. "
            f"Exibindo as primeiras {min(10, info['total_linhas'])}:"
        )
        st.dataframe(info["preview"], use_container_width=True, hide_index=True)

        # Resumo de mapeamento de colunas
        col_a, col_b = st.columns(2)
        with col_a:
            if info["colunas_reconhecidas"]:
                st.success(
                    "**Colunas reconhecidas:**\n"
                    + "\n".join(
                        f"- {orig} → `{dest}`"
                        for orig, dest in info["colunas_reconhecidas"].items()
                    )
                )
        with col_b:
            if info["colunas_ignoradas"]:
                st.warning(
                    "**Colunas ignoradas (não mapeadas):**\n"
                    + "\n".join(f"- {c}" for c in info["colunas_ignoradas"])
                )

        if st.button("✅ Confirmar e Importar", type="primary",
                     use_container_width=True, key=f"{key_prefix}_confirm"):
            st.session_state[step_key] = 1
            st.rerun()

    else:
        # ── Etapa 2: Executar importação ───────────────────────────────────────
        with st.spinner("Importando funcionários…"):
            try:
                qtd = importar_da_planilha(arquivo)
                if qtd > 0:
                    st.success(f"✅ {qtd} funcionário(s) importado(s) com sucesso!")
                    try:
                        from utils.cache import invalidar
                        invalidar("funcionarios")
                    except Exception:
                        pass
                else:
                    st.warning("⚠️ Nenhum funcionário importado. Verifique o formato.")
            except Exception as e:
                st.error(f"❌ Erro na importação: {e}")

        if st.button("↩️ Importar outro arquivo", key=f"{key_prefix}_reset"):
            st.session_state[step_key] = 0
            st.rerun()


def aba_importar() -> None:
    """Aba standalone do wizard de importação de funcionários."""
    import streamlit as st
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("📥 Importar Funcionários", "Wizard de importação via planilha Excel/CSV")
    arquivo = st.file_uploader(
        "Selecione a planilha (.xlsx ou .csv)",
        type=["xlsx", "xls", "csv"],
        key="importar_arq_standalone",
    )
    if arquivo:
        secao_wizard_importar(arquivo, key_prefix="standalone_wiz")
    else:
        st.info("📎 Faça upload de uma planilha para iniciar o wizard de importação.")
