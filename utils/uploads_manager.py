# -*- coding: utf-8 -*-
"""
utils/uploads_manager.py
=========================
Gerenciamento dos documentos enviados — Sistema Kitagawa

Estrutura ÚNICA (local em uploads/ e, com Drive configurado, a mesma dentro da
pasta GDRIVE_FOLDER_ID):

  uploads/<NOME>/<TIPO>/<ANO>/<NOME> - <arquivo>       (documentos de funcionário)
  uploads/<TIPO>/<ANO>/<NOME> - <arquivo>              (idem, enviados antes de 2026-10-15)
  uploads/<TIPO>/<ANO>/<arquivo>                      (documentos da empresa)
  uploads/AMBIENTAL/<subpasta>/<ANO>/<arquivo>

  TIPO = PASTAS_TIPO (ASO, CNH, CURSOS NR, EPI, ORDEM DE SERVIÇO, PGRTR-PCMSO-LTCAT…)
  ANO  = ano do envio. O nome também vai no arquivo: a ficha do funcionário junta
         os arquivos dele pelo prefixo, nos dois jeitos de organizar.
  Cada arquivo é gravado uma vez só: o mesmo conteúdo no mesmo destino não
  duplica (telas que salvavam em dois lugares agora caem no mesmo arquivo).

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
# Categoria (nome usado no código e nas telas) → pasta dentro de uploads/
PASTAS_TIPO: dict[str, str] = {
    "ASO":                "ASO",
    "Atestados Médicos":  "ATESTADOS MÉDICOS",
    "CNH":                "CNH",
    "Cursos NR":          "CURSOS NR",
    "Documentos Pessoais": "DOCUMENTOS PESSOAIS",
    "EPI":                "EPI",
    "folha de ponto":     "FOLHA DE PONTO",
    "GUIA DO FGTS":       "FGTS",
    "Histórico":          "ADVERTÊNCIAS",
    "Ocorrências":        "OCORRÊNCIAS",
    "ORDEM DE SERVIÇO":   "ORDEM DE SERVIÇO",
    "PERIODICOS":         "PERIÓDICOS",
    "AMBIENTAL":          "AMBIENTAL",
    "PGRTR,PCMSO,LTCAT":  "PGRTR-PCMSO-LTCAT",
}

# Nomes das pastas antigas (uploads/… e exports/…) → categoria
_PASTA_ANTIGA: dict[str, str] = {
    "ASO (admissional)":    "ASO",
    "CURSOS, CERTIFICADOS": "Cursos NR",
    "Ficha de EPI":         "EPI",
    "PGRTR,PCMSO,LTCAT":    "PGRTR,PCMSO,LTCAT",
    "AMBIENTAL":            "AMBIENTAL",
    "CNH":                  "CNH",
    "folha de ponto":       "folha de ponto",
    "GUIA DO FGTS":         "GUIA DO FGTS",
    "ORDEM DE SERVIÇO":     "ORDEM DE SERVIÇO",
    "PERIODICOS":           "PERIODICOS",
}

# Pastas de uploads/ (uma por tipo)
SUBPASTAS: list[str] = list(PASTAS_TIPO.values())


def url_drive(pasta_local: Path) -> Optional[str]:
    """Link no Google Drive da pasta local (dentro da pasta configurada em
    GDRIVE_FOLDER_ID). None sem Drive configurado — o botão não aparece."""
    sd = _get_sd()
    if sd is None:
        return None
    try:
        return sd.url_pasta_local(pasta_local)
    except Exception as exc:
        logger.warning("uploads_manager: link do Drive: %s", exc)
        return None


# Mapeamento: tipo de documento (de arquivo_digital.py / cursos_nr.py) → subpasta
_TIPO_PARA_PASTA: dict[str, str] = {
    # ── ASO / Saúde ──────────────────────────────────────────────────────────
    "ASO (Atestado de Saúde Ocupacional)":  "ASO (admissional)",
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
    "ASO": "🏥", "ATESTADOS MÉDICOS": "💊", "CNH": "🚗", "CURSOS NR": "🎓",
    "DOCUMENTOS PESSOAIS": "🪪", "EPI": "🦺", "FOLHA DE PONTO": "🗓️", "FGTS": "🏦",
    "ADVERTÊNCIAS": "📜", "OCORRÊNCIAS": "⚠️", "ORDEM DE SERVIÇO": "📋",
    "PERIÓDICOS": "🩺", "AMBIENTAL": "🌿", "PGRTR-PCMSO-LTCAT": "📑",
}

# Descrição de cada pasta
DESCRICOES_PASTA: dict[str, str] = {
    "ASO":                 "Atestados de Saúde Ocupacional",
    "ATESTADOS MÉDICOS":   "Atestados de afastamento",
    "CNH":                 "Carteiras de motorista",
    "CURSOS NR":           "Certificados de treinamentos NR e outros cursos",
    "DOCUMENTOS PESSOAIS": "RG, CPF, CTPS, contrato e outros",
    "EPI":                 "Fichas de EPI assinadas",
    "FOLHA DE PONTO":      "Folhas e espelhos de ponto",
    "FGTS":                "Guias e relatórios do FGTS",
    "ADVERTÊNCIAS":        "Termos de advertência e histórico",
    "OCORRÊNCIAS":         "Registros de ocorrências",
    "ORDEM DE SERVIÇO":    "Ordens de Serviço NR-01",
    "PERIÓDICOS":          "Exames periódicos",
    "AMBIENTAL":           "Devolução de embalagens e kit de mitigação",
    "PGRTR-PCMSO-LTCAT":   "Programas de SST: PGRTR, PCMSO e LTCAT",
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


def _categoria(tipo: str, mapa_tipos: Optional[dict] = None) -> str:
    """Categoria de PASTAS_TIPO para um tipo de documento, pasta antiga ou categoria."""
    if tipo in PASTAS_TIPO:
        return tipo
    if tipo in _PASTA_ANTIGA:
        return _PASTA_ANTIGA[tipo]
    for mapa in (mapa_tipos or {}, _TIPO_PARA_CATEGORIA):
        valor = mapa.get(tipo)
        if valor:
            return _categoria(valor) if valor not in PASTAS_TIPO else valor
    for cat, pasta in PASTAS_TIPO.items():  # já é o nome da pasta nova
        if tipo == pasta:
            return cat
    return "Documentos Pessoais"


def pasta_para_tipo(tipo_doc: str) -> Path:
    """Pasta uploads/<TIPO>/ do tipo de documento (sem o ano)."""
    return pasta_uploads() / PASTAS_TIPO[_categoria(tipo_doc, _TIPO_PARA_PASTA)]


def _nome_com_funcionario(funcionario: Optional[str], nome_arquivo: str) -> str:
    """'<NOME> - arquivo' (o nome do funcionário identifica o arquivo na pasta do tipo)."""
    if not funcionario:
        return nome_arquivo
    prefixo = f"{_sanitizar_nome(funcionario)} - "
    return nome_arquivo if nome_arquivo.startswith(prefixo) else prefixo + nome_arquivo


def caminho_documento(
    tipo: str,
    nome_arquivo: str,
    funcionario: Optional[str] = None,
    ano: Optional[int] = None,
    subpasta: str = "",
) -> Path:
    """Destino padrão:
      com funcionário: uploads/<FUNCIONÁRIO>/<TIPO>/[<subpasta>/]<ANO>/<FUNCIONÁRIO> - <arquivo>
      sem funcionário: uploads/<TIPO>/[<subpasta>/]<ANO>/<arquivo>
    (arquivos de funcionário enviados antes de 2026-10-15 ficam em uploads/<TIPO>/…;
    as listagens entendem os dois jeitos — ver _pasta_tipo)."""
    from datetime import date as _date
    pasta = pasta_para_tipo(tipo)
    nome_pasta = _sanitizar_nome(funcionario) if funcionario else ""
    if nome_pasta:
        pasta = pasta_uploads() / nome_pasta / pasta.name
    if subpasta:
        pasta = pasta / subpasta
    return pasta / str(ano or _date.today().year) / _nome_com_funcionario(funcionario, nome_arquivo)


def _gravar(caminho: Path, conteudo: bytes, sobrescrever: bool = False) -> Optional[Path]:
    """Grava (e envia ao Drive). Mesmo conteúdo já gravado no destino → reaproveita."""
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if caminho.exists() and not sobrescrever:
            stem, suffix, i = caminho.stem, caminho.suffix, 1
            candidato = caminho
            while candidato.exists():
                if candidato.read_bytes() == conteudo:
                    return candidato
                candidato = caminho.with_name(f"{stem}_{i}{suffix}")
                i += 1
            caminho = candidato
        caminho.write_bytes(conteudo)
        logger.info("uploads_manager: salvo '%s'", caminho)
        _sync_drive(caminho, conteudo)
        return caminho
    except Exception as exc:
        logger.error("uploads_manager: gravar %s: %s", caminho, exc)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# GARANTIR ESTRUTURA
# ─────────────────────────────────────────────────────────────────────────────

def garantir_pastas() -> None:
    """Cria uploads/<TIPO>/ para todos os tipos. Idempotente."""
    base = pasta_uploads()
    for pasta in PASTAS_TIPO.values():
        (base / pasta).mkdir(parents=True, exist_ok=True)
    for sub in SUBPASTAS_GLOBAIS.get("AMBIENTAL", []):
        (base / PASTAS_TIPO["AMBIENTAL"] / sub).mkdir(exist_ok=True)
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
    """Salva em uploads/<TIPO>/<ANO>/[<FUNCIONÁRIO> - ]<arquivo>. None se erro."""
    return _gravar(caminho_documento(tipo_doc, nome_arquivo, nome_funcionario), conteudo, sobrescrever)


def _pasta_tipo(partes) -> str:
    """Pasta de tipo de um arquivo, a partir das partes do caminho dentro de uploads/:
    uploads/<TIPO>/… (antigo / sem funcionário) ou uploads/<FUNCIONÁRIO>/<TIPO>/…"""
    if partes and partes[0] in SUBPASTAS:
        return partes[0]
    return partes[1] if len(partes) > 2 and partes[1] in SUBPASTAS else ""


def _com_tipo(item: dict) -> dict:
    """Corrige 'pasta' de um item do Drive (que toma a 1ª pasta após uploads/)."""
    item["pasta"] = _pasta_tipo(item["caminho_logico"].split("/")[1:])
    return item


def _item_arquivo(arq: Path) -> dict:
    from datetime import datetime
    pasta_tipo = _pasta_tipo(arq.relative_to(pasta_uploads()).parts)
    funcionario = arq.name.split(" - ", 1)[0] if " - " in arq.name else ""
    return {
        "nome":        arq.name,
        "pasta":       pasta_tipo,
        "ano":         arq.parent.name if arq.parent.name.isdigit() else "",
        "funcionario": funcionario,
        "caminho":     str(arq),
        "tamanho_kb":  round(arq.stat().st_size / 1024, 1),
        "extensao":    arq.suffix.lower(),
        "modificado":  arq.stat().st_mtime,
        "data_mod":    datetime.fromtimestamp(arq.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
    }


def _arquivos_em(pasta: Path) -> list[Path]:
    if not pasta.exists():
        return []
    return [p for p in sorted(pasta.rglob("*"))
            if p.is_file() and p.name not in (".gitkeep", "Thumbs.db", "desktop.ini")
            and not p.name.startswith(".")]


def _rel(caminho) -> str:
    return str(Path(caminho).relative_to(_raiz_projeto())).replace(os.sep, "/")


def juntar_drive(itens: list[dict], pasta: Path) -> list[dict]:
    """Soma aos itens do disco os arquivos de `pasta` que só estão no Google Drive
    (na nuvem o disco do servidor é apagado a cada reinício; o Drive não).
    Itens só do Drive vêm com caminho=None — ler com ler_arquivo()."""
    sd = _get_sd()
    if sd is None:
        return itens
    try:
        vistos = {i.get("caminho_logico") or _rel(i["caminho"]) for i in itens}
        return itens + [_com_tipo(i) for i in sd.listar_documentos_pasta(_rel(pasta))
                        if i["caminho_logico"] not in vistos]
    except Exception as exc:
        logger.warning("uploads_manager: listar %s no Drive: %s", pasta, exc)
        return itens


def ler_arquivo(item: dict) -> bytes:
    """Bytes de um item das listagens (do disco ou, se caminho=None, do Drive)."""
    if item.get("caminho"):
        return Path(item["caminho"]).read_bytes()
    sd = _get_sd()
    dados = sd.ler(item["caminho_logico"]) if sd is not None else None
    if dados is None:
        raise FileNotFoundError(item["caminho_logico"])
    return dados


def listar_arquivos(subpasta: Optional[str] = None) -> list[dict]:
    """Arquivos de um tipo (ou de todos), com pasta, ano e funcionário — disco + Drive.
    Inclui os das pastas por funcionário (uploads/<FUNCIONÁRIO>/<TIPO>/…)."""
    garantir_pastas()
    itens = [_item_arquivo(arq) for arq in _arquivos_em(pasta_uploads())]
    itens = [i for i in juntar_drive(itens, pasta_uploads()) if i["pasta"] in SUBPASTAS]
    if subpasta is not None:
        alvo = pasta_para_tipo(subpasta).name
        itens = [i for i in itens if i["pasta"] == alvo]
    return itens


# ═══════════════════════════════════════════════════════════════════════════════
# PASTAS GLOBAIS EM exports/
# ═══════════════════════════════════════════════════════════════════════════════

def garantir_pastas_globais() -> None:
    """Compatibilidade: as pastas "globais" agora são as pastas de tipo em uploads/."""
    garantir_pastas()


def pasta_global(nome_pasta: str) -> Path:
    """Pasta uploads/<TIPO>/ correspondente ao nome (antigo ou novo) da pasta."""
    return pasta_para_tipo(nome_pasta)


def salvar_em_pasta_global(
    nome_pasta: str,
    nome_arquivo: str,
    conteudo: bytes,
    *,
    subfuncionario: Optional[str] = None,
) -> Path:
    """Salva no destino de caminho_documento (pasta do funcionário, se houver).

    Telas que salvavam na pasta do funcionário E na pasta global caem no mesmo
    arquivo (não duplica). Levanta OSError se não conseguir gravar.
    """
    caminho = _gravar(caminho_documento(nome_pasta, nome_arquivo, subfuncionario), conteudo)
    if caminho is None:
        raise OSError(f"Não foi possível salvar {nome_arquivo} em {nome_pasta}")
    return caminho


def listar_pasta_global(nome_pasta: str) -> list[dict]:
    """Arquivos do tipo (todos os anos, inclusive nas pastas por funcionário,
    disco + Drive), mais recentes primeiro."""
    return sorted(listar_arquivos(nome_pasta), key=lambda i: i["modificado"], reverse=True)


def widget_baixar_arquivo(itens: list[dict], key: str) -> None:
    """Escolhe um arquivo da listagem e oferece o download (disco ou Drive)."""
    import streamlit as st

    if not itens:
        return
    idx = st.selectbox(
        "⬇️ Baixar arquivo", range(len(itens)), index=None, key=key,
        format_func=lambda k: f"{itens[k]['nome']}  ·  {itens[k].get('data_mod', '')}",
        placeholder="Escolha o arquivo…",
    )
    if idx is None:
        return
    item = itens[idx]
    try:
        dados = ler_arquivo(item)
    except Exception as exc:
        st.warning(f"Não foi possível abrir {item['nome']}: {exc}")
        return
    st.download_button(f"💾 Baixar {item['nome']}", data=dados,
                       file_name=item["nome"], key=f"{key}_dl")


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
    """Compatibilidade: não há mais pasta por funcionário — os arquivos ficam em uploads/."""
    return pasta_uploads()


def pasta_funcionario(nome: str) -> Path:
    """Compatibilidade: os arquivos do funcionário ficam nas pastas de tipo em uploads/,
    identificados pelo prefixo '<NOME> - ' (ver listar_pasta_funcionario)."""
    return pasta_uploads()


def garantir_pasta_funcionario(nome: str) -> Path:
    """Compatibilidade: garante a estrutura de uploads/ (não cria pasta por pessoa)."""
    garantir_pastas()
    return pasta_uploads()


def salvar_no_funcionario(
    nome: str,
    categoria: str,
    nome_arquivo: str,
    conteudo: bytes,
    sobrescrever: bool = False,
) -> Optional[Path]:
    """Salva documento do funcionário em uploads/<TIPO>/<ANO>/<NOME> - <arquivo>."""
    return _gravar(caminho_documento(categoria, nome_arquivo, nome), conteudo, sobrescrever)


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
    """Arquivos do funcionário (prefixo '<NOME> - ') agrupados por categoria.

    Junta o disco com o Google Drive (quando configurado): na nuvem o disco do
    servidor é apagado a cada reinício, o Drive não. Itens só do Drive vêm com
    caminho=None e caminho_logico para baixar via storage_drive.ler().
    """
    prefixo = f"{_sanitizar_nome(nome)} - "
    por_pasta = {pasta: cat for cat, pasta in PASTAS_TIPO.items()}
    resultado: dict[str, list[dict]] = {cat: [] for cat in CATEGORIAS_FUNCIONARIO}
    vistos: set[str] = set()
    for arq in _arquivos_em(pasta_uploads()):
        if not arq.name.startswith(prefixo):
            continue
        item = _item_arquivo(arq)
        cat = por_pasta.get(item["pasta"], "Documentos Pessoais")
        resultado.setdefault(cat, []).append(item)
        vistos.add(str(arq.relative_to(_raiz_projeto())).replace(os.sep, "/"))
    sd = _get_sd()
    if sd is not None:
        try:
            for item in sd.listar_documentos_funcionario(prefixo):
                if item["caminho_logico"] in vistos:
                    continue
                cat = por_pasta.get(_com_tipo(item)["pasta"], "Documentos Pessoais")
                resultado.setdefault(cat, []).append(item)
        except Exception as exc:
            logger.warning("uploads_manager: arquivos do funcionário no Drive: %s", exc)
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
    """Compatibilidade: garante uploads/ (não há pasta por funcionário)."""
    garantir_pastas()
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
        "uma pasta por tipo, dividida por ano; documentos de funcionário vão para a pasta "
        "dele (uploads/<NOME>/<TIPO>/<ANO>/)."
    )

    # Cards por pasta de tipo, 4 por linha
    todos = listar_arquivos()
    pares = []
    for i in range(0, len(SUBPASTAS), 4):
        pares += zip(st.columns(4), SUBPASTAS[i:i + 4])
    for col, sub in pares:
        arquivos = [a for a in todos if a["pasta"] == sub]
        ico = ICONES_PASTA.get(sub, "📁")
        desc = DESCRICOES_PASTA.get(sub, "")
        with col:
            with st.container(border=True):
                st.markdown(f"**{ico} {sub}**")
                st.caption(desc)
                st.metric("Arquivos", len(arquivos))
                _url = url_drive(pasta_uploads() / sub)
                if _url:
                    st.link_button("📂 Abrir no Drive", url=_url, width="stretch")

    # Listagem expandida
    with st.expander("📋 Listar todos os arquivos", expanded=False):
        if not todos:
            st.info("Nenhum arquivo nas pastas de uploads ainda.")
        else:
            import pandas as pd
            df = pd.DataFrame(todos)[["pasta", "ano", "funcionario", "nome", "tamanho_kb"]]
            df.columns = ["Pasta", "Ano", "Funcionário", "Arquivo", "Tamanho (KB)"]
            st.dataframe(df, width="stretch", hide_index=True)
            st.caption(f"Total: {len(todos)} arquivo(s)")
            widget_baixar_arquivo(todos, "upl_baixar")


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

