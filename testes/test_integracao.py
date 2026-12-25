#!/usr/bin/env python3
"""Percurso completo com o OS e o SHARK de verdade (código dos repositórios) e a Claude API simulada.
Uso: OS_REPO=/caminho/os.m3d SHARK_REPO=/caminho/shark python3 testes/test_integracao.py [--manter]   (precisa de node e cryptography)"""
import base64, hashlib, http.client, io, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile
from urllib.parse import urlsplit, quote
AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI); OSR, SHR = os.environ["OS_REPO"], os.environ["SHARK_REPO"]; COMP = os.path.join(OSR, "m3d-os", "componentes")
for k in list(os.environ):
    if k.lower().endswith("_proxy") or k in ("HOST", "PORT"): del os.environ[k]
sys.dont_write_bytecode = True; os.environ["PYTHONDONTWRITEBYTECODE"] = "1"; T = tempfile.mkdtemp(prefix="est-e2e-"); os.environ["M3D_APP_DATA"] = T + "/nada"; os.environ["M3D_DB"] = T + "/os/m3d.db"; os.makedirs(T + "/os")
sys.path[:0] = [COMP, AQUI]; import m3d_auth as A, claude_falso as CF
P = dict(api=28000, adm=28443, hub=28090, int=28091, shark=28300, claude=28400); DOM = "m3d.localhost"; TOTP = A.new_secret(); n_ok = 0; procs = []
def ok(c, nome, x=""):
    global n_ok
    if not c: print("✖", nome, x); print(open(T + "/os.log").read()[-1500:]); lg = T + "/os/services/logs/estaleiro.log"; print(open(lg).read()[-3000:] if os.path.exists(lg) else ""); sys.exit(1)
    n_ok += 1; print("✔", nome)
def req(porta, m, p, b=None, host=None, hd=None, cru=False):
    x = http.client.HTTPConnection("127.0.0.1", porta, timeout=90); h = {"Host": host or "localhost", **(hd or {})}
    if b is not None and not isinstance(b, bytes): b = json.dumps(b).encode(); h.setdefault("Content-Type", "application/json")
    x.request(m, p, b, h); r = x.getresponse(); d = r.read(); x.close()
    if not cru:
        try: d = json.loads(d)
        except ValueError: pass
    return r.status, d, r
class U:
    def __init__(s): s.ck = {}
    def go(s, m, p, b=None, host=f"{DOM}:{P['hub']}", cru=False):
        o = {"Cookie": "; ".join(f"{k}={v}" for k, v in s.ck.get(host, {}).items())} if s.ck.get(host) else {}
        if m != "GET": o["Origin"] = "http://" + host
        st, d, r = req(P["hub"], m, p, b, host, o, cru)
        for c in r.msg.get_all("Set-Cookie") or []: k, v = c.split(";")[0].split("=", 1); s.ck.setdefault(host, {})[k] = v
        return st, d
    def login(s, u, pw):
        c = A.Client(u, pw); j = s.go("POST", "/api/login/start", {"user": u, "A": format(c.A, "x")})[1]; return s.go("POST", "/api/login/finish", {"sid": j["sid"], "M1": c.process(bytes.fromhex(j["salt"]), int(j["B"], 16)).hex()})[0]
    def abrir(s, app): st, j = s.go("POST", f"/api/apps/{app}/open", {}); assert st == 200, j; u = urlsplit(j["url"]); s.go("GET", u.path + "?" + u.query, host=u.netloc); return u.netloc
def esperar(porta, p, host=None):
    for _ in range(150):
        try:
            if req(porta, "GET", p, host=host)[0] == 200: return
        except OSError: pass
        time.sleep(.1)
    raise SystemExit("não subiu: " + p + open(T + "/os.log").read())
def pasta(d, raiz=""):
    b = io.BytesIO(); z = zipfile.ZipFile(b, "w")
    for p, _, fs in os.walk(d):
        for f in fs: q = os.path.join(p, f); z.write(q, raiz + os.path.relpath(q, d))
    z.close(); return b.getvalue()
def zipd(F): b = io.BytesIO(); z = zipfile.ZipFile(b, "w"); [z.writestr(k, v) for k, v in F.items()]; z.close(); return b.getvalue()
try:
    CF.subir(P["claude"]); env = {**os.environ, "M3D_SECRET": "x" * 40, "M3D_API_PORT": str(P["api"]), "M3D_ADMIN_PORT": str(P["adm"]), "M3D_HUB_PORT": str(P["hub"]), "M3D_HUB_API_PORT": str(P["int"]), "M3D_HUB_URL": f"http://{DOM}:{P['hub']}", "M3D_ALLOW_APP_INSTALL": "1", "M3D_ADMIN_PASSWORD": "senha-admin", "M3D_ADMIN_TOTP": TOTP}
    subprocess.run([sys.executable, COMP + "/m3d_server.py", "--init-admin", "root"], env=env, cwd=T, check=True, stdout=subprocess.DEVNULL); procs.append(subprocess.Popen([sys.executable, "-u", COMP + "/m3d_server.py"], env=env, cwd=T, stdout=open(T + "/os.log", "ab"), stderr=subprocess.STDOUT)); esperar(P["hub"], "/health", DOM)
    shutil.copytree(SHR + "/server", T + "/shark"); procs.append(subprocess.Popen(["node", T + "/shark/server.js"], cwd=T + "/shark", env={**os.environ, "PORT": str(P["shark"]), "SHARK_PASSWORD": "principal-1", "AI_PROVIDER": "anthropic", "AI_API_KEY": "chave-shark", "AI_BASE_URL": f"http://127.0.0.1:{P['claude']}", "SHARK_LEITOR_JS": "off"}, stdout=open(T + "/shark.log", "ab"), stderr=subprocess.STDOUT)); esperar(P["shark"], "/api/health")
    subprocess.run(["node", "usuarios.js", "criar", "estaleiro", "editor", "senha-estaleiro-1"], cwd=T + "/shark", check=True, stdout=subprocess.DEVNULL); SB = {"Authorization": "Basic " + base64.b64encode(b"shark:principal-1").decode()}
    req(P["shark"], "PUT", "/api/board", {"v": 1, "projects": [{"id": "p9", "kind": "idea", "name": "Loja de peças", "sum": "Vender peças impressas", "companyId": "c1", "profile": {"resumo": "Loja online de peças 3D", "publico": "Makers"}, "facts": [{"campo": "nota", "categoria": "mercado", "rotulo": "Clientes", "valor": "40 oficinas", "fonte": "entrevista"}], "rk": [{"x": "Frete caro"}]}], "companies": [{"id": "c1", "name": "M3D Tech"}], "settings": {}}, hd=SB)
    j = req(P["adm"], "POST", "/admin/login", {"user": "root", "password": "senha-admin", "otp": A.totp(TOTP)})[1]; AH = {"Authorization": "Bearer " + j["session"]}; adm = lambda m, p, b=None: req(P["adm"], m, p, b, hd=AH)[:2]
    for u in ("ana", "bia", "caio"): adm("POST", "/admin/users", {"name": u, "password": f"senha-{u}-1"})

    # o Estaleiro entra no OS como qualquer app
    st, pv = adm("POST", "/admin/packages", open(RAIZ + "/estaleiro.m3dapp", "rb").read()); ok(st == 200, "o console do OS aceita estaleiro.m3dapp", pv)
    st, r = adm("POST", f"/admin/packages/{pv['token']}/install", {"start": True}); ok(r.get("estado") == "running", "instalado e em execução", r); st, r = adm("POST", "/admin/hub/apps", {"id": "estaleiro", "status": "published", "visibility": "public"}); ok(st == 200, "publicado na loja do hub", r)
    ana, bia, caio = U(), U(), U(); H = {}
    for u, n in ((ana, "ana"), (bia, "bia"), (caio, "caio")): assert u.login(n, f"senha-{n}-1") == 200; assert u.go("POST", "/api/apps/estaleiro/install", {"price": 0})[0] == 200; H[n] = u.abrir("estaleiro")
    HE = H["ana"]; e = lambda u, m, p, b=None, cru=False: u.go(m, p, b, HE, cru); st, h = e(ana, "GET", "/", cru=True); ok(st == 200 and b"Estaleiro" in h, "a tela abre pelo gateway, com a sessão do painel")
    ok(req(9400, "GET", "/api/eu", hd={"X-M3D-User": "ana"})[0] == 401 and req(9400, "GET", "/api/eu", hd={"X-M3D-User": "ana", "X-M3D-Token": "falso.x"})[0] == 401, "cabeçalho de usuário forjado é recusado")

    # ativação e papéis
    ok(e(ana, "GET", "/api/ajustes")[0] == 403 and e(ana, "POST", "/api/ativar", {"codigo": "errado"})[0] == 403, "sem código não há gestor"); time.sleep(.3); cod = re.search(r"ATIVAÇÃO: (\w+)", adm("GET", "/admin/packages/estaleiro/logs")[1]["log"])[1]
    ok(e(ana, "POST", "/api/ativar", {"codigo": cod})[0] == 200 and e(bia, "POST", "/api/ativar", {"codigo": cod})[0] == 409, "o código dos logs ativa uma única vez")
    st, x = e(bia, "POST", "/api/projetos", {"texto": "Um app para trocar livros entre vizinhos"}); ok(st == 200 and e(bia, "POST", f"/api/projetos/{x['id']}/plano", {})[0] == 403, "visitante envia ideia, mas não gasta IA"); ok(e(caio, "GET", f"/api/projetos/{x['id']}")[0] == 404, "um usuário não vê o projeto do outro")
    ok(e(ana, "POST", "/api/ajustes", {"shark_url": "http://10.0.0.1"})[0] == 400, "endereço sem https é recusado")
    st, r = e(ana, "POST", "/api/ajustes", {"claude_chave": "sk-teste", "claude_url": f"http://127.0.0.1:{P['claude']}", "shark_url": f"http://127.0.0.1:{P['shark']}", "shark_usuario": "estaleiro", "shark_senha": "senha-estaleiro-1", "os_url": f"http://127.0.0.1:{P['adm']}", "custo_pacote": 5}); ok(st == 200, "ajustes gravados", r)
    a = json.dumps(e(ana, "GET", "/api/ajustes")[1]); ok("sk-teste" not in a and "senha-estaleiro-1" not in a, "as chaves nunca voltam para o navegador"); ok(oct(os.stat(T + "/os/services/data/estaleiro/estaleiro.db").st_mode)[-3:] == "600", "o banco só é lido pelo dono")
    for q in ("shark", "claude"): st, r = e(ana, "POST", "/api/ajustes/testar/" + q, {}); ok(st == 200, "teste de conexão: " + r.get("mensagem", str(r)))
    p0 = CF.PEDIDOS[-1]; ok(p0["chave"] == "sk-teste" and p0["versao"] and p0["corpo"]["output_config"]["format"]["type"] == "json_schema" and "temperature" not in p0["corpo"], "pedido à Claude API com saída estruturada")

    # SHARK: trazer item, plano, devolver
    L = e(ana, "GET", "/api/shark/itens")[1]; ok(any(i["ref"] == "p:p9" and i["tipo"] == "Ideia" for i in L), "itens do hub do SHARK listados"); st, x = e(ana, "POST", "/api/projetos", {"shark": "p:p9"}); d = e(ana, "GET", "/api/projetos/" + x["id"])[1]["entrada"]["docs"][0]["texto"]; ok("40 oficinas" in d and "Frete caro" in d and "M3D Tech" in d, "item do SHARK chega com fatos, riscos e empresa")
    st, x = e(ana, "POST", "/api/projetos", {"nome": "Oficina", "texto": "App para oficinas de impressão 3D registrarem orçamentos e recados da equipe."}); I = x["id"]
    docx = zipd({"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Requisito: exportar orçamento</w:t></w:r></w:p></w:body></w:document>'}); st, r = e(ana, "POST", f"/api/projetos/{I}/docs?nome=req.docx", docx); ok(st == 200, "documento Word lido", r)
    ok(e(ana, "POST", f"/api/projetos/{I}/docs?nome=x.exe", b"MZ")[0] == 400, "tipo de arquivo não suportado é recusado"); st, r = e(ana, "POST", f"/api/projetos/{I}/links", {"links": "http://127.0.0.1/x"}); ok(st == 200 and r["paginas"][0]["erro"], "links passam pela proteção do SHARK contra endereços internos")
    def tarefa(st, r, u=ana, falha=False):
        assert st == 200, r
        for _ in range(200):
            t = e(u, "GET", "/api/tarefas/" + r["tarefa"])[1]
            if t["estado"] != "rodando": break
            time.sleep(.15)
        ok((t["estado"] == "ok") != falha, "tarefa: " + t["mensagem"], t); return t
    n = len(CF.PEDIDOS); ok(e(ana, "POST", f"/api/projetos/{I}/escopo", {})[0] == 409, "escopo exige plano aprovado"); t = tarefa(*e(ana, "POST", f"/api/projetos/{I}/plano", {"pesquisar": True})); ok(t["uso"].get("via") == "SHARK" and CF.PEDIDOS[-1]["chave"] == "chave-shark", "plano elaborado pela IA do SHARK (/api/ai)"); ok("Requisito: exportar" in json.dumps(CF.PEDIDOS[-1]["corpo"], ensure_ascii=False), "o documento entra no pedido")
    pj = e(ana, "GET", f"/api/projetos/{I}")[1]; pl = pj["plano"]; m = pl["projecao"]["meses"]; ok(pl["fontes_web"][0]["url"].startswith("https://exemplo") and any("estimativas" in x for x in pl["avisos"]), "fontes da web guardadas e estimativas sinalizadas")
    ok(m[0]["receita"] == 8 * 149 and m[0]["caixa"] == round(-60000 + 8 * 149 * .85 - 9000) and m[1]["clientes"] == round(8 * .96 + 8 * 1.12), "projeção confere com a conta feita à mão"); pl["financeiro"]["custo_fixo_mensal"] = 1000; r = e(ana, "POST", f"/api/projetos/{I}/plano/salvar", {"plano": pl})[1]; ok(r["plano"]["projecao"]["equilibrio"] == 1, "mudar premissa recalcula a projeção")
    e(ana, "POST", f"/api/projetos/{I}/plano/aprovar", {}); st, r = e(ana, "POST", f"/api/projetos/{I}/shark", {}); ok(st == 200, "plano gravado como estudo no SHARK", r); est = req(P["shark"], "GET", "/api/projects/est-" + I, hd=SB)[1]; ok(est["out"]["mercado"].startswith("## Resumo") and est["struct"]["criterios"] and est["perfil"]["publico"], "estudo no formato do SHARK")
    est["out"]["perguntas"] = "feito lá"; req(P["shark"], "PUT", "/api/projects/est-" + I, est, hd=SB); e(ana, "POST", f"/api/projetos/{I}/shark", {}); ok(req(P["shark"], "GET", "/api/projects/est-" + I, hd=SB)[1]["out"]["perguntas"] == "feito lá", "reenviar mantém o que foi feito no SHARK")
    shk = json.dumps({"format": "shark", "version": 1, "estudo": est, "hub": {}}).encode(); ok(e(ana, "POST", f"/api/projetos/{I}/docs?nome=a.shark", shk)[0] == 200, "arquivo .shark importado")

    # escopo e geração
    tarefa(*e(ana, "POST", f"/api/projetos/{I}/escopo", {})); ok(e(ana, "POST", f"/api/projetos/{I}/gerar/oficina-tarefas", {})[0] == 409, "gerar exige escopo aprovado"); ok(e(ana, "POST", f"/api/projetos/{I}/escopo/aprovar", {})[0] == 200, "escopo aprovado")
    tarefa(*e(ana, "POST", f"/api/projetos/{I}/gerar/oficina-tarefas", {})); n = len(CF.PEDIDOS); tarefa(*e(ana, "POST", f"/api/projetos/{I}/gerar/oficina-mural", {})); ok(len(CF.PEDIDOS) - n == 2 and "subprocess não é permitido" in json.dumps(CF.PEDIDOS[-1]["corpo"], ensure_ascii=False), "pacote reprovado volta ao Claude com os erros e sai corrigido")
    pk = {p["id"]: p for p in e(ana, "GET", "/api/pacotes")[1]}; vt, vm = pk["oficina-tarefas"]["versoes"][0], pk["oficina-mural"]["versoes"][0]; V = lambda v: e(ana, "GET", "/api/versoes/" + v)[1]
    ht = next(a["texto"] for a in V(vt["id"])["arquivos"] if a["nome"] == "app/index.html"); ok(ht.index("const ITENS" if "const ITENS" in ht else "let tarefas") > ht.index('id="lista"'), "script adiado do <head> foi para o fim da página"); ok(V(vm["id"])["manifesto"]["process"]["port"] == 9410, "porta escolhida sem conflito")
    st, h = e(ana, "GET", f"/api/versoes/{vt['id']}/previa", cru=True); ok(st == 200 and b"previa" in h, "prévia isolada"); x = req(9400, "GET", "/api/versoes/" + vt["id"] + "/previa"); ok(x[0] == 401, "prévia exige sessão")

    # liberação
    ok(e(ana, "POST", f"/api/versoes/{vt['id']}/instalar", {})[0] == 409, "instalar exige aprovação"); [e(ana, "POST", f"/api/versoes/{v['id']}/aprovar", {}) for v in (vt, vm)]; st, r = e(ana, "POST", f"/api/versoes/{vt['id']}/instalar", {}); ok(st == 409 and "2FA" in r["error"], "instalar exige sessão do console")
    ok(e(ana, "POST", "/api/os/entrar", {"usuario": "root", "senha": "senha-admin", "codigo": "000000"})[0] == 401, "2FA errado é recusado"); st, r = e(ana, "POST", "/api/os/entrar", {"usuario": "root", "senha": "senha-admin", "codigo": A.totp(TOTP)}); ok(st == 200, "sessão do console aberta com 2FA", r)
    arq = f"{T}/os/services/data/estaleiro/pacotes/{vt['id']}.m3dapp"; bom = open(arq, "rb").read(); open(arq, "ab").write(b"x"); ok(e(ana, "POST", f"/api/versoes/{vt['id']}/instalar", {})[0] == 409, "arquivo adulterado depois da aprovação não instala"); open(arq, "wb").write(bom)
    for v in (vt, vm): st, r = e(ana, "POST", f"/api/versoes/{v['id']}/instalar", {}); ok(st == 200 and r["estado"] in ("instalado", "running"), "instalado no OS: " + r.get("estado", str(r)))
    for i, c in (("oficina-tarefas", {"billing": "free", "price": 0, "visibility": "public"}), ("oficina-mural", {"billing": "once", "price": 30, "visibility": "restricted", "usuarios": ["bia"]})): st, r = e(ana, "POST", f"/api/pacotes/{i}/publicar", {**c, "status": "published", "subdomain": i}); ok(st == 200, "na loja: " + r.get("url", str(r)))
    loja = lambda u: {a["id"] for a in u.go("GET", "/api/me")[1]["store"]}; ok("oficina-mural" in loja(bia) and "oficina-mural" not in loja(caio), "app restrito aparece só para quem foi escolhido"); vt_ = lambda u: {a["id"] for a in e(u, "GET", "/api/vitrine")[1]["apps"]}; ok(vt_(caio) == {"oficina-tarefas"}, "o marketplace do Estaleiro respeita a mesma restrição")

    # os apps gerados funcionam para o usuário final
    adm("POST", "/admin/hub/wallets/bia", {"amount": 100, "memo": "teste"}); ok(bia.go("POST", "/api/apps/oficina-mural/install", {"price": 30, "spend_limit": 50})[0] == 200, "bia compra o mural com TM3D"); hm = bia.abrir("oficina-mural"); st, h = bia.go("GET", "/", host=hm, cru=True); ok(st == 200 and b"Mural" in h, "o serviço gerado abre no subdomínio")
    k = {"texto": "Impressora 2 parada", "destaque": True, "chave": "compra-0001"}; [bia.go("POST", "/api/recados", k, hm) for _ in range(2)]; j = bia.go("GET", "/api/recados", host=hm)[1]; ok(j["saldo"] == 68 and len(j["recados"]) == 1 and j["usuario"] == "bia", "destaque cobrado uma única vez, com identidade certa", j)
    ok(bia.go("POST", "/api/recados", {"texto": "", "chave": "compra-0002"}, hm)[0] == 400 and bia.go("GET", "/../server.py", host=hm)[0] == 404 and req(9410, "GET", "/api/recados", hd={"X-M3D-User": "ana"})[0] == 401, "serviço valida entrada, caminho e token"); caio.go("POST", "/api/apps/oficina-tarefas/install", {"price": 0}); hc = caio.abrir("oficina-tarefas"); ok(b"Tarefas" in caio.go("GET", "/", host=hc, cru=True)[1], "o app de tela abre no painel")

    # alterar, atualizar, voltar
    e(ana, "POST", "/api/papeis", {"usuario": "bia", "papel": "autor"}); tarefa(*e(ana, "POST", f"/api/versoes/{vt['id']}/alterar", {"instrucoes": "botões maiores"})); nv = {p["id"]: p for p in e(ana, "GET", "/api/pacotes")[1]}["oficina-tarefas"]["versoes"][0]; ok(nv["versao"] == "1.0.1", "mudança pedida ao Claude vira nova versão")
    e(ana, "POST", f"/api/versoes/{nv['id']}/aprovar", {}); e(ana, "POST", f"/api/versoes/{nv['id']}/instalar", {}); ok(b"font-size:20px" in caio.go("GET", "/", host=hc, cru=True)[1], "atualização chega ao usuário"); e(ana, "POST", f"/api/versoes/{vt['id']}/instalar", {}); ok(b"font-size:20px" not in caio.go("GET", "/", host=hc, cru=True)[1], "voltar para a versão anterior funciona")

    # cobrança do próprio Estaleiro
    st, x = e(bia, "POST", "/api/vitrine/lista-de-tarefas/copiar", {"nome": "Lista da Bia"}); ok(st == 200, "autor cria pacote a partir de uma base", x); bia.go("POST", "/api/apps/estaleiro/settings", {"spend_limit": 0}); st, r = e(bia, "POST", f"/api/versoes/{x['versao']}/alterar", {"instrucoes": "x"}); ok(st == 402, "sem limite na carteira, a geração não começa", r); bia.go("POST", "/api/apps/estaleiro/settings", {"spend_limit": 50}); tarefa(*e(bia, "POST", f"/api/versoes/{x['versao']}/alterar", {"instrucoes": "x"}), u=bia); time.sleep(.3); ok(bia.go("GET", "/api/me")[1]["balance"] == 63, "5 TM3D cobrados depois da entrega")
    ok(e(bia, "POST", f"/api/versoes/{x['versao']}/aprovar", {})[0] == 403 and e(bia, "POST", "/api/vitrine/lista-de-tarefas/copiar", {"nome": "x", "id": "oficina-tarefas"})[0] == 409, "autor não aprova nem ocupa id de outro pacote")

    # conversões
    def imp(b, arq, **q): st, r = e(ana, "POST", "/api/importar?" + "&".join(f"{k}={quote(v)}" for k, v in {"arquivo": arq, "kinds": "desktop,phone", **q}.items()), b); return st, r, V(r["versao"]) if st == 200 else None
    st, r, v = imp(pasta(OSR + "/exemplos/web-app-contador"), "contador.zip", name="Contador"); ok(st == 200 and v["manifesto"]["web"] == "app/index.html" and v["relatorio"]["ok"], "web app do repositório convertido", r)
    st, r, v = imp(zipd({"dist/index.html": '<!doctype html><html lang="pt"><head><title>V</title><script type="module" crossorigin src="/assets/i.js"></script></head><body></body></html>', "dist/assets/i.js": "console.log(1)", "package.json": '{"scripts":{"build":"vite build"}}', "src/main.js": "x"}), "vite.zip", name="Feito no Vite"); ok(st == 200 and "console.log(1)" in next(a["texto"] for a in v["arquivos"] if a["nome"] == "app/index.html"), "build do Vite (dist) convertido, com caminhos absolutos", r)
    st, r, _ = imp(zipd({"index.html": '<script type="module" src="/src/main.js"></script>', "package.json": '{"scripts":{"build":"vite build"}}'}), "f.zip", name="Fonte"); ok(st == 400 and "npm run build" in r["error"], "código-fonte sem build é explicado", r)
    st, r, v = imp(zipd({"proj/package.json": '{"scripts":{"start":"node server.js"}}', "proj/server.js": "require('http').createServer((q,r)=>r.end('ok')).listen(process.env.PORT)", "proj/.env": "K=1", "proj/dist/index.html": "<html></html>"}), "node.zip", name="API Node"); ok(st == 200 and v["manifesto"]["runtime"] == "docker" and not any(".env" in a["nome"] for a in v["arquivos"]) and any(".env" in x for x in v["relatorio"]["avisos"]), "servidor Node vira contêiner e o .env fica de fora", r)
    st, r, v = imp(zipd({"main.py": "from fastapi import FastAPI\napp=FastAPI()", "requirements.txt": "fastapi\nuvicorn"}), "p.zip", name="API Python"); ok("uvicorn" in next(a["texto"] for a in v["arquivos"] if a["nome"] == "app/Dockerfile"), "app FastAPI recebe Dockerfile com uvicorn")
    st, r, v = imp(pasta(OSR + "/exemplos/app-com-creditos").replace(b"", b""), "o.m3dapp"); ok(st == 400 and "LEIA-ME" in r["error"], "pacote com arquivo fora do padrão é recusado com o motivo do OS", r)
    F = {"m3dapp.json": open(OSR + "/exemplos/app-com-creditos/m3dapp.json").read(), "app/server.py": open(OSR + "/exemplos/app-com-creditos/app/server.py").read()}; st, r, v = imp(zipd(F), "orcador.m3dapp"); ok(st == 200 and v["estado"] == "validada" and v["espec"]["hub"]["price"] == 50, "pacote pronto do OS importado", r)
    st, r, v = imp(zipd({**F, "m3dapp.json": F["m3dapp.json"].replace("orcador-3d", "vazado"), "app/k.py": "K='sk-ant-api03-" + "a" * 40 + "'"}), "v.m3dapp"); ok(v["estado"] == "reprovada", "pacote com chave dentro é reprovado")
    adm("POST", "/admin/packages/oficina-mural/stop", {}); ok(any(i["id"] == "oficina-mural" and i["situacao"] == "stopped" for i in e(ana, "GET", "/api/os")[1]["itens"]), "a tela de liberação mostra o estado real do OS"); st, r = e(ana, "POST", f"/api/versoes/{vm['id']}/refazer", {}); ok(st == 200 and V(r["versao"])["manifesto"]["process"]["port"] not in (9400, 9410), "refazer troca a porta", r)
    st, r = e(ana, "POST", "/api/externo", {"name": "Site externo", "upstream": "https://exemplo.com"}); ok(st == 200, "app externo registrado no hub", r); adm("POST", "/admin/packages/oficina-tarefas/uninstall", {}); e(ana, "GET", "/api/os"); ok(not {p["id"]: p for p in e(ana, "GET", "/api/pacotes")[1]}["oficina-tarefas"]["estado_os"], "desinstalação feita no console é refletida aqui")
    ok(adm("GET", "/admin/hub/verify")[1]["ok"], "livro-razão do OS íntegro ao final"); print(f"\n{n_ok} verificações passaram")
    if "--manter" in sys.argv:
        ck = {n: u.ck for n, u in (("ana", ana), ("bia", bia))}; json.dump({"ck": ck, "host": HE, "projeto": I, "vt": nv["id"], "vm": vm["id"], "T": T, "totp": TOTP}, open("/tmp/e2e.json", "w")); print("no ar", flush=True); time.sleep(3000)
finally:
    for p in procs: p.terminate()
    subprocess.run(["pkill", "-f", T + "/os/services/apps/"], check=False)
    for f in ("estaleiro", "oficina-mural"):
        try: import sqlite3; [os.killpg(r[0], 15) for r in sqlite3.connect(T + "/os/m3d.db").execute("SELECT pid FROM packages WHERE id=? AND pid>0", (f,))]
        except Exception: pass
    if "--manter" not in sys.argv: shutil.rmtree(T, ignore_errors=True)
