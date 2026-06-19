#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
reset_usuario.py — Script de emergência para redefinir senha de usuário.

Uso:
    python reset_usuario.py                        # diagnóstico (sem alterar)
    python reset_usuario.py --usuario franciny     # redefine para senha igual ao usuário
    python reset_usuario.py --usuario franciny --senha NovaSenha123

Aviso: execute apenas em ambiente de manutenção controlado.
"""
import argparse
import getpass
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.auth import (
    _buscar_usuario,
    _criar_tabela_usuarios,
    _get_db_path,
    _get_users_db_path,
    _hash_senha,
    _verificar_senha,
    criar_usuario,
)


def _diagnostico() -> None:
    print("=== DIAGNÓSTICO DE USUÁRIOS ===")
    print(f"Banco usuários : {_get_users_db_path()}")
    print(f"Banco principal: {_get_db_path()}")
    _criar_tabela_usuarios()
    conn = sqlite3.connect(_get_users_db_path())
    rows = conn.execute(
        "SELECT id, usuario, nivel, ativo FROM usuarios_sistema ORDER BY id"
    ).fetchall()
    conn.close()
    print(f"\nUsuários no banco: {len(rows)}")
    for r in rows:
        status = "✅ ativo" if r[3] else "❌ inativo"
        print(f"  id={r[0]:>3}  usuario={r[1]:<20}  nivel={r[2]:<10}  {status}")


def _redefinir(usuario: str, nova_senha: str) -> None:
    _criar_tabela_usuarios()
    h, s = _hash_senha(nova_senha)
    conn = sqlite3.connect(_get_users_db_path())
    alterados = conn.execute(
        "UPDATE usuarios_sistema SET hash_senha=?, salt=?, ativo=1 WHERE LOWER(usuario)=LOWER(?)",
        (h, s, usuario),
    ).rowcount
    conn.commit()
    conn.close()

    if alterados == 0:
        print(f"Usuário '{usuario}' não encontrado — criando como gestor...")
        ok, msg = criar_usuario(usuario, nova_senha, "gestor")
        print(msg)
    else:
        print(f"✅ Senha de '{usuario}' redefinida com sucesso.")

    # Verificação
    u = _buscar_usuario(usuario)
    if u and _verificar_senha(nova_senha, u["hash"], u["salt"]):
        print("✅ Verificação de login OK.")
    else:
        print("❌ Verificação falhou — verifique os logs.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Redefinição de senha de emergência — Sistema Kitagawa")
    parser.add_argument("--usuario", "-u", help="Nome do usuário a redefinir")
    parser.add_argument("--senha", "-s", help="Nova senha (se omitida, será solicitada interativamente)")
    parser.add_argument("--diagnostico", "-d", action="store_true", help="Apenas exibe diagnóstico, sem alterar")
    args = parser.parse_args()

    _diagnostico()

    if args.diagnostico or not args.usuario:
        return

    nova_senha = args.senha
    if not nova_senha:
        nova_senha = getpass.getpass(f"Nova senha para '{args.usuario}': ")
        confirmacao = getpass.getpass("Confirme a senha: ")
        if nova_senha != confirmacao:
            print("❌ Senhas não conferem. Abortando.")
            sys.exit(1)

    if len(nova_senha) < 4:
        print("❌ Senha muito curta (mínimo 4 caracteres). Abortando.")
        sys.exit(1)

    _redefinir(args.usuario, nova_senha)


if __name__ == "__main__":
    main()
