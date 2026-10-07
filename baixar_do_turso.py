#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
baixar_do_turso.py — baixa o banco do Turso para um arquivo .db local (backup).

Por que existe
--------------
Rodando na nuvem, os dados vivem no Turso — o `backup.py` do app (que copia o
arquivo local) NAO protege esses dados. Este script faz o inverso da migracao:
le TUDO do Turso e grava num arquivo SQLite local com data no nome, que voce
pode guardar ou subir pro Drive. E um backup restauravel, sob seu controle.

O que faz
---------
1. Conecta no Turso (somente leitura).
2. Cria um arquivo novo: backups/backup_turso_AAAAMMDD_HHMMSS.db
3. Recria o schema (tabelas, indices, triggers, views) e copia todas as linhas.
4. Confere as contagens Turso x arquivo no final.

Uso
---
    python baixar_do_turso.py --url "libsql://..." --token "..."
    (ou via env TURSO_DATABASE_URL / TURSO_AUTH_TOKEN)

Restaurar depois: e so usar o .db gerado como ponto_funcionarios.db, ou
re-subir pro Turso com migrar_para_turso.py --force apontando --db para ele.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from datetime import datetime

MAX_TENTATIVAS = 6  # retentativas de leitura por tabela (stream do Turso pode cair)


def log(m=""):
    print(m, flush=True)


def conectar_turso(url, token):
    import libsql
    return libsql.connect(url, auth_token=token)


def objetos_schema(turso):
    grupos = {"table": [], "index": [], "trigger": [], "view": []}
    for tipo, nome, sql in turso.execute(
        "SELECT type, name, sql FROM sqlite_master "
        "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
        "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' THEN 1 "
        "WHEN 'trigger' THEN 2 ELSE 3 END, name"
    ).fetchall():
        if tipo in grupos:
            grupos[tipo].append((nome, sql))
    return grupos


def contar_turso(turso, tabela):
    try:
        return int(turso.execute(f'SELECT COUNT(*) FROM "{tabela}"').fetchone()[0])
    except Exception:
        return 0


def ler_tabela(turso, tabela):
    """Le todas as linhas da tabela no Turso (com retry em queda de stream)."""
    cols = [r[1] for r in turso.execute(f'PRAGMA table_info("{tabela}")').fetchall()]
    if not cols:
        return [], []
    col_list = ",".join(f'"{c}"' for c in cols)
    ult = None
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            rows = turso.execute(f'SELECT {col_list} FROM "{tabela}"').fetchall()
            return cols, [tuple(r) for r in rows]
        except Exception as e:
            ult = e
            if tentativa == MAX_TENTATIVAS:
                raise
            log(f"      ! {tabela}: leitura caiu (tentativa {tentativa}), reconectando... [{str(e)[:50]}]")
            time.sleep(1.0)
    raise ult


def main():
    ap = argparse.ArgumentParser(description="Baixa o banco do Turso para um .db local.")
    ap.add_argument("--url", default=os.environ.get("TURSO_DATABASE_URL", ""))
    ap.add_argument("--token", default=os.environ.get("TURSO_AUTH_TOKEN", ""))
    ap.add_argument("--saida", default="", help="Caminho do .db de saida (padrao: backups/backup_turso_DATA.db)")
    args = ap.parse_args()

    if not args.url or not args.token:
        log("ERRO: faltam --url e --token (ou env TURSO_DATABASE_URL / TURSO_AUTH_TOKEN).")
        return 2

    saida = args.saida
    if not saida:
        os.makedirs("backups", exist_ok=True)
        carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
        saida = os.path.join("backups", f"backup_turso_{carimbo}.db")
    if os.path.exists(saida):
        log(f"ERRO: arquivo de saida ja existe: {saida}")
        return 2

    log("=" * 60)
    log(f"  Origem : {args.url}")
    log(f"  Saida  : {os.path.abspath(saida)}")
    log("=" * 60)

    turso = conectar_turso(args.url, args.token)
    total, _divergentes, duracao = copiar_para_arquivo(turso, saida)

    log("\n" + "=" * 60)
    log(f"  Tempo: {duracao:.1f}s | linhas baixadas: {total}")
    log(f"  Backup salvo em: {os.path.abspath(saida)}")
    log("  OK — guarde este arquivo (e/ou suba pro Google Drive).")
    return 0


def copiar_para_arquivo(turso, saida, log=log):
    """Copia schema + dados de `turso` para um SQLite novo em `saida`.

    Retorna (linhas_copiadas, tabelas_divergentes, segundos).
    Usado por main() e pelo backup automático do app (utils/backup_turso.py).
    """
    local = sqlite3.connect(saida)
    divergentes = []
    schema = objetos_schema(turso)
    tabelas = [n for n, _ in schema["table"]]

    t0 = time.time()
    log(f"\n[1/3] Criando schema ({len(tabelas)} tabelas)...")
    for nome, sql in schema["table"]:
        try:
            local.execute(sql)
        except Exception as e:
            log(f"   aviso CREATE {nome}: {e}")
    local.commit()

    log(f"\n[2/3] Baixando dados...")
    total = 0
    for tabela in tabelas:
        n_turso = contar_turso(turso, tabela)
        cols, rows = ler_tabela(turso, tabela)
        if rows:
            ph = ",".join("?" for _ in cols)
            cl = ",".join(f'"{c}"' for c in cols)
            local.executemany(f'INSERT INTO "{tabela}" ({cl}) VALUES ({ph})', rows)
            local.commit()
        total += len(rows)
        if n_turso or rows:
            marca = "OK" if len(rows) == n_turso else "*** DIVERGE ***"
            if len(rows) != n_turso:
                divergentes.append(tabela)
            log(f"   {marca} {tabela:<26} turso={n_turso:>6}  baixadas={len(rows):>6}")

    log(f"\n[3/3] Indices, triggers e views...")
    for tipo in ("index", "trigger", "view"):
        for nome, sql in schema[tipo]:
            try:
                local.execute(sql)
            except Exception:
                pass
    local.commit()
    local.close()
    return total, divergentes, time.time() - t0


if __name__ == "__main__":
    sys.exit(main())
