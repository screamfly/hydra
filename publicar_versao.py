"""
Prepara uma versão nova do Hydra para publicar no GitHub.

1. Mude VERSAO no hydra.py (ex.: "1.1.0").
2. Rode:  py publicar_versao.py
3. Rode o gerar_exe.bat antes, para incluir o Hydra-windows.zip (versão sem Python).
4. No GitHub, crie uma "Release" com a tag v1.1.0 e anexe os arquivos
   que aparecem na pasta "publicar".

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
    anexos = ["hydra.zip", "hydra.zip.sha256"]
    # versão para Windows: a pasta dist\Hydra (gerada pelo gerar_exe.bat), zipada
    for velho in ("Hydra.exe", "Hydra.exe.sha256"):
        if os.path.exists(os.path.join(saida, velho)):
            os.remove(os.path.join(saida, velho))
    pasta_exe = os.path.join(PASTA, "dist", "Hydra")
    if os.path.exists(os.path.join(pasta_exe, "Hydra.exe")):
        pessoais = {"config.json", "historico.json", "monos.json", "monos_cache.json", "riot_cache.json", "hydra.log",
                    "meus_matchups.json", "atualizar_hydra.bat"}
        caminho = os.path.join(saida, "Hydra-windows.zip")
        with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
            for raiz, pastas, arquivos in os.walk(pasta_exe):
                rel = os.path.relpath(raiz, pasta_exe)
                if rel == ".":
                    pastas[:] = [p for p in pastas if p not in ("backup", "_atualizacao")]
                for nome in arquivos:
                    if rel == "." and nome in pessoais:
                        continue        # dados de quem testou: nunca vão para o público
                    completo = os.path.join(raiz, nome)
                    z.write(completo, os.path.join("Hydra", os.path.relpath(completo, pasta_exe)))
        sha_w = hashlib.sha256(open(caminho, "rb").read()).hexdigest()
        with open(caminho + ".sha256", "w", encoding="utf-8") as f:
            f.write(f"{sha_w}  Hydra-windows.zip\n")
        anexos += ["Hydra-windows.zip", "Hydra-windows.zip.sha256"]
    else:
        print("Aviso: dist\\Hydra\\Hydra.exe não existe. Rode o gerar_exe.bat antes para incluir a versão Windows.")
    print(f"Versão {versao} pronta na pasta 'publicar'.")
    print(f"No GitHub: Release com a tag v{versao}, anexando: {', '.join(anexos)}")


if __name__ == "__main__":
    main()
