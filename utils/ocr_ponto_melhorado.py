# -*- coding: utf-8 -*-
import os
# easyocr e torch importados lazily para nao crashar o app se numpy<2 nao
# estiver instalado. O import so ocorre quando a funcao OCR e realmente chamada.
import cv2
import numpy as np
import re
# ✅ FIX: import sqlite3 removido — DatabaseManager.adicionar_funcionario e
# salvar_registros foram reescritos para usar get_connection() / inserir_registro()
# do db.py canônico. sqlite3 não é mais referenciado neste módulo.
import logging
from datetime import date, datetime, time
from typing import List, Dict, Tuple, Optional
from PIL import Image

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Gerencia operações do banco de dados SQLite"""

    def __init__(self, db_path: str = None):
        # ✅ FIX: padrão era "folha_ponto.db" (banco SEPARADO do sistema).
        # Registros salvos lá nunca apareciam nos relatórios, dashboard ou cálculos,
        # pois o sistema lê exclusivamente de ponto_funcionarios.db.
        # Agora usa Config.db.get_db_path() (banco principal) como padrão.
        # db_path ainda pode ser sobrescrito explicitamente para testes isolados.
        if db_path is None:
            try:
                from config import Config as _Cfg
                db_path = str(_Cfg.db.get_db_path())
            except Exception:
                db_path = "ponto_funcionarios.db"
        self.db_path = db_path
        self.criar_tabelas()

    def criar_tabelas(self):
        """
        Garante que as tabelas do banco principal existam.

        ✅ FIX: código anterior criava tabelas com schema legado incompatível
        (chave `funcionario_id` em `registros`, banco separado `folha_ponto.db`).
        Agora que self.db_path aponta para o banco principal, delegamos para
        init_db() — fonte canônica do schema — e criamos apenas a tabela
        `logs_processamento` que é exclusiva do módulo OCR e não existe em init_db.
        """
        try:
            from utils.db import init_db, get_connection
            init_db()
            # Cria tabela de log OCR (exclusiva deste módulo, não em init_db)
            with get_connection() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS logs_processamento (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nome_arquivo TEXT,
                        funcionario TEXT,
                        registros_extraidos INTEGER,
                        status TEXT,
                        mensagem_erro TEXT,
                        data_processamento TIMESTAMP DEFAULT (datetime('now','localtime'))
                    )
                """)
            logger.info("Tabelas OCR verificadas/criadas com sucesso")
        except Exception as e:
            logger.error("Erro ao criar tabelas OCR: %s", e)
            raise

    def adicionar_funcionario(
        self, nome: str, matricula: str = None, cargo: str = None
    ) -> int:
        """Retorna o ID do funcionário pelo nome (banco principal).

        ✅ FIX: usava sqlite3.connect(self.db_path) direto, que abria sem WAL e
        sem commit automático. Agora usa get_connection() canônico.
        """
        try:
            from utils.db import get_connection as _gc
            with _gc() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO funcionarios (nome, matricula, cargo) VALUES (?, ?, ?)",
                    (nome, matricula, cargo),
                )
                row = conn.execute("SELECT id FROM funcionarios WHERE nome = ?", (nome,)).fetchone()
                return row[0] if row else -1
        except Exception as e:
            logger.error("Erro ao adicionar funcionário: %s", e)
            raise

    def salvar_registros(self, registros: List[Dict]) -> Tuple[int, int]:
        """Salva registros de ponto no banco principal. Retorna (salvos, ignorados).

        ✅ FIX: schema legado usava `funcionario_id` (FK) em vez de `nome` TEXT,
        incompatível com a tabela `registros` do sistema principal.
        Agora usa inserir_registro() do db.py — mesmo caminho que o registro manual,
        garantindo que o OCR popule exatamente as mesmas colunas.
        """
        from utils.db import get_connection as _gc, inserir_registro as _ins
        salvos = 0
        ignorados = 0

        try:
            with _gc() as conn:
                for registro in registros:
                    horas = self.calcular_horas_trabalhadas(
                        registro["entrada"],
                        registro["saida"],
                        registro.get("alm_ida"),
                        registro.get("alm_ret"),
                    )

                    def _fmt_time(v):
                        if v is None:
                            return None
                        return v.strftime("%H:%M") if hasattr(v, "strftime") else str(v)[:5]

                    dados = {
                        "nome":            registro["nome"],
                        "data":            registro["data"],
                        "entrada":         _fmt_time(registro.get("entrada")),
                        "saida":           _fmt_time(registro.get("saida")),
                        "almoco_ida":      _fmt_time(registro.get("alm_ida")),
                        "almoco_retorno":  _fmt_time(registro.get("alm_ret")),
                        "total_horas":     round(horas, 2),
                    }

                    if _ins(conn, dados):
                        salvos += 1
                    else:
                        ignorados += 1
                        logger.warning(
                            "Registro duplicado/inválido: %s - %s",
                            registro["nome"], registro["data"],
                        )

            logger.info("OCR salvos: %s, ignorados/duplicados: %s", salvos, ignorados)
            return salvos, ignorados

        except Exception as e:
            logger.error("Erro ao salvar registros OCR: %s", e)
            raise

    @staticmethod
    def calcular_horas_trabalhadas(
        entrada, saida, alm_saida=None, alm_retorno=None
    ) -> float:
        """Calcula total de horas trabalhadas convertendo strings se necessário"""
        from datetime import datetime, time, timedelta

        def converter_para_time(valor):
            if isinstance(valor, time):
                return valor
            if isinstance(valor, str) and ":" in valor:
                try:
                    # Remove espaços e limpa a string antes de converter
                    limpo = valor.strip().split(":")
                    return time(int(limpo[0]), int(limpo[1]))
                except Exception:
                    return None
            return None

        # 1. Converte todos os argumentos usando os nomes corretos da função
        entrada_t = converter_para_time(entrada)
        saida_t = converter_para_time(saida)
        alm_saida_t = converter_para_time(alm_saida)
        alm_retorno_t = converter_para_time(alm_retorno)

        # 2. Início dos cálculos (TUDO deve estar indentado aqui)
        if entrada_t and saida_t:
            hoje = datetime.today()
            entrada_dt = datetime.combine(hoje, entrada_t)
            saida_dt = datetime.combine(hoje, saida_t)

            # Ajuste para turno que vira a noite
            if saida_dt < entrada_dt:
                saida_dt += timedelta(days=1)

            total_delta = saida_dt - entrada_dt

            # Cálculo do intervalo
            if alm_saida_t and alm_retorno_t:
                alm_s_dt = datetime.combine(hoje, alm_saida_t)
                alm_r_dt = datetime.combine(hoje, alm_retorno_t)

                # Ajuste se o almoço for após a meia-noite
                if alm_r_dt < alm_s_dt:
                    alm_r_dt += timedelta(days=1)

                intervalo = alm_r_dt - alm_s_dt
                total_delta -= intervalo

            # Retorna o valor em horas decimais (ex: 8.5)
            return total_delta.total_seconds() / 3600

        return 0.0  # Retorna zero se não houver entrada/saída válida


class OCRProcessor:
    def __init__(self):
        import easyocr  # lazy — evita crash no startup se torch incompativel
        # verbose=False: suprime a barra de progresso do download do modelo, que
        # usa caracteres de bloco (█) e quebra no console cp1252 do Windows.
        self.reader = easyocr.Reader(["pt"], gpu=False, verbose=False)

    # CERTIFIQUE-SE DE QUE O 'self' ESTÁ AQUI:
    def preprocess_image(self, image_buffer, debug=False):
        try:
            # Abre a imagem
            img_pil = Image.open(image_buffer)

            # Se a imagem já for escala de cinza (L), não precisa converter via OpenCV
            if img_pil.mode != "RGB":
                img_pil = img_pil.convert("RGB")

            img = np.array(img_pil)

            # Agora sim convertemos com segurança para o OpenCV processar
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

            # Aumenta o contraste para destacar a caneta
            gray = cv2.equalizeHist(gray)

            # Binarização adaptativa (ajuda muito em fotos com sombras)
            thresh = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
            )

            if debug:
                cv2.imwrite("debug_processamento.png", thresh)

            return thresh

        except Exception as e:
            logger.error("Erro no pré-processamento: %s", e)
            raise

    def extract_text(self, preprocessed_img: np.ndarray) -> str:
        try:
            results = self.reader.readtext(preprocessed_img, detail=0, paragraph=True)

            texto = "\n".join(results)
            logger.info("EasyOCR extraiu %s caracteres", len(texto))

            return texto

        except Exception as e:
            logger.error("Erro na extração de texto: %s", e)
            raise

    def extrair_mes_ano_do_cabecalho(self, text: str) -> Tuple[int, int]:
        """Extrai mês e ano do cabeçalho da folha"""
        # Procura padrões como "Dezembro 2025", "dez/2025", "12/2025"
        meses = {
            "janeiro": 1,
            "jan": 1,
            "fevereiro": 2,
            "fev": 2,
            "março": 3,
            "mar": 3,
            "marco": 3,
            "abril": 4,
            "abr": 4,
            "maio": 5,
            "mai": 5,
            "junho": 6,
            "jun": 6,
            "julho": 7,
            "jul": 7,
            "agosto": 8,
            "ago": 8,
            "setembro": 9,
            "set": 9,
            "outubro": 10,
            "out": 10,
            "novembro": 11,
            "nov": 11,
            "dezembro": 12,
            "dez": 12,
        }

        # Pega as primeiras 500 caracteres (cabeçalho)
        cabecalho = text[:500].lower()

        # Tenta encontrar mês por nome
        mes_encontrado = None
        for nome_mes, num_mes in meses.items():
            if nome_mes in cabecalho:
                mes_encontrado = num_mes
                break

        # Tenta encontrar ano (4 dígitos seguidos)
        anos = re.findall(r"20\d{2}", text[:500])
        ano_encontrado = int(anos[0]) if anos else datetime.now().year

        # Se não encontrou mês, tenta formato numérico
        if not mes_encontrado:
            padrao_data = re.findall(r"(\d{1,2})[/\-](\d{4})", cabecalho)
            if padrao_data:
                mes_encontrado = int(padrao_data[0][0])
                ano_encontrado = int(padrao_data[0][1])

        # Sem mês no cabeçalho: mês atual (a tela pede o mês da folha e passa explícito)
        if not mes_encontrado:
            hoje = datetime.now()
            mes_encontrado, ano_encontrado = hoje.month, hoje.year
            logger.warning("Mês/ano não encontrado, usando o mês atual: %s/%s",
                           mes_encontrado, ano_encontrado)

        logger.info("Mês/Ano extraído: %s/%s", mes_encontrado, ano_encontrado)
        return mes_encontrado, ano_encontrado

    @staticmethod
    def normalizar_texto_ocr(texto: str) -> str:
        texto = texto.upper()

        # Letras que viram números
        texto = texto.replace("O", "0")
        texto = texto.replace("L", "1")
        texto = texto.replace("I", "1")

        # Separadores estranhos → :
        texto = re.sub(r"[\'\*\-]", ":", texto)

        # Remove tudo que não é número, :, espaço ou quebra
        texto = re.sub(r"[^0-9:\n ]", " ", texto)

        # Corrige 0632 → 06:32
        texto = re.sub(r"\b(\d{2})(\d{2})\b", r"\1:\2", texto)

        # Espaços duplicados
        texto = re.sub(r"[ ]{2,}", " ", texto)

        return texto

    def extract_text_with_positions(self, preprocessed_img: np.ndarray):
        results = self.reader.readtext(preprocessed_img, detail=1)
        elementos = []

        logger.debug("DADOS DETECTADOS PELO OCR:")
        for bbox, text, prob in results:
            x_centro = (bbox[0][0] + bbox[1][0]) / 2
            y_centro = (bbox[0][1] + bbox[2][1]) / 2
            elementos.append({"texto": text, "x": x_centro, "y": y_centro})
            logger.debug("  Texto: %-15s | X: %4d | Y: %4d", text, int(x_centro), int(y_centro))

        return elementos

    def parse_horarios(
        self, elementos: list, nome_funcionario: str, text_bruto: str,
        mes: int | None = None, ano: int | None = None,
    ) -> list:
        # Mês/ano da folha: o escolhido na tela; sem ele, o do cabeçalho (ou o atual)
        if not (mes and ano):
            mes, ano = self.extrair_mes_ano_do_cabecalho(text_bruto)
        registros = []

        # 1. Agrupar elementos em linhas por proximidade de Y
        linhas = []
        if not elementos:
            return []

        elementos.sort(key=lambda e: (e["y"], e["x"]))  # Garante ordem de leitura
        linha_atual = [elementos[0]]
        for i in range(1, len(elementos)):
            if (
                abs(elementos[i]["y"] - elementos[i - 1]["y"]) < 25
            ):  # Aumentei para 25 para capturar melhor
                linha_atual.append(elementos[i])
            else:
                linhas.append(linha_atual)
                linha_atual = [elementos[i]]
        linhas.append(linha_atual)

        logger.debug("PROCESSANDO LINHAS RECONSTRUÍDAS (%s):", nome_funcionario)

        for linha in linhas:
            tokens = [e["texto"] for e in linha]
            if not tokens:
                continue

            # Pega o DIA (primeiro número da linha)
            dia_raw = re.sub(r"\D", "", tokens[0])
            if not dia_raw or not (1 <= int(dia_raw) <= 31):
                continue
            dia = int(dia_raw)
            try:
                data_iso = date(int(ano), int(mes), dia).isoformat()
            except ValueError:  # 31 num mês de 30 dias etc.
                continue

            # Processa os demais textos da linha buscando horas
            horarios_encontrados = []
            for t in tokens[1:]:
                texto_limpo = self.limpar_token_hora(t)
                hora_obj = self.validar_hora(texto_limpo)
                if hora_obj:
                    horarios_encontrados.append(hora_obj)

            if len(horarios_encontrados) >= 2:
                # Ordena para garantir: Entrada < Almoço < Saída
                horarios_encontrados.sort()

                registro = {
                    "nome": nome_funcionario,
                    "data": data_iso,
                    "entrada": horarios_encontrados[0].strftime("%H:%M"),
                    "saida": horarios_encontrados[-1].strftime("%H:%M"),
                }
                # Adiciona almoço se houver 4 registros
                if len(horarios_encontrados) >= 4:
                    registro["alm_ida"] = horarios_encontrados[1].strftime("%H:%M")
                    registro["alm_ret"] = horarios_encontrados[2].strftime("%H:%M")

                registros.append(registro)
                logger.debug("✅ LINHA %02d PROCESSADA: %s -> %s",
                             dia, registro['entrada'], registro['saida'])
            else:
                logger.debug("⚠️ LINHA %02d IGNORADA: sem horários em '%s'",
                             dia, ' '.join(tokens))

        return registros

    def normalizar_texto_manual(self, texto):
        texto = texto.upper()
        for char, sub in [("O", "0"), ("L", "1"), ("I", "1"), ("S", "5"), ("G", "6")]:
            texto = texto.replace(char, sub)
        return texto

    def normalizar_texto_ponto(texto):
        # Troca letras comuns que o OCR confunde em campos de hora
        substituicoes = {
            "O": "0",
            "Q": "0",
            "U": "0",
            "L": "1",
            "I": "1",
            "J": "1",
            "B": "8",
            "S": "5",
            "H": ":",
            "*": ":",
            "'": ":",
            "b": "0",
        }
        for char, original in substituicoes.items():
            texto = texto.upper().replace(char, original)
        return texto

    def super_limpeza(self, texto):
        """Transforma letras confusas em números e garante o formato HH:MM"""
        # 1. Converte para maiúsculo e remove espaços
        t = texto.upper().strip()

        # 2. Dicionário de confusão comum (Caneta -> OCR)
        substituicoes = {
            "O": "0",
            "Q": "0",
            "U": "0",
            "D": "0",
            "G": "6",
            "L": "1",
            "I": "1",
            "J": "1",
            "T": "7",
            "S": "5",
            "B": "8",
            "A": "4",
            "H": ":",
            "K": ":",
            "*": ":",
            "W": "12",  # Comum o 12 virar W
            "Aios": "12:00",  # Padrão que vi no seu console
            "BA2": "08:20",
            "OH": "08:",
            ".": ":",
            "'": ":",
        }

        for erro, correcao in substituicoes.items():
            t = t.replace(erro, correcao)

        # 3. Remove qualquer coisa que não seja número ou :
        t = re.sub(r"[^0-9:]", "", t)

        # 4. Tenta formatar se o : sumiu (ex: 0834 -> 08:34)
        if len(t) == 4 and ":" not in t:
            t = f"{t[:2]}:{t[2:]}"

        return t

    def limpar_hora(self, s):
        """Tenta validar a string limpa como um objeto time do Python"""
        try:
            s_limpo = self.super_limpeza(s)
            # Pega apenas o que parece HH:MM
            match = re.search(r"(\d{1,2}):(\d{2})", s_limpo)
            if match:
                h, m = map(int, match.groups())
                if 0 <= h < 24 and 0 <= m < 60:
                    return time(h, m)
        except Exception:
            return None

    def cortar_colunas(self, img, debug=False):
        h, w = img.shape[:2]

        cortes = {
            "dia": (0.00, 0.08),
            "entrada": (0.08, 0.20),
            "alm_ida": (0.20, 0.32),
            "alm_volta": (0.32, 0.44),
            "saida": (0.44, 0.58),
        }

        colunas = {}
        for nome, (x1, x2) in cortes.items():
            col = img[:, int(w * x1) : int(w * x2)]
            colunas[nome] = col

            if debug:
                cv2.imwrite(f"debug_coluna_{nome}.png", col)

        return colunas

    def limpar_token_hora(self, texto: str) -> str:
        """Limpa ruídos e traduz erros comuns de OCR em manuscritos"""
        # Remove espaços e converte para maiúsculo
        t = texto.upper().strip()

        # Dicionário de tradução: O que o OCR lê -> O que realmente é
        traducoes = {
            "J": "1",
            "L": "1",
            "I": "1",
            "[": "1",
            "S": "5",
            "G": "6",
            "B": "8",
            "A": "4",
            "O": "0",
            "Q": "0",
            "U": "0",
            "D": "0",
            "*": ":",
            ".": ":",
            ",": ":",
            "'": ":",
            "H": ":",
            "K": ":",
        }

        for erro, correcao in traducoes.items():
            t = t.replace(erro, correcao)

        # Remove qualquer coisa que não seja número ou dois pontos
        t = re.sub(r"[^0-9:]", "", t)

        # Se o OCR comeu os dois pontos (ex: 1630), insere no lugar certo
        if len(t) == 4 and ":" not in t:
            t = f"{t[:2]}:{t[2:]}"

        return t

    def validar_hora(self, texto_limpo: str) -> Optional[time]:
        """Tenta converter a string limpa em um objeto de hora real"""
        try:
            # Procura o padrão HH:MM
            match = re.search(r"(\d{1,2}):(\d{2})", texto_limpo)
            if match:
                h, m = map(int, match.groups())
                # Ajuste de erros comuns de hora (ex: 46:00 -> 16:00)
                if h >= 24:
                    h = int(str(h)[-2:])  # Pega os últimos 2 dígitos (46 -> 06 ou 16)
                    if h < 0:
                        h = 0

                if 0 <= h < 24 and 0 <= m < 60:
                    return time(h, m)
        except Exception:
            pass
        return None

    @staticmethod
    def validar_registro(registro: Dict) -> bool:
        """Valida consistência lógica dos horários"""
        entrada = registro["entrada"]
        saida = registro["saida"]

        if entrada == saida:
            return False

        # Se tiver almoço, valida
        if registro.get("alm_ida") and registro.get("alm_ret"):
            alm_ida = registro["alm_ida"]
            alm_ret = registro["alm_ret"]

            if alm_ida >= alm_ret:
                return False

            # Almoço deve estar entre entrada e saída (considerando ordem lógica)
            if entrada < saida:  # Mesmo dia
                if not (entrada < alm_ida < alm_ret < saida):
                    return False

        return True


def ler_horarios_folha(image_path: str, nome_funcionario: str,
                       mes: int | None = None, ano: int | None = None) -> List[Dict]:
    """Só lê a folha (não grava nada): [{nome, data, entrada, saida, alm_ida?, alm_ret?}].
    Levanta erro se o OCR não estiver disponível (ex.: easyocr não instalado)."""
    ocr = OCRProcessor()
    with open(image_path, "rb") as f:
        preprocessed = ocr.preprocess_image(f)
    elementos = ocr.extract_text_with_positions(preprocessed)
    if not elementos:
        return []
    text_cabecalho = " ".join([e["texto"] for e in elementos[:15]])
    return ocr.parse_horarios(elementos, nome_funcionario, text_cabecalho, mes=mes, ano=ano)


def processar_folha_ponto(
    image_path: str,
    nome_funcionario: str,
    db_path: str = None,   # ✅ FIX: era "folha_ponto.db" (banco separado) — agora None → banco principal via Config
    debug: bool = False,
    mes: int | None = None,
    ano: int | None = None,
) -> Dict:
    resultado = {
        "sucesso": False,
        "registros_extraidos": 0,
        "registros_salvos": 0,
        "registros_duplicados": 0,
        "mensagem": "",
        "erros": [],
    }

    try:
        logger.info("Processando: %s para %s", image_path, nome_funcionario)
        ocr = OCRProcessor()
        db = DatabaseManager(db_path)   # DatabaseManager já resolve None → banco principal

        if not os.path.exists(image_path):
            resultado["mensagem"] = f"Arquivo não encontrado: {image_path}"
            return resultado

        with open(image_path, "rb") as f:
            preprocessed = ocr.preprocess_image(f, debug=debug)

        # 1. Extrai elementos com coordenadas (A ÚNICA QUE IMPORTA AGORA)
        elementos = ocr.extract_text_with_positions(preprocessed)

        # ✅ FIX BUG 37: print() de debug substituído por logger.debug()
        # Em produção o nível é INFO, então esta saída fica silenciosa.
        # Para ativar: logging.getLogger('ocr_ponto_melhorado').setLevel(logging.DEBUG)
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("ELEMENTOS DETECTADOS POR POSIÇÃO (%s):", nome_funcionario)
            for e in elementos[:20]:
                logger.debug("  Texto: %-15s | PosX: %-5s | PosY: %-5s",
                             e['texto'], e['x'], e['y'])

        if not elementos:
            resultado["mensagem"] = "O OCR não extraiu nada."
            return resultado

        # 2. Gera cabeçalho para extrair mês/ano
        text_cabecalho = " ".join([e["texto"] for e in elementos[:15]])

        # 3. Extrai registros (passando a lista de elementos, não a string)
        registros = ocr.parse_horarios(elementos, nome_funcionario, text_cabecalho, mes=mes, ano=ano)

        resultado["registros_extraidos"] = len(registros)

        if not registros:
            resultado["mensagem"] = (
                "Nenhum horário válido encontrado com a nova lógica."
            )
            return resultado

        # 4. Salva no banco
        salvos, duplicados = db.salvar_registros(registros)
        resultado["registros_salvos"] = salvos
        resultado["registros_duplicados"] = duplicados
        resultado["sucesso"] = True
        resultado["mensagem"] = f"Processado: {salvos} salvos."

    except Exception as e:
        erro_msg = f"Erro: {str(e)}"
        resultado["mensagem"] = erro_msg
        resultado["erros"].append(erro_msg)
        logger.error(erro_msg, exc_info=True)

    # Grava log do processamento (tabela exclusiva do OCR)
    try:
        from utils.db import get_connection as _gc
        nome_arquivo = os.path.basename(image_path) if image_path else "desconhecido"
        status_log = "sucesso" if resultado["sucesso"] else "erro"
        erro_msg_log = resultado["erros"][0] if resultado["erros"] else None
        with _gc() as _conn:
            # Defensivo: garante a tabela mesmo se criar_tabelas() não rodou
            # (ex.: OCRProcessor falhou antes, no download do modelo).
            _conn.execute("""
                CREATE TABLE IF NOT EXISTS logs_processamento (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome_arquivo TEXT,
                    funcionario TEXT,
                    registros_extraidos INTEGER,
                    status TEXT,
                    mensagem_erro TEXT,
                    data_processamento TIMESTAMP DEFAULT (datetime('now','localtime'))
                )
            """)
            _conn.execute(
                """
                INSERT INTO logs_processamento
                    (nome_arquivo, funcionario, registros_extraidos, status, mensagem_erro)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    nome_arquivo,
                    nome_funcionario,
                    resultado["registros_extraidos"],
                    status_log,
                    erro_msg_log,
                ),
            )
    except Exception as _log_err:
        logger.warning("Falha ao gravar log OCR: %s", _log_err)

    return resultado


def diagnosticar_ocr(image_path: str, nome_funcionario: str):
    """Função de diagnóstico detalhado"""
    print("=" * 60)
    print("DIAGNÓSTICO OCR")
    print("=" * 60)

    ocr_global = OCRProcessor()

    print("\n1. Testando pré-processamento...")
    try:
        with open(image_path, "rb") as f:
            preprocessed = ocr_global.preprocess_image(f, debug=True)
        print(f"   ✓ Pré-processamento OK - Dimensões: {preprocessed.shape}")
    except Exception as e:
        print(f"   ✗ Erro: {e}")
        return

    print("\n2. Testando extração de texto...")
    try:
        text = ocr_global.extract_text(preprocessed)
        print(f"   ✓ Texto extraído: {len(text)} caracteres")
        print("\n   Primeiras 500 caracteres:")
        print("   " + "-" * 50)
        print("   " + text[:500].replace("\n", "\n   "))
        print("   " + "-" * 50)

        with open("debug_texto_completo.txt", "w", encoding="utf-8") as f:
            f.write(text)
        print("   Texto completo salvo em: debug_texto_completo.txt")

    except Exception as e:
        print(f"   ✗ Erro: {e}")
        return

    print("\n3. Testando parsing de horários...")
    try:
        ocr = OCRProcessor()
        registros = ocr.parse_horarios(text, nome_funcionario)
        print(f"   ✓ Registros encontrados: {len(registros)}")

        if registros:
            print("\n   Primeiros 5 registros:")
            for i, reg in enumerate(registros[:5], 1):
                print(f"\n   Registro {i}:")
                print(f"   - Data: {reg['data']}")
                print(f"   - Entrada: {reg['entrada']}")
                print(f"   - Saída: {reg['saida']}")
                if reg.get("alm_ida"):
                    print(f"   - Almoço: {reg['alm_ida']} - {reg['alm_ret']}")
        else:
            print("   ⚠ Nenhum registro válido encontrado")

    except Exception as e:
        print(f"   ✗ Erro: {e}")
        import traceback

        traceback.print_exc()

    print("\n" + "=" * 60)
    print("Diagnóstico concluído!")
    print("=" * 60)


# Exemplo de uso
if __name__ == "__main__":
    # Para diagnóstico completo:
    diagnosticar_ocr(image_path="sua_folha.png", nome_funcionario="Bruno Gomes")

    # Para processamento normal:
    # resultado = processar_folha_ponto(
    #     image_path="sua_folha.png",
    #     nome_funcionario="Bruno Gomes",
    #     debug=True
    # )
    #
    # print("\n=== RESULTADO DO PROCESSAMENTO ===")
    # print(f"Sucesso: {resultado['sucesso']}")
    # print(f"Registros extraídos: {resultado['registros_extraidos']}")
    # print(f"Registros salvos: {resultado['registros_salvos']}")
    # print(f"Registros duplicados: {resultado['registros_duplicados']}")
    # print(f"Mensagem: {resultado['mensagem']}")
