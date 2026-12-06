"""
Hydra — lê a seleção de campeões e sugere ban, pick, build e runas.

Lê o cliente do League pela API local (LCU), que só existe no seu PC
enquanto o cliente está aberto. Não lê a memória do jogo nem faz nada
automático: só lê e mostra. As imagens (campeões, splash, itens, runas)
também vêm do próprio cliente.

Arquivos (deixe os três na mesma pasta):
  hydra.py             este programa
  interface.html       a tela
  meus_matchups.json   suas recomendações (recarrega sozinho ao salvar)
O programa cria sozinho: config.json, historico.json, monos.json,
monos_cache.json e hydra.log.

Como rodar (Windows, Python 3.9+):
  py -m pip install pywebview      (só na primeira vez)
  py hydra.py
"""

import base64
import json
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request

try:
    import webview
except ImportError:
    print("Falta instalar a biblioteca da janela. Rode:\n\n    pip install pywebview\n")
    input("Enter para sair...")
    sys.exit(1)

VERSAO = "1.0.0"
# Repositório no GitHub de onde vêm as atualizações, no formato "usuario/repositorio".
# Também dá para definir em config.json, na chave "repositorio".
REPOSITORIO = "screamfly/hydra"

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_MATCHUPS = os.path.join(PASTA, "meus_matchups.json")
ARQ_INTERFACE = os.path.join(PASTA, "interface.html")
ARQ_CONFIG = os.path.join(PASTA, "config.json")
ARQ_HISTORICO = os.path.join(PASTA, "historico.json")
ARQ_MONOS = os.path.join(PASTA, "monos.json")
ARQ_MONOS_CACHE = os.path.join(PASTA, "monos_cache.json")

CONFIG_PADRAO = {
    "aceitar_automatico": True,
    # Ao travar o campeão, cria a página de runas e o conjunto de itens
    # "Hydra" no cliente com o que está no meus_matchups.json.
    "importar_runas": True,
    "importar_itens": True,
    # Espera esses segundos antes de aceitar, para dar tempo de você
    # recusar se quiser. A fila dá uns 10 segundos para responder.
    "atraso_segundos": 2,
    # De onde vem a build importada: "minha" (meus_matchups.json) ou
    # "monos" (calculada das partidas dos monos que você cadastrou).
    "fonte_build": "minha",
    # Ajusta a build ao dano do time inimigo (item de defesa como 3º item)
    "build_adaptativa": True,
    # Janela do Hydra grudada na lateral do cliente do LoL
    "encaixar": True,
    # Visual Hydra (ícone, fundo e status) e o que você usava antes
    "visual_ativo": False,
    "visual_original": None,
    "historico_importado": False,
}

# Chaves que a tela pode mudar pelo painel de configurações
CONFIG_EDITAVEL = {"aceitar_automatico", "importar_runas", "importar_itens",
                   "atraso_segundos", "fonte_build", "build_adaptativa", "encaixar"}


def ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return padrao


def salvar_json(caminho, dados):
    try:
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
    except OSError as e:
        registrar(f"Não consegui salvar {caminho}: {e}")


ARQ_LOG = os.path.join(PASTA, "hydra.log")


def registrar(texto):
    """Anota no hydra.log o que aconteceu, para conferir depois."""
    try:
        with open(ARQ_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d/%m %H:%M:%S')}  {texto}\n")
    except OSError:
        pass


def ler_config():
    cfg = dict(CONFIG_PADRAO)
    try:
        with open(ARQ_CONFIG, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, json.JSONDecodeError):
        pass
    return cfg


def salvar_config(cfg):
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

# Usados só se não der para ler a porta pelo processo do cliente.
CAMINHOS_LOCKFILE = [
    r"C:\Riot Games\League of Legends\lockfile",
    r"D:\Riot Games\League of Legends\lockfile",
]

# O cliente usa um certificado próprio em 127.0.0.1, por isso a
# verificação é desligada SÓ para essas chamadas locais.
SSL_LOCAL = ssl.create_default_context()
SSL_LOCAL.check_hostname = False
SSL_LOCAL.verify_mode = ssl.CERT_NONE


def normalizar(nome):
    return re.sub(r"[^a-z0-9]", "", (nome or "").lower())


def como_lista(valor):
    """Aceita lista ou texto separado por vírgula."""
    if not valor:
        return []
    if isinstance(valor, list):
        return [str(v).strip() for v in valor if str(v).strip()]
    return [v.strip() for v in str(valor).split(",") if v.strip()]


# ---------------------------------------------------------------- cliente

def achar_credenciais():
    """Devolve (porta, senha) da API local, ou None se o cliente estiver fechado."""
    try:
        cmd = ("(Get-CimInstance Win32_Process -Filter \"name='LeagueClientUx.exe'\")"
               ".CommandLine")
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True, text=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        porta = re.search(r"--app-port=(\d+)", saida)
        senha = re.search(r"--remoting-auth-token=([\w-]+)", saida)
        if porta and senha:
            return porta.group(1), senha.group(1)
    except Exception:
        pass
    for caminho in CAMINHOS_LOCKFILE:
        if os.path.exists(caminho):
            # formato: nome:pid:porta:senha:protocolo
            partes = open(caminho, encoding="utf-8").read().split(":")
            if len(partes) >= 4:
                return partes[2], partes[3]
    return None


class ClienteLoL:
    def __init__(self):
        self.cred = None
        self.trava = threading.Lock()
        self._limpar_catalogos()

    def _limpar_catalogos(self):
        self.campeoes = {}   # id -> nome
        self.ids = {}        # nome normalizado -> id
        self.itens = None    # nome normalizado -> ícone
        self.runas = None    # nome normalizado -> ícone
        self._ids_itens = None
        self._ids_runas = None
        self._estilos = None
        self._por_id = {}
        self._perfis = {}

    def conectado(self):
        if not self.cred:
            self.cred = achar_credenciais()
            self._limpar_catalogos()
        return self.cred is not None

    def bruto(self, caminho):
        """GET na API local. None = não existe agora (ex.: fora da seleção)."""
        cred = self.cred
        if not cred:
            raise ConnectionError
        porta, senha = cred
        auth = base64.b64encode(f"riot:{senha}".encode()).decode()
        req = urllib.request.Request(f"https://127.0.0.1:{porta}{caminho}",
                                     headers={"Authorization": f"Basic {auth}"})
        try:
            with urllib.request.urlopen(req, context=SSL_LOCAL, timeout=4) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError:
            return None, ""
        except (urllib.error.URLError, OSError):
            self.cred = None  # cliente fechou ou reiniciou
            raise ConnectionError

    def get(self, caminho):
        dados, _ = self.bruto(caminho)
        return json.loads(dados.decode("utf-8")) if dados else None

    def enviar(self, metodo, caminho, corpo=None):
        """POST/PUT/DELETE. Devolve (deu_certo, resposta_em_texto)."""
        cred = self.cred
        if not cred:
            raise ConnectionError
        porta, senha = cred
        auth = base64.b64encode(f"riot:{senha}".encode()).decode()
        dados = json.dumps(corpo).encode("utf-8") if corpo is not None else b""
        req = urllib.request.Request(
            f"https://127.0.0.1:{porta}{caminho}", data=dados, method=metodo,
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, context=SSL_LOCAL, timeout=5) as r:
                return True, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return False, f"{e.code} {e.read().decode('utf-8', 'replace')[:300]}"
        except (urllib.error.URLError, OSError):
            self.cred = None
            raise ConnectionError

    def post(self, caminho):
        """POST sem corpo. Devolve True se o cliente aceitou o pedido."""
        return self.enviar("POST", caminho)[0]

    # ---- ids de itens e runas (para importar no cliente)

    def _ids_por_nome(self, caminho):
        mapa = {}
        for x in self.get(caminho) or []:
            chave = normalizar(x.get("name"))
            if chave and x.get("id") is not None and chave not in mapa:
                mapa[chave] = x["id"]
        return mapa

    def id_item(self, nome):
        with self.trava:
            if getattr(self, "_ids_itens", None) is None:
                self._ids_itens = self._ids_por_nome("/lol-game-data/assets/v1/items.json")
        return self._ids_itens.get(normalizar(nome))

    def id_runa(self, nome):
        with self.trava:
            if getattr(self, "_ids_runas", None) is None:
                self._ids_runas = self._ids_por_nome("/lol-game-data/assets/v1/perks.json")
        return self._ids_runas.get(normalizar(nome))

    def por_id(self, tipo, ident):
        """{"nome", "icone"} de um item, runa ou feitiço pelo id."""
        caminhos = {"item": "/lol-game-data/assets/v1/items.json",
                    "runa": "/lol-game-data/assets/v1/perks.json",
                    "feitico": "/lol-game-data/assets/v1/summoner-spells.json"}
        with self.trava:
            cache = self.__dict__.setdefault("_por_id", {})
            if tipo not in cache:
                cache[tipo] = {x.get("id"): x for x in (self.get(caminhos[tipo]) or [])}
        x = cache[tipo].get(ident) or {}
        return {"id": ident, "nome": x.get("name") or str(ident), "icone": x.get("iconPath")}

    def item_completo(self, ident):
        """Item final (não vira outro item) e não é consumível/sentinela."""
        with self.trava:
            cache = self.__dict__.setdefault("_por_id", {})
            if "item" not in cache:
                cache["item"] = {x.get("id"): x for x in
                                 (self.get("/lol-game-data/assets/v1/items.json") or [])}
        x = cache["item"].get(ident)
        if not x:
            return False
        return (not x.get("to")) and (x.get("priceTotal") or 0) >= 900

    def estilos_runas(self):
        """Árvores de runas: [{id, slots: [{type, perks: [ids]}]}]."""
        with self.trava:
            if getattr(self, "_estilos", None) is None:
                dados = self.get("/lol-game-data/assets/v1/perkstyles.json") or {}
                self._estilos = dados.get("styles", []) if isinstance(dados, dict) else []
        return self._estilos

    # ---- catálogos (nomes vêm no idioma do seu cliente)

    def _campeoes(self):
        with self.trava:
            if not self.campeoes:
                for c in self.get("/lol-game-data/assets/v1/champion-summary.json") or []:
                    if c.get("id", -1) > 0:
                        self.campeoes[c["id"]] = c["name"]
                        self.ids[normalizar(c["name"])] = c["id"]
                        self.ids[normalizar(c.get("alias"))] = c["id"]

    def nome(self, champ_id):
        if not champ_id:
            return None
        self._campeoes()
        return self.campeoes.get(champ_id, f"#{champ_id}")

    def id_campeao(self, nome):
        self._campeoes()
        return self.ids.get(normalizar(nome))

    def icone_campeao(self, nome):
        cid = self.id_campeao(nome)
        return f"/lol-game-data/assets/v1/champion-icons/{cid}.png" if cid else None

    def splash(self, nome):
        cid = self.id_campeao(nome)
        return (f"/lol-game-data/assets/v1/champion-splashes/{cid}/{cid}000.jpg"
                if cid else None)

    def _catalogo(self, caminho):
        mapa = {}
        for x in self.get(caminho) or []:
            chave = normalizar(x.get("name"))
            if chave and x.get("iconPath") and chave not in mapa:
                mapa[chave] = x["iconPath"]
        return mapa

    def icone_item(self, nome):
        with self.trava:
            if self.itens is None:
                self.itens = self._catalogo("/lol-game-data/assets/v1/items.json")
        return self.itens.get(normalizar(nome))

    def icone_runa(self, nome):
        with self.trava:
            if self.runas is None:
                self.runas = self._catalogo("/lol-game-data/assets/v1/perks.json")
        return self.runas.get(normalizar(nome))


# ---------------------------------------------------------------- dados

class Matchups:
    def __init__(self):
        self.mtime = None
        self.dados = {}
        self.erro = None

    def recarregar(self):
        try:
            m = os.path.getmtime(ARQ_MATCHUPS)
        except OSError:
            self.erro = "meus_matchups.json não encontrado"
            return
        if m == self.mtime:
            return
        self.mtime = m
        try:
            with open(ARQ_MATCHUPS, encoding="utf-8") as f:
                self.dados = json.load(f)
            self.erro = None
        except json.JSONDecodeError as e:
            self.erro = f"Erro no meus_matchups.json, linha {e.lineno}"

    def tabela_rota(self, rota):
        tudo = self.dados.get("matchups", {})
        if rota:
            t = tudo.get(rota, {})
            return t if isinstance(t, dict) else {}
        juntas = {}  # sem rota definida: olha todas
        for t in tudo.values():
            if isinstance(t, dict):
                juntas.update(t)
        return juntas

    def pool(self, rota):
        pools = self.dados.get("meu_pool", {})
        if rota:
            return como_lista(pools.get(rota))
        return [c for v in pools.values() if isinstance(v, list) for c in v]

    def sugestoes_ban(self, rota):
        """Lista de bans da rota em ordem de prioridade, mais os
        matchups marcados com "banir": true."""
        bans = self.dados.get("bans", {})
        lista = [c for k, v in bans.items() if isinstance(v, list)
                 and (not rota or k == rota) for c in v]
        for nome, info in self.tabela_rota(rota).items():
            if isinstance(info, dict) and info.get("banir") and nome not in lista:
                lista.append(nome)
        return lista

    def build_padrao(self, campeao):
        for nome, b in self.dados.get("builds", {}).items():
            if normalizar(nome) == normalizar(campeao) and isinstance(b, dict):
                return b
        return {}


def achar(tabela, campeao):
    for nome, info in tabela.items():
        if normalizar(nome) == normalizar(campeao) and isinstance(info, dict):
            return info
    return None


# ---------------------------------------------------------------- análise

def analisar(sessao, cliente, mu):
    """Transforma a sessão da seleção em tudo que a tela mostra (só nomes)."""
    meu_cell = sessao.get("localPlayerCellId")
    eu = next((p for p in sessao.get("myTeam", []) if p.get("cellId") == meu_cell), None)
    if not eu:
        return {"erro": "Você não está no lobby (modo espectador?)."}

    rota = eu.get("assignedPosition") or ""
    meu_campeao = cliente.nome(eu.get("championId") or eu.get("championPickIntent"))

    time = []
    for p in sessao.get("myTeam", []):
        travado = bool(p.get("championId"))
        time.append({
            "nome": cliente.nome(p.get("championId") or p.get("championPickIntent")),
            "travado": travado,
            "eu": p is eu,
        })
    inimigos = [{"nome": cliente.nome(p.get("championId")), "travado": True}
                for p in sessao.get("theirTeam", [])]
    inimigos_escolhidos = [i["nome"] for i in inimigos if i["nome"]]
    aliados_travados = [t["nome"] for t in time if t["travado"] and not t["eu"] and t["nome"]]

    banidos, meu_ban = [], None
    for grupo in sessao.get("actions", []):
        for a in grupo:
            if a.get("type") == "ban" and a.get("completed"):
                nome = cliente.nome(a.get("championId"))
                if nome:
                    banidos.append(nome)
                if a.get("actorCellId") == meu_cell:
                    meu_ban = nome or "Ninguém"
    indisponiveis = {normalizar(c) for c in banidos + inimigos_escolhidos + aliados_travados}

    # --- ban: pula o que já saiu e o que alguém do seu time está mostrando
    hovers = {normalizar(t["nome"]) for t in time if t["nome"]}
    if meu_ban:
        ban = {"feito": meu_ban}
    else:
        livres = [c for c in mu.sugestoes_ban(rota)
                  if normalizar(c) not in indisponiveis | hovers]
        ban = {"sugestao": livres[0] if livres else None, "outras": livres[1:4]}

    # --- pick
    tabela = mu.tabela_rota(rota)
    confrontos = [(ini, achar(tabela, ini)) for ini in inimigos_escolhidos]
    confrontos = [(ini, info) for ini, info in confrontos if info]

    picks, vistos = [], set()
    for ini, info in confrontos:
        for p in como_lista(info.get("pick")):
            if normalizar(p) not in indisponiveis and normalizar(p) not in vistos:
                vistos.add(normalizar(p))
                picks.append({"nome": p, "motivo": f"Bom contra {ini}"})
    if not picks:
        for p in mu.pool(rota):
            if normalizar(p) not in indisponiveis:
                picks.append({"nome": p, "motivo": "Do seu pool"})
                break

    # --- build e runas
    alvo = meu_campeao or (picks[0]["nome"] if picks else None)
    build = None
    if alvo:
        especifica = None
        for ini, info in confrontos:
            ps = [normalizar(p) for p in como_lista(info.get("pick"))]
            if normalizar(alvo) in ps or not ps:
                especifica = (ini, info)
                break
        base = mu.build_padrao(alvo)
        info = especifica[1] if especifica else {}
        build = {
            "campeao": alvo,
            "contra": especifica[0] if especifica else None,
            "itens": como_lista(info.get("build") or base.get("itens")),
            "runas": como_lista(info.get("runas") or base.get("runas")),
            "dica": info.get("dica") or base.get("dica"),
        }

    return {
        "rota": rota, "eu": meu_campeao, "travado": bool(eu.get("championId")),
        "time": time, "inimigos": inimigos, "banidos": banidos,
        "ban": ban, "picks": picks, "build": build,
    }


# ---------------------------------------------------------------- importar para o cliente

NOME_PAGINA = "Hydra"
# Nomes que o programa já usou: páginas/conjuntos com eles também são substituídos
NOMES_ANTIGOS = ("Hydra", "LoL " + "Helper")


def montar_pagina_runas(cliente, nomes):
    """Transforma a lista de nomes do JSON numa página de runas completa.
    O que faltar é completado com a primeira opção de cada linha.
    Devolve (pagina, nomes_nao_encontrados)."""
    estilos = cliente.estilos_runas()
    if not estilos:
        return None, nomes
    onde = {}  # id da runa -> (estilo, índice da linha, tipo da linha)
    for est in estilos:
        for i, linha in enumerate(est.get("slots", [])):
            for pid in linha.get("perks", []):
                onde.setdefault(pid, []).append((est["id"], i, linha.get("type")))

    ids, faltando = [], []
    for n in nomes:
        pid = n if isinstance(n, int) else cliente.id_runa(n)
        (ids if pid in onde else faltando).append(pid if pid in onde else n)

    fragmentos = [p for p in ids if all(t == "kStatMod" for _, _, t in onde[p])]
    normais = [p for p in ids if p not in fragmentos]

    # árvore principal = a da runa-chave (ou da primeira runa)
    chave = next((p for p in normais if onde[p][0][2] == "kKeyStone"), None)
    principal_id = onde[chave][0][0] if chave else (onde[normais[0]][0][0] if normais
                                                     else estilos[0]["id"])
    principal = next(e for e in estilos if e["id"] == principal_id)
    linhas_p = principal.get("slots", [])

    escolhidas = []
    for i, linha in enumerate(linhas_p):
        if linha.get("type") == "kStatMod":
            continue
        da_linha = [p for p in normais if (principal_id, i, linha.get("type")) in onde[p]
                    and p not in escolhidas]
        padrao = next((p for p in linha["perks"] if p not in escolhidas), linha["perks"][0])
        escolhidas.append(da_linha[0] if da_linha else padrao)

    # árvore secundária = a das runas que não são da principal
    sec = [p for p in normais if onde[p][0][0] != principal_id]
    secundaria_id = (onde[sec[0]][0][0] if sec
                     else principal.get("defaultSubStyle")
                     or next(e["id"] for e in estilos if e["id"] != principal_id))
    secundaria = next((e for e in estilos if e["id"] == secundaria_id), estilos[0])
    linhas_s = [(i, l) for i, l in enumerate(secundaria.get("slots", []))
                if l.get("type") == "kMixedRegularSplashable"]
    usadas = set()
    escolhidas_s = []
    for p in sec:
        i = onde[p][0][1]
        if i not in usadas and len(escolhidas_s) < 2:
            usadas.add(i)
            escolhidas_s.append(p)
    for i, l in linhas_s:
        if len(escolhidas_s) >= 2:
            break
        if i not in usadas:
            usadas.add(i)
            escolhidas_s.append(l["perks"][0])

    # fragmentos: na ordem das 3 linhas de atributo
    escolhidos_f, restantes = [], list(fragmentos)
    for linha in [l for l in linhas_p if l.get("type") == "kStatMod"]:
        p = next((x for x in restantes if x in linha.get("perks", [])), None)
        if p is not None:
            restantes.remove(p)
        escolhidos_f.append(p if p is not None else linha["perks"][0])

    pagina = {
        "primaryStyleId": principal_id,
        "subStyleId": secundaria_id,
        "selectedPerkIds": escolhidas + escolhidas_s + escolhidos_f,
        "current": True,
    }
    return pagina, faltando


def importar_runas(cliente, titulo, nomes):
    """Cria (ou recria) a página "Hydra" e deixa ela ativa."""
    pagina, faltando = montar_pagina_runas(cliente, nomes)
    if not pagina:
        return False, "Não consegui ler as runas do cliente"
    for p in cliente.get("/lol-perks/v1/pages") or []:
        if str(p.get("name", "")).startswith(NOMES_ANTIGOS) and p.get("isDeletable", True):
            cliente.enviar("DELETE", f"/lol-perks/v1/pages/{p['id']}")
    pagina["name"] = titulo[:25]
    ok, resp = cliente.enviar("POST", "/lol-perks/v1/pages", pagina)
    registrar(f"Runas '{titulo}' {pagina} -> {'ok' if ok else resp}")
    if not ok:
        return False, "Sem espaço para página nova de runas: apague uma no cliente"
    if faltando:
        return True, f"Runas importadas (não achei: {', '.join(map(str, faltando))})"
    return True, "Runas importadas"


def importar_itens(cliente, titulo, campeao, nomes_itens):
    """Cria o conjunto de itens "Hydra" que aparece na loja dentro do jogo."""
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    sid = eu.get("summonerId")
    cid = cliente.id_campeao(campeao)
    if not sid or not cid:
        return False, "Não consegui ler sua conta"
    ids = [n if isinstance(n, int) else cliente.id_item(n) for n in nomes_itens]
    faltando = [str(n) for n, i in zip(nomes_itens, ids) if i is None]
    ids = [i for i in ids if i is not None]
    if not ids:
        return False, "Nenhum item do JSON bate com os nomes do cliente"

    caminho = f"/lol-item-sets/v1/item-sets/{sid}/sets"
    atual = cliente.get(caminho) or {}
    conjuntos = [s for s in atual.get("itemSets", [])
                 if not str(s.get("title", "")).startswith(NOMES_ANTIGOS)]
    conjuntos.append({
        "title": titulo, "type": "custom", "map": "any", "mode": "any",
        "priority": False, "sortrank": 0, "startedFrom": "blank",
        "associatedChampions": [cid], "associatedMaps": [],
        "preferredItemSlots": [], "uid": str(uuid.uuid4()),
        "blocks": [{"type": "Build do Hydra",
                    "items": [{"id": str(i), "count": 1} for i in ids]}],
    })
    corpo = {"accountId": atual.get("accountId", eu.get("accountId")),
             "itemSets": conjuntos, "timestamp": int(time.time() * 1000)}
    ok, resp = cliente.enviar("PUT", caminho, corpo)
    registrar(f"Itens '{titulo}' -> {'ok' if ok else resp}")
    if not ok:
        return False, "O cliente recusou o conjunto de itens"
    if faltando:
        return True, f"Itens na loja (não achei: {', '.join(faltando)})"
    return True, "Itens na loja do jogo"


# ---------------------------------------------------------------- histórico

def ler_partida_ao_vivo():
    """API do próprio jogo (porta 2999), só com o que você já vê na partida.
    Usada para saber quem é o seu oponente de rota."""
    def get(caminho):
        try:
            with urllib.request.urlopen(f"https://127.0.0.1:2999/liveclientdata/{caminho}",
                                        context=SSL_LOCAL, timeout=2) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return None
    jogadores = get("playerlist")
    eu_nome = get("activeplayername")
    if not jogadores or not eu_nome:
        return None
    eu = next((j for j in jogadores
               if eu_nome in (j.get("riotId"), j.get("summonerName"))), None)
    if not eu:
        return None
    return {"eu": eu, "jogadores": jogadores}


class Historico:
    def __init__(self):
        self.partidas = []
        try:
            with open(ARQ_HISTORICO, encoding="utf-8") as f:
                self.partidas = json.load(f)
        except (OSError, json.JSONDecodeError):
            pass

    def salvar(self, partida):
        if any(p.get("id") == partida.get("id") for p in self.partidas if partida.get("id")):
            return False
        self.partidas.append(partida)
        try:
            with open(ARQ_HISTORICO, "w", encoding="utf-8") as f:
                json.dump(self.partidas, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
        return True

    @staticmethod
    def resumir(lista):
        if not lista:
            return None
        v = sum(1 for p in lista if p.get("vitoria"))
        mortes = sum(p.get("d", 0) for p in lista)
        kda = (sum(p.get("k", 0) + p.get("a", 0) for p in lista)) / max(1, mortes)
        cs = [p["cs_min"] for p in lista if p.get("cs_min")]
        return {"jogos": len(lista), "v": v, "d": len(lista) - v,
                "taxa": round(100 * v / len(lista)), "kda": round(kda, 1),
                "cs_min": round(sum(cs) / len(cs), 1) if cs else None}

    def contra(self, oponente):
        return self.resumir([p for p in self.partidas
                             if normalizar(p.get("oponente")) == normalizar(oponente)])

    def com(self, campeao):
        return self.resumir([p for p in self.partidas
                             if normalizar(p.get("campeao")) == normalizar(campeao)])


# ---------------------------------------------------------------- monos (sem chave da Riot)

def achar_puuid(cliente, riot_id):
    """Riot ID ("Nome#TAG") -> puuid, perguntando ao próprio cliente."""
    if "#" not in riot_id:
        return None
    nome, tag = riot_id.rsplit("#", 1)
    q = urllib.parse.urlencode
    tentativas = [
        f"/lol-summoner/v1/alias/lookup?{q({'gameName': nome, 'tagLine': tag})}",
        f"/player-account/aliases/v1/lookup?{q({'gameName': nome, 'tagLine': tag})}",
        f"/lol-summoner/v1/summoners?{q({'name': riot_id})}",
    ]
    for caminho in tentativas:
        r = cliente.get(caminho)
        if isinstance(r, list):
            r = r[0] if r else None
        if isinstance(r, dict) and r.get("puuid"):
            return r["puuid"]
    registrar(f"Não achei o jogador {riot_id}")
    return None


def partidas_do_jogador(cliente, puuid, quantas=20):
    r = cliente.get(f"/lol-match-history/v1/products/lol/{puuid}/matches"
                    f"?begIndex=0&endIndex={quantas}") or {}
    jogos = (r.get("games") or {}).get("games") or []
    return [j for j in jogos if j.get("gameMode") == "CLASSIC"]


def participante_do(jogo, puuid):
    """O participante que é o jogador (o histórico de outros às vezes só traz ele)."""
    ids = {pi.get("participantId"): (pi.get("player") or {}).get("puuid")
           for pi in jogo.get("participantIdentities", [])}
    for p in jogo.get("participants", []):
        if ids.get(p.get("participantId")) == puuid:
            return p
    ps = jogo.get("participants", [])
    return ps[0] if len(ps) == 1 else None


def mais_comum(lista):
    cont = {}
    for x in lista:
        cont[x] = cont.get(x, 0) + 1
    return max(cont, key=cont.get) if cont else None


def calcular_build_monos(cliente, campeao, jogadores, progresso=None):
    """Junta as partidas recentes dos monos com o campeão e tira a build mais comum."""
    cid = cliente.id_campeao(campeao)
    if not cid:
        return None
    jogos_campeao, nomes_ok = [], []
    for i, rid in enumerate(jogadores):
        if progresso:
            progresso(f"{campeao}: lendo {rid}", i, len(jogadores))
        puuid = achar_puuid(cliente, rid)
        if not puuid:
            continue
        nomes_ok.append(rid)
        for jogo in partidas_do_jogador(cliente, puuid):
            p = participante_do(jogo, puuid)
            if p and p.get("championId") == cid:
                jogos_campeao.append(p)
        time.sleep(0.15)
    if not jogos_campeao:
        return {"jogos": 0, "jogadores": nomes_ok}

    st = [p.get("stats") or {} for p in jogos_campeao]
    vitorias = sum(1 for s in st if s.get("win"))
    # runas: a página inteira mais repetida
    paginas = [(s.get("perkPrimaryStyle"), s.get("perkSubStyle"),
                tuple(s.get(f"perk{k}") for k in range(6)),
                tuple(s.get(f"statPerk{k}") for k in range(3)))
               for s in st if s.get("perk0")]
    pagina = mais_comum(paginas)
    # itens: os itens finais que mais aparecem
    cont = {}
    for s in st:
        for k in range(6):
            it = s.get(f"item{k}")
            if it and cliente.item_completo(it):
                cont[it] = cont.get(it, 0) + 1
    itens = sorted(cont, key=cont.get, reverse=True)[:6]
    feiticos = mais_comum([tuple(sorted((p.get("spell1Id"), p.get("spell2Id"))))
                           for p in jogos_campeao])
    runas = []
    if pagina:
        runas = [x for x in pagina[2] if x] + [x for x in pagina[3] if x]
    return {
        "jogos": len(jogos_campeao), "vitorias": vitorias,
        "taxa": round(100 * vitorias / len(jogos_campeao)),
        "jogadores": nomes_ok, "runas": runas, "itens": itens,
        "feiticos": list(feiticos or []),
        "uso_itens": {str(k): round(100 * v / len(jogos_campeao)) for k, v in cont.items()},
    }


# ---------------------------------------------------------------- histórico antigo

def importar_historico_antigo(cliente, hist, progresso=None, quantas=30):
    """Puxa suas últimas partidas pelo cliente e salva no historico.json."""
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    meu_puuid = eu.get("puuid")
    jogos = partidas_do_jogador(cliente, meu_puuid, quantas) if meu_puuid else []
    novas = 0
    for i, resumo in enumerate(jogos):
        if progresso:
            progresso("Lendo suas partidas", i, len(jogos))
        gid = resumo.get("gameId")
        if any(p.get("id") == gid for p in hist.partidas):
            continue
        jogo = cliente.get(f"/lol-match-history/v1/games/{gid}") or resumo
        p = participante_do(jogo, meu_puuid)
        if not p:
            continue
        s = p.get("stats") or {}
        tl = p.get("timeline") or {}
        oponente = None
        for o in jogo.get("participants", []):
            otl = o.get("timeline") or {}
            if (o.get("teamId") != p.get("teamId") and otl.get("lane") == tl.get("lane")
                    and otl.get("role") == tl.get("role") and tl.get("lane") not in (None, "NONE")):
                oponente = cliente.nome(o.get("championId"))
        duracao = jogo.get("gameDuration") or 0
        cs = (s.get("totalMinionsKilled") or 0) + (s.get("neutralMinionsKilled") or 0)
        rota = {"TOP": "top", "JUNGLE": "jungle", "MIDDLE": "middle", "MID": "middle",
                "BOTTOM": "utility" if tl.get("role") == "DUO_SUPPORT" else "bottom"
                }.get(tl.get("lane"))
        if hist.salvar({
            "id": gid,
            "data": time.strftime("%Y-%m-%d %H:%M",
                                  time.localtime((jogo.get("gameCreation") or 0) / 1000)),
            "modo": jogo.get("gameMode"), "campeao": cliente.nome(p.get("championId")),
            "rota": rota, "oponente": oponente, "inimigos": [],
            "vitoria": bool(s.get("win")),
            "k": s.get("kills", 0), "d": s.get("deaths", 0), "a": s.get("assists", 0),
            "cs": cs, "cs_min": round(cs / (duracao / 60), 1) if duracao else None,
            "dano": s.get("totalDamageDealtToChampions"),
            "minutos": round(duracao / 60) if duracao else None,
            "importada": True,
        }):
            novas += 1
        time.sleep(0.1)
    return novas


# ---------------------------------------------------------------- leitura de draft

def perfil_campeao(cliente, cid):
    """Perfil que o próprio cliente traz de cada campeão: tipo de dano e notas
    de 1 a 3 em dano, resistência, controle de grupo, mobilidade e utilidade."""
    if not cid:
        return None
    with cliente.trava:
        cache = cliente.__dict__.setdefault("_perfis", {})
    if cid not in cache:
        bruto = cliente.get(f"/lol-game-data/assets/v1/champions/{cid}.json") or {}
        tipo = (bruto.get("tacticalInfo") or {}).get("damageType", "")
        notas = bruto.get("playstyleInfo") or {}
        cache[cid] = {
            "id": cid, "nome": bruto.get("name") or cliente.nome(cid),
            "dano": {"kMagic": "magico", "kPhysical": "fisico"}.get(tipo, "misto"),
            "notas": {"dano": notas.get("damage", 2), "resistencia": notas.get("durability", 2),
                      "cc": notas.get("crowdControl", 2), "mobilidade": notas.get("mobility", 2),
                      "utilidade": notas.get("utility", 2)},
            "papeis": [str(r).lower() for r in bruto.get("roles", [])],
        }
    return cache[cid]


def e_frente(p):
    return p["notas"]["resistencia"] >= 3 or "tank" in p["papeis"]


def e_iniciador(p):
    return "tank" in p["papeis"] or (p["notas"]["cc"] >= 3 and p["notas"]["mobilidade"] >= 2)


def ler_comp(perfis):
    """Resumo de uma composição (1 a 5 campeões)."""
    perfis = [p for p in perfis if p]
    if not perfis:
        return None
    peso = {"fisico": 0.0, "magico": 0.0}
    for p in perfis:
        if p["dano"] == "misto":
            peso["fisico"] += p["notas"]["dano"] / 2
            peso["magico"] += p["notas"]["dano"] / 2
        else:
            peso[p["dano"]] += p["notas"]["dano"]
    total = (peso["fisico"] + peso["magico"]) or 1
    escala = 0.0
    for p in perfis:
        for papel, v in (("marksman", 1), ("mage", .5), ("assassin", -1), ("fighter", -.5)):
            if papel in p["papeis"]:
                escala += v
    media = lambda k: round(sum(p["notas"][k] for p in perfis) / len(perfis), 1)
    return {
        "campeoes": len(perfis),
        "fisico": round(100 * peso["fisico"] / total), "magico": round(100 * peso["magico"] / total),
        "cc": sum(p["notas"]["cc"] for p in perfis),
        "resistencia": media("resistencia"), "mobilidade": media("mobilidade"),
        "frente": sum(1 for p in perfis if e_frente(p)),
        "iniciacao": sum(1 for p in perfis if e_iniciador(p)),
        "escala": "tarde" if escala >= 1.5 else "cedo" if escala <= -1.5 else "meio",
    }


def alertas_draft(meu, ini):
    """O que importa nas duas composições, em frases curtas."""
    a = []
    if ini and ini["campeoes"] >= 3:
        for tipo, nome, defesa in (("fisico", "físico", "armadura"), ("magico", "mágico", "resistência mágica")):
            if ini[tipo] >= 70:
                a.append({"tipo": "perigo", "texto": f"Inimigo com {ini[tipo]}% de dano {nome}: {defesa} rende muito"})
    if meu and meu["campeoes"] >= 3:
        for tipo, nome in (("fisico", "físico"), ("magico", "mágico")):
            if meu[tipo] >= 75:
                a.append({"tipo": "perigo", "texto": f"Seu time é {meu[tipo]}% dano {nome}: fácil de eles se defenderem"})
        if meu["frente"] == 0:
            a.append({"tipo": "perigo", "texto": "Seu time não tem linha de frente"})
        if meu["iniciacao"] == 0:
            a.append({"tipo": "perigo", "texto": "Seu time não tem quem inicie as lutas"})
    if meu and ini and meu["campeoes"] >= 3 and ini["campeoes"] >= 3:
        if ini["cc"] - meu["cc"] >= 3:
            a.append({"tipo": "perigo", "texto": "Eles têm bem mais controle de grupo: evitem lutas longas e agrupadas"})
        elif meu["cc"] - ini["cc"] >= 3:
            a.append({"tipo": "bom", "texto": "Vocês têm mais controle de grupo: lutas em grupo favorecem vocês"})
        if meu["escala"] != ini["escala"]:
            ordem = {"cedo": 0, "meio": 1, "tarde": 2}
            if ordem[meu["escala"]] > ordem[ini["escala"]]:
                a.append({"tipo": "info", "texto": "Seu time tende a ficar mais forte no fim: segure o começo"})
            else:
                a.append({"tipo": "info", "texto": "Seu time tende a ser mais forte cedo: jogue para fechar rápido"})
    return a


def necessidades(meu_sem_mim):
    """O que falta no seu time, sem contar você."""
    n = []
    if meu_sem_mim and meu_sem_mim["campeoes"] >= 2:
        if meu_sem_mim["magico"] < 30:
            n.append("magico")
        if meu_sem_mim["fisico"] < 30:
            n.append("fisico")
        if meu_sem_mim["frente"] == 0:
            n.append("frente")
        if meu_sem_mim["iniciacao"] == 0:
            n.append("iniciacao")
    return n


TEXTO_NECESSIDADE = {"magico": "dano mágico", "fisico": "dano físico",
                     "frente": "linha de frente", "iniciacao": "iniciação"}


def atende(perfil, nec):
    return {"magico": perfil["dano"] in ("magico", "misto"),
            "fisico": perfil["dano"] in ("fisico", "misto"),
            "frente": e_frente(perfil), "iniciacao": e_iniciador(perfil)}[nec]


# ---- build que se adapta ao time inimigo

def catalogo_itens(cliente):
    with cliente.trava:
        cache = cliente.__dict__.setdefault("_por_id", {})
        if "item" not in cache:
            cache["item"] = {x.get("id"): x for x in
                             (cliente.get("/lol-game-data/assets/v1/items.json") or [])}
    return cache["item"]


def item_por_categorias(cliente, precisa, preferidos=()):
    """Item lendário da loja que tem todas as categorias pedidas."""
    melhores = []
    for iid, x in catalogo_itens(cliente).items():
        if not isinstance(iid, int) or not (3000 <= iid < 7000):
            continue
        if x.get("to") or not x.get("inStore", True) or x.get("requiredChampion") or x.get("requiredAlly"):
            continue
        if (x.get("priceTotal") or 0) < 2200:
            continue
        cats = set(x.get("categories") or [])
        if all(c in cats for c in precisa):
            melhores.append((iid in preferidos, x.get("priceTotal") or 0, iid))
    if not melhores:
        return None
    return max(melhores)[2]


def ajustes_build(cliente, meu_perfil, ini, itens_ids):
    """Sugere trocar/colocar um item de defesa conforme o dano do time inimigo."""
    if not meu_perfil or not ini or ini["campeoes"] < 3:
        return []
    meu_dano = "SpellDamage" if meu_perfil["dano"] == "magico" else "Damage"
    ajustes = []
    for tipo, defesa, texto in (("fisico", "Armor", "Inimigo {p}% dano físico"),
                                ("magico", "SpellBlock", "Inimigo {p}% dano mágico")):
        if ini[tipo] >= 65:
            iid = item_por_categorias(cliente, [defesa, meu_dano], itens_ids)
            if iid:
                ajustes.append({"texto": texto.format(p=ini[tipo]), "item": iid,
                                "ja_tinha": iid in itens_ids})
    return ajustes


def aplicar_ajustes(itens_ids, ajustes):
    """Coloca o item de defesa como 3º item (depois do principal e das botas)."""
    itens = list(itens_ids)
    for a in ajustes:
        if a["item"] in itens:
            itens.remove(a["item"])
        itens.insert(min(2, len(itens)), a["item"])
    return itens[:6]


# ---------------------------------------------------------------- ficha dos jogadores

ROTA_LANE = {"TOP": "top", "JUNGLE": "jungle", "MIDDLE": "middle", "MID": "middle"}


def rota_do_participante(p):
    tl = p.get("timeline") or {}
    lane = tl.get("lane")
    if lane == "BOTTOM":
        return "utility" if tl.get("role") == "DUO_SUPPORT" else "bottom"
    return ROTA_LANE.get(lane)


def elo(cliente, puuid):
    r = cliente.get(f"/lol-ranked/v1/ranked-stats/{puuid}") or {}
    fila = (r.get("queueMap") or {}).get("RANKED_SOLO_5x5") or {}
    tier = fila.get("tier")
    if not tier or tier in ("NONE", ""):
        return None
    nomes = {"IRON": "Ferro", "BRONZE": "Bronze", "SILVER": "Prata", "GOLD": "Ouro",
             "PLATINUM": "Platina", "EMERALD": "Esmeralda", "DIAMOND": "Diamante",
             "MASTER": "Mestre", "GRANDMASTER": "Grão-Mestre", "CHALLENGER": "Desafiante"}
    div = fila.get("division")
    t = nomes.get(tier, tier.title())
    if div and div not in ("NA", "") and tier not in ("MASTER", "GRANDMASTER", "CHALLENGER"):
        t += f" {div}"
    return {"texto": t, "pdl": fila.get("leaguePoints"), "tier": tier}


def ficha_jogador(cliente, jog, meus_jogos_ids):
    puuid, cid = jog.get("puuid"), jog.get("championId")
    jogos = sorted(partidas_do_jogador(cliente, puuid, 20) if puuid else [],
                   key=lambda j: j.get("gameCreation") or 0, reverse=True)
    meus = []
    for j in jogos:
        p = participante_do(j, puuid)
        if p:
            meus.append((j, p))
    vit = [bool((p.get("stats") or {}).get("win")) for _, p in meus]
    seq = 0
    for v in vit:
        if seq == 0:
            seq = 1 if v else -1
        elif (seq > 0) == v:
            seq += 1 if v else -1
        else:
            break
    com_campeao = [(j, p) for j, p in meus if p.get("championId") == cid]
    rotas = [rota_do_participante(p) for _, p in meus if rota_do_participante(p)]
    principal = max(set(rotas), key=rotas.count) if rotas else None
    rota_agora = (jog.get("selectedPosition") or jog.get("rota") or "").lower() or None
    rota_agora = {"bottom": "bottom", "utility": "utility", "support": "utility",
                  "mid": "middle"}.get(rota_agora, rota_agora)
    f = {
        "puuid": puuid, "nome": jog.get("nome"), "campeao": cliente.nome(cid),
        "icone": cliente.icone_campeao(cliente.nome(cid)),
        "elo": elo(cliente, puuid) if puuid else None,
        "jogos": len(meus), "vitorias": sum(vit),
        "taxa": round(100 * sum(vit) / len(vit)) if vit else None,
        "sequencia": seq,
        "com_campeao": len(com_campeao),
        "vit_campeao": sum(1 for _, p in com_campeao if (p.get("stats") or {}).get("win")),
        "rota_principal": principal, "rota": rota_agora,
        "ids_jogos": [j.get("gameId") for j, _ in meus],
    }
    marcas = []
    if meus:
        if not com_campeao:
            marcas.append(("perigo-deles", "Primeira vez de " + f["campeao"] + " nas últimas 20"))
        elif len(com_campeao) >= 12:
            marcas.append(("forte", f"Mono {f['campeao']}"))
        if principal and rota_agora and principal != rota_agora and rota_agora in ROTA_NOME:
            marcas.append(("perigo-deles", f"Fora da rota (joga mais de {ROTA_NOME[principal]})"))
        if seq <= -3:
            marcas.append(("perigo-deles", f"{-seq} derrotas seguidas"))
        elif seq >= 3:
            marcas.append(("forte", f"{seq} vitórias seguidas"))
    f["marcas"] = [{"tipo": t, "texto": x} for t, x in marcas]
    return f


ROTA_NOME = {"top": "top", "jungle": "selva", "middle": "mid", "bottom": "atirador", "utility": "suporte"}


def montar_fichas(cliente, progresso=None):
    """Lê a partida que está começando e monta a ficha dos 10 jogadores."""
    sessao = cliente.get("/lol-gameflow/v1/session") or {}
    dados = sessao.get("gameData") or {}
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    times = []
    for chave in ("teamOne", "teamTwo"):
        t = []
        for j in dados.get(chave) or []:
            nome = j.get("gameName") and f"{j.get('gameName')}#{j.get('tagLine', '')}" or j.get("summonerName")
            t.append({"puuid": j.get("puuid"), "championId": j.get("championId"),
                      "selectedPosition": j.get("selectedPosition"), "nome": nome})
        times.append(t)
    if not any(times):
        return None
    meu_lado = 0 if any(j["puuid"] == eu.get("puuid") for j in times[0]) else 1
    todos = times[meu_lado] + times[1 - meu_lado]
    fichas = []
    for i, j in enumerate(todos):
        if progresso:
            progresso("Lendo os jogadores da partida", i, len(todos))
        fichas.append(ficha_jogador(cliente, j, set()))
        time.sleep(0.1)
    # grupos: jogadores do mesmo time que aparecem juntos em 2+ partidas recentes
    def grupos(lista):
        g = []
        for a in range(len(lista)):
            for b in range(a + 1, len(lista)):
                juntos = set(lista[a]["ids_jogos"]) & set(lista[b]["ids_jogos"])
                if len(juntos) >= 2:
                    g.append((a, b))
        return g
    aliados, inimigos = fichas[:len(times[meu_lado])], fichas[len(times[meu_lado]):]
    for lista in (aliados, inimigos):
        for a, b in grupos(lista):
            for x, y in ((a, b), (b, a)):
                lista[x].setdefault("duo", []).append(lista[y]["campeao"])
    for f in fichas:
        f.pop("ids_jogos", None)
        f["eu"] = f["puuid"] == eu.get("puuid")
        f.pop("puuid", None)
    return {"id": dados.get("gameId"), "aliados": aliados, "inimigos": inimigos}


def plano_de_jogo(meu, ini, fichas):
    """Até 3 frases para resumir a partida."""
    linhas = []
    if meu and ini:
        ordem = {"cedo": 0, "meio": 1, "tarde": 2}
        if ordem[meu["escala"]] > ordem[ini["escala"]]:
            linhas.append("Seu time escala melhor. Segurem o começo e lutem depois dos 25 minutos.")
        elif ordem[meu["escala"]] < ordem[ini["escala"]]:
            linhas.append("Seu time é mais forte cedo. Forcem objetivos e lutas antes dos 20 minutos.")
        if ini["fisico"] >= 70:
            linhas.append(f"Eles são {ini['fisico']}% dano físico: armadura cedo vale ouro.")
        elif ini["magico"] >= 70:
            linhas.append(f"Eles são {ini['magico']}% dano mágico: resistência mágica cedo vale ouro.")
    if fichas:
        alvos = []
        for f in fichas["inimigos"]:
            ruins = [m["texto"] for m in f["marcas"] if m["tipo"] == "perigo-deles"]
            if ruins:
                alvos.append((len(ruins), f))
        if alvos:
            _, f = max(alvos, key=lambda x: x[0])
            rota = {"top": "no top", "jungle": "na selva", "middle": "no mid", "bottom": "no bot",
                    "utility": "no suporte"}.get(f["rota"] or f["rota_principal"] or "", "")
            motivo = next(m["texto"] for m in f["marcas"] if m["tipo"] == "perigo-deles")
            motivo = motivo[0].lower() + motivo[1:]
            linhas.append(f"Ponto fraco deles: {f['campeao']}{' ' + rota if rota else ''} ({motivo}).")
        fortes = [f for f in fichas["inimigos"] if any(m["tipo"] == "forte" for m in f["marcas"])]
        if fortes:
            forte = next(m["texto"] for m in fortes[0]["marcas"] if m["tipo"] == "forte")
            linhas.append(f"Cuidado com {fortes[0]['campeao']}: {forte[0].lower() + forte[1:]}.")
    return linhas[:3]


# ---------------------------------------------------------------- mortes e replay

def mortes_da_partida(cliente, gid, meu_puuid):
    """Quando você morreu e para quem, pela linha do tempo da partida."""
    jogo = cliente.get(f"/lol-match-history/v1/games/{gid}") or {}
    tl = cliente.get(f"/lol-match-history/v1/game-timelines/{gid}") or {}
    if not jogo or not tl:
        return None
    eu = participante_do(jogo, meu_puuid)
    if not eu:
        return None
    meu_id = eu.get("participantId")
    campeao_de = {p.get("participantId"): cliente.nome(p.get("championId"))
                  for p in jogo.get("participants", [])}
    mortes = []
    for frame in tl.get("frames", []):
        for ev in frame.get("events", []):
            if ev.get("type") == "CHAMPION_KILL" and ev.get("victimId") == meu_id:
                seg = int((ev.get("timestamp") or 0) / 1000)
                assassino = campeao_de.get(ev.get("killerId"))
                mortes.append({
                    "segundo": seg, "tempo": f"{seg // 60}:{seg % 60:02d}",
                    "assassino": {"nome": assassino or "Torre/tropas",
                                  "icone": cliente.icone_campeao(assassino) if assassino else None},
                    "ajudantes": len(ev.get("assistingParticipantIds") or []),
                })
    return mortes


def pasta_do_jogo(cliente):
    caminho = cliente.get("/data-store/v1/install-dir")
    if isinstance(caminho, str) and os.path.isdir(caminho):
        return caminho
    for c in CAMINHOS_LOCKFILE:
        d = os.path.dirname(c)
        if os.path.isdir(d):
            return d
    return None


def replay_api_ativa(cliente):
    pasta = pasta_do_jogo(cliente)
    if not pasta:
        return None
    cfg = os.path.join(pasta, "Config", "game.cfg")
    try:
        texto = open(cfg, encoding="utf-8", errors="replace").read()
    except OSError:
        return False
    return bool(re.search(r"^\s*EnableReplayApi\s*=\s*1", texto, re.M))


def ativar_replay_api(cliente):
    """Liga a API oficial de replay no game.cfg (com cópia de segurança)."""
    pasta = pasta_do_jogo(cliente)
    if not pasta:
        return "Não achei a pasta do LoL"
    cfg = os.path.join(pasta, "Config", "game.cfg")
    try:
        texto = open(cfg, encoding="utf-8", errors="replace").read()
    except OSError:
        return "Não achei o game.cfg do LoL"
    if re.search(r"^\s*EnableReplayApi\s*=\s*1", texto, re.M):
        return None
    if not os.path.exists(cfg + ".hydra-backup"):
        with open(cfg + ".hydra-backup", "w", encoding="utf-8") as f:
            f.write(texto)
    if re.search(r"^\s*EnableReplayApi\s*=", texto, re.M):
        texto = re.sub(r"^\s*EnableReplayApi\s*=.*$", "EnableReplayApi=1", texto, flags=re.M)
    elif "[General]" in texto:
        texto = texto.replace("[General]", "[General]\nEnableReplayApi=1", 1)
    else:
        texto = "[General]\nEnableReplayApi=1\n" + texto
    try:
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(texto)
    except OSError:
        return "Sem permissão para mudar o game.cfg"
    registrar(f"Replay API ativada em {cfg}")
    return None


def replay(caminho, corpo=None):
    """API de replay do jogo (porta 2999), só existe com um replay aberto."""
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(f"https://127.0.0.1:2999/replay/{caminho}", data=dados,
                                 method="POST" if corpo is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, context=SSL_LOCAL, timeout=2) as r:
            return json.loads(r.read().decode() or "{}")
    except Exception:
        return None


def abrir_replay_em(cliente, gid, segundo, progresso):
    """Baixa o replay se precisar, abre e pula para alguns segundos antes."""
    estado = lambda: (cliente.get(f"/lol-replays/v1/metadata/{gid}") or {}).get("state")
    st = estado()
    registrar(f"Replay {gid}: estado {st}")
    if st in ("download", "retryDownload"):
        ok, _ = cliente.enviar("POST", f"/lol-replays/v1/rofls/{gid}/download",
                               {"contextData": "match-history"})
        if not ok:
            cliente.enviar("POST", f"/lol-replays/v1/rofls/{gid}/download/graceful",
                           {"contextData": "match-history"})
    for i in range(120):
        st = estado()
        if st == "watch":
            break
        if st in ("incompatible", "unsupported", "missingOrExpired", "error"):
            raise RuntimeError(f"Esse replay não está disponível ({st})")
        progresso("Baixando o replay", min(i, 59), 60)
        time.sleep(1)
    else:
        raise RuntimeError("O replay demorou demais para baixar")
    cliente.enviar("POST", f"/lol-replays/v1/rofls/{gid}/watch", {"contextData": "match-history"})
    for i in range(120):
        progresso("Abrindo o replay", min(i, 59), 60)
        if replay("playback") is not None:
            break
        time.sleep(1)
    else:
        raise RuntimeError("O replay abriu, mas a API de replay não respondeu. Ative-a nas configurações.")
    time.sleep(3)
    replay("playback", {"time": max(0, segundo - 15), "paused": False, "speed": 1.0})
    return True


# ---------------------------------------------------------------- visual Hydra no cliente

def candidatos_visual(cliente):
    """Ícones e skins que você tem, para a tela escolher os mais vermelhos."""
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    sid = eu.get("summonerId")
    icones = []
    inv = cliente.get("/lol-inventory/v2/inventory/SUMMONER_ICON") or []
    for x in inv:
        iid = x.get("itemId")
        if isinstance(iid, int) and iid >= 0:
            icones.append({"id": iid, "caminho": f"/lol-game-data/assets/v1/profile-icons/{iid}.jpg"})
    skins = []
    if sid:
        for s in cliente.get(f"/lol-champions/v1/inventories/{sid}/skins-minimal") or []:
            dono = (s.get("ownership") or {}).get("owned")
            if dono and s.get("tilePath"):
                skins.append({"id": s.get("id"), "nome": s.get("name"), "caminho": s["tilePath"]})
    registrar(f"Visual: {len(icones)} ícones e {len(skins)} skins")
    return {"icones": icones[:500], "skins": skins[:500], "atual_icone": eu.get("profileIconId")}


def texto_status(cliente, hist):
    """Ex.: "🔴 Hydra · Esmeralda IV · Ahri mid"."""
    partes = ["🔴 Hydra"]
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    e = elo(cliente, eu.get("puuid")) if eu.get("puuid") else None
    if e:
        partes.append(e["texto"])
    recentes = hist.partidas[-20:]
    if recentes:
        camps = [p.get("campeao") for p in recentes if p.get("campeao")]
        rotas = [p.get("rota") for p in recentes if p.get("rota")]
        if camps:
            main = max(set(camps), key=camps.count)
            rota = max(set(rotas), key=rotas.count) if rotas else None
            partes.append(main + (f" {ROTA_NOME.get(rota, '')}" if rota else ""))
    return " · ".join(partes)[:120]


def visual_atual(cliente):
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    perfil = cliente.get("/lol-summoner/v1/current-summoner/summoner-profile") or {}
    chat = cliente.get("/lol-chat/v1/me") or {}
    return {"icone": eu.get("profileIconId"), "fundo": perfil.get("backgroundSkinId"),
            "status": chat.get("statusMessage", "")}


def aplicar_visual(cliente, icone=None, fundo=None, status=None):
    erros = []
    if icone is not None:
        ok, r = cliente.enviar("PUT", "/lol-summoner/v1/current-summoner/icon", {"profileIconId": int(icone)})
        if not ok:
            erros.append("ícone")
            registrar(f"Ícone {icone}: {r}")
    if fundo is not None:
        ok, r = cliente.enviar("POST", "/lol-summoner/v1/current-summoner/summoner-profile",
                               {"key": "backgroundSkinId", "value": int(fundo)})
        if not ok:
            erros.append("fundo do perfil")
            registrar(f"Fundo {fundo}: {r}")
    if status is not None:
        ok, r = cliente.enviar("PUT", "/lol-chat/v1/me", {"statusMessage": status})
        if not ok:
            erros.append("status")
            registrar(f"Status: {r}")
    return erros


# ---------------------------------------------------------------- encaixar no cliente (Windows)

class Encaixe:
    """Mantém a janela do Hydra grudada na lateral do cliente do LoL.
    Só posiciona a nossa janela: não mexe em nada da Riot."""

    def __init__(self, janela, largura=400):
        self.janela = janela
        self.largura = largura
        self.ligado = False
        self.ultimo = None
        self.escala = None
        try:
            import ctypes
            from ctypes import wintypes
            self.u32 = ctypes.windll.user32
            self.ct, self.wt = ctypes, wintypes
        except Exception:
            self.u32 = None

    def _janela_cliente(self):
        h = self.u32.FindWindowW("RCLIENT", None) or self.u32.FindWindowW(None, "League of Legends")
        return h or None

    def _retangulo(self, h):
        r = self.wt.RECT()
        self.u32.GetWindowRect(h, self.ct.byref(r))
        return r.left, r.top, r.right, r.bottom

    def passo(self):
        if not (self.ligado and self.u32 and self.janela):
            return
        h = self._janela_cliente()
        if not h or not self.u32.IsWindowVisible(h) or self.u32.IsIconic(h):
            return
        l, t, r, b = self._retangulo(h)
        x0 = self.u32.GetSystemMetrics(76)          # começo da área de todas as telas
        larg_total = self.u32.GetSystemMetrics(78)  # largura de todas as telas
        esc = self.escala or 1.0
        larg_fisica = int(self.largura * esc)
        x = r if r + larg_fisica <= x0 + larg_total else max(x0, l - larg_fisica)
        alvo = (x, t, b - t)
        if alvo == self.ultimo:
            return
        self.ultimo = alvo
        try:
            self.janela.resize(self.largura, int((b - t) / esc))
            self.janela.move(int(x / esc), int(t / esc))
            if self.escala is None:   # descobre a escala de DPI comparando o tamanho real
                eu = self.u32.FindWindowW(None, "Hydra")
                if eu:
                    _, et, _, eb = self._retangulo(eu)
                    if eb - et > 0:
                        self.escala = round((eb - et) / max(1, int(b - t)), 2) or 1.0
                        if abs(self.escala - 1) > 0.05:
                            self.ultimo = None   # reposiciona com a escala certa
                        registrar(f"Encaixe: escala {self.escala}")
        except Exception as e:
            registrar(f"Encaixe falhou: {e}")

    def rodar(self):
        while True:
            try:
                self.passo()
            except Exception as e:
                registrar(f"Encaixe: {e}")
            time.sleep(0.4)


# ---------------------------------------------------------------- atualização automática

# Arquivos que a atualização pode trocar. Os seus dados (config, histórico,
# monos, meus_matchups.json) nunca são tocados.
ARQUIVOS_DO_PROGRAMA = {"hydra.py", "interface.html"}


def versao_tupla(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3]) or (0,)


def buscar_versao_nova(repositorio):
    """Consulta a última versão publicada no GitHub. None = sem versão nova."""
    if not repositorio or "/" not in repositorio:
        return None
    req = urllib.request.Request(f"https://api.github.com/repos/{repositorio}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": f"Hydra/{VERSAO}"})
    with urllib.request.urlopen(req, timeout=8) as r:   # certificado verificado normalmente
        rel = json.loads(r.read().decode("utf-8"))
    nova = rel.get("tag_name", "")
    if versao_tupla(nova) <= versao_tupla(VERSAO):
        return None
    arquivos = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets", [])}
    if "hydra.zip" not in arquivos or "hydra.zip.sha256" not in arquivos:
        registrar(f"Versão {nova} sem hydra.zip e hydra.zip.sha256: ignorada")
        return None
    return {"versao": nova.lstrip("v"), "notas": (rel.get("body") or "")[:600],
            "zip": arquivos["hydra.zip"], "sha": arquivos["hydra.zip.sha256"]}


def baixar(url, limite=30 * 1024 * 1024):
    if not url.startswith("https://"):
        raise RuntimeError("Endereço de atualização inseguro")
    req = urllib.request.Request(url, headers={"User-Agent": f"Hydra/{VERSAO}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = r.read(limite + 1)
    if len(dados) > limite:
        raise RuntimeError("Arquivo de atualização grande demais")
    return dados


def instalar_atualizacao(info, progresso):
    """Baixa, confere o SHA-256, guarda a versão atual e troca os arquivos."""
    import hashlib
    import io
    import shutil
    import zipfile
    progresso("Baixando a atualização", 0, 3)
    dados = baixar(info["zip"])
    esperado = baixar(info["sha"], 1024).decode("utf-8", "replace").split()[0].strip().lower()
    progresso("Conferindo o arquivo", 1, 3)
    if hashlib.sha256(dados).hexdigest() != esperado:
        raise RuntimeError("A atualização não bateu com a assinatura (SHA-256). Nada foi trocado.")
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        novos = {}
        for nome in z.namelist():
            base = os.path.basename(nome)
            if base in ARQUIVOS_DO_PROGRAMA and not nome.startswith(("/", "\\")) and ".." not in nome:
                novos[base] = z.read(nome)
    if "hydra.py" not in novos:
        raise RuntimeError("A atualização veio sem o hydra.py. Nada foi trocado.")
    progresso("Instalando", 2, 3)
    pasta_backup = os.path.join(PASTA, "backup", f"versao_{VERSAO}")
    os.makedirs(pasta_backup, exist_ok=True)
    for nome in novos:
        atual = os.path.join(PASTA, nome)
        if os.path.exists(atual):
            shutil.copy2(atual, os.path.join(pasta_backup, nome))
    for nome, conteudo in novos.items():
        temp = os.path.join(PASTA, nome + ".novo")
        with open(temp, "wb") as f:
            f.write(conteudo)
        os.replace(temp, os.path.join(PASTA, nome))
    registrar(f"Atualizado de {VERSAO} para {info['versao']} (backup em {pasta_backup})")


# ---------------------------------------------------------------- ponte com a tela

class Api:
    """Tudo aqui é chamado pelo JavaScript da interface.html.
    Atributos com _ ficam escondidos da página."""

    def __init__(self):
        self._cliente = ClienteLoL()
        self._mu = Matchups()
        self._imagens = {}
        self._janela = None
        self._cfg = ler_config()
        self._rc_inicio = None
        self._hist = Historico()
        self._importado = None      # o que já foi importado nesta seleção
        self._importacao = None     # mensagem para a tela
        self._ultima_selecao = None  # campeão, rota e inimigos da última seleção
        self._partida = None        # partida em andamento
        self._ultima = None         # resumo da última partida salva
        self._eventos = []          # avisos rápidos (toasts) para a tela
        self._tarefa = None         # tarefa em segundo plano: {texto, feito, total}
        self._monos = ler_json(ARQ_MONOS, {})
        self._cache_monos = ler_json(ARQ_MONOS_CACHE, {"atualizado": 0, "campeoes": {}})
        self._auto_monos_feito = False
        self._fichas = None          # ficha dos 10 jogadores da partida atual
        self._fichas_pedidas = False
        self._ultimo_draft = None    # composições da última seleção
        self._tentativas_mortes = 0
        self._encaixe = None
        self._atualizacao = None     # versão nova encontrada no GitHub
        threading.Thread(target=self._checar_atualizacao, daemon=True).start()
        if self._hist.partidas:      # mostra a última partida já ao abrir
            self._ultima = dict(self._hist.partidas[-1])

    # ---- utilidades

    def _evento(self, tipo, texto):
        self._eventos.append({"tipo": tipo, "texto": texto})

    def _rodar_tarefa(self, nome, funcao):
        """Roda algo demorado sem travar a janela. Uma tarefa por vez."""
        if self._tarefa:
            return False
        self._tarefa = {"texto": nome, "feito": 0, "total": 0}

        def progresso(texto, feito, total):
            self._tarefa = {"texto": texto, "feito": feito, "total": total}

        def correr():
            try:
                funcao(progresso)
            except ConnectionError:
                self._evento("erro", "O cliente fechou no meio da tarefa")
            except RuntimeError as e:          # erro já explicado em português
                registrar(f"'{nome}': {e}")
                self._evento("erro", str(e))
            except Exception as e:
                registrar(f"Erro em '{nome}': {type(e).__name__}: {e}")
                self._evento("erro", f"Erro em {nome.lower()} (veja o hydra.log)")
            finally:
                self._tarefa = None
        threading.Thread(target=correr, daemon=True).start()
        return True

    def _com_icones(self, d):
        c = self._cliente
        ic = c.icone_campeao
        for t in d["time"] + d["inimigos"]:
            t["icone"] = ic(t["nome"])
        d["banidos"] = [{"nome": b, "icone": ic(b)} for b in d["banidos"]]
        d["splash"] = c.splash(d["eu"] or (d["picks"][0]["nome"] if d["picks"] else None))
        ban = d["ban"]
        for chave in ("feito", "sugestao"):
            if ban.get(chave):
                ban[chave] = {"nome": ban[chave], "icone": ic(ban[chave])}
        ban["outras"] = [{"nome": o, "icone": ic(o)} for o in ban.get("outras", [])]
        for p in d["picks"]:
            p["icone"] = ic(p["nome"])
        b = d["build"]
        if b:
            b["icone"] = ic(b["campeao"])
            b["itens"] = [{"nome": i, "icone": c.icone_item(i)} for i in b["itens"]]
            b["runas"] = [{"nome": r, "icone": c.icone_runa(r)} for r in b["runas"]]
        return d

    def _fila(self):
        """Fase do cliente fora da seleção, e aceite automático da partida."""
        c = self._cliente
        fase = c.get("/lol-gameflow/v1/gameflow-phase") or "None"
        info = {"fase": fase}
        if fase != "ReadyCheck":
            self._rc_inicio = None
            return info
        rc = c.get("/lol-matchmaking/v1/ready-check") or {}
        resposta = rc.get("playerResponse")  # None, Accepted, Declined
        info["resposta"] = resposta
        if self._rc_inicio is None:
            self._rc_inicio = time.monotonic()  # relógio próprio, não depende do cliente
            registrar(f"Partida encontrada: {rc}")
        if self._cfg["aceitar_automatico"] and resposta == "None":
            if time.monotonic() - self._rc_inicio >= self._cfg["atraso_segundos"]:
                ok = c.post("/lol-matchmaking/v1/ready-check/accept")
                registrar(f"Aceitar partida -> {'ok' if ok else 'cliente recusou o pedido'}")
                if ok:
                    info["resposta"] = "Accepted"
                    self._evento("ok", "Partida aceita")
            else:
                info["resposta"] = "Aceitando"
        return info

    def estado(self):
        d = self._estado()
        if self._cliente.cred and not self._tarefa:
            if not self._cfg.get("historico_importado"):
                self.importar_historico()
            elif (not self._auto_monos_feito and self._monos
                  and time.time() - self._cache_monos.get("atualizado", 0) > 20 * 3600):
                self._auto_monos_feito = True
                self.atualizar_monos()
        d["eventos"], self._eventos = self._eventos, []
        if self._atualizacao:
            d["atualizacao"] = {k: self._atualizacao[k] for k in ("versao", "notas")}
        d["tarefa"] = self._tarefa
        d["fonte"] = self._cfg.get("fonte_build", "minha")
        return d

    def _estado(self):
        self._mu.recarregar()
        aviso = self._mu.erro
        auto = self._cfg["aceitar_automatico"]
        try:
            if not self._cliente.conectado():
                return {"tela": "fechado", "aviso": aviso, "auto": auto}
            sessao = self._cliente.get("/lol-champ-select/v1/session")
            if not sessao:
                self._importado = self._importacao = None
                d = {"tela": "esperando", "aviso": aviso, "auto": auto}
                d.update(self._fila())
                self._acompanhar_partida(d["fase"])
                if d["fase"] in ("GameStart", "InProgress"):
                    meu, ini = self._ultimo_draft or (None, None)
                    d["fichas"] = self._fichas
                    d["plano"] = plano_de_jogo(meu, ini, self._fichas)
                if self._ultima:
                    self._buscar_mortes()
                    u = dict(self._ultima)
                    u["icone"] = self._cliente.icone_campeao(u.get("campeao"))
                    d["ultima"] = u
                return d
            d = analisar(sessao, self._cliente, self._mu)
            if d.get("erro"):
                return {"tela": "erro", "mensagem": d["erro"], "aviso": aviso}
            self._ultima_selecao = {"campeao": d["eu"], "rota": d["rota"],
                                    "inimigos": [i["nome"] for i in d["inimigos"] if i["nome"]]}
            alvo = d["build"]["campeao"] if d.get("build") else None
            d["build_monos"] = self._build_monos(alvo)
            self._ler_draft(d)
            self._importar(d)
            d["historico"] = self._historico_selecao(d)
            d = self._com_icones(d)
            d.pop("_ids_ajustados", None)
            d["ajustes"] = [dict(a, item=self._cliente.por_id("item", a["item"])) for a in d.get("ajustes", [])]
            d.update(tela="selecao", aviso=aviso, auto=auto, importacao=self._importacao)
            return d
        except ConnectionError:
            self._imagens.clear()
            return {"tela": "fechado", "aviso": aviso, "auto": auto}
        except Exception as e:
            return {"tela": "erro", "mensagem": f"{type(e).__name__}: {e}",
                    "aviso": aviso, "auto": auto}

    # ---- importar runas e itens ao travar o campeão

    def _build_monos(self, campeao):
        """Build calculada dos monos para a tela (com nomes e ícones)."""
        if not campeao:
            return None
        cache = self._cache_monos.get("campeoes", {})
        info = next((v for k, v in cache.items() if normalizar(k) == normalizar(campeao)), None)
        cadastrados = next((v for k, v in self._monos.items()
                            if normalizar(k) == normalizar(campeao)), [])
        if not info or not info.get("jogos"):
            return {"vazio": True, "cadastrados": len(cadastrados), "campeao": campeao}
        c = self._cliente
        uso = info.get("uso_itens", {})
        itens = []
        for i in info.get("itens", []):
            x = c.por_id("item", i)
            x["uso"] = uso.get(str(i))
            itens.append(x)
        return {
            "campeao": campeao, "jogos": info["jogos"], "vitorias": info.get("vitorias", 0),
            "taxa": info.get("taxa"), "jogadores": info.get("jogadores", []),
            "itens": itens,
            "runas": [c.por_id("runa", r) for r in info.get("runas", [])],
            "feiticos": [c.por_id("feitico", f) for f in info.get("feiticos", [])],
            "ids_itens": info.get("itens", []), "ids_runas": info.get("runas", []),
        }

    def _ler_draft(self, d):
        """Leitura das composições, picks pelo que falta e ajuste da build."""
        c = self._cliente
        perfil = lambda nome: perfil_campeao(c, c.id_campeao(nome)) if nome else None
        meus = [perfil(t["nome"]) for t in d["time"] if t["nome"]]
        meus_sem_mim = [perfil(t["nome"]) for t in d["time"] if t["nome"] and not t["eu"]]
        inis = [perfil(i["nome"]) for i in d["inimigos"] if i["nome"]]
        meu, ini = ler_comp(meus), ler_comp(inis)
        self._ultimo_draft = (meu, ini)
        nec = necessidades(ler_comp(meus_sem_mim))
        d["draft"] = {"meu": meu, "ini": ini, "alertas": alertas_draft(meu, ini),
                      "precisa": [TEXTO_NECESSIDADE[n] for n in nec]}

        # picks: o que bate com o que falta no time sobe na lista
        if not d["travado"] and nec:
            fora = {normalizar(x) for x in d["banidos"]} | \
                   {normalizar(t["nome"]) for t in d["time"] if t["nome"] and not t["eu"]} | \
                   {normalizar(i["nome"]) for i in d["inimigos"] if i["nome"]}
            candidatos = [p["nome"] for p in d["picks"]] + \
                         [x for x in self._mu.pool(d["rota"]) if normalizar(x) not in fora]
            vistos, novos = set(), []
            for nome in candidatos:
                if normalizar(nome) in vistos:
                    continue
                vistos.add(normalizar(nome))
                pf = perfil(nome)
                bate = [n for n in nec if pf and atende(pf, n)]
                antigo = next((p for p in d["picks"] if normalizar(p["nome"]) == normalizar(nome)), None)
                motivo = antigo["motivo"] if antigo else "Do seu pool"
                if bate:
                    motivo += " e traz " + " e ".join(TEXTO_NECESSIDADE[n] for n in bate)
                novos.append((len(bate) + (2 if antigo and antigo["motivo"] != "Do seu pool" else 0),
                              {"nome": nome, "motivo": motivo}))
            d["picks"] = [p for _, p in sorted(novos, key=lambda x: -x[0])][:4]

        # build adaptada ao time inimigo
        d["ajustes"] = []
        b = d.get("build")
        if b and self._cfg.get("build_adaptativa"):
            bm = d.get("build_monos")
            if self._cfg.get("fonte_build") == "monos" and bm and not bm.get("vazio"):
                ids = list(bm["ids_itens"])
            else:
                ids = [c.id_item(n) for n in b["itens"]]
                ids = [i for i in ids if i]
            aj = ajustes_build(c, perfil(b["campeao"]), ini, ids)
            d["ajustes"] = aj
            d["_ids_ajustados"] = aplicar_ajustes(ids, aj) if aj else None

    def _importar(self, d):
        b = d.get("build")
        if not (d.get("travado") and b):
            return
        fonte = self._cfg.get("fonte_build", "minha")
        bm = d.get("build_monos")
        usar_monos = fonte == "monos" and bm and not bm.get("vazio")
        if usar_monos:
            runas, itens = bm["ids_runas"], bm["ids_itens"]
        else:
            runas, itens = b["runas"], b["itens"]
        if d.get("_ids_ajustados"):
            itens = d["_ids_ajustados"]
        chave = json.dumps([b["campeao"], b["contra"], itens, runas, fonte])
        if chave == self._importado:
            return
        self._importado = chave
        titulo = f"{NOME_PAGINA}: {b['campeao']}"
        if usar_monos:
            titulo += " (monos)"
        elif b["contra"]:
            titulo += f" x {b['contra']}"
        b = dict(b, runas=runas, itens=itens)
        msgs, tudo_ok = [], True
        try:
            if self._cfg.get("importar_runas") and b["runas"]:
                ok, m = importar_runas(self._cliente, titulo, b["runas"])
                msgs.append(m)
                tudo_ok &= ok
            if self._cfg.get("importar_itens") and b["itens"]:
                ok, m = importar_itens(self._cliente, titulo, b["campeao"], b["itens"])
                msgs.append(m)
                tudo_ok &= ok
        except ConnectionError:
            raise
        except Exception as e:
            registrar(f"Erro ao importar: {type(e).__name__}: {e}")
            msgs.append("Erro ao importar (veja o hydra.log)")
            tudo_ok = False
        self._importacao = {"ok": tudo_ok, "texto": " · ".join(msgs)} if msgs else None
        if msgs:
            self._evento("ok" if tudo_ok else "erro",
                         "Runas e itens no cliente" if tudo_ok else msgs[0])

    # ---- histórico

    def _historico_selecao(self, d):
        c = self._cliente
        contra = []
        for ini in d["inimigos"]:
            if ini["nome"]:
                r = self._hist.contra(ini["nome"])
                if r:
                    r.update(nome=ini["nome"], icone=c.icone_campeao(ini["nome"]))
                    contra.append(r)
        meu = self._hist.com(d["eu"]) if d["eu"] else None
        if meu:
            meu.update(nome=d["eu"])
        return {"contra": contra, "meu": meu} if (contra or meu) else None

    def _buscar_mortes(self):
        u = self._ultima
        if "mortes" in u or self._tentativas_mortes > 20 or not u.get("id"):
            return
        self._tentativas_mortes += 1
        if self._tentativas_mortes % 4 != 1:   # tenta a cada ~6 segundos
            return
        eu = self._cliente.get("/lol-summoner/v1/current-summoner") or {}
        mortes = mortes_da_partida(self._cliente, u["id"], eu.get("puuid"))
        if mortes is not None:
            u["mortes"] = mortes
            registrar(f"Mortes da partida {u['id']}: {len(mortes)}")

    def _acompanhar_partida(self, fase):
        if fase in ("GameStart", "InProgress") and not self._fichas_pedidas and not self._tarefa:
            self._fichas_pedidas = True

            def tarefa(progresso):
                self._fichas = montar_fichas(self._cliente, progresso)
                registrar(f"Fichas: {json.dumps(self._fichas, ensure_ascii=False)[:600]}")
            self._rodar_tarefa("Lendo os jogadores da partida", tarefa)
        if fase in ("None", "Lobby", "Matchmaking", "ChampSelect"):
            self._fichas, self._fichas_pedidas = None, False
        if fase in ("GameStart", "InProgress"):
            if self._partida is None:
                self._partida = dict(self._ultima_selecao or {})
                self._partida["tentativas"] = 0
            p = self._partida
            if not p.get("oponente") and p["tentativas"] < 60:
                p["tentativas"] += 1
                vivo = ler_partida_ao_vivo()
                if vivo:
                    eu = vivo["eu"]
                    rota = (eu.get("position") or "").lower()
                    for j in vivo["jogadores"]:
                        if (j.get("team") != eu.get("team") and rota
                                and (j.get("position") or "").lower() == rota):
                            p["oponente"] = self._nome_ao_vivo(j)
                    p["tentativas"] = 99  # já leu, não precisa tentar de novo
                    registrar(f"Partida começou: {p}")
        elif fase in ("PreEndOfGame", "WaitingForStats", "EndOfGame"):
            self._salvar_fim_de_partida()
        elif fase in ("None", "Lobby", "Matchmaking", "ChampSelect"):
            self._partida = None

    def _nome_ao_vivo(self, jogador):
        # rawChampionName vem como "game_character_displayname_Ahri"
        bruto = str(jogador.get("rawChampionName", "")).split("_")[-1]
        cid = self._cliente.id_campeao(bruto)
        return self._cliente.nome(cid) if cid else jogador.get("championName")

    def _salvar_fim_de_partida(self):
        bloco = self._cliente.get("/lol-end-of-game/v1/eog-stats-block")
        if not bloco or not bloco.get("gameId"):
            return
        if self._ultima and self._ultima.get("id") == bloco["gameId"]:
            return
        local = bloco.get("localPlayer") or {}
        st = local.get("stats") or {}
        registrar(f"Fim de partida: chaves {sorted(bloco.keys())} / stats {sorted(st.keys())[:40]}")
        vitoria = st.get("WIN") == 1
        if "WIN" not in st:
            for t in bloco.get("teams", []):
                if t.get("isPlayerTeam"):
                    vitoria = bool(t.get("isWinningTeam"))
        duracao = bloco.get("gameLength") or 0
        cs = (st.get("MINIONS_KILLED") or 0) + (st.get("NEUTRAL_MINIONS_KILLED") or 0)
        p = self._partida or {}
        partida = {
            "id": bloco["gameId"],
            "data": time.strftime("%Y-%m-%d %H:%M"),
            "modo": bloco.get("gameMode"),
            "campeao": self._cliente.nome(local.get("championId")) or p.get("campeao"),
            "rota": p.get("rota"),
            "oponente": p.get("oponente"),
            "inimigos": p.get("inimigos", []),
            "vitoria": vitoria,
            "k": st.get("CHAMPIONS_KILLED", 0), "d": st.get("NUM_DEATHS", 0),
            "a": st.get("ASSISTS", 0), "cs": cs,
            "cs_min": round(cs / (duracao / 60), 1) if duracao else None,
            "dano": st.get("TOTAL_DAMAGE_DEALT_TO_CHAMPIONS"),
            "minutos": round(duracao / 60) if duracao else None,
        }
        self._hist.salvar(partida)
        self._ultima = partida
        self._tentativas_mortes = 0
        if self._cfg.get("visual_ativo"):      # status do chat sempre atualizado
            aplicar_visual(self._cliente, status=texto_status(self._cliente, self._hist))
        self._evento("ok", "Partida salva no seu histórico")
        self._partida = None
        registrar(f"Partida salva: {partida}")

    # ---- chamadas do painel de configurações

    def obter_config(self):
        c = {k: self._cfg.get(k) for k in CONFIG_EDITAVEL}
        c["visual_ativo"] = self._cfg.get("visual_ativo", False)
        return c

    def definir_config(self, chave, valor):
        if chave not in CONFIG_EDITAVEL:
            return False
        if chave == "atraso_segundos":
            valor = max(0, min(8, int(valor)))
        self._cfg[chave] = valor
        if chave == "fonte_build":
            self._importado = None  # reimporta com a nova fonte se já travou
        if chave == "encaixar" and self._encaixe:
            self._encaixe.ligado = bool(valor)
            self._encaixe.ultimo = None
        try:
            salvar_config(self._cfg)
        except OSError:
            pass
        return True

    def campeoes(self):
        try:
            self._cliente._campeoes()
        except Exception:
            pass
        return sorted(self._cliente.campeoes.values())

    def listar_monos(self):
        cache = self._cache_monos.get("campeoes", {})
        lista = []
        for camp, jogadores in sorted(self._monos.items()):
            info = cache.get(camp) or {}
            lista.append({"campeao": camp, "jogadores": jogadores,
                          "icone": self._cliente.icone_campeao(camp) if self._cliente.cred else None,
                          "jogos": info.get("jogos"), "taxa": info.get("taxa")})
        return {"lista": lista, "atualizado": self._cache_monos.get("atualizado", 0)}

    def adicionar_mono(self, campeao, riot_id):
        campeao, riot_id = (campeao or "").strip(), (riot_id or "").strip()
        if not campeao or "#" not in riot_id:
            return "Use o formato Nome#TAG"
        oficial = next((n for n in self.campeoes() if normalizar(n) == normalizar(campeao)), None)
        if self._cliente.campeoes and not oficial:
            return f"Não conheço o campeão {campeao}"
        campeao = oficial or campeao
        lista = self._monos.setdefault(campeao, [])
        if riot_id not in lista:
            lista.append(riot_id)
        salvar_json(ARQ_MONOS, self._monos)
        return None

    def remover_mono(self, campeao, riot_id):
        lista = self._monos.get(campeao, [])
        if riot_id in lista:
            lista.remove(riot_id)
        if not lista:
            self._monos.pop(campeao, None)
        salvar_json(ARQ_MONOS, self._monos)
        return True

    def atualizar_monos(self):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"
        monos = {k: list(v) for k, v in self._monos.items() if v}
        if not monos:
            return "Cadastre pelo menos um mono"

        def tarefa(progresso):
            cache = {"atualizado": time.time(), "campeoes": {}}
            for camp, jogadores in monos.items():
                r = calcular_build_monos(self._cliente, camp, jogadores, progresso)
                if r is not None:
                    cache["campeoes"][camp] = r
            self._cache_monos = cache
            salvar_json(ARQ_MONOS_CACHE, cache)
            total = sum(v.get("jogos", 0) for v in cache["campeoes"].values())
            self._importado = None
            self._evento("ok", f"Builds dos monos atualizadas ({total} partidas)")
        return None if self._rodar_tarefa("Atualizando monos", tarefa) else "Já tem uma tarefa rodando"

    def importar_historico(self):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"

        def tarefa(progresso):
            novas = importar_historico_antigo(self._cliente, self._hist, progresso)
            self._cfg["historico_importado"] = True
            try:
                salvar_config(self._cfg)
            except OSError:
                pass
            self._evento("ok", f"{novas} partidas antigas no seu histórico")
        return None if self._rodar_tarefa("Importando seu histórico", tarefa) else "Já tem uma tarefa rodando"

    # ---- visual Hydra

    def visual_candidatos(self):
        if not self._cliente.cred:
            return None
        return candidatos_visual(self._cliente)

    def aplicar_visual_hydra(self, icone_id, skin_id):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"
        if not self._cfg.get("visual_original"):
            self._cfg["visual_original"] = visual_atual(self._cliente)
        status = texto_status(self._cliente, self._hist)
        erros = aplicar_visual(self._cliente, icone_id, skin_id, status)
        self._cfg["visual_ativo"] = True
        salvar_config(self._cfg)
        registrar(f"Visual Hydra: ícone {icone_id}, fundo {skin_id}, status '{status}', erros {erros}")
        if erros:
            return "Não consegui mudar: " + ", ".join(erros) + " (veja o hydra.log)"
        return None

    def restaurar_visual(self):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"
        o = self._cfg.get("visual_original") or {}
        erros = aplicar_visual(self._cliente, o.get("icone"), o.get("fundo"), o.get("status", ""))
        self._cfg["visual_ativo"] = False
        self._cfg["visual_original"] = None
        salvar_config(self._cfg)
        return ("Não consegui restaurar: " + ", ".join(erros)) if erros else None

    # ---- atualização

    def _checar_atualizacao(self):
        time.sleep(5)
        try:
            self._atualizacao = buscar_versao_nova(self._cfg.get("repositorio") or REPOSITORIO)
            if self._atualizacao:
                registrar(f"Versão nova disponível: {self._atualizacao['versao']}")
        except Exception as e:
            registrar(f"Não consegui checar atualização: {e}")

    def versao(self):
        return {"atual": VERSAO, "nova": self._atualizacao["versao"] if self._atualizacao else None,
                "repositorio": self._cfg.get("repositorio") or REPOSITORIO}

    def verificar_atualizacao(self):
        try:
            self._atualizacao = buscar_versao_nova(self._cfg.get("repositorio") or REPOSITORIO)
        except Exception as e:
            registrar(f"Checar atualização: {e}")
            return {"erro": "Não consegui falar com o GitHub agora"}
        return self.versao()

    def atualizar(self):
        info = self._atualizacao
        if not info:
            return "Você já está na versão mais nova"

        def tarefa(progresso):
            instalar_atualizacao(info, progresso)
            self._evento("ok", f"Hydra {info['versao']} instalado. Reabrindo…")
            time.sleep(1.5)
            subprocess.Popen([sys.executable, os.path.join(PASTA, "hydra.py")], cwd=PASTA)
            if self._janela:
                self._janela.destroy()
        return None if self._rodar_tarefa("Atualizando o Hydra", tarefa) else "Já tem uma tarefa rodando"

    def assistir_morte(self, gid, segundo):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"

        def tarefa(progresso):
            abrir_replay_em(self._cliente, gid, int(segundo), progresso)
            self._evento("ok", "Replay aberto 15 segundos antes da morte")
        return None if self._rodar_tarefa("Preparando o replay", tarefa) else "Já tem uma tarefa rodando"

    def status_replay(self):
        if not self._cliente.cred:
            return None
        return replay_api_ativa(self._cliente)

    def ativar_replay(self):
        if not self._cliente.cred:
            return "Abra o cliente do LoL primeiro"
        return ativar_replay_api(self._cliente)

    def alternar_aceitar(self):
        self._cfg["aceitar_automatico"] = not self._cfg["aceitar_automatico"]
        try:
            salvar_config(self._cfg)
        except OSError:
            pass
        return self._cfg["aceitar_automatico"]

    def imagem(self, caminho):
        """Baixa uma imagem do cliente e devolve como data URI (com cache)."""
        if not caminho:
            return None
        if caminho in self._imagens:
            return self._imagens[caminho]
        uri = None
        try:
            dados, tipo = self._cliente.bruto(caminho)
            if not dados:
                dados, tipo = self._cliente.bruto(caminho.lower())
            if dados:
                tipo = tipo.split(";")[0] or ("image/jpeg" if caminho.endswith(".jpg")
                                              else "image/png")
                uri = f"data:{tipo};base64,{base64.b64encode(dados).decode()}"
        except Exception:
            uri = None
        self._imagens[caminho] = uri
        return uri

    def abrir_matchups(self):
        if os.path.exists(ARQ_MATCHUPS):
            os.startfile(ARQ_MATCHUPS)

    def minimizar(self):
        self._janela.minimize()

    def fechar(self):
        self._janela.destroy()


def main():
    if not os.path.exists(ARQ_INTERFACE):
        print("interface.html não encontrado. Deixe ele na mesma pasta do hydra.py.")
        input("Enter para sair...")
        return
    api = Api()
    api._janela = webview.create_window(
        "Hydra", ARQ_INTERFACE, js_api=api,
        width=400, height=760, min_size=(360, 480),
        on_top=True, frameless=True, easy_drag=False,
        background_color="#0c0809",
    )
    if sys.platform == "win32":
        api._encaixe = Encaixe(api._janela, largura=400)
        api._encaixe.ligado = bool(api._cfg.get("encaixar", True))
        threading.Thread(target=api._encaixe.rodar, daemon=True).start()
    webview.start()


if __name__ == "__main__":
    main()
