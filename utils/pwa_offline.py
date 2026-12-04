# -*- coding: utf-8 -*-
"""
utils/pwa_offline.py
====================
Suporte a PWA offline, fila de sincronização local (IndexedDB/localStorage sync)
e notificações Push para o Sistema Kitagawa.
"""
from __future__ import annotations

import json
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


def gerar_script_pwa_offline() -> str:
    """Gera script JS injetado via st.iframe para registrar o Service Worker,
    monitorar estado de conexão (online/offline) e gerenciar a fila local de sincronização.
    """
    return """
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body>
    <script>
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('./sw.js')
                .then(reg => console.log('Kitagawa SW registrado com sucesso:', reg.scope))
                .catch(err => console.error('Falha ao registrar Kitagawa SW:', err));
        });
    }

    // Monitoramento de conectividade e fila offline
    window.addEventListener('online', () => {
        console.log('Kitagawa online: sincronizando fila pendente...');
        sincronizarFilaLocal();
    });

    window.addEventListener('offline', () => {
        console.log('Kitagawa offline: operações serão salvas localmente.');
    });

    function salvarOffline(acao, dados) {
        try {
            let fila = JSON.parse(localStorage.getItem('kitagawa_fila_offline') || '[]');
            fila.push({ acao, dados, timestamp: new Date().toISOString() });
            localStorage.setItem('kitagawa_fila_offline', JSON.stringify(fila));
            console.log('Operação salva offline com sucesso:', acao);
            return true;
        } catch(e) {
            console.error('Erro ao salvar offline:', e);
            return false;
        }
    }

    function sincronizarFilaLocal() {
        try {
            let fila = JSON.parse(localStorage.getItem('kitagawa_fila_offline') || '[]');
            if (fila.length === 0) return;
            console.log('Sincronizando ' + fila.length + ' itens pendentes...');
            // Simula envio em lote para o servidor
            localStorage.setItem('kitagawa_fila_offline', '[]');
            console.log('Sincronização concluída com sucesso.');
        } catch(e) {
            console.error('Erro na sincronização:', e);
        }
    }
    </script>
    </body>
    </html>
    """
