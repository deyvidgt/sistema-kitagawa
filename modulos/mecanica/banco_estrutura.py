"""Banco: criação/migração das tabelas e dados de demonstração de um banco novo."""
import os
import random
import uuid
from datetime import timedelta

from .banco_conexao import (
    CHAVE_BANCO_PREPARADO,
    COLUNAS_ESTOQUE_EXTRAS,
    ENTRADA,
    SAIDA,
    agora_iso,
    get_db_connection,
    modo_banco,
    validar_configuracao_banco,
)
from .banco_usuarios import _garantir_admin_padrao
from .imagens_pecas import criar_tabela as _criar_tabela_imagens
from .utils import CAMINHO_CACHE_IMAGENS, agora_brasilia


# ---------------------------------------------------------------------------
# Estrutura do banco
# ---------------------------------------------------------------------------

def _colunas_tabela(cursor, tabela):
    return {linha[1] for linha in cursor.execute(f"PRAGMA table_info({tabela})").fetchall()}


def _criar_tabelas(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS registro_manutencao (
            ID_OS TEXT PRIMARY KEY,
            Data_Hora TEXT,
            Maquina TEXT,
            Mecanico TEXT,
            Horimetro INTEGER,
            Tipo TEXT,
            Status TEXT,
            Diagnostico TEXT
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS pecas_utilizadas (
            ID TEXT PRIMARY KEY,
            ID_OS TEXT,
            Codigo_Peca TEXT,
            Nome_Peca TEXT,
            Marca TEXT,
            Modelo_Medidas TEXT,
            Quantidade INTEGER
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS estoque_pecas (
            Codigo TEXT PRIMARY KEY,
            Nome TEXT,
            Marca TEXT,
            Modelo_Medidas TEXT,
            Quantidade_Atual INTEGER,
            Quantidade_Minima INTEGER
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS historico_horimetros (
            Maquina TEXT PRIMARY KEY,
            Ultimo_Horimetro INTEGER,
            Data_Atualizacao TEXT
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS controle_pneus (
            ID TEXT PRIMARY KEY,
            Maquina TEXT,
            Posicao TEXT,
            Marca TEXT,
            Modelo TEXT,
            Horimetro_Instalacao INTEGER,
            Data_Instalacao TEXT
        )
        """
    )
    cursor.execute("CREATE TABLE IF NOT EXISTS lista_maquinas (Maquina TEXT PRIMARY KEY)")
    cursor.execute("CREATE TABLE IF NOT EXISTS lista_mecanicos (Nome TEXT PRIMARY KEY)")

    # --- Tabelas do módulo de estoque ---
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS movimentacoes_estoque (
            ID TEXT PRIMARY KEY,
            Data_Hora TEXT NOT NULL,
            Codigo TEXT NOT NULL,
            Nome_Peca TEXT,
            Tipo TEXT NOT NULL,
            Quantidade INTEGER NOT NULL,
            Saldo_Anterior INTEGER,
            Saldo_Novo INTEGER,
            Custo_Unitario REAL DEFAULT 0,
            Valor_Total REAL DEFAULT 0,
            Documento TEXT DEFAULT '',
            Fornecedor TEXT DEFAULT '',
            Maquina TEXT DEFAULT '',
            Responsavel TEXT DEFAULT '',
            ID_OS TEXT DEFAULT '',
            Motivo TEXT DEFAULT '',
            Observacao TEXT DEFAULT '',
            Estornado INTEGER DEFAULT 0,
            Ref_Estorno TEXT DEFAULT ''
        )
        """
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_mov_codigo ON movimentacoes_estoque (Codigo)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_mov_data ON movimentacoes_estoque (Data_Hora)")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS fornecedores (
            ID TEXT PRIMARY KEY,
            Nome TEXT UNIQUE NOT NULL,
            CNPJ TEXT DEFAULT '',
            Telefone TEXT DEFAULT '',
            Email TEXT DEFAULT '',
            Contato TEXT DEFAULT '',
            Prazo_Entrega_Dias INTEGER DEFAULT 7,
            Observacoes TEXT DEFAULT '',
            Criado_Em TEXT DEFAULT ''
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS compatibilidade_pecas (
            Codigo TEXT NOT NULL,
            Maquina TEXT NOT NULL,
            PRIMARY KEY (Codigo, Maquina)
        )
        """
    )

    # Plano de revisões por horas (revisoes.py): a cada Intervalo_Horas, desde a última execução
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS plano_revisoes (
            ID TEXT PRIMARY KEY,
            Maquina TEXT NOT NULL,
            Servico TEXT NOT NULL,
            Intervalo_Horas INTEGER NOT NULL,
            Ultima_Horas INTEGER DEFAULT 0,
            Ultima_Data TEXT DEFAULT '',
            Ativo INTEGER DEFAULT 1
        )
        """
    )
    cursor.execute("CREATE TABLE IF NOT EXISTS configuracoes (Chave TEXT PRIMARY KEY, Valor TEXT)")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            ID TEXT PRIMARY KEY,
            Usuario TEXT UNIQUE NOT NULL,
            Nome TEXT NOT NULL,
            Perfil TEXT NOT NULL DEFAULT 'consulta',
            Senha_Hash TEXT NOT NULL,
            Salt TEXT NOT NULL,
            Ativo INTEGER DEFAULT 1,
            Trocar_Senha INTEGER DEFAULT 0,
            Tentativas_Falhas INTEGER DEFAULT 0,
            Bloqueado_Ate TEXT DEFAULT '',
            Criado_Em TEXT DEFAULT '',
            Ultimo_Acesso TEXT DEFAULT ''
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS log_acessos (
            ID TEXT PRIMARY KEY,
            Data_Hora TEXT NOT NULL,
            Usuario TEXT DEFAULT '',
            Evento TEXT NOT NULL,
            Detalhe TEXT DEFAULT ''
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sessoes (
            Token_Hash TEXT PRIMARY KEY,
            ID_Usuario TEXT NOT NULL,
            Criado_Em TEXT,
            Expira_Em TEXT,
            Ultimo_Uso TEXT,
            Aparelho TEXT DEFAULT ''
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS pedidos_compra (
            ID TEXT PRIMARY KEY,
            Numero INTEGER UNIQUE NOT NULL,
            Fornecedor TEXT NOT NULL,
            Status TEXT NOT NULL,
            Criado_Em TEXT,
            Criado_Por TEXT DEFAULT '',
            Enviado_Em TEXT DEFAULT '',
            Previsao_Entrega TEXT DEFAULT '',
            Concluido_Em TEXT DEFAULT '',
            Observacao TEXT DEFAULT '',
            Motivo_Cancelamento TEXT DEFAULT ''
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS itens_pedido (
            ID TEXT PRIMARY KEY,
            ID_Pedido TEXT NOT NULL,
            Codigo TEXT NOT NULL,
            Nome_Peca TEXT,
            Unidade TEXT DEFAULT 'un',
            Qtd_Pedida INTEGER NOT NULL,
            Qtd_Recebida INTEGER DEFAULT 0,
            Custo_Unitario REAL DEFAULT 0
        )
        """
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_itens_pedido ON itens_pedido (ID_Pedido)")
    colunas_itens = _colunas_tabela(cursor, "itens_pedido")
    if "Embalagem" not in colunas_itens:
        cursor.execute("ALTER TABLE itens_pedido ADD COLUMN Embalagem TEXT DEFAULT ''")
    if "Qtd_Por_Embalagem" not in colunas_itens:
        cursor.execute("ALTER TABLE itens_pedido ADD COLUMN Qtd_Por_Embalagem REAL DEFAULT 1")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS eventos_pedido (
            ID TEXT PRIMARY KEY,
            ID_Pedido TEXT NOT NULL,
            Data_Hora TEXT NOT NULL,
            Usuario TEXT DEFAULT '',
            Evento TEXT NOT NULL,
            Detalhe TEXT DEFAULT ''
        )
        """
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_data ON log_acessos (Data_Hora)")
    colunas_mov = _colunas_tabela(cursor, "movimentacoes_estoque")
    if "Usuario" not in colunas_mov:
        cursor.execute("ALTER TABLE movimentacoes_estoque ADD COLUMN Usuario TEXT DEFAULT ''")
    if "Almoxarifado" not in colunas_mov:
        cursor.execute("ALTER TABLE movimentacoes_estoque ADD COLUMN Almoxarifado TEXT DEFAULT ''")
    if "Saldo_Local" not in colunas_mov:
        cursor.execute("ALTER TABLE movimentacoes_estoque ADD COLUMN Saldo_Local REAL")
    if "Destino" not in colunas_mov:  # fazenda / setor que recebeu a peça (COLHEITA, MECÂNICA, SANTAL...)
        cursor.execute("ALTER TABLE movimentacoes_estoque ADD COLUMN Destino TEXT DEFAULT ''")
    if "Lote" not in colunas_mov:
        cursor.execute("ALTER TABLE movimentacoes_estoque ADD COLUMN Lote TEXT DEFAULT ''")
    cursor.execute("CREATE TABLE IF NOT EXISTS lista_destinos (Nome TEXT PRIMARY KEY)")
    colunas_sessoes = _colunas_tabela(cursor, "sessoes")
    if "Substituida" not in colunas_sessoes:  # código antigo, ainda na tolerância da troca
        cursor.execute("ALTER TABLE sessoes ADD COLUMN Substituida INTEGER DEFAULT 0")
    if "Entrada" not in colunas_sessoes:  # mesma entrada (login) = mesmo valor, em todos os códigos trocados
        cursor.execute("ALTER TABLE sessoes ADD COLUMN Entrada TEXT DEFAULT ''")

    # Almoxarifados: cada peça tem um saldo (e um mínimo) em cada local; estoque_pecas guarda o total.
    cursor.execute("CREATE TABLE IF NOT EXISTS almoxarifados (Nome TEXT PRIMARY KEY, Ordem INTEGER DEFAULT 0)")
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS saldos_almoxarifado (
            Codigo TEXT NOT NULL,
            Almoxarifado TEXT NOT NULL,
            Quantidade REAL DEFAULT 0,
            Minimo REAL DEFAULT 0,
            PRIMARY KEY (Codigo, Almoxarifado)
        )
        """
    )

    _criar_tabela_imagens(cursor)

    # Migração: acrescenta as colunas novas em bancos antigos sem perder dados.
    existentes = _colunas_tabela(cursor, "estoque_pecas")
    for coluna, definicao in COLUNAS_ESTOQUE_EXTRAS.items():
        if coluna not in existentes:
            cursor.execute(f"ALTER TABLE estoque_pecas ADD COLUMN {coluna} {definicao}")


def inicializar_banco_dados():
    os.makedirs(CAMINHO_CACHE_IMAGENS, exist_ok=True)
    validar_configuracao_banco()

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if modo_banco() == "local":
            cursor.execute("PRAGMA journal_mode=WAL")
        _criar_tabelas(cursor)
        _garantir_admin_padrao(cursor)

        # Dados de exemplo entram UMA única vez, na primeira preparação de um banco novo.
        # Depois disso, apagar máquinas, pessoas ou peças não faz nada "voltar".
        ja_preparado = cursor.execute(
            "SELECT 1 FROM configuracoes WHERE Chave = ?", (CHAVE_BANCO_PREPARADO,)
        ).fetchall()
        if not ja_preparado:
            # Só um banco totalmente vazio ganha exemplos; um banco já em uso nunca recebe dados fictícios.
            banco_vazio = all(
                cursor.execute(f"SELECT COUNT(1) FROM {tabela}").fetchone()[0] == 0
                for tabela in ("lista_mecanicos", "lista_maquinas", "estoque_pecas")
            )
            if banco_vazio:
                cursor.executemany("INSERT OR IGNORE INTO lista_mecanicos (Nome) VALUES (?)", [(m,) for m in MECANICOS_DEMO])
                cursor.executemany("INSERT OR IGNORE INTO lista_maquinas (Maquina) VALUES (?)", [(m,) for m in MAQUINAS_DEMO])
                _popular_dados_demonstracao(cursor)
            cursor.execute(
                "INSERT OR REPLACE INTO configuracoes (Chave, Valor) VALUES (?, ?)", (CHAVE_BANCO_PREPARADO, agora_iso())
            )

        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Dados de demonstração (banco novo)
# ---------------------------------------------------------------------------

MECANICOS_DEMO = ["João (Oficina)", "Carlos (Campo)", "Marcos (Preventiva)", "Ana (Almoxarifado)"]
MAQUINAS_DEMO = [
    "Colhedora CH 1 (John Deere 3520)",
    "Colhedora CH 2 (Case IH A8810)",
    "Trator Transbordo T1",
    "Trator Transbordo T2",
    "Caminhão Canavieiro C1",
]

FORNECEDORES_DEMO = [
    # Nome, CNPJ, Telefone, Email, Contato, Prazo
    ("Agropeças Ribeirão", "12.345.678/0001-90", "(16) 3600-1020", "vendas@agropecasribeirao.com.br", "Renata", 3),
    ("Hidráulica Paulista", "23.456.789/0001-01", "(16) 3945-2211", "pedidos@hidraulicapaulista.com.br", "Sérgio", 5),
    ("Rolamentos Sertãozinho", "34.567.890/0001-12", "(16) 3942-7788", "contato@rolsertaozinho.com.br", "Paulo", 4),
    ("Lubrificantes Mogiana", "45.678.901/0001-23", "(19) 3811-4455", "comercial@lubmogiana.com.br", "Fernanda", 2),
    ("Concessionária Verde Campo", "56.789.012/0001-34", "(16) 3610-9000", "pecas@verdecampo.com.br", "Ricardo", 10),
    ("Case Center Piracicaba", "67.890.123/0001-45", "(19) 3422-6000", "pecas@casecenterpira.com.br", "Juliana", 12),
]

_CH1, _CH2, _T1, _T2, _C1 = MAQUINAS_DEMO
PECAS_DEMO = [
    # Codigo, Nome, Marca, Modelo, Categoria, Local, Un, Custo, Min, Max, Fornecedor, Máquinas, Simular
    ("AH229090", "Faca de Corte de Base", "Original JD", "Serrilhada 4 furos", "Facas e Corte", "A-01-1", "pç", 89.90, 20, 80, "Concessionária Verde Campo", [_CH1], True),
    ("PAR-90", "Parafuso da Faca de Base", "Parker", "M12 x 35 c/ porca", "Fixação", "A-01-2", "pç", 4.50, 40, 200, "Agropeças Ribeirão", [_CH1, _CH2], True),
    ("CS-87720", "Faca do Picador", "Case IH", "Lâmina reta 15 mm", "Facas e Corte", "A-01-3", "pç", 156.00, 8, 30, "Case Center Piracicaba", [_CH2], True),
    ("AXE24510", "Filtro de Óleo do Motor", "Donaldson", "P550425", "Filtros", "B-02-1", "un", 78.00, 4, 16, "Agropeças Ribeirão", [_CH1, _T1, _T2], True),
    ("DON-P777", "Filtro de Ar Primário", "Donaldson", "P777868", "Filtros", "B-02-2", "un", 245.00, 3, 10, "Agropeças Ribeirão", [_CH1, _CH2], True),
    ("DON-P778", "Filtro de Ar Secundário", "Donaldson", "P777869", "Filtros", "B-02-3", "un", 132.00, 3, 10, "Agropeças Ribeirão", [_CH1, _CH2], True),
    ("FLT-COMB", "Filtro de Combustível Separador", "Fleetguard", "FS19732", "Filtros", "B-02-4", "un", 96.50, 4, 16, "Agropeças Ribeirão", [_CH1, _CH2, _T1, _T2, _C1], True),
    ("FLT-HID", "Filtro Hidráulico de Retorno", "Parker", "937399Q", "Filtros", "B-03-1", "un", 188.00, 2, 8, "Hidráulica Paulista", [_CH1, _CH2], True),
    ("OL-15W40", "Óleo Motor 15W40 (balde 20 L)", "Lubrax", "CI-4 20 L", "Lubrificantes e Fluidos", "C-01-1", "L", 21.90, 60, 240, "Lubrificantes Mogiana", [_CH1, _CH2, _T1, _T2, _C1], True),
    ("OL-HID68", "Óleo Hidráulico AW 68", "Mobil", "DTE 26", "Lubrificantes e Fluidos", "C-01-2", "L", 18.40, 100, 400, "Lubrificantes Mogiana", [_CH1, _CH2], True),
    ("GRX-EP2", "Graxa EP2 (cartucho 400 g)", "Shell", "Gadus S2 V220", "Lubrificantes e Fluidos", "C-02-1", "un", 24.90, 24, 96, "Lubrificantes Mogiana", [_CH1, _CH2, _T1, _T2], True),
    ("ARR-50", "Aditivo Arrefecimento (galão 5 L)", "Paraflu", "Concentrado", "Lubrificantes e Fluidos", "C-02-2", "un", 59.00, 4, 12, "Lubrificantes Mogiana", [_T1, _T2, _C1], True),
    ("EAT-3210", "Mangueira do Elevador", "Eaton", "1/2\" x 1,20 m", "Hidráulica e Mangueiras", "D-01-1", "pç", 135.00, 2, 8, "Hidráulica Paulista", [_CH1, _CH2], True),
    ("MNG-3/4", "Mangueira Hidráulica 3/4\" 2 tramas", "Parker", "R2AT 3/4\"", "Hidráulica e Mangueiras", "D-01-2", "m", 42.00, 10, 40, "Hidráulica Paulista", [_CH1, _CH2, _T1, _T2], True),
    ("ORG-KIT", "Kit de O-rings Hidráulicos", "Parker", "382 peças", "Vedação", "D-02-1", "kit", 210.00, 1, 3, "Hidráulica Paulista", [_CH1, _CH2], False),
    ("CIL-VED", "Kit Vedação Cilindro do Corte de Base", "Original JD", "AH212345", "Vedação", "D-02-2", "kit", 389.00, 1, 4, "Concessionária Verde Campo", [_CH1], True),
    ("ROL-6310", "Rolamento 6310 2RS", "SKF", "50 x 110 x 27", "Rolamentos", "E-01-1", "pç", 118.00, 4, 12, "Rolamentos Sertãozinho", [_CH1, _CH2], True),
    ("ROL-22216", "Rolamento Autocompensador 22216", "NSK", "80 x 140 x 33", "Rolamentos", "E-01-2", "pç", 640.00, 1, 4, "Rolamentos Sertãozinho", [_CH2], True),
    ("ROL-6205", "Rolamento 6205 ZZ", "SKF", "25 x 52 x 15", "Rolamentos", "E-01-3", "pç", 32.00, 10, 30, "Rolamentos Sertãozinho", [_CH1, _CH2, _T1], True),
    ("COR-ELEV", "Corrente do Elevador", "Renold", "Passo 2\" c/ taliscas", "Correias e Correntes", "F-01-1", "m", 480.00, 2, 6, "Concessionária Verde Campo", [_CH1], False),
    ("COR-B85", "Correia em V B85", "Gates", "B85 Hi-Power", "Correias e Correntes", "F-01-2", "pç", 64.00, 4, 12, "Agropeças Ribeirão", [_CH1, _CH2, _T1, _T2], True),
    ("COR-ALT", "Correia Poly-V do Alternador", "Continental", "8PK1600", "Correias e Correntes", "F-01-3", "pç", 98.00, 2, 6, "Agropeças Ribeirão", [_T1, _T2, _C1], True),
    ("LMP-H4", "Lâmpada H4 24V", "Philips", "75/70W", "Elétrica", "G-01-1", "un", 19.90, 10, 30, "Agropeças Ribeirão", [_CH1, _CH2, _T1, _T2, _C1], True),
    ("FAR-LED", "Farol de Trabalho LED", "Hella", "48W 24V", "Elétrica", "G-01-2", "un", 189.00, 2, 8, "Agropeças Ribeirão", [_CH1, _CH2], True),
    ("REL-24V", "Relé Auxiliar 24V 40A", "Bosch", "0332019203", "Elétrica", "G-01-3", "un", 38.00, 5, 15, "Agropeças Ribeirão", [_CH1, _CH2, _T1, _T2, _C1], False),
    ("BAT-150", "Bateria 150 Ah", "Moura", "12V 150 Ah", "Elétrica", "G-02-1", "un", 1290.00, 1, 3, "Agropeças Ribeirão", [_CH1, _CH2, _T1, _T2, _C1], True),
    ("BIC-INJ", "Bico Injetor", "Bosch", "0445120231", "Motor", "H-01-1", "pç", 1450.00, 1, 4, "Case Center Piracicaba", [_CH2], False),
    ("JNT-CAB", "Junta do Cabeçote", "Sabó", "Motor 6 cil.", "Motor", "H-01-2", "pç", 520.00, 1, 2, "Concessionária Verde Campo", [_CH1], True),
    ("CRZ-CARD", "Cruzeta do Cardan", "Spicer", "5-280X", "Transmissão", "H-02-1", "pç", 265.00, 2, 6, "Agropeças Ribeirão", [_T1, _T2, _C1], True),
    ("SAP-ESTR", "Sapata da Esteira", "Berco", "Garra simples 400 mm", "Rodagem e Esteiras", "I-01-1", "pç", 310.00, 6, 24, "Concessionária Verde Campo", [_CH1, _CH2], True),
    ("PAR-SAP", "Parafuso da Sapata c/ Porca", "Berco", "5/8\" x 2\"", "Fixação", "I-01-2", "pç", 9.80, 40, 160, "Concessionária Verde Campo", [_CH1, _CH2], True),
    ("ROD-GUIA", "Roda Guia Dianteira da Esteira", "Berco", "Ø 520 mm", "Rodagem e Esteiras", "I-02-1", "pç", 2350.00, 1, 2, "Concessionária Verde Campo", [_CH1], False),
]


# Como cada peça de exemplo é comprada (embalagem, quantidade por embalagem)
EMBALAGENS_DEMO = {
    "PAR-90": ("cx", 100), "PAR-SAP": ("cx", 50), "OL-15W40": ("balde", 20), "OL-HID68": ("balde", 20),
    "GRX-EP2": ("cx", 12), "LMP-H4": ("cx", 10), "REL-24V": ("cx", 5), "ROL-6205": ("cx", 10),
}

def _popular_dados_demonstracao(cursor):
    """Cria um catálogo realista de oficina de colheita de cana, com histórico."""
    rng = random.Random(2026)
    agora = agora_brasilia()

    cursor.executemany(
        "INSERT OR IGNORE INTO fornecedores (ID, Nome, CNPJ, Telefone, Email, Contato, Prazo_Entrega_Dias, Observacoes, Criado_Em) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, '', ?)",
        [(uuid.uuid4().hex, *f, agora_iso()) for f in FORNECEDORES_DEMO],
    )

    mecanicos = MECANICOS_DEMO
    for indice, (codigo, nome, marca, modelo, categoria, local, unidade, custo, minimo, maximo, fornecedor, maquinas, simular) in enumerate(PECAS_DEMO):
        criado = (agora - timedelta(days=120)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            "INSERT INTO estoque_pecas (Codigo, Nome, Marca, Modelo_Medidas, Quantidade_Atual, Quantidade_Minima, Categoria, "
            "Localizacao, Unidade, Custo_Unitario, Estoque_Maximo, Fornecedor, Observacoes, Ativo, Criado_Em, Atualizado_Em) "
            "VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, '', 1, ?, ?)",
            (codigo, nome, marca, modelo, minimo, categoria, local, unidade, custo, maximo, fornecedor, criado, criado),
        )
        cursor.executemany(
            "INSERT OR IGNORE INTO compatibilidade_pecas (Codigo, Maquina) VALUES (?, ?)",
            [(codigo, m) for m in maquinas],
        )

        # Linha do tempo: saldo inicial e depois saídas/entradas nos últimos 120 dias.
        saldo = 0
        eventos = [(120, ENTRADA, maximo, "Inventário inicial", fornecedor, "", "Ana (Almoxarifado)")]
        if simular:
            dia = 118
            while dia > 1:
                dia -= rng.randint(2, 9)
                if dia <= 0:
                    break
                eventos.append((dia, SAIDA, None, "", "", rng.choice(maquinas), rng.choice(mecanicos[:3])))
        eventos.sort(key=lambda e: -e[0])

        for dia, tipo, qtd, documento, forn, maquina, responsavel in eventos:
            momento = agora - timedelta(days=dia, hours=rng.randint(0, 9), minutes=rng.randint(0, 59))
            if tipo == SAIDA:
                if saldo <= 0:
                    continue
                qtd = -min(saldo, max(1, int(round(maximo * rng.uniform(0.04, 0.18)))))
            # Repõe quando chega no mínimo (simula a compra chegando)
            delta = qtd
            novo = saldo + delta
            _inserir_mov_seed(cursor, momento, codigo, nome, tipo, delta, saldo, novo, custo, documento, forn, maquina, responsavel)
            saldo = novo
            if tipo == SAIDA and saldo <= minimo and dia > 6 and rng.random() < 0.8:
                momento_compra = momento + timedelta(days=rng.randint(2, 5))
                reposicao = maximo - saldo
                nf = f"NF {rng.randint(10000, 99999)}"
                _inserir_mov_seed(cursor, momento_compra, codigo, nome, ENTRADA, reposicao, saldo, saldo + reposicao, custo, nf, fornecedor, "", "Ana (Almoxarifado)")
                saldo += reposicao

        # Alguns itens terminam zerados, para o painel de alertas ter o que mostrar.
        if indice in (4, 12) and saldo > 0:
            momento = agora - timedelta(hours=rng.randint(2, 20))
            _inserir_mov_seed(cursor, momento, codigo, nome, SAIDA, -saldo, saldo, 0, custo, "", "", maquinas[0], mecanicos[0])
            saldo = 0

        cursor.execute("UPDATE estoque_pecas SET Quantidade_Atual = ? WHERE Codigo = ?", (saldo, codigo))
        if codigo in EMBALAGENS_DEMO:
            embalagem, fator = EMBALAGENS_DEMO[codigo]
            cursor.execute("UPDATE estoque_pecas SET Embalagem_Compra = ?, Qtd_Por_Embalagem = ? WHERE Codigo = ?",
                           (embalagem, fator, codigo))


def _inserir_mov_seed(cursor, momento, codigo, nome, tipo, delta, anterior, novo, custo, documento, fornecedor, maquina, responsavel):
    cursor.execute(
        "INSERT INTO movimentacoes_estoque (ID, Data_Hora, Codigo, Nome_Peca, Tipo, Quantidade, Saldo_Anterior, Saldo_Novo, "
        "Custo_Unitario, Valor_Total, Documento, Fornecedor, Maquina, Responsavel, ID_OS, Motivo, Observacao, Estornado, Ref_Estorno) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', 'Dado de demonstração', 0, '')",
        (
            uuid.uuid4().hex,
            momento.strftime("%Y-%m-%d %H:%M:%S"),
            codigo,
            nome,
            tipo,
            int(delta),
            int(anterior),
            int(novo),
            float(custo),
            round(abs(delta) * float(custo), 2),
            documento,
            fornecedor,
            maquina,
            responsavel,
        ),
    )
