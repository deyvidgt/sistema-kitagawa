# -*- coding: utf-8 -*-
"""
gerar_pdfs_teste.py — Harness visual de geração de PDFs
========================================================
Gera todos os principais PDFs do sistema com dados fake e salva em
``_pdfs_teste/`` para conferência de paginação/espaçamento/acentos.

Uso:
    python tests/gerar_pdfs_teste.py

O que faz:
  • roda cada gerador com dados NORMAIS e de STRESS (nome enorme, 31 linhas
    de ponto, acentos, valores zerados);
  • salva cada PDF em _pdfs_teste/;
  • reporta OK/FALHA, tamanho em KB e nº de páginas de cada um;
  • um crash em um gerador não interrompe os demais.

Depois é só abrir a pasta _pdfs_teste/ e olhar os arquivos.
"""
from __future__ import annotations

import io
import re
import sys
import traceback
from datetime import date
from pathlib import Path

try:  # console do Windows costuma ser cp1252 — força UTF-8 para os emojis/acentos
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd

# Pasta de saída: 1º argumento da linha de comando, ou _pdfs_teste/ por padrão.
RAIZ = Path(__file__).resolve().parent.parent  # este script fica em tests/
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else (RAIZ / "_pdfs_teste")
SAIDA.mkdir(parents=True, exist_ok=True)

_ok = 0
_falhas: list[str] = []


def _num_paginas(data: bytes) -> str:
    """Conta páginas do PDF (best-effort: pypdf, senão regex)."""
    try:
        from pypdf import PdfReader
        return str(len(PdfReader(io.BytesIO(data)).pages))
    except Exception:
        try:
            from PyPDF2 import PdfReader  # type: ignore
            return str(len(PdfReader(io.BytesIO(data)).pages))
        except Exception:
            n = len(re.findall(rb"/Type\s*/Page[^s]", data))
            return str(n) if n else "?"


def run(nome_arquivo: str, func) -> None:
    """Executa um gerador, salva o PDF e reporta o resultado."""
    global _ok
    try:
        data = func()
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError(f"retornou {type(data).__name__}, esperado bytes")
        if data[:4] != b"%PDF":
            raise ValueError("bytes não começam com %PDF (arquivo inválido)")
        destino = SAIDA / f"{nome_arquivo}.pdf"
        destino.write_bytes(data)
        print(f"  ✅ {nome_arquivo:<38} {len(data)/1024:6.1f} KB  · {_num_paginas(data)} pág.")
        _ok += 1
    except Exception as e:
        _falhas.append(nome_arquivo)
        print(f"  ❌ {nome_arquivo:<38} {type(e).__name__}: {e}")
        traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# Dados de teste
# ─────────────────────────────────────────────────────────────────────────────
NOME_LONGO = "MARIA DAS DORES DA CONCEIÇÃO GONÇALVES DE ALBUQUERQUE SANTOS"

FUNC_NORMAL = {
    "nome": "MARIA COSTA", "funcao": "Analista", "turno": "T.A",
    "salario_base": 3000.0, "tipo_escala": "5X2", "data_admissao": "2022-03-01",
    "matricula": "0042", "cpf": "123.456.789-09", "setor": "Produção",
    "equipe": "ALPHA", "cbo": "7111-3.05", "pis_nis": "12345678901",
    "rg": "MG1234", "data_nascimento": "1990-05-15",
}
FUNC_STRESS = {**FUNC_NORMAL, "nome": NOME_LONGO, "funcao": "Coordenadora de Operações Especiais",
               "salario_base": 0.0, "cpf": ""}


def _df_ponto(dias: int) -> pd.DataFrame:
    linha = {
        "data": "2026-04-01", "entrada": "08:00", "almoco_ida": "12:00",
        "almoco_retorno": "13:00", "saida": "17:00", "total_horas": 8.0,
        "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
    }
    return pd.DataFrame([{**linha, "data": f"2026-04-{d:02d}"} for d in range(1, dias + 1)])


def _calc_pag(df, sal):
    try:
        from utils.calculos_pagamento import calcular_pagamento
    except ImportError:
        from utils.calculos import calcular_pagamento
    return calcular_pagamento(df, sal)


# ─────────────────────────────────────────────────────────────────────────────
# Geradores
# ─────────────────────────────────────────────────────────────────────────────
def main() -> None:
    print(f"\nGerando PDFs de teste em: {SAIDA}\n" + "─" * 70)

    # ── pdf_folha: espelho de ponto ──────────────────────────────────────────
    from utils.pdf_folha import gerar_espelho_ponto, gerar_folha_pagamento
    run("espelho_normal", lambda: gerar_espelho_ponto(_df_ponto(22), FUNC_NORMAL, mes=4, ano=2026))
    run("espelho_stress_31dias", lambda: gerar_espelho_ponto(_df_ponto(31), FUNC_STRESS, mes=4, ano=2026))
    run("espelho_vazio", lambda: gerar_espelho_ponto(pd.DataFrame(), FUNC_NORMAL, mes=1, ano=2026))

    # ── pdf_folha: holerite ──────────────────────────────────────────────────
    run("holerite_normal", lambda: gerar_folha_pagamento(
        dados_func=FUNC_NORMAL, resultado_pag=_calc_pag(_df_ponto(22), 3000.0), mes=4, ano=2026))
    run("holerite_com_descontos", lambda: gerar_folha_pagamento(
        dados_func=FUNC_NORMAL, resultado_pag=_calc_pag(_df_ponto(22), 3000.0), mes=4, ano=2026,
        descontos=[{"descricao": "Vale transporte", "valor": 180.0},
                   {"descricao": "Adiantamento quinzenal descrição bem longa para testar", "valor": 500.0}]))
    run("holerite_stress", lambda: gerar_folha_pagamento(
        dados_func=FUNC_STRESS, resultado_pag=_calc_pag(_df_ponto(31), 0.0), mes=4, ano=2026))

    # ── contrato ─────────────────────────────────────────────────────────────
    from utils.contrato_pdf import gerar_pdf_contrato
    for tipo in ("clt_indeterminado", "clt_experiencia", "clt_determinado", "clt_temporario"):
        run(f"contrato_{tipo}", lambda t=tipo: gerar_pdf_contrato(
            nome="JOAO DA SILVA", cpf="123.456.789-09", cargo="Tratorista Rural",
            salario=3000.0, data_admissao="2026-01-15", tipo=t))

    # ── PPP ──────────────────────────────────────────────────────────────────
    import utils.ppp as _ppp
    _func_ppp = {"nome": "Ana Lima", "cargo": "Operadora", "setor": "Produção",
                 "data_admissao": "2023-01-10", "salario_base": 3500.0,
                 "pis_nis": "12345678901", "cpf": "111.222.333-44",
                 "rg": "MG1234", "data_nascimento": "1990-05-15", "cbo": "7111-3.05"}
    run("ppp", lambda: _ppp._gerar_ppp(
        funcionario=_func_ppp, epis=[{"epi": "Capacete", "ca": "CA123",
        "data_entrega": "2024-01-01", "validade": "2025-01-01", "quantidade": 1}],
        asos=[], riscos=[], empresa="Empresa Teste", cnpj="00.000.000/0001-00",
        responsavel="Dr. Resp", crea_cnpj_resp="12345678901"))

    # ── crachá ───────────────────────────────────────────────────────────────
    from utils.cracha import gerar_cracha_pdf
    run("cracha_normal", lambda: gerar_cracha_pdf("JOAO SILVA", "OPERADOR", "ALPHA", "001"))
    run("cracha_nome_longo", lambda: gerar_cracha_pdf(NOME_LONGO, "COORDENADOR", "A", "999"))

    # ── décimo terceiro + rescisão ───────────────────────────────────────────
    from utils.decimo_pdf import _gerar_pdf_rescisao, _gerar_pdf_decimo
    _func_r = {"nome": "Ana", "funcao": "Operadora", "matricula": "001"}
    run("rescisao", lambda: _gerar_pdf_rescisao(_func_r, {
        "tipo_demissao": "sem_justa_causa", "admissao": date(2022, 3, 1),
        "demissao": date(2025, 6, 30), "tempo_casa": "3 anos", "salario_base": 3000.0,
        "inss_rescisao": 330.0, "irrf_rescisao": 0.0, "total_liquido": 10000.0,
        "detalhes": [{"verba": "Saldo de salário", "valor": 1000.0}],
        "aviso_previo": {"dias_total": 30, "dias_acrescimo": 0, "anos_completos": 3,
                         "tipo": "indenizado", "valor_aviso": 3000.0}}))
    run("decimo_terceiro", lambda: _gerar_pdf_decimo(_func_r, {
        "ano": 2025, "fracao": 12, "referencia": date(2025, 12, 1),
        "salario_base": 4500.0, "valor_bruto": 4500.0, "primeira_parcela": 2250.0,
        "segunda_parcela_bruta": 2250.0, "inss_13": 270.0, "irrf_13": 0.0,
        "segunda_parcela_liquida": 1980.0, "liquido_total": 4230.0}))

    # ── ocorrências: termo de advertência + boletim ──────────────────────────
    from utils.ocorrencias_pdf import gerar_termo_advertencia, gerar_boletinho_pdf
    _oc = {"tipo": "Advertência Escrita", "gravidade": "Leve",
           "data_ocorrencia": "2026-01-10", "descricao": "Atraso sem justificativa " * 20,
           "artigo_violado": "Art. 482 CLT", "medida": "Advertência", "dias_suspensao": 0,
           "ciencia_funcionario": True, "responsavel_rh": "Maria Gestora",
           "testemunha_1": "", "testemunha_2": ""}
    run("termo_advertencia", lambda: gerar_termo_advertencia(
        {"nome": "JOÃO DA SILVA", "funcao": "Operador", "matricula": "001"}, _oc))
    run("boletinho", lambda: gerar_boletinho_pdf(
        {"nome": NOME_LONGO, "funcao": "Operador", "descricao": "Ocorrência " * 40}))

    # ── ficha de EPI ─────────────────────────────────────────────────────────
    from utils.epi_pdf import gerar_ficha_epi_pdf
    _entregas = [{"epi": "Capacete", "ca": "12345", "data_entrega": "2026-01-10", "quantidade": 1}] * 15
    run("ficha_epi", lambda: gerar_ficha_epi_pdf("ÂNGELA GONÇALVES", "Técnica", "Qualidade", "002", _entregas))
    run("ficha_epi_vazia", lambda: gerar_ficha_epi_pdf("ANA", "Técnica", "TI", "001", []))

    # ── escala: individual + consolidada ─────────────────────────────────────
    from utils.escala_pdf import _gerar_pdf_individual, _gerar_pdf_consolidado_escala
    _escala_func = {f"2026-04-{d:02d}": ("Folga" if d % 6 == 0 else "Trabalho") for d in range(1, 31)}
    run("escala_individual", lambda: _gerar_pdf_individual(
        nome=NOME_LONGO, escala_func=_escala_func, ano_f=2026, mes_f=4, feriados_br=[]))
    _df_mapa = pd.DataFrame({"Funcionário": ["Ana Lima", "Bob", NOME_LONGO]})
    _escala_por_func = {
        "Ana Lima": _escala_func, "Bob": {"2026-04-02": "Trabalho"},
        NOME_LONGO: _escala_func,
    }
    run("escala_consolidada", lambda: _gerar_pdf_consolidado_escala(
        df_mapa=_df_mapa, escala_por_func=_escala_por_func, ano_f=2026, mes_f=4, feriados_br=[]))

    # ── espelho de ponto (relatorios_espelho, paisagem) ──────────────────────
    from utils.relatorios_espelho import _gerar_pdf_espelho
    run("espelho_paisagem", lambda: _gerar_pdf_espelho(
        nome=NOME_LONGO, mes=4, ano=2026, df=_df_ponto(31),
        funcao="Coordenadora", equipe="ALPHA"))

    # ── DIRF: informe de rendimentos ─────────────────────────────────────────
    from utils.dirf import gerar_pdf_informe
    run("dirf_informe", lambda: gerar_pdf_informe(
        nome=NOME_LONGO, cpf="123.456.789-09", bruto=48000.0, inss=5280.0,
        irrf=1200.0, fgts=3840.0, ano=2025, empresa="Empresa Teste LTDA",
        cnpj_empresa="00.000.000/0001-00"))

    # ── Ordem de Serviço ─────────────────────────────────────────────────────
    from utils.ordem_servico import gerar_pdf_os
    run("ordem_servico", lambda: gerar_pdf_os(
        nome_funcionario=NOME_LONGO, funcao="Operador de Colheitadeira",
        obra="Fazenda São João - Talhão 12", data_emissao="2026-04-01",
        responsavel="Eng. Segurança", numero_os="OS-2026-0042",
        observacao="Uso obrigatório de EPI. " * 15))

    # ── GFIP ─────────────────────────────────────────────────────────────────
    from utils.gfip import gerar_pdf_gfip
    _df_gfip = pd.DataFrame([
        {"nome": NOME_LONGO if i == 0 else f"Funcionário {i}", "salario_base": 3000.0 + i * 100,
         "fgts": 240.0, "inss_patronal": 600.0, "total_guia": 840.0}
        for i in range(12)
    ])
    run("gfip", lambda: gerar_pdf_gfip(_df_gfip, mes=4, ano=2026,
                                       empresa="Empresa Teste LTDA", cnpj_empresa="00.000.000/0001-00"))

    # ── Certificado / histórico NR (cursos_nr) ───────────────────────────────
    from utils.cursos_nr import _gerar_pdf_funcionario
    _df_nr = pd.DataFrame({
        "nr_codigo":        ["NR-35", "NR-33", "NR-10", "NR-12"] * 3,
        "nr_nome":          ["Trabalho em Altura", "Espaço Confinado", "Elétrica", "Máquinas"] * 3,
        "tipo_treinamento": ["Presencial"] * 12,
        "data_realizacao":  ["2025-01-01"] * 12,
        "data_vencimento":  ["2026-01-01"] * 12,
        "carga_horaria":    [8] * 12,
        "instrutor":        ["Instrutor A"] * 12,
    })
    run("cursos_nr_funcionario", lambda: _gerar_pdf_funcionario(NOME_LONGO, _df_nr))

    # ── CAT (Comunicação de Acidente de Trabalho) ────────────────────────────
    from utils.cat import _gerar_pdf_cat
    run("cat", lambda: _gerar_pdf_cat({
        "numero_cat": "CAT-2026-001", "funcionario": NOME_LONGO, "cargo": "Operador",
        "setor": "Produção", "pis_nis": "12345678901", "salario_base": 3000.0,
        "data_admissao": "2022-03-01", "data_acidente": "2026-04-10",
        "hora_acidente": "14:30", "local_acidente": "Galpão de máquinas - setor B",
        "tipo_acidente": "Típico", "tipo_cat": "Inicial",
        "descricao": "Descrição detalhada do acidente. " * 20,
        "status": "Registrada", "registrado_por": "Maria Gestora",
        "criado_em": "2026-04-10 15:00",
    }))

    # ── Advertência (advertencia._gerar_pdf) ─────────────────────────────────
    from utils.advertencia import _gerar_pdf as _gerar_pdf_adv
    run("advertencia", lambda: _gerar_pdf_adv({
        "funcionario": NOME_LONGO, "nome": NOME_LONGO, "funcao": "Operador",
        "tipo": "Advertência Escrita", "data_ocorrencia": "2026-04-10",
        "motivo": "Descumprimento de norma de segurança",
        "descricao": "Descrição da advertência. " * 20, "dias_suspensao": 0,
        "empresa": "Empresa Teste LTDA", "cidade": "São Francisco de Sales",
    }))

    print("─ extras (relatórios / lote / banco real) " + "─" * 26)

    # ── crachá em lote ───────────────────────────────────────────────────────
    from utils.cracha import gerar_cracha_lote
    _df_lote = pd.DataFrame([
        {"nome": NOME_LONGO if i == 0 else f"Funcionário Nº {i}", "funcao": "Operador",
         "equipe": "ALPHA", "matricula": f"{i:03d}", "cpf": "123.456.789-09",
         "rg": "MG1234", "data_nascimento": "1990-05-15"}
        for i in range(5)
    ])
    run("cracha_lote", lambda: gerar_cracha_lote(_df_lote, empresa="Kitagawa"))

    # ── dashboard: relatório individual ──────────────────────────────────────
    from utils.dashboard_avancado import gerar_pdf_relatorio
    run("dashboard_relatorio", lambda: gerar_pdf_relatorio(_df_ponto(22), NOME_LONGO))

    # ── ficha cadastral do funcionário ───────────────────────────────────────
    from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
    run("ficha_funcionario", lambda: _gerar_pdf_ficha_funcionario(FUNC_NORMAL, cidade="São Francisco de Sales"))

    # ── exportador genérico de tabela ────────────────────────────────────────
    from utils.export_utils import exportar_pdf_tabela
    _df_tab = pd.DataFrame({"Nome": [NOME_LONGO] + [f"Item {i}" for i in range(20)],
                            "Valor": [1234.56] * 21, "Status": ["Ativo"] * 21})
    run("export_tabela", lambda: exportar_pdf_tabela(_df_tab, titulo="Relatório Teste",
                                                     subtitulo="Auditoria de layout"))

    # ── histórico / timeline ─────────────────────────────────────────────────
    from utils.historico_atividades import _gerar_pdf_timeline
    _eventos = [{"data": "2026-04-10", "tipo": "Advertência", "titulo": "Atraso",
                 "descricao": "Descrição do evento. " * 10}] * 8
    run("historico_timeline", lambda: _gerar_pdf_timeline(NOME_LONGO, _eventos))

    # ── custo por equipe (coletor lê banco real) ─────────────────────────────
    import utils.custo_equipe as _ce
    run("custo_equipe", lambda: _ce._exportar_pdf(_ce._coletar_dados_equipe(3), meses=3))

    # ── turnover (coletores leem o banco real → shapes corretos) ─────────────
    import utils.relatorio_turnover as _tv

    def _turnover():
        ano = 2026
        df_dem = _tv._coletar_demitidos(ano)
        df_head = _tv.calcular_headcount_mensal(_tv._coletar_todos_funcionarios(), ano)
        df_mot = _tv.calcular_distribuicao_motivos(df_dem)
        kpis = _tv.calcular_kpis(df_dem, df_head)
        return _tv.exportar_pdf(df_dem, df_head, df_mot, kpis, ano)
    run("turnover", _turnover)

    # ── pdf.py: ponto (usa conn real), equipe, escala horizontal ─────────────
    import utils.pdf as _pdfmod
    _dados_ponto = {"nome": NOME_LONGO, "matricula": "001", "equipe": "ALPHA",
                    "tipo_escala": "5X2", "data_admissao": "2022-03-01"}

    def _pdf_ponto():
        from utils.db import get_connection
        with get_connection() as conn:
            return _pdfmod.gerar_pdf_ponto(_df_ponto(22), _dados_ponto, "2026-04", conn)
    run("pdf_ponto", _pdf_ponto)

    _df_eq = pd.DataFrame([{"nome": NOME_LONGO if i == 0 else f"F {i}", "normal": 176.0,
                            "extra_50": 8.0, "extra_100": 2.0, "total": 186.0} for i in range(6)])
    run("pdf_relatorio_equipe", lambda: _pdfmod.gerar_pdf_relatorio_equipe(_df_eq, "ALPHA", "2026-04"))

    _df_esc = pd.DataFrame([{"Funcionário": NOME_LONGO if i == 0 else f"F {i}",
                             **{str(d): ("F" if d % 6 == 0 else "T") for d in range(1, 31)}}
                            for i in range(6)])
    run("pdf_escala_horizontal", lambda: _pdfmod.gerar_pdf_escala_horizontal(_df_esc, 4, 2026))

    # ── geradores que leem o banco real (mês/ano) ────────────────────────────
    from utils.exportacao_pdf import gerar_pdf_consolidado
    run("consolidado_financeiro", lambda: gerar_pdf_consolidado(6, 2026))

    import utils.folha_mensal as _fm
    run("folha_resumo", lambda: _fm._gerar_pdf_resumo(6, 2026, _fm.listar_folhas(6, 2026)))

    from utils.relatorio_executivo import gerar_relatorio_executivo_pdf
    run("relatorio_executivo", lambda: gerar_relatorio_executivo_pdf(6, 2026, "Empresa Teste LTDA"))

    # ── resumo ───────────────────────────────────────────────────────────────
    print("─" * 70)
    print(f"Concluído: {_ok} OK · {len(_falhas)} falha(s)"
          + (f" → {', '.join(_falhas)}" if _falhas else ""))
    print(f"Abra a pasta: {SAIDA}\n")


if __name__ == "__main__":
    main()
