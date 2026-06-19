# -*- coding: utf-8 -*-
"""
dashboard_charts.py — Re-exportações de dashboard_graficos.py
==============================================================
Sistema Kitagawa v2026.5

CONSOLIDAÇÃO: este arquivo era idêntico a dashboard_graficos.py com
excepção de _painel_filtros. Para eliminar a duplicação, dashboard_charts.py
agora re-exporta tudo de dashboard_graficos.py.

Qualquer código que importava de dashboard_charts continua funcionando
sem alterações — todos os imports são compatíveis.

A FONTE DE VERDADE é dashboard_graficos.py — edite lá.
"""
import logging

logger = logging.getLogger(__name__)

# Re-exporta tudo de dashboard_graficos para compatibilidade total
from abas.dashboard_graficos import (  # noqa: F401, E402
    _importar_plotly,
    _plotly_layout,
    _enriquecer_registros,
    _kpis_dia,
    _gauge_extras,
    _heatmap_presenca,
    _linha_tendencia,
    _sunburst_horas,
    _treemap_custo,
    _waterfall_folha,
    _scatter_produtividade,
    _ranking_extras,
    _grafico_banco_horas,
    _pizza_status,
    _alertas_compliance,
    _painel_filtros,
    _adv_agrupar_temporal,
    _adv_fig_temporal,
    _adv_fig_heatmap_dia_semana,
    _adv_fig_turno_custo,
    _adv_fig_extras_pizza,
    _adv_fig_ranking_enriquecido,
    _adv_tabela_analitica,
    _secao_analise_avancada,
    _kpi_absenteismo,
    _kpi_turnover,
    _kpi_custo_extras_pct,
    _kpi_ranking_horas_extras,
    _dados_admissoes_demissoes,
)

__all__ = [
    "_importar_plotly", "_plotly_layout", "_enriquecer_registros", "_kpis_dia", "_gauge_extras",
    "_heatmap_presenca", "_linha_tendencia", "_sunburst_horas", "_treemap_custo",
    "_waterfall_folha", "_scatter_produtividade", "_ranking_extras",
    "_grafico_banco_horas", "_pizza_status", "_alertas_compliance", "_painel_filtros",
    "_adv_agrupar_temporal", "_adv_fig_temporal", "_adv_fig_heatmap_dia_semana",
    "_adv_fig_turno_custo", "_adv_fig_extras_pizza", "_adv_fig_ranking_enriquecido",
    "_adv_tabela_analitica", "_secao_analise_avancada",
    "_kpi_absenteismo", "_kpi_turnover", "_kpi_custo_extras_pct",
    "_kpi_ranking_horas_extras", "_dados_admissoes_demissoes",
]
