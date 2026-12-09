#!/usr/bin/env python3
"""
Espaço Beleza — back-end (Python stdlib only, sem dependências externas)
API REST + SQLite. Serve também o front-end estático.

Como rodar:
    python3 backend/server.py
    # abre http://localhost:8792

Banco: salao.db (criado automaticamente ao lado deste arquivo).

DEMONSTRAÇÃO: login simples por e-mail/telefone + senha.
A senha NUNCA é guardada em texto claro: só o hash PBKDF2-HMAC-SHA256
com salt aleatório (formato salt$hash). Não use dados reais aqui.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
DB_PATH = os.path.join(BASE_DIR, "salao.db")
PORT = 8792

SEED_SERVICOS = [
    # nome, descricao, duracao_min, preco, categoria, destaque
    ("Manicure", "Unhas das mãos: cutilagem, lixamento e esmaltação.", 45, 50.00, "Unhas", 1),
    ("Pedicure", "Unhas dos pés: cutilagem, lixamento, esfoliação e esmaltação.", 60, 60.00, "Unhas", 1),
    ("Esmaltação em gel", "Esmaltação em gel com maior durabilidade e brilho.", 60, 90.00, "Unhas", 1),
    ("Alongamento de unhas", "Alongamento em gel/fibra, formato e acabamento.", 120, 180.00, "Unhas", 0),
    ("Design de sobrancelha", "Design, alinhamento e acabamento da sobrancelha.", 30, 40.00, "Estética", 1),
    ("Limpeza de pele", "Limpeza de pele facial com hidratação.", 60, 120.00, "Estética", 0),
    ("Depilação", "Depilação com cera, por área.", 45, 70.00, "Estética", 0),
]
SEED_CUPONS = [
    ("BEMVINDA10", 10, "2027-12-31", 1),
    ("BELEZA20", 20, "2027-06-30", 1),
]

# ---------- senha: só hash, nunca texto claro ----------
def hash_senha(senha: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), 100_000)
    return f"{salt}${h.hex()}"

def verifica_senha(senha: str, armazenado: str) -> bool:
    try:
        salt, hexhash = armazenado.split("$")
        h = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), 100_000)
        return hmac.compare_digest(h.hex(), hexhash)
    except Exception:
        return False

def cliente_publico(row):
    d = dict(row)
    d.pop("senha_hash", None)
    return d

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS servicos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL, descricao TEXT DEFAULT '',
        duracao_min INTEGER NOT NULL DEFAULT 60,
        preco REAL NOT NULL DEFAULT 0, categoria TEXT DEFAULT '',
        destaque INTEGER NOT NULL DEFAULT 0)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL, telefone TEXT DEFAULT '', email TEXT DEFAULT '',
        senha_hash TEXT DEFAULT '',
        criado_em TEXT DEFAULT (datetime('now','localtime')))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS agendamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        servico_id INTEGER NOT NULL REFERENCES servicos(id),
        cliente_id INTEGER REFERENCES clientes(id),
        cliente_nome TEXT NOT NULL, telefone TEXT DEFAULT '',
        data TEXT NOT NULL, hora TEXT NOT NULL, status TEXT DEFAULT 'agendado',
        cupom_codigo TEXT DEFAULT '', desconto_pct REAL NOT NULL DEFAULT 0,
        preco_final REAL,
        criado_em TEXT DEFAULT (datetime('now','localtime')),
        UNIQUE(data, hora))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS cupons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo TEXT NOT NULL UNIQUE, desconto_pct REAL NOT NULL,
        validade TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
        uso_unico_por_cliente INTEGER NOT NULL DEFAULT 1,
        criado_em TEXT DEFAULT (datetime('now','localtime')))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS cupom_usos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cupom_id INTEGER NOT NULL REFERENCES cupons(id),
        cliente_id INTEGER, cliente_nome TEXT DEFAULT '',
        agendamento_id INTEGER, usado_em TEXT DEFAULT (datetime('now','localtime')))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS avaliacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agendamento_id INTEGER, cliente_nome TEXT NOT NULL,
        nota INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
        comentario TEXT DEFAULT '',
        criado_em TEXT DEFAULT (datetime('now','localtime')))""")
    if cur.execute("SELECT COUNT(*) FROM servicos").fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO servicos (nome, descricao, duracao_min, preco, categoria, destaque) VALUES (?,?,?,?,?,?)",
            SEED_SERVICOS)
    else:
        # migração leve: coluna destaque pode não existir em banco antigo
        cols = [r[1] for r in cur.execute("PRAGMA table_info(servicos)")]
        if "destaque" not in cols:
            cur.execute("ALTER TABLE servicos ADD COLUMN destaque INTEGER NOT NULL DEFAULT 0")
            cur.execute("UPDATE servicos SET destaque=1 WHERE nome IN ('Manicure','Pedicure','Esmaltação em gel','Design de sobrancelha')")
    for tbl, cols in (("clientes", ["email", "senha_hash"]),
                      ("agendamentos", ["cupom_codigo", "desconto_pct", "preco_final"])):
        existing = [r[1] for r in cur.execute(f"PRAGMA table_info({tbl})")]
        for c in cols:
            if c not in existing:
                cur.execute(f"ALTER TABLE {tbl} ADD COLUMN {c} {'TEXT DEFAULT ' + chr(39)+chr(39) if c=='cupom_codigo' else 'REAL NOT NULL DEFAULT 0' if c in ('desconto_pct',) else 'TEXT DEFAULT ' + chr(39)+chr(39)}")
    if cur.execute("SELECT COUNT(*) FROM cupons").fetchone()[0] == 0:
        cur.executemany("INSERT INTO cupons (codigo, desconto_pct, validade, uso_unico_por_cliente) VALUES (?,?,?,?)",
                        SEED_CUPONS)
    conn.commit()
    conn.close()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8") or "{}")

    def serve_static(self, path):
        safe = os.path.normpath(os.path.join(FRONTEND_DIR, unquote(path).lstrip("/")))
        if not safe.startswith(FRONTEND_DIR) or not os.path.isfile(safe):
            self.send_json({"erro": "não encontrado"}, 404)
            return
        ext = os.path.splitext(safe)[1]
        ctype = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8"}.get(ext, "application/octet-stream")
        data = open(safe, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # ---------- GET ----------
    def do_GET(self):
        p = urlparse(self.path)
        path = p.path.rstrip("/") or "/"
        if path == "/":
            return self.serve_static("index.html")
        if path in ("/api/servicos", "/api/agendamentos", "/api/clientes",
                    "/api/resumo", "/api/cupons", "/api/avaliacoes", "/api/fidelidade"):
            return self.api_get(path, p)
        if path.startswith("/api/"):
            return self.send_json({"erro": "rota não encontrada"}, 404)
        return self.serve_static(path)

    def api_get(self, path, p):
        conn = get_db()
        if path == "/api/servicos":
            rows = conn.execute("SELECT * FROM servicos ORDER BY destaque DESC, categoria, nome").fetchall()
            return self.send_json([dict(r) for r in rows])
        if path == "/api/clientes":
            rows = conn.execute("SELECT * FROM clientes ORDER BY nome").fetchall()
            return self.send_json([cliente_publico(r) for r in rows])
        if path == "/api/cupons":
            rows = conn.execute("SELECT * FROM cupons ORDER BY codigo").fetchall()
            return self.send_json([dict(r) for r in rows])
        if path == "/api/avaliacoes":
            rows = conn.execute("SELECT * FROM avaliacoes ORDER BY criado_em DESC LIMIT 50").fetchall()
            media = conn.execute("SELECT COALESCE(ROUND(AVG(nota),1),0) m, COUNT(*) n FROM avaliacoes").fetchone()
            return self.send_json({"media": media["m"], "total": media["n"],
                                   "avaliacoes": [dict(r) for r in rows]})
        if path == "/api/fidelidade":
            # a cada 5 atendimentos, o próximo tem 20% de desconto
            rows = conn.execute("""
                SELECT c.id, c.nome, c.telefone, c.email,
                       COUNT(a.id) AS atendimentos
                FROM clientes c LEFT JOIN agendamentos a
                  ON a.cliente_id = c.id AND a.status IN ('agendado','concluido')
                GROUP BY c.id ORDER BY atendimentos DESC, c.nome""").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["faltam_para_beneficio"] = (5 - (d["atendimentos"] % 5)) % 5
                d["beneficio_disponivel"] = d["atendimentos"] > 0 and d["atendimentos"] % 5 == 0
                d["desconto_beneficio_pct"] = 20 if d["beneficio_disponivel"] else 0
                out.append(d)
            return self.send_json(out)
        if path == "/api/agendamentos":
            rows = conn.execute("""
                SELECT a.*, s.nome AS servico_nome, s.preco AS servico_preco, s.duracao_min
                FROM agendamentos a JOIN servicos s ON s.id = a.servico_id
                ORDER BY a.data, a.hora""").fetchall()
            return self.send_json([dict(r) for r in rows])
        if path == "/api/resumo":
            hoje = date.today().isoformat()
            total_ag = conn.execute("SELECT COUNT(*) c FROM agendamentos WHERE status='agendado'").fetchone()["c"]
            hoje_ag = conn.execute("SELECT COUNT(*) c FROM agendamentos WHERE status='agendado' AND data=?", (hoje,)).fetchone()["c"]
            total_cli = conn.execute("SELECT COUNT(*) c FROM clientes").fetchone()["c"]
            receita = conn.execute("""
                SELECT COALESCE(SUM(COALESCE(a.preco_final, s.preco)),0) t FROM agendamentos a
                JOIN servicos s ON s.id=a.servico_id WHERE a.status='agendado'""").fetchone()["t"]
            receita_bruta = conn.execute("""
                SELECT COALESCE(SUM(s.preco),0) t FROM agendamentos a
                JOIN servicos s ON s.id=a.servico_id WHERE a.status='agendado'""").fetchone()["t"]
            media = conn.execute("SELECT COALESCE(ROUND(AVG(nota),1),0) m, COUNT(*) n FROM avaliacoes").fetchone()
            proximos = conn.execute("""
                SELECT a.*, s.nome AS servico_nome FROM agendamentos a
                JOIN servicos s ON s.id=a.servico_id
                WHERE a.status='agendado' AND a.data>=? ORDER BY a.data, a.hora LIMIT 5""", (hoje,)).fetchall()
            return self.send_json({"hoje": hoje, "agendamentos_hoje": hoje_ag,
                                   "agendamentos_total": total_ag, "clientes_total": total_cli,
                                   "receita_estimada": round(receita, 2),
                                   "receita_bruta_estimada": round(receita_bruta, 2),
                                   "descontos_estimados": round(receita_bruta - receita, 2),
                                   "avaliacao_media": media["m"], "avaliacoes_total": media["n"],
                                   "proximo_agendamento": dict(proximos[0]) if proximos else None,
                                   "proximos": [dict(r) for r in proximos]})

    # ---------- POST ----------
    def do_POST(self):
        p = urlparse(self.path)
        path = p.path.rstrip("/")
        parts = [x for x in p.path.split("/") if x]
        try:
            body = self.read_json()
        except Exception:
            return self.send_json({"erro": "JSON inválido"}, 400)
        conn = get_db()
        cur = conn.cursor()

        # concluir agendamento: POST /api/agendamentos/<id>/concluir
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "agendamentos" and parts[3] == "concluir":
            try:
                aid = int(parts[2])
            except ValueError:
                return self.send_json({"erro": "id inválido"}, 400)
            c = conn.execute("UPDATE agendamentos SET status='concluido' WHERE id=? AND status='agendado'", (aid,))
            conn.commit()
            if c.rowcount == 0:
                return self.send_json({"erro": "agendamento não encontrado ou não está agendado"}, 404)
            return self.send_json({"ok": True, "id": aid, "status": "concluido"})

        if path == "/api/auth/cadastro":
            nome = (body.get("nome") or "").strip()
            email = (body.get("email") or "").strip().lower()
            telefone = (body.get("telefone") or "").strip()
            senha = body.get("senha") or ""
            if not nome or not senha or len(senha) < 4:
                return self.send_json({"erro": "nome e senha (mín. 4 caracteres) são obrigatórios"}, 400)
            if not email and not telefone:
                return self.send_json({"erro": "informe e-mail ou telefone"}, 400)
            if email and conn.execute("SELECT 1 FROM clientes WHERE email=? AND email!=''", (email,)).fetchone():
                return self.send_json({"erro": "e-mail já cadastrado"}, 400)
            cur.execute("INSERT INTO clientes (nome, telefone, email, senha_hash) VALUES (?,?,?,?)",
                        (nome, telefone, email, hash_senha(senha)))
            conn.commit()
            row = conn.execute("SELECT * FROM clientes WHERE id=?", (cur.lastrowid,)).fetchone()
            return self.send_json(cliente_publico(row), 201)

        if path == "/api/auth/login":
            login = (body.get("login") or body.get("email") or "").strip().lower()
            senha = body.get("senha") or ""
            if not login or not senha:
                return self.send_json({"erro": "informe login (e-mail ou telefone) e senha"}, 400)
            row = conn.execute("SELECT * FROM clientes WHERE lower(email)=? OR telefone=?",
                               (login, login)).fetchone()
            if not row or not row["senha_hash"] or not verifica_senha(senha, row["senha_hash"]):
                return self.send_json({"erro": "login ou senha inválidos"}, 401)
            return self.send_json({"ok": True, "cliente": cliente_publico(row)})

        if path == "/api/servicos":
            nome = (body.get("nome") or "").strip()
            if not nome:
                return self.send_json({"erro": "nome é obrigatório"}, 400)
            cur.execute("INSERT INTO servicos (nome, descricao, duracao_min, preco, categoria, destaque) VALUES (?,?,?,?,?,?)",
                        (nome, body.get("descricao", ""), int(body.get("duracao_min", 60)),
                         float(body.get("preco", 0)), body.get("categoria", ""),
                         1 if body.get("destaque") else 0))
            conn.commit()
            return self.send_json(dict(conn.execute("SELECT * FROM servicos WHERE id=?", (cur.lastrowid,)).fetchone()), 201)

        if path == "/api/clientes":
            nome = (body.get("nome") or "").strip()
            if not nome:
                return self.send_json({"erro": "nome é obrigatório"}, 400)
            cur.execute("INSERT INTO clientes (nome, telefone, email, senha_hash) VALUES (?,?,?,?)",
                        (nome, body.get("telefone", ""), (body.get("email") or "").strip().lower(),
                         hash_senha(body["senha"]) if body.get("senha") else ""))
            conn.commit()
            row = conn.execute("SELECT * FROM clientes WHERE id=?", (cur.lastrowid,)).fetchone()
            return self.send_json(cliente_publico(row), 201)

        if path == "/api/cupons":
            codigo = (body.get("codigo") or "").strip().upper()
            if not codigo:
                return self.send_json({"erro": "código é obrigatório"}, 400)
            try:
                pct = float(body.get("desconto_pct"))
            except Exception:
                return self.send_json({"erro": "desconto_pct inválido"}, 400)
            if not (0 < pct <= 100):
                return self.send_json({"erro": "desconto deve ser entre 1 e 100%"}, 400)
            validade = body.get("validade") or "2027-12-31"
            try:
                cur.execute("INSERT INTO cupons (codigo, desconto_pct, validade, uso_unico_por_cliente) VALUES (?,?,?,?)",
                            (codigo, pct, validade, 1 if body.get("uso_unico_por_cliente", True) else 0))
                conn.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"erro": "código de cupom já existe"}, 400)
            return self.send_json(dict(conn.execute("SELECT * FROM cupons WHERE id=?", (cur.lastrowid,)).fetchone()), 201)

        if path == "/api/avaliacoes":
            try:
                nota = int(body.get("nota"))
            except Exception:
                return self.send_json({"erro": "nota inválida"}, 400)
            if not (1 <= nota <= 5):
                return self.send_json({"erro": "nota deve ser de 1 a 5"}, 400)
            cliente_nome = (body.get("cliente_nome") or "").strip()
            if not cliente_nome:
                return self.send_json({"erro": "cliente_nome é obrigatório"}, 400)
            cur.execute("INSERT INTO avaliacoes (agendamento_id, cliente_nome, nota, comentario) VALUES (?,?,?,?)",
                        (body.get("agendamento_id"), cliente_nome, nota, body.get("comentario", "")))
            conn.commit()
            return self.send_json(dict(conn.execute("SELECT * FROM avaliacoes WHERE id=?", (cur.lastrowid,)).fetchone()), 201)

        if path == "/api/agendamentos":
            try:
                servico_id = int(body.get("servico_id"))
                cliente_nome = (body.get("cliente_nome") or "").strip()
                data_ = body.get("data"); hora = body.get("hora")
            except Exception:
                return self.send_json({"erro": "dados inválidos"}, 400)
            if not cliente_nome or not data_ or not hora:
                return self.send_json({"erro": "cliente_nome, data e hora são obrigatórios"}, 400)
            serv = conn.execute("SELECT * FROM servicos WHERE id=?", (servico_id,)).fetchone()
            if not serv:
                return self.send_json({"erro": "serviço não encontrado"}, 404)
            if conn.execute("SELECT 1 FROM agendamentos WHERE data=? AND hora=? AND status='agendado'",
                            (data_, hora)).fetchone():
                return self.send_json({"erro": "Horário já ocupado nesta data. Escolha outro horário."}, 400)
            # cupom
            desconto_pct = 0.0
            cupom_codigo = (body.get("cupom_codigo") or "").strip().upper()
            cupom = None
            if cupom_codigo:
                cupom = conn.execute("SELECT * FROM cupons WHERE codigo=? AND ativo=1", (cupom_codigo,)).fetchone()
                if not cupom:
                    return self.send_json({"erro": "cupom inválido ou inativo"}, 400)
                if cupom["validade"] < date.today().isoformat():
                    return self.send_json({"erro": "cupom vencido"}, 400)
                desconto_pct = float(cupom["desconto_pct"])
            preco_final = round(float(serv["preco"]) * (1 - desconto_pct / 100), 2)
            cliente_id = body.get("cliente_id")
            if not cliente_id:
                row = conn.execute("SELECT id FROM clientes WHERE nome=? AND telefone=?",
                                   (cliente_nome, body.get("telefone", ""))).fetchone()
                if row:
                    cliente_id = row["id"]
                else:
                    cur.execute("INSERT INTO clientes (nome, telefone, email) VALUES (?,?,?)",
                                (cliente_nome, body.get("telefone", ""), (body.get("email") or "").strip().lower()))
                    cliente_id = cur.lastrowid
            # uso único por cliente
            if cupom and cupom["uso_unico_por_cliente"]:
                ja = conn.execute("SELECT 1 FROM cupom_usos WHERE cupom_id=? AND cliente_id=?",
                                  (cupom["id"], cliente_id)).fetchone()
                if ja:
                    return self.send_json({"erro": "este cupom já foi usado por esta cliente (uso único)"}, 400)
            cur.execute("""INSERT INTO agendamentos
                           (servico_id, cliente_id, cliente_nome, telefone, data, hora, cupom_codigo, desconto_pct, preco_final)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (servico_id, cliente_id, cliente_nome, body.get("telefone", ""), data_, hora,
                         cupom_codigo, desconto_pct, preco_final))
            ag_id = cur.lastrowid
            if cupom:
                cur.execute("INSERT INTO cupom_usos (cupom_id, cliente_id, cliente_nome, agendamento_id) VALUES (?,?,?,?)",
                            (cupom["id"], cliente_id, cliente_nome, ag_id))
            conn.commit()
            row = conn.execute("""
                SELECT a.*, s.nome AS servico_nome, s.preco AS servico_preco FROM agendamentos a
                JOIN servicos s ON s.id=a.servico_id WHERE a.id=?""", (ag_id,)).fetchone()
            return self.send_json(dict(row), 201)
        return self.send_json({"erro": "rota não encontrada"}, 404)

    def do_DELETE(self):
        p = urlparse(self.path)
        parts = [x for x in p.path.split("/") if x]
        if len(parts) == 3 and parts[0] == "api" and parts[1] in ("servicos", "agendamentos", "cupons"):
            table = parts[1]
            try:
                item_id = int(parts[2])
            except ValueError:
                return self.send_json({"erro": "id inválido"}, 400)
            conn = get_db()
            if table == "agendamentos":
                cur = conn.execute("UPDATE agendamentos SET status='cancelado' WHERE id=? AND status='agendado'", (item_id,))
                conn.commit()
                if cur.rowcount == 0:
                    return self.send_json({"erro": "agendamento não encontrado ou já cancelado"}, 404)
                return self.send_json({"ok": True, "id": item_id, "status": "cancelado"})
            if table == "cupons":
                cur = conn.execute("UPDATE cupons SET ativo=0 WHERE id=?", (item_id,))
                conn.commit()
                if cur.rowcount == 0:
                    return self.send_json({"erro": "cupom não encontrado"}, 404)
                return self.send_json({"ok": True, "id": item_id, "ativo": 0})
            cur = conn.execute("DELETE FROM servicos WHERE id=?", (item_id,))
            conn.commit()
            if cur.rowcount == 0:
                return self.send_json({"erro": "serviço não encontrado"}, 404)
            return self.send_json({"ok": True, "id": item_id})
        return self.send_json({"erro": "rota não encontrada"}, 404)

if __name__ == "__main__":
    init_db()
    print(f"Espaço Beleza rodando em http://localhost:{PORT}")
    print(f"Banco SQLite: {DB_PATH}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
