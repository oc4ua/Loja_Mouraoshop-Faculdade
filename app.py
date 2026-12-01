"""MouraoShop - PDV + ERP para loja de informática (Flask + SQLite).

Três sites, cada um no seu endereço IP (configure em SITES):
  http://127.0.0.1:5000   loja dos compradores
  http://127.0.0.2:5000   área do vendedor (caixa, PDV, assistência)
  http://127.0.0.3:5000   administração (painel, estoque, fornecedores, relatórios)
"""
import os
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import (DB_PATH, adicionar_produtos_novos, agora_brasilia, aplicar_notas, conectar, cpf_valido, criar_banco, formatar_cpf,
                      preencher_passaportes, so_digitos)

app = Flask(__name__)
def carregar_chave_secreta():
    """Chave que protege os logins. Vem da variável de ambiente ou de um arquivo local que não vai para o GitHub."""
    import secrets
    if os.environ.get("MOURAOSHOP_SECRET"):
        return os.environ["MOURAOSHOP_SECRET"]
    arquivo = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chave_secreta")
    if not os.path.exists(arquivo):
        with open(arquivo, "w") as f:
            f.write(secrets.token_hex(32))
    with open(arquivo) as f:
        return f.read().strip()


app.secret_key = carregar_chave_secreta()
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # fotos de até 8 MB
PASTA_FOTOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "fotos")
EXTENSOES_FOTO = (".jpg", ".jpeg", ".png", ".webp")


def foto_url(p):
    """Foto enviada pelo admin ou arquivo com o código de barras como nome em static/fotos."""
    if p["foto"] and os.path.exists(os.path.join(PASTA_FOTOS, p["foto"])):
        return url_for("static", filename="fotos/" + p["foto"])
    for ext in EXTENSOES_FOTO:
        if os.path.exists(os.path.join(PASTA_FOTOS, p["codigo"] + ext)):
            return url_for("static", filename=f"fotos/{p['codigo']}{ext}")
    return None


def baixar_foto(url, pid):
    """Baixa a imagem do link informado pelo admin e salva em static/fotos. Devolve (nome, erro)."""
    import urllib.request
    if not url.lower().startswith(("http://", "https://")):
        return None, "O link precisa começar com http:// ou https://."
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (MouraoShop)"})
        with urllib.request.urlopen(pedido, timeout=15) as resp:
            tipo = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
            dados = resp.read(8 * 1024 * 1024 + 1)
    except Exception:
        return None, "Não consegui baixar a imagem desse link. Confira se o PC está com internet e se o link abre a imagem."
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(tipo)
    if not ext:
        return None, "Esse link não é de uma imagem JPG, PNG ou WEBP. Clique com o botão direito na foto e use \"Copiar endereço da imagem\"."
    if len(dados) > 8 * 1024 * 1024:
        return None, "A imagem passa de 8 MB."
    os.makedirs(PASTA_FOTOS, exist_ok=True)
    for antiga in EXTENSOES_FOTO:
        caminho = os.path.join(PASTA_FOTOS, f"produto-{pid}{antiga}")
        if os.path.exists(caminho):
            os.remove(caminho)
    nome = f"produto-{pid}{ext}"
    with open(os.path.join(PASTA_FOTOS, nome), "wb") as f:
        f.write(dados)
    return nome, None


def migrar_banco():
    """Acrescenta colunas novas em um banco criado por versão anterior, sem apagar dados."""
    conn = conectar()
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(produtos)")}
    for coluna in ("preco_antigo REAL", "foto TEXT"):
        if coluna.split()[0] not in colunas:
            conn.execute(f"ALTER TABLE produtos ADD COLUMN {coluna}")
    if "detalhe" not in {r[1] for r in conn.execute("PRAGMA table_info(pagamentos)")}:
        conn.execute("ALTER TABLE pagamentos ADD COLUMN detalhe TEXT")
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(produtos)")}
    for coluna in ("nota_jogos INTEGER", "nota_trabalho INTEGER", "video_integrado INTEGER NOT NULL DEFAULT 0"):
        if coluna.split()[0] not in colunas:
            conn.execute(f"ALTER TABLE produtos ADD COLUMN {coluna}")
    colunas_os = {r[1] for r in conn.execute("PRAGMA table_info(ordens_servico)")}
    if "venda_id" not in colunas_os:
        conn.execute("ALTER TABLE ordens_servico ADD COLUMN venda_id INTEGER REFERENCES vendas(id)")
    if "tipo" not in colunas_os:
        conn.execute("ALTER TABLE ordens_servico ADD COLUMN tipo TEXT NOT NULL DEFAULT 'conserto'")
    if "origem" not in colunas_os:
        conn.execute("ALTER TABLE ordens_servico ADD COLUMN origem TEXT NOT NULL DEFAULT 'loja'")
    if "canal" not in {r[1] for r in conn.execute("PRAGMA table_info(vendas)")}:
        # recria a tabela de vendas para aceitar vendas do site (sem vendedor), mantendo os dados
        conn.commit()
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.executescript("""
            CREATE TABLE vendas_nova (id INTEGER PRIMARY KEY AUTOINCREMENT, caixa_id INTEGER REFERENCES caixas(id),
                usuario_id INTEGER REFERENCES usuarios(id), data TEXT NOT NULL, cliente_nome TEXT, cliente_doc TEXT,
                subtotal REAL NOT NULL, desconto REAL NOT NULL DEFAULT 0, total REAL NOT NULL, troco REAL NOT NULL DEFAULT 0,
                canal TEXT NOT NULL DEFAULT 'loja', entrega TEXT, endereco TEXT, frete REAL NOT NULL DEFAULT 0, status_pedido TEXT);
            INSERT INTO vendas_nova (id, caixa_id, usuario_id, data, cliente_nome, cliente_doc, subtotal, desconto, total, troco)
                SELECT id, caixa_id, usuario_id, data, cliente_nome, cliente_doc, subtotal, desconto, total, troco FROM vendas;
            DROP TABLE vendas;
            ALTER TABLE vendas_nova RENAME TO vendas;
        """)
        conn.execute("PRAGMA foreign_keys = ON")
    if "passaporte" not in {r[1] for r in conn.execute("PRAGMA table_info(vendas)")}:
        conn.execute("ALTER TABLE vendas ADD COLUMN passaporte TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_vendas_passaporte ON vendas(passaporte)")
    adicionar_produtos_novos(conn)
    aplicar_notas(conn)
    preencher_passaportes(conn)
    conn.commit()
    conn.close()

CATEGORIAS = ["Processador", "Placa-mãe", "Memória RAM", "Armazenamento", "Placa de vídeo",
              "Fonte", "Gabinete", "Periférico", "Console", "Jogo", "Notebook", "Outros"]
STATUS_OS = {"solicitado": "Solicitado pelo cliente", "recebido": "Recebido", "em_analise": "Em análise",
             "aguardando_peca": "Aguardando peça", "pronto": "Pronto", "entregue": "Entregue"}
TIPOS_OS = {"conserto": "Conserto", "troca": "Troca"}
ETAPAS_OS = list(STATUS_OS)
FORMAS = {"dinheiro": "Dinheiro", "pix": "PIX", "debito": "Débito", "credito": "Crédito"}
# andamento dos pedidos feitos no site
ETAPAS_PEDIDO = {"retirada": [("separando", "Separando"), ("pronto", "Pronto para retirada"), ("entregue", "Retirado")],
                 "entrega": [("separando", "Separando"), ("enviado", "Enviado"), ("entregue", "Entregue")]}
FRETE_FIXO = 29.90
FRETE_GRATIS_ACIMA = 1000.00
DESCONTO_MAX_VENDEDOR = 10  # %
ETAPAS_MONTADOR = [("Processador", "cpu"), ("Placa-mãe", "placa"), ("Memória RAM", "ram"),
                   ("Armazenamento", "ssd"), ("Placa de vídeo", "gpu"), ("Fonte", "fonte"), ("Gabinete", "gabinete")]


# ================================================================ endereços dos sites
SITES = {
    "cliente": ("127.0.0.1", 5000),   # loja dos compradores
    "vendedor": ("127.0.0.2", 5000),  # área do vendedor
    "admin": ("127.0.0.3", 5000),     # administração
}
# Se o sistema não aceitar IPs 127.0.0.x diferentes, usa portas diferentes no mesmo IP
SITES_ALTERNATIVO = {"cliente": ("127.0.0.1", 5000), "vendedor": ("127.0.0.1", 5001), "admin": ("127.0.0.1", 5002)}
AREA_DO_SITE = {"cliente": "cliente", "vendedor": "vend", "admin": "admin"}


@app.before_request
def separar_sites():
    """Cada endereço só abre o seu site. Os outros caminhos respondem 'página não encontrada'."""
    site = request.environ.get("mourao.site")
    if not site or request.path.startswith("/static/"):
        return None
    if request.path == "/" and site != "cliente":
        return redirect("/admin" if site == "admin" else "/vendedor")
    if area_atual() != AREA_DO_SITE[site]:
        abort(404)


@app.errorhandler(404)
def nao_encontrada(_erro):
    return render_template("404.html"), 404


# ================================================================ utilidades
def db():
    if "db" not in g:
        g.db = conectar()
    return g.db


@app.teardown_appcontext
def fechar_db(_exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def agora():
    return agora_brasilia().isoformat(timespec="seconds")


def numero(valor, padrao=0.0):
    try:
        return float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return padrao


def somar_meses(data, meses):
    ano = data.year + (data.month - 1 + meses) // 12
    mes = (data.month - 1 + meses) % 12 + 1
    bissexto = ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0)
    dias = [31, 29 if bissexto else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mes - 1]
    return data.replace(year=ano, month=mes, day=min(data.day, dias))


@app.template_filter("brl")
def brl(valor):
    return "R$ " + f"{valor or 0:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@app.template_filter("data")
def formatar_data(iso, com_hora=True):
    if not iso:
        return "—"
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")


@app.template_filter("cpf")
def filtro_cpf(valor):
    return formatar_cpf(valor) if valor else ""


def area_atual():
    if request.path.startswith("/admin"):
        return "admin"
    if request.path.startswith("/vendedor"):
        return "vend"
    return "cliente"


def link(nome, **kwargs):
    """Gera o link da página na área atual (admin_vendas ou vend_vendas, por exemplo)."""
    return url_for(f"{area_atual()}_{nome}", **kwargs)


@app.context_processor
def contexto():
    return {"usuario": usuario_atual(), "cliente": cliente_atual(), "area": area_atual(), "link": link,
            "STATUS_OS": STATUS_OS, "TIPOS_OS": TIPOS_OS, "FORMAS": FORMAS, "ETAPAS_PEDIDO": ETAPAS_PEDIDO, "nome_status": nome_status}


def nome_status(venda):
    for chave, nome in ETAPAS_PEDIDO.get(venda["entrega"] or "retirada", []):
        if chave == venda["status_pedido"]:
            return nome
    return ""


# ================================================================ login da equipe
def usuario_atual():
    if "uid" not in session:
        return None
    if "usuario" not in g:
        g.usuario = db().execute("SELECT * FROM usuarios WHERE id=?", (session["uid"],)).fetchone()
    return g.usuario


def equipe(*perfis):
    """Protege páginas da equipe. Na área /admin só entra administrador."""
    def decorador(f):
        @wraps(f)
        def interno(*args, **kwargs):
            area = area_atual()
            u = usuario_atual()
            login_da_area = url_for("admin_login" if area == "admin" else "vend_login")
            if not u:
                return redirect(login_da_area)
            permitidos = ("admin",) if area == "admin" else (perfis or ("vendedor", "tecnico")) + ("admin",)
            if u["perfil"] not in permitidos:
                flash("Seu perfil não tem acesso a esta área.", "erro")
                return redirect(login_da_area if area == "admin" else url_for("vend_inicio"))
            return f(*args, **kwargs)
        return interno
    return decorador


def fazer_login(perfis, modelo, titulo, contas):
    if request.method == "POST":
        u = db().execute("SELECT * FROM usuarios WHERE login=?", (request.form.get("login", "").strip(),)).fetchone()
        if u and check_password_hash(u["senha_hash"], request.form.get("senha", "")):
            if u["perfil"] in perfis:
                session["uid"] = u["id"]
                return True
            flash("Este usuário não tem acesso a esta área.", "erro")
        else:
            flash("Usuário ou senha incorretos.", "erro")
    return render_template(modelo, titulo=titulo, contas=contas)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    r = fazer_login(("admin",), "login.html", "Administração", [("admin", "admin123")])
    return redirect(url_for("admin_painel")) if r is True else r


@app.route("/vendedor/login", methods=["GET", "POST"])
def vend_login():
    r = fazer_login(("vendedor", "tecnico", "admin"), "login.html", "Equipe da loja",
                    [("vendedor", "vend123"), ("tecnico", "tec123")])
    return redirect(url_for("vend_inicio")) if r is True else r


@app.route("/admin/sair")
@app.route("/vendedor/sair", endpoint="vend_sair")
def admin_sair():
    destino = url_for("admin_login") if request.path.startswith("/admin") else url_for("vend_login")
    session.pop("uid", None)
    return redirect(destino)


# ================================================================ ADMIN
@app.route("/admin")
@equipe()
def admin_painel():
    hoje = agora_brasilia().date().isoformat()
    r = db().execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM vendas WHERE date(data)=?", (hoje,)).fetchone()
    vendas_hoje, fat_hoje = r[0], r[1]
    nomes = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
    dias = []
    for i in range(6, -1, -1):
        d = (agora_brasilia() - timedelta(days=i)).date()
        v = db().execute("SELECT COALESCE(SUM(total),0) FROM vendas WHERE date(data)=?", (d.isoformat(),)).fetchone()[0]
        dias.append({"rotulo": nomes[d.weekday()], "dia": d.strftime("%d/%m"), "valor": v, "hoje": i == 0})
    maximo = max(d["valor"] for d in dias) or 1
    for d in dias:
        d["pct"] = max(2, round(d["valor"] / maximo * 100))
    semana = (agora_brasilia() - timedelta(days=7)).isoformat()
    mais_vendidos = db().execute("""
        SELECT p.nome, p.marca, SUM(i.quantidade) qtd, SUM(i.quantidade*i.preco_unit) total
        FROM venda_itens i JOIN produtos p ON p.id=i.produto_id JOIN vendas v ON v.id=i.venda_id
        WHERE v.data >= ? GROUP BY p.id ORDER BY qtd DESC, total DESC LIMIT 5""", (semana,)).fetchall()
    estoque_baixo = db().execute(
        "SELECT * FROM produtos WHERE ativo=1 AND estoque<=estoque_minimo ORDER BY estoque, nome").fetchall()
    return render_template(
        "dashboard.html", vendas_hoje=vendas_hoje, fat_hoje=fat_hoje,
        ticket=fat_hoje / vendas_hoje if vendas_hoje else 0, dias=dias, mais_vendidos=mais_vendidos,
        estoque_baixo=estoque_baixo, fat_semana=sum(d["valor"] for d in dias),
        os_abertas=db().execute("SELECT COUNT(*) FROM ordens_servico WHERE status!='entregue'").fetchone()[0],
        os_prontas=db().execute("SELECT COUNT(*) FROM ordens_servico WHERE status='pronto'").fetchone()[0],
        clientes=db().execute("SELECT COUNT(*) FROM clientes").fetchone()[0],
        site_hoje=db().execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM vendas WHERE canal='site' AND date(data)=?",
                               (hoje,)).fetchone(),
        a_separar=db().execute("SELECT COUNT(*) FROM vendas WHERE canal='site' AND status_pedido='separando'").fetchone()[0],
        pedidos_site=db().execute("""SELECT * FROM vendas WHERE canal='site' AND status_pedido!='entregue'
                                     ORDER BY data""").fetchall())


@app.route("/admin/produtos")
@equipe()
def admin_produtos():
    q, cat, baixo = request.args.get("q", "").strip(), request.args.get("categoria", ""), request.args.get("baixo")
    sql, params = "SELECT * FROM produtos WHERE ativo=1", []
    if q:
        sql += " AND (nome LIKE ? OR marca LIKE ? OR codigo=?)"
        params += [f"%{q}%", f"%{q}%", q]
    if cat:
        sql += " AND categoria=?"
        params.append(cat)
    if baixo:
        sql += " AND estoque<=estoque_minimo"
    lista = [{**{k: r[k] for k in r.keys()}, "foto_url": foto_url(r)} for r in db().execute(sql + " ORDER BY categoria, nome", params)]
    return render_template("produtos.html", produtos=lista, categorias=CATEGORIAS, q=q, cat=cat, baixo=baixo)


@app.route("/admin/produtos/novo", methods=["GET", "POST"])
@app.route("/admin/produtos/<int:pid>/editar", methods=["GET", "POST"])
@equipe()
def admin_produto_form(pid=None):
    p = db().execute("SELECT * FROM produtos WHERE id=?", (pid,)).fetchone() if pid else None
    if request.method == "POST":
        f = request.form
        campos = (f["codigo"].strip(), f["nome"].strip(), f["marca"].strip(), f["categoria"],
                  numero(f.get("preco_custo")), numero(f.get("preco_venda")), int(numero(f.get("garantia_meses"))),
                  int(numero(f.get("estoque_minimo"))), 1 if f.get("tem_serial") else 0, f.get("socket") or None,
                  f.get("tipo_memoria") or None, int(numero(f.get("consumo_w"))), int(numero(f.get("potencia_w"))))
        notas = (int(numero(f.get("nota_jogos"))) or None, int(numero(f.get("nota_trabalho"))) or None,
                 1 if f.get("video_integrado") else 0)
        antigo = numero(f.get("preco_antigo")) or None
        if antigo and antigo <= campos[5]:
            antigo = None  # só é promoção se o preço "de" for maior que o atual
        campos += (antigo,)
        try:
            if p:
                db().execute("""UPDATE produtos SET codigo=?, nome=?, marca=?, categoria=?, preco_custo=?, preco_venda=?,
                                garantia_meses=?, estoque_minimo=?, tem_serial=?, socket=?, tipo_memoria=?, consumo_w=?,
                                potencia_w=?, preco_antigo=? WHERE id=?""", campos + (pid,))
            else:
                db().execute("""INSERT INTO produtos (codigo, nome, marca, categoria, preco_custo, preco_venda,
                                garantia_meses, estoque_minimo, tem_serial, socket, tipo_memoria, consumo_w, potencia_w,
                                preco_antigo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", campos)
            pid_salvo = pid or db().execute("SELECT id FROM produtos WHERE codigo=?", (campos[0],)).fetchone()["id"]
            db().execute("UPDATE produtos SET nota_jogos=?, nota_trabalho=?, video_integrado=? WHERE id=?", notas + (pid_salvo,))
            arquivo = request.files.get("foto")
            if arquivo and arquivo.filename:
                ext = os.path.splitext(arquivo.filename)[1].lower()
                if ext not in EXTENSOES_FOTO:
                    db().commit()
                    flash("Produto salvo, mas a foto precisa ser JPG, PNG ou WEBP.", "aviso")
                    return redirect(url_for("admin_produto_form", pid=pid_salvo))
                os.makedirs(PASTA_FOTOS, exist_ok=True)
                nome = f"produto-{pid_salvo}{ext}"
                for antiga in EXTENSOES_FOTO:  # apaga foto anterior com outra extensão
                    caminho = os.path.join(PASTA_FOTOS, f"produto-{pid_salvo}{antiga}")
                    if os.path.exists(caminho):
                        os.remove(caminho)
                arquivo.save(os.path.join(PASTA_FOTOS, nome))
                db().execute("UPDATE produtos SET foto=? WHERE id=?", (nome, pid_salvo))
            elif request.form.get("foto_url", "").strip():
                nome, erro = baixar_foto(request.form["foto_url"].strip(), pid_salvo)
                if erro:
                    db().commit()
                    flash("Produto salvo, mas a foto não: " + erro, "aviso")
                    return redirect(url_for("admin_produto_form", pid=pid_salvo))
                db().execute("UPDATE produtos SET foto=? WHERE id=?", (nome, pid_salvo))
            elif request.form.get("remover_foto") and p and p["foto"]:
                caminho = os.path.join(PASTA_FOTOS, p["foto"])
                if os.path.exists(caminho):
                    os.remove(caminho)
                db().execute("UPDATE produtos SET foto=NULL WHERE id=?", (pid_salvo,))
            db().commit()
            flash("Produto salvo." if p else "Produto salvo. Para ter estoque, registre uma entrada de mercadoria.", "ok")
            return redirect(url_for("admin_produtos"))
        except Exception:
            db().rollback()
            flash("Já existe um produto com esse código de barras.", "erro")
    return render_template("produto_form.html", p=p, categorias=CATEGORIAS, foto=foto_url(p) if p else None)


@app.route("/admin/produtos/<int:pid>")
@equipe()
def admin_produto_ver(pid):
    p = db().execute("SELECT * FROM produtos WHERE id=?", (pid,)).fetchone()
    if not p:
        return redirect(url_for("admin_produtos"))
    seriais = db().execute("SELECT * FROM seriais WHERE produto_id=? ORDER BY status, serial", (pid,)).fetchall()
    entradas = db().execute("""SELECT e.*, f.nome fornecedor FROM entradas e LEFT JOIN fornecedores f ON f.id=e.fornecedor_id
                               WHERE produto_id=? ORDER BY data DESC""", (pid,)).fetchall()
    return render_template("produto_ver.html", p=p, seriais=seriais, entradas=entradas)


@app.route("/admin/entradas", methods=["GET", "POST"])
@equipe()
def admin_entradas():
    if request.method == "POST":
        f = request.form
        p = db().execute("SELECT * FROM produtos WHERE id=?", (f.get("produto_id"),)).fetchone()
        if not p:
            flash("Escolha o produto que chegou.", "erro")
            return redirect(url_for("admin_entradas"))
        qtd = int(numero(f.get("quantidade")))
        seriais = [s.strip().upper() for s in f.get("seriais", "").splitlines() if s.strip()]
        if p["tem_serial"]:
            qtd = len(seriais)
            repetidos = [s for s in seriais if db().execute("SELECT 1 FROM seriais WHERE serial=?", (s,)).fetchone()]
            if not seriais:
                flash(f"{p['nome']} exige número de série. Informe um serial por linha.", "erro")
                return redirect(url_for("admin_entradas"))
            if repetidos or len(set(seriais)) != len(seriais):
                flash("Há seriais repetidos ou já cadastrados: " + (", ".join(repetidos) or "verifique a lista"), "erro")
                return redirect(url_for("admin_entradas"))
        if qtd <= 0:
            flash("Informe uma quantidade maior que zero.", "erro")
            return redirect(url_for("admin_entradas"))
        custo = numero(f.get("custo_unit")) or p["preco_custo"]
        cur = db().execute("""INSERT INTO entradas (fornecedor_id, produto_id, quantidade, custo_unit, data, usuario_id)
                              VALUES (?,?,?,?,?,?)""", (f.get("fornecedor_id") or None, p["id"], qtd, custo, agora(), session["uid"]))
        for s in seriais:
            db().execute("INSERT INTO seriais (produto_id, serial, entrada_id) VALUES (?,?,?)", (p["id"], s, cur.lastrowid))
        db().execute("UPDATE produtos SET estoque=estoque+?, preco_custo=? WHERE id=?", (qtd, custo, p["id"]))
        db().commit()
        flash(f"Entrada registrada: {qtd} un. de {p['nome']}.", "ok")
        return redirect(url_for("admin_entradas"))
    lista = db().execute("""SELECT e.*, p.nome produto, f.nome fornecedor FROM entradas e JOIN produtos p ON p.id=e.produto_id
                            LEFT JOIN fornecedores f ON f.id=e.fornecedor_id ORDER BY e.data DESC, e.id DESC LIMIT 30""").fetchall()
    prods = db().execute("SELECT id, nome, marca, tem_serial, preco_custo FROM produtos WHERE ativo=1 ORDER BY categoria, nome").fetchall()
    forn = db().execute("SELECT * FROM fornecedores ORDER BY nome").fetchall()
    return render_template("entradas.html", entradas=lista, produtos=prods, fornecedores=forn)


@app.route("/admin/fornecedores", methods=["GET", "POST"])
@equipe()
def admin_fornecedores():
    if request.method == "POST":
        f = request.form
        db().execute("INSERT INTO fornecedores (nome, cnpj, telefone, email) VALUES (?,?,?,?)",
                     (f["nome"].strip(), f.get("cnpj", "").strip(), f.get("telefone", "").strip(), f.get("email", "").strip()))
        db().commit()
        flash("Fornecedor cadastrado.", "ok")
        return redirect(url_for("admin_fornecedores"))
    lista = db().execute("""SELECT f.*, (SELECT COUNT(*) FROM entradas WHERE fornecedor_id=f.id) n_entradas
                            FROM fornecedores f ORDER BY nome""").fetchall()
    return render_template("fornecedores.html", fornecedores=lista)


@app.route("/admin/caixas")
@equipe()
def admin_caixas():
    lista = db().execute("""SELECT c.*, u.nome, (SELECT COALESCE(SUM(total),0) FROM vendas WHERE caixa_id=c.id) vendido
                            FROM caixas c JOIN usuarios u ON u.id=c.usuario_id ORDER BY c.abertura DESC LIMIT 50""").fetchall()
    return render_template("admin_caixas.html", caixas=lista)


@app.route("/admin/clientes")
@equipe()
def admin_clientes():
    lista = db().execute("""SELECT c.*, (SELECT COUNT(*) FROM vendas WHERE cliente_doc=c.cpf) compras,
                            (SELECT COALESCE(SUM(total),0) FROM vendas WHERE cliente_doc=c.cpf) gasto
                            FROM clientes c ORDER BY nome""").fetchall()
    return render_template("admin_clientes.html", clientes=lista)


# ================================================================ páginas comuns (admin e vendedor)
@app.route("/admin/vendas", endpoint="admin_vendas")
@app.route("/vendedor/vendas", endpoint="vend_vendas")
@equipe("vendedor")
def vendas():
    canal = request.args.get("canal", "")
    filtro = "WHERE v.canal=?" if canal in ("loja", "site") else ""
    lista = db().execute(f"""SELECT v.*, COALESCE(u.nome, 'Loja online') vendedor,
                            (SELECT SUM(quantidade) FROM venda_itens WHERE venda_id=v.id) itens,
                            (SELECT GROUP_CONCAT(forma, ', ') FROM pagamentos WHERE venda_id=v.id) formas
                            FROM vendas v LEFT JOIN usuarios u ON u.id=v.usuario_id {filtro}
                            ORDER BY v.data DESC LIMIT 100""", (canal,) if filtro else ()).fetchall()
    contagem = {r["canal"]: r["n"] for r in db().execute("SELECT canal, COUNT(*) n FROM vendas GROUP BY canal")}
    return render_template("vendas.html", vendas=lista, canal=canal, contagem=contagem)


@app.route("/admin/vendas/<int:vid>", methods=["GET", "POST"], endpoint="admin_comprovante")
@app.route("/vendedor/vendas/<int:vid>", endpoint="vend_comprovante")
@equipe("vendedor")
def comprovante(vid):
    v = db().execute("""SELECT v.*, COALESCE(u.nome, 'Loja online') vendedor FROM vendas v
                        LEFT JOIN usuarios u ON u.id=v.usuario_id WHERE v.id=?""", (vid,)).fetchone()
    if not v:
        return redirect(link("vendas"))
    if request.method == "POST" and v["canal"] == "site":
        novo = request.form.get("status_pedido")
        if novo in dict(ETAPAS_PEDIDO[v["entrega"] or "retirada"]):
            db().execute("UPDATE vendas SET status_pedido=? WHERE id=?", (novo, vid))
            db().commit()
            flash("Andamento do pedido atualizado. O cliente já vê na conta dele.", "ok")
        return redirect(url_for("admin_comprovante", vid=vid))
    return render_template("comprovante.html", v=v, itens=itens_com_garantia(vid),
                           pagamentos=db().execute("SELECT * FROM pagamentos WHERE venda_id=?", (vid,)).fetchall())


@app.route("/admin/os", endpoint="admin_os_lista")
@app.route("/vendedor/os", endpoint="vend_os_lista")
@equipe("tecnico", "vendedor")
def os_lista():
    filtro = request.args.get("status", "")
    sql = """SELECT o.*, u.nome tecnico, (SELECT COALESCE(SUM(quantidade*preco_unit),0) FROM os_pecas WHERE os_id=o.id) pecas
             FROM ordens_servico o LEFT JOIN usuarios u ON u.id=o.tecnico_id"""
    params = []
    if filtro in STATUS_OS:
        sql += " WHERE o.status=?"
        params.append(filtro)
    lista = db().execute(sql + " ORDER BY o.data_atualizacao DESC", params).fetchall()
    contagem = {r["status"]: r["n"] for r in db().execute("SELECT status, COUNT(*) n FROM ordens_servico GROUP BY status")}
    return render_template("os_lista.html", ordens=lista, filtro=filtro, contagem=contagem)


@app.route("/vendedor/os/nova", methods=["GET", "POST"], endpoint="vend_os_nova")
@equipe("tecnico", "vendedor")
def os_nova():
    if request.method == "POST":
        f = request.form
        doc = so_digitos(f.get("cliente_doc"))
        if doc and not cpf_valido(doc):
            flash("O CPF informado não é válido. Corrija ou deixe em branco.", "erro")
            return redirect(url_for("vend_os_nova"))
        venda_ref = db().execute("SELECT id FROM vendas WHERE id=? AND cliente_doc=? AND passaporte IS NOT NULL",
                                 (f.get("venda_id") or 0, doc)).fetchone() if doc else None
        tipo = f.get("tipo") if f.get("tipo") in TIPOS_OS else "conserto"
        cur = db().execute("""INSERT INTO ordens_servico (cliente_nome, cliente_doc, cliente_telefone, equipamento, defeito,
                              tecnico_id, venda_id, tipo, data_entrada, data_atualizacao) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                           (f["cliente_nome"].strip(), doc, f.get("cliente_telefone", "").strip(), f["equipamento"].strip(),
                            f["defeito"].strip(), f.get("tecnico_id") or None, venda_ref["id"] if venda_ref else None,
                            tipo, agora(), agora()))
        db().commit()
        flash(f"OS #{cur.lastrowid} aberta.", "ok")
        return redirect(url_for("vend_os_ver", oid=cur.lastrowid))
    tecnicos = db().execute("SELECT * FROM usuarios WHERE perfil IN ('tecnico','admin')").fetchall()
    return render_template("os_nova.html", tecnicos=tecnicos)


@app.route("/admin/os/<int:oid>", methods=["GET", "POST"], endpoint="admin_os_ver")
@app.route("/vendedor/os/<int:oid>", methods=["GET", "POST"], endpoint="vend_os_ver")
@equipe("tecnico", "vendedor")
def os_ver(oid):
    conn = db()
    o = conn.execute("SELECT o.*, u.nome tecnico FROM ordens_servico o LEFT JOIN usuarios u ON u.id=o.tecnico_id WHERE o.id=?",
                     (oid,)).fetchone()
    if not o:
        return redirect(link("os_lista"))
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "atualizar":
            status = request.form.get("status") if request.form.get("status") in STATUS_OS else o["status"]
            conn.execute("UPDATE ordens_servico SET status=?, mao_de_obra=?, observacoes=?, data_atualizacao=? WHERE id=?",
                         (status, numero(request.form.get("mao_de_obra")), request.form.get("observacoes", ""), agora(), oid))
            flash("Ordem de serviço atualizada. O cliente já vê o novo andamento na conta dele.", "ok")
        elif acao == "peca":
            p = conn.execute("SELECT * FROM produtos WHERE id=?", (request.form.get("produto_id"),)).fetchone()
            serial = (request.form.get("serial") or "").strip().upper() or None
            if not p:
                flash("Escolha uma peça.", "erro")
            else:
                qtd = 1 if p["tem_serial"] else max(1, int(numero(request.form.get("quantidade"), 1)))
                if p["tem_serial"] and not conn.execute(
                        "SELECT 1 FROM seriais WHERE serial=? AND produto_id=? AND status='disponivel'", (serial, p["id"])).fetchone():
                    flash("Escolha um número de série disponível para esta peça.", "erro")
                elif qtd > p["estoque"]:
                    flash(f"Estoque insuficiente de {p['nome']}.", "erro")
                else:
                    conn.execute("INSERT INTO os_pecas (os_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,?,?,?)",
                                 (oid, p["id"], qtd, p["preco_venda"], serial))
                    conn.execute("UPDATE produtos SET estoque=estoque-? WHERE id=?", (qtd, p["id"]))
                    if serial:
                        conn.execute("UPDATE seriais SET status='usado_os', os_id=? WHERE serial=?", (oid, serial))
                    conn.execute("UPDATE ordens_servico SET data_atualizacao=? WHERE id=?", (agora(), oid))
                    flash(f"{p['nome']} adicionada à OS e baixada do estoque.", "ok")
        conn.commit()
        return redirect(link("os_ver", oid=oid))
    pecas = conn.execute("SELECT op.*, p.nome, p.marca FROM os_pecas op JOIN produtos p ON p.id=op.produto_id WHERE os_id=?",
                         (oid,)).fetchall()
    prods = [produto_json(p) for p in conn.execute("SELECT * FROM produtos WHERE ativo=1 AND estoque>0 ORDER BY categoria, nome")]
    return render_template("os_ver.html", o=o, pecas=pecas, total_pecas=sum(p["quantidade"] * p["preco_unit"] for p in pecas),
                           produtos=prods)


@app.route("/vendedor/garantia", endpoint="vend_garantia")
@equipe("vendedor", "tecnico")
def garantia():
    serial = request.args.get("serial", "").strip().upper()
    info = None
    if serial:
        s = db().execute("""SELECT s.*, p.nome, p.marca, p.garantia_meses FROM seriais s JOIN produtos p ON p.id=s.produto_id
                            WHERE s.serial=?""", (serial,)).fetchone()
        if s:
            info = {"s": s}
            if s["venda_id"]:
                v = db().execute("SELECT * FROM vendas WHERE id=?", (s["venda_id"],)).fetchone()
                ate = somar_meses(datetime.fromisoformat(v["data"]), s["garantia_meses"])
                info.update(venda=v, ate=ate.strftime("%d/%m/%Y"), valida=ate >= agora_brasilia(), dias=(ate - agora_brasilia()).days)
    exemplos = db().execute("SELECT serial FROM seriais WHERE status='vendido' ORDER BY RANDOM() LIMIT 3").fetchall()
    return render_template("garantia.html", serial=serial, info=info, exemplos=exemplos)


# ================================================================ VENDEDOR
def caixa_aberto():
    return db().execute("SELECT * FROM caixas WHERE usuario_id=? AND status='aberto'", (session["uid"],)).fetchone()


def valor_esperado_caixa(caixa_id):
    c = db().execute("SELECT valor_inicial FROM caixas WHERE id=?", (caixa_id,)).fetchone()
    dinheiro = db().execute("""SELECT COALESCE(SUM(p.valor),0) FROM pagamentos p JOIN vendas v ON v.id=p.venda_id
                               WHERE v.caixa_id=? AND p.forma='dinheiro'""", (caixa_id,)).fetchone()[0]
    mov = {t: db().execute("SELECT COALESCE(SUM(valor),0) FROM movimentos_caixa WHERE caixa_id=? AND tipo=?",
                           (caixa_id, t)).fetchone()[0] for t in ("sangria", "suprimento")}
    return round(c["valor_inicial"] + dinheiro + mov["suprimento"] - mov["sangria"], 2)


@app.route("/vendedor")
@equipe()
def vend_inicio():
    return redirect(url_for("vend_os_lista" if usuario_atual()["perfil"] == "tecnico" else "vend_pdv"))


@app.route("/vendedor/caixa", methods=["GET", "POST"])
@equipe("vendedor")
def vend_caixa():
    c = caixa_aberto()
    if request.method == "POST" and not c:
        valor = numero(request.form.get("valor_inicial"))
        db().execute("INSERT INTO caixas (usuario_id, abertura, valor_inicial) VALUES (?,?,?)", (session["uid"], agora(), valor))
        db().commit()
        flash(f"Caixa aberto com {brl(valor)} de troco inicial.", "ok")
        return redirect(url_for("vend_pdv"))
    resumo = None
    if c:
        vc = db().execute("SELECT COUNT(*), COALESCE(SUM(total),0) FROM vendas WHERE caixa_id=?", (c["id"],)).fetchone()
        resumo = {"qtd": vc[0], "total": vc[1], "esperado": valor_esperado_caixa(c["id"]),
                  "por_forma": db().execute("""SELECT p.forma, SUM(p.valor) total FROM pagamentos p JOIN vendas v ON v.id=p.venda_id
                                               WHERE v.caixa_id=? GROUP BY p.forma""", (c["id"],)).fetchall(),
                  "movimentos": db().execute("SELECT * FROM movimentos_caixa WHERE caixa_id=? ORDER BY data", (c["id"],)).fetchall()}
    historico = db().execute("""SELECT c.*, u.nome FROM caixas c JOIN usuarios u ON u.id=c.usuario_id
                                WHERE c.status='fechado' AND c.usuario_id=? ORDER BY c.fechamento DESC LIMIT 5""",
                             (session["uid"],)).fetchall()
    return render_template("caixa.html", caixa=c, resumo=resumo, historico=historico)


@app.route("/vendedor/caixa/movimento", methods=["POST"])
@equipe("vendedor")
def vend_caixa_movimento():
    c, valor, tipo = caixa_aberto(), numero(request.form.get("valor")), request.form.get("tipo")
    if not c or valor <= 0 or tipo not in ("sangria", "suprimento"):
        flash("Informe um valor maior que zero com o caixa aberto.", "erro")
    elif tipo == "sangria" and valor > valor_esperado_caixa(c["id"]):
        flash("A sangria é maior que o dinheiro disponível no caixa.", "erro")
    else:
        db().execute("INSERT INTO movimentos_caixa (caixa_id, tipo, valor, descricao, data) VALUES (?,?,?,?,?)",
                     (c["id"], tipo, valor, request.form.get("descricao", ""), agora()))
        db().commit()
        flash(f"{tipo.capitalize()} de {brl(valor)} registrada.", "ok")
    return redirect(url_for("vend_caixa"))


@app.route("/vendedor/caixa/fechar", methods=["POST"])
@equipe("vendedor")
def vend_caixa_fechar():
    c = caixa_aberto()
    if c:
        esperado, contado = valor_esperado_caixa(c["id"]), numero(request.form.get("valor_contado"))
        db().execute("UPDATE caixas SET status='fechado', fechamento=?, valor_esperado=?, valor_contado=? WHERE id=?",
                     (agora(), esperado, contado, c["id"]))
        db().commit()
        dif = round(contado - esperado, 2)
        msg = "sem diferença" if dif == 0 else (f"sobra de {brl(dif)}" if dif > 0 else f"falta de {brl(-dif)}")
        flash(f"Caixa fechado. Esperado {brl(esperado)}, contado {brl(contado)}: {msg}.", "ok" if dif == 0 else "aviso")
    return redirect(url_for("vend_caixa"))


@app.route("/vendedor/pdv")
@equipe("vendedor")
def vend_pdv():
    if not caixa_aberto():
        flash("Abra o caixa para começar a vender.", "aviso")
        return redirect(url_for("vend_caixa"))
    limite = 100 if usuario_atual()["perfil"] == "admin" else DESCONTO_MAX_VENDEDOR
    return render_template("pdv.html", desconto_max=limite, orcamento_id=request.args.get("orcamento", ""))


def produto_json(p):
    d = {k: p[k] for k in p.keys()}
    if p["tem_serial"]:
        d["seriais"] = [r["serial"] for r in db().execute(
            "SELECT serial FROM seriais WHERE produto_id=? AND status='disponivel' ORDER BY serial", (p["id"],))]
    return d


@app.route("/vendedor/api/produtos")
@equipe("vendedor")
def vend_api_produtos():
    q = request.args.get("q", "").strip()
    if q:
        s = db().execute("""SELECT s.serial, s.produto_id FROM seriais s WHERE s.serial=? AND s.status='disponivel'""",
                         (q.upper(),)).fetchone()
        if s:
            p = db().execute("SELECT * FROM produtos WHERE id=?", (s["produto_id"],)).fetchone()
            return jsonify(produtos=[produto_json(p)], serial=s["serial"])
    sql, params = "SELECT * FROM produtos WHERE ativo=1", []
    if q:
        sql += " AND (nome LIKE ? OR marca LIKE ? OR categoria LIKE ? OR codigo = ?)"
        params += [f"%{q}%"] * 3 + [q]
    return jsonify(produtos=[produto_json(p) for p in db().execute(sql + " ORDER BY categoria, preco_venda LIMIT 40", params)],
                   serial=None)


@app.route("/vendedor/api/clientes")
@equipe("vendedor", "tecnico")
def vend_api_cliente():
    cpf = so_digitos(request.args.get("cpf"))
    c = db().execute("SELECT nome, telefone FROM clientes WHERE cpf=?", (cpf,)).fetchone()
    ultima = db().execute("SELECT cliente_nome FROM vendas WHERE cliente_doc=? AND cliente_nome!='' ORDER BY data DESC",
                          (cpf,)).fetchone() if cpf else None
    compras = []
    if cpf:
        for v in db().execute("SELECT id FROM vendas WHERE cliente_doc=? ORDER BY data DESC", (cpf,)):
            for i in itens_com_garantia(v["id"]):
                p = db().execute("SELECT * FROM produtos WHERE id=?", (i["produto_id"],)).fetchone()
                compras.append({"nome": i["nome"], "marca": i["marca"], "categoria": i["categoria"], "serial": i["serial"],
                                "data": formatar_data(i["data"], False), "garantia_ate": i["garantia_ate"],
                                "valida": i["valida"], "foto": foto_url(p), "venda_id": i["venda_id"]})
    pcs = [{"venda_id": v["id"], "passaporte": v["passaporte"], "data": formatar_data(v["data"], False),
            "resumo": resumo_pc(v["id"])} for v in db().execute(
        "SELECT * FROM vendas WHERE cliente_doc=? AND passaporte IS NOT NULL ORDER BY data DESC", (cpf,))] if cpf else []
    return jsonify(cliente={"nome": c["nome"], "telefone": c["telefone"]} if c else None,
                   nome_compras=ultima["cliente_nome"] if ultima else None, compras=compras, pcs=pcs)


@app.route("/vendedor/api/vendas", methods=["POST"])
@equipe("vendedor")
def vend_api_vendas():
    c = caixa_aberto()
    if not c:
        return jsonify(erro="O caixa está fechado. Abra o caixa para vender."), 400
    dados = request.get_json(silent=True) or {}
    itens = dados.get("itens", [])
    if not itens:
        return jsonify(erro="Adicione pelo menos um produto."), 400
    conn = db()
    subtotal, linhas, usados, qtd_por_produto = 0, [], set(), {}
    for it in itens:
        p = conn.execute("SELECT * FROM produtos WHERE id=? AND ativo=1", (it.get("produto_id"),)).fetchone()
        if not p:
            return jsonify(erro="Produto não encontrado."), 400
        qtd = int(it.get("quantidade", 1))
        if qtd < 1:
            return jsonify(erro=f"Quantidade inválida para {p['nome']}."), 400
        serial = None
        if p["tem_serial"]:
            qtd = 1
            serial = (it.get("serial") or "").strip().upper()
            if not serial:
                return jsonify(erro=f"Informe o número de série de {p['nome']}."), 400
            if serial in usados:
                return jsonify(erro=f"O serial {serial} foi informado duas vezes."), 400
            if not conn.execute("SELECT 1 FROM seriais WHERE serial=? AND produto_id=? AND status='disponivel'",
                                (serial, p["id"])).fetchone():
                return jsonify(erro=f"O serial {serial} não está disponível para {p['nome']}."), 400
            usados.add(serial)
        qtd_por_produto[p["id"]] = qtd_por_produto.get(p["id"], 0) + qtd
        if qtd_por_produto[p["id"]] > p["estoque"]:
            return jsonify(erro=f"Estoque insuficiente de {p['nome']} (disponível: {p['estoque']})."), 400
        subtotal += p["preco_venda"] * qtd
        linhas.append((p, qtd, serial))
    subtotal = round(subtotal, 2)

    desc = dados.get("desconto") or {}
    dv = numero(desc.get("valor"))
    desconto = round(subtotal * dv / 100 if desc.get("tipo") == "percent" else dv, 2)
    limite = 100 if usuario_atual()["perfil"] == "admin" else DESCONTO_MAX_VENDEDOR
    if desconto < 0 or desconto > subtotal * limite / 100 + 0.001:
        return jsonify(erro=f"O desconto máximo permitido para o seu perfil é {limite}%."), 400
    total = round(subtotal - desconto, 2)

    pagamentos = dados.get("pagamentos", [])
    if any(p.get("forma") not in FORMAS or numero(p.get("valor")) <= 0 for p in pagamentos):
        return jsonify(erro="Há um pagamento inválido na lista."), 400
    nao_dinheiro = round(sum(numero(p["valor"]) for p in pagamentos if p["forma"] != "dinheiro"), 2)
    recebido = round(sum(numero(p["valor"]) for p in pagamentos if p["forma"] == "dinheiro"), 2)
    if nao_dinheiro > total + 0.001:
        return jsonify(erro="PIX e cartão passam do total. Só pagamento em dinheiro pode gerar troco."), 400
    dinheiro_aplicado = round(total - nao_dinheiro, 2)
    troco = round(recebido - dinheiro_aplicado, 2)
    if troco < -0.001:
        return jsonify(erro=f"Faltam {brl(-troco)} para completar o pagamento."), 400

    doc = so_digitos(dados.get("cliente_doc"))
    if doc and len(doc) not in (11, 14):
        return jsonify(erro="CPF deve ter 11 dígitos e CNPJ 14. Confira o documento do cliente."), 400
    if len(doc) == 11 and not cpf_valido(doc):
        return jsonify(erro="O CPF informado não é válido."), 400
    nome_cliente = (dados.get("cliente_nome") or "").strip()
    cadastro = conn.execute("SELECT nome FROM clientes WHERE cpf=?", (doc,)).fetchone() if doc else None
    if cadastro and not nome_cliente:
        nome_cliente = cadastro["nome"]

    vid = conn.execute("""INSERT INTO vendas (caixa_id, usuario_id, data, cliente_nome, cliente_doc, subtotal, desconto, total, troco)
                          VALUES (?,?,?,?,?,?,?,?,?)""",
                       (c["id"], session["uid"], agora(), nome_cliente, doc, subtotal, desconto, total, max(troco, 0))).lastrowid
    for p, qtd, serial in linhas:
        conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,?,?,?)",
                     (vid, p["id"], qtd, p["preco_venda"], serial))
        conn.execute("UPDATE produtos SET estoque=estoque-? WHERE id=?", (qtd, p["id"]))
        if serial:
            conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE serial=?", (vid, serial))
    for pg in pagamentos:
        if pg["forma"] != "dinheiro":
            parcelas = max(1, min(12, int(pg.get("parcelas") or 1))) if pg["forma"] == "credito" else 1
            conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas) VALUES (?,?,?,?)",
                         (vid, pg["forma"], numero(pg["valor"]), parcelas))
    if dinheiro_aplicado > 0:
        conn.execute("INSERT INTO pagamentos (venda_id, forma, valor) VALUES (?, 'dinheiro', ?)", (vid, dinheiro_aplicado))
    if dados.get("orcamento_id"):
        conn.execute("UPDATE orcamentos SET status='convertido' WHERE id=?", (dados["orcamento_id"],))
    preencher_passaportes(conn)
    conn.commit()
    return jsonify(ok=True, venda_id=vid, troco=max(troco, 0))


@app.route("/vendedor/orcamentos")
@equipe("vendedor")
def vend_orcamentos():
    lista = db().execute("""SELECT o.*, c.telefone FROM orcamentos o LEFT JOIN clientes c ON c.id=o.cliente_id
                            ORDER BY o.status='aberto' DESC, o.data DESC""").fetchall()
    return render_template("orcamentos.html", orcamentos=lista, hoje=agora_brasilia().date().isoformat())


@app.route("/vendedor/orcamentos/<int:oid>")
@equipe("vendedor")
def vend_orcamento_ver(oid):
    o = db().execute("SELECT * FROM orcamentos WHERE id=?", (oid,)).fetchone()
    if not o:
        return redirect(url_for("vend_orcamentos"))
    return render_template("orcamento.html", o=o, itens=itens_orcamento(oid))


@app.route("/vendedor/api/orcamentos/<int:oid>")
@equipe("vendedor")
def vend_api_orcamento(oid):
    o = db().execute("SELECT * FROM orcamentos WHERE id=?", (oid,)).fetchone()
    if not o:
        return jsonify(erro="Orçamento não encontrado."), 404
    itens = db().execute("""SELECT p.*, i.quantidade AS qtd_orc FROM orcamento_itens i JOIN produtos p ON p.id=i.produto_id
                            WHERE i.orcamento_id=?""", (oid,)).fetchall()
    return jsonify(cliente_nome=o["cliente_nome"], cliente_doc=formatar_cpf(o["cliente_doc"] or ""),
                   itens=[{**produto_json(p), "quantidade": p["qtd_orc"]} for p in itens])


def itens_orcamento(oid):
    return db().execute("""SELECT p.*, i.preco_unit, i.quantidade FROM orcamento_itens i JOIN produtos p ON p.id=i.produto_id
                           WHERE i.orcamento_id=?""", (oid,)).fetchall()


def itens_com_garantia(vid):
    itens = []
    for i in db().execute("""SELECT i.*, i.id item_id, p.nome, p.marca, p.categoria, p.garantia_meses, v.data FROM venda_itens i
                             JOIN produtos p ON p.id=i.produto_id JOIN vendas v ON v.id=i.venda_id WHERE i.venda_id=?""", (vid,)):
        ate = somar_meses(datetime.fromisoformat(i["data"]), i["garantia_meses"])
        d = {k: i[k] for k in i.keys()}
        d.update(garantia_ate=ate.strftime("%d/%m/%Y"), valida=ate >= agora_brasilia(), dias=(ate - agora_brasilia()).days)
        itens.append(d)
    return itens


# ================================================================ SITE DO CLIENTE
def cliente_atual():
    if "cliente_id" not in session:
        return None
    if "cliente" not in g:
        g.cliente = db().execute("SELECT * FROM clientes WHERE id=?", (session["cliente_id"],)).fetchone()
    return g.cliente


def requer_cliente(f):
    @wraps(f)
    def interno(*args, **kwargs):
        if not cliente_atual():
            return redirect(url_for("cliente_entrar", proximo=request.path))
        return f(*args, **kwargs)
    return interno


def verificar_compatibilidade(pecas):
    problemas = []
    cpu, placa, ram, fonte = (pecas.get(k) for k in ("cpu", "placa", "ram", "fonte"))
    if cpu and placa and cpu["socket"] != placa["socket"]:
        problemas.append(f"O processador usa soquete {cpu['socket']}, mas a placa-mãe é {placa['socket']}.")
    if ram and placa and ram["tipo_memoria"] != placa["tipo_memoria"]:
        problemas.append(f"A memória é {ram['tipo_memoria']}, mas a placa-mãe aceita {placa['tipo_memoria']}.")
    consumo = 75 + sum((p["consumo_w"] or 0) for p in pecas.values())
    if fonte and fonte["potencia_w"] < int(consumo * 1.3):
        problemas.append(f"A fonte de {fonte['potencia_w']} W é fraca para este PC. Use {int(consumo * 1.3)} W ou mais.")
    return problemas, consumo


@app.route("/montar")
def cliente_montar():
    grupos = {chave: [{k: p[k] for k in p.keys()} for p in db().execute(
        "SELECT * FROM produtos WHERE categoria=? AND ativo=1 ORDER BY preco_venda", (cat,))]
        for cat, chave in ETAPAS_MONTADOR}
    return render_template("cliente_montar.html", etapas=ETAPAS_MONTADOR, grupos=grupos, desempenho=dados_desempenho(),
                           RESOLUCOES=RESOLUCOES)


@app.route("/montar/comprar", methods=["POST"])
def cliente_montar_comprar():
    pecas = {}
    for chave, pid in ((request.get_json(silent=True) or {}).get("pecas") or {}).items():
        p = db().execute("SELECT * FROM produtos WHERE id=? AND ativo=1", (pid,)).fetchone() if pid else None
        if p:
            pecas[chave] = p
    if not pecas:
        return jsonify(erro="Escolha pelo menos uma peça."), 400
    problemas, _ = verificar_compatibilidade(pecas)
    if problemas:
        return jsonify(erro="Corrija antes de comprar: " + " ".join(problemas)), 400
    esgotados = [p["nome"] for p in pecas.values() if p["estoque"] < 1]
    if esgotados:
        return jsonify(erro="Sem estoque: " + ", ".join(esgotados)), 400
    carrinho = session.get("carrinho", {})
    for p in pecas.values():
        carrinho[str(p["id"])] = min(carrinho.get(str(p["id"]), 0) + 1, p["estoque"])
    session["carrinho"] = carrinho
    return jsonify(ok=True, ir=url_for("loja_checkout"))


@app.route("/conta/entrar", methods=["GET", "POST"])
def cliente_entrar():
    proximo = request.args.get("proximo") or url_for("cliente_conta")
    if not proximo.startswith("/"):
        proximo = url_for("cliente_conta")
    if request.method == "POST":
        c = db().execute("SELECT * FROM clientes WHERE cpf=?", (so_digitos(request.form.get("cpf")),)).fetchone()
        if c and check_password_hash(c["senha_hash"], request.form.get("senha", "")):
            session["cliente_id"] = c["id"]
            return redirect(proximo)
        flash("CPF ou senha incorretos.", "erro")
    return render_template("cliente_entrar.html", proximo=proximo)


@app.route("/conta/cadastro", methods=["GET", "POST"])
def cliente_cadastro():
    dados = request.form if request.method == "POST" else {}
    proximo = request.args.get("proximo") or url_for("cliente_conta")
    if request.method == "POST":
        cpf, senha = so_digitos(dados.get("cpf")), dados.get("senha", "")
        erro = None
        if not dados.get("nome", "").strip():
            erro = "Informe seu nome."
        elif not cpf_valido(cpf):
            erro = "O CPF informado não é válido. Confira os números."
        elif db().execute("SELECT 1 FROM clientes WHERE cpf=?", (cpf,)).fetchone():
            erro = "Já existe uma conta com este CPF. Entre com sua senha."
        elif len(senha) < 6:
            erro = "A senha precisa ter pelo menos 6 caracteres."
        elif senha != dados.get("senha2"):
            erro = "As senhas não são iguais."
        if erro:
            flash(erro, "erro")
        else:
            cid = db().execute("""INSERT INTO clientes (nome, cpf, telefone, email, senha_hash, criado_em) VALUES (?,?,?,?,?,?)""",
                               (dados["nome"].strip(), cpf, dados.get("telefone", "").strip(), dados.get("email", "").strip(),
                                generate_password_hash(senha), agora())).lastrowid
            db().commit()
            session["cliente_id"] = cid
            flash("Conta criada. Compras e serviços feitos na loja com este CPF já aparecem aqui.", "ok")
            return redirect(proximo if proximo.startswith("/") else url_for("cliente_conta"))
    return render_template("cliente_cadastro.html", dados=dados, proximo=proximo)


@app.route("/conta/sair")
def cliente_sair():
    session.pop("cliente_id", None)
    return redirect(url_for("loja_inicio"))


@app.route("/conta")
@requer_cliente
def cliente_conta():
    cpf = cliente_atual()["cpf"]
    compras = db().execute("""SELECT v.*, (SELECT GROUP_CONCAT(p.nome, ', ') FROM venda_itens i JOIN produtos p ON p.id=i.produto_id
                              WHERE i.venda_id=v.id) produtos FROM vendas v WHERE cliente_doc=? ORDER BY data DESC""", (cpf,)).fetchall()
    ordens = db().execute("""SELECT o.*, (SELECT COALESCE(SUM(quantidade*preco_unit),0) FROM os_pecas WHERE os_id=o.id) pecas
                             FROM ordens_servico o WHERE cliente_doc=? ORDER BY data_atualizacao DESC""", (cpf,)).fetchall()
    garantias = [i for v in compras for i in itens_com_garantia(v["id"])]
    meus_pcs = [{"v": v, "resumo": resumo_pc(v["id"])} for v in compras if v["passaporte"]]
    return render_template("cliente_conta.html", compras=compras, ordens=ordens, garantias=garantias, meus_pcs=meus_pcs,
                           ativas=[x for x in garantias if x["valida"]],
                           pedidos=[c for c in compras if c["canal"] == "site" and c["status_pedido"] != "entregue"],
                           total_gasto=sum(c["total"] for c in compras), etapas=ETAPAS_OS,
                           hoje=agora_brasilia().date().isoformat())


@app.route("/conta/compras/<int:vid>")
@requer_cliente
def cliente_compra(vid):
    v = db().execute("SELECT * FROM vendas WHERE id=? AND cliente_doc=?", (vid, cliente_atual()["cpf"])).fetchone()
    if not v:
        flash("Compra não encontrada na sua conta.", "erro")
        return redirect(url_for("cliente_conta"))
    return render_template("cliente_compra.html", v=v, itens=itens_com_garantia(vid),
                           pagamentos=db().execute("SELECT * FROM pagamentos WHERE venda_id=?", (vid,)).fetchall())


@app.route("/conta/assistencia", methods=["GET", "POST"])
@requer_cliente
def cliente_assistencia():
    """O cliente pede conserto ou troca de um produto que comprou (ou de um PC montado pela loja)."""
    c = cliente_atual()
    item_id, pc_id = request.values.get("item", type=int), request.values.get("pc", type=int)
    alvo = None
    if item_id:
        i = db().execute("""SELECT i.*, p.nome, p.marca, p.categoria, p.garantia_meses, p.id produto_id, v.data, v.id venda_id
                            FROM venda_itens i JOIN vendas v ON v.id=i.venda_id JOIN produtos p ON p.id=i.produto_id
                            WHERE i.id=? AND v.cliente_doc=?""", (item_id, c["cpf"])).fetchone()
        if i:
            ate = somar_meses(datetime.fromisoformat(i["data"]), i["garantia_meses"])
            p = db().execute("SELECT * FROM produtos WHERE id=?", (i["produto_id"],)).fetchone()
            alvo = {"titulo": f"{i['marca']} {i['nome']}", "detalhe": f"{i['categoria']} · comprado em {formatar_data(i['data'], False)}",
                    "serial": i["serial"], "valida": ate >= agora_brasilia(), "ate": ate.strftime("%d/%m/%Y"),
                    "venda_id": i["venda_id"], "foto": foto_url(p), "p": {**{k: p[k] for k in p.keys()}, "foto_url": foto_url(p)},
                    "equipamento": f"{i['marca']} {i['nome']}" + (f" (S/N {i['serial']})" if i["serial"] else "")}
    elif pc_id:
        v = db().execute("SELECT * FROM vendas WHERE id=? AND cliente_doc=? AND passaporte IS NOT NULL", (pc_id, c["cpf"])).fetchone()
        if v:
            alvo = {"titulo": f"PC MouraoShop: {resumo_pc(v['id'])}", "detalhe": f"Passaporte {v['passaporte']} · comprado em {formatar_data(v['data'], False)}",
                    "serial": None, "valida": None, "ate": None, "venda_id": v["id"], "foto": None, "p": None,
                    "equipamento": f"PC MouraoShop: {resumo_pc(v['id'])} (passaporte {v['passaporte']})"}
    if not alvo:
        flash("Escolha um produto da sua conta para pedir assistência.", "erro")
        return redirect(url_for("cliente_conta"))
    aberta = db().execute("""SELECT id FROM ordens_servico WHERE cliente_doc=? AND equipamento=? AND status!='entregue'""",
                          (c["cpf"], alvo["equipamento"])).fetchone()
    if aberta:
        flash("Já existe um atendimento em andamento para este produto. Acompanhe por aqui.", "aviso")
        return redirect(url_for("cliente_os", oid=aberta["id"]))
    if request.method == "POST":
        tipo = request.form.get("tipo") if request.form.get("tipo") in TIPOS_OS else "conserto"
        defeito = request.form.get("defeito", "").strip()
        if len(defeito) < 10:
            flash("Descreva o defeito com um pouco mais de detalhe (pelo menos 10 caracteres).", "erro")
        else:
            oid = db().execute("""INSERT INTO ordens_servico (cliente_nome, cliente_doc, cliente_telefone, equipamento, defeito,
                                  status, tipo, origem, venda_id, data_entrada, data_atualizacao)
                                  VALUES (?,?,?,?,?, 'solicitado', ?, 'site', ?, ?, ?)""",
                               (c["nome"], c["cpf"], c["telefone"] or "", alvo["equipamento"], defeito, tipo,
                                alvo["venda_id"], agora(), agora())).lastrowid
            db().commit()
            flash(f"Solicitação #{oid} enviada. Leve o produto à loja informando esse número.", "ok")
            return redirect(url_for("cliente_os", oid=oid))
    return render_template("cliente_assistencia.html", alvo=alvo, item_id=item_id, pc_id=pc_id)


@app.route("/conta/os/<int:oid>")
@requer_cliente
def cliente_os(oid):
    o = db().execute("SELECT * FROM ordens_servico WHERE id=? AND cliente_doc=?", (oid, cliente_atual()["cpf"])).fetchone()
    if not o:
        flash("Ordem de serviço não encontrada na sua conta.", "erro")
        return redirect(url_for("cliente_conta"))
    pecas = db().execute("SELECT op.*, p.nome, p.marca FROM os_pecas op JOIN produtos p ON p.id=op.produto_id WHERE os_id=?",
                         (oid,)).fetchall()
    return render_template("cliente_os.html", o=o, pecas=pecas, etapas=ETAPAS_OS,
                           total_pecas=sum(p["quantidade"] * p["preco_unit"] for p in pecas))


# ---------------------------------------------------------------- loja (vitrine)
SLUGS = {"processadores": "Processador", "placas-mae": "Placa-mãe", "memorias": "Memória RAM",
         "armazenamento": "Armazenamento", "placas-de-video": "Placa de vídeo", "fontes": "Fonte",
         "gabinetes": "Gabinete", "perifericos": "Periférico", "consoles": "Console", "games": "Jogo"}
NOME_CATEGORIA = {"Processador": "Processadores", "Placa-mãe": "Placas-mãe", "Memória RAM": "Memórias",
                  "Armazenamento": "SSDs", "Placa de vídeo": "Placas de vídeo", "Fonte": "Fontes",
                  "Gabinete": "Gabinetes", "Periférico": "Periféricos", "Console": "Consoles", "Jogo": "Games"}
SLUG_DA_CATEGORIA = {v: k for k, v in SLUGS.items()}


def vitrine(where="1=1", params=(), ordem="categoria, preco_venda", limite=None):
    sql = f"SELECT * FROM produtos WHERE ativo=1 AND {where} ORDER BY {ordem}"
    if limite:
        sql += f" LIMIT {int(limite)}"
    lista = []
    for p in db().execute(sql, params):
        d = {k: p[k] for k in p.keys()}
        d["desconto"] = round((1 - p["preco_venda"] / p["preco_antigo"]) * 100) if p["preco_antigo"] else 0
        d["economia"] = (p["preco_antigo"] or p["preco_venda"]) - p["preco_venda"]
        d["foto_url"] = foto_url(p)
        lista.append(d)
    return lista


@app.context_processor
def contexto_loja():
    if area_atual() != "cliente":
        return {}
    carrinho = session.get("carrinho", {})
    return {"menu_categorias": [(slug, NOME_CATEGORIA[c]) for slug, c in SLUGS.items()],
            "itens_carrinho": sum(carrinho.values()), "SLUG_DA_CATEGORIA": SLUG_DA_CATEGORIA}


# produto cuja foto representa cada categoria na página inicial
FOTO_DA_CATEGORIA = {"Processador": "7891000000042", "Placa-mãe": "7891000000110", "Memória RAM": "7891000000172",
                     "Armazenamento": "7891000000202", "Placa de vídeo": "7891000000240", "Fonte": "7891000000271",
                     "Gabinete": "7891000000301", "Periférico": "7891000000349"}


def atalhos_categorias():
    """Atalhos de categoria com a foto de um produto real (o escolhido acima ou o primeiro com foto)."""
    lista = []
    for slug, categoria in SLUGS.items():
        produtos = db().execute("SELECT * FROM produtos WHERE ativo=1 AND categoria=? ORDER BY codigo=? DESC, preco_venda DESC",
                                (categoria, FOTO_DA_CATEGORIA.get(categoria, ""))).fetchall()
        foto = next((f for f in (foto_url(p) for p in produtos) if f), None)
        lista.append({"slug": slug, "nome": NOME_CATEGORIA[categoria], "categoria": categoria, "foto": foto,
                      "p": {k: produtos[0][k] for k in produtos[0].keys()} if produtos else None})
    return lista


@app.route("/")
def loja_inicio():
    ofertas = vitrine("preco_antigo > preco_venda", ordem="(preco_antigo - preco_venda) / preco_antigo DESC")
    secoes = [(NOME_CATEGORIA[c], SLUG_DA_CATEGORIA[c], vitrine("categoria=?", (c,), "estoque=0, preco_venda DESC", 4))
              for c in ("Console", "Placa de vídeo", "Processador", "Armazenamento", "Periférico")]
    destaque = sorted((o for o in ofertas if o["estoque"] > 0), key=lambda o: o["economia"], reverse=True)[:5]
    mais = [r[0] for r in db().execute("""SELECT i.produto_id FROM venda_itens i JOIN vendas v ON v.id=i.venda_id
                                          WHERE v.data >= ? GROUP BY i.produto_id ORDER BY SUM(i.quantidade) DESC LIMIT 2""",
                                       ((agora_brasilia() - timedelta(days=30)).isoformat(),))]
    cards = [
        {"titulo": "Lançamento: GTA VI", "link": url_for("loja_busca", q="Grand Theft Auto VI"),
         "produtos": vitrine("nome LIKE ?", ("%Grand Theft Auto VI%",), "preco_venda", 2)},
        {"titulo": "Consoles", "link": url_for("loja_categoria", slug="consoles"),
         "produtos": vitrine("categoria='Console' AND estoque>0", (), "(COALESCE(preco_antigo, preco_venda) - preco_venda) DESC", 2)},
        {"titulo": "Placas de vídeo", "link": url_for("loja_categoria", slug="placas-de-video"),
         "produtos": vitrine("categoria='Placa de vídeo' AND estoque>0", (), "(COALESCE(preco_antigo, preco_venda) - preco_venda) DESC", 2)},
        {"titulo": "Mais vendidos", "link": url_for("loja_categoria", slug="processadores"),
         "produtos": [p for pid in mais for p in vitrine("id=?", (pid,))]},
        {"titulo": "Periféricos em promoção", "link": url_for("loja_categoria", slug="perifericos"),
         "produtos": vitrine("categoria='Periférico' AND preco_antigo > preco_venda", (), "preco_antigo - preco_venda DESC", 2)},
    ]
    gta = vitrine("nome LIKE ?", ("%Grand Theft Auto VI%",), "preco_venda")
    return render_template("loja_inicio.html", banner=destaque, atalhos=atalhos_categorias(), cards=cards, gta=gta,
                           ofertas=ofertas, secoes=secoes)


@app.route("/categoria/<slug>")
def loja_categoria(slug):
    if slug not in SLUGS:
        return redirect(url_for("loja_inicio"))
    ordem = {"menor": "estoque=0, preco_venda", "maior": "estoque=0, preco_venda DESC",
             "desconto": "estoque=0, (COALESCE(preco_antigo, preco_venda) - preco_venda) DESC"}
    o = request.args.get("ordem", "desconto")
    produtos = vitrine("categoria=?", (SLUGS[slug],), ordem.get(o, ordem["desconto"]))
    return render_template("loja_lista.html", titulo=NOME_CATEGORIA[SLUGS[slug]], produtos=produtos, slug=slug, ordem=o)


@app.route("/busca")
def loja_busca():
    q = request.args.get("q", "").strip()
    produtos = vitrine("(nome LIKE ? OR marca LIKE ? OR categoria LIKE ?)", (f"%{q}%",) * 3, "estoque=0, preco_venda") if q else []
    return render_template("loja_lista.html", titulo=f"Resultados para “{q}”" if q else "Busca", produtos=produtos, q=q)


@app.route("/produto/<int:pid>")
def loja_produto(pid):
    lista = vitrine("id=?", (pid,))
    if not lista:
        return redirect(url_for("loja_inicio"))
    p = lista[0]
    relacionados = vitrine("categoria=? AND id!=?", (p["categoria"], pid, p["preco_venda"]), "estoque=0, ABS(preco_venda - ?)", 4)
    return render_template("loja_produto.html", p=p, relacionados=relacionados,
                           slug=SLUG_DA_CATEGORIA.get(p["categoria"]), nome_categoria=NOME_CATEGORIA.get(p["categoria"], p["categoria"]))


@app.route("/carrinho")
def loja_carrinho():
    carrinho = session.get("carrinho", {})
    itens = []
    for pid, qtd in carrinho.items():
        lista = vitrine("id=?", (int(pid),))
        if lista:
            itens.append({**lista[0], "qtd": qtd, "subtotal": lista[0]["preco_venda"] * qtd})
    total = sum(i["subtotal"] for i in itens)
    economia = sum(i["economia"] * i["qtd"] for i in itens)
    return render_template("loja_carrinho.html", itens=itens, total=total, economia=economia)


@app.route("/carrinho/adicionar/<int:pid>", methods=["POST"])
def loja_carrinho_adicionar(pid):
    p = db().execute("SELECT * FROM produtos WHERE id=? AND ativo=1", (pid,)).fetchone()
    carrinho = session.get("carrinho", {})
    atual = carrinho.get(str(pid), 0)
    if not p or p["estoque"] == 0:
        flash("Este produto está esgotado.", "erro")
    elif atual + 1 > p["estoque"]:
        flash(f"Temos só {p['estoque']} unidade(s) de {p['nome']} em estoque.", "aviso")
    else:
        carrinho[str(pid)] = atual + 1
        session["carrinho"] = carrinho
        flash(f"{p['nome']} adicionado ao carrinho.", "ok")
    return redirect(request.form.get("voltar") or url_for("loja_carrinho"))


@app.route("/carrinho/atualizar/<int:pid>", methods=["POST"])
def loja_carrinho_atualizar(pid):
    carrinho = session.get("carrinho", {})
    p = db().execute("SELECT estoque FROM produtos WHERE id=?", (pid,)).fetchone()
    qtd = int(numero(request.form.get("qtd"), 0))
    if qtd <= 0 or not p:
        carrinho.pop(str(pid), None)
    else:
        carrinho[str(pid)] = min(qtd, p["estoque"])
    session["carrinho"] = carrinho
    return redirect(url_for("loja_carrinho"))


def itens_do_carrinho():
    itens = []
    for pid, qtd in session.get("carrinho", {}).items():
        lista = vitrine("id=?", (int(pid),))
        if lista:
            itens.append({**lista[0], "qtd": qtd, "subtotal": lista[0]["preco_venda"] * qtd})
    return itens


def calcular_frete(entrega, subtotal):
    if entrega != "entrega":
        return 0.0
    return 0.0 if subtotal >= FRETE_GRATIS_ACIMA else FRETE_FIXO


def luhn_ok(numero_cartao):
    soma, dobrar = 0, False
    for d in reversed(numero_cartao):
        n = int(d) * (2 if dobrar else 1)
        soma += n - 9 if n > 9 else n
        dobrar = not dobrar
    return soma % 10 == 0


def bandeira(numero_cartao):
    if numero_cartao.startswith(("4011", "4312", "4389", "4514", "4576", "5041", "5066", "5067", "509", "6277", "6362", "6363", "650", "6516", "6550")):
        return "Elo"
    if numero_cartao.startswith("4"):
        return "Visa"
    if numero_cartao[:2] in ("51", "52", "53", "54", "55") or 2221 <= int(numero_cartao[:4] or 0) <= 2720:
        return "Mastercard"
    if numero_cartao[:2] in ("34", "37"):
        return "American Express"
    if numero_cartao.startswith("606282"):
        return "Hipercard"
    return "Cartão"


def registrar_venda_site(cliente, itens, entrega, endereco, frete, forma, parcelas, detalhe):
    """Grava a venda feita no site: baixa estoque, separa seriais e registra o pagamento."""
    conn = db()
    linhas = []
    for i in itens:
        p = conn.execute("SELECT * FROM produtos WHERE id=? AND ativo=1", (i["id"],)).fetchone()
        if not p or p["estoque"] < i["qtd"]:
            return None, f"{i['nome']} não tem mais estoque suficiente. Ajuste o carrinho."
        seriais = []
        if p["tem_serial"]:
            seriais = [r["serial"] for r in conn.execute(
                "SELECT serial FROM seriais WHERE produto_id=? AND status='disponivel' ORDER BY serial LIMIT ?", (p["id"], i["qtd"]))]
            if len(seriais) < i["qtd"]:
                return None, f"{i['nome']} não tem mais estoque suficiente. Ajuste o carrinho."
        linhas.append((p, i["qtd"], seriais))
    subtotal = round(sum(p["preco_venda"] * q for p, q, _ in linhas), 2)
    total = round(subtotal + frete, 2)
    vid = conn.execute("""INSERT INTO vendas (data, cliente_nome, cliente_doc, subtotal, total, canal, entrega, endereco,
                          frete, status_pedido) VALUES (?,?,?,?,?, 'site', ?,?,?, 'separando')""",
                       (agora(), cliente["nome"], cliente["cpf"], subtotal, total, entrega, endereco, frete)).lastrowid
    for p, q, seriais in linhas:
        if seriais:
            for sn in seriais:
                conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit, serial) VALUES (?,?,1,?,?)",
                             (vid, p["id"], p["preco_venda"], sn))
                conn.execute("UPDATE seriais SET status='vendido', venda_id=? WHERE serial=?", (vid, sn))
        else:
            conn.execute("INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unit) VALUES (?,?,?,?)",
                         (vid, p["id"], q, p["preco_venda"]))
        conn.execute("UPDATE produtos SET estoque=estoque-? WHERE id=?", (q, p["id"]))
    conn.execute("INSERT INTO pagamentos (venda_id, forma, valor, parcelas, detalhe) VALUES (?,?,?,?,?)",
                 (vid, forma, total, parcelas, detalhe))
    preencher_passaportes(conn)
    conn.commit()
    return vid, None


@app.route("/checkout", methods=["GET", "POST"])
def loja_checkout():
    c = cliente_atual()
    if not c:
        flash("Entre na sua conta para finalizar a compra. Seu carrinho continua salvo.", "aviso")
        return redirect(url_for("cliente_entrar", proximo=url_for("loja_checkout")))
    itens = itens_do_carrinho()
    if not itens:
        flash("Seu carrinho está vazio.", "aviso")
        return redirect(url_for("loja_carrinho"))
    subtotal = sum(i["subtotal"] for i in itens)
    dados = request.form if request.method == "POST" else {"entrega": "retirada", "forma": "pix"}
    if request.method == "POST":
        entrega = "entrega" if dados.get("entrega") == "entrega" else "retirada"
        frete = calcular_frete(entrega, subtotal)
        total = round(subtotal + frete, 2)
        endereco, erro = None, None
        if entrega == "entrega":
            cep = so_digitos(dados.get("cep"))
            campos = [dados.get(k, "").strip() for k in ("rua", "numero", "bairro", "cidade")]
            if len(cep) != 8 or not all(campos):
                erro = "Preencha o endereço completo com um CEP de 8 dígitos."
            else:
                endereco = f"{campos[0]}, {campos[1]} – {campos[2]}, {campos[3]} – CEP {cep[:5]}-{cep[5:]}"
                if dados.get("complemento", "").strip():
                    endereco = endereco.replace(f", {campos[1]} –", f", {campos[1]} ({dados['complemento'].strip()}) –", 1)
        forma = "credito" if dados.get("forma") == "credito" else "pix"
        if not erro and forma == "credito":
            num_cartao = so_digitos(dados.get("cartao"))
            validade = so_digitos(dados.get("validade"))
            parcelas = max(1, min(12, int(so_digitos(dados.get("parcelas")) or 1)))
            if not (13 <= len(num_cartao) <= 19) or not luhn_ok(num_cartao):
                erro = "Número do cartão inválido. Para testar, use 4111 1111 1111 1111."
            elif len(validade) != 4 or not 1 <= int(validade[:2]) <= 12 or \
                    (2000 + int(validade[2:]), int(validade[:2])) < (agora_brasilia().year, agora_brasilia().month):
                erro = "Validade do cartão inválida ou vencida (use MM/AA)."
            elif not dados.get("nome_cartao", "").strip():
                erro = "Informe o nome impresso no cartão."
            elif len(so_digitos(dados.get("cvv"))) not in (3, 4):
                erro = "O código de segurança (CVV) tem 3 ou 4 dígitos."
            else:
                detalhe = f"{bandeira(num_cartao)} final {num_cartao[-4:]}"  # nunca guardamos o número completo
                vid, erro = registrar_venda_site(c, itens, entrega, endereco, frete, "credito", parcelas, detalhe)
                if vid:
                    session["carrinho"] = {}
                    flash(f"Pagamento aprovado no cartão {detalhe} em {parcelas}x. Pedido #{vid} confirmado!", "ok")
                    return redirect(url_for("cliente_compra", vid=vid))
        if not erro and forma == "pix":
            session["pix"] = {"entrega": entrega, "endereco": endereco, "frete": frete, "total": total}
            return redirect(url_for("loja_pix"))
        flash(erro, "erro")
    entrega_atual = "entrega" if dados.get("entrega") == "entrega" else "retirada"
    return render_template("loja_checkout.html", itens=itens, subtotal=subtotal, dados=dados,
                           frete_entrega=calcular_frete("entrega", subtotal), frete=calcular_frete(entrega_atual, subtotal),
                           FRETE_GRATIS_ACIMA=FRETE_GRATIS_ACIMA)


@app.route("/checkout/pix", methods=["GET", "POST"])
def loja_pix():
    c, pix = cliente_atual(), session.get("pix")
    if not c or not pix:
        return redirect(url_for("loja_checkout"))
    itens = itens_do_carrinho()
    if request.method == "POST":
        vid, erro = registrar_venda_site(c, itens, pix["entrega"], pix["endereco"], pix["frete"], "pix", 1, "PIX à vista")
        if erro:
            flash(erro, "erro")
            return redirect(url_for("loja_carrinho"))
        session["carrinho"], session["pix"] = {}, None
        flash(f"Pagamento PIX confirmado. Pedido #{vid} confirmado!", "ok")
        return redirect(url_for("cliente_compra", vid=vid))
    import hashlib
    semente = hashlib.sha256(f"{c['cpf']}{pix['total']}{agora()[:16]}".encode()).hexdigest()
    codigo = ("00020126580014BR.GOV.BCB.PIX0135mouraoshop-" + semente[:24] + "5204000053039865406"
              + f"{pix['total']:.2f}" + "5802BR5910MOURAOSHOP6009SAO PAULO6304" + semente[-4:].upper())
    bits = bin(int(semente * 3, 16))[2:].zfill(len(semente) * 12)
    return render_template("loja_pix.html", pix=pix, codigo=codigo, bits=bits, itens=itens)


# ================================================================ DESEMPENHO ("Roda ou não roda?")
# exigência de cada jogo para rodar em Alto a 60 FPS em 1080p, na mesma escala das notas (0 a 100)
JOGOS = [
    {"id": "valorant", "nome": "Valorant", "gpu": 15, "cpu": 35},
    {"id": "lol", "nome": "League of Legends", "gpu": 8, "cpu": 25},
    {"id": "cs2", "nome": "Counter-Strike 2", "gpu": 30, "cpu": 50},
    {"id": "fortnite", "nome": "Fortnite", "gpu": 40, "cpu": 45},
    {"id": "minecraft", "nome": "Minecraft", "gpu": 15, "cpu": 35},
    {"id": "gta5", "nome": "GTA V", "gpu": 30, "cpu": 40},
    {"id": "fc25", "nome": "EA Sports FC 25", "gpu": 35, "cpu": 40},
    {"id": "warzone", "nome": "Call of Duty: Warzone", "gpu": 50, "cpu": 55},
    {"id": "cyberpunk", "nome": "Cyberpunk 2077", "gpu": 65, "cpu": 60},
    {"id": "wukong", "nome": "Black Myth: Wukong", "gpu": 75, "cpu": 55},
]
JOGO_POR_ID = {j["id"]: j for j in JOGOS}
RESOLUCOES = {"1080": ("Full HD (1080p)", 1.0), "1440": ("Quad HD (1440p)", 1.35), "4k": ("4K", 2.0)}
NOTA_VIDEO_INTEGRADO = 10
NIVEIS = [(1.5, "Ultra", "100+ FPS", "ok"), (1.0, "Alto", "60+ FPS", "ok"), (0.7, "Médio", "45 a 60 FPS", "aviso"),
          (0.45, "Baixo", "30 a 45 FPS", "aviso"), (0, "Não recomendado", "abaixo de 30 FPS", "erro")]


def nota_video(cpu, gpu, campo="nota_jogos"):
    if gpu:
        return gpu[campo] or 0
    return NOTA_VIDEO_INTEGRADO if cpu and cpu["video_integrado"] else 0


def estimar(cpu, gpu, jogo, res="1080"):
    """Estimativa de desempenho de um jogo. Devolve nível, FPS aproximado e a peça que limita."""
    if not cpu:
        return {"nivel": "Escolha um processador", "fps": "", "classe": "", "gargalo": None, "razao": 0}
    video = nota_video(cpu, gpu)
    if not video:
        return {"nivel": "Sem vídeo", "fps": "este processador precisa de placa de vídeo", "classe": "erro",
                "gargalo": "placa de vídeo", "razao": 0}
    r_gpu = video / (jogo["gpu"] * RESOLUCOES[res][1])
    r_cpu = (cpu["nota_jogos"] or 0) / jogo["cpu"]
    razao = min(r_gpu, r_cpu)
    for limite, nivel, fps, classe in NIVEIS:
        if razao >= limite:
            break
    gargalo = None
    if razao < 1.5:
        gargalo = ("placa de vídeo" if gpu else "vídeo integrado") if r_gpu <= r_cpu else "processador"
    return {"nivel": nivel, "fps": fps, "classe": classe, "gargalo": gargalo, "razao": round(razao, 2)}


def dados_desempenho():
    return {"jogos": JOGOS, "resolucoes": {k: v[1] for k, v in RESOLUCOES.items()},
            "niveis": NIVEIS, "video_integrado": NOTA_VIDEO_INTEGRADO}


# ================================================================ MONTE PRA MIM
USOS = {"jogos": "Jogos", "edicao": "Edição de vídeo e trabalho pesado", "escritorio": "Estudo e escritório"}


def capacidade(nome, unidade):
    import re
    m = re.search(r"(\d+)\s*" + unidade, nome, re.I)
    return int(m.group(1)) if m else 0


def montar_automatico(orcamento, uso, jogos_ids, res):
    """Testa todas as combinações compatíveis em estoque e escolhe a melhor para o uso, dentro do orçamento."""
    def da_categoria(cat):
        return [{k: r[k] for k in r.keys()} for r in db().execute(
            "SELECT * FROM produtos WHERE ativo=1 AND estoque>0 AND categoria=?", (cat,))]
    cpus, placas, rams = da_categoria("Processador"), da_categoria("Placa-mãe"), da_categoria("Memória RAM")
    ssds, gpus, fontes, gabs = (da_categoria(c) for c in ("Armazenamento", "Placa de vídeo", "Fonte", "Gabinete"))
    for r in rams:
        r["gb"] = capacidade(r["nome"], "GB")
    for d in ssds:
        d["tb"] = capacidade(d["nome"], "TB") or 0.5
    jogos = [JOGO_POR_ID[j] for j in jogos_ids if j in JOGO_POR_ID]
    opcoes_gpu = gpus if uso == "jogos" else [None] + gpus
    melhor, mais_barato = None, None
    for cpu in cpus:
        for placa in (p for p in placas if p["socket"] == cpu["socket"]):
            for ram in (r for r in rams if r["tipo_memoria"] == placa["tipo_memoria"]):
                base = cpu["preco_venda"] + placa["preco_venda"] + ram["preco_venda"]
                for gpu in opcoes_gpu:
                    if gpu is None and not cpu["video_integrado"]:
                        continue
                    consumo = 75 + (cpu["consumo_w"] or 0) + ((gpu or {}).get("consumo_w") or 0)
                    fonte = min((f for f in fontes if f["potencia_w"] >= consumo * 1.3), key=lambda f: f["preco_venda"], default=None)
                    if not fonte:
                        continue
                    gab = min(gabs, key=lambda g: g["preco_venda"])
                    for ssd in ssds:
                        total = base + (gpu["preco_venda"] if gpu else 0) + fonte["preco_venda"] + gab["preco_venda"] + ssd["preco_venda"]
                        if mais_barato is None or total < mais_barato:
                            mais_barato = total
                        if total > orcamento:
                            continue
                        if uso == "jogos":
                            if jogos:
                                perf = min(min(estimar(cpu, gpu, j, res)["razao"], 1.6) for j in jogos) * 100
                            else:
                                perf = 0.7 * (gpu["nota_jogos"] or 0) + 0.3 * (cpu["nota_jogos"] or 0)
                            pontos = perf + (2 if ram["gb"] >= 32 else 0) + min(ssd["tb"], 1) * 3
                        elif uso == "edicao":
                            pontos = (0.55 * (cpu["nota_trabalho"] or 0) + 0.30 * nota_video(cpu, gpu, "nota_trabalho")
                                      + (12 if ram["gb"] >= 32 else 0) + min(ssd["tb"], 2) * 3)
                        else:
                            pontos = -total
                        chave = (round(pontos, 1), -total)
                        if melhor is None or chave > melhor[0]:
                            melhor = (chave, {"cpu": cpu, "placa": placa, "ram": ram, "ssd": ssd, "gpu": gpu,
                                              "fonte": fonte, "gabinete": gab, "total": total, "consumo": consumo})
    return (melhor[1] if melhor else None), mais_barato


def explicar(pc, uso, jogos, res):
    """Monta a lista de peças com o motivo da escolha de cada uma."""
    cpu, gpu, placa, ram, ssd, fonte = pc["cpu"], pc["gpu"], pc["placa"], pc["ram"], pc["ssd"], pc["fonte"]
    nome_jogo = max(jogos, key=lambda j: j["gpu"])["nome"] if jogos else None
    motivos = {
        "cpu": {"jogos": "O processador mais forte para jogos que coube no orçamento junto com o resto do PC.",
                "edicao": "Mais núcleos e força para renderizar vídeo e rodar programas pesados.",
                "escritorio": "Rápido para estudo, navegação e escritório, sem gastar à toa."}[uso]
               + ("" if gpu else " Ele tem vídeo integrado, então dispensa placa de vídeo."),
        "placa": f"Compatível com o soquete {cpu['socket']} do processador e com memória {placa['tipo_memoria']}.",
        "ram": f"{ram['gb']} GB de {ram['tipo_memoria']}: "
               + ("o ideal para edição, que usa muita memória." if uso == "edicao" and ram["gb"] >= 32
                  else "dá conta com folga do uso escolhido." if ram["gb"] >= 32 else "suficiente para o uso escolhido."),
        "ssd": f"SSD NVMe de {ssd['tb'] if ssd['tb'] >= 1 else '0,5'} TB: o sistema liga e os programas abrem em segundos.",
        "fonte": f"O PC consome cerca de {pc['consumo']} W. Esta fonte de {fonte['potencia_w']} W "
                 f"trabalha com folga de {round((fonte['potencia_w'] / pc['consumo'] - 1) * 100)}%.",
        "gabinete": "Gabinete com boa ventilação e o melhor custo-benefício da loja.",
    }
    if gpu:
        motivos["gpu"] = (f"É ela que define o desempenho nos jogos" + (f": com ela, {nome_jogo} roda em "
                          f"{estimar(cpu, gpu, max(jogos, key=lambda j: j['gpu']), res)['nivel']}." if nome_jogo else ".")
                          if uso == "jogos" else "Acelera a edição e a exportação de vídeos.")
    ordem = [("cpu", "Processador"), ("placa", "Placa-mãe"), ("ram", "Memória"), ("ssd", "Armazenamento"),
             ("gpu", "Placa de vídeo"), ("fonte", "Fonte"), ("gabinete", "Gabinete")]
    itens = []
    for chave, rotulo in ordem:
        p = pc.get(chave)
        if p:
            itens.append({"chave": chave, "rotulo": rotulo, "p": {**p, "foto_url": foto_url(p)}, "motivo": motivos[chave]})
    return itens


@app.route("/monte-pra-mim")
def cliente_monte_pra_mim():
    orcamento = numero(request.args.get("orcamento"))
    uso = request.args.get("uso", "jogos") if request.args.get("uso") in USOS else "jogos"
    res = request.args.get("res", "1080") if request.args.get("res") in RESOLUCOES else "1080"
    jogos_ids = [j for j in request.args.getlist("jogo") if j in JOGO_POR_ID]
    resultado = None
    if orcamento:
        pc, minimo = montar_automatico(orcamento, uso, jogos_ids if uso == "jogos" else [], res)
        resultado = {"pc": pc, "minimo": minimo}
        if pc:
            jogos_sel = [JOGO_POR_ID[j] for j in jogos_ids] if uso == "jogos" else []
            resultado["itens"] = explicar(pc, uso, jogos_sel, res)
            resultado["sobra"] = orcamento - pc["total"]
            lista = jogos_sel or [JOGO_POR_ID[j] for j in ("valorant", "fortnite", "gta5", "cyberpunk")]
            resultado["desempenho"] = [(j, estimar(pc["cpu"], pc["gpu"], j, res)) for j in lista]
            resultado["pecas"] = {i["chave"]: i["p"]["id"] for i in resultado["itens"]}
    return render_template("cliente_monte_pra_mim.html", orcamento=orcamento, uso=uso, res=res, jogos_ids=jogos_ids,
                           resultado=resultado, JOGOS=JOGOS, USOS=USOS, RESOLUCOES=RESOLUCOES)


# ================================================================ PASSAPORTE DO PC
def resumo_pc(venda_id):
    pecas = {r["categoria"]: r["nome"] for r in db().execute(
        "SELECT p.categoria, p.nome FROM venda_itens i JOIN produtos p ON p.id=i.produto_id WHERE i.venda_id=?", (venda_id,))}
    partes = [pecas.get("Processador"), pecas.get("Placa de vídeo")]
    return " · ".join(n.split(" ")[0] + " " + " ".join(n.split(" ")[1:3]) for n in partes if n) or "PC montado"


def qr_svg(url):
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    return img.to_string(encoding="unicode").replace('width="', 'data-w="').replace('height="', 'data-h="', 1)


def dados_passaporte(codigo):
    v = db().execute("SELECT * FROM vendas WHERE passaporte=?", (codigo.upper(),)).fetchone()
    if not v:
        return None
    itens = itens_com_garantia(v["id"])
    data_venda = datetime.fromisoformat(v["data"])
    for i in itens:
        p = db().execute("SELECT * FROM produtos WHERE id=?", (i["produto_id"],)).fetchone()
        i["foto_url"] = foto_url(p)
        total_dias = max(1, (somar_meses(data_venda, i["garantia_meses"]) - data_venda).days)
        i["pct"] = max(0, min(100, round(i["dias"] / total_dias * 100))) if i["valida"] else 0
    seriais = [i["serial"] for i in itens if i["serial"]]
    filtro = " OR ".join(["equipamento LIKE ?"] * len(seriais))
    ordens = db().execute(f"""SELECT * FROM ordens_servico WHERE venda_id=? {('OR ' + filtro) if filtro else ''}
                              ORDER BY data_entrada DESC""", [v["id"]] + [f"%{sn}%" for sn in seriais]).fetchall()
    por_cat = {}
    for i in itens:
        por_cat.setdefault(i["categoria"], db().execute("SELECT * FROM produtos WHERE id=?", (i["produto_id"],)).fetchone())
    cpu, gpu = por_cat.get("Processador"), por_cat.get("Placa de vídeo")
    desempenho = [(JOGO_POR_ID[j], estimar(cpu, gpu, JOGO_POR_ID[j])) for j in ("valorant", "fortnite", "gta5", "cyberpunk")]
    return {"v": v, "itens": itens, "ordens": ordens, "desempenho": desempenho, "resumo": resumo_pc(v["id"])}


@app.route("/passaporte/<codigo>")
def cliente_passaporte(codigo):
    d = dados_passaporte(codigo)
    if not d:
        abort(404)
    url = url_for("cliente_passaporte", codigo=d["v"]["passaporte"], _external=True)
    return render_template("cliente_passaporte.html", **d, url=url, qr=qr_svg(url))


@app.route("/passaporte/<codigo>/etiqueta")
def cliente_passaporte_etiqueta(codigo):
    d = dados_passaporte(codigo)
    if not d:
        abort(404)
    url = url_for("cliente_passaporte", codigo=d["v"]["passaporte"], _external=True)
    return render_template("cliente_etiqueta.html", **d, url=url, qr=qr_svg(url))


@app.route("/passaporte", methods=["GET"])
def cliente_passaporte_busca():
    codigo = request.args.get("codigo", "").strip().upper()
    if codigo:
        if not codigo.startswith("MS-"):
            codigo = "MS-" + codigo
        if dados_passaporte(codigo):
            return redirect(url_for("cliente_passaporte", codigo=codigo))
        flash("Não encontramos um PC com esse código. Confira a etiqueta do gabinete.", "erro")
    return render_template("cliente_passaporte_busca.html", codigo=codigo)


def servir(site, host, porta):
    """Cria o servidor de um dos sites, marcando as requisições com o nome do site."""
    from werkzeug.serving import make_server

    def app_do_site(environ, start_response):
        environ["mourao.site"] = site
        return app(environ, start_response)
    return make_server(host, porta, app_do_site, threaded=True)


def preparar_banco():
    """Cria o banco com dados de exemplo na primeira vez, ou atualiza um banco de versão anterior."""
    if not os.path.exists(DB_PATH):
        criar_banco()
        print("Banco de dados criado com dados de exemplo.")
    else:
        migrar_banco()


if __name__ == "__main__":
    import threading
    preparar_banco()
    def criar_todos(enderecos):
        criados = {}
        try:
            for site, end in enderecos.items():
                criados[site] = servir(site, *end)
            return criados
        except OSError:
            for srv in criados.values():
                srv.server_close()
            raise
    try:
        servidores, enderecos = criar_todos(SITES), SITES
    except OSError:
        print("Este computador não aceitou IPs diferentes; usando portas diferentes no 127.0.0.1.")
        try:
            servidores, enderecos = criar_todos(SITES_ALTERNATIVO), SITES_ALTERNATIVO
        except OSError:
            raise SystemExit("As portas 5000-5002 já estão em uso. Feche o MouraoShop que estiver aberto e tente de novo.")
    print("\n  MouraoShop rodando:")
    print(f"   Loja (compradores) ... http://{enderecos['cliente'][0]}:{enderecos['cliente'][1]}")
    print(f"   Vendedor ............. http://{enderecos['vendedor'][0]}:{enderecos['vendedor'][1]}")
    print(f"   Administração ........ http://{enderecos['admin'][0]}:{enderecos['admin'][1]}")
    print("\n  Para parar, aperte Ctrl + C.\n")
    for srv in list(servidores.values())[1:]:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        list(servidores.values())[0].serve_forever()
    except KeyboardInterrupt:
        print("\nMouraoShop parado.")
