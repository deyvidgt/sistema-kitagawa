# -*- coding: utf-8 -*-
"""
utils/politica_privacidade.py — Política de Privacidade pública (?privacidade)

Página aberta sem login: o Google exige o link da política na tela de
consentimento OAuth (Google Auth Platform → Branding) para publicar o app
que acessa o Google Drive.
"""
from __future__ import annotations

CONTATO = "nilsondavid45@gmail.com · deyvidgustavo77@gmail.com"

TEXTO = f"""
# Política de Privacidade — Sistema RH Kitagawa

*Última atualização: 15/10/2026*

O **Sistema RH Kitagawa** é um sistema interno de gestão de pessoas da Kitagawa,
usado somente pela equipe autorizada da empresa. Esta página explica quais dados
o sistema trata e como.

## Dados tratados
- Dados cadastrais e trabalhistas dos funcionários da empresa (nome, documentos,
  jornada, folha, férias, saúde e segurança do trabalho), necessários ao
  cumprimento de obrigações legais e do contrato de trabalho (LGPD, art. 7º, II e V).
- Documentos enviados pela equipe de RH (ASO, CNH, certificados, ordens de serviço etc.).
- Dados de acesso dos usuários do sistema (login e registro de acessos).

## Uso do Google Drive
O sistema acessa o Google Drive da empresa **apenas para guardar e ler os
documentos dos funcionários** na pasta configurada pela própria empresa, e para
guardar cópias de segurança (backup). Não lê, altera nem compartilha outros
arquivos do Drive.

O uso e a transferência de informações recebidas das APIs do Google seguem a
[Política de Dados do Usuário dos Serviços de API do Google](https://developers.google.com/terms/api-services-user-data-policy),
incluindo os requisitos de Uso Limitado.

## Compartilhamento
Os dados não são vendidos nem compartilhados com terceiros. Ficam no banco de
dados do sistema e no Google Drive da empresa, acessíveis só a usuários
autorizados, e são enviados a órgãos públicos apenas quando a lei exige
(eSocial, FGTS etc.).

## Seus direitos
Funcionários podem pedir acesso, correção ou informações sobre seus dados ao RH
da empresa, conforme a Lei Geral de Proteção de Dados (Lei 13.709/2018).

## Contato
{CONTATO}
"""


def processar_privacidade_se_presente() -> bool:
    """Se a URL tiver ?privacidade, mostra a política (sem login) e para."""
    import streamlit as st

    if "privacidade" not in st.query_params:
        return False
    st.markdown(TEXTO)
    st.stop()
    return True
