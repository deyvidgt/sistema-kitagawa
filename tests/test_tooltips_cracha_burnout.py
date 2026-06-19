# -*- coding: utf-8 -*-
"""
test_tooltips_cracha_burnout.py
================================
Testes para: tooltips, cracha, burnout_detector
"""
import sqlite3
import pytest
import tempfile
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
from datetime import date, timedelta


# ═══════════════════════════════════════════════════════════════════════════
# TOOLTIPS
# ═══════════════════════════════════════════════════════════════════════════

class TestTooltips:

    def test_tip_retorna_string(self):
        from utils.tooltips import tip
        assert isinstance(tip("cpf"), str)

    def test_tip_chave_conhecida_nao_vazia(self):
        from utils.tooltips import tip
        for chave in ["cpf", "cbo", "tipo_escala", "cid", "inss", "fgts", "aso_tipo"]:
            assert len(tip(chave)) > 0, f"Tooltip vazio para chave: {chave}"

    def test_tip_chave_desconhecida_retorna_vazio(self):
        from utils.tooltips import tip
        assert tip("chave_inexistente_xyz") == ""

    def test_tip_sufixo_concatenado(self):
        from utils.tooltips import tip
        resultado = tip("cpf", sufixo="Campo obrigatório.")
        assert "Campo obrigatório." in resultado
        assert len(resultado) > len("Campo obrigatório.")

    def test_tip_sufixo_sozinho_quando_sem_chave(self):
        from utils.tooltips import tip
        resultado = tip("chave_xyz", sufixo="Texto extra")
        assert resultado == "Texto extra"

    def test_tip_obrigatorio_adiciona_aviso(self):
        from utils.tooltips import tip_obrigatorio
        t = tip_obrigatorio("cpf")
        assert "obrigatório" in t.lower()

    def test_tip_obrigatorio_chave_desconhecida(self):
        from utils.tooltips import tip_obrigatorio
        t = tip_obrigatorio("xyz_desconhecido")
        assert "obrigatório" in t.lower()

    def test_listar_chaves_retorna_lista(self):
        from utils.tooltips import listar_chaves
        chaves = listar_chaves()
        assert isinstance(chaves, list)
        assert len(chaves) >= 20

    def test_listar_chaves_ordenadas(self):
        from utils.tooltips import listar_chaves
        chaves = listar_chaves()
        assert chaves == sorted(chaves)

    def test_todas_chaves_tem_texto_nao_vazio(self):
        from utils.tooltips import TIPS
        for chave, texto in TIPS.items():
            assert len(texto.strip()) > 10, f"Tooltip muito curto para: {chave}"

    def test_inss_tem_tabela(self):
        from utils.tooltips import tip
        t = tip("inss")
        assert "%" in t
        assert "R$" in t

    def test_tipo_escala_tem_exemplos(self):
        from utils.tooltips import tip
        t = tip("tipo_escala")
        assert "5x2" in t or "6x1" in t

    def test_cid_tem_exemplo(self):
        from utils.tooltips import tip
        t = tip("cid")
        assert "J00" in t or "CID" in t

    def test_cbo_tem_link_ou_exemplo(self):
        from utils.tooltips import tip
        t = tip("cbo")
        assert "6220" in t or "cbo.mte" in t or "eSocial" in t

    def test_tipo_ocorrencia_explica_justa_causa(self):
        from utils.tooltips import tip
        t = tip("tipo_ocorrencia")
        assert "justa" in t.lower() or "CLT" in t


# ═══════════════════════════════════════════════════════════════════════════
# CRACHÁ
# ═══════════════════════════════════════════════════════════════════════════

class TestCracha:

    def test_gerar_cracha_retorna_bytes(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf(
            nome="JOAO DA SILVA",
            cargo="Operador",
            equipe="Equipe A",
            matricula="0042",
        )
        assert isinstance(pdf, bytes)
        assert len(pdf) > 500

    def test_pdf_comeca_com_header_correto(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf("ANA LIMA", "Supervisora", "Equipe B", "0015")
        assert pdf[:4] == b"%PDF"

    def test_sem_foto_nao_crasha(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf("PEDRO", "Técnico", "—", "001", foto_bytes=None)
        assert isinstance(pdf, bytes)

    def test_com_foto_png_valida(self):
        from utils.cracha import gerar_cracha_pdf
        # PNG mínimo válido (1x1 pixel)
        _PNG_1PX = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01'
            b'\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00'
            b'\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18'
            b'\xd8N\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        pdf = gerar_cracha_pdf("MARIA", "Aux.", "B", "003", foto_bytes=_PNG_1PX)
        assert isinstance(pdf, bytes)

    def test_foto_invalida_nao_crasha(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf("LUCAS", "Op.", "A", "004", foto_bytes=b"nao e imagem")
        assert isinstance(pdf, bytes)

    def test_nome_longo_nao_crasha(self):
        from utils.cracha import gerar_cracha_pdf
        nome_longo = "FRANCISCO APARECIDO DOS SANTOS FERREIRA JUNIOR"
        pdf = gerar_cracha_pdf(nome_longo, "Operador Agrícola", "Equipe C", "0099")
        assert isinstance(pdf, bytes)

    def test_sem_qr_nao_crasha(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf("ANA", "Op.", "A", "001", incluir_qr=False)
        assert isinstance(pdf, bytes)

    def test_cor_customizada(self):
        from utils.cracha import gerar_cracha_pdf
        pdf = gerar_cracha_pdf("JOAO", "Op.", "A", "001", cor_fundo=(0, 100, 0))
        assert isinstance(pdf, bytes)

    def test_constantes_dimensoes(self):
        from utils.cracha import _W, _H
        assert _W == 54.0
        assert _H == 85.6

    def test_gerar_lote_retorna_bytes(self):
        import pandas as pd
        from utils.cracha import gerar_cracha_lote
        df = pd.DataFrame([
            {"nome": "ANA LIMA",   "funcao": "Operadora", "equipe": "A", "matricula": "001"},
            {"nome": "JOAO SOUZA", "funcao": "Técnico",   "equipe": "B", "matricula": "002"},
            {"nome": "PEDRO SILVA","funcao": "Supervisor", "equipe": "A","matricula": "003"},
        ])
        pdf = gerar_cracha_lote(df, empresa="Kitagawa")
        assert isinstance(pdf, bytes)
        assert pdf[:4] == b"%PDF"

    def test_lote_vazio_nao_crasha(self):
        import pandas as pd
        from utils.cracha import gerar_cracha_lote
        df = pd.DataFrame(columns=["nome", "funcao", "equipe", "matricula"])
        pdf = gerar_cracha_lote(df)
        assert isinstance(pdf, bytes)

    def test_lote_com_12_funcionarios(self):
        import pandas as pd
        from utils.cracha import gerar_cracha_lote
        df = pd.DataFrame([
            {"nome": f"FUNC {i:02d}", "funcao": "Operador",
             "equipe": "A", "matricula": f"{i:03d}"}
            for i in range(12)
        ])
        pdf = gerar_cracha_lote(df)
        assert isinstance(pdf, bytes)
        # PDF de 12 crachás deve ter tamanho razoável
        assert len(pdf) > 1000

    def test_constantes_dimensoes(self):
        from utils.cracha import _W, _H
        assert _W == 54.0   # largura crachá ISO 7810
        assert _H == 85.6   # altura crachá ISO 7810


# ═══════════════════════════════════════════════════════════════════════════
# BURNOUT DETECTOR
# ═══════════════════════════════════════════════════════════════════════════

class TestScoresBurnout:

    def test_score_extras_zero(self):
        from utils.burnout_detector import _score_extras
        pts, desc = _score_extras(0.0)
        assert pts == 0
        assert "normal" in desc.lower()

    def test_score_extras_critico(self):
        from utils.burnout_detector import _score_extras
        pts, desc = _score_extras(65.0)
        assert pts == 20

    def test_score_extras_medio(self):
        from utils.burnout_detector import _score_extras
        pts, desc = _score_extras(45.0)   # 40–59h → 15 pts
        assert pts == 15

    def test_score_dias_sem_folga_normal(self):
        from utils.burnout_detector import _score_dias_sem_folga
        pts, _ = _score_dias_sem_folga(5)
        assert pts == 0

    def test_score_dias_sem_folga_critico(self):
        from utils.burnout_detector import _score_dias_sem_folga
        pts, desc = _score_dias_sem_folga(20)
        assert pts == 20
        assert "ilegal" in desc.lower() or "CLT" in desc

    def test_score_atestados_zero(self):
        from utils.burnout_detector import _score_atestados
        pts, _ = _score_atestados(0, 0)
        assert pts == 0

    def test_score_atestados_critico(self):
        from utils.burnout_detector import _score_atestados
        pts, _ = _score_atestados(5, 30)
        assert pts == 20

    def test_score_ocorrencias_zero(self):
        from utils.burnout_detector import _score_ocorrencias
        pts, _ = _score_ocorrencias(0)
        assert pts == 0

    def test_score_ocorrencias_critico(self):
        from utils.burnout_detector import _score_ocorrencias
        pts, _ = _score_ocorrencias(4)
        assert pts == 20

    def test_score_faltas_zero(self):
        from utils.burnout_detector import _score_faltas
        pts, _ = _score_faltas(0)
        assert pts == 0

    def test_score_faltas_critico(self):
        from utils.burnout_detector import _score_faltas
        pts, _ = _score_faltas(6)
        assert pts == 20

    def test_score_banco_horas_positivo(self):
        from utils.burnout_detector import _score_banco_horas
        pts, _ = _score_banco_horas(20.0)
        assert pts == 0

    def test_score_banco_horas_negativo_critico(self):
        from utils.burnout_detector import _score_banco_horas
        pts, _ = _score_banco_horas(-50.0)
        assert pts == 15

    def test_score_queda_produtividade_zero(self):
        from utils.burnout_detector import _score_queda_produtividade
        pts, _ = _score_queda_produtividade(160.0, 160.0)
        assert pts == 0

    def test_score_queda_produtividade_critica(self):
        from utils.burnout_detector import _score_queda_produtividade
        pts, _ = _score_queda_produtividade(80.0, 160.0)  # queda de 50%
        assert pts == 15

    def test_score_queda_sem_historico(self):
        from utils.burnout_detector import _score_queda_produtividade
        pts, desc = _score_queda_produtividade(0.0, 0.0)
        assert pts == 0
        assert "insuficiente" in desc.lower()


class TestNivelCor:

    def test_normal_abaixo_30(self):
        from utils.burnout_detector import _nivel_e_cor
        nivel, emoji, cor = _nivel_e_cor(25)
        assert nivel == "Normal"
        assert emoji == "🟢"

    def test_atencao_entre_30_e_49(self):
        from utils.burnout_detector import _nivel_e_cor
        nivel, emoji, _ = _nivel_e_cor(40)
        assert nivel == "Atenção"
        assert emoji == "🟡"

    def test_risco_entre_50_e_69(self):
        from utils.burnout_detector import _nivel_e_cor
        nivel, emoji, _ = _nivel_e_cor(60)
        assert nivel == "Risco"
        assert emoji == "🟠"

    def test_critico_acima_70(self):
        from utils.burnout_detector import _nivel_e_cor
        nivel, emoji, _ = _nivel_e_cor(85)
        assert nivel == "Crítico"
        assert emoji == "🔴"

    def test_limites_exatos(self):
        from utils.burnout_detector import _nivel_e_cor
        assert _nivel_e_cor(30)[0] == "Atenção"
        assert _nivel_e_cor(50)[0] == "Risco"
        assert _nivel_e_cor(70)[0] == "Crítico"
        assert _nivel_e_cor(29)[0] == "Normal"


class TestRecomendacao:

    def test_critico_menciona_urgencia(self):
        from utils.burnout_detector import _recomendacao
        rec = _recomendacao(80, {})
        assert "urgente" in rec.lower() or "imediatamente" in rec.lower()

    def test_normal_menciona_ok(self):
        from utils.burnout_detector import _recomendacao
        rec = _recomendacao(10, {})
        assert "normal" in rec.lower() or "parâmetros" in rec.lower()

    def test_risco_menciona_monitoramento(self):
        from utils.burnout_detector import _recomendacao
        rec = _recomendacao(55, {})
        assert "monitoramento" in rec.lower() or "conversar" in rec.lower()


class TestCalcularScoreBurnout:

    @pytest.fixture
    def mem_db(self):
        conn = sqlite3.connect(":memory:")
        hoje = date.today()
        conn.executescript("""
            CREATE TABLE funcionarios (
                nome TEXT, status TEXT, equipe TEXT, salario_base REAL
            );
            CREATE TABLE registros_ponto (
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0
            );
            CREATE TABLE atestados (
                id INTEGER PRIMARY KEY, nome_funcionario TEXT,
                data_inicio TEXT, data_fim TEXT, dias INTEGER, cid TEXT
            );
            CREATE TABLE ocorrencias (
                id INTEGER PRIMARY KEY, nome_funcionario TEXT,
                tipo TEXT, data_ocorrencia TEXT, descricao TEXT
            );
            CREATE TABLE banco_horas (
                nome_funcionario TEXT, saldo_horas REAL
            );
            INSERT INTO funcionarios VALUES('JOAO SILVA','Ativo','A',2500.0);
            INSERT INTO banco_horas VALUES('JOAO SILVA', -45.0);
        """)
        # Insere 30 registros com muitas extras
        for i in range(30):
            d = (hoje - timedelta(days=i)).strftime("%Y-%m-%d")
            conn.execute(
                "INSERT INTO registros_ponto VALUES(?,?,?,?,?,?,?)",
                ("JOAO SILVA", d, "07:00", "19:00", 8.0, 2.0, 0.0)
            )
        # 3 atestados recentes
        for i in range(3):
            d = (hoje - timedelta(days=i*10)).strftime("%Y-%m-%d")
            conn.execute(
                "INSERT INTO atestados(nome_funcionario,data_inicio,data_fim,dias) VALUES(?,?,?,?)",
                ("JOAO SILVA", d, d, 3)
            )
        # 2 ocorrências
        for i in range(2):
            d = (hoje - timedelta(days=i*5)).strftime("%Y-%m-%d")
            conn.execute(
                "INSERT INTO ocorrencias(nome_funcionario,tipo,data_ocorrencia,descricao) VALUES(?,?,?,?)",
                ("JOAO SILVA", "Advertência", d, "Falta")
            )
        conn.commit()
        yield conn
        conn.close()

    def test_retorna_score_burnout(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        assert result is not None
        assert hasattr(result, "score_total")
        assert hasattr(result, "nivel")
        assert hasattr(result, "indicadores")
        assert hasattr(result, "recomendacao")

    def test_score_total_entre_0_e_100(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        assert result is not None
        assert 0 <= result.score_total <= 100

    def test_funcionario_com_muitas_extras_tem_score_alto(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        assert result is not None
        assert result.score_total >= 20

    def test_tem_7_indicadores(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        assert result is not None
        assert len(result.indicadores) == 7

    def test_funcionario_inexistente_retorna_none_ou_score_zero(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("NINGUEM AQUI")
        # Pode retornar None ou score zero — ambos são válidos
        if result is not None:
            assert result.score_total == 0

    def test_nivel_coerente_com_score(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        if result:
            score = result.score_total
            if score >= 70:
                assert result.nivel == "Crítico"
            elif score >= 50:
                assert result.nivel == "Risco"
            elif score >= 30:
                assert result.nivel == "Atenção"
            else:
                assert result.nivel == "Normal"

    def test_recomendacao_nao_vazia(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        result = bd.calcular_score_burnout("JOAO SILVA")
        if result:
            assert len(result.recomendacao) > 20

    def test_calcular_todos_retorna_lista(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        resultados = bd.calcular_todos()
        assert isinstance(resultados, list)

    def test_calcular_todos_ordenado_por_score_desc(self, mem_db, monkeypatch):
        from utils import burnout_detector as bd
        # Adiciona segundo funcionário
        mem_db.execute("INSERT INTO funcionarios VALUES('MARIA COSTA','Ativo','B',2000.0)")
        mem_db.commit()
        @contextmanager
        def _fake(): yield mem_db
        monkeypatch.setattr(bd, "get_connection", _fake)
        resultados = bd.calcular_todos()
        scores = [r.score_total for r in resultados]
        assert scores == sorted(scores, reverse=True)
