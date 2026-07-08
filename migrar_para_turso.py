#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
migrar_para_turso.py — Sobe o banco local para o Turso (libSQL) uma vez.

Por que existe
--------------
No Streamlit Cloud, sem Turso configurado o app usa um disco EFÊMERO: todo
reinício reseta o banco para o `.db` do repositório e perde tudo que foi
lançado (funcionários, ponto, demissões...). Configurando o Turso, o banco
passa a ser persistente na nuvem. Este script leva os dados atuais do seu
`ponto_funcionarios.db` local para o Turso, para ele NÃO começar vazio.

O que faz
---------
1. Abre o banco local em modo SOMENTE-LEITURA (não altera o seu arquivo).
2. Conecta no Turso com a URL + token.
3. Recria o schema (tabelas, índices, triggers, views) e copia todas as linhas.
4. Confere as contagens origem x destino no final.

Segurança
---------
- Por padrão, RECUSA rodar se o Turso já tiver dados na tabela `funcionarios`
  (evita sobrescrever um banco de nuvem que já esteja em uso). Use --force para
  substituir mesmo assim (DROP + recria + copia).
- Nunca escreve no arquivo local (abertura read-only).

Uso
---
    # credenciais por argumento:
    python migrar_para_turso.py --url "libsql://SEU-BANCO.turso.io" --token "SEU_TOKEN"

    # ou por variável de ambiente:
    #   Windows PowerShell:
    #     $env:TURSO_DATABASE_URL="libsql://..."; $env:TURSO_AUTH_TOKEN="..."
    #   depois:
    python migrar_para_turso.py

    # ver o que faria, sem escrever nada:
    python migrar_para_turso.py --url ... --token ... --dry-run

    # sobrescrever um Turso que já tem dados:
    python migrar_para_turso.py --url ... --token ... --force

Requisitos
----------
    pip install libsql        (já está no requirements.txt do projeto)
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from typing import Any, Iterable

LOTE = 500  # linhas por INSERT em lote


def _log(msg: str = "") -> None:
    print(msg, flush=True)


def _abrir_local_ro(caminho: str) -> sqlite3.Connection:
    """Abre o banco local em modo somente-leitura (não altera o arquivo)."""
    if not os.path.exists(caminho):
        _log(f"❌ Banco local não encontrado: {caminho}")
        sys.exit(2)
    uri = f"file:{os.path.abspath(caminho).replace(os.sep, '/')}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=30)


def _conectar_turso(url: str, token: str):
    try:
        import libsql  # type: ignore
    except ImportError:
        _log("❌ Pacote 'libsql' não instalado. Rode: pip install libsql")
        sys.exit(2)
    try:
        return libsql.connect(url, auth_token=token)
    except Exception as e:
        _log(f"❌ Não foi possível conectar no Turso: {e}")
        sys.exit(2)


def _objetos_schema(local: sqlite3.Connection) -> dict[str, list[tuple[str, str]]]:
    """Retorna DDL do schema agrupado por tipo, ignorando objetos internos do SQLite."""
    grupos: dict[str, list[tuple[str, str]]] = {"table": [], "index": [], "trigger": [], "view": []}
    for tipo, nome, sql in local.execute(
        "SELECT type, name, sql FROM sqlite_master "
        "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
        "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' THEN 1 "
        "WHEN 'trigger' THEN 2 ELSE 3 END, name"
    ).fetchall():
        if tipo in grupos:
            grupos[tipo].append((nome, sql))
    return grupos


def _contar(conn, tabela: str) -> int:
    try:
        cur = conn.execute(f'SELECT COUNT(*) FROM "{tabela}"')
        row = cur.fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


def _executemany(turso, sql: str, linhas: list[tuple]) -> None:
    """executemany com fallback para loop (compat. libsql)."""
    try:
        turso.executemany(sql, linhas)
    except Exception:
        for ln in linhas:
            turso.execute(sql, ln)


def _copiar_tabela(local: sqlite3.Connection, turso, tabela: str, dry: bool) -> tuple[int, int]:
    """Copia todas as linhas de `tabela`. Retorna (origem, copiadas)."""
    cols = [r[1] for r in local.execute(f'PRAGMA table_info("{tabela}")').fetchall()]
    if not cols:
        return 0, 0
    placeholders = ",".join("?" for _ in cols)
    col_list = ",".join(f'"{c}"' for c in cols)
    insert = f'INSERT INTO "{tabela}" ({col_list}) VALUES ({placeholders})'

    total_origem = _contar(local, tabela)
    if dry:
        return total_origem, 0

    copiadas = 0
    cur = local.execute(f'SELECT {col_list} FROM "{tabela}"')
    lote: list[tuple] = []
    for row in cur:
        lote.append(tuple(row))
        if len(lote) >= LOTE:
            _executemany(turso, insert, lote)
            copiadas += len(lote)
            lote.clear()
    if lote:
        _executemany(turso, insert, lote)
        copiadas += len(lote)
    return total_origem, copiadas


def main() -> int:
    ap = argparse.ArgumentParser(description="Migra o banco local para o Turso (libSQL).")
    ap.add_argument("--db", default="ponto_funcionarios.db", help="Banco local (padrão: ponto_funcionarios.db)")
    ap.add_argument("--url", default=os.environ.get("TURSO_DATABASE_URL", ""), help="URL do Turso (ou env TURSO_DATABASE_URL)")
    ap.add_argument("--token", default=os.environ.get("TURSO_AUTH_TOKEN", ""), help="Token do Turso (ou env TURSO_AUTH_TOKEN)")
    ap.add_argument("--dry-run", action="store_true", help="Mostra o que faria, sem escrever no Turso")
    ap.add_argument("--force", action="store_true", help="Sobrescreve tabelas que já têm dados no Turso (DROP + recria)")
    args = ap.parse_args()

    if not args.url or not args.token:
        _log("❌ Faltam credenciais. Passe --url e --token, ou defina TURSO_DATABASE_URL e TURSO_AUTH_TOKEN.")
        return 2

    _log("=" * 60)
    _log(f"  Banco local : {os.path.abspath(args.db)}")
    _log(f"  Destino     : {args.url}")
    _log(f"  Modo        : {'DRY-RUN (nada será escrito)' if args.dry_run else ('FORCE (sobrescreve)' if args.force else 'normal')}")
    _log("=" * 60)

    local = _abrir_local_ro(args.db)
    turso = _conectar_turso(args.url, args.token)

    schema = _objetos_schema(local)
    tabelas = [nome for nome, _ in schema["table"]]

    # ── Trava de segurança: Turso já em uso? ──────────────────────────────
    if not args.dry_run and not args.force:
        ja_tem = _contar(turso, "funcionarios")
        if ja_tem > 0:
            _log(f"\n⚠️  O Turso JÁ tem {ja_tem} funcionário(s). Abortando para não sobrescrever.")
            _log("    Se tem certeza que quer substituir pelos dados locais, rode com --force.")
            return 1

    # ── 1. Schema (tabelas) ───────────────────────────────────────────────
    _log(f"\n[1/3] Criando schema ({len(tabelas)} tabelas)...")
    for nome, sql in schema["table"]:
        if args.dry_run:
            continue
        if args.force:
            try:
                turso.execute(f'DROP TABLE IF EXISTS "{nome}"')
            except Exception as e:
                _log(f"   aviso: DROP {nome}: {e}")
        try:
            turso.execute(sql)
        except Exception as e:
            _log(f"   aviso: CREATE {nome}: {e}")

    # ── 2. Dados ──────────────────────────────────────────────────────────
    _log(f"\n[2/3] Copiando dados...")
    total = 0
    for tabela in tabelas:
        origem, copiadas = _copiar_tabela(local, turso, tabela, args.dry_run)
        total += copiadas
        marca = "→" if args.dry_run else "✓"
        _log(f"   {marca} {tabela:<28} origem={origem:>7}  copiadas={copiadas:>7}")
    if not args.dry_run:
        turso.commit()

    # ── 3. Índices / triggers / views ─────────────────────────────────────
    _log(f"\n[3/3] Índices, triggers e views...")
    for tipo in ("index", "trigger", "view"):
        for nome, sql in schema[tipo]:
            if args.dry_run:
                continue
            try:
                turso.execute(sql)
            except Exception:
                pass  # já existir / dependência ausente é tolerável
    if not args.dry_run:
        turso.commit()

    # ── Verificação final ─────────────────────────────────────────────────
    _log("\n" + "=" * 60)
    if args.dry_run:
        _log("  DRY-RUN concluído — nada foi escrito no Turso.")
    else:
        _log("  Verificação (origem local x destino Turso):")
        divergencias = 0
        for tabela in tabelas:
            o = _contar(local, tabela)
            d = _contar(turso, tabela)
            ok = "OK" if o == d else "*** DIVERGENTE ***"
            if o != d:
                divergencias += 1
            _log(f"     {tabela:<28} local={o:>7}  turso={d:>7}   {ok}")
        _log("=" * 60)
        if divergencias:
            _log(f"  ⚠️  {divergencias} tabela(s) com contagem divergente — revise acima.")
            return 1
        _log(f"  ✅ Migração concluída. {total} linhas no Turso, tudo conferido.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
