#!/usr/bin/env bash
# Instala ou atualiza o Estaleiro numa VPS Ubuntu/Debian que já tem o OS.m3d.pro, em domínio próprio.
# Uso (root):  bash deploy/vps-instalar.sh [--dominio marketplace.m3d.pro] [--porta N] [--email voce@exemplo.com] [--sem-conexoes]
#   1. escolhe uma porta livre acima de 1000 (só na 1ª vez; fica em etc/estaleiro.env) e escuta só em 127.0.0.1;
#   2. faz backup, troca o código, reinicia e confere; se não subir, volta à versão anterior;
#   3. nginx: tudo o que chega em http(s)://DOMINIO vai para essa porta, com HTTPS do Let's Encrypt.
#   4. conexões: usa a chave do Claude já guardada na VPS para os apps m3d.pro e cria no SHARK o usuário "estaleiro" (editor).
#      Só preenche o que está vazio nos Ajustes. --sem-conexoes desliga.
#   5. se o certificado ainda não saiu, tenta de novo sozinho a cada 5 minutos (cron), sem passar do limite do Let's Encrypt.
# Pode rodar de novo quantas vezes quiser. Não mexe nos outros apps nem mostra senhas ou códigos na tela.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || exec sudo -E bash "$0" "$@"
REPO="$(cd "$(dirname "$0")/.." && pwd)"; BASE="${ESTALEIRO_BASE:-/opt/estaleiro}"; OSB="${M3D_BASE:-/opt/os.m3d}"; US=estaleiro; SV=estaleiro; LE="${LE_DIR:-/etc/letsencrypt/live}"
DOMINIO=marketplace.m3d.pro; PEDIDA=""; EMAIL=""; LIGAR=1; SOHTTPS=0; SHARKD="${SHARK_DIR:-/opt/shark}"; COMUM="${COMUM_ENV:-/etc/m3d/comum.env}"; APPET="${APPET_ENV:-/opt/appet/server/.env}"
while [ $# -gt 0 ]; do case "$1" in --dominio) DOMINIO="${2:-}"; shift 2 ;; --porta) PEDIDA="${2:-}"; shift 2 ;; --email) EMAIL="${2:-}"; shift 2 ;; --sem-conexoes) LIGAR=0; shift ;; --so-https) SOHTTPS=1; shift ;; -h|--help) sed -n '2,11p' "$0"; exit 0 ;; *) echo "Opção desconhecida: $1" >&2; exit 2 ;; esac; done
[[ "$DOMINIO" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || { echo "--dominio inválido" >&2; exit 2; }
[[ -z "$PEDIDA" || "$PEDIDA" =~ ^[0-9]{4,5}$ ]] && { [ -z "$PEDIDA" ] || { [ "$PEDIDA" -gt 1000 ] && [ "$PEDIDA" -lt 65536 ]; }; } || { echo "--porta deve ser de 1001 a 65535" >&2; exit 2; }
[[ "$EMAIL" =~ ^[A-Za-z0-9@._+-]*$ ]] || { echo "--email inválido" >&2; exit 2; }
ok(){ printf '\033[32m✔\033[0m %s\n' "$*"; }; av(){ printf '\033[33m!\033[0m %s\n' "$*"; }; erro(){ printf '\033[31m✘\033[0m %s\n' "$*" >&2; }; titulo(){ printf '\n\033[1m== %s ==\033[0m\n' "$*"; }
export DEBIAN_FRONTEND=noninteractive
ENVOS="$OSB/etc/m3d.env"; [ -r "$ENVOS" ] || { erro "Não achei $ENVOS. O Estaleiro usa as contas do OS.m3d.pro; instale o OS antes."; exit 1; }
leros(){ { grep -E "^$1=" "$ENVOS" || true; } | tail -1 | cut -d= -f2-; }
HUB_PORTA="$(leros M3D_HUB_PORT)"; HUB_URL="$(leros M3D_HUB_URL)"; ADM_PORTA="$(leros M3D_ADMIN_PORT)"
[[ "$HUB_PORTA" =~ ^[0-9]+$ && "$ADM_PORTA" =~ ^[0-9]+$ && "$HUB_URL" == http* ]] || { erro "$ENVOS sem as portas ou o endereço do hub"; exit 1; }

exec 9>/run/estaleiro-instalar.lock; if [ "$SOHTTPS" -eq 1 ]; then flock -n 9 || exit 0; else flock 9; fi
ENVF="$BASE/etc/estaleiro.env"; CRON=/etc/cron.d/estaleiro-https
if [ "$SOHTTPS" -eq 1 ]; then
  # chamado pelo cron: só o certificado, sem tocar no app
  [ ! -f "$LE/$DOMINIO/fullchain.pem" ] || [ ! -f "$CRON" ] || rm -f "$CRON"
  PORTA="$({ grep -E "^PORT=" "$ENVF" || true; } | tail -1 | cut -d= -f2-)"; [ -n "$PORTA" ] || { erro "Estaleiro não instalado"; exit 1; }; LIGAR=0
else
titulo "Pré-requisitos"
FALTA=(); for p in curl:curl ss:iproute2 nginx:nginx certbot:certbot python3:python3; do command -v "${p%%:*}" >/dev/null || FALTA+=("${p##*:}"); done
if [ ${#FALTA[@]} -gt 0 ]; then
  if [[ " ${FALTA[*]} " == *" nginx "* ]] && ss -ltnH '( sport = :80 or sport = :443 )' 2>/dev/null | grep -q .; then erro "As portas 80/443 estão com outro programa que não é o nginx. Nada foi alterado."; exit 1; fi
  apt-get update -qq >/dev/null; apt-get install -y -qq "${FALTA[@]}" >/dev/null; fi
python3 -c 'import sys; sys.exit(sys.version_info < (3,9))' || { erro "Python 3.9 ou superior é necessário"; exit 1; }
id "$US" >/dev/null 2>&1 || useradd --system --home-dir "$BASE/data" --shell /usr/sbin/nologin "$US"
install -d -m 755 "$BASE"; install -d -m 700 "$BASE/etc" "$BASE/backups"; install -d -m 700 -o "$US" -g "$US" "$BASE/data"; ok "Python, nginx e certbot"

titulo "Porta"
ENVF="$BASE/etc/estaleiro.env"; ler(){ { grep -E "^$1=" "$ENVF" 2>/dev/null || true; } | tail -1 | cut -d= -f2-; }
ocupada(){ ss -ltnH | awk '{print $4}' | grep -qE "[:.]$1\$" || grep -rqsE "127\.0\.0\.1:$1\b" /etc/nginx/ || grep -qsE "^[A-Z0-9_]*PORT=$1\$" /opt/*/.env /opt/*/server/.env /opt/*/etc/*.env; }
PORTA="$(ler PORT)"
if [ -z "$PORTA" ]; then
  if [ -n "$PEDIDA" ]; then ocupada "$PEDIDA" && { erro "A porta $PEDIDA já está em uso ou reservada por outro app."; exit 1; }; PORTA="$PEDIDA"
  else PORTA=3300; while ocupada "$PORTA"; do PORTA=$((PORTA+1)); done; fi
elif [ -n "$PEDIDA" ] && [ "$PEDIDA" != "$PORTA" ]; then ocupada "$PEDIDA" && { erro "A porta $PEDIDA já está em uso ou reservada por outro app."; exit 1; }; PORTA="$PEDIDA"; fi
CA=""; if [ -f "$OSB/data/pki/ca.crt" ]; then install -m 644 "$OSB/data/pki/ca.crt" "$BASE/ca-os.crt"; CA="$BASE/ca-os.crt"; fi      # só o certificado público
( umask 077; cat > "$ENVF" <<CFG
PORT=$PORTA
M3D_APP_DATA=$BASE/data
M3D_APP_URL_HUB=$HUB_URL
ESTALEIRO_DOMINIO=$DOMINIO
ESTALEIRO_HUB=http://127.0.0.1:$HUB_PORTA
ESTALEIRO_OS_URL=https://127.0.0.1:$ADM_PORTA
ESTALEIRO_OS_CA=$CA
ESTALEIRO_ARQ_CODIGO=$BASE/data/codigo-de-ativacao.txt
CFG
)
ok "Porta interna $PORTA (só em 127.0.0.1)"

titulo "Código e serviço"
cat > /usr/local/bin/estaleiro-backup <<BK
#!/usr/bin/env bash
# Backup do Estaleiro: banco e pacotes. Contém chaves: guarda 14 cópias que só o root lê.
set -euo pipefail; umask 077; D="$BASE/backups"; T="\$(mktemp -d)"; trap 'rm -rf "\$T"' EXIT
[ -f "$BASE/data/estaleiro.db" ] || exit 0
python3 - "$BASE/data/estaleiro.db" "\$T/estaleiro.db" <<'PY'
import sqlite3, sys
a, b = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True), sqlite3.connect(sys.argv[2]); a.backup(b); b.close()
PY
tar -czf "\$D/estaleiro-\$(date +%Y%m%d-%H%M%S).tar.gz" -C "\$T" estaleiro.db -C "$BASE/data" pacotes -C "$BASE" etc
ls -1t "\$D"/estaleiro-*.tar.gz | tail -n +15 | xargs -r rm -f
BK
chmod 755 /usr/local/bin/estaleiro-backup; /usr/local/bin/estaleiro-backup
cat > /usr/local/bin/estaleiro-acesso <<AC
#!/usr/bin/env bash
# Cria um link de uso único para entrar como administrador do Estaleiro e definir a senha. Também serve para quem a esqueceu.
[ "\$(id -u)" -eq 0 ] || { echo "Rode como root" >&2; exit 1; }
set -a; . "$ENVF"; set +a; cd "$BASE/data" && exec setpriv --reuid $US --regid $US --clear-groups env HOME="$BASE/data" PYTHONDONTWRITEBYTECODE=1 python3 "$BASE/app/acesso.py"
AC
chmod 755 /usr/local/bin/estaleiro-acesso
rm -rf "$BASE/app.novo"; cp -r "$REPO/app" "$BASE/app.novo"; cp "$REPO/m3dapp.json" "$BASE/app.novo/"; find "$BASE/app.novo" -name __pycache__ -type d -prune -exec rm -rf {} +; chown -R root:root "$BASE/app.novo"; chmod -R u=rwX,go=rX "$BASE/app.novo"
rm -rf "$BASE/app.anterior"; if [ -d "$BASE/app" ]; then mv "$BASE/app" "$BASE/app.anterior"; fi; mv "$BASE/app.novo" "$BASE/app"
cat > "/etc/systemd/system/$SV.service" <<UNIT
[Unit]
Description=Estaleiro ($DOMINIO)
After=network-online.target m3d-os.service
Wants=network-online.target

[Service]
User=$US
WorkingDirectory=$BASE/data
EnvironmentFile=$ENVF
Environment=HOME=$BASE/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ExecStart=/usr/bin/env python3 $BASE/app/server.py
Restart=always
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
InaccessiblePaths=-/etc/m3d -$OSB/data -$OSB/etc -$BASE/backups
ReadWritePaths=$BASE/data

[Install]
WantedBy=multi-user.target
UNIT
saudavel(){ for _ in $(seq 1 20); do curl -fsS --max-time 3 "http://127.0.0.1:$PORTA/health" >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
systemctl daemon-reload; systemctl enable "$SV" >/dev/null 2>&1; systemctl restart "$SV"
VERSAO="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$BASE/app/m3dapp.json")"
if saudavel; then ok "Estaleiro $VERSAO no ar em 127.0.0.1:$PORTA"; else
  erro "A versão $VERSAO não respondeu (journalctl -u $SV -n 50)"
  if [ -d "$BASE/app.anterior" ]; then rm -rf "$BASE/app"; mv "$BASE/app.anterior" "$BASE/app"; systemctl restart "$SV"; saudavel && av "Voltei para a versão anterior"; fi; exit 1; fi
printf '25 4 * * * root /usr/local/bin/estaleiro-backup >> /var/log/estaleiro-backup.log 2>&1\n' > /etc/cron.d/estaleiro; chmod 644 /etc/cron.d/estaleiro

fi

titulo "nginx e HTTPS"
if [ -d /etc/nginx/sites-available ]; then CONF="/etc/nginx/sites-available/$DOMINIO.conf"; LINK="/etc/nginx/sites-enabled/$DOMINIO.conf"; else CONF="/etc/nginx/conf.d/$DOMINIO.conf"; LINK=""; fi
OUTRO="$(grep -rlsE "server_name[^;]*[[:space:]]$DOMINIO([[:space:];])" /etc/nginx/sites-enabled /etc/nginx/conf.d 2>/dev/null | grep -vxF -e "$CONF" -e "${LINK:-$CONF}" | head -1 || true)"
[ -z "$OUTRO" ] || { erro "$OUTRO já responde por $DOMINIO. Remova esse bloco e rode de novo; o nginx não foi alterado."; exit 1; }
if [ -f "$CONF" ] && ! grep -q "Estaleiro" "$CONF"; then erro "$CONF existe e não foi criado por este script; o nginx não foi alterado."; exit 1; fi
V6=""; [ -f /proc/net/if_inet6 ] && V6=1; mkdir -p /var/www/html
gerar(){ local s1="listen 443 ssl; http2 on;" s6=" listen [::]:443 ssl;"; [ "$1" = novo ] || { s1="listen 443 ssl http2;"; s6=" listen [::]:443 ssl http2;"; }
  echo "# Estaleiro: gerado por deploy/vps-instalar.sh (é regravado a cada atualização)"
  echo "server { listen 80;${V6:+ listen [::]:80;} server_name $DOMINIO;"
  echo "    location /.well-known/acme-challenge/ { root /var/www/html; }"
  if [ ! -f "$LE/$DOMINIO/fullchain.pem" ]; then echo "    location / { default_type text/plain; charset utf-8; return 503 'Preparando o HTTPS deste endereco. Tente de novo em instantes.'; } }"; return; fi
  echo "    location / { return 301 https://\$host\$request_uri; } }"
  cat <<BLOCO
server { $s1${V6:+$s6} server_name $DOMINIO;
    ssl_certificate $LE/$DOMINIO/fullchain.pem; ssl_certificate_key $LE/$DOMINIO/privkey.pem;
$( [ ! -f /etc/letsencrypt/options-ssl-nginx.conf ] || echo "    include /etc/letsencrypt/options-ssl-nginx.conf;" )
    access_log /var/log/nginx/estaleiro.access.log;
    client_max_body_size 32m;
    location / {
        proxy_pass http://127.0.0.1:$PORTA;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-M3D-User "";
        proxy_set_header X-M3D-Token "";
        proxy_read_timeout 700s;
        proxy_send_timeout 300s;
    }
}
BLOCO
}
aplicar(){ local velho=""; if [ -f "$CONF" ]; then velho="$(mktemp)"; cp "$CONF" "$velho"; fi
  gerar novo > "$CONF"; [ -z "$LINK" ] || ln -sf "$CONF" "$LINK"; nginx -t >/dev/null 2>&1 || gerar antigo > "$CONF"
  if ! nginx -t 2>"$BASE/etc/nginx.erro"; then if [ -n "$velho" ]; then cp "$velho" "$CONF"; else rm -f "$CONF" ${LINK:+"$LINK"}; fi; erro "nginx recusou a configuração; desfiz a mudança:"; cat "$BASE/etc/nginx.erro" >&2; exit 1; fi
  [ -z "$velho" ] || rm -f "$velho"; systemctl reload nginx; }
aplicar
if [ ! -f "$LE/$DOMINIO/fullchain.pem" ]; then
  IP="$(curl -fsS4 --max-time 6 https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')"
  # o DNS da VPS pode guardar por minutos que o nome não existe: confere também num DNS público
  DNS="$( { getent ahostsv4 "$DOMINIO" || true; } | awk 'NR==1{print $1}')"
  [ "$DNS" = "$IP" ] || { P="$(curl -fsS --max-time 8 "https://dns.google/resolve?name=$DOMINIO&type=A" 2>/dev/null | python3 -c 'import json,sys; print(next((a["data"] for a in json.load(sys.stdin).get("Answer",[]) if a.get("type")==1),""))' 2>/dev/null || true)"; [ -z "$P" ] || DNS="$P"; }
  FALHA="$BASE/etc/certificado-falhou"
  if [ "$DNS" != "$IP" ]; then av "Falta o DNS: crie o registro A de $DOMINIO para $IP (hoje: ${DNS:-não existe}). O HTTPS será ativado sozinho depois disso."
  elif [ "$SOHTTPS" -eq 1 ] && [ -n "$(find "$FALHA" -mmin -60 2>/dev/null)" ]; then av "Última tentativa falhou há menos de 1 h; aguardando"
  else
    if [ -n "$EMAIL" ]; then M=(-m "$EMAIL"); else M=(--register-unsafely-without-email); fi
    if certbot certonly --webroot -w /var/www/html -d "$DOMINIO" --non-interactive --agree-tos --deploy-hook 'systemctl reload nginx' "${M[@]}" >"$BASE/etc/certbot.log" 2>&1 && [ -f "$LE/$DOMINIO/fullchain.pem" ]; then rm -f "$FALHA"; aplicar; ok "HTTPS ativo"
    else touch "$FALHA"; av "O certificado não saiu. Motivo informado pelo certbot:"; grep -vE '^[[:space:]]*$|^Saving debug|^- - -' "$BASE/etc/certbot.log" | tail -12 | sed 's/^/    /'; fi
  fi
  if [ ! -f "$LE/$DOMINIO/fullchain.pem" ]; then printf '*/5 * * * * root bash %s --dominio %s%s --so-https >> /var/log/estaleiro-https.log 2>&1\n' "$REPO/deploy/vps-instalar.sh" "$DOMINIO" "${EMAIL:+ --email $EMAIL}" > "$CRON"; chmod 644 "$CRON"; ok "Vou tentar de novo sozinho a cada 5 minutos"; else rm -f "$CRON"; fi
else rm -f "$CRON"; fi
ok "nginx: $DOMINIO -> 127.0.0.1:$PORTA"

if [ "$LIGAR" -eq 1 ]; then
  titulo "Conexões"
  lerde(){ { grep -E "^$1=" "$2" 2>/dev/null || true; } | tail -1 | cut -d= -f2- | tr -d '\r' | sed -E "s/^[\"'](.*)[\"']\$/\1/"; }
  autoconf(){ ( set -a; . "$ENVF"; set +a; cd "$BASE/data"; exec setpriv --reuid "$US" --regid "$US" --clear-groups env HOME="$BASE/data" PYTHONDONTWRITEBYTECODE=1 python3 "$BASE/app/autoconf.py" "$@" ); }
  campo(){ python3 -c 'import json,sys; v=json.loads(sys.argv[1]).get(sys.argv[2]); print("1" if v is True else "" if v in (None, False) else v)' "$1" "$2"; }
  ESTADO="$(echo '{}' | autoconf)"; CHAVE=""; for f in "$COMUM" "$APPET" "$SHARKD/server/.env"; do [ -n "$CHAVE" ] || CHAVE="$(lerde ANTHROPIC_API_KEY "$f")"; done
  SS=""; SU=""
  if [ -z "$(campo "$ESTADO" shark)" ] && [ -f "$SHARKD/server/usuarios.js" ]; then
    NODE="$SHARKD/runtime/node"; [ -x "$NODE" ] || NODE="$(command -v node || true)"; DONO="$(stat -c %U "$SHARKD/server")"      # como o dono da pasta: o SHARK precisa continuar lendo users.json
    if [ -n "$NODE" ]; then if S="$(cd "$SHARKD/server" && setpriv --reuid "$DONO" --regid "$(id -g "$DONO")" --clear-groups env HOME=/tmp "$NODE" usuarios.js criar estaleiro editor 2>&1)"; then SS="$(printf '%s' "$S" | sed -nE 's/.*senha: ([^[:space:]]+).*/\1/p' | head -1)"; else av "SHARK: não criei o usuário estaleiro (já existe?). Informe a senha dele em Ajustes."; fi; fi
    SU="$(lerde SHARK_PUBLIC_URL "$SHARKD/server/.env")"
  fi
  ESTADO="$(C="$CHAVE" S="$SS" U="$SU" python3 -c 'import json,os; e=os.environ; print(json.dumps({"claude_chave": e["C"], "shark_senha": e["S"], "shark_usuario": "estaleiro", "shark_url": e["U"].rstrip("/")}))' | autoconf --testar)"; unset CHAVE S SS
  for k in claude shark; do T="$(campo "$ESTADO" "${k}_teste")"; N="$([ "$k" = claude ] && echo 'Claude API' || echo SHARK)"; if [ "$T" = ok ]; then ok "$N conectado e respondendo"; elif [ -n "$T" ]; then av "$N configurado, mas o teste falhou: $T"; else av "$N sem conexão: preencha em Ajustes"; fi; done
fi

titulo "Conferência"
abre(){ for _ in 1 2 3 4; do curl -fsS --max-time 10 "https://$DOMINIO/health" >/dev/null 2>&1 && return 0; sleep 2; done; return 1; }
if abre; then ok "https://$DOMINIO no ar"; else av "Instalado, mas https://$DOMINIO ainda não abre (DNS ou HTTPS pendente)."; fi
[ ! -s "$BASE/data/codigo-de-ativacao.txt" ] || av "Primeiro acesso: rode estaleiro-acesso (como root) para receber o link que entra sem senha."
ok "Porta: $PORTA · registros: journalctl -u $SV -n 50 · backup: estaleiro-backup (diário, 04:25)"
