# Fluxa Code numa empresa

*Read it in [English](company.md).*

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

### Ligar com um clique

Nenhum arquivo precisa ser copiado para as máquinas. A página *Instalar no meu computador* do cofre tem um
botão que abre o editor por um link, `fluxa-code://ligar?cofre=<endereço do cofre>`, e o cofre diz onde
ficam os servidores da empresa (`backend/company.py`):

- **O link só leva o endereço do cofre**, e qualquer site pode fazer um igual: o editor mostra o endereço
  e pergunta antes de qualquer coisa. Com o sim, a conexão segue como em *Configurações → Cofre*, com o
  código e a senha. Um editor já ligado a outro cofre mostra os dois endereços. O link precisa da
  versão 1.1.0 ou mais nova; para as outras, a página dá o endereço para copiar.
- **Os servidores** vêm do cofre (`GET /api/editor/setup`): o Portal, de onde vêm as extensões, e o
  servidor em que os assistentes da pessoa rodam (abaixo). Esse servidor lê os arquivos da pasta aberta,
  por isso o editor mostra o endereço e só o usa depois do sim. Só valem endereços `https://`.
- **Quando o cofre indica outro servidor**, ou nenhum, o editor para os assistentes e pergunta de novo.
  *Agora não* deixa os assistentes nesta máquina até o editor ser aberto de novo. O sim vai embora com a
  conexão: ao conectar outra vez, ele pergunta outra vez.
- **Um certificado da autoridade da própria empresa** é aceito quando ela está entre as autoridades da
  máquina, como nos navegadores: as do Windows, ou os arquivos do sistema no Linux. Um servidor que tem a
  autoridade num arquivo diz isso em `CE_CA_FILE`. A versão 1.0.0 só aceitava as autoridades públicas.
- **Uma aprovação para todos**: o código aprovado uma vez no cofre basta. Para cada servidor, o editor pede
  ao cofre um bilhete, que vale um minuto, um uso e só aquele servidor. O servidor troca o bilhete no cofre
  com uma chave dele, que o administrador cria lá. A chave do cofre nunca sai do editor. Se o servidor ou o
  cofre é de antes dos bilhetes, ou se a empresa quer o código a cada abertura, a entrada é a de sempre.
- **As extensões do Portal** (`backend/plugin_sources.py`): uma vez, o editor mostra as que a pessoa pode
  ter, com as que o administrador do Portal recomenda já marcadas. Ela escolhe, e um botão abre o editor de
  novo com elas (`backend/restart.py`). Uma que apareça lá depois vira um aviso: nada se instala sozinho. A
  chave do Portal vale um dia, o editor a renova sozinho, e ela vai embora com a do cofre. Se a empresa não
  deixa a pessoa instalar extensões, o editor diz isso no lugar da lista.
- **O arquivo da máquina vem primeiro**: com um `managed.json` que define o cofre, um link para outro é
  recusado; com `"assistants"` nele (mesmo `""`), o que o cofre diz dos assistentes não vale.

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
- **O editor da própria pessoa entra com um bilhete** (*Os assistentes no servidor da empresa*, abaixo) quando
  o arquivo tem `"serviceKey"` em `"server"`, a chave criada no cofre para este servidor. O `"url"` é então o
  endereço inteiro desta pessoa, como está no cofre, com o caminho. Só este processo pode ler esse arquivo.
- **O endereço público** é o do proxy reverso com HTTPS, que precisa repassar o `Host` e os WebSockets;
  o editor escuta em HTTP atrás dele (`uvicorn main:app --host 0.0.0.0`, de `backend/`). Ponha em
  `FORWARDED_ALLOW_IPS` o endereço do proxy, como o editor o vê, e faça o proxy mandar o
  `X-Forwarded-For`: as senhas erradas passam a ser contadas por visitante, e ninguém deixa o dono de fora.
- **Os comandos dos assistentes** saem, por padrão, do mesmo usuário do editor, e alcançariam o que
  ele guarda — a chave do cofre inclusive. Num servidor, quem inicia os assistentes é outro usuário:
  `CE_ASSISTANT_RUN` é o comando que os lança (as extensões Claude Code e Codex o põem na frente do
  programa deles), e a pasta do editor fica só dele. A imagem do Fluxa Enterprise já vem assim.
- **O que ainda fica aberto**: a credencial do próprio assistente, que um comando dele lê; e nada
  impede copiar o que está na tela.

A imagem Docker pronta (editor, extensões, Claude Code e Codex) está no Fluxa Enterprise.

### Os assistentes no servidor da empresa

O caminho inverso: o editor fica na máquina da pessoa, com o projeto, e só os assistentes de IA rodam
no servidor da empresa (`backend/remote.py`). Quem diz qual é o servidor é o cofre (*Ligar com um clique*)
ou o arquivo da máquina:

```json
{"vault": "https://cofre.suaempresa.com.br", "assistants": "https://assistentes.suaempresa.com.br"}
```

- **A entrada**: quando o editor abre, ele entra sozinho nesse servidor, com um bilhete do cofre (*Ligar com
  um clique*). Quando não há bilhete, a pessoa entra do jeito que o servidor diz — pelo cofre, com um
  código que ela aprova lá, ou com usuário e senha do próprio servidor. A janela espera por
  isso; com o servidor fora do alcance, ela avisa e pergunta de novo. Quando é o cofre que indica o
  servidor, *Agora não* abre o editor com os assistentes nesta máquina. A sessão dura enquanto o editor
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
