**Português** · [English](#english)

## Fluxa Code 1.1.2

**Atualize: esta versão corrige uma falha de segurança.** Um documento preparado por alguém mal-intencionado podia usar um link para agir no editor. Agora um arquivo do projeto nunca é tratado como parte do editor.

Se você usa a extensão **Leitura**, instale também a [Leitura 1.0.1](https://github.com/PerfecSys/fluxa-code-plugins/releases/tag/leitura-v1.0.1).

**Corrigido**

- **Ligado ao cofre da empresa, no Windows:** o editor podia mostrar um erro ou perder a ligação com o cofre quando duas partes dele usavam o mesmo arquivo ao mesmo tempo.
- **Terminal:** o atalho trocado para Ctrl + uma letra agora também fecha o terminal, e não só abre.
- **Git:** *Marcar resolvido* confere o arquivo no disco antes, para não aceitar um conflito que ainda está lá.

**Para atualizar,** instale por cima da versão que você tem: as configurações e as extensões continuam.

## Instalar

**Windows** — baixe `FluxaCode-Setup-{version}.exe` (abaixo, em *Assets*) e abra. Ele instala só para o seu usuário, sem pedir senha de administrador.

> **Apareceu "O Windows protegeu o computador"?** O Windows ainda pode mostrar esse aviso numa versão nova, até conhecê-la. Clique em **Mais informações**, veja se o editor é **PerfecSys LLC** e clique em **Executar assim mesmo**. Se o nome for outro, não abra o arquivo.

**Linux** — no terminal, sem `sudo`:

```sh
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
```

## Conferir o arquivo

O instalador foi montado pelo GitHub, a partir do código desta versão (`v{version}`), e não no computador de alguém. Para conferir que o arquivo que você baixou é exatamente esse:

- **Impressão digital (SHA-256):** no PowerShell, rode `Get-FileHash .\FluxaCode-Setup-{version}.exe` e compare com a lista abaixo. No Linux, rode `sha256sum -c SHA256SUMS.txt`.
- **Assinatura:** clique com o botão direito no instalador → **Propriedades → Assinaturas Digitais**. O nome é **PerfecSys LLC**.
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

### Fluxa Code 1.1.2

**Please update: this version fixes a security flaw.** A document prepared by someone with bad intentions could use a link to act on the editor. A project's file is now never treated as part of the editor.

If you use the **Reading** extension (Leitura), also install [Reading 1.0.1](https://github.com/PerfecSys/fluxa-code-plugins/releases/tag/leitura-v1.0.1).

**Fixed**

- **Connected to a company's vault, on Windows:** the editor could show an error or lose its connection to the vault when two parts of it used the same file at once.
- **Terminal:** a shortcut changed to Ctrl + a letter now closes the terminal too, instead of only opening it.
- **Git:** *Mark resolved* checks the file on disk first, so a conflict still there isn't accepted.

**To update,** install over the version you have: your settings and extensions stay.

### Install

**Windows** — download `FluxaCode-Setup-{version}.exe` (below, under *Assets*) and open it. It installs for your user only, without administrator rights.

> **"Windows protected your PC"?** Windows may still show it for a new version, until it knows it. Click **More info**, see that the publisher is **PerfecSys LLC**, then **Run anyway**. If it is another name, don't open the file.

**Linux** — in a terminal, without `sudo`:

```sh
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
```

**Checking the file:** the installer was built by GitHub from this version's code (`v{version}`), not on anyone's computer.

- **SHA-256:** in PowerShell, `Get-FileHash .\FluxaCode-Setup-{version}.exe`, against the list above. On Linux, `sha256sum -c SHA256SUMS.txt`.
- **Signature:** right-click the installer → **Properties → Digital Signatures**. The name is **PerfecSys LLC**.
- **Attestation:** with the [GitHub CLI](https://cli.github.com), `gh attestation verify FluxaCode-Setup-{version}.exe --repo PerfecSys/fluxa-code` confirms it came from this repository's code.

By itself, the editor goes out to the internet only to ask for a new version, which can be turned off. Everything else goes where you send it or, on a company's computer, where the company sets. See [Security](https://github.com/PerfecSys/fluxa-code#security) in the README. To report a vulnerability, see [SECURITY.md](https://github.com/PerfecSys/fluxa-code/blob/main/SECURITY.md).
