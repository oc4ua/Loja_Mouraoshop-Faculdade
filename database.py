"""Criação do banco SQLite e dados de exemplo da MouraoShop."""
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone

try:  # horário de Brasília, mesmo que o servidor esteja em outro fuso (o PythonAnywhere usa UTC)
    from zoneinfo import ZoneInfo
    FUSO = ZoneInfo("America/Sao_Paulo")
except Exception:  # Windows sem a base de fusos: Brasília não tem horário de verão desde 2019
    FUSO = timezone(timedelta(hours=-3))


def agora_brasilia():
    """Data e hora atuais em Brasília (sem fuso anexado, como o banco guarda)."""
    return datetime.now(FUSO).replace(tzinfo=None)

from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mouraoshop.db")
_DB_ANTIGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "byteshop.db")
if os.path.exists(_DB_ANTIGO) and not os.path.exists(DB_PATH):
    os.rename(_DB_ANTIGO, DB_PATH)  # aproveita o banco da versão anterior (nome antigo da loja)

SCHEMA = """
CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    login TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    perfil TEXT NOT NULL CHECK (perfil IN ('admin','vendedor','tecnico'))
);

CREATE TABLE produtos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    marca TEXT,
    categoria TEXT NOT NULL,
    preco_custo REAL NOT NULL DEFAULT 0,
    preco_venda REAL NOT NULL DEFAULT 0,
    preco_antigo REAL,
    foto TEXT,
    nota_jogos INTEGER,
    nota_trabalho INTEGER,
    video_integrado INTEGER NOT NULL DEFAULT 0,
    garantia_meses INTEGER NOT NULL DEFAULT 12,
    estoque INTEGER NOT NULL DEFAULT 0,
    estoque_minimo INTEGER NOT NULL DEFAULT 2,
    tem_serial INTEGER NOT NULL DEFAULT 0,
    socket TEXT,
    tipo_memoria TEXT,
    consumo_w INTEGER DEFAULT 0,
    potencia_w INTEGER DEFAULT 0,
    ativo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE fornecedores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    cnpj TEXT,
    telefone TEXT,
    email TEXT
);

CREATE TABLE entradas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fornecedor_id INTEGER REFERENCES fornecedores(id),
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    quantidade INTEGER NOT NULL,
    custo_unit REAL NOT NULL,
    data TEXT NOT NULL,
    usuario_id INTEGER REFERENCES usuarios(id)
);

CREATE TABLE seriais (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    serial TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'disponivel' CHECK (status IN ('disponivel','vendido','usado_os')),
    venda_id INTEGER REFERENCES vendas(id),
    os_id INTEGER REFERENCES ordens_servico(id),
    entrada_id INTEGER REFERENCES entradas(id)
);

CREATE TABLE caixas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    abertura TEXT NOT NULL,
    fechamento TEXT,
    valor_inicial REAL NOT NULL,
    valor_esperado REAL,
    valor_contado REAL,
    status TEXT NOT NULL DEFAULT 'aberto'
);

CREATE TABLE movimentos_caixa (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    caixa_id INTEGER NOT NULL REFERENCES caixas(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('sangria','suprimento')),
    valor REAL NOT NULL,
    descricao TEXT,
    data TEXT NOT NULL
);

CREATE TABLE vendas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    caixa_id INTEGER REFERENCES caixas(id),
    usuario_id INTEGER REFERENCES usuarios(id),
    data TEXT NOT NULL,
    cliente_nome TEXT,
    cliente_doc TEXT,
    subtotal REAL NOT NULL,
    desconto REAL NOT NULL DEFAULT 0,
    total REAL NOT NULL,
    troco REAL NOT NULL DEFAULT 0,
    canal TEXT NOT NULL DEFAULT 'loja',
    entrega TEXT,
    endereco TEXT,
    frete REAL NOT NULL DEFAULT 0,
    status_pedido TEXT,
    passaporte TEXT UNIQUE
);

CREATE TABLE venda_itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venda_id INTEGER NOT NULL REFERENCES vendas(id),
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    quantidade INTEGER NOT NULL,
    preco_unit REAL NOT NULL,
    serial TEXT
);

CREATE TABLE pagamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venda_id INTEGER NOT NULL REFERENCES vendas(id),
    forma TEXT NOT NULL,
    valor REAL NOT NULL,
    parcelas INTEGER NOT NULL DEFAULT 1,
    detalhe TEXT
);

CREATE TABLE orcamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER REFERENCES clientes(id),
    cliente_nome TEXT,
    cliente_doc TEXT,
    data TEXT NOT NULL,
    validade TEXT NOT NULL,
    total REAL NOT NULL,
    consumo_estimado INTEGER,
    status TEXT NOT NULL DEFAULT 'aberto'
);

CREATE TABLE orcamento_itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orcamento_id INTEGER NOT NULL REFERENCES orcamentos(id),
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    quantidade INTEGER NOT NULL,
    preco_unit REAL NOT NULL
);

CREATE TABLE clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    cpf TEXT NOT NULL UNIQUE,
    telefone TEXT,
    email TEXT,
    senha_hash TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE ordens_servico (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_nome TEXT NOT NULL,
    cliente_doc TEXT,
    cliente_telefone TEXT,
    equipamento TEXT NOT NULL,
    defeito TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'recebido',
    mao_de_obra REAL NOT NULL DEFAULT 0,
    observacoes TEXT,
    tecnico_id INTEGER REFERENCES usuarios(id),
    venda_id INTEGER REFERENCES vendas(id),
    tipo TEXT NOT NULL DEFAULT 'conserto',
    origem TEXT NOT NULL DEFAULT 'loja',
    data_entrada TEXT NOT NULL,
    data_atualizacao TEXT NOT NULL
);

CREATE TABLE os_pecas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    os_id INTEGER NOT NULL REFERENCES ordens_servico(id),
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    quantidade INTEGER NOT NULL,
    preco_unit REAL NOT NULL,
    serial TEXT
);
"""

# (codigo, nome, marca, categoria, custo, venda, garantia, estoque, minimo, serial, socket, memoria, consumo, potencia)
PRODUTOS = [
    ("7891000000011", "Ryzen 5 5600 3.5GHz", "AMD", "Processador", 520, 749, 36, 6, 2, 1, "AM4", None, 65, 0),
    ("7891000000028", "Ryzen 7 5700X3D 3.0GHz", "AMD", "Processador", 1150, 1599, 36, 4, 2, 1, "AM4", None, 105, 0),
    ("7891000000035", "Ryzen 5 7600 3.8GHz", "AMD", "Processador", 880, 1199, 36, 5, 2, 1, "AM5", None, 65, 0),
    ("7891000000042", "Ryzen 7 7800X3D 4.2GHz", "AMD", "Processador", 1990, 2699, 36, 3, 1, 1, "AM5", None, 120, 0),
    ("7891000000059", "Core i5-12400F 2.5GHz", "Intel", "Processador", 560, 799, 36, 6, 2, 1, "LGA1700", None, 65, 0),
    ("7891000000066", "Core i5-14600K 3.5GHz", "Intel", "Processador", 1290, 1749, 36, 3, 1, 1, "LGA1700", None, 125, 0),
    ("7891000000073", "Core i7-14700K 3.4GHz", "Intel", "Processador", 1850, 2499, 36, 1, 1, 1, "LGA1700", None, 125, 0),
    ("7891000000080", "Prime B550M-A", "ASUS", "Placa-mãe", 560, 799, 12, 5, 2, 1, "AM4", "DDR4", 0, 0),
    ("7891000000097", "B550M Aorus Elite", "Gigabyte", "Placa-mãe", 640, 899, 12, 4, 2, 1, "AM4", "DDR4", 0, 0),
    ("7891000000103", "PRO B650M-A WiFi", "MSI", "Placa-mãe", 890, 1249, 12, 4, 2, 1, "AM5", "DDR5", 0, 0),
    ("7891000000110", "TUF Gaming B650-Plus", "ASUS", "Placa-mãe", 1150, 1599, 12, 3, 1, 1, "AM5", "DDR5", 0, 0),
    ("7891000000127", "B760M DS3H DDR4", "Gigabyte", "Placa-mãe", 650, 899, 12, 4, 2, 1, "LGA1700", "DDR4", 0, 0),
    ("7891000000134", "PRO B760M-A WiFi DDR5", "MSI", "Placa-mãe", 920, 1299, 12, 3, 1, 1, "LGA1700", "DDR5", 0, 0),
    ("7891000000141", "Fury Beast 16GB (2x8) 3200MHz", "Kingston", "Memória RAM", 190, 279, 12, 10, 3, 0, None, "DDR4", 0, 0),
    ("7891000000158", "Vengeance LPX 32GB (2x16) 3200MHz", "Corsair", "Memória RAM", 360, 499, 12, 8, 3, 0, None, "DDR4", 0, 0),
    ("7891000000165", "Fury Beast 32GB (2x16) 5600MHz", "Kingston", "Memória RAM", 540, 749, 12, 7, 3, 0, None, "DDR5", 0, 0),
    ("7891000000172", "Vengeance 32GB (2x16) 6000MHz", "Corsair", "Memória RAM", 620, 849, 12, 2, 3, 0, None, "DDR5", 0, 0),
    ("7891000000189", "SSD NV2 1TB NVMe", "Kingston", "Armazenamento", 290, 419, 36, 8, 3, 1, None, None, 0, 0),
    ("7891000000196", "SSD Black SN770 1TB NVMe", "WD", "Armazenamento", 380, 549, 60, 6, 2, 1, None, None, 0, 0),
    ("7891000000202", "SSD 990 Pro 2TB NVMe", "Samsung", "Armazenamento", 980, 1349, 60, 3, 1, 1, None, None, 0, 0),
    ("7891000000219", "GeForce RTX 4060 8GB Windforce", "Gigabyte", "Placa de vídeo", 1650, 2199, 36, 5, 2, 1, None, None, 115, 0),
    ("7891000000226", "GeForce RTX 4070 Super 12GB Ventus", "MSI", "Placa de vídeo", 3600, 4699, 36, 3, 1, 1, None, None, 220, 0),
    ("7891000000233", "Radeon RX 7600 8GB Pulse", "Sapphire", "Placa de vídeo", 1450, 1899, 24, 4, 2, 1, None, None, 165, 0),
    ("7891000000240", "Radeon RX 7800 XT 16GB Nitro+", "Sapphire", "Placa de vídeo", 3300, 4299, 24, 2, 1, 1, None, None, 263, 0),
    ("7891000000257", "Fonte CV550 550W 80 Plus Bronze", "Corsair", "Fonte", 280, 399, 36, 6, 2, 0, None, None, 0, 550),
    ("7891000000264", "Fonte MAG A650BN 650W 80 Plus Bronze", "MSI", "Fonte", 320, 449, 60, 6, 2, 0, None, None, 0, 650),
    ("7891000000271", "Fonte RM750e 750W 80 Plus Gold", "Corsair", "Fonte", 560, 769, 84, 4, 2, 0, None, None, 0, 750),
    ("7891000000288", "Fonte Core Reactor II 850W 80 Plus Gold", "XPG", "Fonte", 640, 879, 84, 3, 1, 0, None, None, 0, 850),
    ("7891000000295", "Gabinete 4000D Airflow", "Corsair", "Gabinete", 450, 649, 24, 4, 2, 0, None, None, 0, 0),
    ("7891000000301", "Gabinete Lancool 216", "Lian Li", "Gabinete", 480, 699, 12, 3, 1, 0, None, None, 0, 0),
    ("7891000000318", "Gabinete AIR 903 Max", "Montech", "Gabinete", 310, 459, 12, 5, 2, 0, None, None, 0, 0),
    ("7891000000325", "Mouse G203 Lightsync", "Logitech", "Periférico", 75, 129, 24, 15, 5, 0, None, None, 0, 0),
    ("7891000000332", "Teclado Mecânico Kumara K552", "Redragon", "Periférico", 120, 189, 12, 10, 4, 0, None, None, 0, 0),
    ("7891000000349", "Headset Cloud Stinger 2", "HyperX", "Periférico", 160, 249, 24, 2, 4, 0, None, None, 0, 0),
    # linha de entrada (PCs mais baratos)
    ("7891000000356", "Core i3-12100 3.3GHz", "Intel", "Processador", 400, 549, 36, 6, 2, 1, "LGA1700", None, 60, 0),
    ("7891000000363", "Ryzen 5 5600GT 3.6GHz", "AMD", "Processador", 580, 799, 36, 5, 2, 1, "AM4", None, 65, 0),
    ("7891000000370", "Prime H610M-E D4", "ASUS", "Placa-mãe", 390, 549, 12, 5, 2, 1, "LGA1700", "DDR4", 0, 0),
    ("7891000000387", "A520M-HDV", "ASRock", "Placa-mãe", 350, 499, 12, 5, 2, 1, "AM4", "DDR4", 0, 0),
    ("7891000000394", "Radeon RX 6600 8GB Eagle", "Gigabyte", "Placa de vídeo", 980, 1299, 36, 5, 2, 1, None, None, 132, 0),
    ("7891000000400", "SSD NV2 500GB NVMe", "Kingston", "Armazenamento", 170, 249, 36, 8, 3, 1, None, None, 0, 0),
    ("7891000000417", "Fonte CV450 450W 80 Plus Bronze", "Corsair", "Fonte", 190, 279, 36, 6, 2, 0, None, None, 0, 450),
    ("7891000000424", "Gabinete Galaxy Glass", "Rise Mode", "Gabinete", 160, 249, 12, 6, 2, 0, None, None, 0, 0),
    # consoles e games
    ("7891000000431", "Console PlayStation 5 Slim 1TB", "Sony", "Console", 3100, 3799, 12, 6, 2, 1, None, None, 0, 0),
    ("7891000000455", "Console Xbox Series X 1TB", "Microsoft", "Console", 3500, 4299, 12, 4, 2, 1, None, None, 0, 0),
    ("7891000000462", "Console Nintendo Switch 2", "Nintendo", "Console", 3700, 4499, 12, 4, 2, 1, None, None, 0, 0),
    ("7891000000479", "Grand Theft Auto VI - PS5", "Rockstar Games", "Jogo", 260, 349.90, 3, 25, 5, 0, None, None, 0, 0),
    ("7891000000486", "Grand Theft Auto VI - Xbox Series", "Rockstar Games", "Jogo", 260, 349.90, 3, 15, 5, 0, None, None, 0, 0),
    ("7891000000493", "Controle DualSense sem fio", "Sony", "Periférico", 320, 449, 12, 10, 3, 0, None, None, 0, 0),
    ("7891000000509", "Controle Xbox sem fio", "Microsoft", "Periférico", 300, 429, 12, 8, 3, 0, None, None, 0, 0),
]

# produtos que saíram do catálogo (em banco antigo, ficam inativos e somem da loja e do PDV)
PRODUTOS_REMOVIDOS = ["7891000000448"]  # PlayStation 5 Pro

# preço "de" das promoções (mostra como oferta no site)
PROMOCOES = {"7891000000028": 1899, "7891000000042": 3199, "7891000000059": 999, "7891000000110": 1899,
             "7891000000165": 899, "7891000000196": 699, "7891000000219": 2599, "7891000000240": 4999,
             "7891000000271": 949, "7891000000301": 849, "7891000000332": 249,
             "7891000000431": 4299, "7891000000455": 4799, "7891000000493": 549}

# Notas de desempenho (0 a 100) usadas no "Monte pra mim" e no "Roda ou não roda?"
# codigo: (nota em jogos, nota em trabalho pesado/edição, tem vídeo integrado)
NOTAS = {
    "7891000000011": (58, 50, 0), "7891000000028": (80, 62, 0), "7891000000035": (72, 64, 1),
    "7891000000042": (95, 72, 1), "7891000000059": (55, 50, 0), "7891000000066": (82, 85, 1),
    "7891000000073": (88, 98, 1),
    "7891000000219": (60, 62, 0), "7891000000226": (90, 92, 0), "7891000000233": (55, 50, 0),
    "7891000000240": (92, 85, 0),
    "7891000000356": (40, 38, 1), "7891000000363": (52, 50, 1), "7891000000394": (42, 38, 0),
}


def aplicar_notas(conn):
    for codigo, (jogos, trabalho, integrado) in NOTAS.items():
        conn.execute("""UPDATE produtos SET nota_jogos=COALESCE(nota_jogos, ?), nota_trabalho=COALESCE(nota_trabalho, ?),
                        video_integrado=? WHERE codigo=?""", (jogos, trabalho, integrado, codigo))


def gerar_codigo_passaporte(conn):
    import secrets
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        codigo = "MS-" + "".join(secrets.choice(alfabeto) for _ in range(6))
        if not conn.execute("SELECT 1 FROM vendas WHERE passaporte=?", (codigo,)).fetchone():
            return codigo


def preencher_passaportes(conn):
    """Toda venda com processador e placa-mãe é um PC montado e ganha um passaporte."""
    for (vid,) in conn.execute("""SELECT v.id FROM vendas v WHERE v.passaporte IS NULL
            AND EXISTS (SELECT 1 FROM venda_itens i JOIN produtos p ON p.id=i.produto_id WHERE i.venda_id=v.id AND p.categoria='Processador')
            AND EXISTS (SELECT 1 FROM venda_itens i JOIN produtos p ON p.id=i.produto_id WHERE i.venda_id=v.id AND p.categoria='Placa-mãe')""").fetchall():
        conn.execute("UPDATE vendas SET passaporte=? WHERE id=?", (gerar_codigo_passaporte(conn), vid))


PREFIXOS = {"Sony": "SNY", "Microsoft": "MSF", "Nintendo": "NTD", "ASRock": "ASR", "AMD": "AMD", "Intel": "INT", "ASUS": "ASU", "Gigabyte": "GBT", "MSI": "MSI",
            "Kingston": "KNG", "WD": "WDC", "Samsung": "SAM", "Sapphire": "SPH"}


def so_digitos(texto):
    return "".join(ch for ch in (texto or "") if ch.isdigit())


def _digito_cpf(numeros):
    peso = len(numeros) + 1
    soma = sum(int(n) * (peso - i) for i, n in enumerate(numeros))
    resto = soma * 10 % 11
    return "0" if resto == 10 else str(resto)


def cpf_valido(cpf):
    cpf = so_digitos(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    return cpf[9] == _digito_cpf(cpf[:9]) and cpf[10] == _digito_cpf(cpf[:10])


def gerar_cpf(base9):
    d1 = _digito_cpf(base9)
    return base9 + d1 + _digito_cpf(base9 + d1)


def formatar_cpf(cpf):
    cpf = so_digitos(cpf)
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}" if len(cpf) == 11 else cpf


CPF_DEMO = gerar_cpf("529982247")  # 529.982.247-25


def cadastrar_produto(conn, p, fornecedor_id, agora, extras=0):
    """Cadastra um produto do catálogo com a entrada de estoque e os números de série."""
    pid = conn.execute(
        """INSERT INTO produtos (codigo, nome, marca, categoria, preco_custo, preco_venda, garantia_meses,
           estoque, estoque_minimo, tem_serial, socket, tipo_memoria, consumo_w, potencia_w)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", p).lastrowid
    estoque_inicial = p[7] + (extras if p[9] else 0)  # unidades extras para simular vendas passadas
    ent = conn.execute(
        "INSERT INTO entradas (fornecedor_id, produto_id, quantidade, custo_unit, data, usuario_id) VALUES (?,?,?,?,?,1)",
        (fornecedor_id, pid, estoque_inicial, p[4], (agora - timedelta(days=20)).isoformat(timespec="seconds")))
    if p[9]:
        pref = PREFIXOS.get(p[2], "GEN")
        for n in range(estoque_inicial):
            conn.execute("INSERT INTO seriais (produto_id, serial, entrada_id) VALUES (?,?,?)",
                         (pid, f"{pref}{pid:03d}{n + 1:04d}", ent.lastrowid))
    if p[9] and extras:
        return pid
    conn.execute("UPDATE produtos SET estoque=? WHERE id=?", (estoque_inicial, pid))
    return pid


def adicionar_produtos_novos(conn):
    """Em um banco de versão anterior, cadastra os produtos do catálogo que ainda não existem."""
    existentes = {r[0] for r in conn.execute("SELECT codigo FROM produtos")}
    forn = conn.execute("SELECT id FROM fornecedores ORDER BY id LIMIT 1").fetchone()
    for p in PRODUTOS:
        if p[0] not in existentes:
            cadastrar_produto(conn, p, forn[0] if forn else None, agora_brasilia())
            if p[0] in PROMOCOES:
                conn.execute("UPDATE produtos SET preco_antigo=? WHERE codigo=?", (PROMOCOES[p[0]], p[0]))
    for codigo in PRODUTOS_REMOVIDOS:
        conn.execute("UPDATE produtos SET ativo=0 WHERE codigo=?", (codigo,))


def conectar():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def criar_banco():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = conectar()
    conn.executescript(SCHEMA)
    random.seed(42)
    agora = agora_brasilia()

    usuarios = [
        ("Ana Souza", "admin", "admin123", "admin"),
        ("Bruno Lima", "vendedor", "vend123", "vendedor"),
        ("Carla Mendes", "tecnico", "tec123", "tecnico"),
    ]
    for nome, login, senha, perfil in usuarios:
        conn.execute("INSERT INTO usuarios (nome, login, senha_hash, perfil) VALUES (?,?,?,?)",
                     (nome, login, generate_password_hash(senha), perfil))

    fornecedores = [
        ("Distribuidora Alfa Tech", "12.345.678/0001-90", "(11) 3333-1000", "vendas@alfatech.com.br"),
        ("Mega Componentes Ltda", "98.765.432/0001-10", "(11) 4002-8922", "contato@megacomp.com.br"),
    ]
    conn.executemany("INSERT INTO fornecedores (nome, cnpj, telefone, email) VALUES (?,?,?,?)", fornecedores)

    for i, p in enumerate(PRODUTOS):
        cadastrar_produto(conn, p, 1 + i % 2, agora, extras=3)

    # Produtos em promoção (preço "de" maior que o preço atual)
    for codigo, de in PROMOCOES.items():
        conn.execute("UPDATE produtos SET preco_antigo=? WHERE codigo=?", (de, codigo))

    # Vendas dos últimos 7 dias para o dashboard
    cpf_juliana = CPF_DEMO
    conn.execute("INSERT INTO clientes (nome, cpf, telefone, email, senha_hash, criado_em) VALUES (?,?,?,?,?,?)",
                 ("Juliana Martins", cpf_juliana, "(11) 97777-5678", "juliana@email.com",
                  generate_password_hash("cliente123"), (agora - timedelta(days=400)).isoformat(timespec="seconds")))
    # compra antiga (garantia da memória já vencida, a do SSD ainda vale)
    antiga = (agora - timedelta(days=430)).replace(hour=15, minute=10).isoformat(timespec="seconds")
    ram = conn.execute("SELECT * FROM produtos WHERE codigo='7891000000141'").fetchone()
    ssd = conn.execute("SELECT * FROM produtos WHERE codigo='7891000000196'").fetchone()
    s_ssd = conn.execute("SELECT id, serial FROM seriais WHERE produto_id=? AND status='disponivel' LIMIT 1", (ssd["id"],)).fetchone()
    total_antiga = ram["preco_venda"] + ssd["preco_venda"]
    cur = conn.execute("""INSERT INTO vendas (usuario_id, data, cliente_nome, cliente_doc, subtotal, desconto, total)
                          VALUES (2,?,?,?,?,0,?)""", (antiga, "Juliana Martins", cpf_juliana, total_antiga, total_antiga))
    conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit) VALUES (?,?,1,?)",
                 (cur.lastrowid, ram["id"], ram["preco_venda"]))
    conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,1,?,?)",
                 (cur.lastrowid, ssd["id"], ssd["preco_venda"], s_ssd["serial"]))
    conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE id=?", (cur.lastrowid, s_ssd["id"]))
    conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas) VALUES (?, 'credito', ?, 3)",
                 (cur.lastrowid, total_antiga))

    clientes = ["João Pereira", "Juliana Martins", "Lucas Rocha", "Fernanda Alves", "Rafael Dias",
                "Beatriz Nunes", "Gustavo Ramos", "", "", ""]
    produtos = conn.execute("SELECT * FROM produtos").fetchall()
    for dia in range(6, -1, -1):
        for _ in range(random.randint(2, 5)):
            data = (agora - timedelta(days=dia)).replace(hour=random.randint(9, 18), minute=random.randint(0, 59))
            if data > agora:
                data = agora - timedelta(minutes=random.randint(5, 120))
            escolhidos = random.sample(produtos, random.randint(1, 3))
            itens = []
            for prod in escolhidos:
                if prod["tem_serial"]:
                    s = conn.execute("SELECT id, serial FROM seriais WHERE produto_id=? AND status='disponivel' LIMIT 1",
                                     (prod["id"],)).fetchone()
                    if not s:
                        continue
                    itens.append((prod, 1, s))
                else:
                    itens.append((prod, random.randint(1, 2), None))
            if not itens:
                continue
            total = sum(p["preco_venda"] * q for p, q, _ in itens)
            nome_cli = random.choice(clientes)
            cur = conn.execute(
                """INSERT INTO vendas (usuario_id, data, cliente_nome, cliente_doc, subtotal, desconto, total)
                   VALUES (2,?,?,?,?,0,?)""",
                (data.isoformat(timespec="seconds"), nome_cli, cpf_juliana if nome_cli == "Juliana Martins" else "",
                 total, total))
            vid = cur.lastrowid
            for prod, q, s in itens:
                conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,?,?,?)",
                             (vid, prod["id"], q, prod["preco_venda"], s["serial"] if s else None))
                if s:
                    conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE id=?", (vid, s["id"]))
            forma = random.choice(["pix", "credito", "debito", "dinheiro"])
            conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas) VALUES (?,?,?,?)",
                         (vid, forma, total, random.choice([1, 3, 6, 10]) if forma == "credito" else 1))

    # PC completo montado pela loja para a Juliana, há 5 meses
    data_pc = (agora - timedelta(days=150)).replace(hour=16, minute=20).isoformat(timespec="seconds")
    pecas_pc = ["7891000000035", "7891000000103", "7891000000165", "7891000000189",
                "7891000000233", "7891000000264", "7891000000318"]
    prods_pc = [conn.execute("SELECT * FROM produtos WHERE codigo=?", (c,)).fetchone() for c in pecas_pc]
    total_pc = sum(p["preco_venda"] for p in prods_pc)
    venda_pc = conn.execute("""INSERT INTO vendas (usuario_id, data, cliente_nome, cliente_doc, subtotal, total)
                               VALUES (2, ?, 'Juliana Martins', ?, ?, ?)""", (data_pc, cpf_juliana, total_pc, total_pc)).lastrowid
    for p in prods_pc:
        sn = None
        if p["tem_serial"]:
            linha = conn.execute("SELECT id, serial FROM seriais WHERE produto_id=? AND status='disponivel' LIMIT 1", (p["id"],)).fetchone()
            sn = linha["serial"]
            conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE id=?", (venda_pc, linha["id"]))
        conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,1,?,?)",
                     (venda_pc, p["id"], p["preco_venda"], sn))
    conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas) VALUES (?, 'credito', ?, 10)", (venda_pc, total_pc))

    # Sincroniza estoque dos produtos com serial (= seriais disponíveis)
    conn.execute("""UPDATE produtos SET estoque = (SELECT COUNT(*) FROM seriais
                    WHERE seriais.produto_id = produtos.id AND status='disponivel') WHERE tem_serial=1""")

    ordens = [
        ("Pedro Henrique", "(11) 98888-1234", "Notebook Dell Inspiron 15", "Não liga, LED pisca laranja", "em_analise", 0),
        ("Juliana Martins", "(11) 97777-5678", "PC Gamer MouraoShop (Ryzen 5 7600 / RX 7600)", "Superaquecendo e desligando em jogos", "aguardando_peca", 150),
        ("Escritório Silva & Cia", "(11) 3456-7890", "Desktop Lenovo ThinkCentre", "Lentidão extrema, possível SSD com defeito", "pronto", 120),
    ]
    for i, (cli, tel, eq, defeito, status, mo) in enumerate(ordens):
        d = (agora - timedelta(days=3 - i)).isoformat(timespec="seconds")
        obs = "Pasta térmica ressecada e cooler da GPU com rolamento gasto. Aguardando cooler novo do fornecedor." \
            if status == "aguardando_peca" else None
        conn.execute("""INSERT INTO ordens_servico (cliente_nome, cliente_doc, cliente_telefone, equipamento, defeito,
                        status, mao_de_obra, observacoes, tecnico_id, venda_id, data_entrada, data_atualizacao)
                        VALUES (?,?,?,?,?,?,?,?,3,?,?,?)""",
                     (cli, cpf_juliana if cli == "Juliana Martins" else "", tel, eq, defeito, status, mo, obs,
                      venda_pc if cli == "Juliana Martins" else None, d, d))
    antiga_os = (agora - timedelta(days=60)).isoformat(timespec="seconds")
    conn.execute("""INSERT INTO ordens_servico (cliente_nome, cliente_doc, cliente_telefone, equipamento, defeito, status,
                    mao_de_obra, observacoes, tecnico_id, venda_id, data_entrada, data_atualizacao)
                    VALUES ('Juliana Martins', ?, '(11) 97777-5678', 'PC Gamer MouraoShop (Ryzen 5 7600 / RX 7600)',
                    'Instalação do Windows e drivers', 'entregue', 80, 'Windows 11 instalado, drivers atualizados e testes de estresse ok.',
                    3, ?, ?, ?)""", (cpf_juliana, venda_pc, antiga_os, antiga_os))

    # Compra feita pela Juliana no site, aguardando retirada
    gpu = conn.execute("SELECT * FROM produtos WHERE codigo='7891000000233'").fetchone()
    mouse = conn.execute("SELECT * FROM produtos WHERE codigo='7891000000325'").fetchone()
    s_gpu = conn.execute("SELECT id, serial FROM seriais WHERE produto_id=? AND status='disponivel' LIMIT 1", (gpu["id"],)).fetchone()
    total_site = gpu["preco_venda"] + mouse["preco_venda"]
    vid = conn.execute("""INSERT INTO vendas (data, cliente_nome, cliente_doc, subtotal, total, canal, entrega, status_pedido)
                          VALUES (?, 'Juliana Martins', ?, ?, ?, 'site', 'retirada', 'pronto')""",
                       ((agora - timedelta(days=1)).isoformat(timespec="seconds"), cpf_juliana, total_site, total_site)).lastrowid
    conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,1,?,?)",
                 (vid, gpu["id"], gpu["preco_venda"], s_gpu["serial"]))
    conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit) VALUES (?,?,1,?)",
                 (vid, mouse["id"], mouse["preco_venda"]))
    conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE id=?", (vid, s_gpu["id"]))
    conn.execute("UPDATE produtos SET estoque=estoque-1 WHERE id IN (?, ?)", (gpu["id"], mouse["id"]))
    conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas, detalhe) VALUES (?, 'credito', ?, 6, 'Visa final 1111')",
                 (vid, total_site))

    aplicar_notas(conn)
    preencher_passaportes(conn)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    criar_banco()
    print("Banco criado em", DB_PATH)
