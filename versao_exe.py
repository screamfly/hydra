"""Gera o versao_exe.txt com nome, versão e autor do Hydra.exe (usado pelo gerar_exe.bat).
Programas sem essas informações costumam ser vistos com mais desconfiança pelos antivírus."""
import os
import re

PASTA = os.path.dirname(os.path.abspath(__file__))
texto = open(os.path.join(PASTA, "hydra.py"), encoding="utf-8").read()
versao = re.search(r'^VERSAO = "([^"]+)"', texto, re.M).group(1)
n = [int(x) for x in re.findall(r"\d+", versao)[:3]] + [0]
n = (n + [0, 0, 0, 0])[:4]
t = ", ".join(map(str, n))
conteudo = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({t}), prodvers=({t}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604b0', [
      StringStruct('CompanyName', 'screamfly'),
      StringStruct('FileDescription', 'Hydra - companheiro de draft para League of Legends'),
      StringStruct('FileVersion', '{versao}'),
      StringStruct('InternalName', 'Hydra'),
      StringStruct('LegalCopyright', 'Codigo aberto: github.com/screamfly/hydra'),
      StringStruct('OriginalFilename', 'Hydra.exe'),
      StringStruct('ProductName', 'Hydra'),
      StringStruct('ProductVersion', '{versao}')])]),
    VarFileInfo([VarStruct('Translation', [1046, 1200])])
  ]
)
"""
open(os.path.join(PASTA, "versao_exe.txt"), "w", encoding="utf-8").write(conteudo)
print(f"versao_exe.txt pronto ({versao})")
