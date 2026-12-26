# Fluxa Code

*Read it in [English](README.md).*

Editor de código desktop, leve e local, para Windows e Linux. Assistente de IA: o seu **Claude Code** ou
o seu **Codex** (como no VS Code), ou um modelo local no **LM Studio**. Eles são extensões, como os
documentos, os bancos de dados e a Bíblia: o editor vem sem elas, e cada um instala as que quiser.

![O editor: a árvore, um arquivo Python, o terminal integrado e o painel do Claude Code](docs/screenshots/editor.png)

## Instalar

- **Windows**: baixe o `FluxaCode-Setup-<versão>.exe` da [última release](https://github.com/PerfecSys/fluxa-code/releases/latest) e rode. Ele instala só
  para você, sem administrador, e oferece o atalho na área de trabalho, o menu do Explorer e o comando
  `cfx`. Ele é assinado pela PerfecSys LLC. O Windows ainda pode avisar numa versão nova (*Mais
  informações → Executar assim mesmo*).
- **Linux**: `curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh`, sem `sudo`.
  Para desinstalar: `sh ~/.local/share/fluxa-code/current/install.sh --uninstall`.
- O `SHA256SUMS.txt` da release confere os arquivos baixados.

Para abrir uma pasta: o clique direito nela (*Abrir com o Fluxa Code*; no Windows 11, em *Mostrar mais
opções*) ou `cfx .` no terminal, como o `code .` do VS Code. Uma versão nova aparece na barra de status.

## Funcionalidades

- **Editor** (CodeMirror): ~25 linguagens, autocompletar, lint, **Formatar**, vários cursores, dobrar
  código, buscar e substituir, ir para símbolo, editor dividido e snippets.
- **Arquivos**: árvore com drag & drop, ir para arquivo (`Ctrl+P`) e busca no projeto (`Ctrl+Shift+F`).
  O que muda fora do editor aparece sozinho.
- **Git** (`Ctrl+Shift+G`): diff, commit, histórico, branches, stash, blame, clonar e merge com os
  **conflitos resolvidos no editor**.
- **Terminal integrado** (`` Ctrl+` ``): PowerShell em pastas Windows, bash **dentro do distro** em pastas
  WSL; várias sessões; **F5** executa o arquivo aberto.
- **WSL2**: abra projetos do Linux pelo exe, estilo VS Code Remote-WSL.
- **Imprimir** (`Ctrl+Alt+P`): o código com cores, o resultado de uma consulta ou o documento, também em PDF.
- **Configurações** (`Ctrl+,`): português ou inglês, tema claro/escuro/do sistema, cores, fonte, os
  **atalhos de teclado** e o aviso de versão nova.

## Extensões

As grátis estão nas [releases do fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins/releases), cada uma num `.zip`: baixe e instale em
*Configurações → Extensões → Instalar de um .zip*.

- **Claude Code** e **Codex**: o seu assistente, com o seu login e o seu plano. Cada edição e cada
  comando pedem licença no painel, com o **diff**.
- **LM Studio**: chat com o modelo carregado no LM Studio.
- **Documentos**: qualquer `.md` vira uma página de processador de texto; um **.docx** entra como
  documento editável e volta como .docx.
- **Leitura**: um modo de leitura para dislexia em qualquer `.md`, com leitura em voz alta.
- **Bancos de dados**: Oracle, PostgreSQL, MySQL/MariaDB, SQL Server e SQLite, com autocompletar e
  formatador de SQL.
- **Bíblia**: traduções abertas em português e inglês, o interlinear hebraico e grego com Strong e notas
  de estudo.

## Fluxa Enterprise

A parte para empresas, licenciada à parte, por contrato comercial, instalada como extensões:
**Relatórios** (impressos, em PDF, Excel, Word ou HTML), **Formulários** (telas de cadastro), **Painéis**
(BI: indicadores com meta, gráficos e tabelas, montados com o mouse), **o Portal** (um servidor com
login, em Docker, que é também a loja de extensões da empresa) e a conversão do **Oracle Forms e
Reports**. Numa empresa com ele, as extensões vêm do Portal, em *Configurações → Extensões →
Disponíveis*.

## Cofre da empresa

O editor se liga ao cofre de senhas da empresa (o Sear Steel), em *Configurações → Cofre*: as conexões
de banco dos seus grupos aparecem na aba *Bancos* sem a senha ficar neste computador, e os assistentes
de IA entram em cada uma com a conta que o administrador cadastrou para eles. O editor, ou só os
assistentes, podem rodar também no servidor da empresa. Como configurar: [Fluxa Code numa
empresa](docs/company.pt-BR.md).

## Segurança

O servidor do editor escuta só em `127.0.0.1` e só atende a janela do editor: uma senha sorteada a cada
abertura, endereçada a esta máquina e vinda da página do próprio editor (`backend/guard.py`). O editor
sozinho só vai à internet para perguntar ao GitHub por uma versão nova (*Configurações → Geral →
Atualizações* desliga). Seus arquivos, configurações e senhas das conexões ficam no seu computador.
Para avisar sobre uma falha, veja [SECURITY.md](SECURITY.md).

## Licença

O Fluxa Code está sob a [Licença Apache 2.0](LICENSE) (veja também o [NOTICE](NOTICE)). O que ele leva
de terceiros — bibliotecas, fontes, o dicionário, os textos bíblicos — mantém a licença de cada um:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O Fluxa Enterprise não faz parte deste repositório.
