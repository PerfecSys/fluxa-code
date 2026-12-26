# Fluxa Code: desenvolvimento

*Read it in [English](development.md).*

## Extensões

Uma extensão é uma pasta com um `plugin.json` — JavaScript ES puro e, se quiser, Python:

```json
{
  "id": "minha-extensao",
  "name": "Minha extensão",
  "version": "1.0.0",
  "frontend": "index.js",
  "styles": ["estilo.css"],
  "backend": "backend.py",
  "fluxaCode": ">=1.0",
  "requires": ["documentos>=1.0"]
}
```

- `fluxaCode` diz com que versões do editor a extensão funciona (`">=1.0"`, `">=1.0, <2"`), e cada item
  de `requires`, com que versões daquela extensão (`"documentos"` sozinho: qualquer uma). Uma extensão
  feita para outra versão do editor não instala; uma cuja dependência é antiga demais não carrega, e
  Extensões diz por quê.
- `index.js` exporta `activate(ctx)` e registra o que acrescenta: abas da barra lateral, editores
  para um tipo de arquivo, comandos da paleta, botões no cabeçalho do editor, painéis ao lado dele e
  o que fazer ao abrir um arquivo (a lista completa está em `frontend/plugins.js`). `ctx.app` dá a
  pasta aberta, os arquivos, `openFile`, `toast`, `prompt`, `confirm`…
- a tela dela segue as regras do editor (`PAGES`, em `backend/guard.py`): os scripts vêm da pasta da
  extensão — nenhum escrito no HTML, nenhum `eval`, nenhum de outro site —, e o que ela precisa da
  internet, o `backend.py` dela pede.
- `"claude": "pasta"` no `plugin.json` aponta um plugin do Claude Code (`.claude-plugin/plugin.json` e
  `skills/<nome>/SKILL.md`) que vai para o Claude Code do editor com `--plugin-dir` — como as skills dos
  Bancos.
- `backend.py` expõe um `router` do FastAPI, servido em `/api/plugins/<id>/`; os arquivos da
  extensão ficam em `/plugins/<id>/`. Um `agent_tools()` no backend dá ferramentas aos assistentes (o
  servidor MCP do próprio editor, `backend/routers/mcp.py`; veja `backend/plugins.py`): as que só leem
  rodam direto, as outras pedem licença no painel.
- Um assistente na coluna da direita: `ctx.registerAssistant` (o Claude Code, o Codex, o LM Studio) — a chave no
  alto dela lista os assistentes; as peças em comum são do editor
  (`frontend/components/assistant`: `renderMarkdown`, `DiffView`). O `shutdown()` de um backend roda
  quando o editor fecha.
- Um painel embaixo do editor de um arquivo: `ctx.registerEditorPanel` (os resultados dos bancos);
  `ctx.app.editorState()` dá o texto, o cursor e a seleção do editor de código.
- Outro jeito de editar um arquivo: `ctx.registerEditor` (o editor visual do Documentos).
  `ctx.app.editorInsert(texto)` põe um texto no cursor do que está na tela: o editor de código, ou o
  da extensão, quando ela preenche o `insertRef`.
- Antes de fechar arquivos: `ctx.registerCloseGuard` pode perguntar algo e manter as abas (os bancos,
  com uma transação esperando o Commit).
- O editor de código de um tipo de arquivo: `ctx.registerFormatter` (o *Formatar*),
  `ctx.registerCodeEditorExtension` (o CodeMirror do arquivo, para autocompletar ou teclas),
  `ctx.registerCodeEditorMenu` (itens no botão direito) e `ctx.registerSettingsSection` (uma seção nas
  Configurações; `ctx.app.openSettings(seção)` abre nela).
- **Onde ficam**: em `%APPDATA%\FluxaCode\plugins` (Windows) ou `~/.config/FluxaCode/plugins` — o
  editor não vem com nenhuma. *Configurações → Extensões* (ou *Ver → Extensões…*) liga e desliga cada
  uma, instala de um `.zip` e abre essa pasta. As grátis (Documentos, Leitura, Bíblia, Bancos de dados,
  Claude Code, Codex, LM Studio) estão no [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins), cada versão num `.zip` próprio;
  `./scripts/install_plugin.sh <id>` instala uma desse repositório, ao lado deste.
- **Disponíveis** (*Configurações → Extensões → Disponíveis*): o que uma fonte de extensões tem para
  este editor — o Portal da empresa (Fluxa Enterprise), com o usuário de cada pessoa; a versão mais nova
  que combina com o editor (o `fluxaCode` dela), instalada com o que ela precisa antes, cada `.zip`
  conferido pelo SHA-256. As chaves ficam ao lado da config, nunca a senha; o protocolo que uma fonte
  fala está em `backend/plugin_sources.py`. Com um projeto aberto e nenhuma extensão instalada, o editor oferece **Extensões** quando não há arquivo em edição.
- Uma extensão quebrada aparece com o erro em *Extensões*; o editor continua funcionando.

## Rodando (desktop)

Gere o executável (requer Python instalado no Windows; rode do WSL):

```bash
./scripts/build_windows.sh
```

O exe fica em `C:\Users\<você>\fluxa-code-build\dist\FluxaCode.exe`. Duplo clique: ele sobe o servidor embutido numa porta livre e abre a janela (WebView2 nativa; cai para Edge/Chrome em modo app se necessário).

- Configuração do app: `%APPDATA%\FluxaCode\config.json` (log em `desktop.log` ao lado). O que a
  janela guarda — abas abertas, largura dos painéis, os botões das barras — fica em
  `ui-storage.json` ao lado: a WebView2 do exe esquece o próprio armazenamento ao fechar
- `./scripts/build_windows.sh teste` gera `FluxaCodeTeste.exe` ao lado, com a sua pasta de dados
  (`%APPDATA%\FluxaCodeTeste`), a sua entrada no menu do Windows e o comando `cfx-teste`: o
  editor como um usuário novo o recebe, sem as suas extensões nem a sua configuração
- Para a IA: abra o LM Studio e ligue o servidor local (porta 1234)
- Debug: `FluxaCode.exe --server-only` sobe só o servidor em `http://127.0.0.1:8123`
- **Menu do Windows**: nas Configurações, *Mostrar “Abrir com o Fluxa Code” no menu do Windows* —
  o clique direito numa pasta (ou num arquivo: abre o projeto em volta dele e o arquivo) abre o
  editor ali. Cada janela fica com a sua pasta. No Windows 11 fica em *Mostrar mais opções* (ou
  Shift + clique direito). `FluxaCode.exe <pasta ou arquivo>` faz o mesmo pela linha de comando.
- **`cfx .`**, como o `code .` do VS Code: nas Configurações, *Abrir pelo terminal com “cfx .”*
  põe `%LOCALAPPDATA%\FluxaCode\bin` no PATH do usuário, com o `cfx.cmd` (PowerShell, cmd) e o
  `cfx` (WSL, Git Bash). No WSL a pasta abre como `\\wsl.localhost\<distro>\…`, com o terminal
  dentro do distro. `cfx` sozinho abre a última pasta; `cfx arquivo` abre o projeto dele e o
  arquivo. Vale para terminais abertos depois de ligar (o build de teste usa `cfx-teste`).
- **Versão nova**: ao abrir, o editor pergunta ao GitHub pela última release (desligue em
  *Configurações → Geral → Atualizações*); uma mais nova aparece na barra de status, e o clique abre a
  página de download.

## Instaladores

Nenhum dos dois leva extensões: cada um instala as que quiser.

**Windows** — `./scripts/build_windows.sh instalador` (precisa do `makensis` 3.09, o mesmo do GitHub:
o `sudo apt install nsis` do Ubuntu 24.04; um Ubuntu mais novo traz o 3.10, que o build recusa — nele,
abra os pacotes `nsis` e `nsis-common` do Ubuntu 24.04 com `dpkg -x` e ponha o `usr/bin` deles à frente
no `PATH`, com `NSISDIR` no `usr/share/nsis` deles) gera `dist\FluxaCode-Setup-<versão>.exe`, a partir de `scripts/windows_installer.nsi`:

- instala por usuário, sem administrador, em `%LOCALAPPDATA%\Programs\Fluxa Code`, com atalho no
  menu Iniciar e entrada em *Aplicativos instalados*; o exe vai como pasta (onedir), que abre em
  ~1 s, contra ~3 s do exe único, que se descompacta em `%TEMP%` a cada vez
- caixas para o atalho na área de trabalho, o menu do Explorer e o `cfx` — o instalador chama
  `FluxaCode.exe --integrate link,menu,command`, o mesmo código das Configurações; o `link` vai sempre:
  é ele que faz este editor abrir os links `fluxa-code://` (HKCU, `backend/windows_shell.py`). O
  desinstalador desliga todos e mantém `%APPDATA%\FluxaCode` (config, extensões)
- com o editor aberto, pede para fechar (em `/S`, silencioso, sai com código 2 sem mexer em nada)

**Linux** — `./scripts/build_linux.sh` gera `dist/fluxa-code-linux.tar.gz` e `dist/install.sh`, que
vão lado a lado numa release do GitHub. Quem instala roda, sem `sudo`:

```bash
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
sh install.sh fluxa-code-linux.tar.gz   # de um pacote já baixado
sh ~/.local/share/fluxa-code/current/install.sh --uninstall
```

O editor vai para `~/.local/share/fluxa-code`, cada versão numa pasta e `current` apontando para a
ativa (uma atualização que falha deixa a anterior); o [uv](https://docs.astral.sh/uv/) (instalado se
faltar) põe o Python 3.12 e os pacotes num venv dela — independe do Python da distribuição. O
`cfx` vai para `~/.local/bin`, o editor entra no menu de aplicativos e abre os links `fluxa-code://`. A janela é o Chrome,
Chromium ou Edge em modo app (sem eles, uma aba do navegador padrão, e o
editor encerra alguns segundos depois que ela fecha); a config fica em `~/.config/FluxaCode`
(o registro em `desktop.log`, ao lado).
Rodar de novo atualiza (com o editor fechado). `CE_PACKAGE_URL` troca de onde o pacote vem. Testado no Ubuntu 22.04 e no
Fedora 44 (contêineres limpos) e com janela no WSLg.

## Publicando uma versão

Os instaladores que as pessoas baixam são montados pelo GitHub (`.github/workflows/release.yml`), a
partir da tag da versão — nunca no computador de quem desenvolve:

1. A versão no `pyproject.toml` (e `uv lock`) e as novidades dela em `.github/release-notes.md`, nos dois
   idiomas, num commit.
2. `git tag -a vX.Y.Z -m "Fluxa Code X.Y.Z"` e `git push origin vX.Y.Z` — a tag tem que bater com a
   versão e estar num commit do `main`, senão a rotina para.
3. *Actions → Release* monta o instalador do Windows, assinado pela PerfecSys LLC, e o pacote do Linux, confere
   cada um (o servidor empacotado responde, e só com a senha da janela; o `install.sh` instala o pacote; o
   instalador instala, com todo programa assinado, e desinstala) e deixa um **rascunho** de release com os arquivos, o
   `SHA256SUMS.txt` (o instalador do Windows também como `FluxaCode-Setup.exe`, um nome igual em toda
   versão, para uma página apontar) e, com o repositório público, um atestado de onde foram montados.
4. Antes de *Publish release*: baixe e instale; envie o instalador ao
   [VirusTotal](https://www.virustotal.com) e ponha o link nas notas (há um comentário lá dizendo
   onde). Os arquivos de uma release publicada nunca mudam: uma correção é uma versão nova.
5. *Publish release* também leva os mesmos arquivos ao
   [PerfecSys_FC_Releases](https://github.com/PerfecSys/PerfecSys_FC_Releases) (o job
   `publish-public-release`), depois de conferir as somas e o atestado de cada um. Uma release de lá nunca
   é trocada.

*Actions → Release → Run workflow*, no `main`, faz a mesma montagem sem release, assinada também — os
arquivos ficam nos artefatos da execução por 7 dias, para teste. Noutro branch, ela para na assinatura. As
notas vêm de `.github/release-notes.md`.

**A assinatura** é a do Azure Artifact Signing (conta `PerfecSys`, perfil `PerfecSys-Public`), feita por
`scripts/windows_signatures.ps1`: o que o PyInstaller deixa sem assinatura, o desinstalador e o instalador; o
que já vem assinado pela Microsoft ou pelo Python fica como está. Não há senha: o Azure tem de confiar nos jobs deste
repositório no ambiente `release` do GitHub, que só aceita o `main` e as tags `v*` e guarda os três ids do Azure
como variáveis (`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`). O ambiente `public-release`, só
para tags `v*`, guarda o `FC_RELEASES_TOKEN`, um token que só precisa escrever no PerfecSys_FC_Releases. O instalador montado
no seu computador sai sem assinatura.

## Desenvolvimento

Dependências gerenciadas pelo [uv](https://docs.astral.sh/uv/):

```bash
uv sync --group dev                      # cria/atualiza o .venv (com as ferramentas de teste)
uv run python desktop.py --server-only   # sobe o servidor em http://127.0.0.1:8123
CE_BUILTIN_PLUGINS_DIR=../fluxa-code-plugins/plugins uv run python desktop.py --server-only   # com as extensões grátis
```

Abra `http://localhost:8123` no navegador. O frontend não tem etapa de build — edite os arquivos em `frontend/` e recarregue a página.

Testes — os do editor em `tests/` (os de cada extensão moram com ela, no repositório dela); `tests/e2e` abre o editor num navegador
de verdade (o Chromium do Playwright: `uv run python -m playwright install chromium` uma vez).
`scripts/check_i18n.py` confere que toda mensagem existe nos dois idiomas. O GitHub Actions roda tudo
a cada push (`.github/workflows/ci.yml`).

```bash
uv run pytest tests --ignore=tests/e2e -q    # o backend
uv run pytest tests/e2e -q                   # o editor no navegador
```

Os prints do README saem do `uv run python scripts/screenshots.py` (Linux): o editor no tema escuro,
num projeto de exemplo feito para eles.

O `uv.lock` guarda as versões de todas as montagens: o pacote Linux as instala pelo uv, e o **build Windows** — o `scripts/build_windows.sh` e a rotina de publicação, igualmente — as exporta para o pip do Python do Windows (`uv export --group windows-build`, com o PyInstaller e `pywinpty`/`pywebview`, que só existem nessa plataforma). O mesmo Python (3.14.10, conferido pelo `build_windows.sh`) e o mesmo makensis (3.09, conferido pelo `windows_installer.nsi`) dos dois lados; o instalador local sai do commit, como o do GitHub, com os mesmos fins de linha LF (`.gitattributes`: a cópia do GitHub no Windows os trocaria por CRLF).

O servidor de desenvolvimento (`desktop.py --server-only`) não tem senha, a não ser que `CE_TOKEN` dê
uma — então abra `http://127.0.0.1:8123/?token=<CE_TOKEN>`; as outras duas checagens valem sempre.

## Estrutura

```
backend/           FastAPI: fs, busca, git, exec, terminal (PTY/ConPTY), mcp (as ferramentas das extensões para
                   os assistentes), spell (corretor), plugins (carrega as extensões), version (a release nova),
                   vault (o editor ligado ao cofre da empresa), guard (só a janela do editor fala com o servidor),
                   access (a entrada), remote e hands (os assistentes no servidor da empresa), company (onde
                   ficam os servidores da empresa), plugin_sources (de onde vêm as extensões), restart (o botão
                   que abre o editor de novo)
frontend/          FluxaWay (ESM puro, sem bundler) + assets vendorizados (CodeMirror, xterm, JSHint,
                   Prettier, dicionário pt-BR); plugins.js recebe o que as extensões registram
tests/             os testes do backend; tests/e2e o editor num navegador (Playwright)
desktop.py         Entry point desktop: uvicorn embutido + janela nativa
scripts/build_windows.sh     Build do FluxaCode.exe via PyInstaller (chamado do WSL); `instalador`: o setup NSIS
scripts/build_linux.sh       Pacote do Linux (.tar.gz) que o install.sh instala
install.sh                   Instalador do Linux (por usuário, sem sudo)
scripts/install_plugin.sh    Instala uma extensão (uma grátis pelo id, ou uma pasta) na sua pasta de extensões
scripts/vendor_dictionaries.py  Atualiza o dicionário pt-BR do corretor (Python, sem npm)
scripts/vendor_editor_libs.py  Os addons e modos do CodeMirror e o Prettier (idem)
```
