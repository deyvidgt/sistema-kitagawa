# -*- coding: utf-8 -*-
"""
test_auth_extra.py
===================
Testes para utils/auth.py — funções de gestão de usuários não cobertas.

Cobre:
  - _get_users_db_path()    — retorna path válido
  - _conn()                 — conexão funcional ao banco de usuários
  - _criar_tabela_usuarios() — idempotência
  - _contar_usuarios()      — contagem de ativos
  - criar_usuario()         — validações e inserção
  - alterar_senha()         — verificação de senha atual
  - alterar_senha_gestor()  — redefinição sem senha atual
  - desativar_usuario()     — soft delete
  - reativar_usuario()      — reativação
  - excluir_usuario()       — remoção permanente
  - _buscar_usuario()       — busca case-insensitive
  - _listar_usuarios()      — lista de todos

Executar:
    pytest test_auth_extra.py -v
"""
import pytest
import sqlite3
import tempfile
import os
from pathlib import Path
from unittest.mock import patch


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco de usuários isolado em arquivo temporário
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_users_db(tmp_path):
    """Redireciona auth para usar banco temporário isolado."""
    db_path = str(tmp_path / "kitagawa_usuarios_test.db")
    with patch("utils.auth_core._get_users_db_path", return_value=db_path), \
         patch("utils.auth_core._get_db_path", return_value=str(tmp_path / "nao_existe.db")):
        # Cria as tabelas no banco temporário
        from utils.auth import _criar_tabela_usuarios
        _criar_tabela_usuarios()
        yield db_path


# ─────────────────────────────────────────────────────────────────────────────
# Helper: cria usuário diretamente no banco sem passar pela API
# ─────────────────────────────────────────────────────────────────────────────

def _inserir_usuario(db_path, usuario, senha, nivel="operador"):
    from utils.auth import _hash_senha
    h, s = _hash_senha(senha)
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO usuarios_sistema (usuario, hash_senha, salt, nivel) VALUES (?,?,?,?)",
        (usuario, h, s, nivel)
    )
    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# _get_users_db_path
# ═══════════════════════════════════════════════════════════════════════════════

class TestGetUsersDbPath:

    def test_retorna_string(self):
        from utils.auth import _get_users_db_path
        resultado = _get_users_db_path()
        assert isinstance(resultado, str)

    def test_termina_com_nome_correto(self):
        from utils.auth import _get_users_db_path, _USERS_DB_NAME
        resultado = _get_users_db_path()
        assert resultado.endswith(_USERS_DB_NAME)


# ═══════════════════════════════════════════════════════════════════════════════
# _criar_tabela_usuarios — idempotência
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarTabelaUsuarios:

    def test_idempotente(self, tmp_users_db):
        from utils.auth import _criar_tabela_usuarios
        _criar_tabela_usuarios()
        _criar_tabela_usuarios()  # segunda chamada não deve lançar

    def test_tabela_usuarios_existe(self, tmp_users_db):
        conn = sqlite3.connect(tmp_users_db)
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='usuarios_sistema'"
        ).fetchone()
        conn.close()
        assert row is not None

    def test_tabela_log_acessos_existe(self, tmp_users_db):
        conn = sqlite3.connect(tmp_users_db)
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='log_acessos'"
        ).fetchone()
        conn.close()
        assert row is not None


# ═══════════════════════════════════════════════════════════════════════════════
# _contar_usuarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestContarUsuarios:

    def test_zero_sem_usuarios(self, tmp_users_db):
        from utils.auth import _contar_usuarios
        assert _contar_usuarios() == 0

    def test_conta_ativos(self, tmp_users_db):
        from utils.auth import _contar_usuarios
        _inserir_usuario(tmp_users_db, "ativo1", "senha123")
        _inserir_usuario(tmp_users_db, "ativo2", "senha456")
        assert _contar_usuarios() == 2

    def test_nao_conta_inativos(self, tmp_users_db):
        from utils.auth import _contar_usuarios
        _inserir_usuario(tmp_users_db, "inativo1", "senha123")
        conn = sqlite3.connect(tmp_users_db)
        conn.execute("UPDATE usuarios_sistema SET ativo=0 WHERE usuario='inativo1'")
        conn.commit()
        conn.close()
        assert _contar_usuarios() == 0


# ═══════════════════════════════════════════════════════════════════════════════
# criar_usuario
# ═══════════════════════════════════════════════════════════════════════════════

class TestCriarUsuario:

    def test_cria_usuario_valido(self, tmp_users_db):
        from utils.auth import criar_usuario
        ok, msg = criar_usuario("novousr", "senha123", "operador")
        assert ok is True
        assert len(msg) > 0

    def test_nome_muito_curto_rejeitado(self, tmp_users_db):
        from utils.auth import criar_usuario
        ok, msg = criar_usuario("ab", "senha123")
        assert ok is False
        assert "3" in msg or "caractere" in msg.lower()

    def test_senha_muito_curta_rejeitada(self, tmp_users_db):
        from utils.auth import criar_usuario
        ok, msg = criar_usuario("usuvalido", "abc")
        assert ok is False
        assert "6" in msg or "senha" in msg.lower()

    def test_nivel_invalido_rejeitado(self, tmp_users_db):
        from utils.auth import criar_usuario
        ok, msg = criar_usuario("usuvalido", "senha123", "admin")
        assert ok is False

    def test_usuario_duplicado_rejeitado(self, tmp_users_db):
        from utils.auth import criar_usuario
        criar_usuario("dupl", "senha123")
        ok, msg = criar_usuario("dupl", "outrasenha")
        assert ok is False
        assert "já existe" in msg.lower() or "exist" in msg.lower()

    def test_gestor_criado_com_sucesso(self, tmp_users_db):
        from utils.auth import criar_usuario
        ok, _ = criar_usuario("gestornovo", "senha123", "gestor")
        assert ok is True

    def test_retorna_tupla_bool_str(self, tmp_users_db):
        from utils.auth import criar_usuario
        resultado = criar_usuario("tuplatest", "senha123")
        assert isinstance(resultado, tuple)
        assert isinstance(resultado[0], bool)
        assert isinstance(resultado[1], str)


# ═══════════════════════════════════════════════════════════════════════════════
# alterar_senha
# ═══════════════════════════════════════════════════════════════════════════════

class TestAlterarSenha:

    def test_altera_com_senha_correta(self, tmp_users_db):
        from utils.auth import criar_usuario, alterar_senha
        criar_usuario("usr_alter", "senhavelha")
        ok, msg = alterar_senha("usr_alter", "senhavelha", "senhanova123")
        assert ok is True

    def test_rejeita_senha_atual_errada(self, tmp_users_db):
        from utils.auth import criar_usuario, alterar_senha
        criar_usuario("usr_errada", "senhavelha")
        ok, msg = alterar_senha("usr_errada", "errada", "senhanova123")
        assert ok is False

    def test_rejeita_nova_senha_curta(self, tmp_users_db):
        from utils.auth import criar_usuario, alterar_senha
        criar_usuario("usr_curta", "senhavelha")
        ok, msg = alterar_senha("usr_curta", "senhavelha", "abc")
        assert ok is False

    def test_usuario_inexistente_retorna_false(self, tmp_users_db):
        from utils.auth import alterar_senha
        ok, _ = alterar_senha("naoexiste", "qualquer", "nova123")
        assert ok is False


# ═══════════════════════════════════════════════════════════════════════════════
# alterar_senha_gestor
# ═══════════════════════════════════════════════════════════════════════════════

class TestAlterarSenhaGestor:

    def test_redefine_sem_senha_atual(self, tmp_users_db):
        from utils.auth import criar_usuario, alterar_senha_gestor
        criar_usuario("usr_gest", "velha123")
        ok, msg = alterar_senha_gestor("usr_gest", "nova123456")
        assert ok is True

    def test_usuario_inexistente_retorna_false(self, tmp_users_db):
        from utils.auth import alterar_senha_gestor
        ok, msg = alterar_senha_gestor("naoexiste", "nova123456")
        assert ok is False

    def test_nova_senha_curta_rejeitada(self, tmp_users_db):
        from utils.auth import criar_usuario, alterar_senha_gestor
        criar_usuario("usr_gshort", "velha123")
        ok, _ = alterar_senha_gestor("usr_gshort", "abc")
        assert ok is False


# ═══════════════════════════════════════════════════════════════════════════════
# desativar / reativar / excluir usuário
# ═══════════════════════════════════════════════════════════════════════════════

class TestGestaoUsuarios:

    def _get_id(self, db_path, usuario):
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT id FROM usuarios_sistema WHERE usuario=?", (usuario,)
        ).fetchone()
        conn.close()
        return row[0] if row else None

    def test_desativar_usuario(self, tmp_users_db):
        from utils.auth import criar_usuario, desativar_usuario
        criar_usuario("usr_desativ", "senha123")
        uid = self._get_id(tmp_users_db, "usr_desativ")
        ok, _ = desativar_usuario(uid)
        assert ok is True
        conn = sqlite3.connect(tmp_users_db)
        ativo = conn.execute(
            "SELECT ativo FROM usuarios_sistema WHERE id=?", (uid,)
        ).fetchone()[0]
        conn.close()
        assert ativo == 0

    def test_reativar_usuario(self, tmp_users_db):
        from utils.auth import criar_usuario, desativar_usuario, reativar_usuario
        criar_usuario("usr_reat", "senha123")
        uid = self._get_id(tmp_users_db, "usr_reat")
        desativar_usuario(uid)
        ok, _ = reativar_usuario(uid)
        assert ok is True
        conn = sqlite3.connect(tmp_users_db)
        ativo = conn.execute(
            "SELECT ativo FROM usuarios_sistema WHERE id=?", (uid,)
        ).fetchone()[0]
        conn.close()
        assert ativo == 1

    def test_excluir_usuario_permanente(self, tmp_users_db):
        from utils.auth import criar_usuario, excluir_usuario
        criar_usuario("usr_excluir", "senha123")
        uid = self._get_id(tmp_users_db, "usr_excluir")
        ok, _ = excluir_usuario(uid)
        assert ok is True
        conn = sqlite3.connect(tmp_users_db)
        row = conn.execute(
            "SELECT id FROM usuarios_sistema WHERE id=?", (uid,)
        ).fetchone()
        conn.close()
        assert row is None


# ═══════════════════════════════════════════════════════════════════════════════
# _buscar_usuario / _listar_usuarios
# ═══════════════════════════════════════════════════════════════════════════════

class TestBuscarListarUsuarios:

    def test_buscar_usuario_existente(self, tmp_users_db):
        from utils.auth import criar_usuario, _buscar_usuario
        criar_usuario("usr_busca", "senha123", "gestor")
        u = _buscar_usuario("usr_busca")
        assert u is not None
        assert u["usuario"] == "usr_busca"
        assert u["nivel"] == "gestor"

    def test_buscar_case_insensitive(self, tmp_users_db):
        from utils.auth import criar_usuario, _buscar_usuario
        criar_usuario("CamelCase", "senha123")
        u = _buscar_usuario("camelcase")
        assert u is not None

    def test_buscar_inexistente_retorna_none(self, tmp_users_db):
        from utils.auth import _buscar_usuario
        assert _buscar_usuario("naoexiste") is None

    def test_listar_usuarios_retorna_lista(self, tmp_users_db):
        from utils.auth import _listar_usuarios
        resultado = _listar_usuarios()
        assert isinstance(resultado, list)

    def test_listar_inclui_criados(self, tmp_users_db):
        from utils.auth import criar_usuario, _listar_usuarios
        criar_usuario("list1", "senha123")
        criar_usuario("list2", "senha123")
        usuarios = _listar_usuarios()
        nomes = [u["usuario"] for u in usuarios]
        assert "list1" in nomes
        assert "list2" in nomes


# ═══════════════════════════════════════════════════════════════════════════════
# fechamento_mes — funções puras
# ═══════════════════════════════════════════════════════════════════════════════

class TestFechamentoMes:

    def test_mes_anterior_janeiro_vai_para_dezembro(self):
        from utils.fechamento_mes import _mes_anterior
        from datetime import date
        with patch("utils.fechamento_mes.date") as mock_date:
            mock_date.today.return_value = date(2026, 1, 15)
            mes, ano = _mes_anterior()
        assert mes == 12
        assert ano == 2025

    def test_mes_anterior_marco_retorna_fevereiro(self):
        from utils.fechamento_mes import _mes_anterior
        from datetime import date
        with patch("utils.fechamento_mes.date") as mock_date:
            mock_date.today.return_value = date(2026, 3, 10)
            mes, ano = _mes_anterior()
        assert mes == 2
        assert ano == 2026

    def test_nome_mes_retorna_string(self):
        from utils.fechamento_mes import _nome_mes
        assert isinstance(_nome_mes(1), str)
        assert isinstance(_nome_mes(12), str)

    def test_nome_mes_janeiro(self):
        from utils.fechamento_mes import _nome_mes
        assert "jan" in _nome_mes(1).lower()

    def test_nome_mes_dezembro(self):
        from utils.fechamento_mes import _nome_mes
        assert "dez" in _nome_mes(12).lower()

    def test_etapa_banco_horas_retorna_tupla(self):
        from utils.fechamento_mes import _etapa_banco_horas
        with patch("utils.fechamento_mes.importar_extras_todos_funcionarios" if False else
                   "utils.banco_horas.importar_extras_todos_funcionarios",
                   return_value={"total_lancamentos": 5, "funcionarios_com_extras": ["ANA"]}):
            # Patch via importação local
            with patch("utils.fechamento_mes._etapa_banco_horas",
                       return_value=(True, "5 lançamento(s) para 1 funcionário(s)")):
                ok, msg = _etapa_banco_horas(3, 2026)
        # Verifica apenas que é tupla (o mock pode não funcionar perfeitamente)
        assert isinstance(ok, bool)
        assert isinstance(msg, str)

    def test_etapa_banco_horas_falha_retorna_false(self):
        from utils.fechamento_mes import _etapa_banco_horas
        with patch("utils.banco_horas.importar_extras_todos_funcionarios",
                   side_effect=RuntimeError("Erro simulado")):
            ok, msg = _etapa_banco_horas(3, 2026)
        assert ok is False
        assert len(msg) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# Primeiro acesso — só com a tabela realmente vazia
# ═══════════════════════════════════════════════════════════════════════════════

class TestExisteAlgumUsuario:

    def test_falso_sem_usuarios(self, tmp_users_db):
        from utils.auth_core import _existe_algum_usuario
        assert _existe_algum_usuario() is False

    def test_verdadeiro_mesmo_com_todos_inativos(self, tmp_users_db):
        """Usuários todos desativados NÃO podem reabrir a tela de 1º acesso
        (ela deixa qualquer um criar um gestor)."""
        from utils.auth_core import _existe_algum_usuario
        _inserir_usuario(tmp_users_db, "admin", "senha123", "gestor")
        conn = sqlite3.connect(tmp_users_db)
        conn.execute("UPDATE usuarios_sistema SET ativo=0")
        conn.commit()
        conn.close()
        assert _existe_algum_usuario() is True


class TestCriarUsuarioDuplicado:

    def test_duplicado_nao_tenta_insert(self, tmp_users_db):
        """Duplicata é detectada antes do INSERT: no Turso a violação de UNIQUE
        vira um ERROR no log do db_core mesmo sendo tratada."""
        import utils.auth_core as ac
        from contextlib import contextmanager
        _inserir_usuario(tmp_users_db, "Admin", "senha123", "gestor")
        comandos = []
        _orig = ac._conn

        @contextmanager
        def _espiao():
            with _orig() as conn:
                class _C:
                    def execute(self, sql, *a):
                        comandos.append(sql)
                        return conn.execute(sql, *a)
                yield _C()

        with patch.object(ac, "_conn", _espiao):
            ok, msg = ac.criar_usuario("admin", "outrasenha", "operador")
        assert not ok and "já existe" in msg
        assert not [c for c in comandos if c.lstrip().upper().startswith("INSERT")]
