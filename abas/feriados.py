# -*- coding: utf-8 -*-
"""
Módulo de Gestão de Feriados e Pontos Facultativos
Permite cadastro manual, importação automática via API e gerenciamento de feriados
"""

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): pass

import streamlit as st
import pandas as pd
import logging
import os
from datetime import date, datetime
from typing import Optional, List, Dict, Any
try:
    from utils.db import get_connection, listar_feriados, salvar_feriado, excluir_feriado
except ImportError:
    from db import get_connection, listar_feriados, salvar_feriado, excluir_feriado

# ✅ FIX: logger não estava definido — causava NameError nas funções
# _buscar_municipios_ibge() e _buscar_feriados_municipais_ibge()
logger = logging.getLogger(__name__)

# ✅ FIX: imports externos protegidos com try/except — ambos são opcionais
try:
    import holidays
    _HOLIDAYS_OK = True
except ImportError:
    holidays = None  # type: ignore
    _HOLIDAYS_OK = False

try:
    import requests
    _REQUESTS_OK = True
except ImportError:
    requests = None  # type: ignore
    _REQUESTS_OK = False


# ============================
# CONFIGURAÇÕES E CONSTANTES
# ============================

API_TIMEOUT = 5  # segundos
API_URL_TEMPLATE = "https://brasilapi.com.br/api/feriados/v1/{ano}"
ANO_MIN = 2020
ANO_MAX = 2035

# ── IBGE API ──────────────────────────────────────────────────────────────────
_IBGE_MUNICIPIOS_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
# O servidor do IBGE não envia o certificado intermediário e o requests (certifi)
# recusa a conexão — a cadeia que falta vai junto do programa.
_IBGE_CADEIA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ibge_cadeia.pem")
# Fallback: lista curada das capitais mais usadas (para modo offline)
_ESTADOS_BR = [
    "AC","AL","AM","AP","BA","CE","DF","ES","GO","MA","MG","MS","MT",
    "PA","PB","PE","PI","PR","RJ","RN","RO","RR","RS","SC","SE","SP","TO",
]


# ============================
# FUNÇÕES AUXILIARES
# ============================

def validar_descricao(descricao: Optional[str]) -> "tuple[bool, str]":  # ✅ FIX: quoted para compatibilidade 3.7+
    """
    Valida a descrição do feriado
    
    Args:
        descricao: Texto da descrição
        
    Returns:
        Tupla (válido: bool, mensagem: str)
    """
    if not descricao:
        return False, "Por favor, digite um nome para o feriado."
    
    descricao_limpa = descricao.strip()
    
    if not descricao_limpa:
        return False, "O nome do feriado não pode estar vazio."
    
    if len(descricao_limpa) < 3:
        return False, "O nome do feriado deve ter pelo menos 3 caracteres."
    
    if len(descricao_limpa) > 200:
        return False, "O nome do feriado é muito longo (máximo 200 caracteres)."
    
    return True, ""


def buscar_feriados_api(ano: int) -> "tuple[bool, List[Dict[str, Any]], str]":  # ✅ FIX: quoted
    """
    Busca feriados na BrasilAPI
    
    Args:
        ano: Ano para buscar os feriados
        
    Returns:
        Tupla (sucesso: bool, feriados: list, mensagem_erro: str)
    """
    url = API_URL_TEMPLATE.format(ano=ano)

    # ✅ FIX: verifica se requests está disponível antes de usar
    if not _REQUESTS_OK or requests is None:
        return False, [], "Módulo 'requests' não instalado. Execute: pip install requests"

    try:
        response = requests.get(url, timeout=API_TIMEOUT)
        
        if response.status_code == 200:
            feriados = response.json()
            
            # Validação básica dos dados retornados
            if not isinstance(feriados, list):
                return False, [], "Formato de resposta inválido da API"
            
            return True, feriados, ""
        
        elif response.status_code == 404:
            return False, [], f"Feriados não encontrados para o ano {ano}"
        
        else:
            return False, [], f"Erro na API: Status {response.status_code}"
            
    except requests.Timeout:
        return False, [], "Tempo de conexão excedido. Tente novamente."
    
    except requests.ConnectionError:
        return False, [], "Erro de conexão. Verifique sua internet."
    
    except requests.RequestException as e:
        return False, [], f"Erro ao buscar feriados: {str(e)}"
    
    except Exception as e:
        return False, [], f"Erro inesperado: {str(e)}"


def importar_feriados_api(ano: int) -> "tuple[bool, str, int]":  # ✅ FIX: quoted para compatibilidade 3.7+
    """
    Importa feriados da API e salva no banco
    
    Args:
        ano: Ano para importar
        
    Returns:
        Tupla (sucesso: bool, mensagem: str, quantidade: int)
    """
    sucesso, feriados, erro = buscar_feriados_api(ano)
    
    if not sucesso:
        return False, erro, 0
    
    if not feriados:
        return False, f"Nenhum feriado encontrado para {ano}", 0
    
    contador = 0
    erros = []
    
    for feriado in feriados:
        try:
            data_feriado = feriado.get("date")
            nome_feriado = feriado.get("name")
            
            if not data_feriado or not nome_feriado:
                continue
            
            if salvar_feriado(data_feriado, nome_feriado, "Nacional"):
                contador += 1
            else:
                erros.append(f"{data_feriado}: {nome_feriado}")
                
        except Exception as e:
            erros.append(f"Erro ao processar feriado: {str(e)}")
    
    if contador > 0:
        mensagem = f"{contador} feriado(s) importado(s) com sucesso!"
        if erros:
            mensagem += f"\n⚠️ {len(erros)} erro(s) durante a importação."
        return True, mensagem, contador
    else:
        return False, "Nenhum feriado foi importado. Verifique os dados.", 0


def verificar_feriados_existentes(ano: int) -> "tuple[bool, int]":  # ✅ FIX: quoted para compatibilidade 3.7+
    """
    Verifica se já existem feriados cadastrados para o ano
    
    Args:
        ano: Ano a verificar
        
    Returns:
        Tupla (existem: bool, quantidade: int)
    """
    try:
        with get_connection() as conn:
            query = "SELECT COUNT(*) as total FROM feriados WHERE strftime('%Y', data) = ?"
            df = pd.read_sql(query, conn, params=(str(ano),))
            
            if not df.empty and 'total' in df.columns:
                total = int(df.iloc[0]['total'])
                return total > 0, total
            
        return False, 0
        
    except Exception as e:
        _exibir_erro(e, "Feriados")
        return False, 0


def gerar_preview_feriados(ano: int) -> List[Dict[str, str]]:
    """Gera preview de feriados para o ano via :func:`buscar_feriados_api`.

    Retorna lista com chaves ``"data"`` e ``"descricao"`` para facilitar
    exibição e testes. Retorna lista vazia quando a API falha.

    Args:
        ano: Ano para gerar preview (ex: 2026).

    Returns:
        ``[{"data": "01/01/2026", "descricao": "Confraternização Universal"}, ...]``
    """
    # Mapeamento por índice (0=Segunda … 6=Domingo) sem dependência de locale
    dias_semana = [
        "Segunda-feira", "Terça-feira", "Quarta-feira",
        "Quinta-feira",  "Sexta-feira", "Sábado", "Domingo",
    ]

    try:
        ok, feriados_api, erro = buscar_feriados_api(ano)
        if not ok:
            logger.warning("gerar_preview_feriados: API falhou — %s", erro)
            return []

        lista_preview: List[Dict[str, str]] = []
        for f in feriados_api:
            # BrasilAPI devolve {"date": "YYYY-MM-DD", "localName": "..."}
            data_str = f.get("date") or f.get("data", "")
            nome     = f.get("localName") or f.get("descricao") or f.get("name", "")
            try:
                from datetime import datetime as _dt
                d = _dt.strptime(data_str[:10], "%Y-%m-%d").date()
                data_fmt     = d.strftime("%d/%m/%Y")
                dia_semana   = dias_semana[d.weekday()]
            except (ValueError, IndexError):
                data_fmt   = data_str
                dia_semana = ""

            lista_preview.append({
                "data":        data_fmt,
                "descricao":   nome,
                "dia_semana":  dia_semana,
                # Chaves uppercase mantidas para compatibilidade com UI existente
                "Data":        data_fmt,
                "Feriado":     nome,
                "Dia da Semana": dia_semana,
            })

        return lista_preview

    except Exception as e:
        logger.error("gerar_preview_feriados: erro inesperado — %s", e)
        return []


# ============================
# COMPONENTES DA INTERFACE
# ============================

def renderizar_cadastro_manual():
    """Renderiza a seção de cadastro manual de feriados"""
    
    st.write("#### ➕ Cadastro Manual")
    
    data_feriado = st.date_input(
        "Data do Feriado",
        key="data_feriado_manual",
        min_value=date(ANO_MIN, 1, 1),
        max_value=date(ANO_MAX, 12, 31), format="DD/MM/YYYY")
    
    descricao_feriado = st.text_input(
        "Nome do Feriado",
        placeholder="Ex: Aniversário da Cidade",
        max_chars=200,
        help="Digite um nome descritivo para o feriado"
    )
    
    tipo_feriado = st.selectbox(
        "Tipo",
        options=["Local", "Estadual", "Nacional", "Ponto Facultativo"],
        help="Selecione o tipo de feriado"
    )
    
    if st.button("💾 Salvar Feriado", type="primary", width="stretch"):
        valido, resultado = validar_descricao(descricao_feriado)
        
        if not valido:
            st.warning(f"⚠️ {resultado}")
            return
        
        descricao_limpa = resultado
        
        try:
            if salvar_feriado(data_feriado, descricao_limpa, tipo_feriado):
                st.success(f"✅ Feriado '{descricao_limpa}' salvo com sucesso!")
                st.balloons()
                st.rerun()
            else:
                st.error("❌ Erro ao salvar no banco de dados. Tente novamente.")
        except Exception as e:
            _exibir_erro(e, "Feriados")


def renderizar_importacao_automatica():
    """Renderiza a seção de importação automática de feriados"""
    
    st.write("#### 🤖 Importação Automática")
    
    ano_atual = date.today().year
    
    ano_busca = st.number_input(
        "Ano para importação",
        min_value=ANO_MIN,
        max_value=ANO_MAX,
        value=ano_atual,
        step=1,
        help=f"Selecione um ano entre {ANO_MIN} e {ANO_MAX}"
    )
    
    # Verifica se já existem feriados cadastrados
    existem, quantidade = verificar_feriados_existentes(ano_busca)
    
    if existem:
        st.success(f"📅 {quantidade} feriado(s) de {ano_busca} já cadastrado(s).")

        # Botão para forçar re-importação (seguro: INSERT OR REPLACE com data UNIQUE)
        if st.button(
            f"🔄 Atualizar Feriados de {ano_busca}",
            help="Atualiza os dados dos feriados existentes. Não cria duplicatas."
        ):
            with st.spinner("Buscando feriados na BrasilAPI..."):
                sucesso, mensagem, quantidade = importar_feriados_api(ano_busca)
                
                if sucesso:
                    st.success(f"✅ {mensagem}")
                    st.rerun()
                else:
                    st.error(f"❌ {mensagem}")
    else:
        st.info(f"🔍 Nenhum feriado encontrado para {ano_busca}.")
        
        # Botão para importar
        if st.button(
            f"📥 Importar Feriados de {ano_busca}",
            type="primary",
            width="stretch"
        ):
            with st.spinner("Buscando feriados na BrasilAPI..."):
                sucesso, mensagem, quantidade = importar_feriados_api(ano_busca)
                
                if sucesso:
                    st.success(f"✅ {mensagem}")
                    st.balloons()
                    st.rerun()
                else:
                    st.error(f"❌ {mensagem}")


def renderizar_preview_calendario(ano: int):
    """Renderiza a prévia do calendário de feriados"""
    
    st.write(f"#### 📅 Prévia - Feriados Nacionais de {ano}")
    
    with st.spinner("Gerando preview..."):
        lista_preview = gerar_preview_feriados(ano)
    
    if lista_preview:
        df_preview = pd.DataFrame(lista_preview)
        
        # Adiciona métricas
        col1, col2, col3 = st.columns(3)
        col1.metric("Total de Feriados", len(lista_preview))
        
        # Conta feriados que caem em fim de semana
        fds = 0
        for f in lista_preview:
            try:
                if datetime.strptime(f["Data"], "%d/%m/%Y").weekday() >= 5:
                    fds += 1
            except (ValueError, KeyError):
                pass  # data malformada — ignora na contagem de fim de semana

        col2.metric("Fim de Semana", fds)
        col3.metric("Dias Úteis", len(lista_preview) - fds)
        
        st.dataframe(
            df_preview,
            width="stretch",
            hide_index=True
        )
    else:
        st.warning("⚠️ Não foi possível gerar a prévia do calendário.")


def renderizar_tabela_feriados():
    """Renderiza a tabela de feriados cadastrados no banco"""
    
    st.write("#### 📋 Feriados Cadastrados no Sistema")
    
    df_feriados = listar_feriados()
    
    if df_feriados.empty:
        st.info("📭 Nenhum feriado cadastrado. Use a importação automática ou cadastro manual.")
        return
    
    # Adiciona coluna de ano para facilitar filtragem
    df_feriados['ano'] = pd.to_datetime(df_feriados['data']).dt.year
    
    # Filtros
    col_filtro1, col_filtro2 = st.columns(2)
    
    with col_filtro1:
        anos_disponiveis = sorted(df_feriados['ano'].unique(), reverse=True)
        ano_filtro = st.selectbox(
            "Filtrar por ano",
            options=["Todos"] + list(anos_disponiveis),
            index=0
        )
    
    with col_filtro2:
        tipos_disponiveis = sorted(df_feriados['tipo'].unique())
        tipo_filtro = st.selectbox(
            "Filtrar por tipo",
            options=["Todos"] + list(tipos_disponiveis),
            index=0
        )
    
    # Aplica filtros
    df_filtrado = df_feriados.copy()
    
    if ano_filtro != "Todos":
        df_filtrado = df_filtrado[df_filtrado['ano'] == ano_filtro]
    
    if tipo_filtro != "Todos":
        df_filtrado = df_filtrado[df_filtrado['tipo'] == tipo_filtro]
    
    # Métricas
    st.metric("Total de Registros", len(df_filtrado))
    
    # Renderiza tabela
    st.markdown("---")
    
    if df_filtrado.empty:
        st.info("Nenhum feriado encontrado com os filtros selecionados.")
        return
    
    # Cabeçalhos
    col_h1, col_h2, col_h3, col_h4 = st.columns([1.5, 3, 1.5, 1])
    col_h1.markdown("**Data**")
    col_h2.markdown("**Descrição**")
    col_h3.markdown("**Tipo**")
    col_h4.markdown("**Ação**")
    
    st.divider()
    
    # Linhas de dados
    for index, row in df_filtrado.iterrows():
        c1, c2, c3, c4 = st.columns([1.5, 3, 1.5, 1])
        
        c1.write(row['data'])
        c2.write(row['descricao'])
        
        # Badge com cor baseada no tipo
        tipo_colors = {
            "Nacional": "🔴",
            "Estadual": "🟡",
            "Local": "🟢",
            "Ponto Facultativo": "🔵"
        }
        emoji = tipo_colors.get(row['tipo'], "⚪")
        c3.markdown(f"{emoji} `{row['tipo']}`")
        
        # Botão de exclusão com confirmação
        if c4.button("🗑️", key=f"del_{row['data']}_{index}", help="Excluir feriado"):
            # Armazena no session state para confirmação
            st.session_state[f'confirmar_exclusao_{index}'] = True
            st.rerun()
        
        # Confirmação de exclusão
        if st.session_state.get(f'confirmar_exclusao_{index}', False):
            with st.container():
                st.warning(f"⚠️ Confirmar exclusão de '{row['descricao']}'?")
                col_sim, col_nao = st.columns(2)
                
                if col_sim.button("✅ Sim", key=f"confirm_yes_{index}"):
                    try:
                        if excluir_feriado(row['data']):
                            st.success("✅ Feriado removido!")
                            del st.session_state[f'confirmar_exclusao_{index}']
                            st.rerun()
                        else:
                            st.error("❌ Erro ao excluir feriado.")
                    except Exception as e:
                        _exibir_erro(e, "Feriados")
                
                if col_nao.button("❌ Não", key=f"confirm_no_{index}"):
                    del st.session_state[f'confirmar_exclusao_{index}']
                    st.rerun()
    
    st.divider()

    # Informação adicional
    st.info("💡 Estes feriados serão utilizados para o cálculo automático de 100% de Horas Extras.")

    # Exportação CSV — st.download_button renderiza diretamente (não dentro de st.button)
    csv = df_filtrado.to_csv(index=False, encoding='utf-8-sig')
    st.download_button(
        label="📥 Exportar para CSV",
        data=csv,
        file_name=f"feriados_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv",
        width="stretch",
    )


def _buscar_municipios_ibge(uf: str) -> list[dict]:
    """
    Busca lista de municípios de um estado via API do IBGE.
    Retorna lista de dicts com 'id' e 'nome'.
    """
    if not _REQUESTS_OK or requests is None:
        return []
    try:
        url = _IBGE_MUNICIPIOS_URL.format(uf=uf.upper())
        resp = requests.get(url, timeout=API_TIMEOUT,
                            verify=_IBGE_CADEIA if os.path.exists(_IBGE_CADEIA) else True)
        if resp.status_code == 200:
            dados = resp.json()
            return sorted(
                [{"id": m["id"], "nome": m["nome"]} for m in dados],
                key=lambda x: x["nome"],
            )
    except Exception as e:
        logger.warning("IBGE municipios %s: %s", uf, e)
    return []


@st.cache_data(ttl=86400, show_spinner=False)  # cache 24h — muda raramente
def _municipios_cached(uf: str) -> list[dict]:
    return _buscar_municipios_ibge(uf)


def _buscar_feriados_municipais_ibge(municipio_id: int, municipio_nome: str,
                                     ano: int, uf: str = "") -> tuple[bool, list, str]:
    """
    Tenta buscar feriados municipais via:
    1. Biblioteca `holidays` com estado como proxy
    2. API IBGE (nem sempre disponível por município)
    Fallback: informa que não há dados e sugere cadastro manual.

    Retorna (sucesso, lista_feriados_dict, mensagem_status).
    """
    # Estratégia 1 — biblioteca holidays (feriados estaduais + nacionais)
    feriados_encontrados = []

    if _HOLIDAYS_OK and holidays is not None:
        try:
            h_nac = holidays.Brazil(years=ano)
            h_br = holidays.Brazil(years=ano, subdiv=uf.upper() or None)
            for data_h, nome_h in h_br.items():
                if data_h.year == ano:
                    feriados_encontrados.append({
                        "data":      data_h,
                        "descricao": nome_h,
                        "tipo":      "Nacional" if data_h in h_nac else "Estadual",
                    })
        except Exception:
            pass

    # Estratégia 2 — API IBGE (informativa, pode não ter feriados municipais)
    if _REQUESTS_OK and requests is not None:
        try:
            url = f"https://brasilapi.com.br/api/feriados/v1/{ano}"
            resp = requests.get(url, timeout=API_TIMEOUT)
            if resp.status_code == 200:
                for item in resp.json():
                    try:
                        data_obj = date.fromisoformat(item["date"])
                        # Evita duplicatas com holidays
                        if not any(f["data"] == data_obj for f in feriados_encontrados):
                            feriados_encontrados.append({
                                "data":      data_obj,
                                "descricao": item.get("name", "Feriado"),
                                "tipo":      item.get("type", "Nacional").capitalize(),
                            })
                    except Exception:
                        continue
        except Exception as e:
            logger.debug("BrasilAPI feriados: %s", e)

    if feriados_encontrados:
        msg = (
            f"✅ {len(feriados_encontrados)} feriados nacionais/estaduais encontrados para {ano}. "
            f"Para feriados **específicos de {municipio_nome}**, use o cadastro manual abaixo."
        )
        return True, feriados_encontrados, msg

    return False, [], f"Não foram encontrados feriados para {municipio_nome} em {ano}."


def renderizar_importacao_municipal():
    """Renderiza a seção de importação de feriados municipais via IBGE."""
    st.write("#### 🏛️ Feriados por Município (IBGE)")
    st.caption(
        "Importa feriados nacionais e estaduais para o município selecionado. "
        "Feriados municipais específicos devem ser adicionados manualmente."
    )

    if not _REQUESTS_OK:
        st.warning("⚠️ Módulo `requests` não instalado. Execute: `pip install requests`")
        return

    ano_atual = date.today().year
    col_uf, col_ano = st.columns([1, 1])
    uf_sel  = col_uf.selectbox(
        "Estado (UF)", _ESTADOS_BR,
        index=_ESTADOS_BR.index("MG") if "MG" in _ESTADOS_BR else 0,
        key="ibge_uf_sel",
    )
    ano_mun = col_ano.number_input(
        "Ano", min_value=ANO_MIN, max_value=ANO_MAX,
        value=ano_atual, key="ibge_ano_sel",
    )

    # Carrega municípios
    with st.spinner(f"Carregando municípios de {uf_sel}..."):
        municipios = _municipios_cached(uf_sel)

    if not municipios:
        st.error("❌ Não foi possível carregar os municípios. Verifique sua conexão.")
        return

    nomes    = [m["nome"] for m in municipios]
    mun_nome = st.selectbox("Município", nomes, key="ibge_mun_sel")
    mun_id   = next((m["id"] for m in municipios if m["nome"] == mun_nome), None)

    if st.button(
        f"🔍 Buscar Feriados — {mun_nome}/{ano_mun}",
        type="primary", width="stretch", key="btn_ibge_buscar",
    ):
        with st.spinner("Consultando APIs..."):
            sucesso, feriados, mensagem = _buscar_feriados_municipais_ibge(
                mun_id or 0, mun_nome, int(ano_mun), uf_sel
            )

        if sucesso:
            st.info(mensagem)
            # Mostra preview
            df_prev = pd.DataFrame([{
                "Data":     f["data"].strftime("%d/%m/%Y"),
                "Feriado":  f["descricao"],
                "Tipo":     f["tipo"],
            } for f in feriados])
            st.dataframe(df_prev, hide_index=True, width="stretch")

            # Importar todos
            if st.button(
                f"💾 Importar {len(feriados)} feriado(s) para o banco",
                key="btn_ibge_importar",
            ):
                salvos, erros_imp = 0, 0
                for f in feriados:
                    try:
                        if salvar_feriado(f["data"], f["descricao"], f["tipo"]):
                            salvos += 1
                        else:
                            erros_imp += 1
                    except Exception:
                        erros_imp += 1
                st.success(f"✅ {salvos} feriado(s) importado(s)!")
                if erros_imp:
                    st.caption(f"ℹ️ {erros_imp} já existiam ou causaram erro (ignorados).")
                st.rerun()
        else:
            st.warning(mensagem)


# ============================
# FUNÇÃO PRINCIPAL
# ============================

def aba_feriados():
    """
    Renderiza a aba completa de gestão de feriados
    """
    
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Gestão de Feriados e Pontos Facultativos", subtitulo="Gerencie os feriados do sistema para cálculo correto de horas extras e folgas. Você pode cadastrar manualmente ou importar automaticamente os feriados nacionais.", icone="🗓️")

    divisor_secao()
    
    # Seção de Cadastro e Importação
    col1, col2 = st.columns([1, 1])
    
    with col1:
        renderizar_cadastro_manual()
    
    with col2:
        renderizar_importacao_automatica()

    divisor_secao()

    # Importação por Município (IBGE)
    with st.expander("🏛️ Importar Feriados por Município (IBGE)", expanded=False):
        renderizar_importacao_municipal()

    divisor_secao()

    # Seção de Visualização — Prévia do Calendário exibida primeiro
    tab_preview, tab_banco = st.tabs(
        ["📅 Prévia do Calendário", "📋 Feriados Cadastrados"]
    )

    with tab_preview:
        ano_preview = st.number_input(
            "Selecione o ano para visualização",
            min_value=ANO_MIN,
            max_value=ANO_MAX,
            value=date.today().year,
            key="ano_preview"
        )
        renderizar_preview_calendario(ano_preview)

    with tab_banco:
        renderizar_tabela_feriados()


# ============================
# EXECUÇÃO STANDALONE (TESTE)
# ============================

if __name__ == "__main__":
    # Configuração básica para teste standalone
    st.set_page_config(
        page_title="Gestão de Feriados",
        page_icon="🗓️",
        layout="wide"
    )
    
    aba_feriados()
