# -*- coding: utf-8 -*-
"""
utils/uploads_manager.py
=========================
Gerenciamento das subpastas de uploads — Sistema Kitagawa v2026.5

Estrutura de pastas dentro de uploads/:
  AMBIENTAL/              → laudos ambientais, mapas de risco
  ASO (admissional)/      → atestados de saúde ocupacional
  CURSOS, CERTIFICADOS/   → certificados de treinamentos NR e outros
  Ficha de EPI/           → fichas de controle de EPI assinadas
  PGRTR,PCMSO,LTCAT/      → programas técnicos de segurança do trabalho

Funções principais:
  pasta_uploads()         → Path da pasta uploads
  pasta_para_tipo()       → Retorna subpasta correta para um tipo de doc
  garantir_pastas()       → Cria toda a estrutura se não existir
  salvar_arquivo_disco()  → Salva bytes em arquivo na subpasta correta
  listar_arquivos()       → Lista arquivos de uma subpasta
  abrir_pasta_explorer()  → Abre a subpasta no Windows Explorer
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

# Re-exportar de módulos especializados (retrocompatibilidade total)
try:
    from utils.uploads_paths import (
        _raiz_projeto, pasta_uploads, pasta_para_tipo, garantir_pastas,
        garantir_pastas_globais, pasta_global, pasta_exports,
        pasta_uploads_ambiental, pasta_funcionarios, pasta_funcionario,
        PASTAS_GLOBAIS, SUBPASTAS_GLOBAIS,
    )
    from utils.uploads_nomes import (
        gerar_nome_aso, gerar_nome_folha_ponto, gerar_nome_guia_fgts,
        gerar_nome_ordem_servico, gerar_nome_periodico, gerar_nome_cnh,
    )
except ImportError:
    try:
        from uploads_paths import *
        from uploads_nomes import *
    except ImportError:
        pass  # uploads_manager define tudo inline — retrocompat


logger = logging.getLogger(__name__)

# ── Drive sync (lazy import — no-op se storage_drive não disponível) ──────────
_sd_module = None
_sd_checked = False


def _get_sd():
    """Retorna o módulo storage_drive ou None se não disponível."""
    global _sd_module, _sd_checked
    if _sd_checked:
        return _sd_module
    _sd_checked = True
    try:
        import utils.storage_drive as _m
        _sd_module = _m
    except ImportError:
        try:
            import storage_drive as _m
            _sd_module = _m
        except ImportError:
            pass
    return _sd_module


def _sync_drive(caminho_local: Path, conteudo: bytes) -> None:
    """Sincroniza arquivo local para o Drive. Falha silenciosa."""
    sd = _get_sd()
    if sd is None:
        return
    try:
        sd.sync_se_disponivel(caminho_local, conteudo, _raiz_projeto())
    except Exception as exc:
        logger.warning("uploads_manager: drive sync: %s", exc)


# ─────────────────────────────────────────────────────────────────────────────
# ESTRUTURA DE PASTAS
# ─────────────────────────────────────────────────────────────────────────────

# Subpastas dentro de uploads/
SUBPASTAS: list[str] = [
    "AMBIENTAL",
    "ASO (admissional)",
    "CURSOS, CERTIFICADOS",
    "Ficha de EPI",
    "PGRTR,PCMSO,LTCAT",
]

# URLs Google Drive por subpasta (abre em nova aba ao clicar em Abrir)
_DRIVE_BASE = "https://drive.google.com/drive/folders/"
DRIVE_URLS: dict[str, str] = {
    "AMBIENTAL":           _DRIVE_BASE + "10iwQL14vtnDB0n4mcUezBh2VhJte9yJt",
    "ASO (admissional)":   _DRIVE_BASE + "1MLUmrDR4V2XEtTY27KL0xI8ZQHITFjJn",
    "CURSOS, CERTIFICADOS": _DRIVE_BASE + "1L9YGPORIlI0BVe3uyw4rxiCdNYY1hFyn",
    "Ficha de EPI":        _DRIVE_BASE + "1Tq4tWA_5IaccI27qm9nCD3OX-oDWH_ad",
    "PGRTR,PCMSO,LTCAT":   _DRIVE_BASE + "1xN8oMa_uFd8spgk4HqOB10pebrHQzf-o",
}
DRIVE_URL_GLOBAL = _DRIVE_BASE + "1QFL1NshnW6-w4Dh02ZClJPLIBM0ZrR5C"

# Subpastas internas (nível 2): pasta_pai → [subpastas]
SUBPASTAS_INTERNAS: dict[str, list[str]] = {
    "AMBIENTAL": [
        "DEVOLUÇÃO DE EMBALAGENS",
        "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)",
    ],
    "CURSOS, CERTIFICADOS": [
        "Outros",
        "direção defensiva",
        "NR 01",
        "NR 06",
        "NR 12",
        "NR 31",
        "NR 35",
        "prevenção e combate a incêndios",
        "Primeiros Socorros",
    ],
}

# Mapeamento: tipo de documento (de arquivo_digital.py / cursos_nr.py) → subpasta
_TIPO_PARA_PASTA: dict[str, str] = {
    # ── ASO / Saúde ──────────────────────────────────────────────────────────
    "ASO (Atestado de Saúde Ocupacional)":  "ASO (admissional)",
    "Atestado Médico":                       "ASO (admissional)",
    "ASO Admissional":                       "ASO (admissional)",
    "ASO Periódico":                         "ASO (admissional)",
    "ASO Demissional":                       "ASO (admissional)",
    "ASO Retorno ao Trabalho":               "ASO (admissional)",
    "ASO Mudança de Função":                 "ASO (admissional)",

    # ── EPI ──────────────────────────────────────────────────────────────────
    "Ficha de EPI":                          "Ficha de EPI",

    # ── Treinamentos / Cursos ─────────────────────────────────────────────────
    "Certificado de Treinamento":            "CURSOS, CERTIFICADOS",
    "NR":                                    "CURSOS, CERTIFICADOS",
    "OUTRO":                                 "CURSOS, CERTIFICADOS",
    # Mapeamento específico por código NR → subpasta
    "NR-01":                                 "CURSOS, CERTIFICADOS",
    "NR-06":                                 "CURSOS, CERTIFICADOS",
    "NR-07":                                 "CURSOS, CERTIFICADOS",
    "NR-11":                                 "CURSOS, CERTIFICADOS",
    "NR-12":                                 "CURSOS, CERTIFICADOS",
    "NR-17":                                 "CURSOS, CERTIFICADOS",
    "NR-23":                                 "CURSOS, CERTIFICADOS",
    "NR-26":                                 "CURSOS, CERTIFICADOS",
    "NR-31":                                 "CURSOS, CERTIFICADOS",
    "NR-35":                                 "CURSOS, CERTIFICADOS",
    "DD":                                    "CURSOS, CERTIFICADOS",
    "CI":                                    "CURSOS, CERTIFICADOS",
    "PS":                                    "CURSOS, CERTIFICADOS",

    # ── Programas técnicos SST ────────────────────────────────────────────────
    "Laudo PPRA / PCMSO":                    "PGRTR,PCMSO,LTCAT",
    "PGRTR":                                 "PGRTR,PCMSO,LTCAT",
    "PCMSO":                                 "PGRTR,PCMSO,LTCAT",
    "LTCAT":                                 "PGRTR,PCMSO,LTCAT",
    "Laudo Ambiental":                       "AMBIENTAL",

    # ── Ambiental ────────────────────────────────────────────────────────────
    "Laudo Ambiental / Mapa de Risco":       "AMBIENTAL",
    "Mapa de Risco":                         "AMBIENTAL",
    "AMBIENTAL":                             "AMBIENTAL",

    # ── Documentos pessoais → raiz uploads (sem subpasta específica) ─────────
    "RG / Identidade":                       "",
    "CPF":                                   "",
    "CTPS":                                  "",
    "Contrato de Trabalho":                  "",
    "Termo de Advertência":                  "",
    "Declaração de Residência":              "",
    "Outros":                                "",
}

# Ícones para exibição na UI
ICONES_PASTA: dict[str, str] = {
    "AMBIENTAL":                            "🌿",
    "ASO (admissional)":                    "🏥",
    "CURSOS, CERTIFICADOS":                 "🎓",
    "Ficha de EPI":                         "🦺",
    "PGRTR,PCMSO,LTCAT":                    "📋",
    "DEVOLUÇÃO DE EMBALAGENS":              "♻️",
    "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)":   "📸",
    "direção defensiva":                    "🚗",
    "NR 01":                                "📋",
    "NR 06":                                "🦺",
    "NR 31.12":                             "🌾",
    "NR 35":                                "🧗",
    "prevenção e combate a incêndios":      "🔥",
    "Primeiros Socorros":                   "🩺",
}

# Descrição de cada pasta
DESCRICOES_PASTA: dict[str, str] = {
    "AMBIENTAL":                            "Laudos ambientais, mapas de risco, monitoramento",
    "ASO (admissional)":                    "Atestados de Saúde Ocupacional — admissional, periódico, demissional",
    "CURSOS, CERTIFICADOS":                 "Certificados de treinamentos NR e outros cursos",
    "Ficha de EPI":                         "Fichas de controle de EPI com assinatura do colaborador",
    "PGRTR,PCMSO,LTCAT":                    "Programas técnicos: PGRTR, PCMSO e LTCAT",
    "DEVOLUÇÃO DE EMBALAGENS":              "Comprovantes e registros de devolução de embalagens",
    "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)":   "Fotos do Kit de Mitigação Ambiental",
    "direção defensiva":                    "Certificados de Direção Defensiva",
    "NR 01":                                "Treinamentos NR-01 — Disposições Gerais e GRO",
    "NR 06":                                "Treinamentos NR-06 — Equipamentos de Proteção Individual",
    "NR 31.12":                             "Treinamentos NR-31 e NR-12 — Agricultura e Máquinas",
    "NR 35":                                "Treinamentos NR-35 — Trabalho em Altura",
    "prevenção e combate a incêndios":      "Certificados de Prevenção e Combate a Incêndios",
    "Primeiros Socorros":                   "Certificados de Primeiros Socorros",
}


# Sufixos padronizados para cada tipo de ASO no nome do arquivo
_SUFIXO_ASO: dict[str, str] = {
    "ASO Admissional":        "ASO_adm",
    "ASO Periódico":          "ASO_per",
    "ASO Demissional":        "ASO_dem",
    "ASO Retorno ao Trabalho":"ASO_ret",
    "ASO Mudança de Função":  "ASO_mdf",
}

# Preposições ignoradas na construção do nome de arquivo
_PREPOSICOES = {"de", "da", "do", "das", "dos", "e"}


def gerar_nome_aso(nome_funcionario: str, tipo_aso: str = "ASO Admissional") -> str:
    """
    Gera o nome padronizado do arquivo ASO no padrão do Sistema Kitagawa.

    Padrão: PrimeiroNome_SUFIXO.pdf

    Exemplos:
        "Vitor Manoel Maciel de Jesus Barbosa", "ASO Admissional" → "Vitor_ASO_adm.pdf"
        "Reginaldo dos Santos",                 "ASO Periódico"   → "Reginaldo_ASO_per.pdf"
        "Thalis Junior Faria dos Santos",       "ASO Admissional" → "Thalis_ASO_adm.pdf"

    Nota:
        Usa apenas o primeiro nome (primeiro token não-preposição).
        Conflitos de nome são resolvidos automaticamente pelo salvar_arquivo_disco
        com sufixo numérico (_1, _2…). Para nomes compostos como "João Batista",
        passe nome_funcionario="João Batista" (apenas os dois tokens desejados)
        ou use o parâmetro override no formulário da UI.
    """
    sufixo = _SUFIXO_ASO.get(tipo_aso, "ASO_adm")
    tokens = [t for t in nome_funcionario.strip().split() if t]

    # Pega o primeiro token que não seja preposição
    primeiro = next(
        (t for t in tokens if t.lower() not in _PREPOSICOES),
        tokens[0] if tokens else "funcionario"
    )

    return f"{primeiro}_{sufixo}.pdf"


# ─────────────────────────────────────────────────────────────────────────────

def _raiz_projeto() -> Path:
    """
    Retorna o diretório raiz do projeto (onde ficam app.py, exports/, uploads/).

    Funciona corretamente quando o módulo está em utils/ (estrutura real)
    ou na raiz (ambiente de testes flat).
    """
    if getattr(sys, "frozen", False):
        # Executável PyInstaller — usa o diretório do .exe
        return Path(sys.executable).parent

    caminho = Path(os.path.dirname(os.path.abspath(__file__)))

    # Se estamos dentro de utils/ ou abas/, subir um nível para a raiz do projeto
    if caminho.name in ("utils", "abas"):
        caminho = caminho.parent

    # Validar: a raiz deve ter app.py ou ponto_funcionarios.db
    for candidato in (caminho, caminho.parent):
        if (candidato / "app.py").exists() or (candidato / "ponto_funcionarios.db").exists():
            return candidato

    return caminho  # fallback


def pasta_uploads() -> Path:
    """Retorna o Path completo da pasta uploads/."""
    return _raiz_projeto() / "uploads"


def pasta_para_tipo(tipo_doc: str) -> Path:
    """
    Retorna o Path da subpasta correta para o tipo de documento informado.
    Se o tipo não tiver mapeamento ou o mapeamento for vazio, retorna uploads/.
    """
    sub = _TIPO_PARA_PASTA.get(tipo_doc, "")
    if sub:
        return pasta_uploads() / sub
    return pasta_uploads()


# ─────────────────────────────────────────────────────────────────────────────
# GARANTIR ESTRUTURA
# ─────────────────────────────────────────────────────────────────────────────

def garantir_pastas() -> None:
    """Cria toda a estrutura de subpastas se não existir. Idempotente."""
    base = pasta_uploads()
    base.mkdir(parents=True, exist_ok=True)
    for sub in SUBPASTAS:
        (base / sub).mkdir(exist_ok=True)
        # Subpastas internas (nível 2)
        for interno in SUBPASTAS_INTERNAS.get(sub, []):
            (base / sub / interno).mkdir(exist_ok=True)
    logger.debug("uploads_manager: estrutura de pastas verificada")


# ─────────────────────────────────────────────────────────────────────────────
# OPERAÇÕES DE ARQUIVO
# ─────────────────────────────────────────────────────────────────────────────

def salvar_arquivo_disco(
    tipo_doc: str,
    nome_arquivo: str,
    conteudo: bytes,
    nome_funcionario: Optional[str] = None,
    sobrescrever: bool = False,
) -> Optional[Path]:
    """
    Salva bytes em arquivo na subpasta correta para o tipo de documento.

    Args:
        tipo_doc:          Tipo do documento (chave do mapeamento).
        nome_arquivo:      Nome do arquivo (ex.: "ASO_JOAO.pdf").
        conteudo:          Bytes do arquivo.
        nome_funcionario:  Se informado, cria subpasta com nome do funcionário.
        sobrescrever:      Se False e arquivo existir, adiciona sufixo numérico.

    Returns:
        Path do arquivo salvo, ou None em caso de erro.
    """
    garantir_pastas()
    destino = pasta_para_tipo(tipo_doc)

    if nome_funcionario:
        # Sanitiza o nome para uso como nome de pasta
        nome_seguro = "".join(
            c for c in nome_funcionario if c.isalnum() or c in (" ", "-", "_")
        ).strip()
        if nome_seguro:
            destino = destino / nome_seguro
            destino.mkdir(exist_ok=True)

    caminho = destino / nome_arquivo

    # Evita sobrescrever: adiciona sufixo _1, _2...
    if not sobrescrever and caminho.exists():
        stem = caminho.stem
        suffix = caminho.suffix
        i = 1
        while caminho.exists():
            caminho = destino / f"{stem}_{i}{suffix}"
            i += 1

    try:
        caminho.write_bytes(conteudo)
        logger.info("uploads_manager: salvo '%s'", caminho)
        _sync_drive(caminho, conteudo)
        return caminho
    except Exception as exc:
        logger.error("uploads_manager.salvar_arquivo_disco: %s", exc)
        return None


def listar_arquivos(subpasta: Optional[str] = None) -> list[dict]:
    """
    Lista arquivos de uma subpasta (ou de todas se subpasta=None).

    Returns:
        Lista de dicts com: nome, pasta, caminho, tamanho_kb, extensao
    """
    garantir_pastas()
    base = pasta_uploads()
    pastas = [base / sub for sub in SUBPASTAS] if subpasta is None \
        else [base / subpasta]

    resultado = []
    for pasta in pastas:
        if not pasta.exists():
            continue
        for arq in sorted(pasta.rglob("*")):
            if arq.is_file() and arq.name != ".gitkeep":
                resultado.append({
                    "nome":       arq.name,
                    "pasta":      arq.parent.name,
                    "caminho":    str(arq),
                    "tamanho_kb": round(arq.stat().st_size / 1024, 1),
                    "extensao":   arq.suffix.lower(),
                })
    return resultado


# ═══════════════════════════════════════════════════════════════════════════════
# PASTAS GLOBAIS EM exports/
# ═══════════════════════════════════════════════════════════════════════════════

def garantir_pastas_globais() -> None:
    """
    Cria todas as pastas globais em exports/ se não existirem.
    Chamada no startup e antes de salvar em pasta global.

    Estrutura criada:
        exports/
        ├── CNH/
        ├── Folha de Ponto/
        ├── Guia do FGTS/
        ├── Ordem de Serviço/
        ├── Periódicos/
        └── funcionarios/      ← já existia
    """
    raiz = pasta_exports()
    raiz.mkdir(parents=True, exist_ok=True)
    for pasta in PASTAS_GLOBAIS:
        (raiz / pasta).mkdir(exist_ok=True)
        # Criar subpastas de nível 2 se existirem
        for subpasta in SUBPASTAS_GLOBAIS.get(pasta, []):
            (raiz / pasta / subpasta).mkdir(exist_ok=True)
    logger.debug("uploads_manager: pastas globais verificadas em %s", raiz)


def pasta_global(nome_pasta: str) -> Path:
    """
    Retorna o Path de uma pasta global em exports/.

    Args:
        nome_pasta: Um dos valores de PASTAS_GLOBAIS.
                    Ex.: "folha de ponto", "CNH", "GUIA DO FGTS".

    Returns:
        Path absoluto para exports/{nome_pasta}/.
    """
    return pasta_exports() / nome_pasta


def salvar_em_pasta_global(
    nome_pasta: str,
    nome_arquivo: str,
    conteudo: bytes,
    *,
    subfuncionario: Optional[str] = None,
) -> Path:
    """
    Salva um arquivo em uma pasta global de exports/.

    Pode organizar por funcionário dentro da pasta global:
        exports/Folha de Ponto/NomeFuncionario/arquivo.pdf

    Args:
        nome_pasta:     Nome da pasta global (ex: "folha de ponto").
        nome_arquivo:   Nome do arquivo com extensão (ex: "João_Fev2025.pdf").
        conteudo:       Bytes do arquivo.
        subfuncionario: Se informado, salva em subpasta do funcionário.

    Returns:
        Path onde o arquivo foi salvo.

    Raises:
        ValueError: se nome_pasta não for uma pasta global conhecida.
    """
    garantir_pastas_globais()

    destino_dir = pasta_global(nome_pasta)
    if subfuncionario:
        destino_dir = destino_dir / _sanitizar_nome(subfuncionario)
        destino_dir.mkdir(parents=True, exist_ok=True)

    # Evitar sobrescrever arquivo existente
    destino = destino_dir / nome_arquivo
    if destino.exists():
        stem = destino.stem
        suffix = destino.suffix
        contador = 1
        while destino.exists():
            destino = destino_dir / f"{stem}_{contador}{suffix}"
            contador += 1

    destino.write_bytes(conteudo)
    logger.info(
        "uploads_manager: arquivo salvo em pasta global '%s': %s",
        nome_pasta, destino.name,
    )
    _sync_drive(destino, conteudo)
    return destino


def listar_pasta_global(nome_pasta: str) -> list[dict]:
    """
    Lista arquivos de uma pasta global, incluindo subpastas de funcionários.

    Args:
        nome_pasta: Nome da pasta global.

    Returns:
        Lista de dicts com: nome, tamanho_kb, data_mod, caminho, funcionario.
    """
    pasta = pasta_global(nome_pasta)
    if not pasta.exists():
        return []

    arquivos: list[dict] = []
    from datetime import datetime

    # Arquivos diretos na pasta global
    for arq in sorted(pasta.iterdir()):
        if arq.is_file() and not arq.name.startswith("."):
            arquivos.append({
                "nome": arq.name,
                "tamanho_kb": round(arq.stat().st_size / 1024, 1),
                "data_mod": datetime.fromtimestamp(arq.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
                "caminho": str(arq),
                "funcionario": "",
            })
        elif arq.is_dir() and not arq.name.startswith("."):
            # Subpasta de funcionário
            for sub_arq in sorted(arq.iterdir()):
                if sub_arq.is_file() and not sub_arq.name.startswith("."):
                    arquivos.append({
                        "nome": sub_arq.name,
                        "tamanho_kb": round(sub_arq.stat().st_size / 1024, 1),
                        "data_mod": datetime.fromtimestamp(sub_arq.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
                        "caminho": str(sub_arq),
                        "funcionario": arq.name,
                    })

    return arquivos


def abrir_pasta_global(nome_pasta: str) -> bool:
    """
    Abre a pasta global no Explorer do Windows.

    Args:
        nome_pasta: Nome da pasta global.

    Returns:
        True se o explorer foi aberto com sucesso.
    """
    pasta = pasta_global(nome_pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    return abrir_pasta_explorer(str(pasta))


def gerar_nome_folha_ponto(nome_funcionario: str, mes: int, ano: int) -> str:
    """
    Gera nome padronizado para arquivos de Folha de Ponto.

    Padrão: Primeiro_FolhaPonto_AAAA_MM.pdf
    Ex.: Joao_FolhaPonto_2025_09.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_FolhaPonto_{ano}_{mes:02d}.pdf"


def gerar_nome_guia_fgts(nome_funcionario: str, mes: int, ano: int) -> str:
    """
    Gera nome padronizado para Guias do FGTS.

    Padrão: Primeiro_FGTS_AAAA_MM.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_FGTS_{ano}_{mes:02d}.pdf"


def gerar_nome_ordem_servico(nome_funcionario: str, numero: str = "") -> str:
    """
    Gera nome padronizado para Ordens de Serviço.

    Padrão: Primeiro_OS_NNNN.pdf ou Primeiro_OS.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    if numero:
        return f"{primeiro}_OS_{numero}.pdf"
    from datetime import date
    return f"{primeiro}_OS_{date.today().strftime('%Y%m%d')}.pdf"


def gerar_nome_periodico(nome_funcionario: str, tipo: str, ano: int) -> str:
    """
    Gera nome padronizado para exames periódicos.

    Padrão: Primeiro_Periodico_TipoExame_AAAA.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    tipo_slug = tipo.replace(" ", "_").replace("/", "-")
    return f"{primeiro}_Periodico_{tipo_slug}_{ano}.pdf"


def gerar_nome_cnh(nome_funcionario: str) -> str:
    """
    Gera nome padronizado para arquivo de CNH.

    Padrão: Primeiro_CNH.pdf
    """
    primeiro = nome_funcionario.split()[0] if nome_funcionario else "Func"
    return f"{primeiro}_CNH.pdf"


def abrir_pasta_explorer(subpasta: Optional[str] = None) -> bool:
    """
    Abre a subpasta (ou uploads/) no Windows Explorer.
    Retorna True se conseguiu abrir.
    """
    garantir_pastas()
    alvo = (pasta_uploads() / subpasta) if subpasta else pasta_uploads()
    try:
        if sys.platform == "win32":
            os.startfile(str(alvo))
        elif sys.platform == "darwin":
            os.system(f'open "{alvo}"')
        else:
            os.system(f'xdg-open "{alvo}"')
        return True
    except Exception as exc:
        logger.error("uploads_manager.abrir_pasta_explorer: %s", exc)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# PASTA POR FUNCIONÁRIO  (exports/funcionarios/{nome}/)
# ─────────────────────────────────────────────────────────────────────────────

# Subcategorias dentro da pasta de cada funcionário
CATEGORIAS_FUNCIONARIO: list[str] = [
    "AMBIENTAL",
    "ASO",
    "Atestados Médicos",
    "CNH",
    "Cursos NR",
    "Documentos Pessoais",
    "EPI",
    "folha de ponto",
    "GUIA DO FGTS",
    "Histórico",
    "Ocorrências",
    "ORDEM DE SERVIÇO",
    "PERIODICOS",
]

ICONES_CATEGORIA: dict[str, str] = {
    "AMBIENTAL":          "🌿",
    "ASO":                "🏥",
    "Atestados Médicos":  "💊",
    "CNH":                "🚗",
    "Cursos NR":          "🎓",
    "Documentos Pessoais":"🪪",
    "EPI":                "🦺",
    "folha de ponto":     "🗓️",
    "GUIA DO FGTS":       "🏦",
    "Histórico":          "📜",
    "Ocorrências":        "⚠️",
    "ORDEM DE SERVIÇO":   "📋",
    "PERIODICOS":         "🩺",
}

# Pastas globais em exports/ (não são por funcionário)
PASTAS_GLOBAIS: list[str] = [
    "AMBIENTAL",
    "CNH",
    "folha de ponto",
    "GUIA DO FGTS",
    "ORDEM DE SERVIÇO",
    "PERIODICOS",
    "funcionarios",   # pasta raiz dos arquivos por funcionário (já existia)
]

# Subpastas dentro de cada pasta global (nível 2)
SUBPASTAS_GLOBAIS: dict[str, list[str]] = {
    "AMBIENTAL": [
        "DEVOLUÇÃO DE EMBALAGENS",
        "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)",
    ],
}

ICONES_PASTA_GLOBAL: dict[str, str] = {
    "AMBIENTAL":       "🌿",
    "CNH":             "🚗",
    "folha de ponto":  "🗓️",
    "GUIA DO FGTS":    "🏦",
    "ORDEM DE SERVIÇO":"📋",
    "PERIODICOS":      "🩺",
    "funcionarios":    "👤",
    # Subpastas de AMBIENTAL
    "DEVOLUÇÃO DE EMBALAGENS":            "📦",
    "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)":  "📸",
}

# Mapeamento: tipo de documento → categoria dentro da pasta do funcionário
_TIPO_PARA_CATEGORIA: dict[str, str] = {
    # ASOs
    "ASO Admissional":        "ASO",
    "ASO Periódico":          "ASO",
    "ASO Demissional":        "ASO",
    "ASO Retorno ao Trabalho":"ASO",
    "ASO Mudança de Função":  "ASO",
    "ASO (Atestado de Saúde Ocupacional)": "ASO",
    # Atestados de afastamento
    "Atestado Médico":        "Atestados Médicos",
    "Médico":                 "Atestados Médicos",
    "Odontológico":           "Atestados Médicos",
    "Psicológico":            "Atestados Médicos",
    "Acidente de Trabalho":   "Atestados Médicos",
    "Maternidade/Paternidade":"Atestados Médicos",
    "Acompanhamento Familiar":"Atestados Médicos",
    # EPI
    "Ficha de EPI":           "EPI",
    # Cursos e NR
    "Certificado de Treinamento": "Cursos NR",
    "NR": "Cursos NR",
    # Documentos pessoais
    "RG / Identidade":        "Documentos Pessoais",
    "CPF":                    "Documentos Pessoais",
    "CTPS":                   "Documentos Pessoais",
    "Contrato de Trabalho":   "Documentos Pessoais",
    "Termo de Advertência":   "Histórico",
    "Declaração de Residência":"Documentos Pessoais",
    "Outros":                 "Documentos Pessoais",
    # Novos tipos → novas categorias
    "Devolução de Embalagens":             "AMBIENTAL",
    "Kit Mitigação Ambiental":             "AMBIENTAL",
    "Foto Ambiental":                      "AMBIENTAL",
    "AMBIENTAL":                           "AMBIENTAL",
    "CNH":                    "CNH",
    "Carteira de Motorista":  "CNH",
    "Habilitação":            "CNH",
    "folha de ponto":         "folha de ponto",
    "Espelho de Ponto":       "folha de ponto",
    "Ponto Mensal":           "folha de ponto",
    "GUIA DO FGTS":           "GUIA DO FGTS",
    "FGTS":                   "GUIA DO FGTS",
    "GRRF":                   "GUIA DO FGTS",
    "ORDEM DE SERVIÇO":       "ORDEM DE SERVIÇO",
    "OS":                     "ORDEM DE SERVIÇO",
    "Periódico":              "PERIODICOS",
    "Exame Periódico":        "PERIODICOS",
    "Exame Admissional":      "PERIODICOS",
    "Exame Demissional":      "PERIODICOS",
    "PCMSO":                  "PERIODICOS",
}


def _sanitizar_nome(nome: str) -> str:
    """Sanitiza nome de funcionário para uso como nome de pasta."""
    return "".join(
        c for c in nome.strip() if c.isalnum() or c in (" ", "-", "_", ".")
    ).strip()


def pasta_exports() -> Path:
    """Retorna o Path da pasta exports/."""
    return _raiz_projeto() / "exports"


def pasta_uploads_ambiental(subpasta: str = "") -> Path:
    """
    Retorna o Path da pasta uploads/AMBIENTAL/{subpasta}/.

    AMBIENTAL fica em uploads/ (não em exports/) porque são arquivos
    enviados manualmente pelo usuário (fotos, comprovantes).
    Cria a pasta se não existir.

    Args:
        subpasta: "DEVOLUÇÃO DE EMBALAGENS" ou "KIT - MITIGAÇÃO AMBIENTAL (FOTOS)"
                  Se vazio, retorna uploads/AMBIENTAL/
    """
    raiz = pasta_uploads() / "AMBIENTAL"
    if subpasta:
        raiz = raiz / subpasta
    raiz.mkdir(parents=True, exist_ok=True)
    return raiz


def pasta_funcionarios() -> Path:
    """Retorna o Path de exports/funcionarios/."""
    return pasta_exports() / "funcionarios"


def pasta_funcionario(nome: str) -> Path:
    """Retorna o Path da pasta individual do funcionário."""
    return pasta_funcionarios() / _sanitizar_nome(nome)


def garantir_pasta_funcionario(nome: str) -> Path:
    """
    Cria a estrutura completa de pastas do funcionário se não existir.
    Retorna o Path da pasta raiz do funcionário.
    """
    raiz = pasta_funcionario(nome)
    raiz.mkdir(parents=True, exist_ok=True)
    for cat in CATEGORIAS_FUNCIONARIO:
        (raiz / cat).mkdir(exist_ok=True)
    logger.debug("uploads_manager: pasta criada para '%s'", nome)
    return raiz


def salvar_no_funcionario(
    nome: str,
    categoria: str,
    nome_arquivo: str,
    conteudo: bytes,
    sobrescrever: bool = False,
) -> Optional[Path]:
    """
    Salva arquivo na pasta do funcionário em exports/funcionarios/{nome}/{categoria}/.

    Args:
        nome:         Nome do funcionário (será sanitizado).
        categoria:    Subcategoria (ASO, EPI, Cursos NR, etc.).
        nome_arquivo: Nome do arquivo.
        conteudo:     Bytes do arquivo.
        sobrescrever: Se False adiciona sufixo numérico em caso de conflito.

    Returns:
        Path do arquivo salvo, ou None se erro.
    """
    garantir_pasta_funcionario(nome)
    destino = pasta_funcionario(nome) / categoria
    destino.mkdir(exist_ok=True)

    caminho = destino / nome_arquivo
    if not sobrescrever and caminho.exists():
        stem, suffix = caminho.stem, caminho.suffix
        i = 1
        while caminho.exists():
            caminho = destino / f"{stem}_{i}{suffix}"
            i += 1

    try:
        caminho.write_bytes(conteudo)
        logger.info("uploads_manager: funcionario '%s' → '%s'", nome, caminho)
        _sync_drive(caminho, conteudo)
        return caminho
    except Exception as exc:
        logger.error("uploads_manager.salvar_no_funcionario: %s", exc)
        return None


def salvar_documento_funcionario(
    nome: str,
    tipo_doc: str,
    nome_arquivo: str,
    conteudo: bytes,
    sobrescrever: bool = False,
) -> Optional[Path]:
    """
    Salva na pasta do funcionário inferindo a categoria a partir do tipo do documento.
    Conveniente para chamada de outros módulos (atestados, epi, cursos_nr, etc.).
    """
    categoria = _TIPO_PARA_CATEGORIA.get(tipo_doc, "Documentos Pessoais")
    return salvar_no_funcionario(nome, categoria, nome_arquivo, conteudo, sobrescrever)


def listar_pasta_funcionario(nome: str) -> dict[str, list[dict]]:
    """
    Lista todos os arquivos na pasta do funcionário, agrupados por categoria.

    Returns:
        Dict {categoria: [{nome, caminho, tamanho_kb, extensao, modificado}, ...]}
    """
    raiz = pasta_funcionario(nome)
    resultado: dict[str, list[dict]] = {cat: [] for cat in CATEGORIAS_FUNCIONARIO}

    if not raiz.exists():
        return resultado

    for cat in CATEGORIAS_FUNCIONARIO:
        pasta_cat = raiz / cat
        if not pasta_cat.exists():
            continue
        for arq in sorted(pasta_cat.iterdir()):
            if arq.is_file() and arq.name not in (".gitkeep", "Thumbs.db"):
                resultado[cat].append({
                    "nome":        arq.name,
                    "caminho":     str(arq),
                    "tamanho_kb":  round(arq.stat().st_size / 1024, 1),
                    "extensao":    arq.suffix.lower(),
                    "modificado":  arq.stat().st_mtime,
                })
    return resultado


# ── Stub multiplataforma para os.startfile (ausente no Linux/macOS) ─────────
# Garante que patch("uploads_manager.os.startfile") funcione em todos os SOs.
if not hasattr(os, "startfile"):
    os.startfile = None  # type: ignore[attr-defined]


def abrir_pasta_funcionario(nome: str) -> bool:
    """Abre a pasta do funcionário no Explorer / Finder."""
    pasta = pasta_funcionario(nome)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(str(pasta))
        elif sys.platform == "darwin":
            os.system(f'open "{pasta}"')
        else:
            os.system(f'xdg-open "{pasta}"')
        return True
    except Exception as exc:
        logger.error("uploads_manager.abrir_pasta_funcionario: %s", exc)
        return False


def garantir_pastas_todos_funcionarios(nomes: list[str]) -> int:
    """
    Garante que cada funcionário da lista tenha sua pasta criada.
    Retorna a quantidade de pastas criadas/verificadas.
    """
    for nome in nomes:
        garantir_pasta_funcionario(nome)
    return len(nomes)



def widget_explorador_uploads() -> None:
    """
    Renderiza um painel Streamlit para navegar e gerenciar as subpastas de uploads.
    Pode ser incorporado em qualquer aba (arquivo_digital, cursos_nr, epi, etc.).
    """
    import streamlit as st

    garantir_pastas()

    st.markdown("### 📂 Pastas de Documentos")
    st.caption(
        f"Localização: `.../{pasta_uploads().name}/`  —  "
        "organização automática por tipo de documento."
    )

    # Cards por subpasta
    cols = st.columns(len(SUBPASTAS))
    for col, sub in zip(cols, SUBPASTAS):
        arquivos = listar_arquivos(sub)
        ico = ICONES_PASTA.get(sub, "📁")
        desc = DESCRICOES_PASTA.get(sub, "")
        with col:
            with st.container(border=True):
                st.markdown(f"**{ico} {sub}**")
                st.caption(desc)
                st.metric("Arquivos", len(arquivos))
                _drive_url = DRIVE_URLS.get(sub)
                if _drive_url:
                    st.link_button(
                        "📂 Abrir no Drive",
                        url=_drive_url,
                        use_container_width=True,
                    )
                else:
                    if st.button(
                        "📂 Abrir",
                        key=f"btn_abrir_{sub}",
                        use_container_width=True,
                    ):
                        abrir_pasta_explorer(sub)

    # Listagem expandida
    with st.expander("📋 Listar todos os arquivos", expanded=False):
        todos = listar_arquivos()
        if not todos:
            st.info("Nenhum arquivo nas pastas de uploads ainda.")
        else:
            import pandas as pd
            df = pd.DataFrame(todos)[["pasta", "nome", "tamanho_kb", "extensao"]]
            df.columns = ["Pasta", "Arquivo", "Tamanho (KB)", "Ext."]
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"Total: {len(todos)} arquivo(s)")


def widget_ficha_funcionario(nome: str) -> None:
    """Facade — implementação em utils/ficha_funcionario.py."""
    try:
        from utils.ficha_funcionario import widget_ficha_funcionario as _fn
    except ImportError:
        from ficha_funcionario import widget_ficha_funcionario as _fn
    _fn(nome)


def widget_painel_360(nome: str) -> None:
    """Facade — implementação em utils/ficha_funcionario.py."""
    try:
        from utils.ficha_funcionario import widget_painel_360 as _fn
    except ImportError:
        from ficha_funcionario import widget_painel_360 as _fn
    _fn(nome)

