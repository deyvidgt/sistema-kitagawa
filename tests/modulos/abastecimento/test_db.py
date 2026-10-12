from modulos.abastecimento import db


def _registros(n):
    return [dict(id=i, data=f"2025-{1 + i % 12:02d}-{1 + i % 28:02d}", produto="DIESEL",
                 responsavel="JOAO", placa="ABC1234", frota="F1", valor=10.0,
                 quantidade=2.0, horimetro=float(i), categoria="ABASTECIMENTO",
                 arquivo_origem="x.xlsx", hash_verificacao=f"h{i}")
            for i in range(1, n + 1)]


def test_get_registros_passa_do_limite_de_1000_do_supabase(cliente):
    cliente.banco["registros"] = _registros(2500)
    df = db.get_registros(limit=db.LIMITE_RELATORIOS)
    assert len(df) == 2500                      # antes parava em 1000
    assert df["id"].is_unique


def test_get_registros_respeita_o_limite_pedido(cliente):
    cliente.banco["registros"] = _registros(2500)
    assert len(db.get_registros(limit=500)) == 500
    assert len(db.get_registros(limit=1500)) == 1500


def test_get_registros_ordem_e_filtros(cliente):
    cliente.banco["registros"] = _registros(30)
    df = db.get_registros(data_ini="2025-03-01", data_fim="2025-06-30")
    assert not df.empty
    assert df["data"].min() >= __import__("pandas").Timestamp("2025-03-01")
    assert df["data"].is_monotonic_decreasing
    assert df["data_fmt"].str.match(r"\d{2}/\d{2}/\d{4}").all()


def test_get_registros_vazio(cliente):
    assert db.get_registros().empty


def test_senha_bcrypt_e_senha_antiga():
    novo = db._hash("segredo1")
    assert novo.startswith("$2") and not db.senha_antiga(novo)
    assert db._senha_confere("segredo1", novo)
    assert not db._senha_confere("errada", novo)
    antigo = db._hash_antigo("admin123")
    assert db.senha_antiga(antigo) and db._senha_confere("admin123", antigo)
    assert not db._senha_confere("x", "")


def test_sem_mudanca():
    antes = {"id": 1, "valor": 10, "placa": "ABC", "hash_verificacao": "a"}
    assert db.sem_mudanca(antes, {"id": 1, "valor": 10.0, "placa": "ABC",
                                  "hash_verificacao": "b"})
    assert not db.sem_mudanca(antes, {**antes, "valor": 11})
    assert not db.sem_mudanca(None, antes)


def test_horimetro_anterior(cliente):
    cliente.banco["registros"] = [
        dict(id=1, placa="ABC", data="2025-01-01", horimetro=100, produto="D", responsavel="J"),
        dict(id=2, placa="ABC", data="2025-01-10", horimetro=0, produto="FILTRO", responsavel="J"),
        dict(id=3, placa="ABC", data="2025-01-05", horimetro=150, produto="D", responsavel="J"),
        dict(id=4, placa="XYZ", data="2025-01-06", horimetro=900, produto="D", responsavel="J"),
    ]
    assert db.get_horimetro_anterior("ABC", "2025-01-31")["id"] == 3
    assert db.get_horimetro_anterior("ABC", "2025-01-04")["id"] == 1
    assert db.get_horimetro_anterior("ABC", "2025-01-31", excluir_id=3)["id"] == 1
    assert db.get_horimetro_anterior("ABC", None) is None


def test_token_lembrar_dispositivo(cliente, monkeypatch):
    monkeypatch.setattr(db, "_segredo_token", lambda: b"segredo-teste")
    cliente.banco["usuarios"] = [dict(id=1, usuario="joão", perfil="admin", ativo=True,
                                      senha_hash=db._hash("senha1"))]
    token = db.criar_token_lembrar("joão")
    u = db.usuario_por_token(token)
    assert u["usuario"] == "joão" and "senha_hash" not in u
    adulterado = token[:-1] + ("1" if token[-1] == "0" else "0")   # sempre diferente do original
    assert db.usuario_por_token(adulterado) is None                # assinatura adulterada
    assert db.usuario_por_token("lixo") is None
    # Trocar a senha invalida o token antigo
    cliente.banco["usuarios"][0]["senha_hash"] = db._hash("senha2")
    assert db.usuario_por_token(token) is None
    # Usuário desativado também
    token = db.criar_token_lembrar("joão")
    cliente.banco["usuarios"][0]["ativo"] = False
    assert db.usuario_por_token(token) is None


def test_token_lembrar_vencido(cliente, monkeypatch):
    monkeypatch.setattr(db, "_segredo_token", lambda: b"segredo-teste")
    cliente.banco["usuarios"] = [dict(id=1, usuario="ana", ativo=True, senha_hash="h")]
    monkeypatch.setattr(db, "DIAS_LEMBRAR", -1)
    assert db.usuario_por_token(db.criar_token_lembrar("ana")) is None
