# -*- coding: utf-8 -*-
"""
modo_demo.py — abre o sistema inteiro (RH + Estoque de Peças + Insumos) com dados de exemplo.

Use pelo "testar (modo demonstracao).bat" ou:  python modo_demo.py
Login: admin / demo123 (administrador) ou operador / demo123.

Nada é gravado no banco de verdade:
  • roda numa CÓPIA do programa em pasta temporária, com bancos novos (os .db do
    programa, uploads e backups não são copiados);
  • o secrets.toml da cópia não tem credencial nenhuma e o Streamlit só lê ele
    (--secrets.files); as variáveis TURSO_*/DATABASE_URL são removidas;
  • KITAGAWA_DEMO=1 faz RH, Estoque de Peças e Insumos recusarem banco remoto
    mesmo que alguma credencial apareça.
Abre na porta 8502 (o sistema de verdade usa a 8501).
"""
from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PORTA = 8502
SENHA = "demo123"
MARCA = ".kitagawa_demo"  # só existe nas cópias de demonstração

_PADROES = shutil.ignore_patterns(
    "venv", "_internal", "__pycache__", "backups", "uploads", "logs", "exports",
    "cache_imagens", "build", "dist", "tests",
    "*.db", "*.db-wal", "*.db-shm", "*.db-journal", "*.exe", "*.zip", "*.env",
    "token*.json", "credentials*.json", "client_secret*.json", "service_account*.json",
)


def _IGNORAR(pasta, nomes):
    # pastas/arquivos ocultos (.git, .streamlit com o secrets real, .claude...) nunca vão para a cópia
    return set(_PADROES(pasta, nomes)) | {n for n in nomes if n.startswith(".")}
_VARS_BANCO = ("TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN", "DATABASE_URL", "KITAGAWA_DB", "KITAGAWA_DB_LOCAL")


def _ambiente() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in _VARS_BANCO}
    env.update(KITAGAWA_DEMO="1", PYTHONIOENCODING="utf-8")
    return env


def preparar() -> Path:
    """Cria a cópia de demonstração numa pasta temporária nova e apaga as antigas."""
    for antiga in Path(tempfile.gettempdir()).glob("kitagawa_demo_*"):
        if (antiga / MARCA).exists():
            shutil.rmtree(antiga, ignore_errors=True)  # pode estar em uso por outra demo aberta
    pasta = Path(tempfile.mkdtemp(prefix="kitagawa_demo_"))
    shutil.copytree(RAIZ, pasta, ignore=_IGNORAR, dirs_exist_ok=True)
    (pasta / MARCA).write_text("cópia do modo demonstração — pode apagar\n", encoding="utf-8")

    from cryptography.fernet import Fernet
    pasta_st = pasta / ".streamlit"
    pasta_st.mkdir()
    if (RAIZ / ".streamlit" / "config.toml").exists():
        shutil.copy2(RAIZ / ".streamlit" / "config.toml", pasta_st / "config.toml")
    (pasta_st / "secrets.toml").write_text(
        "# modo demonstração: nenhuma credencial de banco ou serviço externo\n"
        f'KITAGAWA_SECRET = "{secrets.token_urlsafe(48)}"\n'
        f'KITAGAWA_FERNET_KEY = "{Fernet.generate_key().decode()}"\n',
        encoding="utf-8",
    )
    return pasta


# ─── Dados de exemplo ─────────────────────────────────────────────────────────

FUNCIONARIOS = [
    # nome, cargo, salário, equipe, escala, meses de casa, nascimento (mês, dia)
    ("ANA PAULA FERREIRA",   "Auxiliar Administrativo", 2300.0, "ADMINISTRAÇÃO", "5X2",   40, (3, 14)),
    ("BRUNO ALVES COSTA",    "Tratorista",              2900.0, "CAMPO",         "5X2",   28, (7, 2)),
    ("CARLOS EDUARDO LIMA",  "Operador de Máquinas",    3100.0, "CAMPO",         "5X2",   55, (11, 21)),
    ("DANIELA ROCHA",        "Técnica Agrícola",        3800.0, "CAMPO",         "5X2",   19, (1, 9)),
    ("EDSON PEREIRA",        "Mecânico",                3400.0, "OFICINA",       "5X2",   70, (5, 30)),
    ("FERNANDA GOMES",       "Encarregada de Campo",    4200.0, "CAMPO",         "5X2",   96, (9, 17)),
    ("GABRIEL SANTOS",       "Motorista",               2800.0, "TRANSPORTE",    "12X36", 14, (2, 25)),
    ("HELENA MARTINS",       "Serviços Gerais",         1900.0, "APOIO",         "5X2",   9,  (8, 8)),
    ("IGOR NUNES",           "Tratorista",              2900.0, "CAMPO",         "5X2",   1,  (12, 3)),
    ("JULIANA RIBEIRO",      "Almoxarife",              2600.0, "OFICINA",       "5X2",   33, (6, 12)),
    ("LUCAS OLIVEIRA",       "Vigia",                   2100.0, "APOIO",         "12X36", 22, (4, 19)),
    ("MARCOS VIEIRA",        "Operador de Máquinas",    3100.0, "CAMPO",         "5X2",   48, (10, 27)),
]
DESLIGADO = ("PATRICIA SOUZA", "Auxiliar de Campo", 1900.0, "CAMPO", "5X2", 12, (3, 3))


def _cpf_exemplo(i: int) -> str:
    """CPF fictício mas válido (dígitos verificadores certos) — o PIN do Portal confere os 4 últimos."""
    base = [int(c) for c in f"{(123456780 + i * 1117) % 10**9:09d}"]
    for peso in (10, 11):
        resto = sum(d * (peso - k) for k, d in enumerate(base)) % 11
        base.append(0 if resto < 2 else 11 - resto)
    return "".join(map(str, base))


def _popular_rh() -> None:
    sys.path[:0] = [str(RAIZ), str(RAIZ / "utils")]
    from utils.db import init_db, migrar_banco, get_connection
    from utils.migrations import inicializar_banco_otimizado
    from utils.db_registros import inserir_registro
    from utils.db_config import set_configuracao

    init_db(); migrar_banco(); inicializar_banco_otimizado()
    # tabelas que os próprios módulos criam ao abrir a tela
    from utils.epi_db import _criar_tabelas as _criar_epi
    from utils.ocorrencias_db import _criar_tabela as _criar_ocorrencias
    _criar_epi(); _criar_ocorrencias()
    import utils.auth_core as auth  # depois do init: ao importar já lê a tabela configuracoes
    hoje = date.today()
    agora = datetime.now().isoformat()

    auth._criar_tabela_usuarios()
    auth.criar_usuario("admin", SENHA, "gestor")
    auth.criar_usuario("operador", SENHA, "operador")
    with auth._conn() as c:
        c.execute("UPDATE usuarios_sistema SET perfil='admin' WHERE usuario='admin'")

    set_configuracao("wizard_concluido", "1")
    set_configuracao("empresa_nome", "Fazenda Exemplo Ltda (demonstração)")

    from utils.cpf_cripto import cifrar_cpf
    with get_connection() as conn:
        for i, (nome, cargo, sal, equipe, escala, meses, (mes_n, dia_n)) in enumerate(FUNCIONARIOS + [DESLIGADO]):
            adm = hoje - timedelta(days=meses * 30 + 3)
            desligado = nome == DESLIGADO[0]
            conn.execute(
                """INSERT INTO funcionarios (nome, cargo, funcao, salario_base, carga_horaria, turno, equipe,
                       tipo_escala, escala, data_admissao, data_inicio_escala, status, matricula, tipo_contrato,
                       data_nascimento, horario_trabalho, telefone, data_fim_experiencia, data_demissao,
                       created_at, updated_at, cpf)
                   VALUES (?, ?, ?, ?, '44h', 'T.A', ?, ?, '5x2', ?, ?, ?, ?, 'CLT', ?, '07:00 as 17:00', ?, ?, ?, ?, ?, ?)""",
                (nome, cargo, cargo, sal, equipe, escala, adm.isoformat(), adm.isoformat(),
                 "Demitido" if desligado else "Ativo", f"{1001 + i}", f"{1975 + i * 2}-{mes_n:02d}-{dia_n:02d}",
                 f"(34) 9{9100 + i:04d}-{1000 + i * 7:04d}",
                 (adm + timedelta(days=90)).isoformat() if meses < 3 else None,
                 (hoje - timedelta(days=20)).isoformat() if desligado else None, agora, agora,
                 cifrar_cpf(_cpf_exemplo(i))),
            )

        # Afastamentos e férias (dias sem ponto)
        ferias_atual = ("FERNANDA GOMES", hoje - timedelta(days=5), hoje + timedelta(days=9))
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, observacao, aprovado_por, periodo_numero) "
            "VALUES (?, ?, ?, 'Férias anuais', 'admin', 1)",
            (ferias_atual[0], ferias_atual[1].isoformat(), ferias_atual[2].isoformat()))
        conn.execute(
            "INSERT INTO ferias (nome_funcionario, data_inicio, data_fim, observacao, aprovado_por, periodo_numero) "
            "VALUES ('EDSON PEREIRA', ?, ?, 'Programadas', 'admin', 1)",
            ((hoje + timedelta(days=40)).isoformat(), (hoje + timedelta(days=69)).isoformat()))
        atestados = [("BRUNO ALVES COSTA", hoje - timedelta(days=12), 2, "J11.1", "Influenza"),
                     ("HELENA MARTINS", hoje - timedelta(days=3), 1, "K08.8", "Dor de dente")]
        for nome, ini, dias, cid, desc in atestados:
            conn.execute(
                "INSERT INTO atestados (nome_funcionario, data_inicio, data_fim, dias, cid, descricao_cid, medico, "
                "crm, tipo, observacao) VALUES (?, ?, ?, ?, ?, ?, 'Dra. Exemplo', 'CRM-MG 00000', 'Médico', '')",
                (nome, ini.isoformat(), (ini + timedelta(days=dias - 1)).isoformat(), dias, cid, desc))

        # Ponto dos últimos 30 dias (dias úteis), com algumas horas extras
        fora = {(ferias_atual[0], ferias_atual[1] + timedelta(days=d))
                for d in range((ferias_atual[2] - ferias_atual[1]).days + 1)}
        fora |= {(n, ini + timedelta(days=d)) for n, ini, dias, *_ in atestados for d in range(dias)}
        for i, (nome, *_rest) in enumerate(FUNCIONARIOS):
            for d in range(30, 0, -1):
                dia = hoje - timedelta(days=d)
                if dia.weekday() >= 5 or (nome, dia) in fora:
                    continue
                atraso = (i * 3 + d) % 11
                extra = [0, 0, 0, 0, 30, 0, 90, 0, 0, 60][(i + d) % 10]
                ent = datetime.combine(dia, datetime.min.time()).replace(hour=7, minute=atraso)
                # jornada de 8h48 + 1h de almoço; atrasos descontam, extras viram crédito no banco de horas
                sai = ent.replace(minute=0) + timedelta(hours=9, minutes=48 + extra)
                total = round(((sai - ent).total_seconds() / 3600) - 1.0, 2)
                inserir_registro(conn, {
                    "nome": nome, "data": dia.isoformat(), "entrada": ent.strftime("%H:%M"),
                    "saida": sai.strftime("%H:%M"), "almoco_ida": "11:00", "almoco_retorno": "12:00",
                    "intervalo": 1.0, "normal": min(total, 8.8), "extra_50": round(max(0.0, total - 8.8), 2),
                    "extra_100": 0.0, "adicional_noturno": 0.0, "total_horas": total,
                })
                if total > 8.8:
                    conn.execute(
                        "INSERT INTO banco_horas (nome_funcionario, data, tipo, horas, origem, descricao) "
                        "VALUES (?, ?, 'CREDITO', ?, 'EXTRA_PONTO', 'Hora extra do ponto')",
                        (nome, dia.isoformat(), round(total - 8.8, 2)))

        # Treinamentos: alguns válidos, um vencendo e um vencido (aparecem nos alertas)
        cursos = [("BRUNO ALVES COSTA", "NR-31", "Segurança no Trabalho Rural", 400, 24),
                  ("CARLOS EDUARDO LIMA", "NR-31", "Segurança no Trabalho Rural", 700, 24),
                  ("EDSON PEREIRA", "NR-12", "Segurança em Máquinas", 350, 12),
                  ("MARCOS VIEIRA", "NR-31", "Segurança no Trabalho Rural", 715, 24),
                  ("GABRIEL SANTOS", "NR-35", "Trabalho em Altura", 60, 24)]
        for nome, cod, curso, dias_atras, validade in cursos:
            real = hoje - timedelta(days=dias_atras)
            conn.execute(
                "INSERT INTO cursos_nr (nome_funcionario, nr_codigo, nr_nome, data_realizacao, data_vencimento, "
                "validade_meses, instrutor, carga_horaria, certificado_num, instituicao, ativo, tipo_treinamento) "
                "VALUES (?, ?, ?, ?, ?, ?, 'Instrutor Exemplo', 8, ?, 'Centro de Treinamento Exemplo', 1, 'NR')",
                (nome, cod, curso, real.isoformat(), (real + timedelta(days=validade * 30)).isoformat(),
                 validade, f"CERT-{cod}-{dias_atras}"))

        # EPIs e entregas
        epis = [("Botina de segurança", "Calçado", 12, 5), ("Luva de vaqueta", "Luva", 30, 10),
                ("Protetor auricular", "Auditivo", 4, 10), ("Óculos de proteção", "Visual", 15, 5)]
        ids_epi = []
        for k, (nome_epi, tipo, estoque, minimo) in enumerate(epis):
            cur = conn.execute(
                "INSERT INTO epis (nome, tipo, ca_numero, ca_validade, estoque, estoque_minimo, ativo) "
                "VALUES (?, ?, ?, ?, ?, ?, 1)",
                (nome_epi, tipo, f"{30000 + k * 1111}", (hoje + timedelta(days=200 - k * 90)).isoformat(),
                 estoque, minimo))
            ids_epi.append(cur.lastrowid)
        for i, (nome, *_rest) in enumerate(FUNCIONARIOS[:8]):
            entrega = hoje - timedelta(days=20 + i * 15)
            conn.execute(
                "INSERT INTO entrega_epi (funcionario, epi_id, tamanho, quantidade, data_entrega, data_validade, "
                "devolvido, responsavel) VALUES (?, ?, ?, 1, ?, ?, 0, 'admin')",
                (nome, ids_epi[i % len(ids_epi)], ["40", "M", "U", "U"][i % 4], entrega.isoformat(),
                 (entrega + timedelta(days=180)).isoformat()))

        # Ocorrências
        for nome, tipo, dias_atras, desc in [
                ("IGOR NUNES", "Atraso Recorrente", 6, "Três atrasos na mesma semana."),
                ("DANIELA ROCHA", "Elogio / Reconhecimento", 15, "Organizou o treinamento de NR-31 da equipe."),
        ]:
            conn.execute(
                "INSERT INTO ocorrencias (nome_funcionario, data_ocorrencia, tipo, gravidade, descricao, "
                "providencia, responsavel, status) VALUES (?, ?, ?, ?, ?, '', 'admin', 'Ativo')",
                (nome, (hoje - timedelta(days=dias_atras)).isoformat(), tipo,
                 "Baixa" if tipo == "Atraso Recorrente" else "—", desc))


def _popular_insumos() -> None:
    """Dados de exemplo do módulo (modulos/insumos/dados_exemplo.py: produtos, fazendas, 8 meses de movimentos)."""
    os.environ["KITAGAWA_DB"] = str(RAIZ / "modulos" / "insumos" / "kitagawa_insumos.db")
    sys.path.insert(0, str(RAIZ))
    import importlib
    import pkgutil
    import modulos.insumos as pacote
    for info in pkgutil.iter_modules(pacote.__path__):  # o arquivo usa "import db", "import auth"
        if not info.ispkg:
            sys.modules[info.name] = importlib.import_module(f"modulos.insumos.{info.name}")
    sys.modules["db"].iniciar()
    import dados_exemplo
    dados_exemplo._popular()


def popular() -> None:
    """Roda DENTRO da cópia (chamado por abrir()). Recusa rodar fora de uma cópia de demonstração."""
    if not (RAIZ / MARCA).exists() or os.environ.get("KITAGAWA_DEMO") != "1":
        sys.exit("Recusado: --popular só roda na cópia de demonstração criada pelo modo_demo.py.")
    _popular_rh()
    _popular_insumos()
    # O Estoque de Peças preenche sozinho um banco novo com dados de demonstração (banco_estrutura.py).


def abrir(navegador: bool = True) -> subprocess.Popen:
    pasta = preparar()
    print(f"Cópia de demonstração: {pasta}")
    print("Criando dados de exemplo...")
    subprocess.run([sys.executable, str(pasta / "modo_demo.py"), "--popular"], cwd=pasta, env=_ambiente(),
                   check=True, stdout=subprocess.DEVNULL)
    print(f"Abrindo http://localhost:{PORTA}  —  login admin / {SENHA}  (Ctrl+C para fechar)")
    srv = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(pasta / "app.py"),
         "--server.port", str(PORTA), "--server.headless", "true",
         "--secrets.files", str(pasta / ".streamlit" / "secrets.toml")],
        cwd=pasta, env=_ambiente(),
    )
    if navegador:
        time.sleep(6)
        webbrowser.open(f"http://localhost:{PORTA}")
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--popular", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--sem-navegador", action="store_true", help="não abre o navegador")
    args = ap.parse_args()
    if args.popular:
        popular()
    else:
        processo = abrir(navegador=not args.sem_navegador)
        try:
            processo.wait()
        except KeyboardInterrupt:
            processo.terminate()
