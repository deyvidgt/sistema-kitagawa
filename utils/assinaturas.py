# -*- coding: utf-8 -*-
"""
assinaturas.py — Assinatura de documentos pelo gov.br (fluxo manual)
===================================================================
O gov.br não tem API para empresas privadas: o funcionário assina o PDF no
assinador do ITI (https://assinador.iti.br) com a conta gov.br dele e devolve
o arquivo assinado. Este módulo guarda o fluxo:

  1. registrar_pendente()  — o PDF gerado pelo sistema (contrato, OS NR-01,
                              advertência, ficha de EPI) fica aguardando assinatura
  2. analisar_pdf_assinado() — lê a assinatura digital do PDF devolvido: nome e CPF
                              do certificado, emissor (gov.br / ICP-Brasil), se o
                              conteúdo bate com o resumo assinado e se é o mesmo
                              documento enviado
  3. concluir()            — confere com o CPF do funcionário, guarda o PDF
                              assinado e arquiva no Arquivo Digital

A validade jurídica completa (cadeia do certificado) se confere no validador
oficial: https://validar.iti.gov.br — o link aparece na tela.

UI em assinaturas_ui.py (facade `aba_assinaturas`) e `botao_enviar_assinatura`
para as telas que geram os PDFs.
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Optional

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

URL_ASSINADOR = "https://assinador.iti.br"
URL_VALIDADOR = "https://validar.iti.gov.br"

TIPOS: dict[str, str] = {
    "contrato":    "Contrato de trabalho",
    "os_nr01":     "Ordem de Serviço NR-01",
    "advertencia": "Termo de advertência",
    "recibo_epi":  "Ficha / recibo de EPI",
}
# Tipo correspondente no Arquivo Digital (arquivo_digital._TIPOS_DOC)
_TIPO_ARQUIVO_DIGITAL = {
    "contrato":    "Contrato de Trabalho",
    "os_nr01":     "Outros",
    "advertencia": "Termo de Advertência",
    "recibo_epi":  "Ficha de EPI",
}
STATUS = {"pendente": "⏳ Aguardando assinatura", "assinado": "✅ Assinado", "cancelado": "🚫 Cancelado"}

_MAX_BYTES = 10 * 1024 * 1024


def _sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# BANCO
# ─────────────────────────────────────────────────────────────────────────────

_COLS_LISTA = ("id", "tipo", "funcionario", "titulo", "arquivo_nome", "status", "criado_por",
               "criado_em", "signatario_nome", "signatario_cpf", "certificado_emissor",
               "cpf_confere", "mesmo_documento", "integridade", "conferido_por",
               "assinado_em", "observacao")


def registrar_pendente(tipo: str, funcionario: str, titulo: str, arquivo_nome: str,
                       pdf: bytes, usuario: str = "") -> int:
    """Guarda o PDF aguardando assinatura. Retorna o id (ou -1).

    O mesmo PDF (mesmo conteúdo) para o mesmo funcionário não é duplicado.
    """
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de documento desconhecido: {tipo}")
    if not pdf or not pdf.startswith(b"%PDF"):
        raise ValueError("O arquivo não é um PDF.")
    h = _sha256(pdf)
    try:
        with get_connection() as conn:
            ja = conn.execute(
                "SELECT id FROM assinaturas_documentos WHERE hash_original=? AND funcionario=? "
                "AND status != 'cancelado'", (h, funcionario)).fetchall()
            if ja:
                return int(ja[0][0])
            cur = conn.execute(
                """INSERT INTO assinaturas_documentos
                     (tipo, funcionario, titulo, arquivo_nome, pdf_original, hash_original, criado_por)
                   VALUES (?,?,?,?,?,?,?)""",
                (tipo, funcionario, titulo or TIPOS[tipo], arquivo_nome, pdf, h, usuario))
            return int(cur.lastrowid or -1)
    except Exception as e:
        logger.error("assinaturas.registrar_pendente: %s", e)
        return -1


def listar(status: Optional[str] = None, funcionario: Optional[str] = None) -> list[dict]:
    """Lista sem os PDFs (leve para o Turso)."""
    sql = f"SELECT {', '.join(_COLS_LISTA)} FROM assinaturas_documentos WHERE 1=1"
    params: list = []
    if status:
        sql += " AND status=?"
        params.append(status)
    if funcionario:
        sql += " AND funcionario=?"
        params.append(funcionario)
    sql += " ORDER BY id DESC"
    try:
        with get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as e:
        logger.error("assinaturas.listar: %s", e)
        return []
    return [dict(zip(_COLS_LISTA, r)) for r in rows]


def obter_pdf(doc_id: int, assinado: bool = False) -> Optional[bytes]:
    col = "pdf_assinado" if assinado else "pdf_original"
    try:
        with get_connection() as conn:
            rows = conn.execute(f"SELECT {col} FROM assinaturas_documentos WHERE id=?",
                                (doc_id,)).fetchall()
    except Exception as e:
        logger.error("assinaturas.obter_pdf: %s", e)
        return None
    return bytes(rows[0][0]) if rows and rows[0][0] is not None else None


def cancelar(doc_id: int, usuario: str = "", motivo: str = "") -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE assinaturas_documentos SET status='cancelado', conferido_por=?, observacao=? "
                "WHERE id=? AND status='pendente'", (usuario, motivo, doc_id))
    except Exception as e:
        logger.error("assinaturas.cancelar: %s", e)
        return False
    _auditar("CANCELAR_ASSINATURA", f"Documento #{doc_id} cancelado. {motivo}".strip(), usuario)
    return True


def _auditar(operacao: str, descricao: str, usuario: str) -> None:
    try:
        try:
            from utils.audit import audit
        except ImportError:
            from audit import audit
        audit.registrar_evento(operacao, descricao, usuario=usuario or None)
    except Exception as e:
        logger.debug("assinaturas: auditoria — %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# LEITURA DA ASSINATURA DIGITAL DO PDF
# ─────────────────────────────────────────────────────────────────────────────

_RE_BYTERANGE = re.compile(rb"/ByteRange\s*\[\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*\]")
_OID_CPF_ICP = "2.16.76.1.3.1"  # ICP-Brasil: data de nascimento (8) + CPF (11) + ...


def _der_completo(dados: bytes) -> bytes:
    """Corta o DER no tamanho declarado (o /Contents vem completado com zeros)."""
    if len(dados) < 2 or dados[0] != 0x30:
        return dados
    n = dados[1]
    if n < 0x80:
        return dados[: 2 + n]
    qtd = n & 0x7F
    tamanho = int.from_bytes(dados[2: 2 + qtd], "big")
    return dados[: 2 + qtd + tamanho]


def _so_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _cpf_do_certificado(cert) -> str:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    cns = [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    for cn in cns:  # padrão ICP-Brasil: "NOME COMPLETO:12345678900"
        m = re.search(r":(\d{11})\b", cn)
        if m:
            return m.group(1)
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        for outro in san.get_values_for_type(x509.OtherName):
            if outro.type_id.dotted_string == _OID_CPF_ICP:
                digitos = _so_digitos(outro.value.decode("latin-1", "ignore"))
                if len(digitos) >= 19:
                    return digitos[8:19]
    except x509.ExtensionNotFound:
        pass
    for attr in cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER):
        digitos = _so_digitos(attr.value)
        if len(digitos) == 11:
            return digitos
    return ""


def _certificado_do_signatario(certs: list):
    """O certificado final (não-AC) entre os que vêm no PKCS#7."""
    from cryptography import x509
    for c in certs:
        try:
            if not c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
                return c
        except x509.ExtensionNotFound:
            return c
    return certs[0] if certs else None


def _nome_cn(name) -> str:
    from cryptography.x509.oid import NameOID
    attrs = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return attrs[0].value if attrs else name.rfc4514_string()


def analisar_pdf_assinado(pdf: bytes) -> dict:
    """Lê as assinaturas do PDF. Retorna:

    {assinado, assinaturas: [{nome, cpf, emissor, govbr, integridade, cobre_arquivo_todo}], erro}

    integridade: o resumo (hash) do conteúdo assinado está dentro da assinatura —
    se o PDF foi alterado depois de assinado, dá False. Não substitui o
    validador oficial do ITI (cadeia de certificados).
    """
    resultado = {"assinado": False, "assinaturas": [], "erro": ""}
    if not pdf or not pdf.startswith(b"%PDF"):
        resultado["erro"] = "O arquivo não é um PDF."
        return resultado
    try:
        from cryptography.hazmat.primitives.serialization import pkcs7
    except ImportError:
        resultado["erro"] = "Biblioteca 'cryptography' não instalada."
        return resultado

    for m in _RE_BYTERANGE.finditer(pdf):
        a, b, c, d = (int(x) for x in m.groups())
        if c + d > len(pdf) or a + b > c:
            continue
        hexa = pdf[a + b: c].strip().lstrip(b"<").rstrip(b">")
        try:
            der = _der_completo(bytes.fromhex(hexa.decode("ascii")))
            certs = pkcs7.load_der_pkcs7_certificates(der)
        except Exception as e:
            logger.debug("assinaturas: assinatura ilegível — %s", e)
            continue
        cert = _certificado_do_signatario(certs)
        if cert is None:
            continue
        conteudo = pdf[a: a + b] + pdf[c: c + d]
        integridade = any(getattr(hashlib, alg)(conteudo).digest() in der
                          for alg in ("sha256", "sha512", "sha384", "sha1"))
        emissor = _nome_cn(cert.issuer)
        nome_cn = _nome_cn(cert.subject)
        resultado["assinaturas"].append({
            "nome": nome_cn.split(":")[0].strip(),
            "cpf": _cpf_do_certificado(cert),
            "emissor": emissor,
            "govbr": "governo federal" in emissor.lower() or "gov.br" in emissor.lower(),
            "integridade": integridade,
            "cobre_arquivo_todo": a == 0 and c + d == len(pdf),
        })
    resultado["assinado"] = bool(resultado["assinaturas"])
    if not resultado["assinado"]:
        resultado["erro"] = ("Nenhuma assinatura digital encontrada no PDF. O funcionário precisa "
                             f"assinar em {URL_ASSINADOR} e devolver o arquivo baixado de lá.")
    return resultado


def _cpf_do_funcionario(nome: str) -> str:
    try:
        try:
            from utils.cpf_cripto import decifrar_cpf
        except ImportError:
            from cpf_cripto import decifrar_cpf
        with get_connection() as conn:
            rows = conn.execute("SELECT cpf FROM funcionarios WHERE nome=?", (nome,)).fetchall()
        return _so_digitos(decifrar_cpf(rows[0][0]) or "") if rows and rows[0][0] else ""
    except Exception as e:
        logger.debug("assinaturas: CPF de %s — %s", nome, e)
        return ""


def conferir(doc_id: int, pdf_assinado: bytes) -> dict:
    """Análise completa para a tela, sem gravar nada.

    {ok, analise, cpf_funcionario, cpf_confere, mesmo_documento, problemas: [str]}
    ok = pode concluir sem confirmação extra.
    """
    problemas: list[str] = []
    analise = analisar_pdf_assinado(pdf_assinado)
    item = next((d for d in listar() if d["id"] == doc_id), None)
    if item is None:
        return {"ok": False, "analise": analise, "cpf_funcionario": "", "cpf_confere": False,
                "mesmo_documento": False, "problemas": ["Documento não encontrado."]}
    original = obter_pdf(doc_id) or b""
    # O assinador grava a assinatura no fim do arquivo (atualização incremental):
    # o original fica intacto no começo do PDF assinado.
    mesmo = bool(original) and pdf_assinado.startswith(original)
    cpf_func = _cpf_do_funcionario(item["funcionario"])
    cpfs = {a["cpf"] for a in analise["assinaturas"] if a["cpf"]}
    cpf_confere = bool(cpf_func) and cpf_func in cpfs

    if not analise["assinado"]:
        problemas.append(analise["erro"])
    else:
        if not any(a["integridade"] for a in analise["assinaturas"]):
            problemas.append("O conteúdo não confere com o resumo assinado (PDF alterado depois de assinar?).")
        if not cpf_func:
            problemas.append("O funcionário não tem CPF cadastrado para conferir com o certificado.")
        elif not cpfs:
            problemas.append("Não foi possível ler o CPF no certificado — confira no validador do ITI.")
        elif not cpf_confere:
            problemas.append("O CPF do certificado não é o do funcionário.")
        if not mesmo:
            problemas.append("Não deu para confirmar que é o mesmo PDF enviado — confira o conteúdo.")
    return {"ok": analise["assinado"] and not problemas, "analise": analise,
            "cpf_funcionario": cpf_func, "cpf_confere": cpf_confere,
            "mesmo_documento": mesmo, "problemas": problemas}


def concluir(doc_id: int, pdf_assinado: bytes, usuario: str = "", confirmar_pendencias: bool = False,
             observacao: str = "") -> dict:
    """Grava o PDF assinado. Sem assinatura digital, recusa sempre; outras
    pendências (CPF, mesmo documento) só passam com confirmar_pendencias=True."""
    if len(pdf_assinado) > _MAX_BYTES:
        return {"ok": False, "erro": "Arquivo maior que 10 MB."}
    res = conferir(doc_id, pdf_assinado)
    if not res["analise"]["assinado"]:
        return {"ok": False, "erro": res["analise"]["erro"]}
    if res["problemas"] and not confirmar_pendencias:
        return {"ok": False, "erro": "Há pendências na conferência.", "conferencia": res}
    ass = res["analise"]["assinaturas"][0]
    integridade = any(a["integridade"] for a in res["analise"]["assinaturas"])
    try:
        with get_connection() as conn:
            conn.execute(
                """UPDATE assinaturas_documentos SET
                       status='assinado', pdf_assinado=?, hash_assinado=?, signatario_nome=?,
                       signatario_cpf=?, certificado_emissor=?, cpf_confere=?, mesmo_documento=?,
                       integridade=?, conferido_por=?, assinado_em=datetime('now','localtime'),
                       observacao=?
                   WHERE id=? AND status='pendente'""",
                (pdf_assinado, _sha256(pdf_assinado), ass["nome"], ass["cpf"], ass["emissor"],
                 int(res["cpf_confere"]), int(res["mesmo_documento"]), int(integridade),
                 usuario, "; ".join(res["problemas"] + ([observacao] if observacao else [])), doc_id))
    except Exception as e:
        logger.error("assinaturas.concluir: %s", e)
        return {"ok": False, "erro": f"Falha ao gravar: {e}"}
    item = next((d for d in listar() if d["id"] == doc_id), {})
    _arquivar(item, pdf_assinado, usuario)
    _auditar("ASSINATURA_GOVBR",
             f"Documento #{doc_id} ({item.get('titulo', '')}) de {item.get('funcionario', '')} "
             f"assinado por {ass['nome']}" + (" — com pendências confirmadas" if res["problemas"] else ""),
             usuario)
    return {"ok": True, "erro": "", "conferencia": res}


def _arquivar(item: dict, pdf: bytes, usuario: str) -> None:
    """Cópia no Arquivo Digital do funcionário (best effort) e, para a OS NR-01,
    registra a OS como assinada."""
    if not item:
        return
    nome_arq = item["arquivo_nome"].replace(".pdf", "") + "_assinado.pdf"
    try:
        try:
            from utils.arquivo_digital import salvar_documento
        except ImportError:
            from arquivo_digital import salvar_documento
        salvar_documento(item["funcionario"], _TIPO_ARQUIVO_DIGITAL[item["tipo"]], nome_arq, pdf,
                         "application/pdf", descricao=f"{item['titulo']} — assinado no gov.br",
                         usuario=usuario)
    except Exception as e:
        logger.warning("assinaturas: arquivar no Arquivo Digital — %s", e)
    if item["tipo"] == "os_nr01":
        try:
            from datetime import date
            try:
                from utils.ordem_servico import salvar_os
            except ImportError:
                from ordem_servico import salvar_os
            salvar_os(item["funcionario"], data_emissao=str(item["criado_em"])[:10],
                      data_assinatura=date.today().isoformat(), assinado=True, responsavel=usuario,
                      observacao="Assinada no gov.br", arquivo_bytes=pdf, arquivo_nome=nome_arq)
        except Exception as e:
            logger.warning("assinaturas: registrar OS assinada — %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# MENSAGEM PARA O FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def instrucoes_funcionario(funcionario: str, titulo: str) -> str:
    primeiro = (funcionario or "").split()[0].title() if funcionario else ""
    return (
        f"Olá, {primeiro}! O RH enviou o documento *{titulo}* para você assinar pelo gov.br:\n\n"
        f"1. Abra {URL_ASSINADOR} e entre com sua conta gov.br (nível prata ou ouro).\n"
        "2. Envie o PDF que o RH te mandou e posicione a assinatura.\n"
        "3. Assine e baixe o arquivo assinado.\n"
        "4. Devolva o arquivo baixado pelo Portal do Colaborador (aparece em ✍️ Para assinar) "
        "ou para o RH — não tire foto nem imprima.\n\n"
        "Qualquer dúvida, fale com o RH."
    )


def telefone_funcionario(nome: str) -> str:
    try:
        with get_connection() as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()}
            col = next((c for c in ("telefone", "celular", "whatsapp") if c in cols), None)
            if not col:
                return ""
            rows = conn.execute(f"SELECT {col} FROM funcionarios WHERE nome=?", (nome,)).fetchall()
        return _so_digitos(rows[0][0]) if rows and rows[0][0] else ""
    except Exception:
        return ""


# ─────────────────────────────────────────────────────────────────────────────
# FACADES DE UI
# ─────────────────────────────────────────────────────────────────────────────

def aba_assinaturas() -> None:
    """Facade — implementação em utils/assinaturas_ui.py."""
    try:
        from utils.assinaturas_ui import aba_assinaturas as _fn
    except ImportError:
        from assinaturas_ui import aba_assinaturas as _fn
    _fn()


def botao_enviar_assinatura(tipo: str, funcionario: str, titulo: str, arquivo_nome: str,
                            pdf: bytes, key: str) -> None:
    """Facade — implementação em utils/assinaturas_ui.py."""
    try:
        from utils.assinaturas_ui import botao_enviar_assinatura as _fn
    except ImportError:
        from assinaturas_ui import botao_enviar_assinatura as _fn
    _fn(tipo, funcionario, titulo, arquivo_nome, pdf, key)
