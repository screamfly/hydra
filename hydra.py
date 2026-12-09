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

VERSAO = "1.2.0"
# Repositório no GitHub de onde vêm as atualizações, no formato "usuario/repositorio".
# Também dá para definir em config.json, na chave "repositorio".
REPOSITORIO = "screamfly/hydra"

# Rodando como Hydra.exe (PyInstaller): os dados ficam ao lado do .exe e a tela vem
# de dentro dele. Rodando como hydra.py: tudo na pasta do arquivo.
EXE = getattr(sys, "frozen", False)
PASTA = os.path.dirname(sys.executable) if EXE else os.path.dirname(os.path.abspath(__file__))
RECURSOS = getattr(sys, "_MEIPASS", PASTA)
ARQ_MATCHUPS = os.path.join(PASTA, "meus_matchups.json")
ARQ_INTERFACE = os.path.join(RECURSOS, "interface.html")
if not os.path.exists(ARQ_MATCHUPS) and os.path.exists(os.path.join(RECURSOS, "meus_matchups.json")):
    import shutil as _shutil   # primeira vez: copia o exemplo para a pasta do usuário
    _shutil.copy(os.path.join(RECURSOS, "meus_matchups.json"), ARQ_MATCHUPS)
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
    # Mostra "Jogando Hydra" no seu perfil do Discord (precisa do Discord aberto no PC)
    "status_discord": True,
    # Visual Hydra (ícone, fundo e status) e o que você usava antes
    "visual_ativo": False,
    "visual_original": None,
    # Seleção automática: marca o ban e o pick sugeridos e, se ligado,
    # confirma quando faltam "confirmar_com" segundos (dá tempo de você trocar)
    "auto_banir": False,
    "auto_escolher": False,
    "auto_confirmar": False,
    "confirmar_com": 0,          # 0 = confirma logo depois de marcar
    "auto_pick_rotas": {}, "auto_ban_rotas": {},
    # Seus campeões escolhidos antes da seleção, em ordem: se o 1º sumir, vai o 2º...
    "auto_pick_lista": [],
    "auto_ban_lista": [],
    # Se nenhum da sua lista estiver livre, usa a sugestão do Hydra
    "auto_usar_sugestao": True,
    # Atalho que mostra/esconde o Hydra da seleção de campeões ao fim da partida
    "atalho_ligado": True,
    "atalho_partida": "Ctrl+Tab",
    "historico_importado": False,
    "boas_vindas_feitas": False,
}

# Chaves que a tela pode mudar pelo painel de configurações
CONFIG_EDITAVEL = {"aceitar_automatico", "importar_runas", "importar_itens",
                   "atraso_segundos", "fonte_build", "build_adaptativa", "encaixar",
                   "status_discord", "atalho_ligado", "atalho_partida",
                   "auto_banir", "auto_escolher", "auto_confirmar", "confirmar_com",
                   "auto_pick_lista", "auto_ban_lista", "auto_usar_sugestao",
                   "auto_pick_rotas", "auto_ban_rotas"}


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
                    cid = c.get("id", -1)
                    if 0 < cid < 3000:          # acima disso são versões de modos especiais (ex.: 60038)
                        self.campeoes[cid] = c["name"]
                        for chave in (normalizar(c["name"]), normalizar(c.get("alias"))):
                            if chave and (chave not in self.ids or cid < self.ids[chave]):
                                self.ids[chave] = cid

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
        nome_j = p.get("gameName") and f"{p.get('gameName')}#{p.get('tagLine', '')}" or None
        time.append({
            "nome": cliente.nome(p.get("championId") or p.get("championPickIntent")),
            "travado": travado,
            "eu": p is eu,
            "puuid": p.get("puuid") or None,
            "championId": p.get("championId") or p.get("championPickIntent") or None,
            "jogador": nome_j,
            "posicao": (p.get("assignedPosition") or "").lower() or None,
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
NOME_PAGINA_RUNAS = "Hydra - Runas"
POSICAO_RECOMENDADA = {"top": "TOP", "jungle": "JUNGLE", "middle": "MIDDLE", "bottom": "BOTTOM", "utility": "UTILITY"}


def runas_recomendadas(cliente, cid, rota):
    """A página que o próprio cliente recomenda para o campeão na rota
    (a mesma do botão de runas recomendadas da seleção)."""
    if not cid:
        return None
    for pos in (POSICAO_RECOMENDADA.get(rota or "", "NONE"), "NONE"):
        r = cliente.get(f"/lol-perks/v1/recommended-pages/champion/{cid}/position/{pos}/map/11")
        for pg in r if isinstance(r, list) else []:
            perks = [x.get("id") if isinstance(x, dict) else x for x in pg.get("perks") or []]
            if len(perks) >= 9 and pg.get("primaryPerkStyleId") and pg.get("secondaryPerkStyleId"):
                return {"primaryStyleId": pg["primaryPerkStyleId"], "subStyleId": pg["secondaryPerkStyleId"],
                        "selectedPerkIds": perks[:9], "current": True}
    return None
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


def importar_runas(cliente, titulo, nomes, pagina_pronta=None):
    """Cria (ou recria) a página "Hydra - Runas" e deixa ela ativa."""
    if pagina_pronta:
        pagina, faltando = dict(pagina_pronta), []
    else:
        pagina, faltando = montar_pagina_runas(cliente, nomes)
    if not pagina:
        return False, "Não consegui ler as runas do cliente"
    for p in cliente.get("/lol-perks/v1/pages") or []:
        if str(p.get("name", "")).startswith(NOMES_ANTIGOS) and p.get("isDeletable", True):
            cliente.enviar("DELETE", f"/lol-perks/v1/pages/{p['id']}")
    pagina["name"] = titulo[:25]
    ok, resp = cliente.enviar("POST", "/lol-perks/v1/pages", pagina)
    registrar(f"Runas '{titulo}' {pagina} -> {'ok' if ok else resp}")
    if not ok and "Max pages" in str(resp):
        # sem espaço para página nova: usa a página que está selecionada agora
        # (ela passa a se chamar "Hydra - Runas" e é reaproveitada nas próximas vezes)
        atual = cliente.get("/lol-perks/v1/currentpage") or {}
        if atual.get("id") and atual.get("isEditable", True) and atual.get("isDeletable", True):
            ok, resp = cliente.enviar("PUT", f"/lol-perks/v1/pages/{atual['id']}", dict(pagina, id=atual["id"]))
            registrar(f"Runas na página atual ({atual.get('name')}) -> {'ok' if ok else resp}")
            if ok:
                return True, "Runas importadas na sua página atual (limite de páginas)"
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


def comparar_com_media(partidas, ultima):
    """A última partida contra a média das anteriores com o mesmo campeão (ou de todas, se forem poucas)."""
    if not ultima:
        return None
    antes = [p for p in partidas if p.get("id") != ultima.get("id")][-40:]
    mesmas = [p for p in antes if p.get("campeao") == ultima.get("campeao")]
    base, rotulo = (mesmas, f"suas partidas de {ultima.get('campeao')}") if len(mesmas) >= 5 else (antes, "suas últimas partidas")
    if len(base) < 3:
        return None

    def media(chave):
        vals = [p.get(chave) for p in base if isinstance(p.get(chave), (int, float))]
        return sum(vals) / len(vals) if vals else None

    def kda(p):
        return ((p.get("k") or 0) + (p.get("a") or 0)) / max(1, p.get("d") or 0)
    itens = []
    for nome, valor, med, maior_melhor, fmt in (
            ("CS por minuto", ultima.get("cs_min"), media("cs_min"), True, "{:.1f}"),
            ("KDA", kda(ultima), sum(kda(p) for p in base) / len(base), True, "{:.2f}"),
            ("Mortes", ultima.get("d"), media("d"), False, "{:.1f}"),
            ("Dano em campeões", ultima.get("dano"), media("dano"), True, "{:,.0f}")):
        if valor is None or med is None:
            continue
        dif = (valor - med) / med * 100 if med else 0
        bom = dif >= 0 if maior_melhor else dif <= 0
        itens.append({"nome": nome, "valor": fmt.format(valor).replace(",", "."), "media": fmt.format(med).replace(",", "."),
                      "dif": round(dif), "bom": bom})
    return {"base": rotulo, "jogos": len(base), "itens": itens}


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
    """Partidas de Summoner's Rift do jogador, lidas de 20 em 20 (o cliente entrega em páginas)."""
    jogos, vistos, ini = [], set(), 0
    while ini < quantas:
        fim = min(ini + 20, quantas)
        r = cliente.get(f"/lol-match-history/v1/products/lol/{puuid}/matches"
                        f"?begIndex={ini}&endIndex={fim}") or {}
        lote = (r.get("games") or {}).get("games") or []
        novos = [j for j in lote if j.get("gameId") not in vistos]
        if not novos:
            break
        for j in novos:
            vistos.add(j.get("gameId"))
        jogos += novos
        if len(lote) < fim - ini:
            break
        ini = fim
    return [j for j in jogos if j.get("gameMode") == "CLASSIC"]


def venceu(jogo, p):
    """Vitória do participante: o resumo de outros jogadores às vezes não traz stats.win."""
    st = p.get("stats") or {}
    if "win" in st:
        return bool(st["win"])
    t = next((t for t in jogo.get("teams") or [] if t.get("teamId") == p.get("teamId")), None)
    return bool(t) and t.get("win") in ("Win", True)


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



# ---------------------------------------------------------------- API oficial da Riot (opcional)
# A chave fica só no config.json do seu PC. Ela nunca aparece no log nem vai para a tela.

ARQ_RIOT_CACHE = os.path.join(PASTA, "riot_cache.json")
PLATAFORMAS = {"BR": ("br1", "americas"), "NA": ("na1", "americas"), "LAN": ("la1", "americas"),
               "LA1": ("la1", "americas"), "LAS": ("la2", "americas"), "LA2": ("la2", "americas"),
               "OCE": ("oc1", "sea"), "OC1": ("oc1", "sea"), "EUW": ("euw1", "europe"),
               "EUNE": ("eun1", "europe"), "TR": ("tr1", "europe"), "RU": ("ru", "europe"),
               "KR": ("kr", "asia"), "JP": ("jp1", "asia"), "PH": ("ph2", "sea"), "SG": ("sg2", "sea"),
               "TH": ("th2", "sea"), "TW": ("tw2", "sea"), "VN": ("vn2", "sea"), "ME": ("me1", "europe")}


class ChaveRiotInvalida(Exception):
    """A chave venceu (as de desenvolvimento duram 24 horas) ou foi digitada errada."""


class RiotAPI:
    """Cliente simples da API da Riot, respeitando o limite da chave de desenvolvimento
    (20 pedidos por segundo e 100 a cada 2 minutos)."""

    def __init__(self, chave, regiao="BR"):
        self.chave = (chave or "").strip()
        self.plataforma, self.continente = PLATAFORMAS.get((regiao or "BR").upper(), ("br1", "americas"))
        self.pedidos = []                      # horários dos últimos pedidos
        self.trava = threading.Lock()
        self.cache = ler_json(ARQ_RIOT_CACHE, {"partidas": {}})
        self.vencida = False

    def _esperar_vez(self):
        with self.trava:
            while True:
                agora = time.time()
                self.pedidos = [t for t in self.pedidos if agora - t < 121]
                ultimo_seg = [t for t in self.pedidos if agora - t < 1.05]
                if len(self.pedidos) < 95 and len(ultimo_seg) < 18:
                    self.pedidos.append(agora)
                    return
                time.sleep(0.25)

    def get(self, caminho, continente=False):
        if not self.chave or self.vencida:
            raise ChaveRiotInvalida()
        host = self.continente if continente else self.plataforma
        url = f"https://{host}.api.riotgames.com{caminho}"
        for tentativa in range(4):
            self._esperar_vez()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.chave, "User-Agent": "Hydra"})
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    self.vencida = True
                    raise ChaveRiotInvalida()
                if e.code == 404:
                    return None
                if e.code == 429:
                    espera = float(e.headers.get("Retry-After") or 5)
                    registrar(f"Riot API: limite atingido, esperando {espera:.0f}s")
                    time.sleep(min(espera, 120))
                    continue
                if e.code >= 500:
                    time.sleep(2)
                    continue
                return None
            except (urllib.error.URLError, TimeoutError, OSError):
                time.sleep(2)
        return None

    def testar(self):
        """True se a chave funciona agora."""
        return self.get("/lol/status/v4/platform-data") is not None

    def ids_partidas(self, puuid, quantas=100, fila=None):
        q = f"?start=0&count={min(100, quantas)}" + (f"&queue={fila}" if fila else "")
        return self.get(f"/lol/match/v5/matches/by-puuid/{puuid}/ids{q}", continente=True) or []

    def partida(self, mid):
        """Partida completa, já no mesmo formato do histórico do cliente. Fica guardada no PC."""
        guardada = self.cache["partidas"].get(mid)
        if guardada:
            return guardada
        bruta = self.get(f"/lol/match/v5/matches/{mid}", continente=True)
        if not bruta:
            return None
        jogo = riot_para_cliente(bruta)
        self.cache["partidas"][mid] = jogo
        if len(self.cache["partidas"]) > 1500:          # não deixa o arquivo crescer sem fim
            for velho in list(self.cache["partidas"])[:300]:
                self.cache["partidas"].pop(velho, None)
        return jogo

    def habilidades(self, mid, puuid):
        """Ordem em que o jogador subiu as habilidades (ex.: "QWEQQRQ..."). Guardada no PC."""
        guardadas = self.cache.setdefault("habilidades", {})
        chave = f"{mid}:{puuid}"
        if chave in guardadas:
            return guardadas[chave]
        tl = self.get(f"/lol/match/v5/matches/{mid}/timeline", continente=True)
        if not tl:
            return None
        info = tl.get("info") or {}
        pid = next((p.get("participantId") for p in info.get("participants") or [] if p.get("puuid") == puuid), None)
        if pid is None:
            ids = (tl.get("metadata") or {}).get("participants") or []
            pid = ids.index(puuid) + 1 if puuid in ids else None
        seq = ""
        for q in info.get("frames") or []:
            for ev in q.get("events") or []:
                if ev.get("type") == "SKILL_LEVEL_UP" and ev.get("participantId") == pid and ev.get("levelUpType", "NORMAL") == "NORMAL":
                    seq += "QWER"[(ev.get("skillSlot") or 1) - 1]
        guardadas[chave] = seq
        return seq

    def salvar_cache(self):
        salvar_json(ARQ_RIOT_CACHE, self.cache)


def riot_para_cliente(m):
    """Converte uma partida da Match-V5 para o formato do histórico do cliente (o resto do Hydra já lê esse)."""
    info = m.get("info") or {}
    participantes, ids = [], []
    for i, p in enumerate(info.get("participants") or [], 1):
        perks = p.get("perks") or {}
        estilos = perks.get("styles") or []
        prim = estilos[0] if estilos else {}
        sec = estilos[1] if len(estilos) > 1 else {}
        escolhas = [x.get("perk") for x in prim.get("selections") or []] + \
                   [x.get("perk") for x in sec.get("selections") or []]
        sp = perks.get("statPerks") or {}
        st = {"win": bool(p.get("win")), "kills": p.get("kills", 0), "deaths": p.get("deaths", 0),
              "assists": p.get("assists", 0), "champLevel": p.get("champLevel"),
              "totalMinionsKilled": p.get("totalMinionsKilled", 0),
              "neutralMinionsKilled": p.get("neutralMinionsKilled", 0),
              "totalDamageDealtToChampions": p.get("totalDamageDealtToChampions"),
              "perkPrimaryStyle": prim.get("style"), "perkSubStyle": sec.get("style"),
              "statPerk0": sp.get("offense"), "statPerk1": sp.get("flex"), "statPerk2": sp.get("defense")}
        for k in range(7):
            st[f"item{k}"] = p.get(f"item{k}") or 0
        for k, perk in enumerate(escolhas[:6]):
            st[f"perk{k}"] = perk
        posicao = p.get("teamPosition") or p.get("individualPosition") or ""
        lane, role = {"TOP": ("TOP", "SOLO"), "JUNGLE": ("JUNGLE", "NONE"), "MIDDLE": ("MIDDLE", "SOLO"),
                      "BOTTOM": ("BOTTOM", "DUO_CARRY"), "UTILITY": ("BOTTOM", "DUO_SUPPORT")}.get(posicao, ("NONE", "NONE"))
        participantes.append({"participantId": i, "championId": p.get("championId"), "teamId": p.get("teamId"),
                              "spell1Id": p.get("summoner1Id"), "spell2Id": p.get("summoner2Id"),
                              "stats": st, "timeline": {"lane": lane, "role": role}})
        ids.append({"participantId": i, "player": {"puuid": p.get("puuid"), "gameName": p.get("riotIdGameName"),
                                                   "tagLine": p.get("riotIdTagline")}})
    return {"gameId": info.get("gameId"), "gameCreation": info.get("gameCreation"),
            "gameDuration": info.get("gameDuration"), "queueId": info.get("queueId"),
            "gameMode": info.get("gameMode"), "participants": participantes, "participantIdentities": ids,
            "teams": [{"teamId": t.get("teamId"), "win": "Win" if t.get("win") else "Fail"} for t in info.get("teams") or []]}


def revisao_riot(riot, game_id, puuid):
    """Revisão da partida pela Match-V5 + timeline: você contra o seu oponente de rota."""
    mid = f"{riot.plataforma.upper()}_{game_id}"
    m = riot.get(f"/lol/match/v5/matches/{mid}", continente=True)
    if not m:
        return None
    tl = riot.get(f"/lol/match/v5/matches/{mid}/timeline", continente=True) or {}
    ps = (m.get("info") or {}).get("participants") or []
    eu = next((p for p in ps if p.get("puuid") == puuid), None)
    if not eu:
        return None
    pos = eu.get("teamPosition")
    rival = next((p for p in ps if p.get("teamId") != eu.get("teamId") and pos and p.get("teamPosition") == pos), None)
    time_ = [p for p in ps if p.get("teamId") == eu.get("teamId")]
    abates_time = sum(p.get("kills", 0) for p in time_) or 1
    dano_time = sum(p.get("totalDamageDealtToChampions", 0) for p in time_) or 1
    quadros = (tl.get("info") or {}).get("frames") or []

    def no_minuto(p, minuto, campo):
        if not p or len(quadros) <= minuto:
            return None
        pf = (quadros[minuto].get("participantFrames") or {}).get(str(p.get("participantId"))) or {}
        if campo == "cs":
            return (pf.get("minionsKilled") or 0) + (pf.get("jungleMinionsKilled") or 0)
        return pf.get(campo)

    def linha(nome, meu, dele, maior_melhor=True, fmt="{}"):
        if meu is None:
            return None
        f = lambda v: f"{v:,}".replace(",", ".") if isinstance(v, int) else fmt.format(v)
        r = {"nome": nome, "eu": f(meu), "rival": f(dele) if dele is not None else None}
        if dele is not None and meu != dele:
            r["bom"] = (meu > dele) == maior_melhor
        return r
    itens = [
        linha("CS aos 10 min", no_minuto(eu, 10, "cs"), no_minuto(rival, 10, "cs")),
        linha("Ouro aos 15 min", no_minuto(eu, 15, "totalGold"), no_minuto(rival, 15, "totalGold")),
        linha("Experiência aos 15 min", no_minuto(eu, 15, "xp"), no_minuto(rival, 15, "xp")),
        linha("Placar de visão", eu.get("visionScore"), rival and rival.get("visionScore")),
        linha("Sentinelas colocadas", eu.get("wardsPlaced"), rival and rival.get("wardsPlaced")),
        linha("Dano em campeões", eu.get("totalDamageDealtToChampions"), rival and rival.get("totalDamageDealtToChampions")),
        linha("Dano recebido", eu.get("totalDamageTaken"), rival and rival.get("totalDamageTaken"), maior_melhor=False),
    ]
    kp = min(100, round(100 * (eu.get("kills", 0) + eu.get("assists", 0)) / abates_time))
    parte_dano = round(100 * eu.get("totalDamageDealtToChampions", 0) / dano_time)
    return {"rival": rival.get("championName") if rival else None,
            "participacao": kp, "parte_dano": parte_dano,
            "itens": [i for i in itens if i]}


def partidas_dos_monos_riot(riot, puuid, cid, quantas=40, progresso=None):
    """Até `quantas` partidas recentes do jogador com o campeão, pela API da Riot."""
    achadas = []
    ids = riot.ids_partidas(puuid, 100)
    for n, mid in enumerate(ids):
        if len(achadas) >= quantas:
            break
        if progresso:
            progresso(n, len(ids))
        jogo = riot.partida(mid)
        if not jogo or jogo.get("gameMode") != "CLASSIC":
            continue
        p = participante_do(jogo, puuid)
        if p and p.get("championId") == cid:
            if len(achadas) < 15:            # 15 partidas bastam para a ordem de habilidades
                try:
                    p = dict(p, habilidades=riot.habilidades(mid, puuid))
                except ChaveRiotInvalida:
                    raise
                except Exception:
                    pass
            achadas.append((jogo, p))
    riot.salvar_cache()
    return achadas, len(ids)


def ordem_habilidades(sequencias):
    """Das sequências de cada partida, a ordem de maximizar (Q > E > W) e os 3 primeiros pontos mais comuns."""
    maxs, inicios = [], []
    for seq in sequencias:
        if not seq or len(seq) < 9:
            continue
        cont, ordem = {"Q": 0, "W": 0, "E": 0}, []
        for c in seq:
            if c in cont:
                cont[c] += 1
                if cont[c] == 5 and c not in ordem:
                    ordem.append(c)
        resto = sorted((c for c in "QWE" if c not in ordem), key=lambda c: -cont[c])
        maxs.append("".join(ordem + resto))
        inicios.append(seq[:3])
    if not maxs:
        return None
    m = mais_comum(maxs)
    return {"maximizar": list(m), "inicio": list(mais_comum(inicios)),
            "jogos": len(maxs), "taxa": round(100 * maxs.count(m) / len(maxs))}


def calcular_build_monos(cliente, campeao, jogadores, progresso=None, riot=None):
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
        if riot:
            try:
                def passo(n, total, rid=rid, i=i):
                    if progresso:
                        progresso(f"{campeao}: lendo {rid} pela Riot ({n + 1}/{total})", i, len(jogadores))
                achadas, total = partidas_dos_monos_riot(riot, puuid, cid, 40, passo)
                registrar(f"Monos (Riot): {rid} tem {total} partidas recentes, {len(achadas)} de {campeao}")
                jogos_campeao += achadas
                continue
            except ChaveRiotInvalida:
                registrar("Monos: a chave da Riot venceu, lendo pelo cliente")
                riot = None
        recentes = partidas_do_jogador(cliente, puuid, 100)
        com_ele = [j for j in recentes if (participante_do(j, puuid) or {}).get("championId") == cid][:40]
        registrar(f"Monos: {rid} tem {len(recentes)} partidas recentes, {len(com_ele)} de {campeao}")
        for n, jogo in enumerate(com_ele):
            if progresso:
                progresso(f"{campeao}: lendo {rid} ({n + 1}/{len(com_ele)})", i, len(jogadores))
            # a partida completa traz itens, runas e o resultado certos
            completo = cliente.get(f"/lol-match-history/v1/games/{jogo.get('gameId')}") or jogo
            p = participante_do(completo, puuid) or participante_do(jogo, puuid)
            if p:
                jogos_campeao.append((completo, p))
            time.sleep(0.08)
    if not jogos_campeao:
        return {"jogos": 0, "jogadores": nomes_ok}

    vitorias = sum(1 for j, p in jogos_campeao if venceu(j, p))
    jogos_campeao = [p for _, p in jogos_campeao]
    st = [p.get("stats") or {} for p in jogos_campeao]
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
    feiticos = mais_comum([tuple(sorted(x for x in (p.get("spell1Id"), p.get("spell2Id")) if x))
                           for p in jogos_campeao if p.get("spell1Id") or p.get("spell2Id")])
    runas = []
    if pagina:
        runas = [x for x in pagina[2] if x] + [x for x in pagina[3] if x]
    habilidades = ordem_habilidades([p.get("habilidades") for p in jogos_campeao if p.get("habilidades")])
    return {
        "habilidades": habilidades,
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
    v, d = fila.get("wins") or 0, fila.get("losses") or 0
    return {"texto": t, "pdl": fila.get("leaguePoints"), "tier": tier,
            "vitorias": v, "derrotas": d, "taxa": round(100 * v / (v + d)) if v + d else None}


FILAS = {420: "Solo/Duo", 440: "Flex", 400: "Normal", 430: "Normal", 490: "Partida rápida",
         450: "ARAM", 1700: "Arena", 1900: "URF", 900: "ARURF", 0: "Personalizada", 830: "Co-op vs IA",
         840: "Co-op vs IA", 850: "Co-op vs IA", 870: "Co-op vs IA", 880: "Co-op vs IA", 890: "Co-op vs IA"}


def elo_da_fila(fila):
    tier = (fila or {}).get("tier")
    if not tier or tier in ("NONE", ""):
        return None
    nomes = {"IRON": "Ferro", "BRONZE": "Bronze", "SILVER": "Prata", "GOLD": "Ouro",
             "PLATINUM": "Platina", "EMERALD": "Esmeralda", "DIAMOND": "Diamante",
             "MASTER": "Mestre", "GRANDMASTER": "Grão-Mestre", "CHALLENGER": "Desafiante"}
    div = fila.get("division")
    t = nomes.get(tier, tier.title())
    if div and div not in ("NA", "") and tier not in ("MASTER", "GRANDMASTER", "CHALLENGER"):
        t += f" {div}"
    v, d = fila.get("wins") or 0, fila.get("losses") or 0
    return {"texto": t, "pdl": fila.get("leaguePoints"), "tier": tier,
            "vitorias": v, "derrotas": d, "taxa": round(100 * v / (v + d)) if v + d else None}


def resumo_de_jogos(cliente, puuid, jogos):
    """Partidas, campeões e médias de uma lista de partidas (formato do cliente)."""
    jogos = sorted(jogos, key=lambda j: j.get("gameCreation") or 0, reverse=True)
    partidas, por_camp = [], {}
    for j in jogos:
        p = participante_do(j, puuid)
        if not p:
            continue
        st = p.get("stats") or {}
        nome = cliente.nome(p.get("championId"))
        minutos = max(1, (j.get("gameDuration") or 0) / 60)
        cs = (st.get("totalMinionsKilled") or 0) + (st.get("neutralMinionsKilled") or 0)
        k, d, a = st.get("kills") or 0, st.get("deaths") or 0, st.get("assists") or 0
        remake = (j.get("gameDuration") or 0) < 300
        ganhou = venceu(j, p)
        partidas.append({
            "id": j.get("gameId"), "campeao": nome, "icone": cliente.icone_campeao(nome),
            "vitoria": ganhou, "remake": remake, "fila": FILAS.get(j.get("queueId"), (j.get("gameMode") or "").title()),
            "k": k, "d": d, "a": a, "kda": round((k + a) / max(1, d), 2), "cs": cs, "cs_min": round(cs / minutos, 1),
            "minutos": round(minutos), "quando": (j.get("gameCreation") or 0) // 1000, "nivel": st.get("champLevel"),
            "itens": [cliente.por_id("item", st.get(f"item{i}")) for i in range(7) if st.get(f"item{i}")],
        })
        if not remake:
            c = por_camp.setdefault(nome, {"nome": nome, "icone": cliente.icone_campeao(nome), "jogos": 0, "vitorias": 0,
                                          "k": 0, "d": 0, "a": 0})
            c["jogos"] += 1
            c["vitorias"] += int(ganhou)
            c["k"] += k; c["d"] += d; c["a"] += a
    campeoes = sorted(por_camp.values(), key=lambda c: (-c["jogos"], -c["vitorias"]))[:6]
    for c in campeoes:
        c["taxa"] = round(100 * c["vitorias"] / c["jogos"])
        c["kda"] = round((c["k"] + c["a"]) / max(1, c["d"]), 2)
    validas = [p for p in partidas if not p["remake"]]
    v = sum(1 for p in validas if p["vitoria"])
    resumo = None
    if validas:
        n = len(validas)
        resumo = {"jogos": n, "vitorias": v, "derrotas": n - v, "taxa": round(100 * v / n),
                  "k": round(sum(p["k"] for p in validas) / n, 1), "d": round(sum(p["d"] for p in validas) / n, 1),
                  "a": round(sum(p["a"] for p in validas) / n, 1),
                  "kda": round(sum(p["k"] + p["a"] for p in validas) / max(1, sum(p["d"] for p in validas)), 2)}
    return {"partidas": partidas, "campeoes": campeoes, "resumo": resumo}


def filas_de(cliente, puuid):
    filas = (cliente.get(f"/lol-ranked/v1/ranked-stats/{puuid}") or {}).get("queueMap") or {}
    return elo_da_fila(filas.get("RANKED_SOLO_5x5")), elo_da_fila(filas.get("RANKED_FLEX_SR"))


def montar_perfil(cliente):
    """O seu resumo, estilo op.gg: elo, últimas 20 partidas e campeões mais jogados."""
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    puuid = eu.get("puuid")
    if not puuid:
        return None
    solo, flex = filas_de(cliente, puuid)
    r = cliente.get("/lol-match-history/v1/products/lol/current-summoner/matches?begIndex=0&endIndex=20") or {}
    jogos = (r.get("games") or {}).get("games") or []
    return {"nome": eu.get("gameName") or eu.get("displayName"), "tag": eu.get("tagLine"),
            "nivel": eu.get("summonerLevel"),
            "icone": f"/lol-game-data/assets/v1/profile-icons/{eu.get('profileIconId', 29)}.jpg",
            "solo": solo, "flex": flex, "eu": True, **resumo_de_jogos(cliente, puuid, jogos)}


def buscar_perfil(cliente, riot_id, riot=None):
    """Perfil de qualquer jogador pelo Riot ID (Nome#TAG), como a busca do Porofessor."""
    puuid = achar_puuid(cliente, riot_id)
    if not puuid and riot and "#" in riot_id:
        nome, tag = riot_id.rsplit("#", 1)
        try:
            conta = riot.get(f"/riot/account/v1/accounts/by-riot-id/{urllib.parse.quote(nome)}/{urllib.parse.quote(tag)}",
                             continente=True) or {}
            puuid = conta.get("puuid")
        except ChaveRiotInvalida:
            pass
    if not puuid:
        return None
    conta = cliente.get(f"/lol-summoner/v2/summoners/puuid/{puuid}") or {}
    jogos, fonte = [], "cliente"
    if riot:
        try:
            for mid in riot.ids_partidas(puuid, 15):
                j = riot.partida(mid)
                if j:
                    jogos.append(j)
            riot.salvar_cache()
            fonte = "riot"
        except ChaveRiotInvalida:
            jogos = []
    if not jogos:
        jogos = partidas_do_jogador(cliente, puuid, 20)
    solo, flex = filas_de(cliente, puuid)
    nome, _, tag = riot_id.partition("#")
    ao_vivo = None
    if riot:
        try:
            r = times_do_espectador(riot, puuid)
            if r:
                ao_vivo = r[1]
        except ChaveRiotInvalida:
            pass
    return {"puuid": puuid, "ao_vivo": ao_vivo,"nome": conta.get("gameName") or nome, "tag": conta.get("tagLine") or tag, "nivel": conta.get("summonerLevel"),
            "icone": f"/lol-game-data/assets/v1/profile-icons/{conta.get('profileIconId', 29)}.jpg",
            "solo": solo, "flex": flex, "eu": False, "fonte": fonte, **resumo_de_jogos(cliente, puuid, jogos)}


def maestria(riot, puuid, cid):
    """Maestria do jogador com o campeão (precisa da chave da Riot)."""
    if not (riot and puuid and cid):
        return None
    try:
        m = riot.get(f"/lol/champion-mastery/v4/champion-masteries/by-puuid/{puuid}/by-champion/{cid}")
    except ChaveRiotInvalida:
        return None
    if not m:
        return {"nivel": 0, "pontos": 0}
    return {"nivel": m.get("championLevel", 0), "pontos": m.get("championPoints", 0),
            "ultima": (m.get("lastPlayTime") or 0) // 1000}


def pontos_curto(n):
    return f"{n / 1_000_000:.1f} mi".replace(".", ",") if n >= 1_000_000 else f"{round(n / 1000)} mil" if n >= 1000 else str(n)


def ficha_jogador(cliente, jog, meus_jogos_ids, riot=None):
    puuid, cid = jog.get("puuid"), jog.get("championId")
    jogos = sorted(partidas_do_jogador(cliente, puuid, 20) if puuid else [],
                   key=lambda j: j.get("gameCreation") or 0, reverse=True)
    meus = []
    for j in jogos:
        p = participante_do(j, puuid)
        if p:
            meus.append((j, p))
    vit = [venceu(j, p) for j, p in meus]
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
        "vit_campeao": sum(1 for j, p in com_campeao if venceu(j, p)),
        "rota_principal": principal, "rota": rota_agora,
        "ids_jogos": [j.get("gameId") for j, _ in meus],
    }
    conta = (cliente.get(f"/lol-summoner/v2/summoners/puuid/{puuid}") or {}) if puuid else {}
    f["nivel"] = conta.get("summonerLevel")
    f["maestria"] = maestria(riot, puuid, cid)
    m = f["maestria"]
    marcas = []
    if m and m["pontos"] >= 300_000:
        marcas.append(("forte", f"Especialista: {pontos_curto(m['pontos'])} de maestria"))
    if meus:
        if not com_campeao and (not m or m["pontos"] < 10_000):
            marcas.append(("perigo-deles", "Primeira vez de " + f["campeao"] + " nas últimas 20"))
        elif len(com_campeao) >= 12:
            marcas.append(("forte", f"Mono {f['campeao']}"))
        if principal and rota_agora and principal != rota_agora and rota_agora in ROTA_NOME:
            parte = rotas.count(principal) / len(rotas)
            if parte >= 0.6:
                marcas.append(("perigo-deles", f"Autofill: joga {round(parte * 100)}% de {ROTA_NOME[principal]}"))
        if seq <= -3:
            marcas.append(("perigo-deles", f"Tiltado? {-seq} derrotas seguidas"))
        elif seq >= 3:
            marcas.append(("forte", f"Em alta: {seq} vitórias seguidas"))
        if f["taxa"] is not None and len(meus) >= 10 and f["taxa"] >= 70 and seq < 3:
            marcas.append(("forte", f"{f['taxa']}% nas últimas {len(meus)}"))
    e = f["elo"] or {}
    jogos_temp = (e.get("vitorias") or 0) + (e.get("derrotas") or 0)
    if f["nivel"] and f["nivel"] < 60 and ((e.get("taxa") or 0) >= 62 and jogos_temp >= 15
                                          or e.get("tier") in ("DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER")):
        marcas.append(("forte", f"Conta nova (nível {f['nivel']}) jogando bem: smurf?"))
    f["marcas"] = [{"tipo": t, "texto": x} for t, x in marcas]
    return f


ROTA_NOME = {"top": "top", "jungle": "selva", "middle": "mid", "bottom": "atirador", "utility": "suporte"}


ORDEM_ROTAS = {"top": 0, "jungle": 1, "middle": 2, "bottom": 3, "utility": 4}


def ler_times_da_partida(cliente):
    """Os 10 jogadores da partida que está carregando, já na tela de loading.
    Devolve (id da partida, seu time, time inimigo) ou None se o cliente ainda não sabe."""
    sessao = cliente.get("/lol-gameflow/v1/session") or {}
    dados = sessao.get("gameData") or {}
    eu = cliente.get("/lol-summoner/v1/current-summoner") or {}
    times = []
    for chave in ("teamOne", "teamTwo"):
        t = []
        for j in dados.get(chave) or []:
            nome = j.get("gameName") and f"{j.get('gameName')}#{j.get('tagLine', '')}" or j.get("summonerName")
            t.append({"puuid": j.get("puuid"), "championId": j.get("championId"),
                      "selectedPosition": j.get("selectedPosition"), "nome": nome,
                      "feiticos": [x for x in (j.get("spell1Id"), j.get("spell2Id")) if x]})
        times.append(t)
    if not times[0] and not times[1]:
        return None
    # alguns modos só mandam os nomes do seu time; o inimigo vem vazio até o jogo abrir
    meu_lado = 0 if any(j["puuid"] == eu.get("puuid") for j in times[0]) else 1
    return dados.get("gameId"), times[meu_lado], times[1 - meu_lado], eu.get("puuid")


def ficha_base(cliente, jog, minha_puuid):
    """O que dá para mostrar na hora, sem ler histórico."""
    cid = jog.get("championId")
    nome = cliente.nome(cid) if cid else None
    rota = (jog.get("selectedPosition") or "").lower() or None
    rota = {"support": "utility", "mid": "middle", "bot": "bottom"}.get(rota, rota)
    return {"nome": jog.get("nome"), "campeao": nome, "icone": cliente.icone_campeao(nome) if nome else None,
            "rota": rota if rota in ORDEM_ROTAS else None, "eu": bool(minha_puuid) and jog.get("puuid") == minha_puuid,
            "feiticos": [cliente.por_id("feitico", f) for f in jog.get("feiticos") or []],
            "carregando": True, "marcas": []}


def ordenar_por_rota(time_):
    """Cópia do time em ordem de rota. Quem não tem rota (o inimigo na ranqueada) ganha
    um palpite: Golpear é selva, depois a rota que a pessoa mais joga, depois o que sobrar."""
    time_ = json.loads(json.dumps(time_))     # cópia: a outra thread continua mexendo no original
    livres = [r for r in ORDEM_ROTAS if not any(f.get("rota") == r for f in time_)]
    sem = [f for f in time_ if not f.get("rota")]
    if sem and len(time_) == 5:
        def pegar(f, r):
            f["rota"], f["rota_chute"] = r, True
            livres.remove(r)
            sem.remove(f)
        for f in list(sem):
            if "jungle" in livres and any(x.get("id") == 11 for x in f.get("feiticos") or []):
                pegar(f, "jungle")
        for f in list(sem):
            if f.get("rota_principal") in livres:
                pegar(f, f["rota_principal"])
        for f in list(sem):
            pegar(f, livres[0])
    return sorted(time_, key=lambda f: ORDEM_ROTAS.get(f.get("rota"), 9))


def times_do_espectador(riot, puuid):
    """Os 10 jogadores da partida ao vivo de alguém (Spectator-V5), no formato de ler_times_da_partida."""
    g = riot.get(f"/lol/spectator/v5/active-games/by-summoner/{puuid}")
    if not g:
        return None
    meu_time = next((p.get("teamId") for p in g.get("participants") or [] if p.get("puuid") == puuid), 100)
    times = {100: [], 200: []}
    for p in g.get("participants") or []:
        times.setdefault(p.get("teamId"), []).append({
            "puuid": p.get("puuid"), "championId": p.get("championId"), "selectedPosition": None,
            "nome": p.get("riotId"), "feiticos": [x for x in (p.get("spell1Id"), p.get("spell2Id")) if x]})
    outro = 200 if meu_time == 100 else 100
    info = {"fila": FILAS.get(g.get("gameQueueConfigId"), g.get("gameMode", "").title()),
            "inicio": (g.get("gameStartTime") or 0) // 1000}
    return (g.get("gameId"), times.get(meu_time, []), times.get(outro, []), puuid), info


def montar_fichas(cliente, publicar, progresso=None, riot=None, lido=None):
    """Lê a partida que está começando. Chama publicar(fichas) assim que tem os nomes,
    e de novo a cada jogador lido, para a tela encher aos poucos (como na tela de loading)."""
    lido = lido or ler_times_da_partida(cliente)
    if not lido:
        return None
    id_jogo, meus, deles, minha = lido
    jogadores = [(j, ficha_base(cliente, j, minha)) for j in meus + deles]
    aliados = [f for _, f in jogadores[:len(meus)]]
    inimigos = [f for _, f in jogadores[len(meus):]]

    def mandar():
        publicar({"id": id_jogo, "aliados": ordenar_por_rota(aliados), "inimigos": ordenar_por_rota(inimigos)})
    mandar()
    ids = {}
    # você e o seu oponente primeiro, depois o resto
    ordem = sorted(range(len(jogadores)), key=lambda k: (not jogadores[k][1]["eu"], k))
    for n, k in enumerate(ordem):
        jog, base = jogadores[k]
        if progresso:
            progresso("Lendo os jogadores da partida", n, len(jogadores))
        if not jog.get("puuid"):
            base["carregando"] = False
            mandar()
            continue
        try:
            completa = ficha_jogador(cliente, jog, set(), riot=riot)
        except Exception as e:
            registrar(f"Ficha de {jog.get('nome')}: {type(e).__name__}: {e}")
            base["carregando"] = False
            mandar()
            continue
        ids[k] = completa.pop("ids_jogos", [])
        completa.pop("puuid", None)
        rota_lida = base["rota"]
        base.update(completa)
        base["rota"] = rota_lida or completa.get("rota")
        base["icone"] = base["icone"] or completa.get("icone")
        base["eu"] = jogadores[k][1]["eu"]
        base["carregando"] = False
        mandar()
        time.sleep(0.05)
    # grupos: jogadores do mesmo time que aparecem juntos em 2+ partidas recentes
    for faixa in (range(len(meus)), range(len(meus), len(jogadores))):
        faixa = list(faixa)
        for a in faixa:
            for b in faixa:
                if a < b and len(set(ids.get(a, [])) & set(ids.get(b, []))) >= 2:
                    jogadores[a][1].setdefault("duo", []).append(jogadores[b][1]["campeao"])
                    jogadores[b][1].setdefault("duo", []).append(jogadores[a][1]["campeao"])
    mandar()
    return True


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
            ruins = [m["texto"] for m in f.get("marcas", []) if m["tipo"] == "perigo-deles"]
            if ruins:
                alvos.append((len(ruins), f))
        if alvos:
            _, f = max(alvos, key=lambda x: x[0])
            rota = {"top": "no top", "jungle": "na selva", "middle": "no mid", "bottom": "no bot",
                    "utility": "no suporte"}.get(f.get("rota") or f.get("rota_principal") or "", "")
            motivo = next(m["texto"] for m in f["marcas"] if m["tipo"] == "perigo-deles")
            motivo = motivo[0].lower() + motivo[1:]
            linhas.append(f"Ponto fraco deles: {f['campeao']}{' ' + rota if rota else ''} ({motivo}).")
        fortes = [f for f in fichas["inimigos"] if any(m["tipo"] == "forte" for m in f.get("marcas", []))]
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

    pausado = False

    def centro_cliente(self, larg, alt):
        """Posição (em pixels da janela) para centralizar sobre o cliente do LoL."""
        if not self.u32:
            return None
        h = self._janela_cliente()
        if not h or self.u32.IsIconic(h):
            return None
        l, t, r, b = self._retangulo(h)
        esc = self.escala or 1.0
        x = l + (r - l - larg * esc) / 2
        y = t + (b - t - alt * esc) / 2
        return int(max(0, x) / esc), int(max(0, y) / esc)

    def passo(self):
        if not (self.ligado and self.u32 and self.janela) or self.pausado:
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


# ---------------------------------------------------------------- atalho durante a partida

TECLAS_ESPECIAIS = {"TAB": 0x09, "ESPACO": 0x20, "SPACE": 0x20, "INSERT": 0x2D, "HOME": 0x24, "END": 0x23,
                    "PAGEUP": 0x21, "PAGEDOWN": 0x22, "`": 0xC0, "'": 0xDE}
MODIFICADORES = {"ALT": 0x1, "CTRL": 0x2, "SHIFT": 0x4}


def ler_atalho(texto):
    """'Ctrl+Tab' -> (modificadores, tecla). None se não der para usar."""
    partes = [x.strip().upper() for x in str(texto or "").split("+") if x.strip()]
    if not partes:
        return None
    mods = 0
    for m in partes[:-1]:
        if m not in MODIFICADORES:
            return None
        mods |= MODIFICADORES[m]
    tecla = partes[-1]
    if tecla in TECLAS_ESPECIAIS:
        vk = TECLAS_ESPECIAIS[tecla]
    elif len(tecla) == 1 and tecla.isalnum():
        vk = ord(tecla)
    elif tecla.startswith("F") and tecla[1:].isdigit() and 1 <= int(tecla[1:]) <= 12:
        vk = 0x6F + int(tecla[1:])
    else:
        return None
    if not mods and not tecla.startswith("F"):
        return None          # tecla sozinha atrapalharia o jogo
    return mods, vk


class Atalho:
    """Tecla de atalho do Windows (RegisterHotKey). Não lê nem mexe no jogo:
    o Windows só avisa o Hydra quando a combinação é apertada."""

    WM_HOTKEY, WM_LIGAR, WM_DESLIGAR = 0x0312, 0x8001, 0x8002

    def __init__(self, ao_apertar):
        self.ao_apertar = ao_apertar
        self.ativo = None        # texto do atalho registrado agora
        self.pedido = None
        self.falhou = None       # texto do atalho que o Windows recusou
        self.tid = None
        self.pronto = threading.Event()

    def iniciar(self):
        threading.Thread(target=self._rodar, daemon=True).start()
        self.pronto.wait(3)

    def _rodar(self):
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        msg = wintypes.MSG()
        self.tid = k32.GetCurrentThreadId()
        u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # cria a fila de mensagens desta thread
        self.pronto.set()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY:
                try:
                    self.ao_apertar()
                except Exception as e:
                    registrar(f"Atalho: {e}")
            elif msg.message == self.WM_LIGAR and self.pedido:
                u32.UnregisterHotKey(None, 1)
                texto, (mods, vk) = self.pedido
                if u32.RegisterHotKey(None, 1, mods | 0x4000, vk):     # 0x4000 = não repetir segurando
                    self.ativo, self.falhou = texto, None
                    registrar(f"Atalho {texto} ligado")
                else:
                    self.ativo, self.falhou = None, texto
                    registrar(f"Atalho {texto} recusado pelo Windows (outro programa usa)")
            elif msg.message == self.WM_DESLIGAR:
                u32.UnregisterHotKey(None, 1)
                self.ativo = None

    def _enviar(self, m):
        if self.tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self.tid, m, 0, 0)

    def ligar(self, texto):
        if texto == self.ativo or texto == self.falhou:
            return
        teclas = ler_atalho(texto)
        if not teclas:
            return
        self.pedido = (texto, teclas)
        self._enviar(self.WM_LIGAR)

    def desligar(self):
        self.falhou = None
        if self.ativo:
            self._enviar(self.WM_DESLIGAR)
            self.ativo = None


# fases do cliente em que o atalho fica ligado
FASES_ATALHO = {"ChampSelect", "GameStart", "InProgress", "Reconnect", "WaitingForStats", "PreEndOfGame"}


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
    pacote = "Hydra-windows.zip" if EXE else "hydra.zip"
    if pacote not in arquivos or f"{pacote}.sha256" not in arquivos:
        registrar(f"Versão {nova} sem {pacote} e {pacote}.sha256: ignorada")
        return None
    return {"versao": nova.lstrip("v"), "notas": (rel.get("body") or "")[:600],
            "zip": arquivos[pacote], "sha": arquivos[f"{pacote}.sha256"]}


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
    dados = baixar(info["zip"], 200 * 1024 * 1024 if EXE else 30 * 1024 * 1024)
    esperado = baixar(info["sha"], 1024).decode("utf-8", "replace").split()[0].strip().lower()
    progresso("Conferindo o arquivo", 1, 3)
    if hashlib.sha256(dados).hexdigest() != esperado:
        raise RuntimeError("A atualização não bateu com a assinatura (SHA-256). Nada foi trocado.")
    if EXE:
        progresso("Instalando", 2, 3)
        # a versão nova vem numa pasta "Hydra/" dentro do zip; ela é extraída ao lado
        # e copiada por cima quando o Hydra fechar (os arquivos abertos não podem ser trocados)
        destino = os.path.join(PASTA, "_atualizacao")
        shutil.rmtree(destino, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            for nome in z.namelist():
                partes = nome.replace("\\", "/").split("/")
                if nome.startswith(("/", "\\")) or ".." in partes or ":" in nome:
                    raise RuntimeError("Arquivo de atualização inválido. Nada foi trocado.")
            z.extractall(destino)
        origem = os.path.join(destino, "Hydra") if os.path.isdir(os.path.join(destino, "Hydra")) else destino
        if not os.path.exists(os.path.join(origem, "Hydra.exe")):
            shutil.rmtree(destino, ignore_errors=True)
            raise RuntimeError("A atualização veio sem o Hydra.exe. Nada foi trocado.")
        script = os.path.join(PASTA, "atualizar_hydra.bat")
        exe = os.path.join(PASTA, "Hydra.exe")
        with open(script, "w", encoding="mbcs" if sys.platform == "win32" else "utf-8") as f:
            f.write("@echo off\r\n"
                    ":espera\r\n"
                    f'tasklist /fi "PID eq {os.getpid()}" | find "{os.getpid()}" >nul && (ping -n 2 127.0.0.1 >nul & goto espera)\r\n'
                    f'robocopy "{origem}" "{PASTA}" /E /R:3 /W:1 /NFL /NDL /NJH /NJS >nul\r\n'
                    f'rmdir /s /q "{destino}"\r\n'
                    f'start "" "{exe}"\r\n'
                    'del "%~f0"\r\n')
        registrar(f"Atualizado de {VERSAO} para {info['versao']} (pasta)")
        return script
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


# ---------------------------------------------------------------- "Jogando Hydra" no Discord

# Aplicativo do Hydra no Portal de Desenvolvedores do Discord (o mesmo do bot).
# As imagens rp_hydra, rp_ban, rp_pick e rp_build ficam em Rich Presence > Art Assets.
DISCORD_APP_ID = "1579235881091596552"
LINK_HYDRA = "https://github.com/screamfly/hydra"
LINK_DISCORD = "https://discord.gg/fNArWKVAxn"


class StatusDiscord:
    """Fala com o Discord aberto no PC pelo canal local dele (named pipe), sem bibliotecas."""

    def __init__(self):
        self.pipe = None
        self.ultimo = None

    def _enviar(self, op, dados):
        import struct
        corpo = json.dumps(dados).encode("utf-8")
        self.pipe.write(struct.pack("<II", op, len(corpo)) + corpo)
        self.pipe.flush()
        cab = self.pipe.read(8)
        if len(cab) < 8:
            raise OSError("Discord fechou a conexão")
        _, tam = struct.unpack("<II", cab)
        return json.loads(self.pipe.read(tam).decode("utf-8") or "{}")

    def conectar(self):
        if self.pipe:
            return True
        if sys.platform != "win32":
            return False
        for i in range(10):
            try:
                self.pipe = open(rf"\\?\pipe\discord-ipc-{i}", "r+b", buffering=0)
                resp = self._enviar(0, {"v": 1, "client_id": DISCORD_APP_ID})
                if resp.get("evt") == "READY":
                    registrar("Discord: status conectado")
                    return True
                self.fechar()
            except OSError:
                self.fechar()
        return False

    def fechar(self):
        try:
            if self.pipe:
                self.pipe.close()
        except OSError:
            pass
        self.pipe = None
        self.ultimo = None

    def definir(self, atividade):
        if atividade == self.ultimo:
            return
        if not self.conectar():
            return
        try:
            resp = self._mandar_atividade(atividade)
            if resp.get("evt") == "ERROR" and atividade and atividade.get("buttons"):
                # o Discord recusou: tenta de novo só com o botão do GitHub, depois sem botões
                registrar(f"Discord recusou o status: {resp.get('data')}")
                for botoes in (atividade["buttons"][:1], None):
                    tentativa = dict(atividade)
                    if botoes:
                        tentativa["buttons"] = botoes
                    else:
                        tentativa.pop("buttons", None)
                    resp = self._mandar_atividade(tentativa)
                    if resp.get("evt") != "ERROR":
                        break
            if resp.get("evt") == "ERROR":
                registrar(f"Discord recusou o status: {resp.get('data')}")
            self.ultimo = atividade
        except OSError:
            self.fechar()

    def _mandar_atividade(self, atividade):
        return self._enviar(1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()),
                                "args": {"pid": os.getpid(), "activity": atividade}})


def atividade_discord(d, elo_txt, inicio):
    """Monta o que aparece no perfil do Discord a partir do estado do Hydra."""
    base = {"assets": {"large_image": "rp_hydra", "large_text": "Hydra · ban, pick e build"},
            "buttons": [{"label": "Conhecer o Hydra", "url": LINK_HYDRA},
                        {"label": "Entrar no Discord", "url": LINK_DISCORD}]}
    tela, fase = d.get("tela"), d.get("fase")
    if tela == "fechado":
        return None
    if tela == "selecao":
        rota = {"top": "Top", "jungle": "Selva", "middle": "Mid", "bottom": "Atirador",
                "utility": "Suporte"}.get(d.get("rota"), "")
        if not (d.get("ban") or {}).get("feito") and not d.get("travado"):
            pequena, texto = "rp_ban", "Banindo"
        elif not d.get("travado"):
            pequena, texto = "rp_pick", "Escolhendo o pick"
        else:
            pequena, texto = "rp_build", "Build pronta"
        base.update(details=f"Seleção de campeões · {texto}",
                    state=" · ".join(x for x in (d.get("eu"), rota) if x) or "Draft")
        base["assets"].update(small_image=pequena, small_text=texto)
        return base
    if fase in ("InProgress", "GameStart"):
        base.update(details="Em partida", state=elo_txt or "League of Legends", timestamps={"start": inicio})
        return base
    if fase in ("Matchmaking", "ReadyCheck"):
        base.update(details="Na fila", state=elo_txt or "Procurando partida", timestamps={"start": inicio})
        return base
    base.update(details="No lobby", state=elo_txt or "Pronto para o draft")
    return base


# ---------------------------------------------------------------- ponte com a tela

class Api:
    """Tudo aqui é chamado pelo JavaScript da interface.html.
    Atributos com _ ficam escondidos da página."""

    def __init__(self):
        self._trava_estado = threading.Lock()
        self._ultimo_estado = 0.0
        self._auto_feito = set()
        self._auto_disponiveis = None
        self._janela_cfg = None
        self._config_pendente = None
        self._oculta = False
        self._atalho = None
        self._cliente = ClienteLoL()
        self._mu = Matchups()
        self._imagens = {}
        self._janela = None
        self._cfg = ler_config()
        if not self._cfg.get("confirmar_na_hora_v2"):     # versões antigas esperavam faltar 8 s
            self._cfg["confirmar_com"] = 0
            self._cfg["confirmar_na_hora_v2"] = True
            salvar_config(self._cfg)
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
        self._discord = StatusDiscord()
        self._rp = None              # o que mostrar no Discord
        self._rp_fase, self._rp_inicio = None, int(time.time())
        self._meu_elo = None
        threading.Thread(target=self._laco_discord, daemon=True).start()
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
        if self._trava_estado.acquire(timeout=6):
            try:
                d = self._estado()
                self._ultimo_estado = time.monotonic()
            finally:
                self._trava_estado.release()
        else:          # a outra thread está presa falando com o cliente: não trava a tela
            registrar("estado: esperando o cliente responder")
            d = {"tela": "esperando", "fase": "None", "aviso": None, "auto": self._cfg.get("aceitar_automatico")}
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
        self._preparar_status(d)
        return d

    # ---- "Jogando Hydra" no Discord

    def _preparar_status(self, d):
        fase = d.get("fase") or d.get("tela")
        if fase != self._rp_fase:
            self._rp_fase, self._rp_inicio = fase, int(time.time())
        if self._meu_elo is None and self._cliente.cred:
            try:
                eu = self._cliente.get("/lol-summoner/v1/current-summoner") or {}
                e = elo(self._cliente, eu.get("puuid")) if eu.get("puuid") else None
                self._meu_elo = e["texto"] if e else ""
            except Exception:
                self._meu_elo = ""
        if d.get("tela") == "fechado":
            self._meu_elo = None
        self._rp = atividade_discord(d, self._meu_elo, self._rp_inicio)

    def alternar_janela(self):
        """Mostra ou esconde a janela (chamado pelo atalho).
        Em tela cheia, nenhuma janela consegue ficar por cima do jogo sem entrar no
        processo dele (o que o Vanguard bloqueia). Então o Hydra faz como o Alt+Tab:
        vem para a frente, e ao esconder devolve o foco para o jogo."""
        j = self._janela
        if not j:
            return
        u32 = None
        try:
            import ctypes
            u32 = ctypes.windll.user32
        except Exception:
            pass
        jogo = None
        if u32:
            jogo = u32.FindWindowW("RiotWindowClass", None) or u32.FindWindowW(None, "League of Legends (TM) Client")
        if self._oculta:
            if u32 and jogo and u32.GetForegroundWindow() == jogo:
                self._voltar_para = jogo
            j.show()
            self._oculta = False
            try:
                j.on_top = True
            except Exception:
                pass
            if u32:
                eu = u32.FindWindowW(None, "Hydra")
                if eu:
                    u32.ShowWindow(eu, 9)            # SW_RESTORE
                    u32.SetForegroundWindow(eu)      # o atalho dá ao Hydra o direito de vir para a frente
        else:
            j.hide()
            self._oculta = True
            volta = getattr(self, "_voltar_para", None)
            if u32 and volta and u32.IsWindow(volta):
                u32.ShowWindow(volta, 9)
                u32.SetForegroundWindow(volta)        # devolve o jogo
            self._voltar_para = None

    def _laco_atalho(self):
        """Liga o atalho só da seleção de campeões ao fim da partida, para não roubar
        a combinação de outros programas (Ctrl+Tab do navegador, por exemplo)."""
        while True:
            try:
                fase = None
                if self._cliente.cred and self._cliente.conectado():
                    fase = self._cliente.get("/lol-gameflow/v1/gameflow-phase")
                quer = bool(self._cfg.get("atalho_ligado", True)) and fase in FASES_ATALHO
                if quer:
                    self._atalho.ligar(self._cfg.get("atalho_partida") or "Ctrl+Tab")
                else:
                    self._atalho.desligar()
                    if self._oculta and self._janela:     # acabou a partida: a janela volta
                        self._janela.show()
                        self._oculta = False
            except Exception as e:
                registrar(f"Atalho: {e}")
            time.sleep(2)

    # ---- janela de configurações (larga, com a lista de seções à esquerda)

    def abrir_configuracoes(self, secao=None, campeao=None):
        if self._janela_cfg:
            try:
                self._janela_cfg.show()
                self._janela_cfg.evaluate_js(f"irParaSecao({json.dumps(secao)}, {json.dumps(campeao)})")
            except Exception:
                pass
            return True
        self._config_pendente = {"modo": "config", "secao": secao, "campeao": campeao}
        j = webview.create_window("Hydra · Configurações", ARQ_INTERFACE, js_api=self,
                                  width=900, height=620, min_size=(760, 500), on_top=True,
                                  frameless=True, easy_drag=False, background_color="#0c0809")
        self._janela_cfg = j

        def carregou():
            try:
                j.evaluate_js("window.__MODO_CONFIG = true; if (window.entrarModoConfig) entrarModoConfig();")
            except Exception:
                pass

        def fechou():
            self._janela_cfg = None
        j.events.loaded += carregou
        j.events.closed += fechou
        return True

    def quem_sou(self):
        """A página pergunta se é a janela principal ou a de configurações."""
        if self._config_pendente:
            r, self._config_pendente = self._config_pendente, None
            return r
        return {"modo": "principal"}

    def fechar_configuracoes(self):
        if self._janela_cfg:
            try:
                self._janela_cfg.destroy()
            except Exception:
                pass
            self._janela_cfg = None

    TAMANHO_LARGO = (1180, 680)

    def modo_janela(self, modo):
        """Seleção de campeões: janela deitada (larga). Fora dela: a janela fina ao lado do cliente."""
        j = self._janela
        if not j or modo == getattr(self, "_modo", "fino"):
            return
        self._modo = modo
        enc = getattr(self, "_encaixe", None)
        try:
            if modo == "largo":
                if enc:
                    enc.pausado = True
                larg, alt = self.TAMANHO_LARGO
                j.resize(larg, alt)
                pos = getattr(self, "_pos_largo", None) or (enc.centro_cliente(larg, alt) if enc else None)
                if pos:
                    j.move(*pos)
            else:
                try:
                    self._pos_largo = (j.x, j.y)      # volta no mesmo lugar na próxima seleção
                except Exception:
                    pass
                j.resize(400, 760)
                if enc:
                    enc.pausado = False
                    enc.ultimo = None
        except Exception as e:
            registrar(f"Modo da janela: {e}")

    def info_atalho(self):
        a = self._atalho
        return {"ativo": a.ativo if a else None, "falhou": a.falhou if a else None,
                "disponivel": a is not None}

    def _laco_discord(self):
        while True:
            try:
                if self._cfg.get("status_discord", True):
                    self._discord.definir(self._rp)
                elif self._discord.ultimo is not None:
                    self._discord.definir(None)
            except Exception as e:
                registrar(f"Discord: {e}")
            time.sleep(15)      # o Discord só aceita trocar o status de tempos em tempos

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
                    self._buscar_revisao()
                    u = dict(self._ultima)
                    u["icone"] = self._cliente.icone_campeao(u.get("campeao"))
                    u["comparacao"] = comparar_com_media(self._hist.partidas, self._ultima)
                    d["ultima"] = u
                return d
            d = analisar(sessao, self._cliente, self._mu)
            if d.get("erro"):
                return {"tela": "erro", "mensagem": d["erro"], "aviso": aviso}
            self._ultima_selecao = {"campeao": d["eu"], "rota": d["rota"],
                                    "inimigos": [i["nome"] for i in d["inimigos"] if i["nome"]]}
            alvo = d["build"]["campeao"] if d.get("build") else None
            d["build_monos"] = self._build_monos(alvo)
            self._olhar_aliados(d)
            self._ler_draft(d)
            try:
                self._automatizar(sessao, d)
            except ConnectionError:
                raise
            except Exception as e:
                registrar(f"Seleção automática: {type(e).__name__}: {e}")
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
            "habilidades": info.get("habilidades"),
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

        # picks: nota de 0 a 10 juntando matchup, seu histórico, o que falta no time
        # e em que fase do jogo o campeão fica forte
        if not d["travado"]:
            d["picks"] = self._ranquear_picks(d, perfil, nec, ler_comp(meus_sem_mim), ini)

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
            if self._cfg.get("importar_runas"):
                pronta = None
                if not b["runas"]:      # sem runas na sua build: usa as recomendadas pelo cliente
                    pronta = runas_recomendadas(self._cliente, self._cliente.id_campeao(b["campeao"]), d.get("rota"))
                if b["runas"] or pronta:
                    ok, m = importar_runas(self._cliente, NOME_PAGINA_RUNAS, b["runas"], pronta)
                    if pronta and ok:
                        m = "Runas recomendadas importadas"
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

    def _automatizar(self, sessao, d):
        """Marca (e, se ligado, confirma) o ban e o pick sugeridos.
        Nunca troca um campeão que você mesmo marcou."""
        cfg, c = self._cfg, self._cliente
        if not (cfg.get("auto_banir") or cfg.get("auto_escolher")):
            return
        meu = sessao.get("localPlayerCellId")
        timer = sessao.get("timer") or {}
        resta = (timer.get("adjustedTimeLeftInPhase") or 0) / 1000
        if self._auto_disponiveis is None or self._auto_disponiveis[0] != sessao.get("gameId"):
            self._auto_feito = set()
        # as listas do cliente mudam durante a seleção (e chegam vazias no planejamento): lê de novo sempre
        pegaveis = set(c.get("/lol-champ-select/v1/pickable-champion-ids") or [])
        banivies = set(c.get("/lol-champ-select/v1/bannable-champion-ids") or [])
        self._auto_disponiveis = (sessao.get("gameId"), pegaveis, banivies)
        # o que já não dá para pegar ou banir
        fora = set()
        for grupo in sessao.get("actions") or []:
            for x in grupo:
                if x.get("type") == "ban" and x.get("completed") and x.get("championId"):
                    fora.add(x["championId"])
        mostrando_aliados = set()
        for p in sessao.get("myTeam") or []:
            if p.get("cellId") != meu:
                for k in ("championId", "championPickIntent"):
                    if p.get(k):
                        mostrando_aliados.add(p[k])
        for p in sessao.get("theirTeam") or []:
            if p.get("championId"):
                fora.add(p["championId"])

        # a lista que o cliente manda às vezes vem quase vazia no começo da fase: aí não dá para confiar nela
        if len(banivies) < 20:
            banivies = set()
        if len(pegaveis) < 20:
            pegaveis = set()
        rota = (d.get("rota") or "").lower()

        def da_lista(lista, validos, tambem_fora):
            for nome in lista or []:
                cid = c.id_campeao(nome)
                if cid and cid not in fora and cid not in tambem_fora and (not validos or cid in validos):
                    return nome
            return None

        def lista_da_rota(tipo):
            """Primeiro o campeão escolhido para a sua rota, depois a lista geral."""
            por_rota = (cfg.get("auto_pick_rotas" if tipo == "pick" else "auto_ban_rotas") or {}).get(rota) or []
            geral = cfg.get("auto_pick_lista" if tipo == "pick" else "auto_ban_lista") or []
            return list(por_rota) + [x for x in geral if x not in por_rota]

        # fase de planejamento: já deixa o seu pick marcado como intenção
        if timer.get("phase") == "PLANNING" and cfg.get("auto_escolher"):
            nome = da_lista(lista_da_rota("pick"), pegaveis, mostrando_aliados)
            for grupo in sessao.get("actions") or []:
                for x in grupo:
                    if (x.get("actorCellId") == meu and x.get("type") == "pick" and not x.get("completed")
                            and not x.get("championId") and nome and (x.get("id"), "intencao") not in self._auto_feito):
                        ok, r = c.enviar("PATCH", f"/lol-champ-select/v1/session/actions/{x['id']}",
                                         {"championId": c.id_campeao(nome)})
                        self._auto_feito.add((x.get("id"), "intencao"))
                        registrar(f"Intenção de pick: {nome} -> {'ok' if ok else r}")
        for grupo in sessao.get("actions") or []:
            for a in grupo:
                if a.get("actorCellId") != meu or a.get("completed") or not a.get("isInProgress"):
                    continue
                tipo, aid = a.get("type"), a.get("id")
                sugestao_ok = cfg.get("auto_usar_sugestao", True)
                if tipo == "ban" and cfg.get("auto_banir"):
                    nome = da_lista(lista_da_rota("ban"), banivies, mostrando_aliados)
                    if not nome and sugestao_ok:
                        nome = d["ban"].get("sugestao") if not d["ban"].get("feito") else None
                    validos = banivies
                elif tipo == "pick" and cfg.get("auto_escolher"):
                    nome = da_lista(lista_da_rota("pick"), pegaveis, mostrando_aliados)
                    if not nome and sugestao_ok:
                        nome = d["picks"][0]["nome"] if d.get("picks") else None
                    validos = pegaveis
                else:
                    continue
                atual = a.get("championId") or 0
                if atual in fora:              # o que estava marcado foi banido ou pego: escolhe outro
                    atual = 0
                    self._auto_feito.discard((aid, "marcar"))
                if not atual and nome and (aid, "marcar") not in self._auto_feito:
                    cid = c.id_campeao(nome)
                    if cid and (not validos or cid in validos):
                        ok, r = c.enviar("PATCH", f"/lol-champ-select/v1/session/actions/{aid}", {"championId": cid})
                        self._auto_feito.add((aid, "marcar"))
                        registrar(f"Auto {tipo}: marcar {nome} -> {'ok' if ok else r}")
                        if ok:
                            atual = cid
                            self._evento("ok", f"{'Ban' if tipo == 'ban' else 'Pick'} marcado: {nome}")
                    elif (aid, "indisponivel", nome) not in self._auto_feito:
                        self._auto_feito.add((aid, "indisponivel", nome))     # avisa uma vez e continua tentando
                        registrar(f"Auto {tipo}: {nome} não está disponível agora (id {cid}, {len(validos)} disponíveis)")
                # confirmou mas o cliente não travou: tenta de novo (até 3 vezes)
                tentou = [x for x in self._auto_feito if isinstance(x, tuple) and x[:2] == (aid, "confirmado_em")]
                if (aid, "confirmar") in self._auto_feito and tentou and len(tentou) < 3 \
                        and time.monotonic() - max(x[2] for x in tentou) > 3:
                    self._auto_feito.discard((aid, "confirmar"))
                    registrar(f"Auto {tipo}: o cliente não travou, tentando de novo")
                if atual and cfg.get("auto_confirmar") and (aid, "confirmar") not in self._auto_feito:
                    inicio = self._auto_feito_inicio(aid)
                    espera = cfg.get("confirmar_com", 0) or 0
                    marcado_ha = time.monotonic() - self._marcado_em(aid)
                    if espera <= 0:      # na hora: só dá 1,5 s para o cliente registrar o campeão
                        pronto = marcado_ha >= 1.5
                    else:
                        pronto = (0 < resta <= espera) or (resta <= 0 and time.monotonic() - inicio >= 30 - espera)
                    if pronto:
                        ok, r = c.enviar("PATCH", f"/lol-champ-select/v1/session/actions/{aid}",
                                         {"championId": atual, "completed": True})
                        if not ok:
                            ok, r = c.enviar("POST", f"/lol-champ-select/v1/session/actions/{aid}/complete")
                        self._auto_feito.add((aid, "confirmar"))
                        self._auto_feito.add((aid, "confirmado_em", time.monotonic()))
                        registrar(f"Auto {tipo}: confirmar -> {'ok' if ok else r}")
                        if ok:
                            self._evento("ok", "Ban confirmado" if tipo == "ban" else "Pick confirmado")

    def _marcado_em(self, aid):
        """Quando o Hydra viu esse campeão marcado pela primeira vez."""
        for x in self._auto_feito:
            if isinstance(x, tuple) and len(x) == 3 and x[:2] == (aid, "marcado_em"):
                return x[2]
        t = time.monotonic()
        self._auto_feito.add((aid, "marcado_em", t))
        return t

    def _auto_feito_inicio(self, aid):
        """Quando a vez dessa ação começou (relógio próprio, caso o cliente não mande o tempo)."""
        chave = (aid, "inicio")
        for x in self._auto_feito:
            if isinstance(x, tuple) and len(x) == 3 and x[:2] == chave:
                return x[2]
        t = time.monotonic()
        self._auto_feito.add((aid, "inicio", t))
        return t

    def _laco_selecao(self):
        """Mantém a fila e a seleção andando mesmo com a janela escondida ou minimizada
        (a página para de perguntar quando está escondida)."""
        while True:
            try:
                if self._cliente.cred and time.monotonic() - self._ultimo_estado > 2.5:
                    fase = self._cliente.get("/lol-gameflow/v1/gameflow-phase")
                    if fase in ("ReadyCheck", "ChampSelect") and self._trava_estado.acquire(timeout=1):
                        try:
                            self._estado()
                        finally:
                            self._trava_estado.release()
            except Exception:
                pass
            time.sleep(1)

    def marcar_campeao(self, tipo, nome):
        """Botão 'Marcar no cliente': mostra o campeão na sua vez de banir ou escolher."""
        c = self._cliente
        if not c.cred:
            return "Abra o cliente do LoL primeiro"
        sessao = c.get("/lol-champ-select/v1/session") or {}
        meu = sessao.get("localPlayerCellId")
        cid = c.id_campeao(nome)
        if not cid:
            return f"Não achei {nome} no cliente"
        for grupo in sessao.get("actions") or []:
            for a in grupo:
                if a.get("actorCellId") == meu and a.get("type") == tipo and not a.get("completed") and a.get("isInProgress"):
                    ok, r = c.enviar("PATCH", f"/lol-champ-select/v1/session/actions/{a['id']}", {"championId": cid})
                    registrar(f"Marcar {tipo} {nome} -> {'ok' if ok else r}")
                    return None if ok else "O cliente não deixou marcar esse campeão"
        return "Ainda não é a sua vez" if tipo == "pick" else "Ainda não é a sua vez de banir"

    def _ranquear_picks(self, d, perfil, nec, meu_sem_mim, ini):
        rota = d["rota"]
        fora = {normalizar(x) for x in d["banidos"]} | \
               {normalizar(t["nome"]) for t in d["time"] if t["nome"] and not t["eu"]} | \
               {normalizar(i["nome"]) for i in d["inimigos"] if i["nome"]}
        contra = {normalizar(p["nome"]): p["motivo"] for p in d["picks"] if p["motivo"].startswith("Bom contra")}
        # candidatos: matchups, seu pool e o que você mais joga nessa rota
        jogados = {}
        for p in self._hist.partidas:
            if p.get("campeao") and (not rota or p.get("rota") == rota):
                jogados[p["campeao"]] = jogados.get(p["campeao"], 0) + 1
        mais_jogados = [c for c, n in sorted(jogados.items(), key=lambda x: -x[1]) if n >= 3][:6]
        candidatos = [p["nome"] for p in d["picks"]] + list(self._mu.pool(rota)) + mais_jogados
        fase_time = (meu_sem_mim or {}).get("escala")
        vistos, lista = set(), []
        for nome in candidatos:
            chave = normalizar(nome)
            if not nome or chave in vistos or chave in fora:
                continue
            vistos.add(chave)
            nota, motivos = 5.0, []
            if chave in contra:
                nota += 2
                motivos.append(contra[chave])
            h = self._hist.com(nome)
            if h and h["jogos"] >= 3:
                nota += max(-2, min(2, (h["taxa"] - 50) / 8)) + min(h["jogos"], 40) / 20
                motivos.append(f"{h['taxa']}% em {h['jogos']} jogos seus")
            elif not h:
                nota -= 1
            pf = perfil(nome)
            bate = [n for n in nec if pf and atende(pf, n)]
            if bate:
                nota += .8 * len(bate)
                motivos.append("Traz " + " e ".join(TEXTO_NECESSIDADE[n] for n in bate))
            escala = (ler_comp([pf]) or {}).get("escala") if pf else None
            if escala and fase_time and escala != fase_time:
                nota += .6          # completa o time: forte numa fase em que o time é fraco
                motivos.append({"cedo": "Dá força ao time no começo", "meio": "Forte no meio do jogo",
                                "tarde": "Carrega o fim do jogo"}[escala])
            if not motivos:
                motivos.append("Do seu pool")
            lista.append({"nome": nome, "nota": round(max(0, min(10, nota)), 1), "motivo": " · ".join(motivos[:2]),
                          "motivos": motivos, "escala": escala,
                          "jogos": h["jogos"] if h else 0, "taxa": h["taxa"] if h else None})
        lista.sort(key=lambda x: -x["nota"])
        return lista[:4]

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

    def _olhar_aliados(self, d):
        """Lê os aliados já na seleção (como o Porofessor). Cada um numa thread, uma vez por campeão."""
        cache = self.__dict__.setdefault("_olheiro", {})
        for t in d["time"]:
            puuid = t.get("puuid")
            if not puuid or t.get("eu"):
                continue
            chave = (puuid, t.get("championId"))
            ficha = cache.get(chave) or cache.get((puuid, None))
            if ficha and ficha != "lendo":
                t["ficha"] = ficha
            if chave not in cache:
                cache[chave] = "lendo"
                jog = {"puuid": puuid, "championId": t.get("championId"), "nome": t.get("jogador"),
                       "selectedPosition": t.get("posicao")}
                threading.Thread(target=self._ler_aliado, args=(chave, jog), daemon=True).start()
        if len(cache) > 60:
            cache.clear()

    def _ler_aliado(self, chave, jog):
        try:
            f = ficha_jogador(self._cliente, jog, set(), riot=self._riot())
            f.pop("ids_jogos", None)
            self._olheiro[chave] = {k: f.get(k) for k in ("elo", "taxa", "jogos", "sequencia", "rota_principal",
                                                         "marcas", "maestria", "nivel", "com_campeao")}
            self._olheiro.setdefault((jog["puuid"], None), self._olheiro[chave])
        except Exception as e:
            self._olheiro.pop(chave, None)
            registrar(f"Aliado: {type(e).__name__}: {e}")

    def _ler_jogadores(self):
        """Roda sozinha (não espera outras tarefas): a tela de loading dura pouco."""
        def publicar(f):
            if self._fichas_pedidas:
                self._fichas = f
        for tentativa in range(40):                 # o cliente pode demorar a mandar os times
            if not self._fichas_pedidas:
                return
            try:
                if montar_fichas(self._cliente, publicar, riot=self._riot()):
                    f = self._fichas or {}
                    registrar(f"Jogadores lidos: {len(f.get('aliados', []))} x {len(f.get('inimigos', []))}")
                    return
            except ConnectionError:
                return
            except Exception as e:
                registrar(f"Ler jogadores: {type(e).__name__}: {e}")
            time.sleep(3)
        registrar("Ler jogadores: o cliente não mandou os times da partida")

    def _buscar_revisao(self):
        """Pede à Riot a revisão completa da última partida (ela fica disponível alguns minutos depois)."""
        u = self._ultima
        if not u or not u.get("id") or "revisao" in u or getattr(self, "_revisando", False):
            return
        tent = self.__dict__.setdefault("_tent_revisao", {})
        if tent.get(u["id"], (0, 0))[0] >= 12 or time.time() - tent.get(u["id"], (0, 0))[1] < 45:
            return
        riot = self._riot()
        if not riot:
            return
        tent[u["id"]] = (tent.get(u["id"], (0, 0))[0] + 1, time.time())
        self._revisando = True

        def ler():
            try:
                eu = self._cliente.get("/lol-summoner/v1/current-summoner") or {}
                r = revisao_riot(riot, u["id"], eu.get("puuid"))
                if r:
                    u["revisao"] = r
                    registrar(f"Revisão da partida {u['id']} pela Riot pronta")
            except ChaveRiotInvalida:
                pass
            except Exception as e:
                registrar(f"Revisão: {type(e).__name__}: {e}")
            finally:
                self._revisando = False
        threading.Thread(target=ler, daemon=True).start()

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
        if fase in ("GameStart", "InProgress") and not self._fichas_pedidas:
            self._fichas_pedidas = True
            threading.Thread(target=self._ler_jogadores, daemon=True).start()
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

    # ---------------------------------------------------------------- chave da Riot
    def _riot(self):
        """RiotAPI pronta para usar, ou None (sem chave, ou chave vencida)."""
        chave = self._cfg.get("riot_chave")
        if not chave:
            return None
        regiao = "BR"
        try:
            r = self._cliente.get("/riotclient/region-locale") or {}
            regiao = (r.get("region") or "BR").upper()
        except Exception:
            pass
        atual = getattr(self, "_riot_api", None)
        if not atual or atual.chave != chave or atual.plataforma != PLATAFORMAS.get(regiao, ("br1",))[0]:
            atual = RiotAPI(chave, regiao)
            self._riot_api = atual
        return None if atual.vencida else atual

    def info_chave_riot(self):
        chave = self._cfg.get("riot_chave")
        if not chave:
            return {"tem": False}
        api = getattr(self, "_riot_api", None)
        salva = self._cfg.get("riot_chave_em") or 0
        dev = chave.startswith("RGAPI-")
        return {"tem": True, "final": chave[-4:], "salva_em": salva,
                "vence_em": salva + 24 * 3600 if dev else None,
                "vencida": bool(api and api.vencida) or (dev and salva and time.time() > salva + 24 * 3600)}

    def definir_chave_riot(self, chave):
        chave = (chave or "").strip()
        if not re.fullmatch(r"RGAPI-[0-9a-fA-F-]{20,}", chave):
            return {"ok": False, "msg": "Essa não parece uma chave da Riot. Ela começa com RGAPI-."}
        teste = RiotAPI(chave, "BR")
        try:
            r = self._cliente.get("/riotclient/region-locale") or {} if self._cliente.cred else {}
            teste = RiotAPI(chave, (r.get("region") or "BR"))
            if not teste.testar():
                return {"ok": False, "msg": "Não consegui falar com a Riot agora. Tente de novo em instantes."}
        except ChaveRiotInvalida:
            return {"ok": False, "msg": "A Riot recusou a chave. Ela pode ter vencido: gere outra no developer.riotgames.com."}
        self._cfg["riot_chave"] = chave
        self._cfg["riot_chave_em"] = time.time()
        salvar_config(self._cfg)
        self._riot_api = teste
        registrar("Chave da Riot salva e funcionando")
        return {"ok": True, "msg": "Chave salva. Os monos agora usam a API da Riot.", **self.info_chave_riot()}

    def remover_chave_riot(self):
        self._cfg.pop("riot_chave", None)
        self._cfg.pop("riot_chave_em", None)
        salvar_config(self._cfg)
        self._riot_api = None
        return {"tem": False}

    def obter_config(self):
        c = {k: self._cfg.get(k) for k in CONFIG_EDITAVEL}
        c["visual_ativo"] = self._cfg.get("visual_ativo", False)
        return c

    def definir_config(self, chave, valor):
        if chave not in CONFIG_EDITAVEL:
            return False
        if chave == "atraso_segundos":
            valor = max(0, min(8, int(valor)))
        if chave in ("auto_pick_lista", "auto_ban_lista"):
            if not isinstance(valor, list):
                return False
            valor = [str(x).strip() for x in valor if str(x).strip()][:5]
        if chave == "confirmar_com":
            valor = max(0, min(25, int(valor)))
        if chave in ("auto_pick_rotas", "auto_ban_rotas"):
            if not isinstance(valor, dict):
                return False
            valor = {r: [str(x).strip() for x in (v if isinstance(v, list) else [v]) if str(x).strip()][:2]
                     for r, v in valor.items() if r in ("top", "jungle", "middle", "bottom", "utility")}
        if chave == "atalho_partida":
            if not ler_atalho(valor):
                return False
            if self._atalho:
                self._atalho.desligar()       # religa com a combinação nova no próximo ciclo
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

        riot = self._riot()

        def tarefa(progresso):
            cache = {"atualizado": time.time(), "campeoes": {}}
            for camp, jogadores in monos.items():
                r = calcular_build_monos(self._cliente, camp, jogadores, progresso, riot=riot)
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
            script = instalar_atualizacao(info, progresso)
            self._evento("ok", f"Hydra {info['versao']} instalado. Reabrindo…")
            time.sleep(1.5)
            if script:
                subprocess.Popen(["cmd", "/c", script], cwd=PASTA,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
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

    def abrir_ao_vivo(self, puuid):
        """Monta os dois times da partida ao vivo de um jogador, aos poucos, como no carregamento."""
        riot = self._riot()
        if not riot:
            return {"erro": "Precisa da chave da Riot para ver partidas ao vivo"}
        try:
            r = times_do_espectador(riot, puuid)
        except ChaveRiotInvalida:
            return {"erro": "A chave da Riot venceu"}
        if not r:
            return {"erro": "Esse jogador não está em partida agora"}
        lido, info = r
        self._ao_vivo = {"info": info, "fichas": None}
        estado = self._ao_vivo

        def publicar(f):
            estado["fichas"] = f
        threading.Thread(target=lambda: montar_fichas(self._cliente, publicar, riot=riot, lido=lido), daemon=True).start()
        return {"ok": True, **info}

    def ao_vivo(self):
        return getattr(self, "_ao_vivo", None)

    def buscar_jogador(self, riot_id):
        riot_id = (riot_id or "").strip()
        if "#" not in riot_id:
            return {"erro": "Digite o Riot ID completo, com a tag: Nome#BR1"}
        if not self._cliente.cred:
            return {"erro": "Abra o cliente do LoL primeiro"}
        try:
            p = buscar_perfil(self._cliente, riot_id, self._riot())
        except Exception as e:
            registrar(f"Busca: {type(e).__name__}: {e}")
            return {"erro": "Não consegui ler esse jogador agora"}
        return p or {"erro": f"Não achei {riot_id}. Confira o nome e a tag."}

    def perfil(self, forcar=False):
        """Resumo do jogador para a tela inicial (guardado por 60 segundos)."""
        agora = time.time()
        cache = getattr(self, "_perfil", None)
        if cache and not forcar and agora - cache[0] < 60:
            return cache[1]
        try:
            if not self._cliente.conectado():
                return None
            p = montar_perfil(self._cliente)
        except Exception as e:
            registrar(f"Perfil: {type(e).__name__}: {e}")
            return cache[1] if cache else None
        self._perfil = (agora, p)
        return p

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

    # ---- primeira abertura

    def precisa_boas_vindas(self):
        return not self._cfg.get("boas_vindas_feitas")

    def concluir_boas_vindas(self, rotas, main, aceitar, discord_status):
        dados = ler_json(ARQ_MATCHUPS, {})
        pool = dados.setdefault("meu_pool", {})
        for r in rotas or []:
            lista = pool.setdefault(r, [])
            if main and main not in lista:
                lista.insert(0, main)
        if rotas:
            salvar_json(ARQ_MATCHUPS, dados)
        self._cfg.update(boas_vindas_feitas=True, aceitar_automatico=bool(aceitar),
                         status_discord=bool(discord_status), rotas=rotas or [], main=main or "")
        salvar_config(self._cfg)
        self._mu.mtime = None      # recarrega os matchups
        return True

    # ---- editor visual dos matchups

    def obter_matchups(self):
        return ler_json(ARQ_MATCHUPS, {})

    def salvar_matchups(self, dados):
        if not isinstance(dados, dict):
            return "Dados inválidos"
        atual = ler_json(ARQ_MATCHUPS, {})
        for k, v in atual.items():            # mantém as chaves de explicação do arquivo
            if k.startswith("_") and k not in dados:
                dados[k] = v
        tmp = ARQ_MATCHUPS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ARQ_MATCHUPS)
        self._mu.mtime = None
        self._importado = None
        return None

    def catalogo(self):
        """Nomes de campeões, itens e runas do cliente, para o autocompletar do editor."""
        c = self._cliente
        if not c.cred:
            return {"campeoes": [], "itens": [], "runas": []}
        try:
            c._campeoes()
            itens = [x for x in catalogo_itens(c).values()
                     if isinstance(x.get("id"), int) and 1000 <= x["id"] < 8000 and x.get("inStore", True)
                     and (x.get("priceTotal") or 0) >= 300 and not x.get("requiredChampion")]
            runas = c.get("/lol-game-data/assets/v1/perks.json") or []
            return {"campeoes": sorted(c.campeoes.values()),
                    "itens": sorted({x["name"] for x in itens if x.get("name")}),
                    "runas": sorted({x["name"] for x in runas if x.get("name") and x.get("id", 0) >= 5000})}
        except ConnectionError:
            return {"campeoes": [], "itens": [], "runas": []}

    def abrir_portal_riot(self):
        import webbrowser
        webbrowser.open("https://developer.riotgames.com/")
        return True

    def abrir_discord(self):
        import webbrowser
        webbrowser.open(LINK_DISCORD)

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
        width=1180, height=680, min_size=(980, 600),
        on_top=True, frameless=True, easy_drag=False,
        background_color="#0c0809",
    )
    if sys.platform == "win32":
        api._encaixe = Encaixe(api._janela, largura=400)
        api._encaixe.ligado = False        # a janela agora é larga e fica onde você deixar
        threading.Thread(target=api._encaixe.rodar, daemon=True).start()
        try:
            api._atalho = Atalho(api.alternar_janela)
            api._atalho.iniciar()
            threading.Thread(target=api._laco_atalho, daemon=True).start()
        except Exception as e:
            registrar(f"Atalho indisponível: {e}")
            api._atalho = None
    threading.Thread(target=api._laco_selecao, daemon=True).start()
    webview.start()


if __name__ == "__main__":
    main()
