#!/usr/bin/env python3
"""Instalador da VPS e domínio próprio: nginx, hub, console e SHARK de verdade; systemd, certbot e DNS simulados. Rode como root em máquina descartável.
Uso: OS_REPO=... SHARK_REPO=... python3 testes/test_vps.py"""
import base64, http.client, json, os, re, shutil, socket, ssl, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI); COMP = os.environ["OS_REPO"] + "/m3d-os/componentes"; SHR = os.environ["SHARK_REPO"]
for k in list(os.environ):
    if k.lower().endswith("_proxy") or k in ("HOST", "PORT"): del os.environ[k]
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"; sys.dont_write_bytecode = True; T = tempfile.mkdtemp(prefix="vps-"); os.chmod(T, 0o755); os.environ["M3D_DB"] = T + "/x.db"; sys.path[:0] = [COMP, AQUI]; os.environ["M3D_APP_DATA"] = T + "/nada"; import m3d_auth as A
D = "marketplace.m3d.pro"; TOTP = A.new_secret(); n_ok = 0; procs = []; OSB, BASE = T + "/os.m3d", T + "/estaleiro"
def ok(c, n, x=""):
    global n_ok
    if not c: print("✖", n, x); print(open(T + "/svc.log").read()[-2500:] if os.path.exists(T + "/svc.log") else ""); sys.exit(1)
    n_ok += 1; print("✔", n)
B = T + "/bin"; os.makedirs(B); os.makedirs(OSB + "/etc"); os.makedirs(OSB + "/data/pki"); os.makedirs(T + "/le")
def exe(n, t): open(f"{B}/{n}", "w").write(t); os.chmod(f"{B}/{n}", 0o755)
exe("systemctl", f'''#!/bin/bash
echo "$*" >> {T}/systemctl.log
case "$1 $2" in
 "restart estaleiro") [ -f {T}/pid ] && kill $(cat {T}/pid) 2>/dev/null; sleep .5
   U=/etc/systemd/system/estaleiro.service; set -a; . "$(grep ^EnvironmentFile= $U | cut -d= -f2-)"; set +a; cd {BASE}/data; HOME={BASE}/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 setsid setpriv --reuid estaleiro --regid estaleiro --clear-groups $(grep ^ExecStart= $U | cut -d= -f2-) >> {T}/svc.log 2>&1 < /dev/null 9>&- & echo $! > {T}/pid ;;
 "reload nginx") nginx -s reload ;; esac; exit 0''')
exe("getent", f'''#!/bin/bash
[ "$2" = {D} ] && {{ [ -f {T}/dns ] && echo "159.223.22.82 STREAM {D}"; exit 0; }}; exec /usr/bin/getent "$@"''')
exe("certbot", f'''#!/bin/bash
[ -f {T}/le-falha ] && {{ echo 'Detail: 159.223.22.82: Invalid response'; exit 1; }}
mkdir -p {T}/le/{D}; openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN={D} -addext subjectAltName=DNS:{D} -keyout {T}/le/{D}/privkey.pem -out {T}/le/{D}/fullchain.pem 2>/dev/null''')
exe("curl", f'''#!/bin/bash
for a in "$@"; do [ "$a" = https://api.ipify.org ] && {{ echo 159.223.22.82; exit 0; }}; done
exec /usr/bin/curl --resolve {D}:443:127.0.0.1 -k "$@"''')
env = {**os.environ, "PATH": B + ":" + os.environ["PATH"], "M3D_BASE": OSB, "ESTALEIRO_BASE": BASE, "LE_DIR": T + "/le", "SHARK_DIR": T + "/sk", "COMUM_ENV": T + "/comum.env", "APPET_ENV": T + "/nada.env"}
def instalar(*a): r = subprocess.run(["bash", RAIZ + "/deploy/vps-instalar.sh", *a], env=env, capture_output=True, text=True); return r.returncode, re.sub(r"\033\[\d+m", "", r.stdout + r.stderr)
class Nav:
    def __init__(s): s.ck = ""
    def go(s, m, p, b=None, origem="https://" + D, cru=False, **h):
        x = http.client.HTTPSConnection("127.0.0.1", 443, timeout=60, context=ssl._create_unverified_context()); x.request(m, p, b if isinstance(b, bytes) else json.dumps(b) if b is not None else None, {"Host": D, "Cookie": s.ck, **({"Origin": origem} if m != "GET" else {}), "Content-Type": "application/json", **h}); r = x.getresponse(); t = r.read().decode("utf-8", "replace"); s.csp = r.getheader("Content-Security-Policy", ""); x.close()
        if r.getheader("Set-Cookie"): s.cab = r.getheader("Set-Cookie"); s.ck = s.cab.split(";")[0]
        return r.status, t if cru else (json.loads(t) if t[:1] in "{[" else t)
try:
    c, t = instalar(); ok(c == 1 and "instale o OS antes" in t, "sem o OS na máquina, para sem mudar nada", t)
    subprocess.run([sys.executable, COMP + "/m3d_pki.py", "init", OSB + "/data/pki"], check=True); subprocess.run([sys.executable, COMP + "/m3d_pki.py", "server", OSB + "/data/pki", "os.m3d.pro"], check=True)
    cfg = {"M3D_HUB_PORT": 3200, "M3D_HUB_API_PORT": 3201, "M3D_ADMIN_PORT": 3203, "M3D_API_PORT": 8700, "M3D_HUB_URL": "https://os.m3d.pro", "M3D_HUB_PLAIN": 1, "M3D_HUB_TRUST_PROXY": 1, "M3D_HUB_BIND": "127.0.0.1", "M3D_ADMIN_BIND": "127.0.0.1", "M3D_API_BIND": "127.0.0.1", "M3D_SECRET": "x" * 40, "M3D_DB": OSB + "/data/m3d.db", "M3D_CERT": OSB + "/data/pki/server.crt", "M3D_KEY": OSB + "/data/pki/server.key", "M3D_ALLOW_APP_INSTALL": 1}
    open(OSB + "/etc/m3d.env", "w").write("".join(f"{k}={v}\n" for k, v in cfg.items())); E = {**os.environ, **{k: str(v) for k, v in cfg.items()}, "M3D_ADMIN_PASSWORD": "senha-admin", "M3D_ADMIN_TOTP": TOTP}
    subprocess.run([sys.executable, COMP + "/m3d_server.py", "--init-admin", "root"], env=E, check=True, stdout=subprocess.DEVNULL); procs.append(subprocess.Popen([sys.executable, COMP + "/m3d_server.py"], env=E, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)); time.sleep(2)
    def adm(m, p, b=None, s=""): x = http.client.HTTPSConnection("127.0.0.1", 3203, context=ssl._create_unverified_context()); x.request(m, p, json.dumps(b) if b else None, {"Authorization": "Bearer " + s}); return json.loads(x.getresponse().read())
    S = adm("POST", "/admin/login", {"user": "root", "password": "senha-admin", "otp": A.totp(TOTP)})["session"]
    for u in ("ana", "bia"): adm("POST", "/admin/users", {"name": u, "password": f"senha-{u}-1"}, S)
    adm("POST", "/admin/hub/users/ana/email", {"email": "ana@m3d.pro"}, S)
    ocup = socket.socket(); ocup.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); ocup.bind(("127.0.0.1", 3300)); ocup.listen(); open("/etc/nginx/conf.d/outro.conf", "w").write("server { listen 80; server_name outro.m3d.pro; location / { proxy_pass http://127.0.0.1:3301; } }\n")
    subprocess.run(["nginx"], check=False, capture_output=True)

    c, t = instalar(); ok(c == 0 and "Porta interna 3302" in t, "escolhe a primeira porta livre: pula a ocupada (3300) e a citada no nginx (3301)", t); ok("Falta o DNS" in t and "159.223.22.82" in t, "sem DNS, instala e diz qual registro criar", t)
    open(T + "/comum.env", "w").write("STRIPE_SECRET_KEY=sk_nao_ler\nANTHROPIC_API_KEY='chave-comum'\n"); shutil.copytree(SHR + "/server", T + "/sk/server"); open(T + "/sk/server/.env", "w").write("SHARK_PUBLIC_URL=http://127.0.0.1:3998\nSHARK_PASSWORD=p1\nPORT=3998\n"); os.makedirs(T + "/sk/server/data/projects"); subprocess.run(["chown", "-R", "nobody", T + "/sk"], check=True)
    procs.append(subprocess.Popen(["setpriv", "--reuid", "nobody", "--clear-groups", "node", "server.js"], cwd=T + "/sk/server", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)); time.sleep(1.5)
    CR = "/etc/cron.d/estaleiro-https"; ok("não existe" in t and os.path.exists(CR), "sem certificado, agenda novas tentativas"); open(T + "/dns", "w").close(); open(T + "/le-falha", "w").close(); pid = open(T + "/pid").read()
    c, t = instalar("--so-https"); ok(c == 0 and "Invalid response" in t and os.path.exists(CR), "se o certificado falha, mostra o motivo e mantém a tentativa", t); os.remove(T + "/le-falha"); c, t = instalar("--so-https"); ok("há menos de 1 h" in t, "não insiste antes de uma hora, para não estourar o limite", t)
    os.utime(BASE + "/etc/certificado-falhou", (0, 0)); c, t = instalar("--so-https"); ok("HTTPS ativo" in t and not os.path.exists(CR) and open(T + "/pid").read() == pid, "a tentativa automática ativa o HTTPS, sem reiniciar o app, e encerra o agendamento", t)
    c, t = instalar(); ok("SHARK conectado e respondendo" in t and "Claude API configurado" in t, "conexões: SHARK ligado com usuário próprio e chave do Claude reaproveitada", t); ok("chave-comum" not in t and not re.search(r"senha: \S", t) and "sk_nao" not in t, "nenhuma senha ou chave na saída", t); ok(subprocess.run(["stat", "-c", "%U", T + "/sk/server/data/users.json"], capture_output=True, text=True).stdout.strip() == "nobody", "o SHARK continua dono do próprio arquivo de usuários")
    u1 = open(T + "/sk/server/data/users.json").read(); c, t = instalar(); ok(open(T + "/sk/server/data/users.json").read().count("estaleiro") == u1.count("estaleiro") and "SHARK conectado e respondendo" in t, "rodar de novo não cria outro usuário"); ok(c == 0 and f"https://{D} no ar" in t and "Porta interna 3302" in t, "com DNS, mantém o HTTPS e a porta", t)
    cod = open(BASE + "/data/codigo-de-ativacao.txt").read().strip(); ok(cod not in t and oct(os.stat(BASE + "/etc/estaleiro.env").st_mode)[-3:] == "600", "o código de ativação não aparece na saída")
    ouve = subprocess.run("ss -ltnH", shell=True, capture_output=True, text=True).stdout; ok("127.0.0.1:3302" in ouve and "0.0.0.0:3302" not in ouve, "a porta só atende dentro da VPS")
    time.sleep(1.5)      # os processos antigos do nginx ainda atendem por um instante depois do reload
    x = http.client.HTTPConnection("127.0.0.1", 80); x.request("GET", "/qualquer?a=1", headers={"Host": D}); r = x.getresponse(); ok(r.status == 301 and r.getheader("Location") == f"https://{D}/qualquer?a=1", "http redireciona para https com o caminho", (r.status, r.getheader("Location"), r.read()[:200])); ok(subprocess.run([B + "/curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-H", "Host: outro.m3d.pro", "http://127.0.0.1/"], capture_output=True, text=True).stdout == "502", "os outros sites do nginx continuam iguais")

    ana, bia = Nav(), Nav(); st, h = ana.go("GET", "/", cru=True); ok(st == 200 and "Entrar no Estaleiro" in h, "sem sessão, qualquer visita cai na tela de entrada"); ok(ana.go("GET", "/api/eu")[0] == 401 and ana.go("GET", "/api/eu", **{"X-M3D-User": "ana", "X-M3D-Token": "x.y"})[0] == 401, "API fechada, inclusive com cabeçalhos forjados")
    ok(ana.go("POST", "/entrar", {"usuario": "ana", "senha": "errada"})[0] == 401, "senha errada é recusada"); ok(ana.go("POST", "/entrar", {"usuario": "ana", "senha": "senha-ana-1"}, "https://mal.m3d.pro")[0] == 403, "pedido vindo de outro site é recusado"); st, r = ana.go("POST", "/entrar", {"usuario": "ana@m3d.pro", "senha": "senha-ana-1"}); ok(st == 200 and all(k in ana.cab for k in ("__Host-", "HttpOnly", "Secure")), "entra com o e-mail e a senha do OS", r)
    st, eu = ana.go("GET", "/api/eu"); ok(eu["usuario"] == "ana" and eu["papel"] == "visitante" and eu["dominio"] == D, "identidade vem do OS", eu); st, h = ana.go("GET", "/", cru=True); ok("O que vamos construir" in h, "a mesma página agora é o app"); ok(ana.go("POST", "/api/ativar", {"codigo": cod})[0] == 200 and not os.path.exists(BASE + "/data/codigo-de-ativacao.txt"), "ativação funciona e apaga o arquivo do código")
    st, r = ana.go("POST", "/api/os/entrar", {"usuario": "root", "senha": "senha-admin", "codigo": A.totp(TOTP, time.time() + 0)}); ok(st == 200 and r["ativado"], "console do OS pelo certificado da CA própria, sem ajuste manual", r); ok(ana.go("POST", "/api/ajustes", {"custo_plano": 5})[0] == 400, "cobrança em TM3D bloqueada fora do hub")

    # administrador próprio
    lk = lambda: re.search(r"https://marketplace\.m3d\.pro/#primeiro=([\w-]+)", subprocess.run(["/usr/local/bin/estaleiro-acesso"], env=env, capture_output=True, text=True).stdout)[1]
    k1, k2 = lk(), lk(); z = Nav(); ok(z.go("POST", "/primeiro", {"t": k1, "senha": "uma senha bem longa"})[0] == 401 and z.go("POST", "/primeiro", {"t": "", "senha": "uma senha bem longa"})[0] == 401, "link antigo ou vazio não entra"); ok(z.go("POST", "/primeiro", {"t": k2, "senha": "curta"})[0] == 400, "senha curta é recusada sem gastar o link")
    st, r = z.go("POST", "/primeiro", {"t": k2, "senha": "uma senha bem longa"}); ok(st == 200 and z.go("GET", "/api/eu")[1]["papel"] == "gestor", "link entra sem senha, cria a senha e abre como gestor", r); ok(Nav().go("POST", "/primeiro", {"t": k2, "senha": "outra senha longa"})[0] == 401, "o link vale uma vez só")
    y = Nav(); ok(y.go("POST", "/entrar", {"usuario": "admin", "senha": "senha errada 123"})[0] == 401 and y.go("POST", "/entrar", {"usuario": "admin", "senha": "uma senha bem longa"})[0] == 200, "depois, entra com admin e a senha criada")
    time.sleep(61)      # limite de 10 tentativas por minuto
    ok(z.go("POST", "/senha", {"atual": "x", "senha": "terceira senha longa"})[0] == 403 and z.go("POST", "/senha", {"atual": "uma senha bem longa", "senha": "terceira senha longa"})[0] == 200 and z.go("GET", "/api/eu")[0] == 200 and y.go("GET", "/api/eu")[0] == 401, "trocar a senha mantém esta sessão e encerra as outras")
    ok("terceira" not in subprocess.run(["grep", "-ac", "terceira", BASE + "/data/estaleiro.db"], capture_output=True, text=True).stdout and subprocess.run(["grep", "-aq", "terceira senha", BASE + "/data/estaleiro.db"]).returncode == 1, "a senha não fica gravada em texto"); adm("POST", "/admin/users", {"name": "admin", "password": "senha-do-os-1"}, S); time.sleep(61); ok(Nav().go("POST", "/entrar", {"usuario": "admin", "senha": "senha-do-os-1"})[0] == 401, "um usuário admin do OS não vira o administrador daqui")

    if os.environ.get("NAVEGADOR"): time.sleep(61); print(subprocess.run([sys.executable, os.environ["NAVEGADOR"], lk()], capture_output=True, text=True, env=env))

    # portfólio
    L = ana.go("GET", "/api/portfolio")[1]; ok(len(L) == 48 and sum(x["situacao"] == "no_ar" for x in L) == 32 and sum(x["situacao"] == "pacote" for x in L) == 3, "48 apps no portfólio"); ok(not any(x["privado"] and x["codigo"] for x in L), "repositórios privados sem endereço exposto"); ids = [x["id"] for x in L]
    st, r = ana.go("POST", "/api/portfolio/acao/hub", {"ids": ids}); ok(st == 200 and len(r["registrados"]) == 31 and any("próprio OS" in p["motivo"] for p in r["pulados"]), "31 apps com endereço registrados no hub do OS", r); hb = {a["id"]: a for a in adm("GET", "/admin/hub", s=S)["apps"]}; ok(hb["appet"]["upstream"] == "https://appet.m3d.pro" and hb["appet"]["status"] == "draft" and hb["appet"]["visibility"] == "restricted", "entram como rascunho restrito"); ok(len(ana.go("POST", "/api/portfolio/acao/hub", {"ids": ids})[1]["registrados"]) == 0, "repetir não duplica")
    shutil.copytree(SHR + "/server", T + "/shark"); procs.append(subprocess.Popen(["node", "server.js"], cwd=T + "/shark", env={**os.environ, "PORT": "3999", "SHARK_PASSWORD": "p1", "ANTHROPIC_API_KEY": "x"}, stdout=subprocess.DEVNULL)); time.sleep(1.5)
    def sk(m, b=None): x = http.client.HTTPConnection("127.0.0.1", 3999); x.request(m, "/api/board", json.dumps(b) if b else None, {"Authorization": "Basic " + base64.b64encode(b"shark:p1").decode()}); return json.loads(x.getresponse().read())
    sk("PUT", {"v": 2, "projects": [{"id": "a", "name": "APPET", "sum": "meu texto"}], "companies": [{"id": "c1", "name": "M3D"}], "groups": [{"id": "g", "items": []}], "settings": {"cash": 1}, "updated": 5}); ana.go("POST", "/api/ajustes", {"shark_url": "http://127.0.0.1:3999", "shark_usuario": "shark", "shark_senha": "p1"})
    st, r = ana.go("POST", "/api/portfolio/acao/shark", {"ids": ids}); q = sk("GET"); ok(r["novos"] == 47 and r["ja_estavam"] == 1 and len(q["projects"]) == 48 and q["projects"][0]["sum"] == "meu texto" and q["groups"] and q["projects"][1]["companyId"] == "c1" and q["updated"] > 5, "47 projetos novos no SHARK, sem mexer no que já existia", r); ok(ana.go("POST", "/api/portfolio/acao/shark", {"ids": ids})[1]["novos"] == 0, "repetir não duplica no SHARK")
    if os.environ.get("QUADRO"): shutil.copy(T + "/shark/data/board.json", os.environ["QUADRO"])
    bia.go("POST", "/entrar", {"usuario": "bia", "senha": "senha-bia-1"}); v = bia.go("GET", "/api/vitrine")[1]; ok(len(v["portfolio"]) == 48 and "falta" not in v["portfolio"][0], "visitante vê os 48 no Marketplace, sem as notas internas"); ok(bia.go("POST", "/api/portfolio", {"nome": "x"})[0] == 403, "só gestor muda o portfólio"); st, r = ana.go("POST", "/api/portfolio", {"nome": "Novo", "url": "javascript:alert(1)"}); ok(st == 400, "endereço que não é https é recusado")

    # visitantes: links sem login, hotsite e PDFs
    import claude_falso as CF; CF.subir(3997); ana.go("POST", "/api/ajustes", {"claude_url": "http://127.0.0.1:3997", "claude_chave": "k", "ia_plano": "claude"}); vis = Nav(); g = lambda p: vis.go("GET", p, cru=True)
    st, r = ana.go("POST", "/api/material/preparar", {"ids": ["tocata"], "plano": True}); ok(st == 200, "preparo do material começa", r)
    for _ in range(300):
        t = ana.go("GET", "/api/tarefas/" + r["tarefa"])[1]
        if t["estado"] != "rodando": break
        time.sleep(.3)
    ok(t["estado"] == "ok", "hotsite, manuais e plano escritos", t); F1 = str(CF.PEDIDOS); st, a = ana.go("POST", "/api/links", {"nome": "Todos"}); st, b = ana.go("POST", "/api/links", {"nome": "Investidor", "ids": ["tocata", "jah"], "investidor": True, "dias": 7}); A_, B_ = "/v/" + a["token"], "/v/" + b["token"]
    st, h = g(A_); ok(st == 200 and h.count("<span><h3>") == 48 and h.count("<dialog") == 48 and h.count("Roadmap") == 48 and h.count("<script") == 1 and "sha256-" in vis.csp and "unsafe-inline'; img" in vis.csp, "o link abre a lista dos 48 projetos, sem login"); st, h = g(A_ + "/tocata"); ok(st == 200 and "https://tocata.m3d.pro" in h and "Prática guiada" not in h and "em preparação" in h, "antes da aprovação, o hotsite mostra só o cadastro"); ok(g(A_ + "/tocata/usuario.pdf")[0] == 404, "PDF em rascunho não é público"); ok(ana.go("GET", "/api/material/tocata/usuario.pdf", cru=True)[1][:5] == "%PDF-", "o gestor vê o rascunho em PDF")
    ok("Transformar o PDF da partitura" in h and "professor que ouve." not in h, "o quadro de resumo aparece, e o rascunho da IA não"); ana.go("POST", "/api/material/aprovar", {"ids": ["tocata"]}); st, h = g(A_ + "/tocata"); ok("Tocar com um professor que ouve." in g(A_)[1] and "Prática guiada" in h and "&lt;b&gt;Escuta" in h and "usuario.pdf" in h and "tecnico.pdf" in h and "investidor.pdf" not in h, "aprovado, o hotsite ganha textos e manuais, sem o plano"); ok(g(A_ + "/tocata/investidor.pdf")[0] == 404, "link comum não entrega o plano, nem pelo endereço direto"); ok(all(g(B_ + f"/tocata/{t}.pdf")[1][:5] == "%PDF-" for t in ("usuario", "tecnico", "investidor")), "link de investidor entrega os três PDFs")
    ok(g(B_)[1].count("<span><h3>") == 2 and g(B_ + "/appet")[0] == 404, "link com projetos escolhidos mostra só eles"); ok(vis.go("GET", "/api/portfolio")[0] == 401 and vis.go("GET", "/api/links")[0] in (401, 404) and bia.go("POST", "/api/links", {"nome": "x"})[0] == 403, "o link não abre mais nada do sistema"); x = next(x for x in ana.go("GET", "/api/portfolio")[1] if x["id"] == "jah"); ana.go("POST", "/api/portfolio", {**x, "publico": False}); ok(g(B_ + "/jah")[0] == 404 and g(A_)[1].count("<span><h3>") == 47, "tirar um projeto do público vale na hora, em todos os links"); ok(bia.go("GET", "/api/quadro/jah")[0] == 404 and "Roadmap" in bia.go("GET", "/api/quadro/tocata")[1]["html"] and vis.go("GET", "/api/quadro/tocata")[0] == 401, "o quadro dentro do Estaleiro respeita o que é público")
    ok(g("/v/" + "a" * 22)[0] == 404 and g("/v/" + a["token"] + "/../../api/ajustes")[0] in (401, 404), "link inventado não abre"); ana.go("DELETE", "/api/links/" + a["token"]); ok(g(A_)[0] == 404, "link desativado para de abrir"); ok(any(l["visitas"] >= 1 for l in ana.go("GET", "/api/portfolio/situacao")[1]["links"]), "visitas contadas")
    x = next(x for x in ana.go("GET", "/api/portfolio")[1] if x["id"] == "tocata"); ana.go("POST", f"/api/projetos/{x['projeto']}/plano/aprovar", {}); ok(g(B_ + "/tocata/investidor.pdf")[0] == 404, "aprovar o plano dentro do projeto não o publica"); ana.go("POST", "/api/material/aprovar", {"ids": ["tocata"]}); ok(g(B_ + "/tocata/investidor.pdf")[0] == 200, "aprovar o material publica o plano")
    st, r = ana.go("POST", "/api/importar?arquivo=proto.html&id=proto&name=Proto&kinds=desktop", "<!doctype html><html lang=pt-BR><head><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Proto</title></head><body><h1>Proto vivo</h1></body></html>".encode()); vp = r.get("versao"); ana.go("POST", "/api/portfolio", {"nome": "Proto", "area": "Aprendizagem", "descricao": "Teste", "pacote": "proto"}); pid = next(x["id"] for x in ana.go("GET", "/api/portfolio")[1] if x["nome"] == "Proto"); c_ = "/v/" + ana.go("POST", "/api/links", {"ids": [pid]})[1]["token"]
    ok(g(c_ + f"/{pid}/prototipo")[0] == 404, "pacote não aprovado não vira protótipo público"); ana.go("POST", f"/api/versoes/{vp}/aprovar", {}); st, h = g(c_ + f"/{pid}/prototipo"); csp = vis.csp; ok(st == 200 and "Proto vivo" in h and "/prototipo" in g(c_)[1], "pacote aprovado abre como protótipo", (st, h[:200])); ok("sandbox" in csp and "allow-same-origin" not in csp, "protótipo roda isolado", csp)
    n = Nav(); st, h = n.go("GET", "/", cru=True); ok('href="/visitante"' in h, "login oferece entrada de visitante"); st, h = g("/visitante"); ok(st == 200 and "/visitante/tocata" in h and "/visitante/jah" not in h, "visitante entra sem senha e vê só os públicos"); ok(g("/visitante/tocata/usuario.pdf")[0] == 200 and g("/visitante/tocata/investidor.pdf")[0] == 404 and "investidor.pdf" not in g("/visitante/tocata")[1], "visitante baixa os manuais, nunca o plano")
    ok(bia.go("POST", "/api/ajustes", {"visita_livre": False})[0] == 403, "só gestor desliga a entrada de visitante"); ana.go("POST", "/api/ajustes", {"visita_livre": False}); ok(g("/visitante")[0] == 404 and g("/visitante/tocata")[0] == 404 and "/visitante" not in n.go("GET", "/", cru=True)[1] and g(B_)[0] == 200, "desligada, some do login e para de abrir; os links continuam"); ana.go("POST", "/api/ajustes", {"visita_livre": True})
    if os.environ.get("NAVEGADOR2"): print(subprocess.run([sys.executable, os.environ["NAVEGADOR2"], b["token"], ana.ck], capture_output=True, text=True, env=env))

    os.environ.pop("M3D_APP_DATA", None); sys.path.insert(0, AQUI + "/../app"); import pdf as PDF; X = lambda md: ["".join((" " if n and abs(d - f_) > .5 else "") + t for n, (d, f_, t) in enumerate((d, (l[n - 1][0] + PDF.larg(l[n - 1][1], 10, l[n - 1][2]) if n else 0), t) for n, (d, t, _) in enumerate(l))) for l in PDF._linhas(PDF._inline(md), 10, 400)]
    ok(X("Prontidão 53/100 e **negrito**: fim") == ["Prontidão 53/100 e negrito: fim"], "PDF mantém os espaços entre as palavras", X("Prontidão 53/100 e **negrito**: fim"))

    # atualização, volta e encerramento
    ok(ana.go("POST", "/sair", {})[0] == 200 and ana.go("GET", "/api/eu")[0] == 401, "sair encerra a sessão"); R2 = T + "/repo"; shutil.copytree(RAIZ, R2); open(R2 + "/app/server.py", "a").write("\nraise SystemExit(1)\n"); s = open(R2 + "/app/server.py").read().replace('if __name__ == "__main__":', 'if __name__ == "__main__":\n    raise SystemExit(1)'); open(R2 + "/app/server.py", "w").write(s); s = open(R2 + "/deploy/vps-instalar.sh").read(); open(R2 + "/deploy/vps-instalar.sh", "w").write(s.replace("seq 1 20", "seq 1 4"))
    r = subprocess.run(["bash", R2 + "/deploy/vps-instalar.sh"], env=env, capture_output=True, text=True); ok(r.returncode == 1 and "Voltei para a versão anterior" in r.stdout and bia.go("GET", "/health")[0] == 200, "versão com defeito volta sozinha para a anterior", r.stdout + r.stderr); ok(len([f for f in os.listdir(BASE + "/backups") if f.endswith(".gz")]) >= 1, "backup feito antes de atualizar")
    open("/etc/nginx/conf.d/conflito.conf", "w").write(f"server {{ listen 80; server_name {D}; }}\n"); c, t = instalar(); ok(c == 1 and "já responde por" in t, "se outro site já usa o domínio, avisa e não altera o nginx", t)
    ok("48" == str(len(json.loads(open(RAIZ + "/app/portfolio.json").read()))), "lista inicial íntegra"); print(f"\n{n_ok} verificações passaram")
finally:
    for p in procs: p.terminate()
    if os.path.exists(T + "/pid"): subprocess.run(["kill", open(T + "/pid").read().strip()], capture_output=True)
    subprocess.run(["nginx", "-s", "stop"], capture_output=True)
    for f in ("/etc/nginx/conf.d/outro.conf", "/etc/nginx/conf.d/conflito.conf", f"/etc/nginx/sites-available/{D}.conf", f"/etc/nginx/sites-enabled/{D}.conf", "/etc/systemd/system/estaleiro.service", "/etc/cron.d/estaleiro", "/etc/cron.d/estaleiro-https", "/usr/local/bin/estaleiro-backup", "/usr/local/bin/estaleiro-acesso"):
        if os.path.lexists(f): os.remove(f)
    shutil.rmtree(T, ignore_errors=True)
