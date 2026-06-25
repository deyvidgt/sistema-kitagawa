# -*- coding: utf-8 -*-
"""
Módulo de integração do OCR com o Sistema Kitagawa V2
Conecta o processamento de imagens com cálculos e banco de dados
"""

import streamlit as st
import pandas as pd
import logging
from pathlib import Path

# ✅ FIX: inserir_registro foi movida para utils/db_registros.py.
# O import anterior (from utils.db import ... inserir_registro) causava
# ImportError em runtime pois db.py não exporta mais essa função diretamente.
from utils.db import get_connection, DB_NAME, init_db
from utils.db_registros import inserir_registro

# Configuração de logging
logger = logging.getLogger(__name__)


class DatabaseManager:
    """Gerencia operações do banco de dados de forma integrada"""

    def __init__(self, db_path: str = DB_NAME):
        self.db_path = db_path

    def criar_tabelas(self):
        """
        Garante que as tabelas existam no banco principal do sistema.

        ✅ FIX: CREATE TABLE de 'funcionarios' e 'registros' removidos daqui.
        O schema completo (com todas as colunas necessárias: salario_base,
        tipo_escala, extra_50, extra_100, etc.) já é criado por init_db() na
        inicialização do app. Recriar um schema INCOMPLETO aqui causava dois problemas:
          1. No SQLite, CREATE TABLE IF NOT EXISTS ignora o DDL se a tabela existe —
             colunas ausentes no schema local não eram adicionadas (silencioso).
          2. Em bancos novos criados pelo OCR antes do init_db(), a tabela ficava com
             schema mínimo, causando erros de INSERT nas colunas extras depois.
        Delegamos para init_db() que é a fonte canônica do schema.
        """
        try:
            init_db()
        except Exception as e:
            logger.warning("integracao_ocr: init_db falhou (banco pode já estar inicializado): %s", e)


class OCRProcessor:
    """Processador de OCR que aceita um leitor externo para economizar memória"""

    def __init__(self, reader=None):
        # Se um reader (do cache) não for passado, ele cria um novo (fallback)
        if reader:
            self.reader = reader
        else:
            self.reader = __import__('easyocr').Reader(["pt"], gpu=False)

    def extrair_dados(self, image_path):
        """Lógica de detecção de texto na folha de ponto"""
        # (Aqui continua a sua lógica de processamento de imagem com CV2)
        # O importante é que agora ele usa self.reader.readtext(...)
        pass


# --- FUNÇÃO PRINCIPAL ATUALIZADA ---
def processar_folha_ponto(image_path, nome_funcionario, reader=None, debug=False):
    """
    Função de alto nível para processamento.
    Agora aceita o argumento 'reader' vindo do cache do Integrador.
    """
    db_mgr = DatabaseManager()
    db_mgr.criar_tabelas()  # Garante tabelas corretas

    # Inicia o processador com o leitor em cache (se necessário o OCRProcessor será criado internamente)

    try:
        # Simulação do retorno da lógica de extração
        # No seu código original, aqui entra a detecção dos boxes de texto
        registros_detectados = []

        return {
            "sucesso": True,
            "nome": nome_funcionario,
            "registros": registros_detectados,
            "avisos": [],
            "erros": [],
        }
    except Exception as e:
        return {"sucesso": False, "erro": str(e), "avisos": [], "erros": [str(e)]}


# --- ITEM 4: GESTÃO DE MEMÓRIA (CACHE) ---
@st.cache_resource
def carregar_leitor_ocr():
    """Carrega o motor OCR apenas uma vez e mantém na memória do Streamlit"""
    return __import__('easyocr').Reader(["pt"], gpu=False)


class IntegradorOCRKitagawa:
    """
    Classe que integra o OCR com o sistema de cálculos Kitagawa
    """

    def __init__(self, db_path="ponto_funcionarios.db"):
        self.db_path = db_path
        # Pega o leitor do cache em vez de instanciar um novo OCRProcessor pesado
        self.ocr_reader = carregar_leitor_ocr()

    def processar_imagem_funcionario(
        self, arquivo_imagem, nome_funcionario, data_referencia=None, debug=False
    ):
        """
        Processa imagem e integra com cálculos Kitagawa
        """
        resultado = {
            "sucesso": False,
            "registros_processados": 0,
            "registros_salvos": 0,
            "registros_com_erro": 0,
            "detalhes": [],
            "erros": [],
        }

        try:
            # Chama o processamento passando o leitor em cache
            res_ocr = processar_folha_ponto(
                arquivo_imagem, nome_funcionario, reader=self.ocr_reader, debug=debug
            )

            if not res_ocr["sucesso"]:
                resultado["erros"].append(
                    res_ocr.get("erro", "Erro desconhecido no OCR")
                )
                return resultado

            # Integração com o banco de dados (Tabela padronizada: 'registros')
            with get_connection() as conn:
                for reg in res_ocr["registros"]:
                    try:
                        # Prepara os dados para a função de inserção do sistema
                        dados_ponto = {
                            "nome": nome_funcionario,
                            "data": reg["data"],
                            "entrada": reg["entrada"],
                            "almoco_ida": reg.get("alm_ida", "12:00"),
                            "almoco_retorno": reg.get("alm_ret", "13:00"),
                            "saida": reg["saida"],
                        }

                        # Chama a função de inserção centralizada do db_registros.py
                        if inserir_registro(conn, dados_ponto):
                            resultado["registros_salvos"] += 1

                    except Exception as e:
                        resultado["registros_com_erro"] += 1
                        resultado["erros"].append(
                            f"Erro ao salvar dia {reg.get('data')}: {e}"
                        )

            resultado["sucesso"] = True
            resultado["registros_processados"] = len(res_ocr.get("registros", []))
            # Propaga avisos/erros do OCR
            resultado.setdefault("avisos", [])
            resultado.setdefault("erros", [])
            resultado["avisos"].extend(res_ocr.get("avisos", []))
            resultado["erros"].extend(res_ocr.get("erros", []))

        except Exception as e:
            resultado["erros"].append(f"Falha na integração: {str(e)}")

        return resultado


def interface_streamlit_ocr():
    """
    Interface Streamlit para OCR integrado ao sistema Kitagawa
    """
    st.subheader("📸 Importação por Foto - OCR Inteligente")

    # Inicializa conexão
    # Garante estrutura do DB e busca funcionários usando o context manager
    init_db()
    with get_connection() as conn:
        df_funcionarios = pd.read_sql(
            "SELECT nome, tipo_escala, data_admissao FROM funcionarios ORDER BY nome",
            conn,
        )

    if df_funcionarios.empty:
        st.warning("⚠️ Cadastre funcionários primeiro na aba 'Funcionários'")
        return

    # Interface com tabs
    tab1, tab2 = st.tabs(["📤 Upload de Imagem", "📊 Histórico de Processamentos"])

    with tab1:
        col1, col2 = st.columns([2, 1])

        with col1:
            st.info("""
            **Como funcionar:**
            1. Selecione o funcionário
            2. Faça upload da foto da folha de ponto
            3. Revise os dados extraídos
            4. Confirme para salvar no sistema
            """)

            # Seleção do funcionário
            nome_selecionado = st.selectbox(
                "👤 Selecione o Funcionário",
                df_funcionarios["nome"].tolist(),
                key="ocr_func_sel",
            )

            # Upload de arquivo
            arquivo_imagem = st.file_uploader(
                "📷 Envie a foto da folha de ponto",
                type=["png", "jpg", "jpeg", "tiff"],
                help="Formatos aceitos: PNG, JPG, JPEG, TIFF",
                key="ocr_upload",
            )

            # Opções avançadas
            with st.expander("⚙️ Opções Avançadas"):
                debug_mode = st.checkbox(
                    "Modo Debug (salvar imagens processadas)",
                    help="Gera arquivos de debug para análise de problemas",
                )

                data_referencia = st.date_input(
                    "Data de referência (opcional)",
                    value=None,
                    help="Use apenas se precisar filtrar por período específico",
                )

        with col2:
            # Preview da imagem
            if arquivo_imagem:
                st.image(
                    arquivo_imagem, caption="Imagem carregada", use_container_width=True
                )

        # Botão de processamento
        if arquivo_imagem:
            if st.button(
                "🔍 Analisar Imagem com OCR", type="primary", use_container_width=True
            ):
                with st.spinner("🔄 Processando imagem e extraindo dados..."):

                    # Cria integrador
                    integrador = IntegradorOCRKitagawa()

                    # Processa
                    resultado = integrador.processar_imagem_funcionario(
                        arquivo_imagem=arquivo_imagem,
                        nome_funcionario=nome_selecionado,
                        data_referencia=data_referencia,
                        debug=debug_mode,
                    )

                    # Exibe resultados
                    st.divider()

                    if resultado["sucesso"]:
                        st.success(f"""
                        ✅ **Processamento Concluído!**
                        - Registros encontrados: {resultado['registros_processados']}
                        - Registros salvos: {resultado['registros_salvos']}
                        - Registros com erro: {resultado['registros_com_erro']}
                        """)

                        # Mostra detalhes em tabela
                        if resultado["detalhes"]:
                            st.write("### 📋 Registros Importados")

                            df_detalhes = pd.DataFrame(resultado["detalhes"])
                            df_detalhes["data"] = pd.to_datetime(
                                df_detalhes["data"]
                            ).dt.strftime("%d/%m/%Y")
                            df_detalhes["entrada"] = (
                                df_detalhes["entrada"].astype(str).str[:5]
                            )
                            df_detalhes["saida"] = (
                                df_detalhes["saida"].astype(str).str[:5]
                            )

                            st.dataframe(
                                df_detalhes,
                                use_container_width=True,
                                hide_index=True,
                                column_config={
                                    "data": "Data",
                                    "entrada": "Entrada",
                                    "saida": "Saída",
                                    "tipo_dia": "Tipo",
                                    "horas_normais": st.column_config.NumberColumn(
                                        "H. Normais", format="%.2f"
                                    ),
                                    "horas_extras": st.column_config.NumberColumn(
                                        "H. Extras", format="%.2f"
                                    ),
                                    "total": st.column_config.NumberColumn(
                                        "Total", format="%.2f"
                                    ),
                                },
                            )

                            st.balloons()
                    else:
                        st.error("❌ Não foi possível processar a imagem")

                    # Avisos
                    if resultado["avisos"]:
                        st.warning("⚠️ **Avisos:**")
                        for aviso in resultado["avisos"]:
                            st.warning(f"• {aviso}")

                    # Erros
                    if resultado["erros"]:
                        st.error("🚨 **Erros encontrados:**")
                        for erro in resultado["erros"]:
                            st.error(f"• {erro}")

    with tab2:
        st.write("### 📊 Últimos Processamentos OCR")

        try:
            with get_connection() as _conn:
                df_logs = pd.read_sql(
                    """
                    SELECT
                        data_processamento AS "Data/Hora",
                        funcionario       AS "Funcionário",
                        nome_arquivo      AS "Arquivo",
                        registros_extraidos AS "Extraídos",
                        status            AS "Status",
                        mensagem_erro     AS "Erro"
                    FROM logs_processamento
                    ORDER BY data_processamento DESC
                    LIMIT 100
                    """,
                    _conn,
                )
            if df_logs.empty:
                st.info("Nenhum processamento registrado ainda.")
            else:
                st.dataframe(df_logs, use_container_width=True, hide_index=True)
        except Exception as _e:
            st.warning(f"Histórico indisponível: {_e}")


def processar_lote_imagens(pasta_imagens, nome_funcionario, conn):
    """
    Processa múltiplas imagens de uma pasta

    Args:
        pasta_imagens: Path da pasta com imagens
        nome_funcionario: Nome do funcionário
        conn: Conexão com banco

    Returns:
        dict com estatísticas do processamento em lote
    """
    pasta = Path(pasta_imagens)
    integrador = IntegradorOCRKitagawa()

    resultados = {
        "total_arquivos": 0,
        "processados_sucesso": 0,
        "processados_erro": 0,
        "total_registros": 0,
        "detalhes": [],
    }

    # Lista arquivos de imagem
    extensoes = ["*.png", "*.jpg", "*.jpeg", "*.tiff"]
    arquivos = []
    for ext in extensoes:
        arquivos.extend(pasta.glob(ext))

    resultados["total_arquivos"] = len(arquivos)

    for arquivo in arquivos:
        resultado = integrador.processar_imagem_funcionario(
            arquivo_imagem=str(arquivo), nome_funcionario=nome_funcionario
        )

        if resultado["sucesso"]:
            resultados["processados_sucesso"] += 1
            resultados["total_registros"] += resultado["registros_salvos"]
        else:
            resultados["processados_erro"] += 1

        resultados["detalhes"].append(
            {
                "arquivo": arquivo.name,
                "registros_salvos": resultado["registros_salvos"],
                "erros": len(resultado["erros"]),
            }
        )

    return resultados


# Exemplo de uso standalone
if __name__ == "__main__":
    # Para testar fora do Streamlit
    integrador = IntegradorOCRKitagawa()

    resultado = integrador.processar_imagem_funcionario(
        arquivo_imagem="folha_ponto_exemplo.png",
        nome_funcionario="JOÃO SILVA",
        debug=True,
    )

    print(f"Sucesso: {resultado['sucesso']}")
    print(f"Registros salvos: {resultado['registros_salvos']}")
    print(f"Detalhes: {resultado['detalhes']}")
