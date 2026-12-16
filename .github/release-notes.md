**Português** · [English](#english)

## Fluxa Code 1.0.0

A primeira versão pública do Fluxa Code: um editor de código leve, que roda no seu computador, com Git, terminal e os assistentes de IA que você já usa. Código aberto, sob a licença Apache 2.0.

**No editor**

- **Código:** destaque para cerca de 25 linguagens, autocompletar, erros marcados enquanto você digita, *Formatar* (`Shift+Alt+F`), vários cursores, dobrar código, buscar e substituir, *Ir para símbolo* (`Ctrl+Shift+O`) e editor dividido.
- **Projeto:** árvore de arquivos com arrastar e soltar, *Abrir rápido* (`Ctrl+P`) e busca no projeto (`Ctrl+Shift+F`), que deixa de fora o que o git ignora e lê também arquivos em Windows-1252, como os CSV do Excel.
- **Git** (`Ctrl+Shift+G`): diff, commit, histórico, branches, stash, blame e conflitos de merge resolvidos no próprio editor.
- **Terminal integrado** (`` Ctrl+` ``): várias sessões, cada uma com o seu shell, e `F5` roda o arquivo aberto.
- **WSL:** no Windows, abre projetos do Linux, como o Remote-WSL do VS Code.
- **O que muda fora do editor:** a árvore e o Git se atualizam sozinhos, e um arquivo que você está editando pergunta antes de trocar o seu texto.
- **Configurações:** português ou inglês, tema claro ou escuro, cor de destaque, atalhos de teclado e aviso de versão nova.

**Extensões** (grátis, cada uma instalada à parte)

O editor vem sem nenhuma. Baixe o `.zip` das que quiser na [página das extensões](https://github.com/PerfecSys/fluxa-code-plugins/releases) e abra em *Configurações → Extensões → Instalar de um .zip*.

- **Claude Code** e **Codex:** o seu assistente, com o seu login e o seu plano, num painel ao lado do código. Cada edição e cada comando pedem licença, com o diff.
- **LM Studio:** conversa com um modelo que roda no seu computador.
- **Bancos de dados:** Oracle, PostgreSQL, MySQL/MariaDB, SQL Server e SQLite, com autocompletar de tabelas e colunas.
- **Documentos:** qualquer `.md` vira uma página de processador de texto, e um `.docx` abre e volta como `.docx`.
- **Leitura:** um modo de leitura para dislexia, com leitura em voz alta.
- **Bíblia:** traduções abertas em português e inglês, o interlinear hebraico e grego, referências cruzadas e notas de estudo.

**Para empresas** (opcional: nada disso se liga sozinho)

- **Cofre:** em *Configurações → Cofre*, o editor se liga ao Sear Steel e recebe as conexões de banco de cada pessoa, sem que ela digite a senha do cofre no editor.
- **Regras da empresa:** quais extensões podem ser usadas, se o terminal fica aberto e o que não pode ir numa mensagem a um assistente, como CPF, cartão, chaves e o que a empresa definir.
- **Skills da empresa:** as instruções que ela escreve no cofre chegam ao assistente.
- **Extensões da empresa:** em *Extensões → Disponíveis*, cada pessoa instala o que o Portal da empresa oferece.
- **Assistente no servidor da empresa:** ele roda lá, e o projeto continua no computador da pessoa. Para editar um arquivo ou rodar um comando que muda algo, ele pede licença a ela. Enquanto o servidor não responde, a janela mostra que está esperando.

## Instalar

**Windows** — baixe `FluxaCode-Setup-{version}.exe` (abaixo, em *Assets*) e abra. Ele instala só para o seu usuário, sem pedir senha de administrador.

> **Apareceu "O Windows protegeu o computador"?** É o aviso que o Windows mostra para todo programa que ele ainda não conhece. Clique em **Mais informações → Executar assim mesmo**. Se quiser, antes confira o arquivo como explicado abaixo.

> **O Controle Inteligente de Aplicativos bloqueou o programa?** Esse bloqueio é outro e não tem "Executar assim mesmo". Ele aparece em alguns computadores com Windows 11, para programas sem assinatura digital, como este instalador e o próprio Fluxa Code. O Windows não deixa liberar um programa só: a saída que a Microsoft indica é desligar o recurso. Abra a **Segurança do Windows**, procure **Controle Inteligente de Aplicativos** e desligue-o. Com o Windows atualizado, dá para religar depois no mesmo lugar; num Windows sem as atualizações recentes, depois de desligado ele só volta reinstalando o Windows. Veja [a explicação da Microsoft](https://support.microsoft.com/pt-br/topic/o-que-%C3%A9-o-controle-inteligente-de-aplicativos-285ea03d-fa88-4d56-882e-6698afdb7003).

**Linux** — no terminal, sem `sudo`:

```sh
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
```

## Conferir o arquivo

O instalador foi montado pelo GitHub, a partir do código desta versão (`v{version}`), e não no computador de alguém. Para conferir que o arquivo que você baixou é exatamente esse:

- **Impressão digital (SHA-256):** no PowerShell, rode `Get-FileHash .\FluxaCode-Setup-{version}.exe` e compare com a lista abaixo. No Linux, rode `sha256sum -c SHA256SUMS.txt`.
- **Atestado de origem:** com o [GitHub CLI](https://cli.github.com), rode `gh attestation verify FluxaCode-Setup-{version}.exe --repo PerfecSys/fluxa-code`. Ele confirma que o arquivo saiu do código deste repositório.
<!-- Antes de publicar: envie o instalador a https://www.virustotal.com e troque este comentário por
- **Antivírus:** [análise no VirusTotal](<link>)
-->

```
{sha256}
```

Por conta própria, o editor só sai para a internet para perguntar por uma versão nova, o que pode ser desligado. O resto vai aonde você mandar ou, num computador da empresa, aonde ela configurar. Veja a seção [Segurança](https://github.com/PerfecSys/fluxa-code/blob/main/README.pt-BR.md#segurança) do README. Para avisar sobre uma falha, veja [SECURITY.md](https://github.com/PerfecSys/fluxa-code/blob/main/SECURITY.md).

---

## English

### Fluxa Code 1.0.0

The first public version of Fluxa Code: a light code editor that runs on your computer, with Git, a terminal and the AI assistants you already use. Open source, under the Apache 2.0 license.

**In the editor**

- **Code:** highlighting for about 25 languages, autocomplete, errors marked as you type, *Format* (`Shift+Alt+F`), multiple cursors, code folding, find and replace, *Go to symbol* (`Ctrl+Shift+O`) and a split editor.
- **Project:** a file tree with drag and drop, *Quick open* (`Ctrl+P`) and search in the project (`Ctrl+Shift+F`), which leaves out what git ignores and also reads files in Windows-1252, like Excel's CSV files.
- **Git** (`Ctrl+Shift+G`): diff, commit, history, branches, stash, blame and merge conflicts resolved in the editor itself.
- **Integrated terminal** (`` Ctrl+` ``): several sessions, each with its own shell, and `F5` runs the open file.
- **WSL:** on Windows, it opens Linux projects, like VS Code's Remote-WSL.
- **What changes outside the editor:** the tree and Git update by themselves, and a file you are editing asks before replacing your text.
- **Settings:** Portuguese or English, light or dark theme, accent colour, keyboard shortcuts and a new-version notice.

**Extensions** (free, each one installed separately)

The editor comes with none. Download the `.zip` of the ones you want from the [extensions page](https://github.com/PerfecSys/fluxa-code-plugins/releases) and open it in *Settings → Extensions → Install from a .zip*.

- **Claude Code** and **Codex:** your assistant, with your sign-in and your plan, in a panel beside the code. Each edit and each command asks for your permission, with the diff.
- **LM Studio:** chat with a model that runs on your computer.
- **Databases:** Oracle, PostgreSQL, MySQL/MariaDB, SQL Server and SQLite, with autocomplete of tables and columns.
- **Documents:** any `.md` becomes a word-processor page, and a `.docx` opens and goes back as a `.docx`.
- **Reading:** a reading mode for dyslexia, with reading aloud.
- **Bible:** open translations in Portuguese and English, the Hebrew and Greek interlinear, cross references and study notes.

**For companies** (optional: none of it turns itself on)

- **Vault:** in *Settings → Vault*, the editor connects to Sear Steel and gets each person's database connections, without the vault's password ever being typed in the editor.
- **The company's rules:** which extensions may be used, whether the terminal is open, and what can't go in a message to an assistant, such as tax IDs, card numbers, keys and whatever the company defines.
- **The company's skills:** the instructions it writes in the vault reach the assistant.
- **The company's extensions:** in *Extensions → Available*, each person installs what the company's Portal offers.
- **Assistant on the company's server:** it runs there, and the project stays on the person's computer. To edit a file or run a command that changes something, it asks for that person's permission. While the server doesn't answer, the window shows it is waiting.

### Install

**Windows** — download `FluxaCode-Setup-{version}.exe` (below, under *Assets*) and open it. It installs for your user only, without administrator rights.

> **"Windows protected your PC"?** Windows shows it for every program it doesn't know yet. Click **More info → Run anyway**. If you like, check the file first, as below.

> **Blocked by Smart App Control?** That block is a different one, with no "Run anyway". Some Windows 11 PCs show it for programs without a digital signature, such as this installer and Fluxa Code itself. Windows can't let one program through: Microsoft's way out is to turn the feature off, in **Windows Security → App & browser control → Smart App Control settings → Off**. With Windows up to date, it can be turned back on there later; on a Windows without the recent updates, once off it only comes back by reinstalling Windows. See [Microsoft's explanation](https://support.microsoft.com/en-us/topic/what-is-smart-app-control-285ea03d-fa88-4d56-882e-6698afdb7003).

**Linux** — in a terminal, without `sudo`:

```sh
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
```

**Checking the file:** the installer was built by GitHub from this version's code (`v{version}`), not on anyone's computer.

- **SHA-256:** in PowerShell, `Get-FileHash .\FluxaCode-Setup-{version}.exe`, against the list above. On Linux, `sha256sum -c SHA256SUMS.txt`.
- **Attestation:** with the [GitHub CLI](https://cli.github.com), `gh attestation verify FluxaCode-Setup-{version}.exe --repo PerfecSys/fluxa-code` confirms it came from this repository's code.

By itself, the editor goes out to the internet only to ask for a new version, which can be turned off. Everything else goes where you send it or, on a company's computer, where the company sets. See [Security](https://github.com/PerfecSys/fluxa-code#security) in the README. To report a vulnerability, see [SECURITY.md](https://github.com/PerfecSys/fluxa-code/blob/main/SECURITY.md).
