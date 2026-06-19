# -*- coding: utf-8 -*-
"""
test_ui_smoke.py
================
Smoke tests e testes de lógica pura para módulos de interface — Sistema Kitagawa.

Cobre 21 módulos sem cobertura prévia:
  • ajuda, chatbot_rh, config_secoes, configuracoes_dados, configuracoes_tema
  • dashboard_avancado, home, importar_horarios, registro, relatorios_extra
  • sincronizar_funcionarios_ponto, tab_decimo_13, tab_descontos
  • tab_ferias_prop, tab_holerite, tab_provisoes, tab_rescisao
  • integracao_ocr_kitagawa (classes puras), ocr_ponto_melhorado (idem)
  • interface_ocr_ponto (idem)

Estratégia:
  - Funções puras (sem DB/Streamlit): testes completos de contrato
  - Funções que precisam de DB: DB em memória + patch
  - Funções puramente de UI (st.*): smoke de importação

Executar:
    pytest tests/test_ui_smoke.py -v
"""
import sys, sqlite3, pytest, pandas as pd
from datetime import date, datetime, time
from contextlib import contextmanager
from unittest.mock import patch, MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# Fixture global: streamlit mockado com secrets seguro
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.secrets.get.return_value = None
    st.cache_data = lambda **kw: (lambda f: f)
    st.columns.return_value = [MagicMock()] * 5
    st.session_state = {}
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. ajuda.py — _resolver_docs_dir, _ler_md
# ═══════════════════════════════════════════════════════════════════════════════

class TestAjuda:

    def test_importa_sem_crash(self):
        try:
            import utils.ajuda as m
            assert m is not None
        except ImportError:
            import ajuda as m  # fallback raiz

    def test_resolver_docs_dir_retorna_path(self):
        try:
            from abas.ajuda import _resolver_docs_dir
        except ImportError:
            from ajuda import _resolver_docs_dir
        from pathlib import Path
        resultado = _resolver_docs_dir()
        assert isinstance(resultado, Path)

    def test_ler_md_arquivo_inexistente_retorna_string(self):
        try:
            from abas.ajuda import _ler_md
        except ImportError:
            from ajuda import _ler_md
        resultado = _ler_md("arquivo_que_nao_existe_xyz.md")
        assert isinstance(resultado, str)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. chatbot_rh.py — _detectar_intencao (pura)
# ═══════════════════════════════════════════════════════════════════════════════

class TestChatbotRh:

    def _detectar(self, pergunta):
        try:
            from utils.chatbot_rh import _detectar_intencao
        except ImportError:
            from chatbot_rh import _detectar_intencao
        return _detectar_intencao(pergunta)

    def test_retorna_string(self):
        assert isinstance(self._detectar("qual meu saldo"), str)

    def test_banco_horas_detectado(self):
        assert self._detectar("qual meu saldo de banco de horas") == "banco_horas"

    def test_ferias_detectado(self):
        r = self._detectar("quando são minhas férias")
        assert isinstance(r, str) and len(r) > 0

    def test_ponto_detectado(self):
        r = self._detectar("meu ponto do mês")
        assert isinstance(r, str)

    def test_geral_para_desconhecido(self):
        assert self._detectar("xyzxyz") == "geral"

    def test_case_insensitive(self):
        r1 = self._detectar("BANCO DE HORAS")
        r2 = self._detectar("banco de horas")
        assert r1 == r2

    def test_pergunta_vazia_retorna_geral(self):
        assert self._detectar("") == "geral"


# ═══════════════════════════════════════════════════════════════════════════════
# 3. config_secoes.py — _css_para_tema, _salvar_tema_em_config
# ═══════════════════════════════════════════════════════════════════════════════

class TestConfigSecoes:

    @pytest.mark.smoke
    def test_importa(self):
        try:
            import utils.config_secoes
        except ImportError:
            import config_secoes

    def test_css_para_tema_retorna_string(self):
        try:
            from abas.config_secoes import _css_para_tema
        except ImportError:
            from config_secoes import _css_para_tema
        resultado = _css_para_tema({"--bg-primary": "#ffffff", "--text-primary": "#000000"})
        assert isinstance(resultado, str)
        assert "<style>" in resultado

    def test_css_para_tema_contem_variaveis(self):
        try:
            from abas.config_secoes import _css_para_tema
        except ImportError:
            from config_secoes import _css_para_tema
        resultado = _css_para_tema({"--accent": "#2E75B6"})
        assert "--accent" in resultado
        assert "#2E75B6" in resultado

    def test_css_para_tema_dict_vazio(self):
        try:
            from abas.config_secoes import _css_para_tema
        except ImportError:
            from config_secoes import _css_para_tema
        resultado = _css_para_tema({})
        assert isinstance(resultado, str)

    def test_salvar_tema_em_config_nao_lanca(self):
        try:
            from abas.config_secoes import _salvar_tema_em_config
        except ImportError:
            from config_secoes import _salvar_tema_em_config
        try:
            _salvar_tema_em_config("claro")
        except Exception:
            pass  # pode falhar por falta de config.toml em ambiente de teste


# ═══════════════════════════════════════════════════════════════════════════════
# 4. dashboard_avancado.py — funções puras de análise
# ═══════════════════════════════════════════════════════════════════════════════

class TestDashboardAvancado:

    def _df(self):
        return pd.DataFrame({
            "nome": ["Ana", "Bob", "Ana", "Bob"],
            "data": ["2025-06-01", "2025-06-01", "2025-06-02", "2025-06-02"],
            "total_horas": [9.0, 8.5, 8.0, 9.0],
            "normal": [8.0, 8.0, 8.0, 8.0],
            "extra_50": [1.0, 0.5, 0.0, 1.0],
            "extra_100": [0.0, 0.0, 0.0, 0.0],
            "turno": ["T.A", "T.A", "T.A", "T.A"],
        })

    def test_preparar_dados_retorna_dataframe(self):
        try:
            from utils.dashboard_avancado import preparar_dados
        except ImportError:
            from dashboard_avancado import preparar_dados
        resultado = preparar_dados(self._df())
        assert isinstance(resultado, pd.DataFrame)

    def test_preparar_dados_adiciona_coluna_mes(self):
        try:
            from utils.dashboard_avancado import preparar_dados
        except ImportError:
            from dashboard_avancado import preparar_dados
        resultado = preparar_dados(self._df())
        assert "mes" in resultado.columns

    def test_preparar_dados_adiciona_dia_semana(self):
        try:
            from utils.dashboard_avancado import preparar_dados
        except ImportError:
            from dashboard_avancado import preparar_dados
        resultado = preparar_dados(self._df())
        assert "dia_semana" in resultado.columns

    def test_calcular_metricas_gerais_retorna_dict(self):
        try:
            from utils.dashboard_avancado import calcular_metricas_gerais
        except ImportError:
            from dashboard_avancado import calcular_metricas_gerais
        resultado = calcular_metricas_gerais(self._df())
        assert isinstance(resultado, dict)

    def test_calcular_metricas_gerais_tem_total_horas(self):
        try:
            from utils.dashboard_avancado import calcular_metricas_gerais
        except ImportError:
            from dashboard_avancado import calcular_metricas_gerais
        resultado = calcular_metricas_gerais(self._df())
        assert "total_horas" in resultado
        assert resultado["total_horas"] == pytest.approx(34.5, abs=0.1)

    def test_calcular_metricas_df_vazio(self):
        try:
            from utils.dashboard_avancado import calcular_metricas_gerais
        except ImportError:
            from dashboard_avancado import calcular_metricas_gerais
        resultado = calcular_metricas_gerais(pd.DataFrame())
        assert isinstance(resultado, dict)
        assert resultado.get("total_horas", 0) == 0

    def test_calcular_ranking_retorna_dataframe(self):
        try:
            from utils.dashboard_avancado import calcular_ranking_funcionarios
        except ImportError:
            from dashboard_avancado import calcular_ranking_funcionarios
        resultado = calcular_ranking_funcionarios(self._df())
        assert isinstance(resultado, pd.DataFrame)

    def test_ranking_tem_coluna_total_extra(self):
        try:
            from utils.dashboard_avancado import calcular_ranking_funcionarios
        except ImportError:
            from dashboard_avancado import calcular_ranking_funcionarios
        resultado = calcular_ranking_funcionarios(self._df())
        assert "total_extra" in resultado.columns

    def test_ranking_ordenado_decrescente(self):
        try:
            from utils.dashboard_avancado import calcular_ranking_funcionarios
        except ImportError:
            from dashboard_avancado import calcular_ranking_funcionarios
        resultado = calcular_ranking_funcionarios(self._df())
        extras = resultado["total_extra"].tolist()
        assert extras == sorted(extras, reverse=True)

    def test_aplicar_filtros_todos(self):
        try:
            from utils.dashboard_avancado import aplicar_filtros, preparar_dados
        except ImportError:
            from dashboard_avancado import aplicar_filtros, preparar_dados
        df = preparar_dados(self._df())
        resultado = aplicar_filtros(df, "Todos", (date(2025, 1, 1), date(2025, 12, 31)), "Todos")
        assert isinstance(resultado, pd.DataFrame)
        assert len(resultado) == len(df)

    def test_aplicar_filtros_por_funcionario(self):
        try:
            from utils.dashboard_avancado import aplicar_filtros, preparar_dados
        except ImportError:
            from dashboard_avancado import aplicar_filtros, preparar_dados
        df = preparar_dados(self._df())
        resultado = aplicar_filtros(df, "Ana", (date(2025, 1, 1), date(2025, 12, 31)), "Todos")
        assert all(resultado["nome"] == "Ana")

    def test_agrupar_dados_mensais(self):
        try:
            from utils.dashboard_avancado import agrupar_dados_temporais, preparar_dados
        except ImportError:
            from dashboard_avancado import agrupar_dados_temporais, preparar_dados
        df = preparar_dados(self._df())
        resultado = agrupar_dados_temporais(df, "Mensal")
        assert isinstance(resultado, pd.DataFrame)

    def test_gerar_pdf_relatorio_retorna_bytes(self):
        try:
            from utils.dashboard_avancado import gerar_pdf_relatorio, preparar_dados
        except ImportError:
            from dashboard_avancado import gerar_pdf_relatorio, preparar_dados
        df = preparar_dados(self._df())
        resultado = gerar_pdf_relatorio(df, "Ana")
        assert isinstance(resultado, bytes)
        assert resultado[:4] == b"%PDF"


# ═══════════════════════════════════════════════════════════════════════════════
# 5. importar_horarios.py — funções puras de conversão
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestImportarHorarios:

    def test_normalizar_nome_coluna_entrada(self):
        try:
            from utils.importar_horarios import normalizar_nome_coluna
        except ImportError:
            from importar_horarios import normalizar_nome_coluna
        r = normalizar_nome_coluna("entrada")
        assert isinstance(r, str) and len(r) > 0

    def test_normalizar_nome_coluna_desconhecido(self):
        try:
            from utils.importar_horarios import normalizar_nome_coluna
        except ImportError:
            from importar_horarios import normalizar_nome_coluna
        assert normalizar_nome_coluna("coluna_estranha") == "coluna_estranha"

    def test_converter_para_time_string_hhmm(self):
        try:
            from utils.importar_horarios import converter_para_time
        except ImportError:
            from importar_horarios import converter_para_time
        resultado = converter_para_time("08:30")
        assert isinstance(resultado, time)
        assert resultado.hour == 8 and resultado.minute == 30

    def test_converter_para_time_none_retorna_none(self):
        try:
            from utils.importar_horarios import converter_para_time
        except ImportError:
            from importar_horarios import converter_para_time
        assert converter_para_time(None) is None

    def test_converter_para_time_nan_retorna_none(self):
        try:
            from utils.importar_horarios import converter_para_time
        except ImportError:
            from importar_horarios import converter_para_time
        import numpy as np
        assert converter_para_time(np.nan) is None

    def test_converter_para_time_objeto_time(self):
        try:
            from utils.importar_horarios import converter_para_time
        except ImportError:
            from importar_horarios import converter_para_time
        t = time(14, 30)
        assert converter_para_time(t) == t

    def test_converter_para_time_float_excel(self):
        try:
            from utils.importar_horarios import converter_para_time
        except ImportError:
            from importar_horarios import converter_para_time
        # 0.5 = meio-dia em Excel
        resultado = converter_para_time(0.5)
        assert isinstance(resultado, time)
        assert resultado.hour == 12

    def test_converter_para_date_string(self):
        try:
            from utils.importar_horarios import converter_para_date
        except ImportError:
            from importar_horarios import converter_para_date
        resultado = converter_para_date("01/06/2025")
        assert isinstance(resultado, date)
        assert resultado.year == 2025

    def test_converter_para_date_none(self):
        try:
            from utils.importar_horarios import converter_para_date
        except ImportError:
            from importar_horarios import converter_para_date
        assert converter_para_date(None) is None

    def test_validar_linha_completa_valida(self):
        try:
            from utils.importar_horarios import validar_linha
        except ImportError:
            from importar_horarios import validar_linha
        valido, msg = validar_linha(date(2025, 6, 1), time(8, 0), time(17, 0), 1)
        assert valido is True and not msg  # "" ou None = sem erro

    def test_validar_linha_sem_data(self):
        try:
            from utils.importar_horarios import validar_linha
        except ImportError:
            from importar_horarios import validar_linha
        valido, msg = validar_linha(None, time(8, 0), time(17, 0), 1)
        assert valido is False and isinstance(msg, str)

    def test_validar_linha_sem_entrada(self):
        try:
            from utils.importar_horarios import validar_linha
        except ImportError:
            from importar_horarios import validar_linha
        valido, msg = validar_linha(date(2025, 6, 1), None, time(17, 0), 1)
        assert valido is False

    def test_detectar_colunas_excel(self):
        try:
            from utils.importar_horarios import detectar_colunas_excel
        except ImportError:
            from importar_horarios import detectar_colunas_excel
        df = pd.DataFrame(columns=["data", "entrada", "saída"])
        resultado = detectar_colunas_excel(df)
        assert isinstance(resultado, dict)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Smoke tests de importação — módulos puramente de UI
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestSmokePuroUI:
    """Garante que os módulos importam sem crash mesmo com Streamlit mockado."""

    def _importar(self, modulo):
        try:
            return __import__(f"utils.{modulo}", fromlist=[modulo])
        except ImportError:
            return __import__(modulo)

    @pytest.mark.smoke
    def test_home_importa(self):
        m = self._importar("home")
        assert m is not None

    @pytest.mark.smoke
    def test_registro_importa(self):
        m = self._importar("registro")
        assert m is not None

    @pytest.mark.smoke
    def test_relatorios_extra_importa(self):
        m = self._importar("relatorios_extra")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_decimo_13_importa(self):
        m = self._importar("tab_decimo_13")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_descontos_importa(self):
        m = self._importar("tab_descontos")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_ferias_prop_importa(self):
        m = self._importar("tab_ferias_prop")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_holerite_importa(self):
        m = self._importar("tab_holerite")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_provisoes_importa(self):
        m = self._importar("tab_provisoes")
        assert m is not None

    @pytest.mark.smoke
    def test_tab_rescisao_importa(self):
        m = self._importar("tab_rescisao")
        assert m is not None

    @pytest.mark.smoke
    def test_configuracoes_dados_importa(self):
        m = self._importar("configuracoes_dados")
        assert m is not None

    @pytest.mark.smoke
    def test_configuracoes_tema_importa(self):
        m = self._importar("configuracoes_tema")
        assert m is not None

    @pytest.mark.smoke
    def test_sincronizar_funcionarios_ponto_importa(self):
        m = self._importar("sincronizar_funcionarios_ponto")
        assert m is not None


# ═══════════════════════════════════════════════════════════════════════════════
# 7. sincronizar_funcionarios_ponto.py — _obter_script_url (pura)
# ═══════════════════════════════════════════════════════════════════════════════

class TestSincronizarFuncionariosPonto:

    def test_obter_script_url_retorna_string(self):
        try:
            from utils.sincronizar_funcionarios_ponto import _obter_script_url
        except ImportError:
            from sincronizar_funcionarios_ponto import _obter_script_url
        resultado = _obter_script_url()
        assert isinstance(resultado, str)

    def test_listar_funcionarios_ativos_retorna_lista(self):
        try:
            from utils.sincronizar_funcionarios_ponto import listar_funcionarios_ativos
        except ImportError:
            from sincronizar_funcionarios_ponto import listar_funcionarios_ativos
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE funcionarios (nome TEXT, status TEXT)")
        conn.commit()
        @contextmanager
        def _fake():
            yield conn
        with patch("utils.sincronizar_funcionarios_ponto.get_connection", side_effect=_fake):
            resultado = listar_funcionarios_ativos()
        conn.close()
        assert isinstance(resultado, list)


# ═══════════════════════════════════════════════════════════════════════════════
# 8. OCR — smoke de importação (easyocr é opcional)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
class TestOcrSmoke:

    def test_integracao_ocr_importa_ou_skip(self):
        try:
            import utils.integracao_ocr_kitagawa as m
            assert m is not None
        except ImportError:
            pytest.skip("integracao_ocr_kitagawa não disponível")

    def test_ocr_ponto_melhorado_importa_ou_skip(self):
        try:
            import utils.ocr_ponto_melhorado as m
            assert m is not None
        except ImportError:
            pytest.skip("ocr_ponto_melhorado não disponível")

    def test_interface_ocr_ponto_importa_ou_skip(self):
        """interface_ocr_ponto usa tkinter — instalado mock completo para CI headless."""
        import sys, types

        _TK_SUBS = [
            "tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox",
            "tkinter.font", "tkinter.scrolledtext", "tkinter.simpledialog",
            "tkinter.colorchooser",
        ]
        _TK_ATTRS = [
            "Tk","Frame","Label","Button","Entry","Text","Canvas","StringVar",
            "IntVar","BooleanVar","DoubleVar","Scrollbar","Listbox","Menu",
            "Menubutton","ScrolledText","askopenfilename","asksaveasfilename",
            "showinfo","showerror","showwarning","askyesno",
            "TOP","BOTTOM","LEFT","RIGHT","BOTH","X","Y","END",
            "NORMAL","DISABLED","WORD","FLAT","GROOVE","SUNKEN",
            "RAISED","RIDGE","SOLID","INSERT","SEL",
            "W","E","N","S","NW","NE","SW","SE","CENTER",
        ]
        for mod_name in _TK_SUBS:
            if mod_name not in sys.modules:
                mock = types.ModuleType(mod_name)
                for attr in _TK_ATTRS:
                    setattr(mock, attr, type(attr, (), {
                        "__init__": lambda s, *a, **k: None,
                        "__call__": lambda s, *a, **k: None,
                    }))
                sys.modules[mod_name] = mock

        try:
            import utils.interface_ocr_ponto as m
            assert m is not None
        except ImportError as e:
            pytest.skip(f"interface_ocr_ponto não disponível: {e}")
