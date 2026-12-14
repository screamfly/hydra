# Pengu Loader source

This directory is based on the official Pengu Loader repository:

- Repository: https://github.com/PenguLoader/PenguLoader
- Upstream tag: v1.1.6
- Upstream commit: 4d641f52bc5d70aac4c09dfa1fa7a043a9069aff

Hydra-specific changes are intentionally limited to:

- Hydra branding and links in the UI.
- The CLI commands used by Hydra: `--status`, `--set-league-path`, and `--restart-client`, plus `--silent`.
- Mirroring activation state to Hydra's `config.ini`: the path in `HYDRA_CONFIG_PATH`, else `%LOCALAPPDATA%\\Rose\\config.ini`.
- IFEO written through the registry API, as upstream's current loader does: v1.1.6 ran `cmd /C reg add`, which broke on `&` and `^` in the path. Activation compares the debugger's `core.dll` path rather than the exact value.

Hydra's Python integration invokes the executable; it does not write the registry itself.
