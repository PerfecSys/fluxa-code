**Português** · [English](#english)

## Fluxa Code 1.1.0

Esta versão é, na maior parte, para quem usa o editor numa empresa: ligar o Fluxa Code ao cofre leva um clique, e uma aprovação só vale para tudo. Para quem o usa sozinho, nada muda no dia a dia.

**Para empresas**

- **Ligar com um clique:** a página *Instalar no meu computador* do Sear Steel abre o editor já com o endereço do cofre. O editor mostra o endereço e só se conecta depois do seu sim.
- **Os endereços vêm do cofre:** o Portal e o servidor dos assistentes de cada pessoa chegam sozinhos, sem copiar arquivo para cada computador. O editor mostra o servidor dos assistentes e pergunta antes de usá-lo, e pergunta de novo se ele mudar.
- **Uma aprovação só:** o editor aprovado no cofre entra no Portal e no servidor dos assistentes sem outra senha. A empresa pode pedir o código a cada abertura.
- **As extensões da empresa numa lista:** na primeira vez, o editor mostra as que você pode ter, com as recomendadas já marcadas, e um botão o abre de novo com elas.
- **Certificado da própria empresa:** o editor aceita os servidores cujo certificado vem de uma autoridade instalada no computador, como os navegadores.

Os quatro primeiros precisam do Sear Steel 1.5.0; o Portal e o servidor dos assistentes, do Fluxa Enterprise 1.3.0. Com versões mais antigas, tudo continua como na 1.0.0.

**Corrigido**

- As telas de entrada aparecem no idioma escolhido no editor, e não no do sistema.
- O texto, os campos e o botão das telas de entrada não ficam mais colados.

**Para atualizar,** instale por cima da versão que você tem: as configurações e as extensões continuam.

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

### Fluxa Code 1.1.0

This version is mostly for people who use the editor at a company: linking Fluxa Code to the vault takes one click, and a single approval covers everything. If you use it on your own, nothing changes day to day.

**For companies**

- **Linked with one click:** the *Install on my computer* page in Sear Steel opens the editor with the vault's address already in it. The editor shows the address and connects only after your yes.
- **The addresses come from the vault:** the Portal and each person's assistants' server arrive by themselves, with no file to copy to each computer. The editor shows the assistants' server and asks before using it, and asks again if it changes.
- **A single approval:** the editor approved in the vault enters the Portal and the assistants' server without another password. The company can ask for the code each time the editor opens.
- **The company's extensions in one list:** the first time, the editor shows the ones you may have, with the recommended ones already checked, and one button reopens it with them.
- **The company's own certificate:** the editor accepts servers whose certificate comes from an authority installed on the computer, as browsers do.

The first four need Sear Steel 1.5.0; the Portal and the assistants' server need Fluxa Enterprise 1.3.0. With older versions, everything stays as in 1.0.0.

**Fixed**

- The sign-in screens come in the language chosen in the editor, not the system's.
- The text, the fields and the button of the sign-in screens are no longer stuck together.

**To update,** install over the version you have: your settings and extensions stay.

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
