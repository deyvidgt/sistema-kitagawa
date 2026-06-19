# hook_logging_early.py — Runtime hook PyInstaller (executado PRIMEIRO)
# Configura logging em disco antes de qualquer import.
# Garante que erros de boot sejam capturados no arquivo de log.

import sys
import os
import logging

def _setup_early_logging():
    try:
        # ── Localizar a pasta raiz correta ────────────────────────────────────
        # No --onefile: sys.executable = dist\KITAGAWA.exe
        # Os logs devem ficar ao lado do EXE, não em _MEIPASS (pasta temp)
        if getattr(sys, 'frozen', False):
            # Pasta onde o .exe está (não a pasta temp _MEIPASS)
            raiz = os.path.dirname(sys.executable)
        else:
            raiz = os.path.dirname(os.path.abspath(__file__))

        pasta_logs = os.path.join(raiz, 'logs')
        os.makedirs(pasta_logs, exist_ok=True)
        log_file = os.path.join(pasta_logs, 'kitagawa.log')

        # ── Configurar root logger ────────────────────────────────────────────
        root = logging.getLogger()
        if root.handlers:
            return  # já configurado — não duplica

        root.setLevel(logging.DEBUG)
        fmt = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        )

        # FileHandler rotativo
        try:
            from logging.handlers import RotatingFileHandler
            fh = RotatingFileHandler(
                log_file,
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding='utf-8',
            )
        except Exception:
            fh = logging.FileHandler(log_file, encoding='utf-8')

        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        root.addHandler(fh)

        # Console apenas em modo desenvolvimento
        if not getattr(sys, 'frozen', False):
            sh = logging.StreamHandler()
            sh.setLevel(logging.INFO)
            sh.setFormatter(fmt)
            root.addHandler(sh)

        logging.info('=' * 60)
        logging.info('KITAGAWA iniciando | frozen=%s | modo=%s',
                     getattr(sys, 'frozen', False),
                     os.environ.get('_KITAGAWA_MODO', 'launcher'))
        logging.info('Executavel: %s', sys.executable)
        logging.info('Log: %s', log_file)
        logging.info('Python: %s', sys.version.split()[0])

    except Exception as _e:
        # Último recurso: grava na pasta temp do Windows
        try:
            import tempfile
            with open(os.path.join(tempfile.gettempdir(), 'kitagawa_boot_error.txt'),
                      'w', encoding='utf-8') as f:
                f.write(f'Erro ao configurar logging: {_e}\n'
                        f'sys.executable: {sys.executable}\n')
        except Exception:
            pass


_setup_early_logging()
