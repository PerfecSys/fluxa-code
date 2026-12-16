# Fluxa Code

*Read it in [English](README.md).*

Editor de código desktop, leve e local: backend **FastAPI** + frontend **[FluxaWay](https://github.com/skysegbr/FluxaWay)** (sem build de JS), empacotado num único `FluxaCode.exe` para Windows, com um instalador para Linux. Assistente de IA: o seu **Claude Code** ou o seu **Codex** (como no VS Code), ou um modelo local no **LM Studio** — extensões, como os documentos, os bancos de dados e a Bíblia: o editor vem sem elas, e cada um instala as que quiser ([fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins)).

![O editor: a árvore, um arquivo Python, o terminal integrado e o painel do Claude Code](docs/screenshots/editor.png)

## Funcionalidades

- **Editor** (CodeMirror): highlight para ~25 linguagens (Python, JavaScript/TypeScript, HTML, CSS,
  SQL, YAML, TOML, INI, PowerShell, PHP, Lua, Go, Rust, Java, C#…), autocomplete (palavras do
  arquivo + keywords), **lint inline** (Python via ruff — ou pyflakes —, JavaScript e CSS pelos
  leitores que o Formatar usa, JSON, YAML, SQL), **Formatar** (`Shift+Alt+F`: Python pelo ruff,
  JavaScript/TypeScript/CSS/HTML pelo Prettier, SQL, JSON), múltiplas abas, sessão persistente; **vários cursores** (`Ctrl+D` próxima
  ocorrência, `Ctrl+Shift+L` todas, `Ctrl+Alt+↑↓`, `Alt`/`Ctrl` + clique), mover (`Alt+↑↓`), copiar
  (`Shift+Alt+↑↓`) e apagar (`Ctrl+Shift+K`) linhas, **dobrar código** (a seta na margem,
  `Ctrl+Shift+[` `]`, Editar → Dobrar tudo), **buscar e substituir** no arquivo (`Ctrl+F` / `Ctrl+H`:
  maiúsculas, palavra inteira, expressão regular, todas as ocorrências marcadas no texto e na barra de
  rolagem), `Ctrl+G` vai à linha, **Ir para símbolo** (`Ctrl+Shift+O`: funções, classes, títulos,
  chaves, objetos do SQL…), a linha do cursor destacada, os espaços sobrando marcados e réguas de
  coluna (Configurações → Editor); **editor dividido** (`Ctrl+\`, ou *Abrir ao lado* no botão
  direito da aba; `Ctrl+1`, `Ctrl+2` trocam de grupo); as abas se arrastam entre os grupos, se
  fixam e têm menu (fechar as outras, as da direita, copiar caminho); **snippets** por Tab (`def`, `class`, `for`, `fn`, `sel`… em Python, JavaScript/TypeScript, HTML, CSS, SQL, shell, Go e Rust, com os campos para preencher e também na lista do autocompletar); o botão direito no código traz recortar/copiar/colar, **MAIÚSCULAS /
  minúsculas / Primeira Letra**, comentar, formatar e o que as extensões acrescentam. Uma **imagem**
  (png, jpg, gif, webp…) abre numa aba própria, ajustada ou com zoom (`Ctrl` + rodinha)
- **O que muda fora do editor** (um terminal, o Claude Code em outra janela, outro programa): a
  árvore e o painel do Git se atualizam sozinhos, um arquivo aberto sem alterações recarrega, e um
  que você está editando pergunta antes de trocar o seu texto
- **Arquivos**: árvore com drag & drop, criar/renomear/excluir, copiar o caminho (completo ou relativo),
  mostrar na pasta do sistema, abrir com o programa padrão; QuickOpen fuzzy (`Ctrl+P`), busca global no
  projeto (`Ctrl+Shift+F`: deixa de fora o que o git ignora — logs, arquivos gerados — e diz quantos
  arquivos foram, com um botão para buscar neles também; lê arquivos em UTF-8 e em Windows-1252, como
  os CSV do Excel)
- **Imprimir** (*Arquivo → Imprimir…* ou `Ctrl+Alt+P`): o que está na tela, pela janela de impressão do
  sistema (que também salva em PDF) — o código com cores e numeração (ou só a seleção, pelo botão
  direito), o resultado de uma consulta como relatório, o documento como no editor visual; havendo
  mais de um, pergunta qual. Na árvore, um PDF, .docx ou
  .xlsx vai para a impressora pelo próprio programa (botão direito → *Imprimir*). Extensões
  acrescentam o que imprimem com `ctx.registerPrintable`
- **Git** (`Ctrl+Shift+G`): status na árvore, diff, stage/unstage, commit (ou emendar o último), descartar; histórico com os arquivos e o diff de cada commit, troca e criação de branches (locais e remotos), stash (guardar e recuperar); **merge** de um branch no atual e **pull com merge** quando o branch divergiu, com os **conflitos resolvidos no editor** (cada bloco ganha *Aceitar atual / entrada / ambos*, a barra acima do código conta os conflitos e marca o arquivo como resolvido; o painel aborta ou conclui o merge); **blame** (autoria de cada linha numa coluna, pela paleta ou pelo menu do código — clicar abre o commit no painel) e **clonar repositório** (pela paleta ou pelo painel sem pasta aberta)
- **Terminal integrado** (`` Ctrl+` ``): PowerShell em pastas Windows, bash **dentro do distro** em pastas WSL (`\\wsl.localhost\...`), acompanhando o workspace; várias sessões em abas (`+`, `` Ctrl+Shift+` ``), cada uma com o shell escolhido; **F5** executa o arquivo aberto na sessão ativa (`python3`/`python`, `bash`, `node`, PowerShell, Go, Lua…)
- **Claude Code** (extensão, no painel à direita, que `Ctrl+Alt+B` mostra e esconde): o seu Claude Code, com o seu login e o seu plano — cada edição e cada comando pedem licença no painel, com o **diff**; modos *pedir licença*, *editar sozinho* e *plano*; `@` cita arquivo, `/` usa prompt, imagem colada vai junto (veja [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Codex** (extensão, ao lado do Claude Code no alto do painel): o seu Codex, com o seu login e o seu plano — o que a proteção dele não deixa fazer sozinho pede licença no painel, com o **diff**; os mesmos modos, e o modo de plano dele (veja [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **LM Studio** (extensão, ao lado do Claude Code no alto do painel): chat com o modelo carregado no LM Studio; ferramentas de leitura executam direto, escrita/comandos pedem aprovação com **diff**; as configurações dele ficam em *Configurações → LM Studio*
- **WSL2**: abra projetos do Linux pelo exe, estilo VS Code Remote-WSL (atalho no "Abrir pasta…")
- **Documentos** (extensão): qualquer `.md` vira uma página de processador de
  texto, com corretor pt-BR e `Ctrl+F`; um **.docx** entra como documento editável e volta como .docx
- **Leitura** (extensão): um modo de leitura para dislexia em qualquer `.md` —
  fonte, espaçamento, fundo sem brilho, régua, sílabas coloridas e leitura em voz alta (veja [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Bíblia** (extensão): traduções abertas em português e inglês, o interlinear
  hebraico e grego com Strong, referências cruzadas, notas de estudo — e o Claude Code com as mesmas
  fontes para estudos, devocionais e esboços (veja [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Bancos de dados** (extensão): conexões **Oracle**, **PostgreSQL**, **MySQL/MariaDB**, **SQL Server** e **SQLite**,
  a estrutura de cada uma e os resultados de um `.sql` embaixo do editor, **autocompletar** de tabelas e
  colunas e um **formatador de SQL** configurável; o Claude Code consulta pelas mesmas conexões (veja [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Cofre da empresa** (*Configurações → Cofre*): o editor ligado ao cofre de senhas da empresa
  ([Sear Steel](#cofre-da-empresa)) — as conexões de banco dos seus grupos aparecem na aba *Bancos* sem a
  senha ficar neste computador, e os assistentes de IA entram em cada uma com a conta que o
  administrador cadastrou para eles (veja abaixo)
- **Formulários, relatórios e o Portal** para empresas, com a conversão do Oracle Forms e Reports: o
  Fluxa Enterprise, vendido à parte, instalado como extensões (veja abaixo)
- **Extensões**: plugins sem build — uma pasta com `plugin.json` acrescenta abas, editores, comandos e
  rotas no backend (veja abaixo)
- **Configurações** (`Ctrl+,`, *Arquivo → Configurações…* ou a engrenagem): idioma (português ou
  inglês); a aparência do FluxaWay — tema claro/escuro/do sistema, cor de destaque (seis paletas ou
  uma cor sua) e design (FluxaWay, Bootstrap ou Metallic, com sete acabamentos de metal); as cores do
  código (sempre escuras, ou as do tema); fonte, tabulação e quebra de linha do editor (`Ctrl` + rodinha do mouse muda a fonte do editor ou do
  terminal debaixo do cursor), salvar
  automaticamente, shell e fonte do terminal, as extensões e o que elas trazem (o LM Studio; a
  formatação de SQL e o autocompletar dos Bancos, em *SQL*), os **atalhos de teclado** da janela e um
  aviso quando sai uma **versão nova** — cada mudança vale na hora. *Ajuda → Sobre o Fluxa Code* mostra
  a versão instalada

![O painel do Git: uma alteração com o diff e o histórico](docs/screenshots/git.png)

![Um conflito de merge resolvido no editor: Aceitar atual / entrada / ambos em cada bloco](docs/screenshots/conflicts.png)

![Configurações: idioma, aparência, atualizações](docs/screenshots/settings.png)

## Instalar

- **Windows**: baixe o `FluxaCode-Setup-<versão>.exe` da [última release](https://github.com/PerfecSys/fluxa-code/releases/latest) e rode. Ele instala só
  para você, sem administrador, e oferece o atalho na área de trabalho, o menu do Explorer e o comando
  `cfx`. O instalador não tem assinatura de código: na primeira vez o Windows pode avisar (*Mais
  informações → Executar assim mesmo*).
- **Linux**: `curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh`, sem `sudo` (veja
  [Instaladores](#instaladores)).
- O `SHA256SUMS.txt` da release confere os arquivos baixados.

O editor vem sem extensões. As grátis (Claude Code, Codex, Bancos de dados, Documentos, Leitura, Bíblia,
LM Studio) estão nas [releases do fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins/releases), cada uma num `.zip`: baixe e instale em
*Configurações → Extensões → Instalar de um .zip*. Numa empresa com o Fluxa Enterprise, elas vêm do
Portal da empresa, em *Configurações → Extensões → Disponíveis*.

## Fluxa Enterprise

A parte para empresas, licenciada à parte, por contrato comercial. Roda dentro do Fluxa Code como
extensões, sobre as conexões da aba *Bancos*. A TI da empresa recebe da PerfecSys o Portal e as
extensões, e cada pessoa as instala no próprio Fluxa Code em *Configurações → Extensões → Disponíveis*,
com o usuário dela no Portal:

- **Relatórios**: um `.relatorio.yaml` com a consulta, os parâmetros, colunas formatadas, grupos com
  subtotais, destaques e gráficos — montado num painel, com a prévia em papel ao lado — que sai
  impresso, em PDF, Excel, Word ou HTML.
- **Formulários**: telas de cadastro num `.formulario.yaml` — listas, LOVs, mestre-detalhe, validações,
  gatilhos no SQL do próprio banco — com a tela de verdade ao lado, nos dados de desenvolvimento.
- **O Portal**: um servidor com login, em Docker, onde as pessoas usam os formulários e relatórios
  publicados, conforme as permissões de cada uma. É também a loja de extensões da empresa: as grátis
  ficam para todos, e as pagas, para quem tem um perfil com elas.
- **Do Oracle Forms e Reports**: o XML que o `frmf2xml` e o `rwconverter` exportam vira formulários e
  relatórios, e o que não coube fica marcado para o Claude Code terminar.

## Cofre da empresa

Numa empresa, quem decide que banco cada pessoa alcança — e o que um assistente de IA pode ver nele —
é a empresa, não a máquina de quem desenvolve. O editor se liga ao cofre dela (o Sear Steel, que fala o
protocolo de `backend/vault.py`) e passa a receber dele as conexões de banco:

- **Conectar** (*Configurações → Cofre*): você informa o endereço do cofre; o editor mostra um código
  curto e abre o cofre no navegador, onde você entra como sempre (senha e segundo fator), confere o
  código e aprova. **A senha do cofre nunca é digitada no editor** — nele rodam extensões. O que o editor
  guarda é uma chave própria (`vault.json`, ao lado da config, só o usuário lê), que o cofre desliga
  quando a senha muda, a conta é desativada ou o administrador manda.
- **As conexões** dos seus grupos aparecem na aba *Bancos*, em *Do cofre da empresa*, com o ambiente
  (produção, homologação, desenvolvimento). Nada delas é gravado aqui, nem cifrado: onde o banco está e
  a senha vêm do cofre na hora de conectar, e o histórico do cofre registra quem pegou qual credencial.
  Sair do grupo tira a conexão; elas não se editam no editor.
- **A conta do assistente**: cada conexão do cofre tem dois lados — a sua conta e a que o administrador
  cadastrou para os assistentes de IA (só leitura, em views com os dados pessoais mascarados, por
  exemplo). O Claude Code e o Codex abrem a sessão deles com a conta deles, nunca com a sua; e uma
  conexão sem conta de assistente (a produção, digamos) eles não alcançam, o que quer que você possa
  fazer nela. A máscara vale no banco, onde nada nesta máquina a contorna.

- **A política da empresa**: o cofre diz também o que este editor obedece (*Configurações → Cofre*
  mostra as regras em vigor) — que extensões ele não liga (um assistente que a empresa não usa: fica
  desligada, e o backend dela responde 403), se os assistentes só alcançam as conexões do cofre (nunca
  uma que você cadastrou à mão), se cada consulta deles a um banco pede a sua licença e quantas linhas
  uma consulta devolve a eles. O editor pergunta de novo a cada minuto e guarda a última resposta: com o
  cofre fora do ar, a última política continua valendo.
- **O que uma mensagem não pode levar**: a política diz também o que o editor segura antes de um
  assistente receber — detectores (um CPF, um número de cartão, uma chave), os termos proibidos da
  empresa e **regras que a própria empresa escreve**, um nome e uma expressão regular cada (o formato
  de um código de cliente). O painel diz qual regra segurou a mensagem; o histórico do cofre recebe a
  regra, nunca o texto. As regras da própria empresa valem também na volta: o trecho que uma delas
  acha sai do que uma ferramenta do editor responde a um assistente (`backend/routers/mcp.py`), fica no
  lugar uma marca com o nome da regra, e uma chamada que gravaria essa marca de volta é recusada. Os
  detectores e os termos fazem o mesmo só quando a política liga a opção (`prompt_rules_on_reads`): o
  que se lê são os dados da máquina, e com ela vão embora todo CPF válido de um arquivo e todo e-mail
  do código. Uma chave privada sai da primeira à última linha, e a marca de um termo nunca diz qual
  termo. O número de linha que uma ferramenta põe antes de cada linha não é conteúdo (a ferramenta o
  declara, `prefix`), e uma regra sobre dígitos não o come. Uma regra confere o texto como ele chega —
  uma rede para o que um assistente encontra, não uma parede contra um comando que transforma o que
  imprime. Uma expressão que o editor não consegue rodar — não compila, leva mais de 2 s num texto,
  falta o motor `regex` — conta como quebrada: a mensagem é segurada e a resposta é retida inteira,
  com o nome da regra. O que um assistente lê com as ferramentas dele, e não com as do editor (as de
  arquivo do Claude Code nesta máquina), não passa por aqui.
- **As skills da empresa**: a empresa escreve no cofre como algo se faz lá, para os assistentes de IA —
  o formato de uma mensagem de commit, os passos de uma entrega —, para todos ou para alguns grupos. O
  editor pergunta pelas suas a cada minuto (*Configurações → Cofre* as mostra) e as entrega a todo
  assistente que tem as ferramentas do editor, por uma delas, `empresa_skill`: o assistente recebe o
  nome de cada skill e a linha que diz para que ela serve, é orientado a ler a que cobre o que você
  pediu antes de responder ou agir, e lê o texto quando lê. Ler não pede licença. Funciona igual onde o
  assistente roda nesta máquina e onde ele roda no servidor da empresa: nada é instalado no assistente,
  e uma skill é texto que ele lê — não roda nada nem dá permissão alguma. A lista vai nas instruções do
  servidor e na descrição da ferramenta, e o próprio editor a termina em cerca de 3.600 bytes (um
  assistente corta qualquer das duas onde quiser: o Claude Code em 4.096 caracteres): as skills que não
  cabem são contadas, e a ferramenta chamada sem nome lista todas. As regras da própria empresa valem na
  linha e no texto de uma skill como em tudo o que um assistente lê aqui, e o histórico do cofre recebe
  qual skill foi lida, nunca o texto (`backend/routers/mcp.py`).
- **O que os assistentes fizeram** vai para o histórico do cofre: cada ferramenta de uma extensão que um
  assistente chamou — qual assistente, qual ferramenta, em que conexão, quantas linhas, se a política
  barrou — e nunca o SQL nem o que voltou (`backend/routers/mcp.py`; uma ferramenta diz o que vale anotar
  no `facts` do resultado).
- **O cofre para todos de uma máquina**: quem administra o computador pode pôr o endereço do cofre num
  arquivo que só ele escreve — `/etc/fluxa-code/managed.json`, ou `%PROGRAMDATA%\FluxaCode\managed.json`:
  `{"vault": "https://cofre.suaempresa.com.br", "required": true}`. O editor passa a se ligar só a esse
  cofre e, com `required`, fica travado até alguém conectar: a janela mostra só a conexão e nenhuma
  extensão responde. Seja qual for o jeito de abrir o editor (o menu do Explorer, o `cfx`, um atalho), ele
  lê esse arquivo, e nada que a pessoa defina o desvia: no Windows a pasta é a que o próprio Windows tem
  para o ProgramData, não a variável `%PROGRAMDATA%`. (A build de teste, `build_windows.sh teste`, lê o
  dela: `%PROGRAMDATA%\FluxaCodeTeste\managed.json`.) Isso vale enquanto o próprio editor está fora do
  alcance da pessoa: o instalador de hoje é por usuário (`%LOCALAPPDATA%\Programs`, como o instalador de
  usuário do VS Code), e um editor instalado ali ela pode alterar.
- **O que a pessoa deixa de fazer**: a política do cofre, ou o mesmo arquivo da máquina, fecham o
  terminal — e os comandos rodados a pedido da pessoa — e a instalação de extensões
  (`"terminal": false`, `"installExtensions": false`); o arquivo fixa também a única pasta que o editor
  abre (`"workspace": "/work/app"`). Vale a regra mais restritiva das duas origens, e quem recusa é o
  servidor do editor: o que está fechado some dos menus, mas não é esconder o botão que o impede.

O que isso governa é o caminho pelo editor. Quem tem a senha de um banco fora do cofre, roda um
assistente direto no terminal ou usa um editor sem esse arquivo continua podendo — o cofre tira a senha
da máquina, dá à IA uma conta dela e registra o uso; não vigia o computador.

### O editor no servidor da empresa

Para que as regras deixem de ser um padrão e passem a ser o único caminho, o editor sai da máquina da
pessoa: roda num servidor da empresa, uma instância por pessoa, e ela o usa pelo navegador. O código, o
caminho até os bancos, os assistentes e a chave do editor no cofre passam a existir só lá. O arquivo da
máquina diz onde ele é servido:

```json
{"vault": "https://cofre.suaempresa.com.br", "required": true,
 "workspace": "/work", "terminal": false, "installExtensions": false,
 "server": {"url": "https://ana.code.suaempresa.com.br", "owner": "ana@suaempresa.com.br", "sessionHours": 12}}
```

- **Cada navegador entra pelo cofre** (`backend/access.py`): a página mostra um código, a pessoa o
  aprova no cofre com a conta dela (senha e segundo fator) e aquele navegador ganha uma sessão. Sem
  sessão, o servidor entrega a página e a entrada — nada de `/api` responde. Só a conta de `owner` entra;
  a aprovação de outra conta é recusada.
- **A sessão dura enquanto o cofre aceitar a chave do editor** (e no máximo `sessionHours`): desligar o
  editor no cofre, desativar a conta ou trocar a senha dela derruba quem está dentro em até um minuto.
- **O endereço público** é o do proxy reverso com HTTPS, que precisa repassar o `Host` e os WebSockets;
  o editor escuta em HTTP atrás dele (`uvicorn main:app --host 0.0.0.0`, de `backend/`).
- **Os comandos dos assistentes** saem, por padrão, do mesmo usuário do editor, e alcançariam o que
  ele guarda — a chave do cofre inclusive. Num servidor, quem inicia os assistentes é outro usuário:
  `CE_ASSISTANT_RUN` é o comando que os lança (as extensões Claude Code e Codex o põem na frente do
  programa deles), e a pasta do editor fica só dele. A imagem do Fluxa Enterprise já vem assim.
- **O que ainda fica aberto**: a credencial do próprio assistente, que um comando dele lê; e nada
  impede copiar o que está na tela.

A imagem Docker pronta (editor, extensões, Claude Code e Codex) está no Fluxa Enterprise.

### Os assistentes no servidor da empresa

O caminho inverso: o editor fica na máquina da pessoa, com o projeto, e só os assistentes de IA rodam
no servidor da empresa (`backend/remote.py`). O arquivo da máquina diz qual é o servidor:

```json
{"vault": "https://cofre.suaempresa.com.br", "assistants": "https://assistentes.suaempresa.com.br"}
```

- **A entrada**: quando o editor abre, a pessoa entra nesse servidor do jeito que ele diz — pelo cofre,
  com um código que ela aprova lá, ou com usuário e senha do próprio servidor. A janela espera por
  isso; com o servidor fora do alcance, ela avisa e pergunta de novo. A sessão dura enquanto o editor
  estiver aberto.
- **A conversa** com o Claude Code — as mensagens, as licenças, o login do próprio
  assistente — acontece lá, sob a conferência de cada mensagem pela empresa. Nada do assistente é
  instalado na máquina.
- **Os arquivos do projeto e o terminal** ficam na máquina, que empresta as mãos por uma conexão que
  ela mesma abre com o servidor (o servidor nunca alcança a máquina da pessoa). Ler vai direto; editar,
  gravar um arquivo e rodar um comando esperam o sim da pessoa, visto pela própria máquina e válido só
  para aquela chamada — a não ser que a conversa esteja em *editar sozinho*, ou que o comando só leia ou
  tenha sido liberado de vez, pela leitura que a própria máquina faz dele. Uma chamada que o servidor
  mande por conta própria é recusada.
- **Se um assistente está ligado** é a máquina que diz: desligado aqui (pela pessoa, ou pela política
  da empresa), ele não manda nada ao servidor.

O pacote desse servidor, um por pessoa, vem com o Fluxa Enterprise.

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

## Segurança

A janela é uma página servida pelo próprio servidor do editor, que escuta só em `127.0.0.1` — ninguém
na rede chega a ele. Uma página aberta no seu navegador também roda nesta máquina, então o servidor só
atende a janela do editor (`backend/guard.py`):

- **uma senha sorteada a cada abertura**: a janela abre com ela e a guarda num cookie; pedido ou
  terminal sem ela é recusado — de um site, de outro programa, de outro usuário da máquina;
- **endereçado a esta máquina**: um site que se faz passar por `127.0.0.1` (DNS rebinding) continua
  chegando com o nome dele, e é recusado;
- **vindo da página do próprio editor**: pedido ou websocket de outro site ou de outra porta é recusado,
  antes mesmo de olhar a senha.

O editor sozinho só vai à internet para perguntar ao GitHub por uma versão nova (*Configurações → Geral
→ Atualizações* desliga). O resto vai aonde você mandar: remotos do git, LM Studio, seus bancos de dados,
o cofre da empresa (se você conectar um) e o Claude Code, que é o seu próprio programa. Seus arquivos, configurações e senhas das conexões ficam
no seu computador (`%APPDATA%\FluxaCode`, `~/.config/FluxaCode`).

O servidor de desenvolvimento (`desktop.py --server-only`) não tem senha, a não ser que `CE_TOKEN` dê
uma — então abra `http://127.0.0.1:8123/?token=<CE_TOKEN>`; as outras duas checagens valem sempre.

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
  `FluxaCode.exe --integrate menu,command`, o mesmo código das Configurações; o desinstalador
  desliga os dois e mantém `%APPDATA%\FluxaCode` (config, extensões)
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
`cfx` vai para `~/.local/bin` e o editor entra no menu de aplicativos. A janela é o Chrome,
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
   versão, senão a rotina para.
3. *Actions → Release* monta o instalador do Windows e o pacote do Linux, confere cada um (o servidor empacotado responde, e só com a senha da janela;
   o `install.sh` instala o pacote) e deixa um **rascunho** de release com os arquivos, o
   `SHA256SUMS.txt` e, com o repositório público, um atestado de onde foram montados.
4. Antes de *Publish release*: baixe e instale; envie o instalador ao
   [VirusTotal](https://www.virustotal.com) e ponha o link nas notas (há um comentário lá dizendo
   onde). Os arquivos de uma release publicada nunca mudam: uma correção é uma versão nova.

*Actions → Release → Run workflow* faz a mesma montagem sem release — os arquivos ficam nos
artefatos da execução por 7 dias, para teste. As notas vêm de `.github/release-notes.md`.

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

## Estrutura

```
backend/           FastAPI: fs, busca, git, exec, terminal (PTY/ConPTY), mcp (as ferramentas das extensões para
                   os assistentes), spell (corretor), plugins (carrega as extensões), version (a release nova),
                   vault (o editor ligado ao cofre da empresa), guard (só a janela do editor fala com o servidor),
                   access (a entrada), remote e hands (os assistentes no servidor da empresa)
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

## Atalhos principais

Os atalhos da janela se trocam em **Configurações → Atalhos** (clique na tecla e pressione a combinação nova; a paleta de comandos mostra a tecla atual). Os do código (vários cursores, linhas, dobras) e `Ctrl+1…9` são fixos.

| Atalho | Ação |
|---|---|
| `Ctrl+P` / `Ctrl+Shift+P` | Ir para arquivo / paleta de comandos |
| `Ctrl+Shift+F` / `Ctrl+Shift+G` | Busca global / painel Git |
| `Ctrl+F` / `Ctrl+H` / `Ctrl+G` | Buscar / substituir / ir à linha no arquivo |
| `Ctrl+Shift+O` | Ir para símbolo (função, classe, título…) |
| `Ctrl+D` / `Ctrl+Shift+L` / `Ctrl+Alt+↑↓` | Vários cursores: próxima ocorrência / todas / linha acima e abaixo |
| `Alt+↑↓` / `Shift+Alt+↑↓` / `Ctrl+Shift+K` | Mover / copiar / apagar linhas |
| `Ctrl+Shift+[` / `Ctrl+Shift+]` | Dobrar / desdobrar o bloco |
| `Shift+Alt+F` | Formatar o documento |
| `Ctrl+S` / `Ctrl+Alt+S` | Salvar / salvar tudo |
| `Alt+W` / `Ctrl+Alt+←→` | Fechar aba / navegar entre abas |
| `Ctrl+\` / `Ctrl+1`, `Ctrl+2` | Dividir o editor / ir ao grupo |
| `` Ctrl+` `` / `` Ctrl+Shift+` `` / `F5` | Terminal integrado / nova sessão / executar o arquivo |
| `Ctrl+Alt+B` | Mostrar / esconder o painel do assistente |
| `Ctrl+Alt+N` | Novo arquivo |

## Licença

O Fluxa Code está sob a [Licença Apache 2.0](LICENSE) (veja também o [NOTICE](NOTICE)). O que ele leva
de terceiros — bibliotecas, fontes, o dicionário, os textos bíblicos — mantém a licença de cada um:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O Fluxa Enterprise não faz parte deste repositório.
