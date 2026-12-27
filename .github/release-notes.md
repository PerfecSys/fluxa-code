**Português** · [English](#english)

## Fluxa Code 1.1.4

**Reforços de segurança.** Se a sua versão é anterior à 1.1.2, atualize: ela corrigiu uma falha de segurança ([o que mudou nela](https://github.com/PerfecSys/fluxa-code/releases/tag/v1.1.2)).

**Mudou**

- **Instalar uma extensão de um `.zip`:** o editor recusa o pacote que tenta gravar fora da pasta da extensão, no Windows e no Linux.
- **Mensagens:** as do formatador de Python e as da abertura do editor, que só saíam em português, agora também saem em inglês.

**Para empresas que servem o editor pela rede**

- **Entrada com senha:** o tempo da resposta não diz mais se o nome digitado existe.

**Para quem escreve extensões:** um `.zip` com `:` ou `\` no nome de um arquivo é recusado. Use `/` entre as pastas.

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

### Fluxa Code 1.1.4

**Security hardening.** If your version is older than 1.1.2, please update: that one fixed a security flaw ([what changed in it](https://github.com/PerfecSys/fluxa-code/releases/tag/v1.1.2)).

**Changed**

- **Installing an extension from a `.zip`:** the editor refuses a package that tries to write outside the extension's folder, on Windows and on Linux.
- **Messages:** the Python formatter's and the ones shown when the editor starts, until now only in Portuguese, are in English too.

**For companies that serve the editor over the network**

- **Signing in with a password:** the time an answer takes no longer tells whether the name typed exists.

**For extension authors:** a `.zip` with `:` or `\` in a file's name is refused. Use `/` between folders.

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
