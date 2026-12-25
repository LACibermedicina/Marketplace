"""Entrada com a conta do OS quando o Estaleiro tem domínio próprio (fora do gateway do hub).

A senha é conferida pelo hub com SRP-6a (o hub nunca a recebe) e não é guardada. A sessão do hub fica só na memória
e é conferida a cada minuto: trocar a senha ou excluir o usuário no OS encerra o acesso aqui também.
As funções SRP são cópia de m3d-os/componentes/m3d_auth.py (os.m3d 0.8.2)."""
import hashlib, hmac, http.client, json, os, secrets, threading, time
from urllib.parse import urlsplit
from nucleo import Erro, HUB_URL, exigir

N = int("FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3BE39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16); G = 2; L = 256   # grupo MODP 2048 bits (RFC 3526 #14)
def H(*a): return hashlib.sha256(b"".join(a)).digest()
def i2b(x): return x.to_bytes(L, "big")
def b2i(b): return int.from_bytes(b, "big")
K_ = b2i(H(i2b(N), i2b(G)))
def _x(user, pw, salt): return b2i(H(salt, H(f"{user}:{pw}".encode())))
def verifier(user, pw, salt): return pow(G, _x(user, pw, salt), N)
def _proof(user, salt, A, B, K):
    return H(bytes(a ^ b for a, b in zip(H(i2b(N)), H(i2b(G)))), H(user.encode()), salt, i2b(A), i2b(B), K)
class Client:
    def __init__(s, user, pw):
        s.user, s.pw = user, pw
        s.a = secrets.randbelow(N - 2) + 1; s.A = pow(G, s.a, N)
    def process(s, salt, B):
        if B % N == 0: raise ValueError("B inválido")
        u = b2i(H(i2b(s.A), i2b(B))); x = _x(s.user, s.pw, salt)
        s.K = H(i2b(pow((B - K_ * pow(G, x, N)) % N, s.a + u * x, N)))
        s.M1 = _proof(s.user, salt, s.A, B, s.K); return s.M1
    def verify(s, M2): return hmac.compare_digest(M2, H(i2b(s.A), s.M1, s.K))

HUB = urlsplit(os.environ.get("ESTALEIRO_HUB", "")); PUB = urlsplit(HUB_URL); DURA = 12 * 3600; SES, TENT, TR = {}, {}, threading.Lock()
def _hub(m, p, corpo=None, cookie="", ip=""):
    x = http.client.HTTPConnection(HUB.hostname, HUB.port, timeout=15); h = {"Host": PUB.netloc, "Origin": f"{PUB.scheme}://{PUB.netloc}", "Content-Type": "application/json", "Cookie": cookie}
    if ip: h["X-Forwarded-For"] = ip
    try: x.request(m, p, json.dumps(corpo) if corpo is not None else None, h); r = x.getresponse(); b = r.read(4 << 20)
    except (OSError, http.client.HTTPException): raise Erro("o OS não respondeu; tente de novo em instantes", 502)
    finally: x.close()
    try: j = json.loads(b)
    except ValueError: j = {}
    if r.status != 200: raise Erro(str(j.get("error") or f"o OS respondeu {r.status}"), r.status)
    return j, r
def entrar(usuario, senha, ip):
    exigir(usuario and senha and len(usuario) <= 64 and len(senha) <= 500, "informe usuário e senha")
    with TR:
        ag = time.time(); L = TENT[ip] = [t for t in TENT.get(ip, []) if t > ag - 60] + [ag]
        if len(TENT) > 5000: TENT.clear()
        exigir(len(L) <= 10, "muitas tentativas; aguarde um minuto", 429)
    # o hub aceita e-mail e devolve o nome da conta: o segredo A não depende do nome, só a prova
    c = Client(usuario, senha); j, _ = _hub("POST", "/api/login/start", {"user": usuario, "A": format(c.A, "x")}, ip=ip); c.user = str(j.get("user") or usuario)
    f, r = _hub("POST", "/api/login/finish", {"sid": j["sid"], "M1": c.process(bytes.fromhex(j["salt"]), int(j["B"], 16)).hex()}, ip=ip)
    exigir(c.verify(bytes.fromhex(f["M2"])), "o servidor do OS não provou a identidade", 502)
    ck = (r.msg.get_all("Set-Cookie") or [""])[0].split(";")[0]; exigir(ck, "o OS não abriu a sessão", 502); u = _hub("GET", "/api/me", cookie=ck)[0]["user"]; t = secrets.token_urlsafe(32)
    with TR:
        for k in [k for k, v in SES.items() if v["exp"] < ag]: del SES[k]
        SES[_h(t)] = {"u": u, "ck": ck, "exp": ag + DURA, "visto": ag}
    return t, u
def _h(t): return hashlib.sha256(t.encode()).hexdigest()
def quem(t):
    with TR: s = SES.get(_h(t)) if t else None
    if not s or s["exp"] < time.time(): raise Erro("entre para continuar", 401)
    if s["visto"] < time.time() - 60:
        try: _hub("GET", "/api/me", cookie=s["ck"]); s["visto"] = time.time()
        except Erro as e:
            if e.codigo == 401: sair(t); raise Erro("sua sessão terminou; entre de novo", 401)
            raise
    return s["u"]
def eu(t):
    with TR: s = SES.get(_h(t))
    exigir(s, "entre para continuar", 401); return {"user": s["u"], "balance": _hub("GET", "/api/me", cookie=s["ck"])[0]["balance"], "spend_limit": 0, "spent_30d": 0}
def sair(t):
    with TR: s = SES.pop(_h(t), None) if t else None
    if s:
        try: _hub("POST", "/api/logout", {}, s["ck"])
        except Erro: pass
