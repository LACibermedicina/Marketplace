"""Mural comum a todos os usuários. Destacar um recado cobra TM3D."""
import time
from m3d_sdk import Falha, banco, rota

DESTAQUE = 2


def abrir():
    c = banco()
    c.execute("CREATE TABLE IF NOT EXISTS recados(id INTEGER PRIMARY KEY, autor TEXT, texto TEXT, ts REAL, destaque INTEGER DEFAULT 0, chave TEXT UNIQUE)")
    return c


@rota("GET", "/api/recados")
def listar(p):
    c = abrir()
    try:
        linhas = c.execute("SELECT id, autor, texto, ts, destaque FROM recados ORDER BY destaque DESC, id DESC LIMIT 100").fetchall()
        return {"usuario": p.usuario, "saldo": p.saldo(), "preco": DESTAQUE, "recados": [dict(x) for x in linhas]}
    finally:
        c.close()


@rota("POST", "/api/recados")
def criar(p):
    texto = str(p.corpo.get("texto", "")).strip()[:500]
    chave = str(p.corpo.get("chave", ""))
    destaque = p.corpo.get("destaque") is True
    if not texto:
        raise Falha("Escreva o recado.")
    if not 8 <= len(chave) <= 80:
        raise Falha("Pedido sem chave; recarregue a página.")
    if destaque:
        p.cobrar(DESTAQUE, "Recado em destaque", chave)
    c = abrir()
    try:
        with c:
            c.execute("INSERT OR IGNORE INTO recados(autor, texto, ts, destaque, chave) VALUES(?,?,?,?,?)", (p.usuario, texto, time.time(), int(destaque), p.usuario + ":" + chave))
    finally:
        c.close()
    return {"ok": True}


@rota("DELETE", "/api/recados")
def excluir(p):
    c = abrir()
    try:
        with c:
            n = c.execute("DELETE FROM recados WHERE id=? AND autor=?", (str(p.consulta.get("id", "")), p.usuario)).rowcount
    finally:
        c.close()
    if not n:
        raise Falha("Só o autor pode excluir o recado.", 403)
    return {"ok": True}
