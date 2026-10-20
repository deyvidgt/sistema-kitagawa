# -*- coding: utf-8 -*-
"""
utils/formatadores.py
Funções de formatação padronizadas para todo o sistema
"""

import logging
import pandas as pd
from typing import Union, Optional
from datetime import time, datetime

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES GLOBAIS DE DATAS (use estas em vez de redefinir em cada módulo)
# ─────────────────────────────────────────────────────────────────────────────

# ✅ FIX BUG 26: derivado de Config.ui.MESES_PT — fonte única de verdade.
# Fallback idêntico preserva compatibilidade em imports circulares ou testes isolados.
try:
    from config import Config as _Cfg
    MESES_PT: list = list(_Cfg.ui.MESES_PT)
except Exception:
    MESES_PT = [
        "Janeiro", "Fevereiro", "Março", "Abril",
        "Maio", "Junho", "Julho", "Agosto",
        "Setembro", "Outubro", "Novembro", "Dezembro",
    ]
"""Lista de meses em português, indexada por 0 (Janeiro = índice 0)."""

MESES_DICT = {i + 1: nome for i, nome in enumerate(MESES_PT)}
"""Dicionário mês numérico → nome (ex: 1 → 'Janeiro')."""

DIAS_SEMANA_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
"""Dias da semana em português (weekday() 0=Segunda … 6=Domingo)."""

DIAS_SEMANA_ABREV = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
"""Abreviações dos dias da semana em português."""


def _isna(valor) -> bool:
    """pd.isna seguro para tipos não-escalares (listas, dicts, etc.)"""
    try:
        return pd.isna(valor)
    except (TypeError, ValueError):
        return False


def formatar_moeda(valor: Union[float, int, None]) -> str:
    """
    Formata valor numérico em reais brasileiro
    
    Args:
        valor: Valor a formatar
        
    Returns:
        String formatada (ex: "R$ 1.234,56")
        
    Examples:
        >>> formatar_moeda(1234.56)
        'R$ 1.234,56'
        >>> formatar_moeda(None)
        'R$ 0,00'
    """
    if _isna(valor) or valor is None:
        return "R$ 0,00"
    
    try:
        valor_float = float(valor)
        # Formata com separadores e inverte vírgula/ponto
        return f"R$ {valor_float:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
    except (ValueError, TypeError):
        return "R$ 0,00"


def num_br(valor: Union[float, int, None], fmt: str = ",.2f") -> str:
    """Formata como o format() do Python, mas no padrão brasileiro.

    >>> num_br(45282.49)
    '45.282,49'
    >>> num_br(7.1, ".1f")
    '7,1'
    """
    if _isna(valor) or valor is None:
        valor = 0
    return format(float(valor), fmt).replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_horas(minutos: Union[int, float, None]) -> str:
    """
    Converte minutos em formato HH:MM
    
    Args:
        minutos: Quantidade de minutos
        
    Returns:
        String no formato "HH:MM" ou "-HH:MM" para negativos
        
    Examples:
        >>> formatar_horas(125)
        '02:05'
        >>> formatar_horas(-90)
        '-01:30'
    """
    if _isna(minutos) or minutos is None:
        return "00:00"
    
    try:
        minutos_int = int(minutos)
        
        if minutos_int < 0:
            horas = abs(minutos_int) // 60
            mins = abs(minutos_int) % 60
            return f"-{horas:02d}:{mins:02d}"
        else:
            horas = minutos_int // 60
            mins = minutos_int % 60
            return f"{horas:02d}:{mins:02d}"
    except (ValueError, TypeError):
        return "00:00"


def formatar_decimal_horas(horas: Union[float, int, None], casas_decimais: int = 2) -> str:
    """
    Formata horas em formato decimal
    
    Args:
        horas: Quantidade de horas
        casas_decimais: Número de casas decimais
        
    Returns:
        String formatada (ex: "8,50h")
        
    Examples:
        >>> formatar_decimal_horas(8.5)
        '8,50h'
    """
    if _isna(horas) or horas is None:
        return "0,00h"
    
    try:
        horas_float = float(horas)
        formato = f"{{:.{casas_decimais}f}}h"
        return formato.format(horas_float).replace('.', ',')
    except (ValueError, TypeError):
        return "0,00h"


def formatar_data(data: Union[str, datetime, pd.Timestamp, None], 
                  formato: str = '%d/%m/%Y') -> str:
    """
    Formata data em string conforme padrão brasileiro
    
    Args:
        data: Data a formatar
        formato: Formato de saída (padrão: dd/mm/yyyy)
        
    Returns:
        String da data formatada
        
    Examples:
        >>> formatar_data('2025-02-05')
        '05/02/2025'
    """
    if _isna(data) or data is None:
        return ""
    
    try:
        # ✅ FIX MEL 3: if/else era idêntico nos dois branches — simplificado
        data_dt = pd.to_datetime(data, errors='coerce')

        if pd.isna(data_dt):
            return str(data)
        
        return data_dt.strftime(formato)
    except (ValueError, TypeError, AttributeError):
        return str(data)


def formatar_horario(horario: Union[str, time, None]) -> str:
    """
    Formata horário para HH:MM
    
    Args:
        horario: Horário a formatar
        
    Returns:
        String no formato "HH:MM"
        
    Examples:
        >>> formatar_horario('08:30:00')
        '08:30'
    """
    if _isna(horario) or horario is None or horario == '':
        return ""
    
    # Se for string com status especial
    horario_str = str(horario).upper().strip()
    if horario_str in ['FOLGA', 'FÉRIAS', 'FALTA', 'ATESTADO', 'DISPENSA']:
        return horario_str
    
    try:
        if isinstance(horario, time):
            return horario.strftime('%H:%M')
        elif isinstance(horario, str):
            # Remove segundos se existir
            partes = horario.split(':')
            if len(partes) >= 2:
                return f"{partes[0].zfill(2)}:{partes[1].zfill(2)}"
            return horario
        else:
            return str(horario)
    except (ValueError, TypeError, AttributeError):
        return str(horario)


def formatar_cpf(cpf: Union[str, int, None]) -> str:
    """
    Formata CPF no padrão brasileiro
    
    Args:
        cpf: CPF a formatar (string ou número)
        
    Returns:
        CPF formatado (ex: "123.456.789-00")
        
    Examples:
        >>> formatar_cpf('12345678900')
        '123.456.789-00'
    """
    if _isna(cpf) or cpf is None:
        return ""
    
    try:
        # Remove caracteres não numéricos
        cpf_limpo = ''.join(filter(str.isdigit, str(cpf)))
        
        if len(cpf_limpo) != 11:
            return str(cpf)
        
        return f"{cpf_limpo[:3]}.{cpf_limpo[3:6]}.{cpf_limpo[6:9]}-{cpf_limpo[9:]}"
    except (ValueError, TypeError, AttributeError):
        return str(cpf)


def formatar_telefone(telefone: Union[str, int, None]) -> str:
    """
    Formata telefone no padrão brasileiro
    
    Args:
        telefone: Telefone a formatar
        
    Returns:
        Telefone formatado (ex: "(11) 98765-4321")
        
    Examples:
        >>> formatar_telefone('11987654321')
        '(11) 98765-4321'
    """
    if _isna(telefone) or telefone is None:
        return ""
    
    try:
        # Remove caracteres não numéricos
        tel_limpo = ''.join(filter(str.isdigit, str(telefone)))
        
        if len(tel_limpo) == 11:  # Celular com DDD
            return f"({tel_limpo[:2]}) {tel_limpo[2:7]}-{tel_limpo[7:]}"
        elif len(tel_limpo) == 10:  # Fixo com DDD
            return f"({tel_limpo[:2]}) {tel_limpo[2:6]}-{tel_limpo[6:]}"
        else:
            return str(telefone)
    except (ValueError, TypeError, AttributeError):
        return str(telefone)


def formatar_porcentagem(valor: Union[float, int, None], 
                         casas_decimais: int = 1) -> str:
    """
    Formata valor como porcentagem
    
    Args:
        valor: Valor decimal (0.5 = 50%)
        casas_decimais: Casas decimais
        
    Returns:
        String formatada (ex: "50,0%")
        
    Examples:
        >>> formatar_porcentagem(0.5)
        '50,0%'
    """
    if _isna(valor) or valor is None:
        return "0,0%"
    
    try:
        percentual = float(valor) * 100
        formato = f"{{:.{casas_decimais}f}}%"
        return formato.format(percentual).replace('.', ',')
    except (ValueError, TypeError):
        return "0,0%"


def formatar_numero(numero: Union[float, int, None], 
                   casas_decimais: int = 0) -> str:
    """
    Formata número com separadores de milhares
    
    Args:
        numero: Número a formatar
        casas_decimais: Casas decimais
        
    Returns:
        String formatada (ex: "1.234")
        
    Examples:
        >>> formatar_numero(1234.56, 2)
        '1.234,56'
    """
    if _isna(numero) or numero is None:
        return "0"
    
    try:
        num_float = float(numero)
        formato = f"{{:,.{casas_decimais}f}}"
        resultado = formato.format(num_float)
        # Troca separadores para padrão brasileiro
        return resultado.replace(',', 'X').replace('.', ',').replace('X', '.')
    except (ValueError, TypeError):
        return "0"


def destacar_valor_positivo_negativo(valor: Union[float, int, None]) -> str:
    """
    Retorna classe CSS conforme valor seja positivo ou negativo
    
    Args:
        valor: Valor a verificar
        
    Returns:
        Nome da classe CSS
    """
    if _isna(valor) or valor is None:
        return ""
    
    try:
        if float(valor) > 0:
            return "valor-positivo"
        elif float(valor) < 0:
            return "valor-negativo"
        else:
            return "valor-neutro"
    except (ValueError, TypeError, AttributeError):
        return ""


def abreviar_nome(nome_completo: str, tamanho_max: int = 25) -> str:
    """
    Abrevia nome mantendo primeiro e último sobrenome
    
    Args:
        nome_completo: Nome completo
        tamanho_max: Tamanho máximo da string
        
    Returns:
        Nome abreviado
        
    Examples:
        >>> abreviar_nome('João da Silva Santos')
        'João S.'
    """
    if _isna(nome_completo) or not nome_completo:
        return ""
    
    nome_completo = str(nome_completo).strip()
    
    if len(nome_completo) <= tamanho_max:
        return nome_completo
    
    partes = nome_completo.split()
    
    if len(partes) <= 2:
        return nome_completo
    
    # Mantém primeiro e último
    primeiro = partes[0]
    ultimo = partes[-1]
    
    # Abrevia do meio
    meio = ' '.join([p[0] + '.' for p in partes[1:-1] if len(p) > 2])
    
    resultado = f"{primeiro} {meio} {ultimo}" if meio else f"{primeiro} {ultimo}"
    
    return resultado if len(resultado) <= tamanho_max else f"{primeiro} {ultimo[0]}."


def normalizar_status(status: Optional[str]) -> str:
    """Normaliza status para comparação: UPPER + STRIP. Padrão: 'ATIVO'."""
    return str(status or '').strip().upper() or 'ATIVO'


def formatar_status(status: str) -> "tuple[str, str]":  # ✅ FIX: quoted para compatibilidade 3.7+
    """
    Retorna emoji e cor para cada status
    
    Args:
        status: Status a formatar
        
    Returns:
        Tupla (emoji, cor_hex)
    """
    status_upper = str(status).upper().strip()
    
    mapeamento = {
        'ATIVO': ('✅', '#4CAF50'),
        'DEMITIDO': ('❌', '#F44336'),
        'FÉRIAS': ('🏖️', '#9C27B0'),
        'FOLGA': ('🏠', '#2196F3'),
        'TRABALHO': ('💼', '#4CAF50'),
        'ATESTADO': ('🏥', '#FF9800'),
        'FALTA': ('⚠️', '#F44336'),
        'DISPENSA': ('📋', '#9C27B0'),
        'FERIADO': ('🎉', '#E91E63'),
    }
    
    return mapeamento.get(status_upper, ('📌', '#757575'))


# CSS para usar com as classes de destaque
CSS_ESTILOS_VALORES = """
<style>
.valor-positivo {
    color: #4CAF50;
    font-weight: bold;
}
.valor-negativo {
    color: #F44336;
    font-weight: bold;
}
.valor-neutro {
    color: #757575;
}
</style>
"""


if __name__ == "__main__":
    # Testes
    print("=== TESTES DE FORMATADORES ===\n")
    
    print("1. Moeda:")
    print(f"   {formatar_moeda(1234.56)}")
    print(f"   {formatar_moeda(None)}")
    
    print("\n2. Horas:")
    print(f"   {formatar_horas(125)} (125 minutos)")
    print(f"   {formatar_horas(-90)} (-90 minutos)")
    
    print("\n3. Data:")
    print(f"   {formatar_data('2025-02-05')}")
    
    print("\n4. CPF:")
    print(f"   {formatar_cpf('12345678900')}")
    
    print("\n5. Telefone:")
    print(f"   {formatar_telefone('11987654321')}")
    
    print("\n6. Porcentagem:")
    print(f"   {formatar_porcentagem(0.856, 2)}")
    
    print("\n7. Nome abreviado:")
    print(f"   {abreviar_nome('João da Silva Santos Oliveira')}")
    
    print("\n8. Status:")
    emoji, cor = formatar_status('ATIVO')
    print(f"   {emoji} {cor}")
    
    print("\nTestes concluídos!")
