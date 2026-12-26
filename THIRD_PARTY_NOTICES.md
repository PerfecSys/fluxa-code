# Third-party notices

Fluxa Code is under the Apache License 2.0 (`LICENSE`). It carries the works below, each under
its own license. The license texts that come with them stay beside them in the repository and
in the packages.

## In the interface (frontend/)

| Component | Version | License | Where |
|---|---|---|---|
| [FluxaWay](https://github.com/skysegbr/FluxaWay) | 0.27.0 | MIT | `frontend/dist/` |
| [CodeMirror](https://codemirror.net/5/) | 5.65.18 | MIT | `frontend/assets/codemirror/` |
| [Prettier](https://prettier.io/) | 3.9.10 | MIT | `frontend/assets/prettier/` |
| [JSHint](https://jshint.com/) (with lodash inside) | — | MIT | `frontend/assets/jshint/` |
| [xterm.js](https://xtermjs.org/) and its fit addon | — | MIT | `frontend/assets/xterm/` |
| [Bootstrap Icons](https://icons.getbootstrap.com/) | 1.11.3 | MIT | `frontend/assets/fonts/` |
| [VERO](https://pt-br.libreoffice.org/projetos/vero/) pt-BR dictionary, by Raimundo Moura (npm `dictionary-pt` 4.0.0) | — | LGPL-3.0 / MPL-1.1 | `frontend/assets/dictionaries/pt-BR/` |

## Python packages

The app's dependencies (`pyproject.toml`) and theirs, as installed; the Windows exe and the
Linux package carry them.

| Package | Version | License |
|---|---|---|
| annotated-doc | 0.0.4 | MIT |
| annotated-types | 0.7.0 | MIT License |
| anyio | 4.16.0 | MIT |
| asn1crypto | 1.5.1 | MIT License |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| cffi | 2.1.1 | MIT-0 |
| click | 8.4.2 | BSD-3-Clause |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| et_xmlfile | 2.0.0 | MIT License |
| fastapi | 0.139.0 | MIT |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.8.0 | MIT |
| httpx | 0.28.1 | BSD License |
| idna | 3.18 | BSD-3-Clause |
| openpyxl | 3.1.5 | MIT License |
| oracledb | 26.0.1 | UPL-1.0 OR Apache-2.0 |
| pg8000 | 1.31.5 | BSD License |
| pycparser | 3.11 | BSD-3-Clause |
| pydantic | 2.13.4 | MIT |
| pydantic_core | 2.46.4 | MIT |
| pyflakes | 3.4.0 | MIT License |
| PyMySQL | 1.2.3 | MIT |
| pyOpenSSL | 26.4.0 | Apache Software License |
| python-dateutil | 2.9.0.post0 | BSD License, Apache Software License |
| python-dotenv | 1.2.2 | BSD-3-Clause |
| python-tds | 1.17.1 | MIT |
| PyYAML | 6.0.3 | MIT License |
| regex | 2026.12.6 | Apache-2.0 AND CNRI-Python |
| ruff | 0.17.2 | MIT |
| scramp | 1.4.17 | MIT No Attribution License (MIT-0) |
| six | 1.17.0 | MIT License |
| spylls | 0.1.7 | MIT License |
| sqlparse | 0.6.1 | BSD License |
| starlette | 1.3.1 | BSD-3-Clause |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.2 | MIT |
| uvicorn | 0.51.0 | BSD-3-Clause |
| uvloop | 0.22.1 | Apache Software License, MIT License |
| watchfiles | 1.2.0 | MIT License |
| websockets | 16.0 | BSD-3-Clause |

The Windows exe also carries the Python runtime (PSF License), pywinpty (MIT), pywebview
(BSD-3-Clause) with its Windows dependencies, and PyInstaller's bootloader (GPL-2.0 with an
exception that lets the bundled app be distributed under its own license).
