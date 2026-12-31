"""Sincronização com a página do portfólio: python3 testes/test_catalogo.py"""
import html, http.server, json, os, re, sys, tempfile, threading
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + "/app"); os.environ["M3D_APP_DATA"] = tempfile.mkdtemp(); ARQ = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): b = ARQ.get(s.path); s.send_response(200 if b else 404); s.end_headers(); s.wfile.write((b or "").encode())
    def log_message(s, *a): pass
W = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=W.serve_forever, daemon=True).start(); os.environ["PORTFOLIO_API"] = os.environ["PORTFOLIO_CRU"] = f"http://127.0.0.1:{W.server_port}"
import nucleo as N, portfolio as PF, catalogo as C, publico as PB
n_ok = 0
def ok(c, t, x=""):
    global n_ok
    if not c: print("✖", t, x); sys.exit(1)
    n_ok += 1; print("✔", t)
F = json.load(open(R + "/app/portfolio.json")); A = json.load(open(R + "/app/portfolio-antes.json")); Q = json.load(open(R + "/app/quadros.json")); E = html.escape
def pagina(L):
    G = {}; [G.setdefault(x["area"], []).append(x) for x in L]
    return "<h1>Apps</h1>" + "".join(f"<section><h2>{E(a)}</h2><ul>" + "".join(f'<li><svg viewBox="0 0 1 1">{x["svg"]}</svg><h3>{E(x["nome"])}{" <mark>Novo</mark>" if x["novo"] else ""}</h3><p>{E(x["descricao"])}</p><p class="m">' + (f'<a href="{x["url"]}">site</a>' if x["url"] else "") + (f'<a href="{x["codigo"]}">Código</a>' if x["codigo"] else "") + "<span>dez 2026</span></p></li>" for x in X) + "</ul></section>" for a, X in G.items())
ok(len({x["id"] for x in F}) == len(F) and set(Q) == {x["id"] for x in F}, "todo app da lista tem quadro de resumo"); ok([x["nome"] for x in C.ler(pagina(F))] == [x["nome"] for x in F], "a página é lida por inteiro e na ordem")
# instalação antiga, com a 1ª lista
N.iniciar(); PF.iniciar()
with N.db() as c:
    for n, (i, a) in enumerate((i, a) for i, a in A.items() if a["na_1a_lista"] and i != "jah"): c.execute("INSERT INTO portfolio VALUES(?,?,'{}',?)", (i, json.dumps({"id": i, "icone": "x", "loja": True, "publico": i != "ph7", "projeto": "p1", **{k: a[k][0] for k in C.K + ("falta",)}} | ({"descricao": "meu texto"} if i == "gusto" else {})), n))
    c.execute("INSERT INTO config VALUES('portfolio_semente','true')")
PF.gravar("ana", {"nome": "App só daqui"}); C.iniciar(False); L = PF.listar(); D = {x["id"]: x for x in L}; pag = [x["nome"] for x in F if x["id"] != "jah"]
ok([x["nome"] for x in L][:len(pag)] == pag and L[-1]["nome"] == "App só daqui", "site antigo passa a ter a lista da página, na mesma ordem"); ok("jah" not in D and C.situacao()["fora"] == ["JAH"], "o que foi excluído aqui não volta sozinho"); ok(D["gusto"]["descricao"] == "meu texto" and any("Gusto" in m for m in C.situacao()["mantidos"]), "texto editado aqui é mantido e apontado"); ok(D["appet"]["projeto"] == "p1" and not D["ph7"]["publico"], "projeto e visibilidade continuam")
# leitura do repositório
try: C.buscar(); ok(False, "repositório vazio")
except N.Erro as e: ok("vazio" in str(e) and len(PF.listar()) == len(L), "repositório vazio: avisa e não mexe em nada")
U = "/LACibermedicina/portifolio/HEAD/index.html"; ARQ[U] = pagina(F); r = C.buscar(); ok(not (r["novos"] or r["mudaram"] or r["sairam"]), "página igual não muda nada", r)
G = [dict(x) for x in F if x["id"] != "somnia"] + [{"nome": "App Futuro", "area": "Aprendizagem", "descricao": "Chegou agora.", "url": "https://futuro.m3d.pro", "codigo": "", "svg": '<path d="M1 1"/><script>x</script><rect onload="a" width="3"/>', "novo": True}]; next(x for x in G if x["id"] == "tocata")["url"] = "https://toca.m3d.pro"; ARQ[U] = pagina(G); r = C.buscar(); D = {x["id"]: x for x in PF.listar()}
ok(r["novos"] == ["App Futuro"] and D["app-futuro"]["svg"] == '<path d="M1 1"></path><rect width="3"></rect>', "app novo na página entra aqui, com ícone limpo", D["app-futuro"].get("svg")); ok(r["mudaram"] == ["Tocata"] and D["tocata"]["url"] == "https://toca.m3d.pro", "endereço trocado na página troca aqui"); ok(r["sairam"] == ["Somnia"] and "somnia" in D and "somnia" not in {x["id"] for x in PB.publicos()}, "app que sai da página some das listas públicas, sem perder dados")
PF.gravar("ana", {**D["tocata"], "falta": "nota"}); ok(PF.um("tocata").get("fonte") and PF.um("tocata").get("svg"), "editar um app não desliga a sincronização"); ARQ[U] = pagina(F); C.buscar(); ok("somnia" in {x["id"] for x in PB.publicos()} and PF.um("tocata")["url"] == "https://tocata.m3d.pro", "voltou à página, volta aqui")
ARQ[U] = pagina(F[:8])
try: C.buscar(); ok(False, "página incompleta")
except N.Erro as e: ok("incompleta" in str(e), "página pela metade não apaga a lista")
PF.excluir("ana", "axon"); ARQ[U] = pagina(F); C.buscar(); ok("axon" not in {x["id"] for x in PF.listar()}, "excluído aqui continua fora"); C.voltar("ana"); ok({"axon", "jah"} <= {x["id"] for x in PF.listar()}, "Trazer de volta recupera os excluídos")
t = "51 apps\n" + "".join(f"\n{a}\n{len(X)} apps\n" + "".join(f"{x['nome']}{' Novo' if x['novo'] else ''}\n{x['descricao']}\n\n" + (x["url"].replace("https://", "") + "\n" if x["url"] else "") + ("Código\n" if x["codigo"] else "") + "dez 2026\n\n" for x in X) for a, X in ((a, [x for x in F if x["area"] == a]) for a in dict.fromkeys(x["area"] for x in F))) + "Como a lista foi montada\nTexto."; T = C.ler(t)
ok([(x["nome"], x["area"], x["url"], x["novo"]) for x in T] == [(x["nome"], x["area"], x["url"], x["novo"]) for x in F], "texto copiado da página também serve")
C.conciliar(T, "colado"); ok(PF.um("tocata")["codigo"] == next(x["codigo"] for x in F if x["id"] == "tocata"), "colar texto sem endereços não apaga o código"); print(f"\n{n_ok} verificações passaram")
