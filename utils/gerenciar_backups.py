# -*- coding: utf-8 -*-
import sqlite3
import os
import shutil
import logging

try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br

logger = logging.getLogger(__name__)
from datetime import datetime
import glob
from pathlib import Path

# ✅ FIX BUG 28b: usar Config como fonte única em vez de strings hardcoded
try:
    from config import Config as _Cfg
    _DB_PATH   = str(_Cfg.db.get_db_path())   # path absoluto
    _BACKUP_DIR = str(_Cfg.paths.BACKUP_DIR)   # path absoluto
except Exception:
    from utils.db import DB_NAME
    _DB_PATH   = DB_NAME
    _BACKUP_DIR = "backups"

# Aliases para compatibilidade com código legado que importa estes nomes
DB_NAME    = _DB_PATH
BACKUP_DIR = _BACKUP_DIR
MAX_BACKUPS = 10       # Manter apenas os 10 backups mais recentes
BACKUP_AUTO_DIAS = 7  # Dias para manter backups automáticos

# =====================================================
# FUNÇÕES DE BACKUP
# =====================================================


def _log_backup_history(arquivo: str, tipo: str, tamanho_bytes: int) -> None:
    # Usa DB_NAME (patchável por testes) em vez de get_connection() para não contaminar DBs de teste.
    try:
        with sqlite3.connect(DB_NAME, timeout=10) as conn:
            conn.execute(
                "INSERT INTO backup_history (arquivo, tipo, tamanho_bytes, status) VALUES (?,?,?,'ok')",
                (arquivo, tipo, tamanho_bytes),
            )
    except Exception as e:
        logger.debug("backup_history: não registrado (%s)", e)


def criar_pasta_backup():
    """Cria a pasta de backups se não existir"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
        logging.info("Pasta %s criada.", BACKUP_DIR)
        return True
    return False


def realizar_backup(descricao=None):
    """
    Cria uma cópia de segurança completa do banco de dados SQLite.

    Args:
        descricao (str, optional): Descrição adicional para o nome do backup

    Returns:
        str: Caminho do arquivo de backup criado ou None em caso de erro
    """
    if not os.path.exists(DB_NAME):
        logger.error("Arquivo %s não encontrado", DB_NAME)
        return None

    criar_pasta_backup()

    try:
        # Gera nome do arquivo com timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if descricao:
            # Remove caracteres inválidos do nome do arquivo
            descricao_limpa = "".join(
                c for c in descricao if c.isalnum() or c in (" ", "-", "_")
            ).rstrip()
            descricao_limpa = descricao_limpa.replace(" ", "_")
            backup_file = os.path.join(
                BACKUP_DIR, f"backup_ponto_{timestamp}_{descricao_limpa}.db"
            )
        else:
            backup_file = os.path.join(BACKUP_DIR, f"backup_ponto_{timestamp}.db")

        # Usa o método nativo do SQLite para backup (mais seguro que shutil para DBs)
        # ✅ FIX: timeout=30 adicionado em ambas as conexões — sem timeout podem
        # travar indefinidamente se outro processo tiver o arquivo com lock.
        with sqlite3.connect(DB_NAME, timeout=30) as src:
            with sqlite3.connect(backup_file, timeout=30) as dst:
                src.backup(dst)

        tamanho_bytes = os.path.getsize(backup_file)
        tamanho_mb = tamanho_bytes / (1024 * 1024)

        logger.info("✅ Backup realizado com sucesso: %s (%.2f MB)", backup_file, tamanho_mb)
        _log_backup_history(os.path.basename(backup_file), "manual", tamanho_bytes)

        limpar_backups_antigos()
        return backup_file

    except Exception as e:
        logger.error("Erro no backup: %s", e)
        return None


def limpar_backups_antigos():
    """Remove backups antigos para economizar espaço em disco."""
    try:
        files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))

        if not files:
            return

        files.sort(key=os.path.getmtime, reverse=True)

        if len(files) > MAX_BACKUPS:
            arquivos_removidos = 0
            espaco_liberado = 0

            for file_to_delete in files[MAX_BACKUPS:]:
                try:
                    tamanho = os.path.getsize(file_to_delete)
                    os.remove(file_to_delete)
                    logging.info("Backup antigo removido: %s", file_to_delete)
                    arquivos_removidos += 1
                    espaco_liberado += tamanho
                except OSError as _e_rm:
                    logging.warning("Não foi possível remover backup %s: %s", file_to_delete, _e_rm)

            espaco_liberado_mb = espaco_liberado / (1024 * 1024)
            logger.info(
                "Limpeza concluída. Mantidos %d mais recentes. Removidos: %d arquivos (%.2f MB)",
                MAX_BACKUPS, arquivos_removidos, espaco_liberado_mb,
            )

    except Exception as e:
        logger.error("Erro na limpeza de backups: %s", e)


def listar_backups():
    """Lista todos os backups disponíveis com informações detalhadas."""
    try:
        files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))

        if not files:
            logger.info("Nenhum backup encontrado.")
            return []

        files.sort(key=os.path.getmtime, reverse=True)

        logger.info("Backups disponíveis (%d):", len(files))

        backups_info = []
        for idx, file_path in enumerate(files, 1):
            file_name = os.path.basename(file_path)
            tamanho = os.path.getsize(file_path) / (1024 * 1024)
            data_criacao = datetime.fromtimestamp(os.path.getmtime(file_path))

            # Calcula idade do backup
            idade = datetime.now() - data_criacao

            backup_info = {
                "indice": idx,
                "nome": file_name,
                "caminho": file_path,
                "tamanho_mb": tamanho,
                "data_criacao": data_criacao,
                "idade_dias": idade.days,
            }

            backups_info.append(backup_info)

            logger.debug(
                "%d. %s | %s | %.2f MB | %d dias",
                idx, file_name, data_criacao.strftime("%d/%m/%Y %H:%M:%S"),
                tamanho, idade.days,
            )

        return backups_info

    except Exception as e:
        logger.error("Erro ao listar backups: %s", e)
        return []


def restaurar_backup(backup_file=None, indice=None):
    """
    Restaura um backup específico.

    Args:
        backup_file (str): Caminho completo do arquivo de backup
        indice (int): Índice do backup na lista (1 para o mais recente)

    Returns:
        bool: True se restauração foi bem-sucedida
    """
    try:
        # Se índice foi fornecido, busca o arquivo correspondente
        if indice is not None:
            files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))
            if not files:
                logger.error("Nenhum backup encontrado.")
                return False

            files.sort(key=os.path.getmtime, reverse=True)

            if indice < 1 or indice > len(files):
                logger.error("Índice inválido. Escolha entre 1 e %d", len(files))
                return False

            backup_file = files[indice - 1]

        # Se nenhum arquivo foi especificado, usa o mais recente
        if backup_file is None:
            files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))
            if not files:
                logger.error("Nenhum backup encontrado para restauração.")
                return False
            backup_file = max(files, key=os.path.getmtime)

        if not os.path.exists(backup_file):
            logger.error("Arquivo de backup não encontrado: %s", backup_file)
            return False

        logger.info("Restaurando de: %s (criado em %s)",
            os.path.basename(backup_file),
            datetime.fromtimestamp(os.path.getmtime(backup_file)).strftime("%d/%m/%Y %H:%M:%S"),
        )

        # Confirmação de segurança
        confirmacao = input(
            "\n🔴 Tem certeza? Esta ação substituirá o banco atual. Digite 'SIM' para confirmar: "
        )

        if confirmacao.upper() != "SIM":
            logger.info("Restauração cancelada pelo usuário.")
            return False

        if os.path.exists(DB_NAME):
            backup_seguranca = (
                DB_NAME
                + ".pre_restore_"
                + datetime.now().strftime("%Y%m%d_%H%M%S")
                + ".db"
            )
            shutil.copy2(DB_NAME, backup_seguranca)
            logger.info("Backup de segurança criado: %s", backup_seguranca)

        shutil.copy2(backup_file, DB_NAME)

        logger.info("Restauração concluída com sucesso: %s", backup_file)
        return True

    except Exception as e:
        logger.error("Erro na restauração: %s", e)
        return False


def restaurar_ultimo_backup():
    """Atalho para restaurar o backup mais recente."""
    return restaurar_backup(indice=1)


def backup_automatico_agendado():
    """
    Verifica se é necessário fazer backup automático.
    Cria backup se o último foi há mais de 1 dia.
    """
    try:
        files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))

        if not files:
            logger.info("Primeiro backup automático.")
            realizar_backup(descricao="auto")
            return True

        ultimo_backup = max(files, key=os.path.getmtime)
        data_ultimo = datetime.fromtimestamp(os.path.getmtime(ultimo_backup))

        if (datetime.now() - data_ultimo).days >= 1:
            logger.info("Executando backup automático diário.")
            realizar_backup(descricao="auto")
            return True
        else:
            logger.debug(
                "Último backup: %s (recente, sem necessidade de novo)",
                data_ultimo.strftime("%d/%m/%Y %H:%M"),
            )
            return False

    except Exception as e:
        logging.error("Erro no backup automático: %s", e)
        return False


def verificar_integridade_backup(backup_file):
    """
    Verifica se um arquivo de backup está íntegro.

    Args:
        backup_file (str): Caminho do arquivo de backup

    Returns:
        bool: True se o backup está íntegro
    """
    try:
        # ✅ FIX: timeout=10 — arquivo de backup só para leitura, 10s é suficiente
        conn = sqlite3.connect(backup_file, timeout=10)
        cursor = conn.cursor()

        # Tenta executar uma consulta simples
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tabelas = cursor.fetchall()

        conn.close()

        if len(tabelas) > 0:
            logger.info("Backup íntegro: %s (%d tabelas)", backup_file, len(tabelas))
            return True
        else:
            logger.warning("Backup vazio ou corrompido: %s", backup_file)
            return False

    except Exception as e:
        logger.error("Erro ao verificar integridade de %s: %s", backup_file, e)
        return False


def estatisticas_backups():
    """Exibe estatísticas sobre os backups via log."""
    try:
        files = glob.glob(os.path.join(BACKUP_DIR, "backup_ponto_*.db"))

        if not files:
            logger.info("Nenhum backup para análise.")
            return

        tamanho_total = sum(os.path.getsize(f) for f in files)
        tamanho_medio = tamanho_total / len(files)

        files.sort(key=os.path.getmtime)
        mais_antigo = datetime.fromtimestamp(os.path.getmtime(files[0]))
        mais_recente = datetime.fromtimestamp(os.path.getmtime(files[-1]))

        logger.info(
            "Estatísticas de backup: %d arquivos | Total: %.2f MB | Médio: %.2f MB | "
            "Mais antigo: %s | Mais recente: %s",
            len(files),
            tamanho_total / (1024 * 1024),
            tamanho_medio / (1024 * 1024),
            mais_antigo.strftime("%d/%m/%Y %H:%M"),
            mais_recente.strftime("%d/%m/%Y %H:%M"),
        )

    except Exception as e:
        logger.error("Erro ao calcular estatísticas: %s", e)


# =====================================================
# MENU INTERATIVO
# =====================================================


def menu_interativo():
    """Menu interativo para gerenciamento de backups."""
    while True:
        print("\n" + "=" * 60)
        print("🔧 GERENCIADOR DE BACKUPS KITAGAWA V2")
        print("=" * 60)
        print("1. 💾 Criar novo backup")
        print("2. 📋 Listar todos os backups")
        print("3. ♻️  Restaurar backup (escolher da lista)")
        print("4. ⚡ Restaurar último backup")
        print("5. 🧹 Limpar backups antigos")
        print("6. ✅ Verificar integridade de backup")
        print("7. 📊 Ver estatísticas")
        print("8. 🔄 Backup automático (se necessário)")
        print("0. ❌ Sair")
        print("=" * 60)

        opcao = input("Escolha uma opção: ").strip()

        if opcao == "1":
            descricao = input("Descrição do backup (opcional): ").strip()
            realizar_backup(descricao if descricao else None)

        elif opcao == "2":
            listar_backups()

        elif opcao == "3":
            backups = listar_backups()
            if backups:
                try:
                    indice = int(input("\nDigite o número do backup para restaurar: "))
                    restaurar_backup(indice=indice)
                except ValueError:
                    print("❌ Número inválido!")

        elif opcao == "4":
            restaurar_ultimo_backup()

        elif opcao == "5":
            limpar_backups_antigos()

        elif opcao == "6":
            backups = listar_backups()
            if backups:
                try:
                    indice = int(input("\nDigite o número do backup para verificar: "))
                    if 1 <= indice <= len(backups):
                        verificar_integridade_backup(backups[indice - 1]["caminho"])
                    else:
                        print("❌ Número inválido!")
                except ValueError:
                    print("❌ Número inválido!")

        elif opcao == "7":
            estatisticas_backups()

        elif opcao == "8":
            backup_automatico_agendado()

        elif opcao == "0":
            print("👋 Até logo!")
            break

        else:
            print("❌ Opção inválida!")


# =====================================================
# EXECUÇÃO PRINCIPAL
# =====================================================

if __name__ == "__main__":
    import sys

    # Se executado com argumentos, processa comandos
    if len(sys.argv) > 1:
        comando = sys.argv[1].lower()

        if comando == "backup":
            realizar_backup()
        elif comando == "listar":
            listar_backups()
        elif comando == "restaurar":
            restaurar_ultimo_backup()
        elif comando == "estatisticas":
            estatisticas_backups()
        elif comando == "auto":
            backup_automatico_agendado()
        else:
            print(f"❌ Comando desconhecido: {comando}")
            print("Comandos disponíveis: backup, listar, restaurar, estatisticas, auto")
    else:
        # Sem argumentos, abre menu interativo
        menu_interativo()


def _fmt_quando(valor) -> str:
    """'2026-10-19 20:48:35' → '19/10/2026 20:48'."""
    v = str(valor or "")
    if len(v) >= 16 and v[4] == "-":
        return f"{v[8:10]}/{v[5:7]}/{v[:4]} {v[11:16]}"
    return v or "-"


def _historico_db() -> None:
    """Seção com histórico de backups registrados na tabela backup_history."""
    import streamlit as _st
    import pandas as _pd
    try:
        from utils.db_core import get_connection as _gc
    except ImportError:
        from db_core import get_connection as _gc

    try:
        with _gc() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS backup_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arquivo TEXT, tipo TEXT, tamanho_bytes INTEGER,
                    status TEXT DEFAULT 'ok', usuario TEXT,
                    criado_em TEXT DEFAULT (datetime('now','localtime'))
                )
            """)
            df = _pd.read_sql(
                "SELECT arquivo, tipo, tamanho_bytes, status, usuario, criado_em "
                "FROM backup_history ORDER BY criado_em DESC LIMIT 50",
                conn,
            )
    except Exception:
        df = _pd.DataFrame()

    if df.empty:
        _st.info("Nenhum backup registrado ainda. O histórico será preenchido após o próximo backup.")
        return

    # Métricas rápidas
    total = len(df)
    ultimo = df["criado_em"].iloc[0]
    tam_total_mb = df["tamanho_bytes"].sum() / (1024 * 1024)
    m1, m2, m3 = _st.columns(3)
    m1.metric("Total registrado", total)
    m2.metric("Último backup", _fmt_quando(ultimo))
    m3.metric("Tamanho acumulado", f"{num_br(tam_total_mb, '.1f')} MB")

    df["tamanho"] = df["tamanho_bytes"].apply(
        lambda b: f"{num_br(b/1024/1024, '.1f')} MB" if b >= 1024*1024 else f"{b/1024:.0f} KB"
    )
    df["criado_em"] = df["criado_em"].apply(_fmt_quando)
    df["tipo"] = df["tipo"].replace({
        "manual": "🖱️ Manual",
        "auto_diario": "🕑 Auto-diário",
        "pre_restauracao": "🔄 Pré-restauração",
    })
    _st.dataframe(
        df[["criado_em", "arquivo", "tipo", "tamanho", "status", "usuario"]].rename(columns={
            "criado_em": "Data", "arquivo": "Arquivo", "tipo": "Tipo", "tamanho": "Tamanho",
            "status": "Situação", "usuario": "Usuário"}),
        width="stretch",
        hide_index=True,
    )


def _secao_backup_nuvem(bt) -> None:
    """Backup do banco na nuvem (Turso): download manual + status do Drive."""
    import streamlit as _st
    import pandas as _pd

    _st.info(
        "Os dados do sistema ficam no **banco na nuvem (Turso)**. Os backups desta "
        "guia copiam o banco inteiro para um arquivo `.zip` que você pode guardar."
    )
    tem_drive = bt.drive_disponivel()
    if tem_drive:
        _st.success(
            f"☁️ Backup automático ativo: 1× por dia no Google Drive "
            f"(pasta `{bt.PASTA_DRIVE}`, mantém os {bt.MANTER_NO_DRIVE} mais recentes)."
        )
    else:
        _st.warning(
            "⚠️ Google Drive não configurado — **não há backup automático**. "
            "Baixe um backup manualmente com frequência."
        )

    enviar = _st.checkbox("Enviar também ao Google Drive", value=tem_drive,
                          disabled=not tem_drive, key="bkp_turso_drive")
    if _st.button("💾 Gerar backup completo agora", type="primary",
                  width="stretch", key="bkp_turso_gerar"):
        try:
            with _st.spinner("Copiando o banco da nuvem... (pode levar até 1 minuto)"):
                dados, nome, info, enviado = bt.gerar_backup_manual(enviar)
            _st.session_state["_bkp_turso_arquivo"] = (dados, nome)
            msg = f"✅ Backup gerado: {info['linhas']} registros em {info['segundos']}s."
            if enviado:
                msg += " Enviado ao Google Drive."
            elif enviar:
                msg += " ⚠️ Falhou o envio ao Drive — baixe o arquivo abaixo."
            _st.success(msg)
            if info["divergentes"]:
                _st.warning("⚠️ Contagem divergente em: " + ", ".join(info["divergentes"]))
        except Exception as e:
            _st.error(f"❌ Não foi possível gerar o backup. Motivo: {e}")

    arq = _st.session_state.get("_bkp_turso_arquivo")
    if arq:
        _st.download_button("📥 Baixar backup (.zip)", arq[0], arq[1],
                            mime="application/zip", width="stretch",
                            key="bkp_turso_dl")

    if tem_drive:
        _st.divider()
        _st.subheader("Backups no Google Drive")
        itens = bt.listar_backups_drive()
        if itens:
            _st.dataframe(
                _pd.DataFrame([
                    {"arquivo": b["nome"], "tamanho": f"{b['tamanho']/1024/1024:.1f} MB"}
                    for b in itens
                ]),
                width="stretch", hide_index=True,
            )
        else:
            _st.info("Nenhum backup no Drive ainda — o primeiro é feito em até 1 hora.")

        _st.markdown("**📦 Módulos de estoque** (banco próprio de cada um, pasta `backups_modulos/`, 1×/dia)")
        try:
            try:
                from utils.backup_modulos import ultimos_backups
            except ImportError:
                from backup_modulos import ultimos_backups
            rotulos = {"mecanica": "🔧 Estoque de Peças", "insumos": "🌱 Insumos Agrícolas",
                       "abastecimento": "⛽ Abastecimento"}
            _st.dataframe(_pd.DataFrame([{"módulo": rotulos[m], "último backup": n or "— nenhum ainda"}
                                         for m, n in ultimos_backups().items()]),
                          width="stretch", hide_index=True)
            _st.caption("Para restaurar, use o backup dentro de cada módulo (o .zip do Drive é o mesmo arquivo).")
        except Exception as e:
            _st.caption(f"Backups dos módulos indisponíveis: {e}")

    _st.divider()
    _secao_restaurar_nuvem(bt, tem_drive)


def _secao_restaurar_nuvem(bt, tem_drive: bool) -> None:
    """Restaura um backup (.zip/.db do computador ou do Drive) no Turso."""
    import streamlit as _st
    import tempfile

    _st.subheader("♻️ Restaurar um backup")
    if _st.session_state.get("nivel_acesso") not in ("admin", "gestor"):
        _st.info("Somente administradores podem restaurar backups.")
        return

    _st.error(
        "⚠️ Restaurar **substitui TODOS os dados da nuvem** pelos do backup — "
        "tudo que foi lançado depois dele será perdido. Antes de restaurar, o "
        "sistema faz automaticamente um backup do estado atual."
    )

    origens = ["💻 Arquivo do computador"] + (["☁️ Backup do Google Drive"] if tem_drive else [])
    origem = _st.radio("De onde vem o backup?", origens, horizontal=True, key="bkp_rest_origem")
    dados = None
    if origem.startswith("💻"):
        up = _st.file_uploader("Arquivo de backup (.zip ou .db)", type=["zip", "db"],
                               key="bkp_rest_upload")
        if up is not None:
            dados = up.getvalue()
    else:
        itens = bt.listar_backups_drive()
        if not itens:
            _st.info("Nenhum backup no Drive.")
            return
        escolha = _st.selectbox("Backup do Drive", [b["nome"] for b in itens], key="bkp_rest_drive")
        if _st.button("📥 Carregar este backup", key="bkp_rest_carregar"):
            with _st.spinner("Baixando do Drive..."):
                cam = next(b["caminho_logico"] for b in itens if b["nome"] == escolha)
                _st.session_state["_bkp_rest_drive_dados"] = (escolha, bt._storage().ler(cam))
        carregado = _st.session_state.get("_bkp_rest_drive_dados")
        if carregado and carregado[0] == escolha:
            dados = carregado[1]

    if not dados:
        return

    with tempfile.TemporaryDirectory() as tmp:
        try:
            caminho = bt.extrair_banco(dados, tmp)
            resumo = bt.resumo_banco(caminho)
        except Exception as e:
            _st.error(f"❌ Arquivo inválido: {e}")
            return

        _st.info(
            f"📦 Backup com **{resumo['funcionarios']} funcionário(s)**, "
            f"{len(resumo['tabelas'])} tabelas e {resumo['linhas']} registros no total."
        )
        confirmar = _st.checkbox("Entendo que os dados atuais da nuvem serão substituídos",
                                 key="bkp_rest_conf")
        texto = _st.text_input('Digite RESTAURAR para confirmar', key="bkp_rest_texto")
        pode = confirmar and texto.strip().upper() == "RESTAURAR"
        if not _st.button("♻️ Restaurar agora", type="primary", disabled=not pode,
                          key="bkp_rest_btn"):
            return

        try:
            with _st.spinner("1/2 — Salvando backup do estado atual..."):
                pre, pre_nome, _info, _env = bt.gerar_backup_manual(tem_drive, tipo="pre_restauracao")
            _st.session_state["_bkp_turso_arquivo"] = (pre, pre_nome)
        except Exception as e:
            _st.error(f"❌ Restauração cancelada: não foi possível salvar o estado atual ({e}).")
            return

        with _st.spinner("2/2 — Restaurando... (pode levar alguns minutos, não feche a página)"):
            res = bt.restaurar_banco(caminho)

    if res["divergentes"]:
        _st.error(
            "❌ Algumas tabelas não foram restauradas por completo: "
            + ", ".join(res["divergentes"])
            + ". Tente restaurar de novo; o estado anterior está salvo em "
            + f"`{pre_nome}` (botão abaixo)."
        )
    else:
        _st.success(
            f"✅ Backup restaurado: {res['tabelas']} tabelas, {res['linhas']} registros. "
            f"O estado anterior foi salvo em `{pre_nome}`."
        )
    _st.download_button("📥 Baixar o estado anterior (antes da restauração)", pre, pre_nome,
                        mime="application/zip", width="stretch",
                        key="bkp_rest_dl_pre")
    _st.session_state.pop("_bkp_rest_drive_dados", None)


def aba_gerenciar_backups() -> None:
    """Aba Streamlit para gerenciamento de backups do banco de dados."""
    import streamlit as _st
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    try:
        from utils import backup_turso as _bt
    except ImportError:
        import backup_turso as _bt
    _nuvem = _bt.turso_ativo()
    cabecalho_pagina("💾 Gerenciar Backups",
                     "Backups do banco na nuvem (Turso) e do arquivo local" if _nuvem
                     else "Backups do banco de dados local")

    if _nuvem:
        tab_nuvem, tab_hist, tab_arquivos, tab_restaurar = _st.tabs(
            ["☁️ Nuvem (dados reais)", "📜 Histórico", "📁 Arquivos em Disco", "♻️ Restaurar"]
        )
        with tab_nuvem:
            _secao_backup_nuvem(_bt)
    else:
        tab_hist, tab_arquivos, tab_restaurar = _st.tabs(
            ["📜 Histórico", "📁 Arquivos em Disco", "♻️ Restaurar"]
        )

    with tab_hist:
        _st.subheader("Histórico de Backups")
        _historico_db()

    _aviso_local = (
        "ℹ️ Esta guia trata do **arquivo local** do servidor, não do banco na nuvem. "
        "Para os dados reais use a guia ☁️ Nuvem."
    )

    with tab_arquivos:
        if _bt.turso_ativo():
            _st.caption(_aviso_local)
        c1, c2, c3 = _st.columns(3)
        with c1:
            if _st.button("💾 Criar Backup Agora", width="stretch", key="bkp_criar"):
                with _st.spinner("Criando backup..."):
                    resultado = realizar_backup()
                if resultado:
                    _st.success(f"✅ Backup criado: {resultado}")
                else:
                    _st.error("❌ Falha ao criar backup.")
        with c2:
            if _st.button("🧹 Limpar Antigos", width="stretch", key="bkp_limpar"):
                with _st.spinner("Limpando backups antigos..."):
                    limpar_backups_antigos()
                _st.success("✅ Limpeza concluída.")
        with c3:
            if _st.button("📊 Estatísticas", width="stretch", key="bkp_stats"):
                _st.session_state["_bkp_stats"] = True

        if _st.session_state.get("_bkp_stats"):
            with _st.expander("📊 Estatísticas de Backup", expanded=True):
                stats = estatisticas_backups()
                if stats:
                    _st.json(stats)

        _st.divider()
        _st.subheader("📋 Backups em Disco")
        backups = listar_backups()
        if backups:
            import pandas as _pd
            _st.dataframe(_pd.DataFrame(backups), width="stretch", hide_index=True)
        else:
            _st.info("Nenhum arquivo de backup encontrado.")

    with tab_restaurar:
        _st.subheader("♻️ Restaurar Backup")
        if _bt.turso_ativo():
            _st.caption(_aviso_local)
        _st.warning("⚠️ Restaurar substitui o banco atual. Crie um backup antes.")
        backups = listar_backups()
        if not backups:
            _st.info("Nenhum backup disponível para restauração.")
            return
        confirmar = _st.checkbox("Confirmo que desejo restaurar um backup", key="bkp_conf_rest")
        opcoes = [b.get("arquivo", str(i)) for i, b in enumerate(backups)]
        escolha = _st.selectbox("Selecione o backup", opcoes, key="bkp_sel_rest")
        if _st.button("♻️ Restaurar Selecionado", key="bkp_btn_rest",
                      type="secondary", disabled=not confirmar):
            with _st.spinner("Restaurando..."):
                restaurar_backup(backup_file=escolha)
            _st.success("✅ Backup restaurado. Reinicie o sistema para aplicar.")
