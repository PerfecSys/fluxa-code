**Português** · [English](#english)

## Fluxa Code 1.1.3

**Reforços de segurança.** Se você ainda não tem a 1.1.2, atualize: ela corrigiu uma falha de segurança ([o que mudou nela](https://github.com/PerfecSys/fluxa-code/releases/tag/v1.1.2)).

**Mudou**

- **Páginas do editor:** só rodam os scripts do próprio editor e das extensões instaladas, e não abrem dentro de outro site.
- **Bibliotecas:** três foram atualizadas para versões sem falhas conhecidas.

**Para empresas que servem o editor pela rede**

- **Entrada com senha:** quem erra a senha várias vezes espera sozinho, sem deixar os outros de fora. Atrás de um proxy, configure antes o `FORWARDED_ALLOW_IPS` ([como fazer](https://github.com/PerfecSys/fluxa-code/blob/main/docs/company.pt-BR.md)).
- **Lista de rotas:** `/docs`, `/redoc` e `/openapi.json` não existem mais.

**Para quem escreve extensões:** a tela da extensão não pode usar `eval`, script escrito no HTML nem script de outro site ([as regras](https://github.com/PerfecSys/fluxa-code/blob/main/docs/development.pt-BR.md)).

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

### Fluxa Code 1.1.3

**Security hardening.** If you don't have 1.1.2 yet, please update: it fixed a security flaw ([what changed in it](https://github.com/PerfecSys/fluxa-code/releases/tag/v1.1.2)).

**Changed**

- **The editor's pages** run only the scripts of the editor and of the installed extensions, and don't open inside another site.
- **Libraries:** three were updated to versions with no known flaws.

**For companies that serve the editor over the network**

- **Signing in with a password:** whoever gets it wrong several times waits alone, without locking the others out. Behind a proxy, set `FORWARDED_ALLOW_IPS` first ([how to](https://github.com/PerfecSys/fluxa-code/blob/main/docs/company.md)).
- **List of routes:** `/docs`, `/redoc` and `/openapi.json` are gone.

**For extension authors:** an extension's page can't use `eval`, a script written in the HTML or a script from another site ([the rules](https://github.com/PerfecSys/fluxa-code/blob/main/docs/development.md)).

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
