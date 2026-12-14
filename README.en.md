<div align="center">

<img src="./assets/icon.png" alt="Hydra" width="120" height="120">

# Hydra

**Every League of Legends skin, right from champion select.**

[![Download](https://img.shields.io/badge/Download-Windows-D7263D)](https://github.com/screamfly/hydra/releases/latest)
[![Discord](https://img.shields.io/badge/Discord-Hydra-D7263D?logo=discord&logoColor=white)](https://discord.gg/cNUWtFrAQe)
[![License](https://img.shields.io/badge/License-MIT-D7263D)](LICENSE)

[Português](README.md) · **English**

</div>

> [!WARNING]
> Riot Games does not allow custom skins that reproduce its real skins, which is what Hydra does. Using Hydra can get your account penalized, up to a ban. Use it at your own risk.

Hydra is a free, open-source skin changer. It sits in the system tray, adds its menus to the League client, and applies the skin you hover in champion select when the game loads. Only you see the skin (and your friends, with Party Mode). Gameplay doesn't change, so Hydra gives **no competitive advantage**.

Hydra is a fork of [Rose](https://github.com/Alban1911/Rose) by Alban and Florent, released under the MIT License.

## Features

- **Every skin, chroma and form**, picked straight from champion select
- **Custom mods**: skins, maps, fonts, announcers, interface, effects and more (`.fantome`, `.zip`, `.modpkg`)
- **Party Mode**: friends running Hydra see each other's skins in game
- **Random skin** and **Historic mode**
- **22 languages**, following your League client
- **Auto-update** from this repository's releases
- **No telemetry**: Hydra sends no data
- **Free**: if you paid for Hydra, you got scammed

## Install

1. Download and run the [**latest installer**](https://github.com/screamfly/hydra/releases/latest).
2. Start Hydra as administrator and hover a skin in champion select.

Needs Windows 10 or 11. Nothing else to install.

## FAQ

<details>
<summary><b>How does it work?</b></summary>

<br>

Hydra loads its plugins into the League client with [Pengu Loader](https://github.com/PenguLoader/PenguLoader). While you choose, it prepares your selection in the background. Just before the countdown ends, it takes the skin you hover and your mods and writes them into the game's files, in about a tenth of a second. When the game closes, it puts the original files back (or at its next start, if it was closed meanwhile). Nothing runs inside the game.

The moment your selection is taken is the **Injection Threshold**: 0.5 s before the end by default, 0.35 to 2 s in Settings. From then on the **Custom mods** button is greyed out and changes are ignored.

</details>

<details>
<summary><b>A mod I picked is missing in my game</b></summary>

<br>

Hydra needs a few seconds to fit a mod next to the others, mostly the first time a skin meets a new set of mods. If you change mods in the last moments of champion select, one can be left out of that game (the skin goes first). Make your choices a few seconds before the end. If it keeps happening on a slower PC, raise the **Injection Threshold**.

</details>

<details>
<summary><b>Hydra says some mods need a refresh</b></summary>

<br>

Each mod is fitted to the game's files when you add it. After a patch it has to be fitted again. Open **Manage custom mods** in Settings, then **Mods to refresh**, and click **Refresh all**.

</details>

<details>
<summary><b>Hydra doesn't show up in the client, or skins don't load</b></summary>

<br>

Open the **Troubleshooting** panel in Hydra's settings, or right-click the tray icon and choose **Diagnose Hydra startup**. See [docs/troubleshooting.md](docs/troubleshooting.md), and ask on [Discord](https://discord.gg/cNUWtFrAQe) if you're stuck.

</details>

<details>
<summary><b>Does Hydra collect data?</b></summary>

<br>

No. Telemetry is off (`ANALYTICS_ENABLED = False` and no `ANALYTICS_SERVER_URL` in `config.py`). Nothing is sent.

</details>

<details>
<summary><b>Why is there a <code>%LOCALAPPDATA%\Rose</code> folder?</b></summary>

<br>

That is where Hydra keeps its settings, skins and mods. The name stays `Rose` because the bundled Pengu Loader `core.dll` is a prebuilt binary that reads `%LOCALAPPDATA%\Rose\config.ini`. So don't run Hydra and the original Rose on the same PC. Once `core.dll` is rebuilt for the new name, change `DATA_DIR_NAME` in `utils/core/paths.py` and `MyDataDirName` in `installer.iss`.

</details>

## Build from source

Needs Windows 10/11, Python 3.11+ (CI uses 3.12), Visual Studio Build Tools with .NET desktop build tools, WPF and the .NET Framework 4.7.2 targeting pack, and Inno Setup 6 (installer only).

```powershell
git clone https://github.com/screamfly/hydra.git
cd hydra
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/build_pengu_loader.py
```

Run in development mode from an **elevated** terminal:

```powershell
python main.py --dev --verbose
```

Build and package:

| Command | Output |
| --- | --- |
| `python scripts/build_pyinstaller.py` | `dist/Hydra/` |
| `python scripts/build_all.py` | the above + `installer/Hydra_Setup_<version>.exe` |
| `python scripts/create_update_package.py` | `installer/update_package_<version>.zip` |

The build requires the gitignored `party/network/relay_config.py` with the Party Mode relay address:

```python
RELAY_URL = "wss://<your-relay>"
```

The relay lives in [`relay-worker/`](relay-worker) and runs as a Cloudflare Worker. More in [CONTRIBUTING.md](CONTRIBUTING.md).

## Publishing an update

The auto-updater reads the latest release of `GITHUB_REPO` (set in `config.py`).

1. Bump `APP_VERSION` in `config.py` and `MyAppVersion` in `installer.iss`.
2. Run `python scripts/build_all.py` and `python scripts/create_update_package.py`.
3. Create a GitHub release whose **tag equals the version** (for example `1.6.4`, no `v`) and attach `Hydra_Setup_<version>.exe` and `update_package_<version>.zip`.

## Credits

- [Rose](https://github.com/Alban1911/Rose) by Alban and Florent, the project Hydra is built on (MIT)
- [Pengu Loader](https://github.com/PenguLoader/PenguLoader), vendored and built with Hydra ([license](https://github.com/PenguLoader/PenguLoader/blob/main/LICENSE))
- [CommunityDragon](https://github.com/CommunityDragon/Data)

## License

[MIT](LICENSE). The original copyright notice of Alban and Florent must stay in all copies.

Hydra is not endorsed by or affiliated with Riot Games. Riot Games and all related properties are trademarks or registered trademarks of Riot Games, Inc. The developers are not responsible for any consequence of using it, including account suspensions or bans.
