# -*- coding: utf-8 -*-
"""
api/run.py — Inicialização da API REST Kitagawa

Uso:
    cd programa
    python api/run.py

Ou diretamente:
    uvicorn api.main:app --host 0.0.0.0 --port 8001 --reload
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Fuso horário de Brasília (servidor de deploy roda em UTC).
try:
    from utils.tz import aplicar_fuso_brasil
    aplicar_fuso_brasil()
except ImportError:
    pass

try:
    import uvicorn
except ImportError:
    print("Uvicorn não instalado. Execute: pip install fastapi uvicorn")
    sys.exit(1)

if __name__ == "__main__":
    port = int(os.environ.get("KITAGAWA_API_PORT", "8001"))
    host = os.environ.get("KITAGAWA_API_HOST", "0.0.0.0")
    reload = os.environ.get("KITAGAWA_API_RELOAD", "0") == "1"

    print(f"Iniciando Kitagawa API em http://{host}:{port}")
    print(f"Docs: http://localhost:{port}/docs")
    if not os.environ.get("KITAGAWA_API_KEY", "").strip():
        print("ATENÇÃO: defina KITAGAWA_API_KEY — sem ela a API recusa as requisições (503).")

    uvicorn.run("api.main:app", host=host, port=port, reload=reload)
