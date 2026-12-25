# Estrutura do pacote .m3dapp

Contrato para criar, converter e importar apps no OS.m3d.pro. Conferido com o código do OS 0.8.2. Vale para quem escreve à mão e para quem pede a uma IA: o Estaleiro usa este mesmo texto como instrução do Claude.

## 1. O pacote

Um `.zip` ou `.tar.gz` com extensão `.m3dapp`. Na raiz, só estas entradas são aceitas:

```
m3dapp.json      manifesto (obrigatório, até 64 KB)
app/             arquivos do app
ui/index.html    só em módulos do console (até 512 KB)
README*          opcional
LICENSE*         opcional
```

O OS recusa: links simbólicos, caminho absoluto ou com `..`, nomes repetidos, qualquer outra entrada na raiz, mais de 5.000 arquivos, mais de 500 MB descompactado ou upload acima do limite do servidor (200 MB por padrão).

## 2. Escolha do tipo

| Necessidade | type | Onde roda | Entra no marketplace |
|---|---|---|---|
| App de tela, sem servidor, que também funciona offline nas estações | `client` com `web` | navegador, em página isolada | sim |
| Regras no servidor, dados comuns a vários usuários, cobrança que não pode ser burlada | `service` | servidor, atrás do gateway do hub | sim, se declarar porta |
| Ferramenta para o administrador dentro do console | `module` | janela isolada no console, sem rede | não |

Na dúvida, use `client`: é o mais simples e o mais seguro.

## 3. Manifesto

| Campo | Regra |
|---|---|
| `schema` | sempre `1` |
| `id` | `a-z`, `0-9` e hífen, de 2 a 32 caracteres. Nunca muda: reenviar o mesmo id atualiza o app e mantém os dados |
| `name` | até 60 caracteres |
| `version` | até 32 caracteres: letras, números, ponto, hífen e sublinhado |
| `description` | até 200 caracteres |
| `icon` | um emoji (até 8 caracteres) |
| `type` | `client`, `service` ou `module` |
| `kinds` | lista com `desktop`, `phone` e/ou `watch`. Obrigatório em `client` |
| `web` | só em `client`: caminho `app/....html`, até 2 MB, com tudo embutido |
| `ui` | só em `module`: padrão `ui/index.html` |
| `autostart` | `true` em serviços |
| `runtime` | só em `service`: `docker`, `process` ou `pm2` |
| `hub` | sugestões para a loja (seção 6) |

### client

```json
{ "schema": 1, "id": "contador", "name": "Contador", "version": "1.0.0", "icon": "🔢",
  "description": "Conta quantas vezes algo aconteceu.",
  "type": "client", "kinds": ["desktop", "phone"], "web": "app/index.html" }
```

### service, runtime docker (recomendado para código gerado ou de terceiros)

```json
{ "schema": 1, "id": "orcamentos", "name": "Orçamentos", "version": "1.0.0", "icon": "🧾",
  "description": "Orçamentos por usuário, com cobrança em TM3D.",
  "type": "service", "runtime": "docker", "autostart": true,
  "docker": { "build": "app", "ports": ["9410:8080"], "env": { "BIND": "0.0.0.0", "PORT": "8080" }, "memory": "256m", "cpus": 0.5 } }
```

- Informe `image` ou `build`, nunca os dois. `build` aponta a pasta que contém o `Dockerfile`.
- `ports` é `HOST:CONTÊINER`, com HOST de 1024 a 65535, publicado só em `127.0.0.1`.
- `memory` até `2g`; `cpus` de 0.1 a 2. O contêiner roda sem capacidades do sistema (`--cap-drop ALL`).
- O contêiner fala com o hub pelo endereço público, que precisa de certificado reconhecido.

### service, runtime process

```json
"runtime": "process", "process": { "cmd": ["python3", "server.py"], "cwd": "app", "port": 9411, "env": {} }
```

- `cmd[0]` é um nome simples (`python3`, `node`) ou um caminho `app/...`.
- Roda com o usuário do servidor, sem isolamento, e pode ler os arquivos dele. Use só com código revisado.
- `env`: nomes em maiúsculas, valores em texto (até 500 caracteres). Nunca coloque segredos no pacote.

### module

```json
{ "schema": 1, "id": "painel", "name": "Painel", "version": "1.0.0", "type": "module", "ui": "ui/index.html" }
```

## 4. O que o app recebe do OS

### No servidor (service)

| Variável | Conteúdo |
|---|---|
| `PORT` | porta declarada no manifesto |
| `M3D_APP_ID` | id do app |
| `M3D_APP_DATA` | pasta que sobrevive a atualizações (runtime process e pm2) |
| `M3D_HUB_API` | endereço da API do hub |
| `M3D_APP_KEY` | chave do app para essa API |

A cada pedido, o gateway acrescenta `X-M3D-User`, `X-M3D-App` e `X-M3D-Token` (vale 15 minutos). **Só confie no usuário depois de validar o token na API**: outro processo da máquina pode forjar os cabeçalhos.

| Rota em `M3D_HUB_API` | Uso |
|---|---|
| `GET /app/v1/me` | `user`, `balance`, `spend_limit`, `spent_30d` |
| `POST /app/v1/charge` | `amount` inteiro, `memo`, `key` de 8 a 80 caracteres. A mesma `key` nunca cobra duas vezes |
| `GET` e `PUT /app/v1/data` | dados do usuário neste app, cifrados: `{"data": {...}}`, até 256 KB |

Cabeçalhos: `Authorization: Bearer M3D_APP_KEY`, `X-M3D-App` e `X-M3D-Token`. Erro 402 é saldo ou limite; 403 é sem licença ou carteira bloqueada.

O gateway exige `Content-Length` no envio (sem `Transfer-Encoding`), aceita WebSocket, corta em 200 MB por pedido e espera até 120 segundos pela resposta.

### No navegador (client)

`window.m3d` existe sempre, mas não é igual nos dois lugares:

| Recurso | Painel (hub) | Estação |
|---|---|---|
| `m3d.user`, `m3d.kind`, `m3d.id`, `m3d.mode` | sim | sim |
| `localStorage` | sim, guardado no cofre do usuário | sim, guardado na estação |
| `m3d.balance()`, `m3d.charge(valor, motivo, chave)`, `m3d.getData()`, `m3d.setData(obj)` | sim (devolvem Promise) | **não existem** |

Por isso, teste antes de usar: `if (window.m3d && m3d.charge) { ... }`. Fora do hub, o app deve continuar útil.

Não funcionam: IndexedDB confiável, cookies, service workers, várias páginas HTML, `<base>` e `srcset`. Não use CDN: o app precisa abrir sem internet.

Cobrança feita no navegador pode ser burlada. O que é pago de verdade é cobrado por um `service`.

## 5. Regras de conteúdo

1. Um HTML único por app de tela, até 2 MB, com CSS, scripts, imagens e fontes embutidos.
2. Interface em português do Brasil, responsiva de 320 px até desktop, com `lang`, `viewport` e `title`.
3. Todo serviço responde `GET /health` com 200, sem exigir identidade, e escuta em `127.0.0.1` (process) ou `0.0.0.0` (docker) na porta `PORT`.
4. Nenhum segredo, chave ou senha dentro do pacote.
5. Texto do usuário nunca entra na página como HTML sem tratamento.
6. Acessível: rótulo em cada campo, contraste, foco visível e uso por teclado.
7. Estados vazio, de erro e de carregamento com texto claro.

## 6. Loja e carteira (bloco hub)

```json
"hub": { "subdomain": "orcamentos", "price": 50, "billing": "once", "category": "Gestão", "tagline": "Frase curta", "spend_limit": 100 }
```

| Campo | Regra |
|---|---|
| `subdomain` | `a-z`, `0-9` e hífen, até 32 caracteres. Reservados: www, api, admin, hub, console, mail, smtp, ftp, ns1, ns2, login, pay, static |
| `billing` | `free`, `once` ou `monthly` |
| `price` | inteiro em TM3D; obrigatório em `once` e `monthly` |
| `category` / `tagline` | até 30 / 120 caracteres |
| `spend_limit` | limite inicial de gasto do app em 30 dias |

O bloco só vale na primeira instalação e entra como rascunho restrito. Depois, preço e visibilidade mudam na liberação ou no console, não no manifesto.

## 7. Serviços criados pelo Estaleiro

Os serviços gerados trazem um SDK fixo que já cumpre a seção 4. Quem escreve o app só mexe em `app/app.py` e `app/static/`.

```
app/server.py      partida (fixo)
app/m3d_sdk.py     porta, /health, identidade, carteira, cofre (fixo)
app/app.py         regras do app
app/static/        index.html, style.css, app.js
app/Dockerfile     só no runtime docker (fixo)
```

```python
from m3d_sdk import rota, Falha

@rota("POST", "/api/notas")
def criar(p):
    texto = str(p.corpo.get("texto", "")).strip()[:500]
    if not texto: raise Falha("Escreva a nota.")
    d = p.dados(); notas = d.get("notas", [])
    p.cobrar(1, "Nota salva", p.corpo.get("chave", ""))   # chave criada pela tela, uma por tentativa de compra
    d["notas"] = (notas + [{"texto": texto}])[-200:]; p.gravar(d)
    return {"notas": d["notas"]}
```

`p.usuario`, `p.corpo`, `p.consulta`, `p.saldo()`, `p.cobrar(creditos, motivo, chave)`, `p.dados()` e `p.gravar(obj)` são por usuário. `from m3d_sdk import banco` abre um SQLite comum a todos, disponível só quando o pacote declara dados compartilhados (runtime process). As funções devolvem o objeto que vira JSON; erros usam `Falha(mensagem, codigo)`. Só a biblioteca padrão do Python 3.9 ou superior.

## 8. Lista de conferência

- [ ] `m3dapp.json` na raiz e válido pelo `m3dapp.schema.json`
- [ ] tipo certo para a necessidade (seção 2)
- [ ] arquivos citados no manifesto existem no pacote
- [ ] porta única no servidor
- [ ] `/health` responde e a identidade é validada (service)
- [ ] funciona sem as funções exclusivas do hub e sem internet (client)
- [ ] sem segredos, sem CDN, sem `eval`
- [ ] textos, limites e subdomínio dentro das regras

Conferir pelo terminal: `python3 app/verificador.py meu-app.m3dapp`.
