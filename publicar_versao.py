"""
Prepara uma versão nova do Hydra para publicar no GitHub.

1. Mude VERSAO no hydra.py (ex.: "1.1.0").
2. Rode:  py publicar_versao.py
3. No GitHub, crie uma "Release" com a tag v1.1.0 e anexe os dois arquivos
   que aparecem na pasta "publicar": hydra.zip e hydra.zip.sha256.

Quem já usa o Hydra recebe o aviso de versão nova na próxima vez que abrir.
"""

import hashlib
import os
import re
import zipfile

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQUIVOS = ["hydra.py", "interface.html"]


def main():
    texto = open(os.path.join(PASTA, "hydra.py"), encoding="utf-8").read()
    versao = re.search(r'^VERSAO = "([^"]+)"', texto, re.M).group(1)
    saida = os.path.join(PASTA, "publicar")
    os.makedirs(saida, exist_ok=True)
    caminho_zip = os.path.join(saida, "hydra.zip")
    with zipfile.ZipFile(caminho_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for nome in ARQUIVOS:
            z.write(os.path.join(PASTA, nome), nome)
    sha = hashlib.sha256(open(caminho_zip, "rb").read()).hexdigest()
    with open(caminho_zip + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{sha}  hydra.zip\n")
    print(f"Versão {versao} pronta na pasta 'publicar'.")
    print(f"No GitHub: Release com a tag v{versao}, anexando hydra.zip e hydra.zip.sha256.")
    print(f"SHA-256: {sha}")


if __name__ == "__main__":
    main()
