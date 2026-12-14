<div align="center">

<img src="./assets/icon.png" alt="Hydra" width="120" height="120">

# Hydra

**Todas as skins do League of Legends, direto da seleção de campeões.**

[![Download](https://img.shields.io/badge/Download-Windows-D7263D)](https://github.com/screamfly/hydra/releases/latest)
[![Discord](https://img.shields.io/badge/Discord-Hydra-D7263D?logo=discord&logoColor=white)](https://discord.gg/cNUWtFrAQe)
[![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-D7263D)](LICENSE)

**Português** · [English](README.en.md)

</div>

> [!WARNING]
> A Riot Games não permite skins customizadas que reproduzem skins reais, que é o que o Hydra faz. Usar o Hydra pode levar a punições na conta, incluindo banimento. Use por sua conta e risco.

O Hydra é um skin changer gratuito e de código aberto. Ele fica na bandeja do sistema, adiciona os próprios menus ao client do League e aplica a skin que você deixa selecionada na seleção de campeões quando a partida carrega. Só você vê a skin (e seus amigos, com o Party Mode). A jogabilidade não muda, então o Hydra **não dá vantagem competitiva**.

O Hydra é um fork do [Rose](https://github.com/Alban1911/Rose), de Alban e Florent, distribuído sob a licença MIT.

## Recursos

- **Todas as skins, chromas e formas**, escolhidas na própria seleção de campeões
- **Mods customizados**: skins, mapas, fontes, narradores, interface, efeitos e mais (`.fantome`, `.zip`, `.modpkg`)
- **Party Mode**: amigos que usam o Hydra veem as skins uns dos outros na partida
- **Skin aleatória** e **modo Histórico**
- **22 idiomas**, seguindo o idioma do seu client
- **Atualização automática** pelas releases deste repositório
- **Sem telemetria**: o Hydra não envia nenhum dado
- **Gratuito**: se você pagou pelo Hydra, foi golpe

## Instalação

1. Baixe e rode o [**instalador mais recente**](https://github.com/screamfly/hydra/releases/latest).
2. Abra o Hydra como administrador e passe o mouse sobre uma skin na seleção de campeões.

Requer Windows 10 ou 11. Não é preciso instalar mais nada.

## Perguntas frequentes

<details>
<summary><b>Como funciona?</b></summary>

<br>

O Hydra carrega seus plugins no client do League com o [Pengu Loader](https://github.com/PenguLoader/PenguLoader). Enquanto você escolhe, ele prepara a seleção em segundo plano. Pouco antes do fim do contador, ele pega a skin selecionada e seus mods e os grava nos arquivos do jogo, em cerca de um décimo de segundo. Quando a partida termina, ele devolve os arquivos originais (ou na próxima vez que abrir, se tiver sido fechado antes). Nada roda dentro do jogo.

O momento em que a seleção é capturada é o **Injection Threshold**: 0,5 s antes do fim por padrão, ajustável entre 0,35 e 2 s nas configurações. A partir dele, o botão **Custom mods** fica desativado e mudanças são ignoradas.

</details>

<details>
<summary><b>Um mod que escolhi não apareceu na partida</b></summary>

<br>

O Hydra precisa de alguns segundos para encaixar um mod junto dos outros, principalmente na primeira vez que uma skin encontra uma nova combinação de mods. Se você mexer nos mods nos últimos instantes da seleção, um deles pode ficar de fora daquela partida (a skin tem prioridade). Escolha alguns segundos antes do fim. Se acontecer sempre num PC mais lento, aumente o **Injection Threshold**.

</details>

<details>
<summary><b>O Hydra diz que alguns mods precisam de refresh</b></summary>

<br>

Cada mod é ajustado aos arquivos do jogo quando é adicionado. Depois de um patch, ele precisa ser ajustado de novo. Abra **Manage custom mods** nas configurações, depois **Mods to refresh**, e clique em **Refresh all**.

</details>

<details>
<summary><b>O Hydra não aparece no client ou as skins não carregam</b></summary>

<br>

Abra o painel **Troubleshooting** nas configurações do Hydra, ou clique com o botão direito no ícone da bandeja e escolha **Diagnose Hydra startup**. O guia completo está em [docs/troubleshooting.md](docs/troubleshooting.md). Se continuar travado, pergunte no [Discord](https://discord.gg/cNUWtFrAQe).

</details>

<details>
<summary><b>O Hydra coleta dados?</b></summary>

<br>

Não. A telemetria vem desligada (`ANALYTICS_ENABLED = False` e sem `ANALYTICS_SERVER_URL` em `config.py`). Nada é enviado.

</details>

<details>
<summary><b>Por que existe uma pasta <code>%LOCALAPPDATA%\Rose</code>?</b></summary>

<br>

É onde o Hydra guarda configurações, skins e mods. O nome continua `Rose` porque o `core.dll` do Pengu Loader que vem no projeto é um binário pré-compilado que lê `%LOCALAPPDATA%\Rose\config.ini`. Por isso, não use o Hydra e o Rose original no mesmo computador. Quando o `core.dll` for recompilado com o novo nome, basta mudar `DATA_DIR_NAME` em `utils/core/paths.py` e `MyDataDirName` em `installer.iss`.

</details>

## Compilar a partir do código

Requisitos: Windows 10/11, Python 3.11+ (o CI usa 3.12), Visual Studio Build Tools com as ferramentas de desktop .NET, WPF e o targeting pack do .NET Framework 4.7.2, e o Inno Setup 6 (só para o instalador).

```powershell
git clone https://github.com/screamfly/hydra.git
cd hydra
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/build_pengu_loader.py
```

Para rodar em modo de desenvolvimento, use um terminal **como administrador**:

```powershell
python main.py --dev --verbose
```

Para gerar o build e o instalador:

| Comando | Saída |
| --- | --- |
| `python scripts/build_pyinstaller.py` | `dist/Hydra/` |
| `python scripts/build_all.py` | o build acima + `installer/Hydra_Setup_<versão>.exe` |
| `python scripts/create_update_package.py` | `installer/update_package_<versão>.zip` |

O build exige `party/network/relay_config.py` (ignorado pelo git) com o endereço do relay do Party Mode:

```python
RELAY_URL = "wss://<seu-relay>"
```

O relay fica em [`relay-worker/`](relay-worker) e roda como Cloudflare Worker. Mais detalhes em [CONTRIBUTING.md](CONTRIBUTING.md).

## Publicar uma atualização

O atualizador automático lê a release mais recente de `GITHUB_REPO` (definido em `config.py`).

1. Aumente `APP_VERSION` em `config.py` e `MyAppVersion` em `installer.iss`.
2. Rode `python scripts/build_all.py` e `python scripts/create_update_package.py`.
3. Crie uma release no GitHub com a **tag igual à versão** (por exemplo `1.6.4`, sem `v`) e anexe `Hydra_Setup_<versão>.exe` e `update_package_<versão>.zip`.

## Créditos

- [Rose](https://github.com/Alban1911/Rose), de Alban e Florent, projeto em que o Hydra é baseado (MIT)
- [Pengu Loader](https://github.com/PenguLoader/PenguLoader), incluído e compilado junto com o Hydra ([licença](https://github.com/PenguLoader/PenguLoader/blob/main/LICENSE))
- [CommunityDragon](https://github.com/CommunityDragon/Data)

## Licença

[MIT](LICENSE). O aviso de copyright original de Alban e Florent precisa continuar em todas as cópias.

O Hydra não é endossado nem afiliado à Riot Games. Riot Games e todas as propriedades relacionadas são marcas comerciais ou registradas da Riot Games, Inc. Os desenvolvedores não se responsabilizam por nenhuma consequência do uso, incluindo suspensões ou banimentos de conta.
