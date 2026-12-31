# Estaleiro

App do OS.m3d.pro que leva uma ideia até um app publicado:

**ideia ou documentos → plano de negócios (SHARK) → escopo → pacotes gerados pelo Claude → conferência → aprovação → instalação no OS → loja**

Não exige mudança no OS nem no SHARK. É um serviço Python só com a biblioteca padrão, instalado como qualquer `.m3dapp`.

## Instalar

1. No console do OS, abra **Apps e módulos**, envie `estaleiro.m3dapp`, confira a prévia e clique em **Instalar e iniciar**. A instalação de apps precisa estar habilitada (`M3D_ALLOW_APP_INSTALL=1`).
2. Em **Marketplace**, configure o Estaleiro e mude para **publicado**. Comece com visibilidade restrita.
3. Ainda em **Apps e módulos**, abra os **Logs** do Estaleiro e copie o **código de ativação**.
4. No painel (os.m3d.pro), instale e abra o Estaleiro. Em **Ajustes**, digite o código. Você vira o primeiro gestor e o código deixa de valer.
5. Em **Ajustes**, preencha:

| Ajuste | Valor |
|---|---|
| Chave da Claude API | criada em platform.claude.com |
| SHARK | usuário `editor` só para o Estaleiro. Na VPS: `cd /opt/shark/server && node usuarios.js criar estaleiro editor` |
| Endereço do console | já vem com `https://os.m3d.pro/console`. Se houver restrição por IP (`IP_ADMIN`), use `https://127.0.0.1:PORTA`; a porta é `M3D_ADMIN_PORT` em `/opt/os.m3d/etc/m3d.env` |
| Certificado da CA | só para o endereço 127.0.0.1. Vazio procura `pki/ca.crt` do OS sozinho |

6. Clique em **Testar** na Claude API e no SHARK.

No computador, sem o OS: `python3 app/server.py --local` e abra http://127.0.0.1:9400.

## Instalar em domínio próprio (marketplace.m3d.pro)

Na VPS que já tem o OS.m3d.pro, como root, na pasta deste projeto:

```
bash deploy/vps-instalar.sh --dominio marketplace.m3d.pro
```

Pelo GitHub: com o segredo `VPS_SSH_KEY` cadastrado neste repositório, cada push na `main` testa e publica sozinho (`.github/workflows/publicar.yml`).

O script escolhe uma porta livre acima de 1000 (a partir de 3300; `--porta N` força outra), cria o serviço `estaleiro` com usuário próprio, aponta o nginx para essa porta e pede o certificado HTTPS. Antes, crie no DNS o registro A de `marketplace` para o IP da VPS. Também liga as conexões: usa a chave do Claude que já está em `/etc/m3d/comum.env` (ou nos `.env` do APPet e do SHARK) e cria no SHARK o usuário `estaleiro`, com papel editor (`--sem-conexoes` desliga). Só preenche o que estiver vazio nos Ajustes. Enquanto o certificado não sai, tenta de novo a cada 5 minutos (`/var/log/estaleiro-https.log`). Rodar de novo atualiza; se a versão nova não subir, volta à anterior.

| Tarefa | Comando |
|---|---|
| Porta usada | `grep ^PORT /opt/estaleiro/etc/estaleiro.env` |
| Entrar como administrador (primeiro acesso ou senha esquecida) | `estaleiro-acesso`: mostra um link de uso único, válido por 24 h, que entra sem senha e pede para criar uma. Usuário: `admin` |
| Código para tornar gestora uma conta do OS | `cat /opt/estaleiro/data/codigo-de-ativacao.txt` |
| Registros | `journalctl -u estaleiro -n 50` |
| Backup agora | `estaleiro-backup` (diário às 04:25, 14 cópias em `/opt/estaleiro/backups`) |

A entrada usa o usuário (ou e-mail) e a senha do OS. Quem entra no painel com Google, Microsoft, Apple ou link precisa criar uma senha em "Meus dados". A cobrança em TM3D não funciona neste modo. Reiniciar o serviço encerra as sessões. Aqui o Estaleiro tem usuário próprio, então os apps do OS não leem as chaves dele.

Use um modo só: dentro do OS ou em domínio próprio. São instalações separadas, cada uma com o seu banco.

## Portfólio

Vem com 40 apps do grupo, tirados do catálogo "Projetos de apps M3D". Todos aparecem no Marketplace; os que têm endereço abrem direto. O gestor pode conferir quais respondem, registrar os que têm endereço no hub do OS (como rascunho) e incluir todos no portfólio do SHARK. Antes de gravar no SHARK, uma cópia do quadro fica em `shark-antes-*.json`, na pasta de dados. Não use o SHARK no mesmo instante: ele grava o quadro inteiro de uma vez.

### Lista de apps: a página do portfólio manda

A lista vem da página "Projetos de apps M3D", no repositório `portifolio` (troca em `portfolio_fonte`). O Estaleiro confere ao iniciar e a cada 6 horas; em Portfólio, **Sincronizar agora** faz na hora e **Colar a página** aceita o texto ou o HTML dela.

| Vem da página | É só do Estaleiro |
|---|---|
| quais apps existem, ordem, nome, área, descrição, endereço, código, ícone e a marca Novo | resumo, plano, materiais, pacote, pendência, protótipo e visibilidade |

Campo editado aqui não é sobrescrito e aparece como diferença. App que sai da página some das listas públicas, sem perder dados. App excluído aqui não volta sozinho. Página com menos da metade dos apps é ignorada. Enquanto o repositório estiver vazio, vale `app/portfolio.json`, tirado da página em 30/12/2026.

### Links de visitantes, hotsites e PDFs

Só em domínio próprio. Em Portfólio, o gestor cria um link que abre sem login: lista dos projetos públicos com ícone e resumo, hotsite de cada um, protótipo e até três PDFs (manual do usuário, manual técnico e plano de negócios).

Tocar num projeto da lista abre o **quadro de resumo**: objetivo, como funciona em 4 passos, plano de negócios em poucas linhas e roadmap. Os quadros dos apps do grupo vêm prontos em `app/quadros.json`; o gestor edita em Material. O endereço `/visitante#tocata` já abre no quadro.

1. **Preparar material**: marque os projetos. A IA escreve hotsite e manuais a partir do cadastro, do README público e do site (o site só é lido com o SHARK ligado), e elabora o plano de quem não tem.
2. **Revisar** em Material: edite os textos, gere de novo ou envie o seu próprio PDF, que substitui o gerado e fica público na hora.
3. **Aprovar material**. Sem aprovação, o hotsite mostra só o cadastro e nenhum PDF gerado sai.
4. **Criar link**: todos os projetos ou só os escolhidos, com prazo opcional. O plano de negócios só sai em link marcado para investidor.

A tela de login também tem **Ver portfólio sem login** (`/visitante`): mostra, sem senha, todos os projetos públicos e os manuais aprovados, nunca o plano de negócios. Para desligar: Ajustes, Entrada de visitantes.

O protótipo é o endereço cadastrado ou, na falta dele, a prévia isolada do pacote aprovado. Desmarcar "Público" num app o tira de todos os links na hora; desativar o link faz o mesmo com ele inteiro. Quem tem o link pode repassá-lo.

## Papéis

| Papel | Pode |
|---|---|
| Visitante (padrão) | enviar até 5 ideias e ver o marketplace |
| Autor | usar a IA, gerar, importar, converter e baixar pacotes |
| Gestor | tudo: aprovar, instalar, publicar, ajustes e papéis |

O cadastro do hub é aberto por padrão. Por isso, quem chega entra como visitante e não gasta a Claude API.

## Como funciona

1. **Ideia.** Texto, PDF, Word, PowerPoint, Excel, HTML, arquivo `.shark`, links (lidos pelo SHARK) ou um item que já está no SHARK.
2. **Plano.** Feito pela IA do SHARK ou, sem ele, pela Claude API. A IA informa premissas, com a origem de cada uma; a projeção de 36 meses é calculada pelo Estaleiro. O plano volta ao SHARK como estudo de mercado; o que foi feito lá é mantido.
3. **Escopo.** O Claude propõe os pacotes, tipos, critérios de aceite, preços e tarefas. Tudo é editável.
4. **Pacotes.** O Claude escreve só o código do app. Manifesto, porta, Dockerfile e SDK são montados pelo Estaleiro. Se a conferência reprova, os erros voltam ao Claude, até o limite de tentativas.
5. **Liberação.** O gestor aprova um arquivo específico (SHA-256), entra no console com senha e 2FA e instala. O servidor recalcula o SHA-256 antes da confirmação. Dá para voltar a uma versão anterior.
6. **Loja.** Preço, visibilidade e usuários escolhidos vão para o marketplace do hub.

### Converter apps existentes

| Você envia | Vira |
|---|---|
| `.m3dapp` | o próprio pacote, conferido |
| `.html`, ou `.zip` com `index.html`, `dist`, `build`, `out` ou `www` | app de tela, tudo embutido, até 2 MB |
| `.zip` de servidor Node ou Python, ou com `Dockerfile` | serviço em contêiner |
| endereço de um app que já roda | app externo no hub |

A estrutura do pacote está em `app/contrato/PACOTE-M3DAPP.md` e `app/contrato/m3dapp.schema.json`, e na aba **Formato**, com um pedido pronto para criar apps em outra conversa com o Claude.

## Segurança

- A identidade é validada no hub a cada pedido; cabeçalho forjado é recusado.
- Senha e 2FA do console não são guardados. A sessão fica na memória e vence em até 28 minutos.
- As chaves da Claude API e do SHARK ficam em `estaleiro.db`, na pasta de dados do app, legível só pelo usuário do servidor, **sem cifra**. Apps `process` e `pm2` rodam com o mesmo usuário e conseguem lê-las: instale só código revisado ou use contêiner.
- O código gerado não é executado no Estaleiro antes da instalação. A prévia roda num iframe isolado, sem rede.
- A conferência automática pega erros comuns. Ela não substitui a revisão do código, principalmente em serviços sem contêiner.

## Limites

- Serviços gerados usam só a biblioteca padrão do Python e não chamam APIs de terceiros.
- Serviço com banco comum a vários usuários roda direto no servidor. No contêiner, a pasta `/data` pertence ao usuário do servidor e pode não aceitar gravação.
- PDF escaneado não é lido (não há OCR).
- Um servidor, com SQLite, como o OS.

## Backup

`<dados do OS>/services/data/estaleiro` (banco e pacotes). Contém as chaves: proteja a cópia.

## Desenvolver

```
sh empacotar.sh                                   # monta e confere estaleiro.m3dapp
OS_REPO=../os.m3d SHARK_REPO=../shark python3 testes/test_integracao.py
```

O teste sobe o OS e o SHARK de verdade em pasta temporária e simula só a Claude API. `app/vendor` guarda cópias do validador e do conversor do OS 0.8.2: ao atualizar o OS, copie os dois arquivos de novo e rode o teste.

Leitor de PDF: pdf.js 3.11.174 (Apache 2.0, `LICENSE-pdfjs.txt`).
