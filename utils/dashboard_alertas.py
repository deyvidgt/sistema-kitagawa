# -*- coding: utf-8 -*-
"""
utils/dashboard_alertas.py
Sistema de alertas inteligentes para gestão de RH
"""

import streamlit as st
import pandas as pd
from utils.download_utils import download_button as _dl_button
from datetime import date, timedelta
from typing import List, Dict
import logging
from utils.db import get_connection
from utils.formatadores import formatar_data, formatar_status
try:
    from utils.backup import status_backup as status_backup  # noqa: F401 — exposto para patch nos testes
except Exception:
    status_backup = None  # type: ignore

logger = logging.getLogger(__name__)


class AlertaRH:
    """Classe para representar um alerta do sistema"""
    
    def __init__(self, tipo: str, severidade: str, funcionario: str, 
                 mensagem: str, data_referencia: date = None, acao_sugerida: str = None):
        self.tipo = tipo
        self.severidade = severidade  # 'CRÍTICA', 'ALTA', 'MÉDIA', 'BAIXA'
        self.funcionario = funcionario
        self.mensagem = mensagem
        self.data_referencia = data_referencia or date.today()
        self.acao_sugerida = acao_sugerida
    
    def to_dict(self) -> dict:
        return {
            'Tipo': self.tipo,
            'Severidade': self.severidade,
            'Funcionário': self.funcionario,
            'Mensagem': self.mensagem,
            'Data': formatar_data(self.data_referencia),
            'Ação': self.acao_sugerida or '-'
        }


class GeradorAlertasRH:
    """Gera alertas inteligentes sobre situações que requerem atenção"""
    
    def __init__(self):
        self.alertas: List[AlertaRH] = []
        self.hoje = date.today()
    
    def verificar_ferias_pendentes(self) -> int:
        """Verifica funcionários com direito a férias não agendadas"""
        try:
            with get_connection() as conn:
                # Buscar funcionários ativos
                df_funcs = pd.read_sql("""
                    SELECT nome, data_admissao 
                    FROM funcionarios 
                    WHERE status IS NULL OR UPPER(TRIM(status)) = 'ATIVO'
                """, conn)
                
                # Buscar férias registradas — coluna pode ser 'nome_funcionario' ou 'nome'
                try:
                    from utils.db_helpers import obter_nome_coluna_funcionario
                    _col_fer = obter_nome_coluna_funcionario("ferias")
                    df_ferias = pd.read_sql(
                        f"SELECT DISTINCT {_col_fer} AS nome_funcionario FROM ferias",
                        conn,
                    )
                    funcionarios_com_ferias = set(df_ferias['nome_funcionario'].tolist())
                except Exception:
                    funcionarios_com_ferias = set()
                
                for _, func in df_funcs.iterrows():
                    try:
                        # ✅ FIX: pd.to_datetime(None/NaT).date() → AttributeError
                        # Funcionários sem data_admissao preenchida são ignorados silenciosamente.
                        _raw_adm = func.get('data_admissao')
                        if not _raw_adm or str(_raw_adm).strip() in ('', 'None', 'nan', 'NaT'):
                            continue
                        _ts_adm = pd.to_datetime(_raw_adm, errors='coerce')
                        if pd.isna(_ts_adm):
                            continue
                        admissao = _ts_adm.date()

                        # Calcular meses de casa
                        diff_anos = self.hoje.year - admissao.year
                        diff_meses = self.hoje.month - admissao.month
                        total_meses = diff_anos * 12 + diff_meses
                        
                        # Direito a férias após 11 meses
                        if total_meses >= 11:
                            if func['nome'] not in funcionarios_com_ferias:
                                # Férias vencidas (mais de 23 meses sem tirar)
                                if total_meses >= 23:
                                    self.alertas.append(AlertaRH(
                                        tipo='FÉRIAS_VENCIDA',
                                        severidade='CRÍTICA',
                                        funcionario=func['nome'],
                                        mensagem=f'Férias VENCIDAS há {total_meses - 12} meses! RISCO DE DOBRA.',
                                        data_referencia=admissao,
                                        acao_sugerida='Agendar férias URGENTE'
                                    ))
                                # Férias a vencer (11-23 meses)
                                elif total_meses >= 11:
                                    if total_meses < 12:
                                        _msg_fer = f'Período aquisitivo completa em {12 - total_meses} mês(es). Planejar agendamento.'
                                    else:
                                        _msg_fer = f'Direito a férias há {total_meses - 12} meses sem agendamento.'
                                    self.alertas.append(AlertaRH(
                                        tipo='FÉRIAS_PENDENTE',
                                        severidade='ALTA' if total_meses >= 18 else 'MÉDIA',
                                        funcionario=func['nome'],
                                        mensagem=_msg_fer,
                                        data_referencia=admissao,
                                        acao_sugerida='Agendar férias no próximo mês'
                                    ))
                    except Exception as e:
                        logger.error("Erro ao verificar férias de %s: %s", func['nome'], e)
                        continue
            
            return len([a for a in self.alertas if a.tipo.startswith('FÉRIAS')])
        
        except Exception as e:
            logger.error("Erro ao verificar férias pendentes: %s", e)
            return 0
    
    def verificar_experiencias_vencendo(self) -> int:
        """Verifica contratos de experiência próximos do vencimento.
        
        Usa data_fim_experiencia se preenchida; caso contrário, estima
        pelos 45/90 dias a partir da admissão (comportamento legado).
        """
        try:
            with get_connection() as conn:
                # Verifica se a coluna nova existe
                cols = [r[1] for r in conn.execute("PRAGMA table_info(funcionarios)").fetchall()]
                tem_coluna_exp = "data_fim_experiencia" in cols

                if tem_coluna_exp:
                    df_funcs = pd.read_sql("""
                        SELECT nome, data_admissao, data_fim_experiencia, tipo_contrato
                        FROM funcionarios
                        WHERE (status IS NULL OR UPPER(TRIM(status)) = 'ATIVO')
                          AND data_fim_experiencia IS NOT NULL
                          AND data_fim_experiencia != ''
                    """, conn)
                else:
                    # Modo legado: estima pelos dias de admissão
                    df_funcs = pd.read_sql("""
                        SELECT nome, data_admissao, NULL AS data_fim_experiencia,
                               'Experiência' AS tipo_contrato
                        FROM funcionarios
                        WHERE status IS NULL OR UPPER(TRIM(status)) = 'ATIVO'
                    """, conn)

            for _, func in df_funcs.iterrows():
                try:
                    if tem_coluna_exp and pd.notna(func.get("data_fim_experiencia")):
                        fim_exp = pd.to_datetime(func["data_fim_experiencia"]).date()
                        dias_restantes = (fim_exp - self.hoje).days

                        if 0 <= dias_restantes <= 15:
                            severidade = "ALTA" if dias_restantes <= 7 else "MÉDIA"
                            tipo_ct = func.get("tipo_contrato", "Experiência")
                            self.alertas.append(AlertaRH(
                                tipo="EXPERIÊNCIA_VENCENDO",
                                severidade=severidade,
                                funcionario=func["nome"],
                                mensagem=(
                                    f"Contrato ({tipo_ct}) vence em "
                                    f"{'HOJE' if dias_restantes == 0 else f'{dias_restantes} dia(s)'}. "
                                    "Decisão necessária."
                                ),
                                data_referencia=fim_exp,
                                acao_sugerida="Efetivação, renovação ou desligamento",
                            ))
                        elif dias_restantes < 0:
                            self.alertas.append(AlertaRH(
                                tipo="EXPERIÊNCIA_VENCIDA",
                                severidade="CRÍTICA",
                                funcionario=func["nome"],
                                mensagem=(
                                    f"Contrato de experiência venceu há {abs(dias_restantes)} dia(s)! "
                                    "Funcionário em situação irregular."
                                ),
                                data_referencia=fim_exp,
                                acao_sugerida="Efetivar ou desligar imediatamente",
                            ))
                    else:
                        # Modo legado: 45 e 90 dias por admissão
                        # ✅ FIX: mesmo guarda de NaT do verificar_ferias_pendentes
                        _raw_adm2 = func.get("data_admissao")
                        if not _raw_adm2 or str(_raw_adm2).strip() in ('', 'None', 'nan', 'NaT'):
                            continue
                        _ts_adm2 = pd.to_datetime(_raw_adm2, errors='coerce')
                        if pd.isna(_ts_adm2):
                            continue
                        admissao = _ts_adm2.date()
                        dias_casa = (self.hoje - admissao).days
                        if 38 <= dias_casa <= 45:
                            self.alertas.append(AlertaRH(
                                tipo="EXPERIÊNCIA_45",
                                severidade="MÉDIA",
                                funcionario=func["nome"],
                                mensagem=f"Fim do 1º período em {45 - dias_casa} dias.",
                                data_referencia=admissao + timedelta(days=45),
                                acao_sugerida="Avaliar desempenho e renovar",
                            ))
                        elif 83 <= dias_casa <= 90:
                            self.alertas.append(AlertaRH(
                                tipo="EXPERIÊNCIA_90",
                                severidade="ALTA",
                                funcionario=func["nome"],
                                mensagem=f"Fim da experiência em {90 - dias_casa} dias. Decisão necessária.",
                                data_referencia=admissao + timedelta(days=90),
                                acao_sugerida="Efetivação ou desligamento",
                            ))
                except Exception as e:
                    logger.error("Erro ao verificar experiência de %s: %s", func['nome'], e)
                    continue

            return len([a for a in self.alertas if "EXPERIÊNCIA" in a.tipo])

        except Exception as e:
            logger.error("Erro ao verificar experiências: %s", e)
            return 0
    
    def verificar_aniversariantes(self) -> int:
        """Identifica aniversariantes do mês"""
        try:
            with get_connection() as conn:
                # Verificar se coluna data_nascimento existe
                cursor = conn.cursor()
                cursor.execute("PRAGMA table_info(funcionarios)")
                colunas = [col[1] for col in cursor.fetchall()]
                
                if 'data_nascimento' not in colunas:
                    return 0
                
                df_funcs = pd.read_sql("""
                    SELECT nome, data_nascimento 
                    FROM funcionarios 
                    WHERE status IS NULL OR UPPER(TRIM(status)) = 'ATIVO'
                """, conn)
                
                mes_atual = self.hoje.month
                
                for _, func in df_funcs.iterrows():
                    try:
                        if pd.notna(func['data_nascimento']):
                            nascimento = pd.to_datetime(func['data_nascimento']).date()
                            
                            if nascimento.month == mes_atual:
                                # Aniversário já passou este mês?
                                aniv_este_ano = nascimento.replace(year=self.hoje.year)
                                
                                if aniv_este_ano >= self.hoje:
                                    dias_faltam = (aniv_este_ano - self.hoje).days
                                    
                                    self.alertas.append(AlertaRH(
                                        tipo='ANIVERSÁRIO',
                                        severidade='BAIXA',
                                        funcionario=func['nome'],
                                        mensagem=f'Aniversário em {dias_faltam} dias ({aniv_este_ano.day}/{mes_atual}).',
                                        data_referencia=aniv_este_ano,
                                        acao_sugerida='Parabenizar'
                                    ))
                    except Exception as e:
                        logger.error("Erro ao verificar aniversário de %s: %s", func['nome'], e)
                        continue
            
            return len([a for a in self.alertas if a.tipo == 'ANIVERSÁRIO'])
        
        except Exception as e:
            logger.error("Erro ao verificar aniversariantes: %s", e)
            return 0
    
    def verificar_horas_extras_excessivas(self, limite_mensal: float = 44.0) -> int:
        """Verifica funcionários com horas extras excessivas no mês"""
        try:
            mes_atual = self.hoje.strftime('%Y-%m')

            with get_connection() as conn:
                # ✅ FIX: f-string com variáveis diretamente na query SQL é SQL injection.
                # Substituído por parâmetros parametrizados (?) — padrão seguro do sistema.
                df_he = pd.read_sql("""
                    SELECT
                        nome,
                        SUM(COALESCE(extra_50, 0) + COALESCE(extra_100, 0)) as total_he
                    FROM registros
                    WHERE strftime('%Y-%m', data) = ?
                    GROUP BY nome
                    HAVING total_he > ?
                    ORDER BY total_he DESC
                """, conn, params=[mes_atual, limite_mensal])
                
                for _, func in df_he.iterrows():
                    self.alertas.append(AlertaRH(
                        tipo='HORAS_EXTRAS_EXCESSO',
                        severidade='MÉDIA',
                        funcionario=func['nome'],
                        mensagem=f'Total de {func["total_he"]:.1f}h extras no mês (limite: {limite_mensal}h).',
                        acao_sugerida='Revisar escala e distribuir carga'
                    ))
            
            return len([a for a in self.alertas if a.tipo == 'HORAS_EXTRAS_EXCESSO'])
        
        except Exception as e:
            logger.error("Erro ao verificar horas extras: %s", e)
            return 0
    
    def verificar_atestados_frequentes(self, limite_mes: int = 3) -> int:
        """Verifica funcionários com muitos atestados no mês"""
        try:
            mes_atual = self.hoje.strftime('%Y-%m')

            with get_connection() as conn:
                # ✅ FIX: f-string com variáveis na query SQL — SQL injection.
                # Substituído por parâmetros parametrizados.
                df_atestados = pd.read_sql("""
                    SELECT
                        nome,
                        COUNT(*) as qtd_atestados
                    FROM escala
                    WHERE strftime('%Y-%m', data) = ?
                    AND UPPER(status) LIKE '%ATESTADO%'
                    GROUP BY nome
                    HAVING qtd_atestados >= ?
                    ORDER BY qtd_atestados DESC
                """, conn, params=[mes_atual, limite_mes])
                
                for _, func in df_atestados.iterrows():
                    self.alertas.append(AlertaRH(
                        tipo='ATESTADOS_FREQUENTES',
                        severidade='MÉDIA',
                        funcionario=func['nome'],
                        mensagem=f'{func["qtd_atestados"]} atestados neste mês.',
                        acao_sugerida='Acompanhar saúde do funcionário'
                    ))
            
            return len([a for a in self.alertas if a.tipo == 'ATESTADOS_FREQUENTES'])
        
        except Exception as e:
            logger.error("Erro ao verificar atestados: %s", e)
            return 0
    
    def verificar_escalas_sem_preencher(self) -> int:
        """Verifica se há escalas do mês atual sem preenchimento"""
        try:
            mes_atual = self.hoje.strftime('%Y-%m')
            
            with get_connection() as conn:
                # Contar dias do mês atual que deveriam ter escala
                df_funcs = pd.read_sql("""
                    SELECT COUNT(*) as total 
                    FROM funcionarios 
                    WHERE status IS NULL OR UPPER(TRIM(status)) = 'ATIVO'
                """, conn)
                
                total_funcs = df_funcs['total'].iloc[0] if not df_funcs.empty else 0
                from calendar import monthrange as _mr
                dias_mes_atual = _mr(self.hoje.year, self.hoje.month)[1]  # ✅ FIX: month+1 overflow em dezembro
                
                # ✅ FIX: f-string com variável na query SQL — SQL injection.
                df_escalas = pd.read_sql("""
                    SELECT COUNT(*) as total
                    FROM escala
                    WHERE strftime('%Y-%m', data) = ?
                """, conn, params=[mes_atual])
                
                total_escalas = df_escalas['total'].iloc[0] if not df_escalas.empty else 0
                esperado = total_funcs * self.hoje.day  # Até hoje
                
                # Se tiver menos de 80% do esperado, alerta
                if esperado > 0 and total_escalas < (esperado * 0.8):
                    self.alertas.append(AlertaRH(
                        tipo='ESCALA_INCOMPLETA',
                        severidade='ALTA',
                        funcionario='Sistema',
                        mensagem=f'Apenas {total_escalas} de {esperado} escalas preenchidas ({(total_escalas/esperado*100):.0f}%).',
                        acao_sugerida='Preencher escalas do mês'
                    ))
            
            return len([a for a in self.alertas if a.tipo == 'ESCALA_INCOMPLETA'])
        
        except Exception as e:
            logger.error("Erro ao verificar escalas: %s", e)
            return 0
    
    def verificar_backup(self, limite_horas: float = 48.0) -> int:
        """
        Verifica o status do backup automático e gera alerta quando:
        - Nenhum backup existe (CRÍTICA)
        - Último backup está há mais de ``limite_horas`` horas (CRÍTICA)
        - Último backup está entre 24 h e ``limite_horas`` horas (ALTA)

        Returns:
            Número de alertas adicionados.
        """
        try:
            # Usa o import do módulo para que patch() funcione nos testes
            from utils import dashboard_alertas as _self_mod
            _sb = getattr(_self_mod, "status_backup", None)
            if _sb is None:
                from utils.backup import status_backup as _sb
            st_bkp = _sb(limite_horas=limite_horas)

            if st_bkp["nivel"] == "OK":
                return 0

            if st_bkp["nivel"] == "CRITICO":
                severidade = "CRÍTICA"
                if st_bkp["horas"] == float("inf"):
                    acao = (
                        "Vá em ⚙️ Configurações → Backup → "
                        "\"💾 Criar Backup Agora\" imediatamente."
                    )
                else:
                    acao = (
                        f"Último backup: {st_bkp['data_str']}. "
                        "Crie um backup manual e verifique o agendamento automático."
                    )
            else:  # AVISO
                severidade = "ALTA"
                acao = (
                    f"Último backup: {st_bkp['data_str']}. "
                    "Considere criar um backup manual agora."
                )

            self.alertas.append(AlertaRH(
                tipo="BACKUP",
                severidade=severidade,
                funcionario="Sistema",
                mensagem=st_bkp["motivo"],
                data_referencia=self.hoje,
                acao_sugerida=acao,
            ))
            return 1

        except Exception as e:
            logger.warning("verificar_backup: %s", e)
            return 0

    def verificar_ferias_atrasadas_330(self) -> int:
        """Alerta funcionários que não tiram férias há mais de 330 dias (risco de dobra)."""
        try:
            try:
                from utils.db_helpers import obter_nome_coluna_funcionario as _col_fn
                _col_fer = _col_fn("ferias")
            except Exception:
                _col_fer = "nome_funcionario"
            with get_connection() as conn:
                df = pd.read_sql(f"""
                    SELECT f.nome, MAX(fer.data_fim) AS ultima_ferias
                    FROM funcionarios f
                    LEFT JOIN ferias fer ON fer.{_col_fer} = f.nome
                    WHERE (f.status IS NULL OR UPPER(TRIM(f.status)) = 'ATIVO')
                    GROUP BY f.nome
                    HAVING ultima_ferias IS NOT NULL
                """, conn)
            count = 0
            for _, row in df.iterrows():
                try:
                    ultima = pd.to_datetime(row["ultima_ferias"]).date()
                    dias_sem = (self.hoje - ultima).days
                    if dias_sem > 330:
                        self.alertas.append(AlertaRH(
                            tipo="FÉRIAS_330_DIAS",
                            severidade="CRÍTICA" if dias_sem > 365 else "ALTA",
                            funcionario=row["nome"],
                            mensagem=(
                                f"Sem férias há {dias_sem} dias "
                                f"(última: {ultima.strftime('%d/%m/%Y')}). Risco de vencimento/dobra."
                            ),
                            data_referencia=ultima,
                            acao_sugerida="Agendar férias com urgência",
                        ))
                        count += 1
                except Exception:
                    continue
            return count
        except Exception as e:
            logger.error("verificar_ferias_atrasadas_330: %s", e)
            return 0

    def gerar_todos_alertas(self) -> List[AlertaRH]:
        """Executa todas as verificações e retorna lista de alertas"""
        self.alertas = []

        logger.info("Gerando alertas do sistema...")

        self.verificar_ferias_pendentes()
        self.verificar_ferias_atrasadas_330()
        self.verificar_experiencias_vencendo()
        self.verificar_aniversariantes()
        self.verificar_horas_extras_excessivas()
        self.verificar_atestados_frequentes()
        self.verificar_escalas_sem_preencher()
        self.verificar_backup()          # ← alerta de backup desatualizado/ausente

        # ── Previsão de faltas via ML (RandomForest local) ────────────────
        # Roda silenciosamente: treina com os últimos 6 meses e dispara alerta
        # para qualquer funcionário com prob de falta ≥ 70% nos próximos 7 dias.
        try:
            from utils.previsao_ml import alertas_ml
            self.alertas.extend(alertas_ml(limiar=0.70))
        except Exception as _e_ml:
            logger.debug("gerar_todos_alertas: alertas_ml: %s", _e_ml)

        # ── CNH vencendo ─────────────────────────────────────────────────────
        try:
            from utils.cnh import alertas_cnh_vencimento
            for a in alertas_cnh_vencimento():
                self.alertas.append(AlertaRH(
                    tipo       = "CNH_VENCIMENTO",
                    severidade = "CRÍTICA" if a["nivel"] == "critico" else "ALTA",
                    funcionario= a["funcionario"],
                    mensagem   = a["mensagem"],
                    acao_sugerida = "Renovar CNH — motorista impedido de dirigir legalmente",
                ))
        except Exception as _e_cnh:
            logger.debug("gerar_todos_alertas: alertas_cnh: %s", _e_cnh)

        # ── FGTS vencendo / não pago ──────────────────────────────────────────
        try:
            from utils.guia_fgts import alertas_fgts
            for a in alertas_fgts():
                self.alertas.append(AlertaRH(
                    tipo       = "FGTS_VENCIMENTO",
                    severidade = "CRÍTICA" if a["nivel"] == "critico" else "ALTA",
                    funcionario= "Empresa",
                    mensagem   = a["mensagem"],
                    acao_sugerida = "Pagar guia GFD — multa de 0,07% ao dia + correção TR",
                ))
        except Exception as _e_fgts:
            logger.debug("gerar_todos_alertas: alertas_fgts: %s", _e_fgts)

        # ── Cursos NR vencendo ───────────────────────────────────────────────
        try:
            from utils.cursos_nr import alertas_cursos_nr
            for a in alertas_cursos_nr():
                self.alertas.append(AlertaRH(
                    tipo       = "NR_VENCIMENTO",
                    severidade = "CRÍTICA" if a["nivel"] == "critico" else "ALTA",
                    funcionario= a["funcionario"],
                    mensagem   = a["mensagem"],
                    acao_sugerida = f"Renovar {a['nr_codigo']} antes do vencimento — risco legal para o empregador",
                ))
        except Exception as _e_nr:
            logger.debug("gerar_todos_alertas: alertas_cursos_nr: %s", _e_nr)

        # ── Funcionários sem Ordem de Serviço ─────────────────────────────────
        try:
            from utils.ordem_servico import alertas_os
            for a in alertas_os():
                self.alertas.append(AlertaRH(
                    tipo       = "OS_PENDENTE",
                    severidade = "ALTA",
                    funcionario= a["funcionario"],
                    mensagem   = a["mensagem"],
                    acao_sugerida = "Emitir OS e coletar assinatura — obrigatório NR-01",
                ))
        except Exception as _e_os:
            logger.debug("gerar_todos_alertas: alertas_os: %s", _e_os)

        # ── Vistoria de transporte vencendo ───────────────────────────────────
        try:
            from utils.transporte_nr31 import alertas_vistoria_vencendo
            for _av in alertas_vistoria_vencendo():
                self.alertas.append(AlertaRH(
                    tipo          = "TRANSPORTE_VISTORIA",
                    severidade    = "CRÍTICA" if _av["nivel"] == "critico" else "ALTA",
                    funcionario   = _av["placa"],
                    mensagem      = _av["mensagem"],
                    acao_sugerida = "Realizar vistoria NR-31.28.7 — veículo não pode transportar trabalhadores",
                ))
        except Exception as _e_transp:
            logger.debug("gerar_todos_alertas: alertas_transporte: %s", _e_transp)

        # ── EPI com validade vencendo ─────────────────────────────────────────
        try:
            _hoje_str   = str(self.hoje)
            _alerta30   = str(self.hoje + timedelta(days=30))
            _alerta90   = str(self.hoje + timedelta(days=90))
            with get_connection() as _conn_epi:
                _rows_epi = _conn_epi.execute(
                    """SELECT ee.funcionario, ep.nome, ee.data_validade
                    FROM entrega_epi ee
                    JOIN epis ep ON ep.id = ee.epi_id
                    WHERE ee.devolvido = 0
                      AND ee.data_validade != ''
                      AND ee.data_validade IS NOT NULL
                      AND ee.data_validade <= ?
                    ORDER BY ee.data_validade""",
                    (_alerta90,),
                ).fetchall()
            for _func, _epi_nome, _val in _rows_epi:
                if _val < _hoje_str:
                    _sev = "CRÍTICA"
                    _msg = f"EPI vencido: {_epi_nome} (expirou em {_val})"
                    _acao = "Substituir imediatamente — uso de EPI vencido é infração NR-06"
                elif _val <= _alerta30:
                    _sev = "CRÍTICA"
                    _msg = f"EPI vence em 30 dias: {_epi_nome} ({_val})"
                    _acao = "Providenciar substituição antes do vencimento"
                else:
                    _sev = "ALTA"
                    _msg = f"EPI vence em 90 dias: {_epi_nome} ({_val})"
                    _acao = "Planejar substituição do EPI"
                self.alertas.append(AlertaRH(
                    tipo          = "EPI_VENCIMENTO",
                    severidade    = _sev,
                    funcionario   = _func,
                    mensagem      = _msg,
                    acao_sugerida = _acao,
                ))
        except Exception as _e_epi:
            logger.debug("gerar_todos_alertas: alertas_epi: %s", _e_epi)
        ordem_severidade = {'CRÍTICA': 0, 'ALTA': 1, 'MÉDIA': 2, 'BAIXA': 3}
        self.alertas.sort(key=lambda x: ordem_severidade.get(x.severidade, 4))
        
        logger.info("%d alertas gerados", len(self.alertas))
        
        return self.alertas


def _painel_saude_backup() -> None:
    """
    Painel compacto de saúde do backup — sempre exibido no topo dos alertas.

    Três estados visuais:
    • ✅ OK       — backup recente (< 24 h): barra verde com info discreta
    • ⚠️ AVISO    — 24 h < último backup ≤ 48 h: banner laranja com botão de backup manual
    • 🔴 CRÍTICO  — sem backup ou último > 48 h: banner vermelho com botão de backup manual
    """
    try:
        from utils.backup import status_backup, BackupManager
    except ImportError:
        st.info("Módulo de backup não disponível.")
        return

    st_bkp = status_backup(limite_horas=48.0)
    nivel  = st_bkp["nivel"]

    col_info, col_btn = st.columns([4, 1])

    with col_info:
        if nivel == "OK":
            st.success(
                f"💾 **Backup OK** — {st_bkp['data_str']} "
                f"({st_bkp['horas']:.1f} h atrás) · {st_bkp['arquivo']}",
                icon="✅",
            )
        elif nivel == "AVISO":
            st.warning(
                f"⚠️ **Backup desatualizado** — último há **{st_bkp['horas']:.0f} h** "
                f"({st_bkp['data_str']}). Considere criar um backup agora.",
                icon="⚠️",
            )
        else:  # CRÍTICO
            if st_bkp["horas"] == float("inf"):
                st.error(
                    "🔴 **Nenhum backup encontrado.** "
                    "Crie um backup imediatamente para proteger os dados do sistema.",
                    icon="🔴",
                )
            else:
                st.error(
                    f"🔴 **Backup crítico** — último há **{st_bkp['horas']:.0f} h** "
                    f"({st_bkp['data_str']}). O sistema está sem proteção adequada.",
                    icon="🔴",
                )

    with col_btn:
        # Só mostra o botão de ação quando há algo a fazer
        if nivel != "OK":
            st.markdown("<div style='height: 4px'></div>", unsafe_allow_html=True)
            if st.button(
                "💾 Backup agora",
                key="alerta_backup_btn",
                type="primary" if nivel == "CRITICO" else "secondary",
                use_container_width=True,
                help="Cria um backup manual imediatamente",
            ):
                with st.spinner("Criando backup..."):
                    try:
                        mgr  = BackupManager()
                        path = mgr.realizar_backup()
                    except Exception as _e:
                        path = None
                        logger.error("backup manual via dashboard: %s", _e)

                if path:
                    st.success(f"✅ Backup criado: `{path.name}`")
                    st.rerun()
                else:
                    st.error("Falha ao criar backup. Verifique os logs.")


def mostrar_dashboard_alertas():
    """
    Função principal para exibir dashboard de alertas no Streamlit.
    Inclui painel fixo de saúde do backup no topo, independente dos demais alertas.
    """
    st.subheader("🚨 Central de Alertas e Notificações")
    st.caption("Situações que requerem atenção imediata")

    # ── Painel de saúde do backup (sempre visível) ────────────────────────────
    _painel_saude_backup()

    st.divider()
    
    # Gerar alertas
    gerador = GeradorAlertasRH()
    
    with st.spinner("Analisando sistema..."):
        alertas = gerador.gerar_todos_alertas()
    
    if not alertas:
        st.success("✅ Nenhum alerta no momento. Sistema operando normalmente!")
        return
    
    # Estatísticas rápidas
    col1, col2, col3, col4 = st.columns(4)
    
    criticos = len([a for a in alertas if a.severidade == 'CRÍTICA'])
    altos = len([a for a in alertas if a.severidade == 'ALTA'])
    medios = len([a for a in alertas if a.severidade == 'MÉDIA'])
    baixos = len([a for a in alertas if a.severidade == 'BAIXA'])
    
    col1.metric("🔴 Críticos", criticos, delta="Ação urgente" if criticos > 0 else None, delta_color="inverse")
    col2.metric("🟠 Altos", altos)
    col3.metric("🟡 Médios", medios)
    col4.metric("🔵 Baixos", baixos)
    
    st.divider()
    
    # Filtros
    col_filtro1, col_filtro2 = st.columns(2)
    
    with col_filtro1:
        severidades_unicas = list(set([a.severidade for a in alertas]))
        filtro_severidade = st.multiselect(
            "Filtrar por Severidade",
            severidades_unicas,
            default=severidades_unicas
        )
    
    with col_filtro2:
        tipos_unicos = list(set([a.tipo for a in alertas]))
        filtro_tipo = st.multiselect(
            "Filtrar por Tipo",
            tipos_unicos,
            default=tipos_unicos
        )
    
    # Aplicar filtros
    alertas_filtrados = [
        a for a in alertas 
        if a.severidade in filtro_severidade and a.tipo in filtro_tipo
    ]
    
    # Exibir alertas em grade lado a lado (3 colunas)
    if not alertas_filtrados:
        st.info("Nenhum alerta corresponde aos filtros selecionados.")
        return

    NUM_COLUNAS = 3
    for i in range(0, len(alertas_filtrados), NUM_COLUNAS):
        grupo = alertas_filtrados[i:i + NUM_COLUNAS]
        cols = st.columns(NUM_COLUNAS)

        for col, alerta in zip(cols, grupo):
            # Definir cor do card conforme severidade
            if alerta.severidade == 'CRÍTICA':
                cor_borda = '#D32F2F'
                bg_topo = '#FFEBEE'
                icone = '🔴'
            elif alerta.severidade == 'ALTA':
                cor_borda = '#FF9800'
                bg_topo = '#FFF3E0'
                icone = '🟠'
            elif alerta.severidade == 'MÉDIA':
                cor_borda = '#FFC107'
                bg_topo = '#FFFDE7'
                icone = '🟡'
            else:
                cor_borda = '#2196F3'
                bg_topo = '#E3F2FD'
                icone = '🔵'

            acao_html = (
                f'<div style="margin-top:8px; color:#1976D2; font-size:0.82em;">💡 <i>{alerta.acao_sugerida}</i></div>'
                if alerta.acao_sugerida else ''
            )

            with col:
                st.markdown(f"""
                    <div style="
                        border: 1px solid {cor_borda};
                        border-top: 4px solid {cor_borda};
                        border-radius: 8px;
                        overflow: hidden;
                        margin-bottom: 14px;
                        box-shadow: 0 1px 4px rgba(0,0,0,0.08);">
                        <div style="background:{bg_topo}; padding:8px 12px; font-size:0.8em; color:#555;">
                            {icone} <b>{alerta.severidade}</b> &nbsp;·&nbsp; {alerta.tipo.replace('_', ' ')}
                        </div>
                        <div style="padding:12px 14px; background:#fff;">
                            <div style="font-size:1.0em; font-weight:600; margin-bottom:6px; color:#222;">
                                {alerta.funcionario}
                            </div>
                            <div style="font-size:0.9em; color:#444; line-height:1.4;">
                                {alerta.mensagem}
                            </div>
                            {acao_html}
                        </div>
                    </div>
                """, unsafe_allow_html=True)
    
    # Exportar alertas
    st.divider()
    
    _chave_alertas_csv = "._alertas_csv_export"
    if st.button("📥 Exportar Alertas (CSV)"):
        df_alertas = pd.DataFrame([a.to_dict() for a in alertas_filtrados])
        st.session_state[_chave_alertas_csv] = df_alertas.to_csv(index=False, encoding='utf-8-sig')
    if _chave_alertas_csv in st.session_state:
        _dl_button(
            "⬇️ Baixar CSV",
            data=st.session_state[_chave_alertas_csv],
            file_name=f"alertas_rh_{date.today().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            key="dl_alertas_csv",
        )




# ─────────────────────────────────────────────────────────────────────────────
# ABA DEDICADA — chamada pelo app.py
# ─────────────────────────────────────────────────────────────────────────────

def aba_alertas() -> None:
    """
    Aba dedicada de Alertas e Notificações — chamada pelo app.py.
    Substitui o expander dentro do Dashboard, dando espaço completo para
    filtros, cards e exportação CSV.
    """
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina(
        "Central de Alertas e Notificações",
        subtitulo=(
            "Situações que requerem atenção imediata — "
            "férias pendentes, contratos vencendo, horas extras excessivas e mais."
        ),
        icone="🚨",
    )
    mostrar_dashboard_alertas()

if __name__ == "__main__":
    # Teste standalone
    logging.basicConfig(level=logging.INFO)
    
    print("=== TESTE DO SISTEMA DE ALERTAS ===\n")
    
    gerador = GeradorAlertasRH()
    alertas = gerador.gerar_todos_alertas()
    
    print(f"Total de alertas: {len(alertas)}\n")
    
    for alerta in alertas[:5]:  # Mostrar apenas os 5 primeiros
        print(f"[{alerta.severidade}] {alerta.tipo}")
        print(f"  Funcionário: {alerta.funcionario}")
        print(f"  Mensagem: {alerta.mensagem}")
        if alerta.acao_sugerida:
            print(f"  Ação: {alerta.acao_sugerida}")
        print()


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE 8 — Consulta rápida: contratos de experiência vencendo em N dias
# Usada por app.py (badge) e por funcionarios.py (aviso contextual)
# ─────────────────────────────────────────────────────────────────────────────

def alertas_experiencia_vencendo(dias: int = 7) -> list:
    """
    Retorna lista de dicts {'nome', 'dias_restantes', 'data_fim'} para
    funcionários cujo contrato de experiência vence nos próximos `dias` dias.
    """
    g = GeradorAlertasRH()
    g.verificar_experiencias_vencendo()
    resultado = []
    for a in g.alertas:
        if "EXPERIÊNCIA" in a.tipo:
            dias_rest = (a.data_referencia - date.today()).days
            if -30 <= dias_rest <= dias:
                resultado.append({
                    "nome":           a.funcionario,
                    "dias_restantes": dias_rest,
                    "data_fim":       a.data_referencia,
                    "severidade":     a.severidade,
                    "mensagem":       a.mensagem,
                })
    return sorted(resultado, key=lambda x: x["dias_restantes"])
