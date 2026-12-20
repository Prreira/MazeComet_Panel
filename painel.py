#!/usr/bin/env python3
"""Painel: Google Calendar + PC ligado/desligado (pela rede, sem nada instalado no PC), no telemovel (Termux).

Uso:
    python painel.py                 # arranca o painel
    python painel.py --calendario    # liga, apaga ou testa calendarios do Google
    python painel.py --testar        # ve se o PC esta ligado (pela rede) e mostra o resultado
    python painel.py --tempo "Cidade" # liga o tempo (Open-Meteo) a uma localidade
    python painel.py --arranque      # prepara o arranque automatico com o Termux:Boot
    python painel.py --noite 23:30 07:30   # horario em que o ecra desliga (se o PC estiver desligado)
    python painel.py --ecra teste    # testa a app Painel Ecra: desliga o ecra e volta a liga-lo
    python painel.py --tarde 21:00 20 # a partir das 21:00 o brilho desce ate 20 %
    python painel.py --brilho 30     # muda o brilho agora (0-100, ou auto), para testar
    python painel.py --ligar         # liga o PC pela rede (Wake-on-LAN)
    python painel.py --dia 08:00 17:00   # tambem de dia bloqueia o ecra se o PC estiver desligado
    python painel.py --futebol [AAAA-MM-DD]   # jogos do FC Porto e da Selecao nesse dia (para testar)
    python painel.py --github utilizador   # mostra o grafico de contribuicoes do GitHub
    python painel.py --ligar AA:BB:CC:DD:EE:FF   # guarda a placa de rede do PC e liga-o
    python painel.py --alarme teste  # toca o som do despertador (para acertar o volume)
    python painel.py --voz instalar  # instala o reconhecedor para chamar o assistente por "Painel"
    python painel.py --voz teste "que horas sao"   # experimenta um pedido ao assistente (sem voz)

Precisa de: pip install flask icalendar recurring-ical-events
Para o som dos despertadores: pkg install play-audio
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import socket
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from flask import Flask, Response, jsonify, request, send_file

BASE = os.path.dirname(os.path.abspath(__file__))
VERSAO_NOME = "1.3"                                   # ver CHANGELOG.md
VERSAO = os.stat(os.path.abspath(__file__)).st_mtime  # muda quando o ficheiro e atualizado
CFG_FILE = os.path.join(BASE, "config.json")
CACHE_CAL = os.path.join(BASE, "calendario_cache.json")

DEFAULTS = {
    "pc_host": "192.168.1.50",         # IP do PC (ver com ipconfig no Windows); atualiza-se se mudar
    "porta_painel": 8080,
    "aberto_na_rede": False,           # False = so o proprio telemovel ve o painel
    "calendarios": [],                 # enderecos iCal (usa: python painel.py --calendario)
    "calendario_min": 10,              # de quantos em quantos minutos le o calendario
    "meses_agenda": 3,                 # quantos meses para a frente se podem ver
    "tempo": None,                     # localidade do tempo (usa: python painel.py --tempo "Cidade")
    "tempo_min": 30,                   # de quantos em quantos minutos atualiza o tempo
    "noite_inicio": "23:30",           # a partir desta hora o ecra desliga (se o PC estiver desligado)
    "noite_fim": "07:30",              # a esta hora o ecra volta a ligar
    "dia_inicio": "08:00",             # de dia: entre estas horas o ecra tambem bloqueia se o PC estiver desligado
    "dia_fim": "17:00",
    "noite_espera_min": 5,             # minutos depois de o PC desligar ate o ecra desligar
    "pc_verificar_min": 10,            # de quantos em quantos minutos ve se o PC esta ligado
    "brilho_inicio": "21:00",          # a partir desta hora o brilho desce aos poucos (None = nao mexe)
    "brilho_transicao_min": 60,        # quanto tempo demora a descer
    "brilho_noite": 20,                # brilho da noite, em %
    "brilho_dia": "auto",              # brilho de dia: "auto" (automatico) ou um numero em %
    "pc_mac": None,                    # placa de rede do PC: para o ligar e para o reconhecer na rede
    "github": None,                    # utilizador do GitHub (grafico de contribuicoes)
    "github_token": None,              # opcional: token so de leitura (usa a API oficial)
    "futebol": [                       # equipas seguidas (ids da ESPN) e as competicoes onde jogam
        {"id": "437", "nome": "FC Porto", "ligas": ["por.1", "por.taca.portugal", "uefa.champions",
                                                    "uefa.europa", "uefa.europa.conf", "club.friendly"]},
        {"id": "482", "nome": "Portugal", "ligas": ["uefa.nations", "uefa.euroq", "fifa.worldq.uefa",
                                                    "fifa.friendly", "uefa.euro", "fifa.world"]}],
    "futebol_seg": 8,                  # durante o jogo, de quantos em quantos segundos ve o resultado
    "alarmes": [],                     # despertadores (criam-se no painel)
    "soneca_min": 5,                   # Adiar: volta a tocar daqui a estes minutos
    "alarme_max_min": 10,              # se ninguem o parar, cala-se ao fim destes minutos
    "github_repo": None,               # "utilizador/nome" do repositorio, para procurar atualizacoes do painel.py
    "botoes": ["pc", "github", "alarme"],   # botoes por baixo da data, por esta ordem (os que faltam nao aparecem)
    "lingua": "pt",                    # lingua do painel: "pt" ou "en"
    "protecao_ecra": True,             # mexe tudo 1 ou 2 pixeis de vez em quando, para nao marcar o ecra
    "voz_falar": True,                 # o assistente responde em voz alta
    "voz_nome": "Painel",              # a palavra para o chamar (tem de ser uma palavra que o reconhecedor conheca)
    "voz_velocidade": 100,             # velocidade da voz, em % (100 = normal)
    "voz_tom": 100,                    # tom da voz, em % (menos = mais grave)
    "voz_chamar": False,               # assistente ligado: o microfone fica a escuta de "Painel" (precisa de --voz instalar)
}


CHAVES_ANTIGAS = ("pc_user", "ssh_port", "ssh_key", "intervalo_s", "musica",   # do tempo do SSH
                  "voz_palavra", "voz_sensibilidade",                                 # do detetor em ingles (ja nao existe)
                  "voz_groq_chave")                                                   # o Groq ja nao se usa: nao fica la a chave
# valores por omissao antigos que passaram a gastar menos (so se mudam se ainda forem os antigos)
POUPAR = {"calendario_min": (3, 10), "tempo_min": (15, 30)}


def limpar_cfg_antiga():
    """Tira do config.json as opcoes que ja nao se usam e poe os intervalos novos, mais poupados."""
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            atual = json.load(f)
    except (OSError, ValueError):
        return
    mudou = any(k in atual for k in CHAVES_ANTIGAS)
    for k in CHAVES_ANTIGAS:
        atual.pop(k, None)
    if atual.get("cfg_versao", 1) < 2:
        for k, (velho, novo) in POUPAR.items():
            if atual.get(k) == velho:
                atual[k] = novo
        atual["cfg_versao"] = 2
        mudou = True
    if atual.get("cfg_versao", 1) < 4:                 # o assistente ja nao tem botao (liga-se nas Definicoes)
        if isinstance(atual.get("botoes"), list) and "voz" in atual["botoes"]:
            atual["botoes"].remove("voz")
        atual["cfg_versao"] = 4
        mudou = True
    if mudou:
        tmp = CFG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(atual, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CFG_FILE)


_registo_ficheiro = [None]


_log_lock = threading.Lock()


def _rodar_registo():
    """Arrancado pelo arranque automatico, o painel.log (a saida do painel) nao parava de crescer: a 1 MB passa a .1."""
    caminho = os.path.join(BASE, "painel.log")
    try:
        st = os.fstat(1)
        if st.st_size > 1_000_000 and st.st_ino == os.stat(caminho).st_ino:
            os.replace(caminho, caminho + ".1")
            fd = os.open(caminho, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            os.dup2(fd, 1)
            os.dup2(fd, 2)
            os.close(fd)
    except OSError:
        pass


def log(msg):
    linha = time.strftime("[%H:%M:%S] ") + msg
    if not sys.stdout.isatty():
        with _log_lock:
            _rodar_registo()
    print(linha, flush=True)
    if sys.stdout.isatty():                            # arrancado a mao no Termux: guarda tambem em painel.log
        try:                                           # (pelo arranque automatico, o painel.log ja recebe o print)
            caminho = os.path.join(BASE, "painel.log")
            if _registo_ficheiro[0] is None and os.path.isfile(caminho) and os.path.getsize(caminho) > 1_000_000:
                os.replace(caminho, caminho + ".1")
            _registo_ficheiro[0] = True
            with open(caminho, "a", encoding="utf-8") as f:
                f.write(time.strftime("%d/%m ") + linha + "\n")
        except OSError:
            pass


def num(cfg, k):
    """Um numero do config.json, dentro dos limites das Definicoes. Se estiver mal escrito, usa o valor por omissao
    (assim um engano a editar o config.json a mao nao para nenhuma parte do painel)."""
    try:
        v = float(cfg.get(k))
        if v != v:                                     # NaN
            raise ValueError
    except (TypeError, ValueError):
        v = float(DEFAULTS[k])
    lo, hi = NUMEROS.get(k, (v, v))
    return max(lo, min(hi, v))


def em_fundo(fn, *args):
    """Corre fn numa thread. Se rebentar com um erro inesperado, regista-o e volta a arranca-la 30 s depois
    (antes, uma parte do painel podia parar para sempre sem ninguem dar por isso)."""
    def correr():
        while True:
            try:
                fn(*args)
                return
            except Exception as e:  # noqa: BLE001
                log(f"Erro inesperado em {fn.__name__}: {e!r}; recomeço daqui a 30 s.")
                time.sleep(30)
    threading.Thread(target=correr, name=fn.__name__, daemon=True).start()


_cfg = {"chave": None, "cfg": dict(DEFAULTS)}
_cfg_lock = threading.RLock()


def load_cfg():
    """Le o config.json, mas so volta a abrir o ficheiro quando ele muda (e so verifica de 2 em 2 s)."""
    with _cfg_lock:
        return _load_cfg()


def _load_cfg():
    if time.monotonic() - _cfg.get("visto", -9) < 2:
        return dict(_cfg["cfg"])
    _cfg["visto"] = time.monotonic()
    try:
        st = os.stat(CFG_FILE)
    except FileNotFoundError:
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULTS, f, indent=2, ensure_ascii=False)
        print(">> Criei config.json. Põe lá o IP do PC (pc_host) e guarda a placa de rede com: python painel.py --ligar <MAC>")
        st = os.stat(CFG_FILE)
    chave = (st.st_mtime_ns, st.st_size)
    if chave != _cfg["chave"]:
        try:
            with open(CFG_FILE, encoding="utf-8") as f:
                novo = dict(DEFAULTS)
                novo.update(json.load(f))
            _cfg["cfg"] = novo
        except ValueError as e:
            log(f"config.json tem um erro ({e}); continuo com a configuração anterior.")
        _cfg["chave"] = chave
    return dict(_cfg["cfg"])


def gravar_cfg(chave, valor):
    """Muda uma so chave do config.json sem mexer no resto."""
    with _cfg_lock:                                     # ninguem le a configuracao a meio da gravacao
        _gravar_cfg(chave, valor)
        _cfg["visto"], _cfg["chave"] = -9, None         # a proxima leitura ve logo a mudanca (mesmo no mesmo instante)


def _gravar_cfg(chave, valor):
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            atual = json.load(f)
    except FileNotFoundError:
        atual = dict(DEFAULTS)
    except ValueError as e:                             # nao grava por cima de um ficheiro que alguem esta a corrigir
        raise ValueError(f"O config.json tem um erro ({e}); corrige-o primeiro.") from None
    atual[chave] = valor
    tmp = CFG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(atual, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CFG_FILE)


# ----------------------------------------------------------------- estado do PC
# Sem nada instalado no PC: o telemovel ve se o PC esta ligado pela propria rede. Envia-lhe um pacote
# inofensivo e depois ve na tabela de vizinhos do Android (ARP) se a placa de rede do PC respondeu.
# Um PC encerrado nao responde (so fica a ouvir o sinal para ligar).
def normalizar_mac(t):
    h = re.sub(r"[^0-9A-Fa-f]", "", str(t or ""))
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)).upper() if len(h) == 12 else None


def ip_valido(t):
    return bool(re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", str(t or "")))


ARP = os.environ.get("PAINEL_ARP", "/proc/net/arp")   # (a variavel so serve para testes)


def ler_vizinhos():
    """{ip: mac} das maquinas da rede que responderam. None se o Android nao deixar ler."""
    try:
        with open(ARP, encoding="ascii", errors="replace") as f:
            linhas = f.read().splitlines()[1:]
        t = {}
        for linha in linhas:
            c = linha.split()
            if len(c) >= 4 and c[2] != "0x0" and c[3] != "00:00:00:00:00:00":
                t[c[0]] = c[3].upper()
        return t
    except OSError:
        pass
    try:  # recurso: o comando ip
        r = subprocess.run(["ip", "neigh", "show"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    t = {}
    for linha in r.stdout.splitlines():
        c = linha.split()
        if "lladdr" in c and "FAILED" not in c and "INCOMPLETE" not in c and c.index("lladdr") + 1 < len(c):
            t[c[0]] = c[c.index("lladdr") + 1].upper()
    return t


def tocar(ips):
    """Envia um pacote vazio (porta 9, que ninguem usa): obriga o Android a perguntar quem tem esse IP."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for ip in ips:
            try:
                s.sendto(b"painel", (ip, 9))
            except OSError:
                pass


def procurar_pc(mac, ip_ref):
    """Se o PC mudou de IP: toca em toda a rede local e procura a placa de rede dele."""
    if not ip_valido(ip_ref):
        return None
    rede = ip_ref.rsplit(".", 1)[0]
    tocar([f"{rede}.{i}" for i in range(1, 255)])
    time.sleep(4)
    for ip, m in (ler_vizinhos() or {}).items():
        if m == mac:
            return ip
    return None


# ligado: True/False/None (ainda nao se sabe). t: hora da ultima verificacao.
estado = {"ok": None, "t": None, "ligado": None, "desde": None, "sem_rede": False, "falha_desde": None}
pc_verificar = threading.Event()   # pede uma verificacao ja (ao abrir o cartao, depois de o ligar, ao bloquear)


def marcar_ok():
    global estado
    antes = estado["ligado"]
    if antes is False:
        log("PC ligou-se.")
    elif antes is None:
        log("PC ligado.")
    estado = {**estado, "ok": True, "t": time.time(), "ligado": True, "sem_rede": False, "falha_desde": None,
              "desde": time.time() if antes is False else estado["desde"]}   # so se sabe a hora se o vimos desligado


def marcar_desligado():
    global estado
    if estado["ligado"] is not False:
        log("PC desligado (não responde na rede).")
    estado = {**estado, "ok": False, "t": time.time(), "ligado": False, "sem_rede": False, "desde": None,
              "falha_desde": estado["falha_desde"] if estado["ligado"] is False else time.time()}


# ------------------------------------------------------------------ ligar o PC (Wake-on-LAN)
wol = {"t": 0.0}


def ligar_pc(cfg):
    """Envia o "pacote magico" pela rede: a placa de rede do PC desligado ouve-o e liga o PC."""
    mac = normalizar_mac(cfg.get("pc_mac"))
    if not mac:
        raise RuntimeError("falta o endereço da placa de rede do PC; guarda-o com: python painel.py --ligar <MAC>")
    pacote = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16
    destinos = {("255.255.255.255", 9), ("255.255.255.255", 7)}
    host = str(cfg.get("pc_host") or "")
    if ip_valido(host):
        destinos |= {(host.rsplit(".", 1)[0] + ".255", 9), (host, 9)}
    enviados, erro = 0, None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(3):
            for d in sorted(destinos):
                try:
                    s.sendto(pacote, d)
                    enviados += 1
                except OSError as e:
                    erro = e
            time.sleep(0.2)
    if not enviados:
        raise RuntimeError(f"não consegui enviar o sinal pela rede ({erro})")
    wol["t"] = time.time()
    pc_verificar.set()                                   # passa a ver de 10 em 10 s ate ele aparecer
    log(f"Sinal para ligar o PC enviado ({mac}).")
    return mac


def a_ligar():
    return time.time() - wol["t"] < 240 and estado["ligado"] is not True


def ver_pc(cfg, procurar=False):
    """Le a tabela de vizinhos: True (respondeu), False (nao) ou None (o Android nao deixa ver a rede).
    Devolve tambem o IP onde o PC foi visto (pode ter mudado)."""
    ip, mac = str(cfg.get("pc_host") or ""), normalizar_mac(cfg.get("pc_mac"))
    tabela = ler_vizinhos()
    if tabela is None:
        return None, ip
    visto = tabela.get(ip)
    if visto is not None and (mac is None or visto == mac):
        return True, ip
    if procurar and mac:
        novo = procurar_pc(mac, ip)
        if novo:
            return True, novo
    return False, ip


def verificar(cfg, confirmar=True, procurar=False):
    """Uma verificacao: toca no PC, espera 10 s pela resposta e le. Se nao responder, confirma mais 2 vezes
    (um PC ligado nunca falha 3 seguidas; assim o ecra nao bloqueia por um engano do Wi-Fi)."""
    ip = str(cfg.get("pc_host") or "")
    for vez in range(3 if confirmar else 1):
        tocar([ip])
        time.sleep(10)
        ok, onde = ver_pc(cfg, procurar=procurar and vez == 2)
        if ok is not False:
            return ok, onde
    return False, ip


def loop_pc():
    global estado
    ultima_procura, avisado = 0.0, False
    while True:
        cfg = load_cfg()
        ip = str(cfg.get("pc_host") or "")
        if not ip_valido(ip):
            pc_verificar.wait(60)
            pc_verificar.clear()
            continue
        pc_verificar.clear()
        # se nao responde, procura-o pela rede inteira (mudou de IP?), no maximo uma vez por hora
        procurar = estado["ligado"] is not True and time.time() - ultima_procura > 3600
        ok, onde = verificar(cfg, confirmar=not a_ligar(), procurar=procurar)
        if procurar and not ok:
            ultima_procura = time.time()
        if ok is None:
            if not avisado:
                log("O Android não deixa ver a rede; não dá para saber se o PC está ligado.")
                avisado = True
            estado = {**estado, "ok": None, "sem_rede": True, "t": time.time()}
        else:
            if onde != ip:
                log(f"O PC mudou de IP: {ip} -> {onde}.")
                gravar_cfg("pc_host", onde)
            marcar_ok() if ok else marcar_desligado()
        # depois de carregar em Ligar ve de 10 em 10 s; de resto, de 10 em 10 min (ou quando lhe pedem)
        pc_verificar.wait(10 if a_ligar() else num(cfg, "pc_verificar_min") * 60)


def vigiar_ficheiro():
    """Reinicia o painel sozinho quando o painel.py e substituido (so se a sintaxe estiver certa)."""
    caminho = os.path.abspath(__file__)
    visto = VERSAO
    while True:
        time.sleep(5)
        try:
            st = os.stat(caminho)
            if st.st_mtime == visto:
                continue
            time.sleep(1)                              # deixa terminar a copia
            st2 = os.stat(caminho)
            if (st2.st_mtime, st2.st_size) != (st.st_mtime, st.st_size):
                continue                               # ainda a copiar: volta a ver daqui a 5 s
            atual = st2.st_mtime
            with open(caminho, encoding="utf-8") as f:
                compile(f.read(), caminho, "exec")
            # a sintaxe certa nao chega: um nome em falta ou um import que falha so rebenta ao arrancar. Experimenta-o antes.
            r = subprocess.run([sys.executable, "-c", "import importlib.util as u,sys;s=u.spec_from_file_location('novo',sys.argv[1]);"
                                "m=u.module_from_spec(s);s.loader.exec_module(m)", caminho],
                               capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL, cwd=BASE)
            if r.returncode:
                raise ImportError((r.stderr.strip().splitlines() or ["falhou ao arrancar"])[-1][:200])
        except (SyntaxError, ValueError, ImportError, subprocess.TimeoutExpired) as e:   # ValueError: bytes estranhos (copia estragada)
            visto = atual
            linha = f" (linha {e.lineno})" if getattr(e, "lineno", None) else (f": {e}" if isinstance(e, ImportError) else "")
            print(f">> painel.py novo tem um erro{linha}; mantenho a versao antiga.", flush=True)
            continue
        except OSError:
            continue
        print(">> painel.py mudou; a reiniciar...", flush=True)
        os.closerange(3, 4096)  # liberta a porta (o servidor novo precisa de a abrir de novo)
        os.execv(sys.executable, [sys.executable] + sys.argv)


# ------------------------------------------------------------- Google Calendar
CORES_CAL = ["#A8C7FA", "#6DD58C", "#F6AEA9", "#FDD663", "#D7AEFB", "#7FCFFF"]
FALTA_LIB = "Falta instalar no Termux: pip install icalendar recurring-ical-events"


def normalizar_url(url):
    url = (url or "").strip().strip('"').strip("'")
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    elif re.fullmatch(r"[\w.\-#]+@[\w.\-]+", url):
        # "ID do calendario" (Definicoes > Integrar calendario) de um calendario publico, ex.: feriados
        url = "https://calendar.google.com/calendar/ical/" + urllib.parse.quote(url, safe="") + "/public/basic.ics"
    return url


def url_valida(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme == "https" and u.netloc:
        return True
    return u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")  # so para testes


def lista_cal(cfg):
    out = []
    for i, c in enumerate(cfg.get("calendarios") or []):
        if isinstance(c, str):
            c = {"url": c}
        url = normalizar_url(c.get("url"))
        if not url_valida(url):
            continue
        cor = str(c.get("cor") or "")
        if not re.fullmatch(r"#[0-9a-fA-F]{3,8}", cor):
            cor = CORES_CAL[i % len(CORES_CAL)]
        out.append({"url": url, "cor": cor, "chave": hashlib.sha1(url.encode()).hexdigest()[:12]})
    return out


def mascarar(url):
    """Mostra o endereco sem a parte secreta."""
    u = urllib.parse.urlsplit(url)
    if "google.com" not in u.netloc:
        return u.netloc + "/…"
    return u.netloc + re.sub(r"private-[0-9A-Za-z]+", "private-••••", urllib.parse.unquote(u.path))


def dono_do_url(url):
    m = re.search(r"/ical/([^/]+)/", url)
    return urllib.parse.unquote(m.group(1)).lower() if m else ""


def msg_erro(e, url):
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 404:
            msg = "endereço não encontrado (404). Confirma que é o endereço SECRETO e que não foi reposto"
        elif e.code in (401, 403):
            msg = f"sem acesso ao calendário ({e.code})"
        else:
            msg = f"o Google respondeu com erro {e.code}"
    elif isinstance(e, urllib.error.URLError):
        r = str(e.reason)
        if "CERTIFICATE" in r.upper():
            msg = "erro de certificado SSL (no Termux: pkg install ca-certificates)"
        else:
            msg = "sem ligação à internet (" + r[:80] + ")"
    elif isinstance(e, TimeoutError):
        msg = "tempo esgotado a descarregar o calendário"
    else:
        msg = str(e)[:200] or type(e).__name__
    return msg.replace(url, "<endereço>") if url else msg  # nunca mostrar o endereco secreto


def descarregar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Painel/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=40) as r:
        dados = r.read(40 * 1024 * 1024 + 1)
        compr = r.headers.get("Content-Encoding", "")
    if len(dados) > 40 * 1024 * 1024:
        raise RuntimeError("calendário demasiado grande")
    if "gzip" in compr:                                # o limite tambem conta depois de descomprimir
        z = zlib.decompressobj(31)
        dados = z.decompress(dados, 40 * 1024 * 1024)
        if z.unconsumed_tail:
            raise RuntimeError("calendário demasiado grande")
    return dados


def recusado(ev, dono):
    """True se o dono do calendario recusou o convite."""
    if not dono:
        return False
    att = ev.get("ATTENDEE")
    if att is None:
        return False
    for a in (att if isinstance(att, list) else [att]):
        email = str(a).lower().replace("mailto:", "")
        if email == dono and str(a.params.get("PARTSTAT", "")).upper() == "DECLINED":
            return True
    return False


def ler_eventos(dados, cor, dono, d0, d1):
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(dados)
    nome = " ".join(str(cal.get("X-WR-CALNAME", "") or "").split())
    evs = []
    for ev in recurring_ical_events.of(cal, skip_bad_series=True).between(d0, d1):
        if str(ev.get("STATUS", "")).upper() == "CANCELLED" or recusado(ev, dono):
            continue
        if ev.get("DTSTART") is None:
            continue
        ini = ev.get("DTSTART").dt
        todo = not isinstance(ini, dt.datetime)
        if ev.get("DTEND") is not None:
            fim = ev.get("DTEND").dt
        elif ev.get("DURATION") is not None:
            fim = ini + ev.get("DURATION").dt
        else:
            fim = ini + dt.timedelta(days=1) if todo else ini
        if todo:
            if isinstance(fim, dt.datetime):
                fim = fim.date()
            if fim <= ini:
                fim = ini + dt.timedelta(days=1)
            e = {"todo": True, "ini": ini.isoformat(), "fim": fim.isoformat()}
        else:
            if not isinstance(fim, dt.datetime):
                fim = dt.datetime.combine(fim, dt.time(), ini.tzinfo)
            # .timestamp() de horas sem fuso usa a hora local do telemovel
            e = {"todo": False, "ini": int(ini.timestamp() * 1000), "fim": int(fim.timestamp() * 1000)}
        titulo = " ".join(str(ev.get("SUMMARY", "") or "").split()) or "(sem título)"
        local = " ".join(str(ev.get("LOCATION", "") or "").split())
        e.update({"titulo": titulo[:150], "local": local[:80], "cor": cor})
        evs.append(e)
    evs.sort(key=lambda x: (str(x["ini"]), x["titulo"]))
    return nome, evs


def janela(cfg):
    """Do inicio do mes anterior ate ao fim do ultimo mes que se pode ver (mais uma semana de folga)."""
    hoje = dt.date.today()
    ini = (hoje.replace(day=1) - dt.timedelta(days=1)).replace(day=1) - dt.timedelta(days=7)
    m = hoje.month + int(num(cfg, "meses_agenda"))  # indice (0-based) do mes a seguir ao ultimo
    fim = dt.date(hoje.year + m // 12, m % 12 + 1, 1) + dt.timedelta(days=7)
    return ini, fim


# rev muda sempre que a lista de eventos muda (a pagina so volta a receber eventos nessa altura)
cal_estado = {"configurado": False, "ok": None, "erro": None, "t": None, "a_ler": False, "rev": 0, "eventos": []}
cal_cache = {}               # chave -> {"hash", "janela", "cor", "eventos"}  (sem enderecos)
cal_acordar = threading.Event()


def novo_cal_estado(**mud):
    """Substitui o estado de uma so vez (a pagina nunca ve metade de uma atualizacao)."""
    global cal_estado
    novo = {**cal_estado, **mud}
    if "eventos" in mud and mud["eventos"] != cal_estado["eventos"]:
        novo["rev"] = cal_estado["rev"] + 1
    cal_estado = novo


def gravar_cache():
    tmp = CACHE_CAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cal_cache, f, ensure_ascii=False)
    os.replace(tmp, CACHE_CAL)


def carregar_cache(cfg):
    try:
        with open(CACHE_CAL, encoding="utf-8") as f:
            cal_cache.update(json.load(f))
    except (OSError, ValueError):
        return
    chaves = [c["chave"] for c in lista_cal(cfg)]
    evs = [e for k in chaves for e in cal_cache.get(k, {}).get("eventos", [])]
    novo_cal_estado(configurado=bool(chaves), eventos=evs)


def atualizar_calendarios(cfg):
    d0, d1 = janela(cfg)
    jan = f"{d0}/{d1}"
    novos, erros = {}, []
    for i, c in enumerate(lista_cal(cfg), 1):
        ant = cal_cache.get(c["chave"])
        try:
            dados = descarregar(c["url"])
            h = hashlib.sha1(dados).hexdigest()
            if ant and ant.get("hash") == h and ant.get("janela") == jan and ant.get("cor") == c["cor"]:
                novos[c["chave"]] = ant  # nada mudou: nem volta a ler o ficheiro
                continue
            _, evs = ler_eventos(dados, c["cor"], dono_do_url(c["url"]), d0, d1)
            novos[c["chave"]] = {"hash": h, "janela": jan, "cor": c["cor"], "eventos": evs}
            log(f"Calendário {i} lido ({len(evs)} evento(s)).")
        except ImportError:
            raise
        except Exception as e:  # noqa: BLE001
            msg = msg_erro(e, c["url"])
            erros.append(msg)
            log(f"Calendário {i} sem resposta: {msg}")
            if ant:
                novos[c["chave"]] = ant  # continua a mostrar a ultima copia
    cal_cache.clear()
    cal_cache.update(novos)
    gravar_cache()
    evs = [e for v in novos.values() for e in v["eventos"]]
    return evs, erros


def loop_cal():
    while True:
        cfg = load_cfg()
        espera = num(cfg, "calendario_min") * 60
        if not lista_cal(cfg):
            novo_cal_estado(configurado=False, ok=None, erro=None, t=None, a_ler=False, eventos=[])
        else:
            novo_cal_estado(configurado=True, a_ler=True)
            try:
                evs, erros = atualizar_calendarios(cfg)
                novo_cal_estado(ok=not erros, erro=erros[0] if erros else None,
                                t=cal_estado["t"] if erros else time.time(), a_ler=False, eventos=evs)
                if erros:
                    espera = 60  # tenta de novo daqui a 1 minuto
            except ImportError:
                novo_cal_estado(ok=False, erro=FALTA_LIB, a_ler=False)
                log(FALTA_LIB)
        cal_acordar.wait(espera)
        cal_acordar.clear()


def configurar_calendario(args):
    cfg = load_cfg()
    lista = list(cfg.get("calendarios") or [])
    urls = [normalizar_url(c if isinstance(c, str) else c.get("url")) for c in lista]
    if lista:
        print("Calendários ligados:")
        for i, u in enumerate(urls, 1):
            print(f"  {i}. {mascarar(u)}")
        pergunta = 'Cola outro endereço (ou ID de calendário), escreve "apagar N", ou carrega só Enter para testar: '
    else:
        print("Ainda não há calendários ligados.")
        pergunta = "Cola o endereço secreto no formato iCal e carrega Enter: "
    try:
        entrada = " ".join(args).strip() if args else input("\n" + pergunta).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return 1

    m = re.fullmatch(r"apagar\s+(\d+)", entrada, flags=re.I)
    if m:
        n = int(m.group(1))
        if not 1 <= n <= len(lista):
            print("Número inválido.")
            return 1
        lista.pop(n - 1)
        gravar_cfg("calendarios", lista)
        print(f"Calendário {n} apagado.")
    elif entrada:
        url = normalizar_url(entrada)
        if not url_valida(url):
            print("Isso não parece um endereço https://… .ics. Não guardei nada.")
            return 1
        if "calendar.google.com" in url and "/public/" in url and "%23holiday" not in url:
            print("Atenção: esse é um endereço público (só funciona se o calendário for público). "
                  "Para o teu calendário usa o «Endereço secreto no formato iCal».")
        if url in urls:
            print("Esse calendário já estava ligado.")
        else:
            lista.append(url)
            gravar_cfg("calendarios", lista)
            print("Guardado no config.json.")

    cfg = load_cfg()
    cals = lista_cal(cfg)
    if not cals:
        print("Nenhum calendário ligado.")
    else:
        print("\nA testar…")
        d0, d1 = janela(cfg)
        agora_ms = time.time() * 1000
        hoje = dt.date.today().isoformat()
        for i, c in enumerate(cals, 1):
            try:
                nome, evs = ler_eventos(descarregar(c["url"]), c["cor"], dono_do_url(c["url"]), d0, d1)
            except ImportError:
                print("  " + FALTA_LIB)
                return 1
            except Exception as e:  # noqa: BLE001
                print(f"  {i}. ERRO: {msg_erro(e, c['url'])}")
                continue
            vivos = [e for e in evs if (e["fim"] > hoje if e["todo"] else max(e["fim"], e["ini"] + 1) > agora_ms)]
            txt = f"  {i}. OK{' (' + nome + ')' if nome else ''}: {len(vivos)} evento(s) a partir de hoje"
            prox = [e for e in vivos if not e["todo"]]
            if prox and prox[0]["ini"] <= agora_ms:
                txt += f". Agora: {prox[0]['titulo']}"
            elif prox:
                quando = dt.datetime.fromtimestamp(prox[0]["ini"] / 1000).strftime("%d/%m %H:%M")
                txt += f". Próximo: {prox[0]['titulo']} ({quando})"
            print(txt)
    print()
    avisar_painel(cfg)
    return 0


# --------------------------------------------------------------------- tempo
# Open-Meteo: gratuito e sem chave para uso pessoal.
METEO_URL = os.environ.get("PAINEL_METEO_URL", "https://api.open-meteo.com/v1/forecast")
GEO_URL = os.environ.get("PAINEL_GEO_URL", "https://geocoding-api.open-meteo.com/v1/search")
DESC_TEMPO = {0: "Céu limpo", 1: "Pouco nublado", 2: "Parcialmente nublado", 3: "Nublado", 45: "Nevoeiro",
              48: "Nevoeiro", 51: "Chuvisco", 53: "Chuvisco", 55: "Chuvisco", 56: "Chuvisco gelado",
              57: "Chuvisco gelado", 61: "Chuva fraca", 63: "Chuva", 65: "Chuva forte", 66: "Chuva gelada",
              67: "Chuva gelada", 71: "Neve fraca", 73: "Neve", 75: "Neve forte", 77: "Neve", 80: "Aguaceiros",
              81: "Aguaceiros", 82: "Aguaceiros fortes", 85: "Aguaceiros de neve", 86: "Aguaceiros de neve",
              95: "Trovoada", 96: "Trovoada com granizo", 97: "Trovoada forte", 99: "Trovoada com granizo"}


def obter_json(url, params):
    pedido = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "Painel/1.0"})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def ler_tempo(local):
    d = obter_json(METEO_URL, {
        "latitude": local["lat"], "longitude": local["lon"],
        "current": "temperature_2m,weather_code,is_day", "timezone": "auto", "forecast_days": 7,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "sunrise,sunset,uv_index_max,wind_speed_10m_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability,is_day"})
    cur = d["current"]
    cod = int(cur.get("weather_code") or 0)
    dias, dd, hh = [], d.get("daily") or {}, d.get("hourly") or {}
    horas = {}                                                     # de 3 em 3 horas, das 06h as 21h
    for i, quando_h in enumerate(hh.get("time") or []):
        try:
            dia, h = quando_h[:10], int(quando_h[11:13])
            if h in (6, 9, 12, 15, 18, 21):
                chuva = (hh.get("precipitation_probability") or [None] * (i + 1))[i]
                horas.setdefault(dia, []).append({"h": h, "cod": int(hh["weather_code"][i] or 0),
                                                  "t": round(float(hh["temperature_2m"][i])),
                                                  "chuva": None if chuva is None else int(chuva),
                                                  "dia": bool((hh.get("is_day") or [1] * (i + 1))[i])})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    for i, dia in enumerate(dd.get("time") or []):                 # previsao dos proximos 7 dias (hoje incluido)
        try:
            chuva = (dd.get("precipitation_probability_max") or [None] * 7)[i]
            dias.append({"d": dia, "cod": int(dd["weather_code"][i] or 0), "max": round(float(dd["temperature_2m_max"][i])),
                         "min": round(float(dd["temperature_2m_min"][i])), "chuva": None if chuva is None else int(chuva),
                         "horas": horas.get(dia, []), "sol": [str((dd.get(c) or [""] * 7)[i] or "")[11:16] for c in ("sunrise", "sunset")],
                         "uv": None if (dd.get("uv_index_max") or [None] * 7)[i] is None else round(float(dd["uv_index_max"][i])),
                         "vento": None if (dd.get("wind_speed_10m_max") or [None] * 7)[i] is None
                         else round(float(dd["wind_speed_10m_max"][i]))})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return {"temp": round(float(cur["temperature_2m"])), "codigo": cod, "dia": bool(cur.get("is_day", 1)),
            "desc": DESC_TEMPO.get(cod, ""), "dias": dias[:7]}


tempo_estado = {"dados": None, "t": 0.0}
tempo_acordar = threading.Event()


def loop_tempo():
    global tempo_estado
    while True:
        cfg = load_cfg()
        local = cfg.get("tempo")
        espera = num(cfg, "tempo_min") * 60
        if not local:
            tempo_estado = {"dados": None, "t": 0.0}
        else:
            try:
                tempo_estado = {"dados": ler_tempo(local), "t": time.time()}
            except Exception as e:  # noqa: BLE001
                log(f"Tempo sem resposta: {msg_erro(e, '')[:120]}")
                if time.time() - tempo_estado["t"] > 2 * 3600:
                    tempo_estado = {"dados": None, "t": tempo_estado["t"]}  # dados velhos demais: esconde
                espera = 120
        tempo_acordar.wait(espera)
        tempo_acordar.clear()


def configurar_tempo(args):
    try:
        entrada = " ".join(args).strip() or input('Cidade (ex.: "Lisboa"), ou latitude,longitude, ou "apagar": ').strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return 1
    if not entrada:
        return 1
    if entrada.lower() in ("apagar", "desligar"):
        gravar_cfg("tempo", None)
        print("Tempo desligado.")
        return 0
    try:
        local = procurar_local(entrada)
        print(f"Encontrei: {local['nome']} ({local['lat']}, {local['lon']})")
        t = ler_tempo(local)
    except ValueError as e:
        print(e)
        return 1
    except Exception as e:  # noqa: BLE001
        print("ERRO:", msg_erro(e, ""))
        return 1
    print(f"Agora: {t['temp']}° · {t['desc']}")
    gravar_cfg("tempo", local)
    print("Guardado no config.json.")
    avisar_painel(load_cfg())
    return 0


def avisar_painel(cfg):
    """Pede ao painel (se estiver a correr) para ler o calendario e o tempo ja."""
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{cfg['porta_painel']}/api/calendario/atualizar", data=b"", method="POST"), timeout=3)
        print("O painel vai atualizar agora.")
    except Exception:  # noqa: BLE001
        print("(O painel não está a correr; quando arrancar, usa isto.)")


# ------------------------------------------------------- GitHub: grafico de contribuicoes
# Le a pagina publica do grafico (a mesma que aparece no perfil). Com um token (opcional) usa a API oficial.
GH_PAGINA = os.environ.get("PAINEL_GH_URL", "https://github.com/users/{u}/contributions")
GH_API = os.environ.get("PAINEL_GH_API", "https://api.github.com/graphql")
GH_FOTO = os.environ.get("PAINEL_GH_FOTO", "https://github.com/{u}.png?size=96")
FOTO_GH = os.path.join(BASE, "github_foto.img")   # a foto do perfil, guardada para nao a ir buscar sempre
github = {"ok": None, "erro": None, "t": 0.0, "dias": [], "total": None, "rev": 0, "foto": None}
github_acordar = threading.Event()
NIVEIS_GH = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def utilizador_gh(t):
    t = str(t or "").strip().lstrip("@").rstrip("/").split("/")[-1]
    return t if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", t) else None


def ler_github_pagina(u):
    pedido = urllib.request.Request(GH_PAGINA.format(u=urllib.parse.quote(u)),
                                    headers={"User-Agent": "Mozilla/5.0 (Painel)", "Accept": "text/html"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            html = r.read(3_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError("esse utilizador não existe no GitHub" if e.code == 404 else f"o GitHub respondeu {e.code}") from None
    dias = {}
    for tag in re.findall(r"<(?:td|rect)\b[^>]*\bdata-date=[^>]*>", html):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        d = a.get("data-date", "")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            n = a.get("data-count", "")
            dias[d] = {"n": int(n) if n.isdigit() else None, "l": int(a.get("data-level") or 0), "id": a.get("id")}
    if not dias:
        raise RuntimeError("não encontrei o gráfico na página do GitHub")
    # o numero de cada dia vem na legenda (tool-tip) ligada a cada quadrado
    dicas = dict(re.findall(r'<tool-tip\b[^>]*\bfor="([^"]+)"[^>]*>\s*([^<]*?)\s*</tool-tip>', html))
    for x in dias.values():
        if x["n"] is None:
            t = dicas.get(x["id"] or "", "")
            m = re.match(r"([\d,.]+)\s+contribution", t)
            x["n"] = int(re.sub(r"[,.]", "", m.group(1))) if m else (0 if t.lower().startswith("no contribution") else None)
    m = re.search(r"([\d,.]+)\s+contributions?\s+in the last year", re.sub(r"\s+", " ", html))
    total = int(re.sub(r"[,.]", "", m.group(1))) if m else None
    return [{"d": k, "n": v["n"], "l": max(0, min(4, v["l"]))} for k, v in sorted(dias.items())], total


def ler_github_api(u, token):
    q = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{"
         "totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}")
    pedido = urllib.request.Request(GH_API, data=json.dumps({"query": q, "variables": {"u": u}}).encode(),
                                    headers={"Authorization": "bearer " + token, "User-Agent": "Painel/1.0",
                                             "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError("o GitHub recusou o token" if e.code in (401, 403) else f"o GitHub respondeu {e.code}") from None
    user = (d.get("data") or {}).get("user")
    if not user:
        raise RuntimeError("esse utilizador não existe no GitHub")
    cal = user["contributionsCollection"]["contributionCalendar"]
    dias = [{"d": x["date"], "n": int(x["contributionCount"]), "l": NIVEIS_GH.get(x.get("contributionLevel"), 0)}
            for w in cal["weeks"] for x in w["contributionDays"]]
    return sorted(dias, key=lambda x: x["d"]), int(cal["totalContributions"])


def ler_github(cfg):
    u = utilizador_gh(cfg.get("github"))
    if not u:
        raise RuntimeError("falta o utilizador do GitHub")
    if cfg.get("github_token"):
        return ler_github_api(u, str(cfg["github_token"]).strip())
    return ler_github_pagina(u)


def atualizar_foto_gh(u):
    """Vai buscar a foto do perfil uma vez por dia (fica no telemovel entre arranques)."""
    try:
        st = os.stat(FOTO_GH)
        with open(FOTO_GH + ".u", encoding="utf-8") as f:
            dono = f.read().strip()
        if dono == u and time.time() - st.st_mtime < 86400:
            github["foto"] = github["foto"] or int(st.st_mtime)
            return
    except OSError:
        pass
    pedido = urllib.request.Request(GH_FOTO.format(u=urllib.parse.quote(u)), headers={"User-Agent": "Mozilla/5.0 (Painel)"})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        b = r.read(2_000_000)
    if len(b) < 100:
        return
    tmp = FOTO_GH + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b)
    os.replace(tmp, FOTO_GH)
    with open(FOTO_GH + ".u", "w", encoding="utf-8") as f:
        f.write(u)
    github["foto"] = int(os.stat(FOTO_GH).st_mtime)


def loop_github():
    falhas = 0
    while True:
        cfg = load_cfg()
        espera = 30 * 60
        if "github" not in botoes_cfg(cfg):
            pass                                       # botao escondido: nao vai ao GitHub
        elif not utilizador_gh(cfg.get("github")):
            if github["ok"] is not None or github["dias"]:
                github.update(ok=None, erro=None, dias=[], total=None, rev=github["rev"] + 1)
        else:
            try:
                dias, total = ler_github(cfg)
                if dias != github["dias"] or total != github["total"]:
                    github.update(dias=dias, total=total, rev=github["rev"] + 1)
                github.update(ok=True, erro=None, t=time.time())
                falhas = 0
                try:
                    atualizar_foto_gh(utilizador_gh(cfg.get("github")))
                except Exception:  # noqa: BLE001  (sem foto fica o simbolo)
                    pass
            except Exception as e:  # noqa: BLE001
                falhas += 1
                github.update(ok=False, erro=msg_erro(e, "")[:160])
                if falhas in (1, 10):
                    log(f"GitHub sem resposta: {github['erro']}")
                espera = 120 if falhas < 5 else 15 * 60
        github_acordar.wait(espera)
        github_acordar.clear()


def configurar_github(args):
    cfg = load_cfg()
    acao = " ".join(args).strip()
    if acao.lower() in ("apagar", "remover", "desligar"):
        gravar_cfg("github", None)
        gravar_cfg("github_token", None)
        print("GitHub desligado do painel.")
        return 0
    if acao.lower() == "token":
        import getpass
        try:
            t = getpass.getpass("Cola o token (não aparece no ecrã; Enter vazio para apagar): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 1
        if not t:
            gravar_cfg("github_token", None)
            print("Token apagado; o painel volta a usar a página pública.")
            return 0
        cfg = {**cfg, "github_token": t}
    elif acao:
        u = utilizador_gh(acao)
        if not u:
            print("Isso não parece um utilizador do GitHub.")
            return 1
        cfg = {**cfg, "github": u}
    if not utilizador_gh(cfg.get("github")):
        print("Uso: python painel.py --github o_teu_utilizador   (ou: --github token | --github apagar)")
        return 1
    try:
        dias, total = ler_github(cfg)
    except Exception as e:  # noqa: BLE001
        print("Não consegui ler o GitHub:", msg_erro(e, ""))
        return 1
    soma = sum(x["n"] or 0 for x in dias)
    print(f"{cfg['github']}: {total if total is not None else soma} contribuições no último ano"
          + (" (pela API, com token)." if cfg.get("github_token") else "."))
    gravar_cfg("github", cfg["github"])
    if acao.lower() == "token":
        gravar_cfg("github_token", cfg["github_token"])
    print("Guardado. No painel, toca no botão do GitHub.")
    avisar_painel(load_cfg())
    return 0


# ------------------------------------------------------------------ futebol (jogos em direto)
# Dados publicos da ESPN (os mesmos que o site deles usa; sem registo nem chave). Uma vez por dia (e ao meio-dia)
# ve se as equipas seguidas jogam hoje; durante o jogo pergunta de poucos em poucos segundos so o estado e os golos
# (pedidos pequenos, sempre pela mesma ligacao). Fora dos dias de jogo nao gasta nada.
ESPN_SITE = os.environ.get("PAINEL_ESPN_SITE", "https://site.api.espn.com")
ESPN_CORE = os.environ.get("PAINEL_ESPN_CORE", "https://sports.core.api.espn.com")
NOMES_LIGAS = {"por.1": "Liga Portugal", "por.taca.portugal": "Taça de Portugal", "uefa.champions": "Liga dos Campeões",
               "uefa.europa": "Liga Europa", "uefa.europa.conf": "Liga Conferência", "club.friendly": "Particular",
               "uefa.nations": "Liga das Nações", "uefa.euroq": "Qualificação Euro", "fifa.worldq.uefa": "Qualificação Mundial",
               "fifa.friendly": "Particular", "uefa.euro": "Euro", "fifa.world": "Mundial"}
NOMES_PT = {"Spain": "Espanha", "Germany": "Alemanha", "France": "França", "Italy": "Itália", "England": "Inglaterra",
            "Netherlands": "Países Baixos", "Belgium": "Bélgica", "Croatia": "Croácia", "Switzerland": "Suíça",
            "Denmark": "Dinamarca", "Poland": "Polónia", "Czechia": "Chéquia", "Czech Republic": "Chéquia",
            "Scotland": "Escócia", "Wales": "País de Gales", "Republic of Ireland": "Irlanda", "Ireland": "Irlanda",
            "Northern Ireland": "Irlanda do Norte", "Sweden": "Suécia", "Norway": "Noruega", "Finland": "Finlândia",
            "Iceland": "Islândia", "Austria": "Áustria", "Hungary": "Hungria", "Slovakia": "Eslováquia",
            "Slovenia": "Eslovénia", "Serbia": "Sérvia", "Greece": "Grécia", "Turkey": "Turquia", "Türkiye": "Turquia",
            "Ukraine": "Ucrânia", "Romania": "Roménia", "Bulgaria": "Bulgária", "Albania": "Albânia",
            "Georgia": "Geórgia", "Armenia": "Arménia", "Azerbaijan": "Azerbaijão", "Luxembourg": "Luxemburgo",
            "Cyprus": "Chipre", "North Macedonia": "Macedónia do Norte", "Bosnia and Herzegovina": "Bósnia",
            "Bosnia-Herzegovina": "Bósnia", "Estonia": "Estónia", "Latvia": "Letónia", "Lithuania": "Lituânia",
            "San Marino": "São Marinho", "Faroe Islands": "Ilhas Faroé", "Belarus": "Bielorrússia",
            "Moldova": "Moldávia", "Kazakhstan": "Cazaquistão", "Brazil": "Brasil", "Uruguay": "Uruguai",
            "Mexico": "México", "United States": "Estados Unidos", "USA": "Estados Unidos", "Morocco": "Marrocos",
            "Japan": "Japão", "South Korea": "Coreia do Sul", "Saudi Arabia": "Arábia Saudita", "Egypt": "Egito",
            "Cape Verde": "Cabo Verde", "Cameroon": "Camarões", "Ivory Coast": "Costa do Marfim",
            "Ghana": "Gana", "Nigeria": "Nigéria", "Algeria": "Argélia", "Tunisia": "Tunísia", "Canada": "Canadá",
            "Colombia": "Colômbia", "Australia": "Austrália", "Qatar": "Catar", "Iran": "Irão"}
# estado do jogo -> texto (o resto usa o relogio, ex.: 67')
NOMES_LIGAS_EN = {"por.1": "Liga Portugal", "por.taca.portugal": "Portuguese Cup", "uefa.champions": "Champions League",
                  "uefa.europa": "Europa League", "uefa.europa.conf": "Conference League", "club.friendly": "Friendly",
                  "uefa.nations": "Nations League", "uefa.euroq": "Euro qualifying", "fifa.worldq.uefa": "World Cup qualifying",
                  "fifa.friendly": "Friendly", "uefa.euro": "Euro", "fifa.world": "World Cup"}
FASES_EN = {"STATUS_HALFTIME": "Half-time", "STATUS_FULL_TIME": "Full time", "STATUS_FINAL": "Full time",
            "STATUS_FINAL_AET": "Full time (a.e.t.)", "STATUS_FINAL_PEN": "Full time (pens)", "STATUS_SHOOTOUT": "Penalties",
            "STATUS_END_OF_REGULATION": "End of normal time", "STATUS_END_OF_EXTRATIME": "End of extra time",
            "STATUS_POSTPONED": "Postponed", "STATUS_CANCELED": "Cancelled", "STATUS_ABANDONED": "Abandoned",
            "STATUS_SUSPENDED": "Suspended", "STATUS_DELAYED": "Delayed"}


NOMES_EN = {v: k for k, v in NOMES_PT.items()}   # para a interface em ingles (Espanha -> Spain)


def lingua_cfg(cfg):
    return "en" if cfg.get("lingua") == "en" else "pt"


FASES = {"STATUS_HALFTIME": "Intervalo", "STATUS_FULL_TIME": "Terminou", "STATUS_FINAL": "Terminou",
         "STATUS_FINAL_AET": "Terminou (prol.)", "STATUS_FINAL_PEN": "Terminou (pen.)", "STATUS_SHOOTOUT": "Penáltis",
         "STATUS_END_OF_REGULATION": "Fim do tempo regulamentar", "STATUS_END_OF_EXTRATIME": "Fim do prolongamento",
         "STATUS_POSTPONED": "Adiado", "STATUS_CANCELED": "Cancelado", "STATUS_ABANDONED": "Interrompido",
         "STATUS_SUSPENDED": "Suspenso", "STATUS_DELAYED": "Atrasado"}

futebol = {"jogos": [], "rev": 0, "dia": None, "erro": None}
futebol_cond = threading.Condition()       # a pagina fica a espera de mudancas (sem perguntar a toda a hora)


def futebol_mudou():
    with futebol_cond:
        futebol["rev"] += 1
        futebol_cond.notify_all()


def espn(base, caminho):
    """Um pedido a ESPN (a ligacao fica aberta entre pedidos, como as do Google: poupa o aperto de maos de cada vez)."""
    estado_h, d = api_pedido(base, "GET", caminho, cab={"User-Agent": "Mozilla/5.0 (Painel)", "Accept": "application/json"}, tempo=12)
    if estado_h >= 400:
        raise RuntimeError(f"a ESPN respondeu {estado_h}")
    return d


def nome_equipa(t):
    n = str(t.get("shortDisplayName") or t.get("displayName") or t.get("name") or "?")
    return NOMES_PT.get(n, NOMES_PT.get(str(t.get("displayName") or ""), n))


def quando(iso):
    try:
        return dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def jogos_do_dia(cfg, dia):
    """Os jogos das equipas seguidas nesse dia (um pedido pequeno por competicao)."""
    seguidas = {str(e["id"]): e for e in cfg.get("futebol") or [] if e.get("id") and e.get("ativo", True) is not False}
    ligas = []
    for e in seguidas.values():
        for s in e.get("ligas") or []:
            if s not in ligas:
                ligas.append(s)
    achados, erros = {}, 0
    for slug in ligas:
        try:
            d = espn(ESPN_SITE, f"/apis/site/v2/sports/soccer/{urllib.parse.quote(slug)}/scoreboard?dates={dia:%Y%m%d}")
        except Exception:  # noqa: BLE001  (uma competicao que falha nao estraga as outras)
            erros += 1
            continue
        for ev in (d or {}).get("events") or []:
            try:                                   # um jogo com dados estranhos e ignorado, os outros continuam
                comp = (ev.get("competitions") or [{}])[0]
                cs = comp.get("competitors") or []
                ids = {str((c.get("team") or {}).get("id") or c.get("id")) for c in cs}
                minhas = [i for i in ids if i in seguidas]
                if len(cs) != 2 or not minhas:
                    continue
                casa = next((c for c in cs if c.get("homeAway") == "home"), cs[0])
                fora = next((c for c in cs if c is not casa), cs[1])
                st = comp.get("status") or ev.get("status") or {}
                tipo = st.get("type") or {}
                achados[str(ev["id"])] = {
                    "id": str(ev["id"]), "liga": slug, "liga_nome": NOMES_LIGAS.get(slug, slug),
                    "inicio": quando(ev.get("date")), "hora_certa": comp.get("timeValid", True) is not False,
                    "seguida": minhas[0],
                    "casa": {"id": str(casa.get("id") or (casa.get("team") or {}).get("id")),
                             "nome": nome_equipa(casa.get("team") or {}), "golos": int(float(casa.get("score") or 0))},
                    "fora": {"id": str(fora.get("id") or (fora.get("team") or {}).get("id")),
                             "nome": nome_equipa(fora.get("team") or {}), "golos": int(float(fora.get("score") or 0))},
                    "estado": tipo.get("state") or "pre", "fase": tipo.get("name") or "",
                    "relogio": st.get("displayClock") or "", "golo_t": 0.0}
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                continue
    if erros == len(ligas) and ligas:
        raise RuntimeError("não consegui falar com a ESPN")
    return sorted(achados.values(), key=lambda j: j["inicio"] or 0)


def atualizar_jogo(j):
    """Estado, relogio e golos de um jogo (3 pedidos pequenos). Devolve True se algo mudou."""
    base = f"/v2/sports/soccer/leagues/{j['liga']}/events/{j['id']}/competitions/{j['id']}"
    st = espn(ESPN_CORE, base + "/status") or {}
    tipo = st.get("type") or {}
    antes = (j["estado"], j["fase"], j["relogio"], j["casa"]["golos"], j["fora"]["golos"])
    j["estado"], j["fase"], j["relogio"] = tipo.get("state") or j["estado"], tipo.get("name") or j["fase"], \
        st.get("displayClock") or j["relogio"]
    if j["estado"] != "pre":
        for lado in ("casa", "fora"):
            g = espn(ESPN_CORE, f"{base}/competitors/{j[lado]['id']}/score") or {}
            novo = int(float(g.get("value") or 0))
            if novo > j[lado]["golos"]:
                j["golo_t"] = time.time()
                j["golo_de"] = j[lado]["id"]
            j[lado]["golos"] = novo
    return antes != (j["estado"], j["fase"], j["relogio"], j["casa"]["golos"], j["fora"]["golos"])


def em_jogo(j):
    return j["estado"] == "in" and j["fase"] != "STATUS_HALFTIME"


futebol_acordar = threading.Event()


def loop_futebol():
    ultima_procura, avisos = 0.0, 0
    while True:
        futebol_acordar.clear()
        cfg = load_cfg()
        agora = time.time()
        hoje = dt.date.today()
        try:
            if not any(e.get("ativo", True) is not False for e in cfg.get("futebol") or []):
                if futebol["jogos"]:
                    futebol.update(jogos=[], dia=None)
                    futebol_mudou()
                futebol_acordar.wait(600)
                continue
            vivos = [j for j in futebol["jogos"] if j["estado"] == "in"]
            # procura os jogos do dia: ao arrancar, ao mudar o dia e ao meio-dia (horas podem mudar)
            meio_dia = dt.datetime.combine(hoje, dt.time(12)).timestamp()
            if not vivos and (futebol["dia"] != hoje or (ultima_procura < meio_dia <= agora)):
                novos = jogos_do_dia(cfg, hoje)
                # um jogo de ontem que ainda esta a decorrer nao desaparece a meia-noite
                novos += [j for j in futebol["jogos"] if j["estado"] == "in" and j["id"] not in {n["id"] for n in novos}]
                futebol.update(jogos=novos, dia=hoje, erro=None)
                ultima_procura = agora
                futebol_mudou()
            mudou = False
            for j in futebol["jogos"]:
                if j["estado"] != "post" and j["inicio"] and agora >= j["inicio"] - 600 and agora < j["inicio"] + 4 * 3600:
                    mudou |= atualizar_jogo(j)
            # 4 h depois da hora marcada sem a ESPN o dar por acabado: um jogo "em direto" passa a terminado e um que
            # nunca comecou (adiado) sai da lista. Antes ficavam para sempre e o painel nunca procurava os jogos do dia
            # seguinte (e a pagina ficava a perguntar pelo resultado sem parar).
            velhos = [j for j in futebol["jogos"] if j["estado"] != "post" and j["inicio"] and agora >= j["inicio"] + 4 * 3600]
            if velhos:
                futebol["jogos"] = [j for j in futebol["jogos"] if not (j in velhos and j["estado"] == "pre")]
                for j in velhos:
                    j["estado"] = "post"
                mudou = True
            if mudou:
                futebol_mudou()
            futebol["erro"] = None
            avisos = 0
        except Exception as e:  # noqa: BLE001
            futebol["erro"] = msg_erro(e, "")[:160]
            avisos += 1
            if avisos in (1, 20):
                log(f"Futebol: {futebol['erro']}")
        # quanto esperar: em jogo, poucos segundos; no intervalo/antes do inicio, 30-60 s; de resto, ate ao proximo
        agora = time.time()
        pendentes = [j for j in futebol["jogos"] if j["estado"] != "post" and j["inicio"]]
        if any(em_jogo(j) for j in pendentes):
            espera = num(cfg, "futebol_seg")
        elif any(j["estado"] == "in" for j in pendentes):
            espera = 30.0
        elif any(agora >= j["inicio"] - 600 for j in pendentes):
            espera = 30.0 if any(agora >= j["inicio"] - 60 for j in pendentes) else 60.0
        else:
            amanha = dt.datetime.combine(hoje + dt.timedelta(days=1), dt.time(0, 1)).timestamp()
            alvos = [j["inicio"] - 600 for j in pendentes] + [amanha]
            if ultima_procura < dt.datetime.combine(hoje, dt.time(12)).timestamp():
                alvos.append(dt.datetime.combine(hoje, dt.time(12)).timestamp())
            espera = min(max(5.0, min(a for a in alvos if a > agora - 5) - agora), 3600.0)
            fechar_api(ESPN_CORE)                   # fora dos jogos nao fica nenhuma ligacao aberta
            fechar_api(ESPN_SITE)
        if futebol["erro"]:
            espera = max(espera, 30.0)
        futebol_acordar.wait(espera)                   # as definicoes acordam-no quando as equipas mudam


def futebol_para_pagina(cfg=None):
    agora = time.time()
    js, en = [], lingua_cfg(cfg or load_cfg()) == "en"
    trad = (lambda e: dict(e, nome=NOMES_EN.get(e["nome"], e["nome"]))) if en else (lambda e: e)
    for j in futebol["jogos"]:
        if j["estado"] == "post" and j["inicio"] and dt.date.fromtimestamp(j["inicio"]) != dt.date.today():
            continue                                # o resultado final fica ate ao fim do dia
        golo = agora - j.get("golo_t", 0) if j.get("golo_t") else None
        js.append({"id": j["id"], "liga": NOMES_LIGAS_EN.get(j["liga"], j["liga_nome"]) if en else j["liga_nome"],
                   "inicio": int(j["inicio"] * 1000) if j["inicio"] else None,
                   "hora_certa": j["hora_certa"], "estado": j["estado"], "fase": (FASES_EN if en else FASES).get(j["fase"], ""),
                   "relogio": j["relogio"], "casa": trad(j["casa"]), "fora": trad(j["fora"]), "seguida": j["seguida"],
                   "golo": golo is not None and golo < 90, "golo_nosso": j.get("golo_de") == j["seguida"]})
    return {"rev": futebol["rev"], "jogos": js}


def configurar_futebol(args):
    """--futebol [AAAA-MM-DD]: mostra os jogos das equipas seguidas nesse dia (por omissao, hoje)."""
    cfg = load_cfg()
    if not cfg.get("futebol"):
        print("Não há equipas configuradas (opção \"futebol\" no config.json).")
        return 1
    try:
        dia = dt.date.fromisoformat(args[0]) if args else dt.date.today()
    except ValueError:
        print("Uso: python painel.py --futebol [AAAA-MM-DD]")
        return 1
    print("A seguir:", ", ".join(e.get("nome") or str(e["id"]) for e in cfg["futebol"]))
    try:
        jogos = jogos_do_dia(cfg, dia)
    except Exception as e:  # noqa: BLE001
        print("Não consegui falar com a ESPN:", msg_erro(e, ""))
        return 1
    if not jogos:
        print(f"Sem jogos a {dia:%d/%m/%Y}.")
        return 0
    for j in jogos:
        try:
            atualizar_jogo(j)
        except Exception:  # noqa: BLE001
            pass
        hora = dt.datetime.fromtimestamp(j["inicio"]).strftime("%H:%M") if j["inicio"] else "?"
        estado = FASES.get(j["fase"]) or (j["relogio"] if j["estado"] == "in" else ("Por começar" if j["estado"] == "pre" else ""))
        print(f"  {hora}  {j['casa']['nome']} {j['casa']['golos']}-{j['fora']['golos']} {j['fora']['nome']}"
              f"  ({j['liga_nome']}; {estado})")
    return 0


# ------------------------------------------------------- ecra e brilho a noite
# O Android nao deixa o Termux apagar/acender o ecra nem mudar o brilho sem root. Quem o faz e a app
# "Painel Ecra" (painel-ecra.apk): o painel envia-lhe avisos (intents) e ela executa.
APP_ECRA = "pt.painel.ecra/.Recetor"
INTENT_LIGAR = "pt.painel.ecra.LIGAR"
INTENT_DESLIGAR = "pt.painel.ecra.DESLIGAR"
INTENT_BRILHO = "pt.painel.ecra.BRILHO"
ecra = {"ligado": True, "enviado": None, "brilho": None, "falhas_e": 0, "espera_e": 0.0, "falhas_b": 0, "espera_b": 0.0}


def minutos(hhmm):
    h, m = str(hhmm).strip().split(":")
    return int(h) * 60 + int(m)


def janela_horas(ini, fim, agora):
    """Minutos desde 'ini' se agora estiver entre 'ini' e 'fim' (pode passar da meia-noite); senao None."""
    try:
        i, f = minutos(ini), minutos(fim)
    except (TypeError, ValueError, AttributeError):
        return None                                    # horario desligado ou mal escrito
    m = agora.hour * 60 + agora.minute
    desde, dur = (m - i) % 1440, (f - i) % 1440
    return desde if dur and desde < dur else None


def em_bloqueio(cfg, agora):
    """Esta numa das horas em que o ecra bloqueia se o PC estiver desligado (noite ou dia)?"""
    return any(janela_horas(cfg.get(a), cfg.get(b), agora) is not None
               for a, b in (("noite_inicio", "noite_fim"), ("dia_inicio", "dia_fim")))


def ecra_desejado(cfg, agora):
    """True = ecra ligado; False = desligado; None = ainda nao se sabe (o PC ainda nao foi visto)."""
    if alarme_no_ecra() or not em_bloqueio(cfg, agora):
        return True
    p = estado
    if p.get("sem_rede"):
        return False                                   # nao da para ver o PC: fica so pelas horas
    if p["ligado"] is None:
        return None
    if p["ligado"]:
        return True
    desligado_ha = time.time() - (p.get("falha_desde") or time.time())
    return desligado_ha < num(cfg, "noite_espera_min") * 60


def brilho_desejado(cfg, agora):
    """Brilho (0-100 ou "auto"). Desde 'brilho_inicio' desce aos poucos ate 'brilho_noite'; de manha volta."""
    if not cfg.get("brilho_inicio"):
        return None                                    # funcao desligada: nao mexe no brilho
    if alarme["a_tocar"]:
        return "auto"                                  # a tocar: o brilho segue a luz do quarto
    dia = cfg.get("brilho_dia", "auto")
    try:
        base = 60 if dia == "auto" else max(1, min(100, int(dia)))   # do brilho automatico desce a partir de 60 %
    except (TypeError, ValueError):
        dia, base = "auto", 60                         # mal escrito no config.json: fica no automatico
    if dia != "auto":
        dia = base
    desde = janela_horas(cfg["brilho_inicio"], cfg.get("noite_fim") or "07:30", agora)
    if desde is None:
        return dia
    fim = int(num(cfg, "brilho_noite"))
    p = min(1.0, desde / max(1.0, num(cfg, "brilho_transicao_min")))
    return int(round((base + (fim - base) * p) / 2) * 2)  # degraus de 2 %


def enviar_app(acao, extras=(), detalhado=False):
    """Envia um aviso a app Painel Ecra. Devolve True se o Android o aceitou."""
    ok, saida = False, ""
    base = ["am", "broadcast", "-n", APP_ECRA, "-a", acao, *extras]
    for cmd in (base[:2] + ["--user", "0"] + base[2:], base):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=30,
                               stdin=subprocess.DEVNULL)
            saida = (r.stdout + r.stderr).strip()
            ok = r.returncode == 0 and "Exception" not in saida and "Error" not in saida
        except FileNotFoundError:
            saida = "comando am não encontrado (no Termux: pkg install termux-am)"
        except subprocess.TimeoutExpired:
            saida = "o comando am não respondeu em 30 s"
        if detalhado:
            print(f"   $ {' '.join(cmd)}\n     " + (saida.replace("\n", "\n     ") or "(sem resposta)"))
        if ok:
            break
    return ok, saida


def enviar_ecra(ligar, detalhado=False):
    ok, saida = enviar_app(INTENT_LIGAR if ligar else INTENT_DESLIGAR, detalhado=detalhado)
    log(f"Ecrã: pedi à app Painel Ecrã para {'ligar' if ligar else 'desligar'}"
        + ("." if ok else f", mas falhou: {saida[-200:]}"))
    return ok


def enviar_brilho(nivel, detalhado=False, avisar=True):
    ok, saida = enviar_app(INTENT_BRILHO, ["--ei", "nivel", "-1" if nivel == "auto" else str(int(nivel))],
                           detalhado=detalhado)
    if detalhado or (not ok and avisar):
        log(f"Brilho: {'automático' if nivel == 'auto' else str(nivel) + ' %'}"
            + ("." if ok else f" (falhou: {saida[-200:]})"))
    return ok


def testar_ecra(alvo):
    """Teste no proprio telemovel: desliga o ecra, espera e volta a liga-lo."""
    print("Teste do ecrã (versão do painel de " + time.strftime("%d/%m %H:%M", time.localtime(VERSAO)) + ")")
    if alvo in ("teste", "desligar"):
        print("1) Daqui a 5 segundos peço à app Painel Ecrã para DESLIGAR o ecrã…", flush=True)
        time.sleep(5)
        ok1 = enviar_ecra(False, detalhado=True)
        if alvo == "desligar":
            return 0 if ok1 else 1
        print("2) Daqui a 10 segundos peço para o LIGAR outra vez…", flush=True)
        time.sleep(10)
    ok2 = enviar_ecra(True, detalhado=True)
    if alvo == "ligar":
        return 0 if ok2 else 1
    print("\nSe o ecrã apagou e voltou a acender, está tudo a funcionar. Se não, abre a app Painel Ecrã e\n"
          "confirma que diz «Permissão ativa»; se aparecer um erro acima, copia-me essas linhas.")
    return 0


def loop_ecra():
    dentro = None
    while True:
        ecra_acordar.clear()
        try:
            cfg, agora = load_cfg(), dt.datetime.now()
            agora_dentro = em_bloqueio(cfg, agora)
            if agora_dentro and dentro is False:
                pc_verificar.set()                     # comecou uma janela: ve ja se o PC esta ligado
            dentro = agora_dentro
            d, t = ecra_desejado(cfg, agora), time.time()
            if d is not None:
                ecra["ligado"] = d
                if d != ecra["enviado"] and (t >= ecra["espera_e"] or d != ecra.get("pedido_e")):
                    ecra["pedido_e"] = d
                    if ecra["enviado"] is None and d:  # ao arrancar de dia nao e preciso fazer nada
                        ecra["enviado"] = d
                    elif enviar_ecra(d):
                        ecra.update(enviado=d, falhas_e=0, espera_e=0.0)
                    else:                              # falhou: tenta de novo daqui a 1, 2, 4... ate 30 min
                        ecra["falhas_e"] += 1
                        ecra["espera_e"] = t + min(1800, 60 * 2 ** min(ecra["falhas_e"] - 1, 5))
            b = brilho_desejado(cfg, agora)
            if b is not None and b != ecra["brilho"] and t >= ecra["espera_b"]:
                if enviar_brilho(b, avisar=ecra["falhas_b"] in (0, 3)):
                    ecra.update(brilho=b, falhas_b=0, espera_b=0.0)
                else:                                  # sem a app (ou o "am" falhou): 2, 4, 8... ate 60 min
                    ecra["falhas_b"] += 1
                    ecra["espera_b"] = t + min(3600, 120 * 2 ** min(ecra["falhas_b"] - 1, 5))
        except Exception as e:  # noqa: BLE001
            log(f"Ecrã: erro inesperado: {e}")
        ecra_acordar.wait(30)                          # o despertador acorda-o mais cedo


# ----------------------------------------------------------------- despertadores
# Ficam no proprio telemovel (config.json, chave "alarmes"). A hora certa o painel acende o ecra e toca um som
# pelo Termux (pkg install play-audio): comeca baixo e vai subindo. Para ao tocar em Parar, ou sozinho ao fim
# de alguns minutos. Adiar volta a tocar daqui a 'soneca_min' minutos.
SONS_ALARME = [os.path.join(BASE, f"alarme_{i}.wav") for i in (1, 2, 3)]   # o mesmo toque, cada vez mais alto
alarme = {"a_tocar": None, "soneca": None, "depois": 0.0, "proc": None, "fila": []}
alarme_lock = threading.Lock()
sons_lock = threading.Lock()
alarme_acordar = threading.Event()
ecra_acordar = threading.Event()


_tocador = {"t": -1e9, "prog": None}


def tocador():
    """O programa do som (procura-o no maximo de 5 em 5 min: a pagina pergunta de 30 em 30 s)."""
    if time.monotonic() - _tocador["t"] > 300:
        _tocador.update(t=time.monotonic(), prog=shutil.which("play-audio"))
    return _tocador["prog"]


def alarmes_cfg(cfg):
    """A lista do config.json, validada e por ordem da hora. dias: 0 = segunda ... 6 = domingo (vazio = uma vez)."""
    out = []
    for a in cfg.get("alarmes") or []:
        try:
            h, m = int(a["h"]), int(a["m"])
            dias = sorted({int(d) for d in a.get("dias") or [] if 0 <= int(d) <= 6})
            em = float(a["em"]) if a.get("em") else None   # hora exata (temporizador, "amanha as 7"): toca so uma vez
            if em is not None and not 0 < em < 4e9:         # um valor absurdo rebentava com todos os despertadores e com a pagina
                raise ValueError(em)
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= h < 24 and 0 <= m < 60:
            x = {"id": str(a.get("id") or f"{h:02d}{m:02d}"), "h": h, "m": m, "dias": [] if em else dias,
                 "ativo": bool(a.get("ativo", True))}
            if em:
                x["em"] = em
            if a.get("nome"):
                x["nome"] = str(a["nome"])[:60]       # lembrete ou temporizador (aparece quando toca)
            out.append(x)
    out.sort(key=lambda a: (a.get("em") or 0, a["h"], a["m"]))
    return out


def proximo_toque(a, depois):
    """Proxima vez, a seguir a 'depois' (datetime local), em que o despertador toca."""
    if a.get("em"):
        d = dt.datetime.fromtimestamp(a["em"]).replace(microsecond=0)
        return d if d > depois else None
    for n in range(8):
        d = (depois + dt.timedelta(days=n)).replace(hour=a["h"], minute=a["m"], second=0, microsecond=0)
        if d > depois and (not a["dias"] or d.weekday() in a["dias"]):
            return d
    return None


def gerar_sons():
    """Cria o toque (tres notas que sobem, como uma marimba) em 3 volumes. So na primeira vez."""
    with sons_lock:
        if not all(os.path.exists(f) for f in SONS_ALARME):
            _gerar_sons()


def _gerar_sons():
    import array
    import math
    import wave
    taxa, onda = 22050, array.array("h")
    notas, passo, total = (1047, 1319, 1568, 2093), 0.22, 2.6         # do, mi, sol, do; depois silencio
    base = [0.0] * int(taxa * total)
    for i, f in enumerate(notas):
        ini, w = int(taxa * passo * i), 2 * math.pi * f / taxa
        for k in range(int(taxa * 0.9)):
            env = min(1.0, k / 110) * math.exp(-k / (taxa * 0.16))
            base[ini + k] += env * (0.75 * math.sin(w * k) + 0.25 * math.sin(2 * w * k))
    for f, vol in zip(SONS_ALARME, (0.22, 0.5, 0.9)):
        onda = array.array("h", (int(max(-1.0, min(1.0, v * vol)) * 32000) for v in base))
        with wave.open(f + ".tmp", "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(taxa)
            w.writeframes(onda.tobytes())
        os.replace(f + ".tmp", f)


def som_alarme(desde):
    """Toca ate o despertador parar: ~15 s baixinho, depois medio, depois alto."""
    prog = tocador()
    if not prog:
        log("Despertador: sem som (falta no Termux: pkg install play-audio).")
        return
    try:
        gerar_sons()
    except OSError as e:
        log(f"Despertador: não consegui criar o som ({e}).")
        return
    n, rapidas = 0, 0
    while (alarme["a_tocar"] or {}).get("desde") == desde:
        f = SONS_ALARME[0 if n < 6 else (1 if n < 14 else 2)]
        try:
            p = subprocess.Popen([prog, f], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except OSError as e:
            log(f"Despertador: o play-audio falhou ({e}).")
            return
        alarme["proc"], t0 = p, time.monotonic()
        p.wait()
        n += 1
        if (alarme["a_tocar"] or {}).get("desde") != desde:
            break
        # o som dura 2,6 s: se o play-audio sai logo, esta a falhar. Antes repetia-o sem parar durante 10 min
        # (centenas de processos por minuto); agora tenta 3 vezes e desiste (a pagina toca os bipes dela)
        rapidas = rapidas + 1 if time.monotonic() - t0 < 1.0 else 0
        if rapidas >= 3:
            log("Despertador: o play-audio não está a tocar o som (sai logo); desisto deste toque.")
            return
        if rapidas:
            time.sleep(1)


def calar():
    p = alarme.get("proc")
    if p and p.poll() is None:
        try:
            p.terminate()
        except OSError:
            pass


def tocar_alarme(aid, hora, nome=None):
    with alarme_lock:
        if alarme["a_tocar"]:                           # ja esta outro a tocar: este toca a seguir
            if alarme["a_tocar"]["id"] != aid and all(x[0] != aid for x in alarme["fila"]):
                alarme["fila"].append((aid, hora, nome))
            return
        alarme["a_tocar"] = {"id": aid, "hora": hora, "desde": time.time(), "nome": nome}
        alarme["soneca"] = None
        desde = alarme["a_tocar"]["desde"]
    log(f"Despertador das {hora}: a tocar.")
    ecra_acordar.set()                                  # acende ja o ecra (nao espera pela volta seguinte)
    threading.Thread(target=som_alarme, args=(desde,), daemon=True).start()


def parar_alarme(adiar=False, motivo=""):
    cfg = load_cfg()
    with alarme_lock:
        a = alarme["a_tocar"]
        if not a:
            return
        alarme["a_tocar"] = None
        if adiar:
            alarme["soneca"] = {"id": a["id"], "hora": a["hora"], "nome": a.get("nome"),
                                "t": time.time() + num(cfg, "soneca_min") * 60}
        alarme["depois"] = time.time() + 5 * 60         # o ecra fica aceso mais 5 min
    calar()
    log(f"Despertador das {a['hora']}: " + (f"adiado {num(cfg, 'soneca_min'):g} min." if adiar else
                                            "parado" + (f" ({motivo})." if motivo else ".")))
    alarme_acordar.set()
    ecra_acordar.set()


def alarme_no_ecra():
    """Enquanto toca (e 5 min depois de parar) o ecra fica aceso, mesmo a noite."""
    return bool(alarme["a_tocar"]) or time.time() < alarme["depois"]


def loop_alarmes():
    visto = dt.datetime.now()                          # so toca o que vier depois de o painel arrancar
    while True:
        alarme_acordar.clear()                         # limpa antes de olhar: um aviso a meio nao se perde
        espera = 30.0
        try:
            cfg, agora = load_cfg(), dt.datetime.now()
            a_tocar, maximo = alarme["a_tocar"], num(cfg, "alarme_max_min") * 60
            if a_tocar and time.time() - a_tocar["desde"] >= maximo:
                parar_alarme(motivo="ninguém o parou")
            elif a_tocar:
                espera = min(espera, a_tocar["desde"] + maximo - time.time())   # cala-se a hora certa
            if alarme["fila"] and not alarme["a_tocar"]:
                espera = min(espera, 2.0)
            if not alarme["a_tocar"] and alarme["fila"] and time.time() - alarme["depois"] > -5 * 60 + 2:
                tocar_alarme(*alarme["fila"].pop(0))         # o que ficou a espera (2 s depois de parar o anterior)
            son = alarme["soneca"]
            if son and time.time() >= son["t"]:
                tocar_alarme(son["id"], son["hora"], son.get("nome"))
            elif son:
                espera = min(espera, son["t"] - time.time())
            lista, desativar = alarmes_cfg(cfg), []
            for a in lista:
                if not a["ativo"]:
                    continue
                t = proximo_toque(a, visto)                 # so o que calhou desde a ultima volta
                if t and t <= agora:
                    if (agora - t).total_seconds() < 180:   # mais atrasado do que isso ja nao toca
                        tocar_alarme(a["id"], f"{a['h']:02d}:{a['m']:02d}", a.get("nome"))
                    if not a["dias"]:
                        desativar.append(a["id"])            # os de uma so vez desligam-se depois de tocar
                    t = proximo_toque(a, agora)
                elif a.get("em") and not t:
                    desativar.append(a["id"])                # hora exata que ja passou (painel desligado)
                if t:
                    espera = min(espera, (t - agora).total_seconds())
            if desativar:                                    # temporizadores e lembretes saem da lista
                lista = [a for a in lista if not (a["id"] in desativar and a.get("em"))]
                for a in lista:
                    if a["id"] in desativar:
                        a["ativo"] = False
                gravar_cfg("alarmes", lista)
            visto = agora
        except Exception as e:  # noqa: BLE001
            log(f"Despertador: erro inesperado: {e}")
        alarme_acordar.wait(max(0.2, min(espera + 0.05, 30)))


def alarmes_para_pagina(cfg=None):
    cfg, agora = cfg or load_cfg(), dt.datetime.now()
    lista, prox = alarmes_cfg(cfg), None
    for a in lista:
        t = proximo_toque(a, agora) if a["ativo"] else None
        a["prox"] = int(t.timestamp() * 1000) if t else None
        if a["prox"] and (prox is None or a["prox"] < prox):
            prox = a["prox"]
    t, s = alarme["a_tocar"], alarme["soneca"]
    if s and (prox is None or s["t"] * 1000 < prox):
        prox = int(s["t"] * 1000)
    return {"lista": lista, "prox": prox, "som": bool(tocador()), "soneca_min": int(num(cfg, "soneca_min")),
            "a_tocar": {"hora": t["hora"], "desde": int(t["desde"] * 1000), "nome": t.get("nome")} if t else None,
            "soneca": {"hora": s["hora"], "t": int(s["t"] * 1000), "nome": s.get("nome")} if s else None}


def guardar_alarme(dados):
    """Cria ou muda um despertador (vindo da pagina). Devolve a mensagem de erro, ou None."""
    try:
        h, m = int(dados["h"]), int(dados["m"])
        dias = sorted({int(d) for d in dados.get("dias") or [] if 0 <= int(d) <= 6})
    except (KeyError, TypeError, ValueError):
        return "Hora inválida."
    if not (0 <= h < 24 and 0 <= m < 60):
        return "Hora inválida."
    lista = alarmes_cfg(load_cfg())
    aid = str(dados.get("id") or "")
    novo = {"id": aid or hashlib.sha1(f"{time.time()}".encode()).hexdigest()[:8], "h": h, "m": m, "dias": dias,
            "ativo": bool(dados.get("ativo", True))}
    antigo = next((a for a in lista if a["id"] == novo["id"]), None) or {}
    em, nome = dados.get("em"), dados.get("nome")
    if antigo.get("h") == h and antigo.get("m") == m:  # ligar/desligar na lista nao estraga um temporizador
        em, nome = em or antigo.get("em"), nome or antigo.get("nome")
    if em:
        try:
            novo.update(em=float(em), dias=[])
        except (TypeError, ValueError):
            return "Hora inválida."
        if not 0 < novo["em"] < 4e9:
            return "Hora inválida."
    if nome:
        novo["nome"] = str(nome)[:60]
    lista = [a for a in lista if a["id"] != novo["id"]] + [novo]
    if len(lista) > 20:
        return "Já tens 20 despertadores."
    gravar_cfg("alarmes", sorted(lista, key=lambda a: (a.get("em") or 0, a["h"], a["m"])))
    threading.Thread(target=gerar_sons, daemon=True).start()   # deixa o som pronto antes de ser preciso
    alarme_acordar.set()
    return None


def configurar_alarme(args):
    """python painel.py --alarme teste: toca o som uma vez em cada volume (para acertar o volume do telemovel)."""
    if (args or [""])[0] != "teste":
        print("Uso: python painel.py --alarme teste   (os despertadores criam-se no painel)")
        return 1
    prog = tocador()
    if not prog:
        print("Falta o programa do som. No Termux corre: pkg install play-audio")
        return 1
    gerar_sons()
    for f, nome in zip(SONS_ALARME, ("baixo", "médio", "alto")):
        print(f"Som {nome}…", flush=True)
        subprocess.run([prog, f], stdin=subprocess.DEVNULL)
    print("Se não ouviste nada, sobe o volume de multimédia do telemóvel.")
    return 0


# ----------------------------------------------------------------- assistente de voz (portugues de Portugal)
# Chama-se "Painel" (muda-se nas Definicoes). A pagina ouve (reconhecimento de voz do Chrome; ou, sem internet, o Vosk do proprio telemovel),
# envia o texto para aqui, e o painel percebe o pedido, faz o que for preciso e devolve a resposta para ela dizer.
# Tudo aqui e feito no telemovel, sem contas nem custos: e um conjunto de comandos, nao uma conversa livre.
VOZ_NOME = "Painel"                                         # o nome por omissao


def nome_assistente(cfg=None):
    """O nome por que o assistente atende, como foi escrito (ex.: "Cometa")."""
    n = " ".join(str((cfg if cfg is not None else load_cfg()).get("voz_nome") or "").split())
    return n or VOZ_NOME


# palavras demasiado comuns para chamar o assistente: disparava a meio de qualquer conversa
NOMES_COMUNS = {"sim", "nao", "ola", "ei", "oi", "ok", "que", "isso", "isto", "aqui", "ali", "bom", "boa", "dia", "tudo",
                "nada", "casa", "agora", "entao", "pois", "sabes", "olha", "vamos", "tambem", "mais", "muito", "coisa",
                "obrigado", "obrigada", "esta", "este", "aquilo", "hoje", "amanha", "sempre"}
VOZ_DIR = os.path.join(BASE, "voz")
VOZ_JS = os.path.join(VOZ_DIR, "vosk.js")                   # o reconhecedor (WebAssembly) que corre na pagina
VOZ_MODELO = os.path.join(VOZ_DIR, "modelo-pt.tar.gz")      # o modelo de portugues (~32 MB)
VOSK_JS_URL = os.environ.get("PAINEL_VOSK_JS_URL", "https://registry.npmjs.org/vosk-browser/-/vosk-browser-0.0.8.tgz")
VOSK_JS_SHA256 = "fd16fc7e64c935d7a79cf07c8f67d84232b6485376a59144af8a234979a9a4b4"   # vosk-browser 0.0.8 (Apache-2.0)
VOSK_MODELO_URL = os.environ.get("PAINEL_VOSK_MODELO_URL",
                                 "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip")   # Apache-2.0

DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
NUM_PAL = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
           "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14,
           "quatorze": 14, "quinze": 15, "dezasseis": 16, "dezesseis": 16, "dezassete": 17, "dezessete": 17,
           "dezoito": 18, "dezanove": 19, "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50}
EXTENSO = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
           "treze", "catorze", "quinze", "dezasseis", "dezassete", "dezoito", "dezanove"]
DEZENAS = {2: "vinte", 3: "trinta", 4: "quarenta", 5: "cinquenta"}
DIAS_NORM = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
PIADAS = ["Porque é que o computador foi ao médico? Porque tinha um vírus.",
          "O que diz um bit a outro? Vemo-nos no autocarro.",
          "Sabes porque é que o livro de matemática anda triste? Porque tem muitos problemas."]


def sem_acentos(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def num_extenso(n, fem=False):
    if fem and n in (1, 2):
        return "uma" if n == 1 else "duas"
    if n < 20:
        return EXTENSO[n]
    d, u = divmod(n, 10)
    return DEZENAS.get(d, str(n)) + (" e " + num_extenso(u, fem) if u else "")


def hora_falada(h, m):
    """'7:30' -> 'sete e meia'; '12:00' -> 'meio-dia'; '0:15' -> 'meia-noite e um quarto'."""
    hh = "meia-noite" if h == 0 else ("meio-dia" if h == 12 else num_extenso(h, fem=True))
    if m == 0:
        return hh if h in (0, 12) else hh + (" hora" if h == 1 else " horas")
    if m == 30:
        return hh + " e meia"
    if m == 15:
        return hh + " e um quarto"
    return hh + " e " + num_extenso(m)


def para_falar(t):
    """O texto do ecra tal como se diz (horas por extenso, graus, percentagens...)."""
    def prep(m):                                       # "as 12:00" diz-se "ao meio-dia"; "das 01:00", "da uma"
        p, h = m.group(1), int(m.group(2))
        if h in (0, 1, 12):
            p = {"às": "à", "Às": "À", "das": "da", "Das": "Da"}[p] if h != 12 else {"às": "ao", "Às": "Ao", "das": "do", "Das": "Do"}[p]
        return f"{p} {h}:{m.group(3)}"
    t = re.sub(r"\b(às|Às|das|Das) (\d{1,2}):(\d{2})\b", prep, t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: hora_falada(int(m.group(1)), int(m.group(2))), t)
    t = re.sub(r"(-?\d+)°", lambda m: m.group(1) + (" grau" if m.group(1) in ("1", "-1") else " graus"), t)
    t = re.sub(r"(\d+) ?%", r"\1 por cento", t).replace("km/h", "quilómetros por hora")
    t = re.sub(r"(\d+) ?– ?(\d+)", r"\1 a \2", t)
    return t.replace("·", ",").replace("«", "").replace("»", "")


def normalizar_pedido(texto):
    """Minusculas, sem acentos nem pontuacao, numeros por extenso em algarismos, sem o 'Painel' do inicio."""
    t = sem_acentos(str(texto or "").lower())
    t = re.sub(r"(\d)\s*h\s*(\d{2})\b", r"\1:\2", t)                  # 7h30 -> 7:30
    t = re.sub(r"(\d)\s*h\b", r"\1 horas", t)                          # 7h -> 7 horas
    t = re.sub(r"[^\w:]+", " ", t).strip()
    tok, out, i = t.split(), [], 0
    while i < len(tok):
        w = tok[i]
        if w in NUM_PAL:
            v = NUM_PAL[w]
            if v >= 20 and i + 2 < len(tok) and tok[i + 1] == "e" and 1 <= NUM_PAL.get(tok[i + 2], 0) <= 9:
                v, i = v + NUM_PAL[tok[i + 2]], i + 2
            out.append(str(v))
        else:
            out.append(w)
        i += 1
    t = " ".join(out)
    t = re.sub(r"\b(daqui a|dentro de|durante|temporizador de|cronometro de|timer de|por) (\d+):(\d{2})\b",
               lambda m: f"{m.group(1)} {int(m.group(2)) * 60 + int(m.group(3))} minutos", t)   # 1h30 e uma duracao: 90 minutos
    t = re.sub(r"\b1 quarto de hora\b", "15 minutos", t)
    t = re.sub(r"\b3 quartos de hora\b", "45 minutos", t)
    n = re.escape(sem_acentos(nome_assistente().lower()))
    return re.sub(r"^(?:(?:o|a|ola|ei|oi|hey|ok|bom dia|boa tarde|boa noite)\s+)?(?:painel|" + n + r")\b\s*", "", t).strip()


def achar_hora(t):
    """(h, m) de uma hora dita: 'as 7 e meia', '7:30', 'meio dia', '1 quarto para as 8', '9 da noite'..."""
    hm = None
    m = re.search(r"\b(meio dia|meia noite)(?: e (meia|1 quarto|\d{1,2}))?\b", t)
    if m:
        extra = {"meia": 30, "1 quarto": 15}.get(m.group(2) or "", int(m.group(2)) if (m.group(2) or "").isdigit() else 0)
        hm = (12 if m.group(1) == "meio dia" else 0, extra)
    if not hm:
        m = re.search(r"\b(1 quarto|\d{1,2})(?: minutos)? para (?:as |a )?(\d{1,2})\b", t)
        if m:
            antes = 15 if m.group(1) == "1 quarto" else int(m.group(1))
            if 0 < antes < 60:
                hm = ((int(m.group(2)) - 1) % 24, 60 - antes)
    if not hm:                                         # "8 menos um quarto" = 7:45
        m = re.search(r"\b(\d{1,2}) menos (1 quarto|\d{1,2})(?: minutos)?\b", t)
        if m:
            antes = 15 if m.group(2) == "1 quarto" else int(m.group(2))
            if 0 < antes < 60:
                hm = ((int(m.group(1)) - 1) % 24, 60 - antes)
    if not hm:
        m = re.search(r"\b(\d{1,2}):(\d{2})\b", t) or re.search(r"\b(\d{1,2}) horas? e (\d{1,2})(?: minutos)?\b", t)
        if m:
            hm = (int(m.group(1)), int(m.group(2)))
    duracao = r"\b(?:daqui a|dentro de|em|durante|de|por|para)\s+"
    if not hm:
        m = re.search(r"\b(\d{1,2})(?: horas?)? e (meia|1 quarto|3 quartos|\d{1,2})\b", t)
        if m and not re.search(duracao + m.group(1) + r"\b", t):
            hm = (int(m.group(1)), {"meia": 30, "1 quarto": 15, "3 quartos": 45}.get(m.group(2)) or int(m.group(2)))
    if not hm:                                         # "as 7", "pelas 8" (mas nao "daqui a 10 minutos")
        m = re.search(r"(?<!daqui )\b(?:as|a|das|da|pelas|para as|ate as|ate a)\s+(\d{1,2})(?!\s*(?:minutos?|segundos?|mins?|horas? e|dias?))"
                      r"(?:\s+horas?)?\b", t)
        if not m and not re.search(duracao + r"\d", t):
            m = re.search(r"\b(\d{1,2})\s+horas\b(?!\s+e)", t)
        if m:
            hm = (int(m.group(1)), 0)
    if not hm:
        return None
    h, mi = hm
    if re.search(r"\b(?:da tarde|da noite)\b", t) and h < 12:
        h += 12
    elif re.search(r"\b(?:da manha|da madrugada)\b", t) and h == 12:
        h = 0
    if h == 12 and re.search(r"\bda noite\b", t) and "meio dia" not in t:   # "12 da noite", "12 e meia da noite"
        h = 0
    return (h, mi) if 0 <= h < 24 and 0 <= mi < 60 else None


def achar_duracao(t):
    """Segundos de 'daqui a 10 minutos', 'temporizador de 1 hora e meia', 'em 30 segundos'... ou None."""
    m = re.search(r"\b(?:daqui a|dentro de|em|de|por|para|durante)\s+(\d+|meia)\s*(segundos?|minutos?|mins?|horas?)"
                  r"(?:\s+e\s+(meia|\d+)(?:\s*(minutos?|segundos?))?)?\b", t)
    if not m:
        return None
    n = 0.5 if m.group(1) == "meia" else int(m.group(1))
    uni = m.group(2)
    seg = n * (3600 if uni.startswith("hora") else 60 if uni.startswith("min") else 1)
    if m.group(3):
        if m.group(3) == "meia":
            seg += 1800 if uni.startswith("hora") else 30
        else:
            extra_uni = m.group(4) or ("minutos" if uni.startswith("hora") else "segundos")
            seg += int(m.group(3)) * (60 if extra_uni.startswith("min") else 1)
    return int(seg) if 0 < seg <= 24 * 3600 else None


def achar_dia(t, hoje=None):
    """Data de 'hoje', 'amanha', 'depois de amanha', 'ontem', 'sexta', 'dia 25'... ou None."""
    hoje = hoje or dt.date.today()
    if re.search(r"\bdepois de amanha\b", t):
        return hoje + dt.timedelta(days=2)
    if re.search(r"\bamanha\b", t):
        return hoje + dt.timedelta(days=1)
    if re.search(r"\bontem\b", t):
        return hoje - dt.timedelta(days=1)
    if re.search(r"\bhoje\b", t):
        return hoje
    m = re.search(r"\b(segunda|terca|quarta|quinta|sexta|sabado|domingo)\b(?!s)", t)
    if m and not re.search(r"\b(?:as|todas as|todos os)\s+(?:segundas|tercas|quartas|quintas|sextas|sabados|domingos)\b", t):
        return hoje + dt.timedelta(days=(DIAS_NORM[m.group(1)] - hoje.weekday()) % 7)
    m = re.search(r"\bdia (\d{1,2})\b", t)
    if m:
        d = int(m.group(1))
        for k in range(2):
            ano, mes = hoje.year + (hoje.month - 1 + k) // 12, (hoje.month - 1 + k) % 12 + 1
            try:
                x = dt.date(ano, mes, d)
            except ValueError:
                continue
            if x >= hoje:
                return x
    return None


def achar_dias_repetidos(t):
    """Dias da semana de um despertador que se repete (0 = segunda), ou None se for so uma vez."""
    if re.search(r"\b(?:todos os dias|diariamente|sempre)\b", t):
        return list(range(7))
    if re.search(r"\b(?:dias uteis|durante a semana|de segunda a sexta|semana de trabalho)\b", t):
        return [0, 1, 2, 3, 4]
    if re.search(r"\bfins? de semana\b", t):
        return [5, 6]
    plurais = {"segundas": 0, "tercas": 1, "quartas": 2, "quintas": 3, "sextas": 4, "sabados": 5, "domingos": 6}
    achados = sorted({v for k, v in plurais.items() if re.search(r"\b" + k + r"\b", t)})
    return achados or None


def nome_dia(d, hoje=None, simples=False):
    """'hoje', 'amanhã', 'na sexta-feira', 'a 25 de dezembro' (simples: 'sexta-feira', '25 de dezembro')."""
    hoje = hoje or dt.date.today()
    x = (d - hoje).days
    if x in (0, 1, -1):
        return {0: "hoje", 1: "amanhã", -1: "ontem"}[x]
    if 1 < x < 7:
        nome = DIAS_SEMANA[d.weekday()] + ("" if d.weekday() >= 5 else "-feira")
        return nome if simples else ("no " if d.weekday() >= 5 else "na ") + nome
    return f"{'' if simples else 'a '}{d.day} de {MESES[d.month - 1]}"


def dur_texto(seg):
    h, r = divmod(int(seg), 3600)
    m, s = divmod(r, 60)
    partes = [f"{h} hora{'s' if h > 1 else ''}" if h else "", f"{m} minuto{'s' if m > 1 else ''}" if m else "",
              f"{s} segundo{'s' if s > 1 else ''}" if s and not h else ""]
    return lista_falada(partes)


def lista_falada(itens):
    itens = [i for i in itens if i]
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1] if itens else ""


def eventos_do_dia(d):
    """Eventos do calendario nesse dia (os de dia inteiro primeiro)."""
    ini = dt.datetime.combine(d, dt.time()).timestamp() * 1000
    fim = ini + 86400000
    todos, horas = [], []
    for e in cal_estado["eventos"]:
        if e["todo"]:
            if e["ini"] <= d.isoformat() < e["fim"]:
                todos.append(e)
        elif e["ini"] < fim and max(e["fim"], e["ini"] + 1) > ini:
            horas.append(e)
    return todos + sorted(horas, key=lambda e: e["ini"])


def resposta_agenda(t):
    if not cal_estado["configurado"]:
        return "Ainda não tenho o teu calendário. Liga-o no Termux com: python painel.py --calendario."
    agora_ms = time.time() * 1000
    if re.search(r"\b(?:proximo|proxima|seguinte|a seguir)\b", t):
        futuros = [e for e in cal_estado["eventos"] if not e["todo"] and e["ini"] > agora_ms]
        if not futuros:
            return "Não tens mais nada marcado nos próximos meses."
        e = min(futuros, key=lambda x: x["ini"])
        q = dt.datetime.fromtimestamp(e["ini"] / 1000)
        return f"O próximo é «{e['titulo']}», {nome_dia(q.date())} às {q:%H:%M}."
    d = achar_dia(t) or dt.date.today()
    evs = eventos_do_dia(d)
    quando_d = nome_dia(d)
    if not evs:
        return f"Não tens nada marcado para {nome_dia(d, simples=True)}."
    partes = []
    for e in evs[:5]:
        if e["todo"]:
            partes.append(f"«{e['titulo']}» (todo o dia)")
        else:
            q = dt.datetime.fromtimestamp(e["ini"] / 1000)
            partes.append(f"«{e['titulo']}» às {q:%H:%M}" if q.date() == d else f"«{e['titulo']}» (desde {nome_dia(q.date())})")
    resto = f" e mais {len(evs) - 5}" if len(evs) > 5 else ""
    inicio = quando_d[0].upper() + quando_d[1:]
    n = len(evs)
    return f"{inicio} tens {n} evento{'s' if n > 1 else ''}: {lista_falada(partes)}{resto}."


# palavras de tempo/dia que podem vir depois do nome do sitio ("tempo no Porto amanha a tarde")
_FIM_LOCAL = (r"\b(?:hoje|amanha|depois de amanha|esta semana|este fim de semana|fim de semana|semana|proximos dias|"
              r"de manha|a tarde|a noite|logo|agora|segunda|terca|quarta|quinta|sexta|sabado|domingo)\b.*$")
_outros_sitios = {}                                  # nome pedido -> (hora, local, previsao): 30 min


def local_pedido(t):
    """'vai chover em braga amanha' -> 'braga'. None se nao falar de outro sitio."""
    m = re.search(r"\b(?:em|no|na|nos|nas)\s+(.+)$", t)
    if not m:
        return None
    nome = re.sub(r"(?:\s+(?:no|na|nos|nas|em|de|para|e|o|a))+$", "", re.sub(_FIM_LOCAL, "", m.group(1)).strip())
    nome = re.sub(r"^(?:cidade de|zona de|regiao de)\s+", "", nome)
    if not nome or len(nome.split()) > 4 or re.fullmatch(r"(?:rua|casa|praia|serra|fim|proxima|minha zona|aqui)", nome):
        return None
    return nome


def tempo_de(nome):
    """Previsao de outro sitio (procura o sitio no Open-Meteo; guarda 30 min)."""
    c = _outros_sitios.get(nome)
    if c and time.time() - c[0] < 1800:
        return c[1], c[2]
    local = procurar_local(nome)
    dados = ler_tempo(local)
    _outros_sitios[nome] = (time.time(), local, dados)
    return local, dados


def resposta_tempo(t):
    nome = local_pedido(t)
    if nome:
        try:
            local, td = tempo_de(nome)
        except ValueError:
            return f"Não encontrei nenhum sítio chamado {nome}."
        except Exception as e:  # noqa: BLE001
            log(f"Assistente: não consegui a previsão de {nome}: {msg_erro(e, '')[:100]}")
            return f"Não consegui ler a previsão para {nome}. Tenta daqui a pouco."
        return f"Em {local['nome'].split(',')[0]}: " + texto_tempo(td, t)
    td = tempo_estado["dados"]
    if not load_cfg().get("tempo"):
        return "Ainda não sei onde estás. Escreve a tua localidade nas Definições, em Tempo."
    if not td:
        return "Ainda não consegui ler a previsão do tempo. Tenta daqui a pouco."
    return texto_tempo(td, t)


def texto_tempo(td, t):
    dias = {x["d"]: x for x in td.get("dias") or []}
    hoje = dt.date.today()
    if re.search(r"\b(?:semana|proximos dias|fim de semana)\b", t):
        alvo = [x for x in td.get("dias") or []]
        if "fim de semana" in t:
            alvo = [x for x in alvo if dt.date.fromisoformat(x["d"]).weekday() >= 5]
        if not alvo:
            return "Não tenho a previsão desses dias."
        chuva = [nome_dia(dt.date.fromisoformat(x["d"]), simples=True) for x in alvo if (x.get("chuva") or 0) >= 50]
        tmin, tmax = min(x["min"] for x in alvo), max(x["max"] for x in alvo)
        txt = f"Temperaturas entre {tmin}° e {tmax}°. "
        return txt + (f"Deve chover {lista_falada(chuva)}." if chuva else "Não se espera chuva.")
    d = achar_dia(t) or hoje
    x = dias.get(d.isoformat())
    if not x:
        return "Só tenho a previsão para os próximos 7 dias."
    desc = (DESC_TEMPO.get(x["cod"]) or "").lower()
    chuva = x.get("chuva")
    if re.search(r"\b(?:chover|chuva|chove|guarda chuva)\b", t):
        if chuva is None:
            return f"{nome_dia(d).capitalize()}: {desc}."
        conselho = " Leva guarda-chuva." if chuva >= 50 else (" Não deve chover." if chuva < 30 else "")
        return f"{nome_dia(d).capitalize()}, a probabilidade de chuva é de {chuva}%.{conselho}"
    if d == hoje:
        txt = f"Agora estão {td['temp']}° e {(td.get('desc') or '').lower()}. Hoje a máxima é de {x['max']}° e a mínima de {x['min']}°"
    else:
        txt = f"{nome_dia(d).capitalize()}: {desc}, máxima de {x['max']}° e mínima de {x['min']}°"
    if chuva is not None and chuva >= 20:
        txt += f", com {chuva}% de probabilidade de chuva"
    return txt + "."


def resposta_futebol(t):
    js = futebol["jogos"]
    if not js:
        return "Hoje não há jogos das tuas equipas."
    vivo = next((j for j in js if j["estado"] == "in"), None)
    j = vivo or next((j for j in js if j["estado"] == "pre"), None) or js[-1]
    nos = j["casa"] if j["casa"]["id"] == j["seguida"] else j["fora"]
    eles = j["fora"] if nos is j["casa"] else j["casa"]
    g1, g2 = nos["golos"], eles["golos"]
    if j["estado"] == "pre":
        hora = dt.datetime.fromtimestamp(j["inicio"]).strftime("%H:%M") if j["inicio"] and j["hora_certa"] else None
        return f"O {nos['nome']} joga hoje{' às ' + hora if hora else ''} contra o {eles['nome']}, para a {j['liga_nome']}."
    if j["estado"] == "in":
        fase = FASES.get(j["fase"])
        quando_j = "Ao intervalo" if fase == "Intervalo" else (f"Ao minuto {j['relogio'].rstrip(chr(39))}" if j["relogio"] else "Agora")
        if g1 == g2:
            return f"{quando_j}, o {nos['nome']} está empatado {g1}–{g2} com o {eles['nome']}."
        return f"{quando_j}, o {nos['nome']} está a {'ganhar' if g1 > g2 else 'perder'} {g1}–{g2} com o {eles['nome']}."
    if g1 == g2:
        return f"O {nos['nome']} empatou {g1}–{g2} com o {eles['nome']}."
    return f"O {nos['nome']} {'ganhou' if g1 > g2 else 'perdeu'} {g1}–{g2} com o {eles['nome']}."


def resposta_github():
    if not utilizador_gh(load_cfg().get("github")):
        return "Ainda não tenho o teu utilizador do GitHub. Escreve-o nas Definições."
    ds = {x["d"]: x for x in github["dias"]}
    if not ds:
        return "Ainda não consegui ler o GitHub."
    ativo = lambda x: bool(x) and ((x["n"] or 0) > 0 if x.get("n") is not None else x["l"] > 0)  # noqa: E731
    d, seq = dt.date.today(), 0
    if not ativo(ds.get(d.isoformat())):
        d -= dt.timedelta(days=1)
    while seq < 400 and ativo(ds.get(d.isoformat())):
        seq, d = seq + 1, d - dt.timedelta(days=1)
    total = github["total"]
    txt = f"Tens {total} contribuições no último ano" if total is not None else "Não sei o total do último ano"
    return txt + (f" e {seq} dia{'s' if seq != 1 else ''} seguido{'s' if seq != 1 else ''}." if seq else ", mas hoje ainda não contribuíste.")


def resposta_alarmes(t, original):
    """Criar, listar, apagar ou desligar despertadores, temporizadores e lembretes."""
    cfg = load_cfg()
    lista = alarmes_cfg(cfg)
    agora = dt.datetime.now()
    lembrete = re.search(r"\blembra(?:r)? me\b", t)
    coisa = r"\s+(?:\w+\s+){0,3}(?:despertador(?:es)?|alarmes?|temporizador(?:es)?|cronometro|timer|lembretes?)\b"
    apagar = not lembrete and re.search(r"\b(?:apaga|apagar|cancela|cancelar|remove|remover|tira|elimina|apagues)" + coisa, t)
    desligar = not lembrete and not apagar and re.search(r"\b(?:desliga|desligar|desativa|desativar)" + coisa, t)
    ligar = not lembrete and not (apagar or desligar) and re.search(r"\b(?:liga|ligar|ativa|ativar)" + coisa, t)
    hm = achar_hora(t)
    temporizador = re.search(r"\b(?:temporizador(?:es)?|cronometro|timer)\b", t)
    todos = re.search(r"\btod[oa]s\b", t)
    if apagar or desligar or (ligar and (hm or todos)):
        if temporizador:
            alvo = [a for a in lista if a.get("em") and (a.get("nome") or "").startswith("Temporizador")]
        elif re.search(r"\blembretes?\b", t):
            alvo = [a for a in lista if a.get("nome") and not a["nome"].startswith("Temporizador")]
        else:
            alvo = list(lista)
        if hm:
            alvo = [a for a in alvo if (a["h"], a["m"]) == hm]
        elif not todos and not temporizador:
            if desligar:
                alvo = [a for a in alvo if a["ativo"]]
            if len(alvo) > 1:                          # nao adivinha qual: pergunta
                return "Qual? Tens às " + lista_falada(sorted({f"{a['h']:02d}:{a['m']:02d}" for a in alvo})[:6]) + ".", \
                    {"acao": "abrir", "vista": "alarme"}
        if not alvo:
            if not lista:
                return "Não tens despertadores.", None
            return ("Não encontrei esse despertador." if hm or temporizador else "Não tens despertadores ligados."), None
        ids = {a["id"] for a in alvo}
        if apagar and not re.search(r"\btod[oa]s\b", t):
            gravar_cfg("alarmes", [a for a in lista if a["id"] not in ids])
            horas_a = lista_falada(sorted({f"{a['h']:02d}:{a['m']:02d}" for a in alvo}))
            palavra = "temporizador" if temporizador else ("lembrete" if all(a.get("nome") for a in alvo) else "despertador")
            if temporizador:
                txt = "Apaguei o temporizador." if len(alvo) == 1 else f"Apaguei os {len(alvo)} temporizadores."
            else:
                txt = f"Apaguei o {palavra} das {horas_a}." if len(alvo) == 1 else f"Apaguei os {len(alvo)} {palavra}s das {horas_a}."
        else:                                          # "apaga todos" so desliga: e facil voltar atras
            for a in lista:
                if a["id"] in ids:
                    a["ativo"] = bool(ligar)
            gravar_cfg("alarmes", lista)
            if ligar:
                txt = "Liguei todos os despertadores." if len(alvo) > 1 else f"Liguei o despertador das {alvo[0]['h']:02d}:{alvo[0]['m']:02d}."
            else:
                txt = "Desliguei todos os despertadores." if len(alvo) > 1 else f"Desliguei o despertador das {alvo[0]['h']:02d}:{alvo[0]['m']:02d}."
        alarme_acordar.set()
        return txt, {"acao": "alarmes"}
    if re.search(r"\b(?:quais|que|tenho|lista|mostra|quantos|proximo)\b", t) and not (hm or achar_duracao(t)):
        ativos = [a for a in lista if a["ativo"]]
        if not ativos:
            return "Não tens despertadores ligados.", None
        prox = min(((proximo_toque(a, agora), a) for a in ativos if proximo_toque(a, agora)), key=lambda x: x[0], default=None)
        partes = [f"{a['h']:02d}:{a['m']:02d}" + (f" ({a['nome']})" if a.get("nome") else "") for a in ativos[:5]]
        if len(ativos) > 5:
            partes.append(f"mais {len(ativos) - 5}")
        txt = f"Tens {len(ativos)} despertador{'es' if len(ativos) > 1 else ''} ligado{'s' if len(ativos) > 1 else ''}: {lista_falada(partes)}."
        if prox:
            txt += f" O próximo toca {nome_dia(prox[0].date())} às {prox[0]:%H:%M}."
        return txt, {"acao": "abrir", "vista": "alarme"}
    # criar: temporizador / lembrete daqui a X, ou despertador a uma hora
    nome = None
    m = re.search(r"\blembra(?:r)?(?:-|\s)?me\s+(.+)", str(original).lower())
    if m:
        resto = m.group(1)
        for padrao in (r"\b(?:depois de )?amanh[ãa]\b", r"\bhoje\b", r"\b(?:ao )?meio[- ]dia\b", r"\b(?:à )?meia[- ]noite\b",
                       r"\b(?:daqui a|dentro de|em)\s+\d+\s*h(?:\s*\d{2})?\b",
                       r"\b(?:daqui a|dentro de|em)\s+[\w\s]{1,30}?\b(?:minutos?|horas?|segundos?)\b(?:\s+e\s+meia)?",
                       r"(?:\b(?:às|as|à|a|pelas|para as)\s+)?\b\d{1,2}(?:[:h]\d{2}|\s*h(?:oras)?)?(?:\s+e\s+(?:meia|um quarto|\d{1,2}))?"
                       r"(?:\s+da\s+(?:manhã|manha|tarde|noite))?\b",
                       r"\b(?:às|as|pelas)\s+(?:uma|duas|três|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze)\b(?:\s+e\s+(?:meia|um quarto))?"
                       r"(?:\s+da\s+(?:manhã|manha|tarde|noite))?",
                       r"\b(?:na|no)\s+(?:segunda|terça|terca|quarta|quinta|sexta|sábado|sabado|domingo)(?:-feira)?\b"):
            resto = re.sub(padrao, " ", resto)
        resto = re.sub(r"\s+", " ", resto).strip(" .,!?")
        resto = re.sub(r"^(?:de|da|do|que|para|a)\s+", "", resto).strip(" .,!?")
        nome = (resto[:1].upper() + resto[1:])[:60] if resto else None
    dur = achar_duracao(t)
    if dur and (temporizador or nome or re.search(r"\b(?:daqui a|dentro de|avisa|chama|acorda|desperta|lembra)\b", t)):
        quando_t = time.time() + dur
        q = dt.datetime.fromtimestamp(quando_t)
        txt_dur = dur_texto(dur)
        rotulo = nome or f"Temporizador de {txt_dur}"
        erro = guardar_alarme({"h": q.hour, "m": q.minute, "em": quando_t, "nome": rotulo, "dias": []})
        if erro:
            return erro, None
        if nome:
            return f"Está bem, lembro-te de {nome[0].lower() + nome[1:]} daqui a {txt_dur}.", {"acao": "alarmes"}
        return f"Temporizador de {txt_dur} a contar. Toca às {q:%H:%M}.", {"acao": "alarmes"}
    if not hm:
        if re.search(r"\b(?:acorda|desperta|despertador|alarme|lembra)\b", t):
            return "A que horas? Diz, por exemplo, «acorda-me às sete e meia».", None
        return None, None
    h, mi = hm
    rep = achar_dias_repetidos(t)
    d = None if rep else achar_dia(t)
    igual = next((a for a in lista if (a["h"], a["m"]) == (h, mi) and a["dias"] == (rep or []) and not a.get("em")
                  and not nome and not d), None)
    if igual:
        if not igual["ativo"]:
            igual["ativo"] = True
            gravar_cfg("alarmes", lista)
            alarme_acordar.set()
        return f"Já tinhas um despertador para as {h:02d}:{mi:02d}. Está ligado.", {"acao": "alarmes"}
    dados = {"h": h, "m": mi, "dias": rep or [], "nome": nome}
    if d:                                              # "amanha as 7", "na sexta as 8": toca so nesse dia
        q = dt.datetime.combine(d, dt.time(h, mi))
        if q <= agora:
            return "Essa hora já passou.", None
        dados["em"] = q.timestamp()
    erro = guardar_alarme(dados)
    if erro:
        return erro, None
    hora_txt = f"{h:02d}:{mi:02d}"
    if nome:
        quando_n = (nome_dia(d) + " " if d else "") + f"às {hora_txt}"
        return f"Está bem, lembro-te de {nome[0].lower() + nome[1:]} {quando_n}.", {"acao": "alarmes"}
    if rep:
        return f"Despertador para as {hora_txt}, {diastexto_py(rep)}.", {"acao": "alarmes"}
    prox = proximo_toque({"h": h, "m": mi, "dias": [], "em": dados.get("em")}, agora)
    return f"Despertador para {nome_dia(prox.date(), simples=True) if prox else 'amanhã'} às {hora_txt}.", {"acao": "alarmes"}


def diastexto_py(dias):
    if len(dias) == 7:
        return "todos os dias"
    if dias == [0, 1, 2, 3, 4]:
        return "nos dias úteis"
    if dias == [5, 6]:
        return "ao fim de semana"
    return "às " + lista_falada([DIAS_SEMANA[i] + "s" if i < 5 else ("sábados" if i == 5 else "domingos") for i in dias])


def responder(texto):
    """O pedido (texto reconhecido) -> {'texto', 'fala', 'acao'}. acao diz a pagina o que mostrar, se for o caso."""
    original = str(texto or "").strip()
    t = normalizar_pedido(original)
    txt, acao = responder_texto(t, original)
    return {"texto": txt, "fala": para_falar(txt), "acao": acao, "ouvi": original}


def responder_texto(t, original):  # noqa: PLR0911, PLR0912
    cfg, agora = load_cfg(), dt.datetime.now()
    if not t:
        return "Diz-me o que precisas.", None
    # 1) despertador a tocar
    if alarme["a_tocar"]:
        if re.search(r"\b(?:adia|adiar|soneca|mais \d+ minutos|mais um bocadinho|mais um pouco)\b", t):
            parar_alarme(adiar=True)
            return f"Adiado {int(num(cfg, 'soneca_min'))} minutos.", None
        if re.search(r"\b(?:para|pare|parar|chega|cala|desliga|acordei|ja estou acordado|ja acordei|ok|obrigado)\b", t):
            parar_alarme()
            return "Despertador parado. Bom dia!" if agora.hour < 12 else "Despertador parado.", None
    # 2) despertadores, temporizadores e lembretes
    if re.search(r"\b(?:despertador(?:es)?|alarmes?|acorda|acordar|desperta|temporizador(?:es)?|cronometro|timer|lembretes?|"
                 r"avisa me|lembra me|lembrar me|chama me|lembra)\b", t) or \
            (achar_duracao(t) and re.search(r"\b(?:avisa|chama|toca)\b", t)):
        txt, acao = resposta_alarmes(t, original)
        if txt:
            return txt, acao
    # 3) computador
    if re.search(r"\b(?:computador|pc)\b", t):
        if re.search(r"\b(?:liga|ligar|ligues|acende|arranca|acorda)\b", t) and not re.search(r"\b(?:esta|estara)\b", t):
            if estado["ligado"] is True:
                return "O computador já está ligado.", {"acao": "abrir", "vista": "pc"}
            try:
                ligar_pc(cfg)
            except Exception as e:  # noqa: BLE001
                return f"Não consegui ligar o computador: {e}.", None
            return "Está bem, a ligar o computador.", {"acao": "abrir", "vista": "pc"}
        if re.search(r"\b(?:desliga|desligar|encerra|apaga)\b", t):
            return "Daqui só consigo ligar o computador, não o consigo desligar.", None
        if estado["ligado"] is None:
            return "Ainda não sei se o computador está ligado.", {"acao": "abrir", "vista": "pc"}
        return ("O computador está ligado." if estado["ligado"] else "O computador está desligado."), {"acao": "abrir", "vista": "pc"}
    # 4) horas e data
    if re.search(r"\bque horas (?:sao|e que sao)\b|^horas$|\bdiz me as horas\b|^que horas$|\bhoras sao\b", t):
        verbo = "É" if agora.hour in (0, 1, 12) else "São"
        return f"{verbo} {agora:%H:%M}.", None
    if re.search(r"\b(?:que dia e hoje|que dia e|em que dia estamos|data de hoje|que data|dia do mes)\b", t):
        return f"Hoje é {DIAS_SEMANA[agora.weekday()]}{'' if agora.weekday() >= 5 else '-feira'}, {agora.day} de {MESES[agora.month - 1]}.", None
    # 5) navegar no painel
    if re.search(r"^(?:fecha|volta|sai|cancela|esquece|nada)\b|\bvolta ao inicio\b", t):
        return "Está bem.", {"acao": "fechar"}
    abrir = re.search(r"\b(?:mostra|mostrar|abre|abrir|ver|vai para|mostra me)\b", t)
    if abrir:
        for padrao, vista, nome_v in ((r"\bgithub\b", "github", "o GitHub"),
                                      (r"\b(?:definicoes|configuracoes|opcoes)\b", "def", "as definições"),
                                      (r"\b(?:despertadores|alarmes)\b", "alarme", "os despertadores"),
                                      (r"\b(?:previsao|tempo|meteorologia)\b", "tempo", "a previsão"),
                                      (r"\b(?:computador|pc)\b", "pc", "o computador")):
            if re.search(padrao, t):
                txt_v = resposta_tempo(t) if vista == "tempo" else f"Aqui tens {nome_v}."
                return txt_v, {"acao": "abrir", "vista": vista}
        d = achar_dia(t)
        if d and re.search(r"\b(?:agenda|calendario|eventos|dia)\b", t):
            return resposta_agenda(t), {"acao": "dia", "k": d.isoformat()}
    # 6) tempo
    if re.search(r"\b(?:tempo|chover|chuva|chove|frio|calor|temperatura|graus|meteorologia|previsao|nublado|"
                 r"guarda chuva|sol)\b", t) and not re.search(r"\b(?:quanto tempo|tempo falta)\b", t):
        return resposta_tempo(t), None
    # 7) futebol
    times = {w for e in cfg.get("futebol") or [] for w in re.findall(r"\w{4,}", sem_acentos(str(e.get("nome") or "").lower()))}
    if re.search(r"\b(?:jogo|jogos|futebol|resultado|golos?|marcou|joga|jogam|selecao)\b", t) or \
            any(re.search(r"\b" + re.escape(n) + r"\b", t) for n in times):
        return resposta_futebol(t), None
    # 8) GitHub
    if re.search(r"\b(?:github|contribuicoes|contribuicao|commits?)\b", t):
        return resposta_github(), {"acao": "abrir", "vista": "github"}
    # 9) agenda
    if re.search(r"\b(?:agenda|eventos?|compromissos?|marcado|marcada|reuni(?:ao|oes)|calendario|aniversarios?|"
                 r"tenho (?:hoje|amanha|alguma|algo|que fazer)|o que (?:e que )?tenho|planos)\b", t):
        d = achar_dia(t)
        return resposta_agenda(t), ({"acao": "dia", "k": d.isoformat()} if d else None)
    # 10) atualizar
    if re.search(r"\b(?:atualiza|atualizar|refresca)\b", t):
        github_acordar.set()
        cal_acordar.set()
        tempo_acordar.set()
        return "A atualizar o calendário, o tempo e o GitHub.", None
    # 11) conversa
    if re.search(r"\b(?:o que (?:e que )?sabes fazer|ajuda|que comandos|o que (?:e que )?posso (?:te )?(?:pedir|dizer)|"
                 r"como funcionas)\b", t):
        return ("Posso dizer as horas, o tempo e a tua agenda, criar despertadores, temporizadores e lembretes, "
                "ligar o computador, dar o resultado do jogo e as contribuições do GitHub. Por exemplo: "
                "«acorda-me amanhã às sete e meia» ou «vai chover amanhã?»."), None
    if re.search(r"\b(?:obrigad[oa]|valeu|agradecido)\b", t):
        return "De nada!", None
    if re.search(r"\b(?:como te chamas|quem es|o teu nome|como e que te chamas)\b", t):
        return f"Chamo-me {nome_assistente()}. Sou o assistente deste ecrã.", None
    if re.search(r"\b(?:como estas|tudo bem|esta tudo bem)\b", t):
        return "Tudo bem, obrigado! Em que posso ajudar?", None
    if re.search(r"\b(?:piada|anedota)\b", t):
        return PIADAS[int(time.time()) % len(PIADAS)], None
    if re.search(r"^(?:ola|oi|bom dia|boa tarde|boa noite|ei|hey)\b", t) or t in ("ola", "oi"):
        cumprimento = "Bom dia" if 5 <= agora.hour < 13 else ("Boa tarde" if 13 <= agora.hour < 20 else "Boa noite")
        return f"{cumprimento}! Em que posso ajudar?", None
    return "Desculpa, não percebi. Experimenta, por exemplo, «que tempo vai fazer amanhã?» ou «acorda-me às sete e meia».", None


# --- perceber o pedido: o Gemini (conta Google, gratis com uma chave). O telemovel so ouve a palavra "Painel"; o pedido
# que vem a seguir e gravado e enviado para la, em portugues.
GEMINI_URL = os.environ.get("PAINEL_GEMINI_URL", "https://generativelanguage.googleapis.com")
GEMINI_PROMPT = ("Transcreve, palavra por palavra, o que a pessoa diz nesta gravação, em português de Portugal. "
                 "A gravação pode começar pela palavra «{nome}», que é o nome do assistente. Responde apenas com a "
                 "transcrição, sem aspas nem comentários, e sem responder ao pedido. Se não houver fala, responde só: -")
_apis = {}


API_PARADA = 40          # s: uma ligacao parada ha mais tempo pode ter sido cortada pelo caminho; abre-se outra


def _api_de(base):
    u = urllib.parse.urlsplit(base)
    return u, _apis.setdefault(u.netloc, {"c": None, "t": 0, "lock": threading.Lock()})


def _ligacao(base, tempo):
    """A ligacao (aberta) a este servidor; abre uma nova se nao houver ou se esteve parada demasiado tempo."""
    import http.client
    u, lig = _api_de(base)
    if lig["c"] is not None and time.time() - lig["t"] > API_PARADA:
        try:
            lig["c"].close()
        except Exception:  # noqa: BLE001
            pass
        lig["c"] = None
    if lig["c"] is None:
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        lig["c"] = cls(u.netloc, timeout=tempo)
    lig["c"].timeout = tempo
    return u, lig


def fechar_api(base):
    """Fecha a ligacao aberta a este servidor (se houver)."""
    lig = _api_de(base)[1]
    with lig["lock"]:
        if lig["c"] is not None:
            try:
                lig["c"].close()
            except Exception:  # noqa: BLE001
                pass
            lig["c"] = None


def aquecer_api(base):
    """Abre ja a ligacao (DNS + TLS, ~0,3-1 s num telemovel lento) enquanto a pessoa ainda esta a falar."""
    import http.client
    u, lig = _api_de(base)
    if not lig["lock"].acquire(blocking=False):
        return                                         # ja esta a ser usada
    try:
        if lig["c"] is not None and time.time() - lig["t"] <= API_PARADA:
            return
        u, lig = _ligacao(base, 20)
        if lig["c"].sock is None:
            lig["c"].connect()
        lig["t"] = time.time()
    except (OSError, http.client.HTTPException):
        lig["c"] = None
    finally:
        lig["lock"].release()


def api_pedido(base, metodo, caminho, corpo=None, cab=None, tempo=20):
    """Pedido HTTPS numa ligacao que fica aberta entre pedidos (poupa ~0,3 s de cada vez). Devolve (estado, json)."""
    import http.client
    u, lig = _api_de(base)
    cab = {"User-Agent": "painel-maze-comet", **(cab or {})}
    with lig["lock"]:
        for tentativa in range(2):
            try:
                u, lig = _ligacao(base, tempo)
                lig["c"].request(metodo, u.path.rstrip("/") + caminho, body=corpo, headers=cab)
                r = lig["c"].getresponse()
                dados = r.read()
                lig["t"] = time.time()
                try:
                    return r.status, json.loads(dados.decode("utf-8") or "{}")
                except ValueError:
                    return r.status, {}
            except (OSError, http.client.HTTPException) as e:
                try:
                    lig["c"].close()
                except Exception:  # noqa: BLE001
                    pass
                lig["c"] = None
                if tentativa or isinstance(e, TimeoutError):   # tempo esgotado: repetir so dobrava a espera de quem fala a seguir
                    raise
    return 0, {}


def gemini_modelos(chave):
    """Os modelos Gemini desta chave, do mais indicado para transcrever (rapido e barato) para o menos."""
    estado_h, d = api_pedido(GEMINI_URL, "GET", "/v1beta/models?pageSize=200", cab={"x-goog-api-key": chave}, tempo=15)
    if estado_h != 200:
        return estado_h, []
    nomes = [m.get("name", "").split("/")[-1] for m in d.get("models") or []
             if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    nomes = [n for n in nomes if n.startswith("gemini") and not re.search(r"tts|image|live|embed|thinking|computer|robot", n)]

    def ordem(n):
        versao = [int(x) for x in re.findall(r"\d+", n.split("-", 2)[1] if "-" in n else "0")] or [0]
        tipo = 0 if "flash-lite" in n else (1 if "flash" in n else 2)
        return (tipo, "preview" in n or "exp" in n, [-v for v in versao], len(n))
    return 200, sorted(nomes, key=ordem)


def transcrever_gemini(wav, cfg, repetir=True):
    chave, modelo = cfg.get("voz_gemini_chave"), cfg.get("voz_gemini_modelo") or "gemini-flash-lite-latest"
    corpo = json.dumps({"contents": [{"parts": [{"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}},
                                                {"text": GEMINI_PROMPT.replace("{nome}", nome_assistente(cfg))}]}],
                        "generationConfig": {"temperature": 0, "maxOutputTokens": 200}}).encode()
    try:
        estado_h, d = api_pedido(GEMINI_URL, "POST", f"/v1beta/models/{modelo}:generateContent", corpo,
                                 {"x-goog-api-key": chave, "Content-Type": "application/json"})
    except OSError as e:
        raise RuntimeError("sem ligação à internet") from e
    erro = str((d.get("error") or {}).get("message") or "")
    if estado_h == 404 and repetir:                    # o modelo deixou de existir: escolhe outro e tenta de novo
        _, nomes = gemini_modelos(chave)
        if nomes and nomes[0] != modelo:
            gravar_cfg("voz_gemini_modelo", nomes[0])
            return transcrever_gemini(wav, load_cfg(), repetir=False)
    if estado_h in (400, 401, 403) and re.search(r"api.?key|permission|denied", erro, re.I):
        raise RuntimeError("a Google recusou a chave (no Termux: python painel.py --voz gemini)")
    if estado_h == 429 and repetir:                    # cada modelo tem o seu limite gratuito: tenta o seguinte
        _, nomes = gemini_modelos(chave)
        outros = [n for n in nomes if n != modelo][:1]
        if outros:
            log(f"Assistente: o {modelo} chegou ao limite; tento o {outros[0]}")
            return transcrever_gemini(wav, dict(cfg, voz_gemini_modelo=outros[0]), repetir=False)
    if estado_h == 429:
        raise RuntimeError("chegaste ao limite gratuito do Gemini; tenta daqui a um bocado")
    if estado_h != 200:
        raise RuntimeError(f"o Gemini respondeu {estado_h}: {erro[:120]}")
    partes = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    texto = " ".join(str(p.get("text") or "") for p in partes).strip().strip('"«»“” ')
    return "" if texto in ("-", "—", "") or re.fullmatch(r"\(?(sil[eê]ncio|sem fala|nada)\)?\.?", texto, re.I) else texto


def wav_teste(segundos=0.8):
    """Um WAV curto, quase silencioso (para medir quanto cada modelo demora a responder)."""
    n = int(16000 * segundos)
    dados = bytes(b for _ in range(n) for b in (int.from_bytes(os.urandom(1), "little") % 7).to_bytes(2, "little", signed=True))
    return (b"RIFF" + (36 + 2 * n).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
            + (1).to_bytes(2, "little") + (16000).to_bytes(4, "little") + (32000).to_bytes(4, "little") + (2).to_bytes(2, "little")
            + (16).to_bytes(2, "little") + b"data" + (2 * n).to_bytes(4, "little") + dados)


def medir_modelos_gemini(chave=None, mostrar=print):
    """Experimenta os modelos mais indicados com um som curto e fica com o que responde mais depressa."""
    cfg = load_cfg()
    chave = chave or cfg.get("voz_gemini_chave")
    if not chave:
        return None
    estado_h, nomes = gemini_modelos(chave)
    if estado_h != 200 or not nomes:
        return None
    wav, tempos = wav_teste(), {}
    for nome in nomes[:4]:
        for _ in range(2):
            t0 = time.time()
            try:
                transcrever_gemini(wav, dict(cfg, voz_gemini_chave=chave, voz_gemini_modelo=nome), repetir=False)
            except Exception:  # noqa: BLE001 (este modelo nao serve: fica de fora)
                tempos.pop(nome, None)
                break
            tempos[nome] = min(tempos.get(nome, 99), time.time() - t0)
    if not tempos:
        return None
    melhor = min(tempos, key=tempos.get)
    gravar_cfg("voz_gemini_modelo", melhor)
    gravar_cfg("voz_gemini_medido", int(time.time()))
    mostrar("Gemini: " + ", ".join(f"{n} {t:.2f} s" for n, t in sorted(tempos.items(), key=lambda x: x[1]))
            + f" -> uso o {melhor}")
    return melhor


def loop_medir_gemini():
    """Uma vez por mes (e no primeiro arranque com chave), volta a ver qual e o modelo mais rapido."""
    while True:
        cfg = load_cfg()
        if cfg.get("voz_gemini_chave") and time.time() - float(cfg.get("voz_gemini_medido") or 0) > 30 * 86400:
            time.sleep(20)                             # deixa o painel arrancar primeiro
            try:
                medir_modelos_gemini(mostrar=lambda t: log("Assistente: " + t))
            except Exception as e:  # noqa: BLE001
                log(f"Assistente: não consegui medir os modelos do Gemini: {e}")
            gravar_cfg("voz_gemini_medido", int(time.time()))   # mesmo que falhe, so tenta outra vez daqui a um mes
        time.sleep(6 * 3600)


def transcrever(wav):
    """Audio (WAV) -> texto em portugues, pelo Gemini."""
    cfg = load_cfg()
    if not cfg.get("voz_gemini_chave"):
        raise RuntimeError("falta a chave do Gemini (no Termux: python painel.py --voz gemini)")
    return transcrever_gemini(wav, cfg)


def e_chamada(palavra, nome="painel"):
    """A palavra parece o nome? (a transcricao as vezes escreve Panel, Painéis, Pinel... em vez de Painel)"""
    p = sem_acentos(palavra.lower()).strip(".,!?;:«»\"' ")
    nome = sem_acentos(nome.lower())
    if p == nome or (nome == "painel" and p in ("paineis", "panel", "pinel", "painei", "painell", "paine", "pine")):
        return True
    import difflib
    return len(nome) >= 4 and difflib.SequenceMatcher(None, p, nome).ratio() >= 0.8


def tirar_chamada(texto, nome=None):
    """'Painel, que horas sao?' -> (True, 'que horas sao?'). Procura o nome nas 3 primeiras palavras."""
    palavras = str(texto or "").split()
    partes = (nome or nome_assistente()).split()
    for i in range(min(3, len(palavras))):
        bloco = palavras[i:i + len(partes)]
        if len(bloco) == len(partes) and all(e_chamada(p, n) for p, n in zip(bloco, partes)):
            return True, " ".join(palavras[i + len(partes):]).strip(" ,.!?")
    return False, str(texto or "").strip()


def voz_instalada():
    return os.path.isfile(VOZ_JS) and os.path.isfile(VOZ_MODELO)


_vocab = {"m": None, "t": None}


def vocabulario():
    """O que o reconhecedor do telemovel conhece. Nos modelos pequenos do Vosk as palavras estao dentro do Gr.fst
    (cada uma guardada como comprimento + letras); noutros ha um graph/words.txt. Devolve ("lista", set) ou
    ("fst", bytes), ou None se nao der para ver."""
    if not voz_instalada():
        return None
    m = os.stat(VOZ_MODELO).st_mtime
    if _vocab["m"] == m:
        return _vocab["t"]
    res = None
    try:
        import tarfile
        with tarfile.open(VOZ_MODELO, "r:gz") as t:
            for x in t:
                if not x.isfile():
                    continue
                if x.name.endswith("/words.txt"):
                    f = t.extractfile(x)
                    res = ("lista", {ln.split()[0] for ln in f.read().decode("utf-8", "replace").splitlines() if ln.strip()})
                    break
                if x.name.endswith(("/Gr.fst", "/HCLG.fst")) and res is None:
                    res = ("fst", t.extractfile(x).read(24_000_000))   # a tabela das palavras vem no inicio
    except Exception as e:  # noqa: BLE001 (tarfile.ReadError, zlib.error...: so serve para avisar, nunca para parar)
        log(f"Assistente: não consegui ler as palavras do modelo: {e}")
    _vocab.update(m=m, t=res)
    return res


def palavra_conhecida(p):
    """True/False: o reconhecedor conhece esta palavra? None: nao deu para saber."""
    v = vocabulario()
    if not v:
        return None
    if v[0] == "lista":
        return p in v[1]
    b = p.encode("utf-8")
    return (len(b).to_bytes(4, "little") + b) in v[1]


def validar_nome(texto):
    """Devolve (nome, erro). O nome tem de ser 1 ou 2 palavras que o reconhecedor conheca, e pouco comuns."""
    n = " ".join(str(texto or "").split())
    if not n:
        return VOZ_NOME, None
    if not re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+)?", n) or len(n.replace(" ", "")) < 4 or len(n) > 24:
        return None, "O nome tem de ter 1 ou 2 palavras, só com letras (pelo menos 4)."
    if sem_acentos(n.lower()) in NOMES_COMUNS:
        return None, f"«{n}» diz-se muito em conversa: escolhe uma palavra menos comum."
    for p in n.lower().split():
        if palavra_conhecida(p) is False:
            return None, f"O reconhecedor do telemóvel não conhece a palavra «{p}». Escolhe outra palavra portuguesa."
    return n[0].upper() + n[1:], None


def voz_para_pagina(cfg):
    inst = voz_instalada()
    return {"falar": cfg.get("voz_falar", True) is not False, "chamar": bool(cfg.get("voz_chamar")) and inst,
            "google": bool(cfg.get("voz_google")),    # perceber o pedido com o Google (so no config.json; ver README)
            "nuvem": bool(cfg.get("voz_gemini_chave")),   # perceber o pedido na Internet
            "nome": nome_assistente(cfg), "vel": num(cfg, "voz_velocidade") / 100, "tom": num(cfg, "voz_tom") / 100,
            "voz": str(cfg.get("voz_escolha") or ""),
            "instalado": inst, "v": int(os.stat(VOZ_MODELO).st_mtime) if inst else 0,
            "tts": bool(shutil.which("termux-tts-speak"))}


def descarregar_ficheiro(url, destino, nome):
    """Descarrega para 'destino' mostrando o progresso. Devolve o sha256."""
    pedido = urllib.request.Request(url, headers={"User-Agent": "painel-maze-comet"})
    h = hashlib.sha256()
    with urllib.request.urlopen(pedido, timeout=60) as r, open(destino, "wb") as f:
        total, feito, mostrado = int(r.headers.get("Content-Length") or 0), 0, -1
        while True:
            b = r.read(256 * 1024)
            if not b:
                break
            f.write(b)
            h.update(b)
            feito += len(b)
            pct = feito * 100 // total if total else -1
            if pct != mostrado and (pct < 0 or pct % 10 == 0):
                print(f"\r  {nome}: {feito // 1048576} MB" + (f" ({pct} %)" if pct >= 0 else ""), end="", flush=True)
                mostrado = pct
    print()
    return h.hexdigest()


def converter_modelo(zip_caminho, destino):
    """Passa o modelo (.zip) para .tar.gz, que e o que o navegador le, com tudo dentro de uma pasta 'modelo/'.
    Aceita os dois formatos do Vosk: o novo (am/final.mdl, conf/, graph/) e o antigo, com os ficheiros soltos
    (final.mdl, HCLr.fst, mfcc.conf...), que e o do modelo pequeno de portugues."""
    import tarfile
    import zipfile
    with zipfile.ZipFile(zip_caminho) as zf:
        infos = [i for i in zf.infolist() if not i.filename.startswith("__MACOSX") and "/." not in "/" + i.filename]
        mdl = next((i.filename for i in infos if i.filename.endswith("final.mdl")), None)
        if not mdl:
            amostra = ", ".join(i.filename for i in infos[:8])
            raise RuntimeError(f"o modelo descarregado não tem o formato esperado (tem: {amostra}…)")
        raiz = mdl[:-len("final.mdl")]
        if raiz.endswith("am/"):
            raiz = raiz[:-3]
        dentro = [i for i in infos if i.filename.startswith(raiz) and i.filename != raiz]
        if not any(i.filename.endswith(".fst") for i in dentro):
            raise RuntimeError("o modelo descarregado está incompleto (faltam os ficheiros .fst)")
        with tarfile.open(destino, "w:gz", compresslevel=6) as tf:
            topo = tarfile.TarInfo("modelo")
            topo.type, topo.mode, topo.mtime = tarfile.DIRTYPE, 0o755, int(time.time())
            tf.addfile(topo)
            for info in dentro:
                ti = tarfile.TarInfo("modelo/" + info.filename[len(raiz):].rstrip("/"))
                ti.mtime = int(time.time())
                if info.is_dir():
                    ti.type, ti.mode = tarfile.DIRTYPE, 0o755
                    tf.addfile(ti)
                else:
                    ti.size, ti.mode = info.file_size, 0o644
                    with zf.open(info) as src:
                        tf.addfile(ti, src)


def instalar_voz():
    """Descarrega o reconhecedor (vosk-browser) e o modelo de portugues para a pasta voz/, uma so vez."""
    import tarfile
    import zipfile
    os.makedirs(VOZ_DIR, exist_ok=True)
    tmp_js, zip_modelo = os.path.join(VOZ_DIR, "vosk.tgz.tmp"), os.path.join(VOZ_DIR, "modelo.zip")
    try:
        if os.path.isfile(VOZ_JS):
            print("1/2 O reconhecedor já está instalado.")
        else:
            print("1/2 O reconhecedor (cerca de 2 MB)…")
            sha = descarregar_ficheiro(VOSK_JS_URL, tmp_js, "vosk-browser")
            if "PAINEL_VOSK_JS_URL" not in os.environ and sha != VOSK_JS_SHA256:
                raise RuntimeError("o ficheiro descarregado não é o esperado (assinatura diferente); não instalei nada")
            with tarfile.open(tmp_js, "r:gz") as tf:
                js = tf.extractfile("package/dist/vosk.js").read()
            with open(VOZ_JS + ".tmp", "wb") as f:
                f.write(js)
            os.replace(VOZ_JS + ".tmp", VOZ_JS)
        try:                                           # se ja foi descarregado antes (e esta inteiro), aproveita-o
            with zipfile.ZipFile(zip_modelo) as zf:
                inteiro = zf.testzip() is None
        except (OSError, zipfile.BadZipFile):
            inteiro = False
        if inteiro:
            print("2/2 O modelo de português já foi descarregado; a prepará-lo…")
        else:
            print("2/2 O modelo de português (cerca de 32 MB)…")
            descarregar_ficheiro(VOSK_MODELO_URL, zip_modelo + ".tmp", "modelo")
            os.replace(zip_modelo + ".tmp", zip_modelo)
        converter_modelo(zip_modelo, VOZ_MODELO + ".tmp")
        os.replace(VOZ_MODELO + ".tmp", VOZ_MODELO)
        os.remove(zip_modelo)                          # ja nao e preciso (so fica se algo falhar, para nao repetir)
    finally:
        for f in (tmp_js, zip_modelo + ".tmp", VOZ_JS + ".tmp", VOZ_MODELO + ".tmp"):
            try:
                os.remove(f)
            except OSError:
                pass


def configurar_voz(args):
    acao = (args or ["estado"])[0].lower()
    if acao == "instalar":
        try:
            instalar_voz()
        except Exception as e:  # noqa: BLE001
            print("Não consegui instalar:", msg_erro(e, ""))
            return 1
        gravar_cfg("voz_chamar", True)
        print(f"Pronto. O assistente ficou ligado (Definições do painel → Assistente): diz «{nome_assistente()}» e faz o pedido.")
        print("Da primeira vez, a página demora uns segundos a preparar o modelo.")
        return 0
    if acao in ("apagar", "desinstalar"):
        shutil.rmtree(VOZ_DIR, ignore_errors=True)
        gravar_cfg("voz_chamar", False)
        print("Apaguei o reconhecedor e o modelo. O assistente ficou desligado.")
        return 0
    if acao == "gemini":
        if len(args) > 1 and args[1] in ("rapido", "rápido", "medir"):
            return 0 if medir_modelos_gemini() else 1
        if len(args) > 1 and args[1] in ("apagar", "desligar"):
            gravar_cfg("voz_gemini_chave", "")
            print("Apaguei a chave do Gemini.")
            return 0
        import getpass
        print("1. No telemóvel ou no PC, abre https://aistudio.google.com/apikey com a tua conta Google")
        print("   (a mesma do Calendar) e aceita os termos, se aparecerem.")
        print("2. Carrega em «Create API key» (ou «Criar chave de API») e copia a chave (começa por AIza).")
        chave = getpass.getpass("3. Cola aqui a chave (não aparece no ecrã) e carrega Enter: ").strip()
        if not chave:
            print("Não escreveste nada; não mudei nada.")
            return 1
        try:
            estado_h, nomes = gemini_modelos(chave)
        except OSError as e:
            print("Não consegui falar com a Google:", msg_erro(e, ""))
            return 1
        if estado_h in (400, 401, 403):
            print("A Google não aceitou essa chave. Confirma que a copiaste toda.")
            return 1
        if estado_h != 200 or not nomes:
            print(f"A Google respondeu {estado_h} e não encontrei nenhum modelo Gemini; tenta outra vez daqui a pouco.")
            return 1
        gravar_cfg("voz_gemini_chave", chave)
        gravar_cfg("voz_gemini_modelo", nomes[0])
        print(f"A chave funciona ({chave[:4]}…{chave[-4:]}). A ver qual é o modelo mais rápido…")
        try:
            medir_modelos_gemini(chave)
        except Exception as e:  # noqa: BLE001
            print("Não consegui medir os modelos (fico com o", nomes[0] + "):", msg_erro(e, ""))
        print("O assistente passa a perceber os pedidos com o Gemini.")
        return 0
    if acao == "teste":
        frase = " ".join(args[1:]) or input("Escreve um pedido (como se o dissesses): ")
        r = responder(frase)
        print("Resposta:", r["texto"])
        if r["acao"]:
            print("No ecrã:", r["acao"])
        return 0
    print(f"Chamar por «{nome_assistente()}»: " + ("instalado" if voz_instalada() else "não instalado")
          + "\nPerceber os pedidos com o Gemini: " + ("sim" if load_cfg().get("voz_gemini_chave") else "não")
          + "\nUso: python painel.py --voz instalar | apagar | gemini | gemini apagar | teste \"que horas são\"")
    return 0


# ----------------------------------------------------------------- definicoes (no proprio painel)
# O que se pode mudar no ecra de Definicoes. Os enderecos secretos do calendario e os tokens nao passam por aqui:
# continuam a entrar so pelo Termux.
NUMEROS = {"noite_espera_min": (0, 60), "pc_verificar_min": (1, 60), "calendario_min": (5, 240), "tempo_min": (10, 240),
           "meses_agenda": (1, 12), "brilho_noite": (1, 100), "brilho_transicao_min": (0, 240), "futebol_seg": (3, 60),
           "soneca_min": (1, 30), "alarme_max_min": (1, 60), "voz_velocidade": (60, 150), "voz_tom": (60, 150)}
HORAS = ("noite_inicio", "noite_fim", "dia_inicio", "dia_fim", "brilho_inicio")   # "HH:MM", ou None = desligado
BOTOES = {"pc": "Computador", "github": "GitHub", "alarme": "Despertadores"}


def botoes_cfg(cfg):
    """Os botoes a mostrar, pela ordem escolhida (so os que existem, sem repetir)."""
    lista = cfg.get("botoes")
    if not isinstance(lista, list):
        return list(DEFAULTS["botoes"])
    out = []
    for b in lista:
        if b in BOTOES and b not in out:
            out.append(b)
    return out


def procurar_local(entrada):
    """Cidade (ou "lat,lon") -> {"nome", "lat", "lon"}. Da ValueError com a explicacao se nao encontrar."""
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", entrada)
    if m:
        return {"nome": entrada, "lat": float(m.group(1)), "lon": float(m.group(2))}
    res = obter_json(GEO_URL, {"name": entrada, "count": 10, "language": "pt", "format": "json"}).get("results") or []
    if not res:
        raise ValueError("Não encontrei essa localidade. Experimenta outro nome.")
    r = ([x for x in res if x.get("country_code") == "PT"] or res)[0]
    nome = ", ".join(x for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)
    return {"nome": nome, "lat": round(r["latitude"], 4), "lon": round(r["longitude"], 4)}


def definicoes_para_pagina():
    cfg = load_cfg()
    v = {k: cfg.get(k) for k in (*NUMEROS, *HORAS, "brilho_dia", "pc_mac", "github", "github_repo")}
    v["botoes"] = botoes_cfg(cfg)
    v["lingua"] = lingua_cfg(cfg)
    v["protecao_ecra"] = cfg.get("protecao_ecra", True) is not False
    v["voz_falar"] = cfg.get("voz_falar", True) is not False
    v["voz_chamar"] = bool(cfg.get("voz_chamar"))
    v["voz_nome"] = nome_assistente(cfg)
    v["voz_escolha"] = str(cfg.get("voz_escolha") or "")
    v["tempo"] = cfg["tempo"].get("nome") if isinstance(cfg.get("tempo"), dict) else None
    v["futebol"] = [{"id": str(e.get("id") or ""), "nome": str(e.get("nome") or ""), "ligas": list(e.get("ligas") or []),
                     "ativo": e.get("ativo", True) is not False} for e in cfg.get("futebol") or [] if isinstance(e, dict)]
    cals = []
    for c in cfg.get("calendarios") or []:
        u = normalizar_url(c if isinstance(c, str) else (c or {}).get("url"))
        if u:
            cals.append(mascarar(u))
    nomes_ligas = NOMES_LIGAS_EN if lingua_cfg(cfg) == "en" else NOMES_LIGAS
    return {"v": v, "calendarios": cals, "ligas": [{"slug": s, "nome": n} for s, n in nomes_ligas.items()],
            "pc_ip": cfg.get("pc_host"), "token_gh": bool(cfg.get("github_token")),
            "versao": f"{VERSAO_NOME} · " + time.strftime("%d/%m/%Y", time.localtime(VERSAO)), "atual": atualizacao_para_pagina(),
            "botoes_todos": [{"id": b, "nome": n} for b, n in BOTOES.items()], "voz": voz_para_pagina(cfg)}


def validar_equipas(lista):
    if not isinstance(lista, list) or len(lista) > 6:
        raise ValueError("No máximo 6 equipas.")
    out = []
    for e in lista:
        e = e if isinstance(e, dict) else {}
        eid, nome = str(e.get("id") or "").strip(), str(e.get("nome") or "").strip()[:40]
        ligas = [s for s in (e.get("ligas") or []) if isinstance(s, str) and re.fullmatch(r"[a-z0-9_.]{2,40}", s)]
        if not eid.isdigit() or not nome:
            raise ValueError("Cada equipa precisa de um nome e do número da ESPN.")
        if not ligas:
            raise ValueError(f"Escolhe pelo menos uma competição para {nome}.")
        out.append({"id": eid, "nome": nome, "ligas": ligas[:20], "ativo": e.get("ativo", True) is not False})
    return out


def guardar_definicoes(d):
    """Valida e grava o que veio do ecra de Definicoes. Devolve a mensagem de erro, ou None."""
    try:
        for k, val in (d or {}).items():
            if k in NUMEROS:
                lo, hi = NUMEROS[k]
                gravar_cfg(k, max(lo, min(hi, int(val))))
            elif k in HORAS:
                if val is not None and not hora_valida(str(val)):
                    return "Hora inválida."
                gravar_cfg(k, val)
            elif k == "brilho_dia":
                gravar_cfg(k, "auto" if val == "auto" else max(1, min(100, int(val))))
            elif k == "pc_mac":
                mac = normalizar_mac(val) if val else None
                if val and not mac:
                    return "Endereço físico inválido (ex.: AA:BB:CC:DD:EE:FF)."
                gravar_cfg(k, mac)
                pc_verificar.set()
            elif k == "github":
                u = utilizador_gh(val) if val else None
                if val and not u:
                    return "Isso não parece um utilizador do GitHub."
                if u != utilizador_gh(load_cfg().get("github")):
                    gravar_cfg("github", u)
                    github.update(ok=None, erro=None, dias=[], total=None, rev=github["rev"] + 1)
                    github_acordar.set()
            elif k == "tempo":
                txt = str(val or "").strip()
                gravar_cfg("tempo", procurar_local(txt) if txt else None)
                tempo_acordar.set()
            elif k == "lingua":
                gravar_cfg("lingua", "en" if val == "en" else "pt")
            elif k in ("protecao_ecra", "voz_falar", "voz_chamar"):
                gravar_cfg(k, bool(val))
            elif k == "voz_nome":
                nome, erro = validar_nome(val)
                if erro:
                    return erro
                gravar_cfg(k, nome)
                log(f"Assistente: agora chama-se «{nome}»")
            elif k == "voz_escolha":
                gravar_cfg(k, str(val or "")[:120] or None)
            elif k == "botoes":
                if not isinstance(val, list):
                    return "Lista de botões inválida."
                novos = botoes_cfg({"botoes": val})
                gravar_cfg("botoes", novos)
                if "github" in novos:
                    github_acordar.set()               # volta a ler o GitHub, se estava escondido
            elif k == "github_repo":
                repo = repo_cfg({"github_repo": val}) if val else None
                if val and not repo:
                    return "Escreve o repositório assim: utilizador/nome"
                gravar_cfg("github_repo", repo)
                atual.update(estado=None, erro=None, info=None, sha=None, tag=None)
                if repo:
                    atual_acordar.set()                # procura ja
            elif k == "futebol":
                gravar_cfg("futebol", validar_equipas(val))
                futebol["dia"] = None                  # volta a procurar os jogos de hoje
                futebol_acordar.set()
    except ValueError as e:
        return str(e) if not str(e).startswith("invalid literal") else "Valor inválido."
    except (TypeError, KeyError):
        return "Valor inválido."
    except Exception as e:  # noqa: BLE001  (sem internet ao procurar a localidade, por exemplo)
        return msg_erro(e, "")[:160]
    ecra_acordar.set()
    alarme_acordar.set()
    return None


# ----------------------------------------------------------------- atualizacoes (pelo GitHub)
# Quem instalou com "git clone" atualiza com git (fetch / pull). Quem copiou so o painel.py escreve nas Definicoes o
# repositorio (utilizador/nome) e o painel compara o seu ficheiro com o da ultima versao publicada (Releases). Procura uma vez por dia, ou quando
# se pede; instala so quando se toca em Atualizar. Depois de instalar, o painel reinicia-se sozinho.
GH_API_BASE = os.environ.get("PAINEL_GH_API_BASE", "https://api.github.com")
GH_RAW = os.environ.get("PAINEL_GH_RAW", "https://raw.githubusercontent.com")
atual = {"estado": None, "erro": None, "info": None, "t": 0.0, "sha": None, "tag": None}
atual_acordar = threading.Event()
atual_lock = threading.Lock()


def repo_cfg(cfg):
    """'utilizador/nome' a partir do que estiver escrito (aceita tambem o endereco completo do GitHub)."""
    m = re.fullmatch(r"\s*(?:https?://github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?/?\s*", str(cfg.get("github_repo") or ""))
    return m.group(1) if m else None


def modo_atualizar(cfg):
    if os.path.isdir(os.path.join(BASE, ".git")) and shutil.which("git"):
        return "git"
    return "ficheiro" if repo_cfg(cfg) else None


def git(*args, timeout=90):
    r = subprocess.run(["git", "-C", BASE, *args], capture_output=True, text=True, errors="replace",
                       timeout=timeout, stdin=subprocess.DEVNULL)
    if r.returncode:
        linhas = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(linhas[-1][:160] if linhas else "o git falhou")
    return r.stdout.strip()


def pedir_gh(url, binario=False):
    pedido = urllib.request.Request(url, headers={"User-Agent": "painel-maze-comet",
                                                  "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        dados = r.read()
    return dados if binario else json.loads(dados.decode("utf-8"))


def blob_sha(dados):
    """O mesmo codigo que o git (e o GitHub) dao a um ficheiro com este conteudo."""
    return hashlib.sha1(b"blob %d\0" % len(dados) + dados).hexdigest()


def ultima_versao(repo):
    """A versao publicada mais recente (separador Releases do GitHub): so se instala o que o autor publicou,
    nunca um commit a meio do ramo principal."""
    try:
        r = pedir_gh(f"{GH_API_BASE}/repos/{repo}/releases/latest")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError("esse repositório ainda não publicou nenhuma versão (separador Releases)") from None
        raise
    return str(r.get("tag_name") or ""), r


def procurar_atualizacao():
    cfg = load_cfg()
    modo = modo_atualizar(cfg)
    if modo == "git":
        git("fetch", "--quiet")
        n = int(git("rev-list", "--count", "HEAD..@{u}") or 0)
        return (True, git("log", "-1", "--format=%cd|%s", "--date=format:%d/%m/%Y", "@{u}"), None) if n else (False, None, None)
    if modo != "ficheiro":
        return None, None, None
    repo = repo_cfg(cfg)
    tag, rel = ultima_versao(repo)
    if not re.fullmatch(r"[\w.\-+]{1,60}", tag):
        raise RuntimeError("a última versão publicada tem um nome estranho")
    atual["tag"] = tag
    arvore = pedir_gh(f"{GH_API_BASE}/repos/{repo}/git/trees/{tag}")
    sha = next((x.get("sha") for x in arvore.get("tree") or [] if x.get("path") == "painel.py"), None)
    if not sha:
        raise RuntimeError("a última versão publicada não tem o painel.py")
    caminho = os.path.abspath(__file__)
    with open(caminho, "rb") as f:
        if blob_sha(f.read()) == sha:
            return False, None, sha
    try:
        t = dt.datetime.fromisoformat(str(rel.get("published_at") or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        t = time.time()
    if t < os.stat(caminho).st_mtime:
        return False, None, sha                       # o teu ficheiro e mais recente do que a versao publicada
    data = time.strftime("%d/%m/%Y", time.localtime(t))
    return True, f"{data}|{str(rel.get('name') or tag)[:80]}", sha


def verificar_atualizacao():
    with atual_lock:
        atual.update(estado="a_procurar", erro=None)
        try:
            nova, info, sha = procurar_atualizacao()
            atual.update(estado=None if nova is None else ("nova" if nova else "atual"), info=info, sha=sha, t=time.time())
        except Exception as e:  # noqa: BLE001
            atual.update(estado="erro", erro=msg_erro(e, "")[:160], t=time.time())


def instalar_atualizacao():
    """Instala a versao do GitHub. O painel reinicia-se sozinho logo a seguir (vigiar_ficheiro)."""
    cfg = load_cfg()
    modo = modo_atualizar(cfg)
    with atual_lock:
        atual.update(estado="a_instalar", erro=None)
    try:
        if modo == "git":
            git("pull", "--ff-only")
        elif modo == "ficheiro":
            repo = repo_cfg(cfg)
            tag = atual.get("tag") or ultima_versao(repo)[0]
            if not re.fullmatch(r"[\w.\-+]{1,60}", tag):
                raise RuntimeError("a última versão publicada tem um nome estranho")
            dados = pedir_gh(f"{GH_RAW}/{repo}/{tag}/painel.py", binario=True)
            if atual.get("sha") and blob_sha(dados) != atual["sha"]:
                raise RuntimeError("o ficheiro mudou entretanto; procura outra vez")
            compile(dados.decode("utf-8"), "painel.py", "exec")   # nunca instala um ficheiro estragado
            caminho = os.path.abspath(__file__)
            shutil.copy2(caminho, caminho + ".anterior")          # a versao antiga fica guardada, por precaucao
            with open(caminho + ".novo", "wb") as f:
                f.write(dados)
            os.replace(caminho + ".novo", caminho)
        else:
            raise RuntimeError("falta o repositório")
        log("Atualização instalada; o painel vai reiniciar.")
        with atual_lock:
            atual.update(estado="atual", info=None)
    except Exception as e:  # noqa: BLE001
        with atual_lock:
            atual.update(estado="erro", erro=msg_erro(e, "")[:160])


def loop_atualizacoes():
    atual_acordar.wait(120)                            # nao vai a internet logo ao arrancar
    while True:
        atual_acordar.clear()
        if modo_atualizar(load_cfg()):
            verificar_atualizacao()
        else:
            atual.update(estado=None, erro=None, info=None)
        atual_acordar.wait(24 * 3600)                  # uma vez por dia (ou quando se pede)


def atualizacao_para_pagina():
    cfg = load_cfg()
    return {"modo": modo_atualizar(cfg), "estado": atual["estado"], "erro": atual["erro"], "info": atual["info"],
            "t": int(atual["t"] * 1000) if atual["t"] else None, "repo": repo_cfg(cfg)}


def hora_valida(a):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(a or "").strip())
    return bool(m) and int(m.group(1)) < 24 and int(m.group(2)) < 60


def configurar_noite(args):
    if args and args[0].lower() in ("desligar", "apagar"):
        gravar_cfg("noite_inicio", None)
        gravar_cfg("noite_fim", None)
        print("Modo noite desligado: o ecrã fica sempre ligado.")
        return 0
    if len(args) != 2 or not all(hora_valida(a) for a in args):
        print('Uso: python painel.py --noite 23:30 07:30   (ou --noite desligar)')
        return 1
    gravar_cfg("noite_inicio", args[0])
    gravar_cfg("noite_fim", args[1])
    print(f"Entre as {args[0]} e as {args[1]}, o ecrã desliga {load_cfg()['noite_espera_min']} min depois "
          "de o PC desligar (ou logo, se o PC já estiver desligado) e volta a ligar às " + args[1] + ".")
    avisar_painel(load_cfg())
    return 0


def configurar_dia(args):
    """--dia 08:00 17:00 -> tambem de dia o ecra bloqueia se o PC estiver desligado."""
    if args and args[0].lower() in ("desligar", "apagar"):
        gravar_cfg("dia_inicio", None)
        gravar_cfg("dia_fim", None)
        print("Bloqueio de dia desligado.")
        return 0
    if len(args) != 2 or not all(hora_valida(a) for a in args):
        print('Uso: python painel.py --dia 08:00 17:00   (ou --dia desligar)')
        return 1
    gravar_cfg("dia_inicio", args[0])
    gravar_cfg("dia_fim", args[1])
    print(f"Entre as {args[0]} e as {args[1]}, o ecrã bloqueia {load_cfg()['noite_espera_min']} min depois "
          "de o PC desligar (ou logo, se já estiver desligado).")
    avisar_painel(load_cfg())
    return 0


def configurar_tarde(args):
    """--tarde 21:00 20  -> a partir das 21:00 o brilho desce ate 20 %."""
    if args and args[0].lower() in ("desligar", "apagar"):
        gravar_cfg("brilho_inicio", None)
        print("Brilho ao fim do dia desligado (o painel deixa de mexer no brilho).")
        return 0
    if len(args) != 2 or not hora_valida(args[0]) or not args[1].isdigit() or not 1 <= int(args[1]) <= 100:
        print("Uso: python painel.py --tarde 21:00 20   (hora de início e brilho da noite em %; ou --tarde desligar)")
        return 1
    gravar_cfg("brilho_inicio", args[0])
    gravar_cfg("brilho_noite", int(args[1]))
    cfg = load_cfg()
    print(f"A partir das {args[0]} o brilho desce aos poucos ({cfg['brilho_transicao_min']} min) até {args[1]} %; "
          f"às {cfg.get('noite_fim') or '07:30'} volta ao de dia ({cfg['brilho_dia']}).")
    return 0


# ------------------------------------------------------- arranque automatico
def configurar_arranque(args):
    """Cria ~/.termux/boot/painel.sh para o Termux:Boot arrancar o painel quando o telemovel liga."""
    import shlex
    prefix = os.environ.get("PREFIX") or os.path.dirname(os.path.dirname(sys.executable))
    home = os.path.expanduser("~")
    porta = load_cfg()["porta_painel"]
    pasta = os.path.join(home, ".termux", "boot")
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, "painel.sh")
    abrir = "" if "--sem-abrir" in args else \
        f"(sleep 20; termux-open-url http://localhost:{porta}/) >/dev/null 2>&1 &   # abre o painel no ecra\n"
    q = shlex.quote
    script = f"""#!{prefix}/bin/sh
# Criado por: python painel.py --arranque   (o Termux:Boot corre isto quando o telemovel liga)
export PREFIX={q(prefix)} HOME={q(home)} TMPDIR={q(prefix + "/tmp")} LANG=C.UTF-8
export PATH="$PREFIX/bin:$PATH"
termux-wake-lock          # impede o Android de adormecer o Termux
sshd                      # para continuares a atualizar o painel com scp
cd {q(BASE)} || exit 1
# o registo fica em painel.log (quando passa de 1 MB, guarda o anterior em painel.log.1)
[ -f painel.log ] && [ "$(wc -c < painel.log)" -gt 1000000 ] && mv -f painel.log painel.log.1
{abrir}exec {q(sys.executable)} {q(os.path.abspath(__file__))} >> painel.log 2>&1
"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(script)
    os.chmod(caminho, 0o700)
    print(f"Criei {caminho}")
    print("Falta: instalar a app Termux:Boot (do F-Droid, como o Termux) e abri-la uma vez.")
    print("Depois reinicia o telemóvel para testar. O registo fica em ~/painel.log (vê com: tail -f ~/painel.log).")
    return 0


# ---------------------------------------------------------------------- web
app = Flask(__name__)


@app.before_request
def so_o_meu_endereco():
    """Quem pode falar com o painel. O cabecalho Host denuncia um site mau que aponte o seu endereco a este telemovel
    (DNS rebinding). Os pedidos que mudam alguma coisa (POST) so valem vindos do proprio telemovel e da propria pagina
    (o Origin de outro site e recusado); com "aberto_na_rede" os outros aparelhos so podem ver."""
    if request.method == "POST":
        origem = request.headers.get("Origin")
        if request.remote_addr not in ("127.0.0.1", "::1") or (origem and urllib.parse.urlsplit(origem).netloc != request.host):
            return jsonify({"ok": False, "erro": "só no próprio telemóvel"}), 403
    if not load_cfg().get("aberto_na_rede") and urllib.parse.urlsplit("//" + request.host).hostname not in ("localhost", "127.0.0.1", "::1"):
        return Response(status=403)


@app.get("/")
def pagina():
    return Response(PAGINA.replace("__VERSAO__", repr(VERSAO)).replace("__LINGUA__", json.dumps(lingua_cfg(load_cfg()))),
                    mimetype="text/html",
                    headers={"Cache-Control": "no-cache"})


# Service worker: permite instalar o painel como app e abre a ultima copia da pagina
# mesmo que o servidor ainda nao esteja a correr (a hora continua a funcionar).
SW = r"""
var CACHE = 'painel-v3';
self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(['/', '/icone-192.png', '/fonte.woff2']); }));
  self.skipWaiting();
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    return Promise.all(ks.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});
self.addEventListener('fetch', function (e) {
  if (e.request.mode !== 'navigate') return;          // os pedidos de dados vao direto ao servidor
  e.respondWith(fetch(e.request).then(function (r) {
    if (r.ok) { var copia = r.clone(); caches.open(CACHE).then(function (c) { c.put('/', copia); }); }
    return r;
  }).catch(function () { return caches.match('/'); }));
});
"""


# Google Sans Flex (Google, SIL Open Font License 1.1) - so os eixos de peso e arredondamento, carateres latinos.
FONTE_B64 = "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"
_fonte = []


@app.get("/fonte.woff2")
def fonte():
    if not _fonte:
        _fonte.append(base64.b64decode(FONTE_B64))
    return Response(_fonte[0], mimetype="font/woff2", headers={"Cache-Control": "max-age=31536000"})


@app.get("/sw.js")
def service_worker():
    return Response(SW, mimetype="application/javascript", headers={"Cache-Control": "no-cache"})


ICONE_192 = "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"
ICONE_512 = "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"
MANIFEST = {
    "id": "/", "name": "Painel", "short_name": "Painel", "start_url": "/", "scope": "/",
    "description": "Agenda e estado do PC",
    "display": "fullscreen", "orientation": "landscape",
    "background_color": "#000000", "theme_color": "#000000",
    "icons": [
        {"src": "/icone-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
        {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
    ],
}


@app.get("/manifest.json")
def manifest():
    return Response(json.dumps(MANIFEST), mimetype="application/manifest+json")


@app.get("/icone-<int:n>.png")
def icone(n):
    dados = ICONE_192 if n == 192 else ICONE_512
    return Response(base64.b64decode(dados), mimetype="image/png",
                    headers={"Cache-Control": "max-age=604800"})


@app.get("/api/tudo")
def api_tudo():
    """Um so pedido para tudo. Os eventos so seguem quando mudaram (rev diferente)."""
    c, p, cfg = cal_estado, estado, load_cfg()
    cal = {k: c[k] for k in ("configurado", "ok", "erro", "t", "a_ler", "rev")}
    cal["meses"] = int(num(cfg, "meses_agenda"))
    if request.args.get("rev") != str(c["rev"]):
        cal["eventos"] = c["eventos"]
    g = {"configurado": bool(utilizador_gh(cfg.get("github"))), "ok": github["ok"], "erro": github["erro"],
         "rev": github["rev"], "total": github["total"], "foto": github["foto"]}
    if request.args.get("grev") != str(github["rev"]):
        g["dias"] = github["dias"]
    return jsonify({"versao": VERSAO, "cal": cal, "tempo": tempo_estado["dados"], "ecra": ecra["ligado"], "github": g,
                    "futebol": futebol_para_pagina(cfg), "alarmes": alarmes_para_pagina(cfg),
                    "atualizacao": atual["estado"] == "nova", "botoes": botoes_cfg(cfg),
                    "lingua": lingua_cfg(cfg), "protecao": cfg.get("protecao_ecra", True) is not False,
                    "voz": voz_para_pagina(cfg),
                    "pc": {"ligado": p["ligado"], "sem_rede": p["sem_rede"], "a_ligar": a_ligar(),
                           "visto": int(p["t"] * 1000) if p["t"] else None,
                           "desde": int(p["desde"] * 1000) if p["desde"] else None,
                           "pode_ligar": bool(normalizar_mac(cfg.get("pc_mac")))}})


_ultima_verificacao = [0.0]


@app.post("/api/pc/verificar")
def api_pc_verificar():
    """Ao abrir o cartao do computador ve logo se ele esta ligado (no maximo de 30 em 30 s)."""
    if time.time() - _ultima_verificacao[0] > 30:
        _ultima_verificacao[0] = time.time()
        pc_verificar.set()
    return jsonify({"ok": True})


@app.get("/api/futebol")
def api_futebol():
    """Durante os jogos a pagina fica a espera aqui (ate 25 s): responde logo que o resultado ou o minuto mudem."""
    try:
        rev = int(request.args.get("rev", "-1"))
    except ValueError:
        rev = -1
    with futebol_cond:
        if rev == futebol["rev"]:
            futebol_cond.wait(timeout=25)
    return jsonify(futebol_para_pagina())


@app.get("/api/github/foto")
def api_github_foto():
    try:
        with open(FOTO_GH, "rb") as f:
            b = f.read()
    except OSError:
        return Response(status=404)
    tipo = "image/png" if b[:4] == b"\x89PNG" else "image/jpeg"
    return Response(b, mimetype=tipo, headers={"Cache-Control": "max-age=86400"})


@app.post("/api/pc/ligar")
def api_pc_ligar():
    if time.time() - wol["t"] < 3:
        return jsonify({"ok": True})
    try:
        ligar_pc(load_cfg())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "erro": str(e)})
    return jsonify({"ok": True})


@app.post("/api/alarmes")
def api_alarmes():
    erro = guardar_alarme(request.get_json(silent=True) or {})
    return jsonify({"ok": not erro, "erro": erro, "alarmes": alarmes_para_pagina()})


@app.post("/api/alarmes/apagar")
def api_alarmes_apagar():
    aid = str((request.get_json(silent=True) or {}).get("id") or "")
    gravar_cfg("alarmes", [a for a in alarmes_cfg(load_cfg()) if a["id"] != aid])
    alarme_acordar.set()
    return jsonify({"ok": True, "alarmes": alarmes_para_pagina()})


@app.post("/api/alarmes/parar")
def api_alarmes_parar():
    adiar = bool((request.get_json(silent=True) or {}).get("adiar"))
    if alarme["a_tocar"]:
        parar_alarme(adiar=adiar)
    elif not adiar:
        alarme["soneca"] = None                        # tambem serve para cancelar uma soneca
        alarme_acordar.set()
    return jsonify({"ok": True, "alarmes": alarmes_para_pagina()})


@app.get("/api/atualizacao")
def api_atualizacao():
    return jsonify(atualizacao_para_pagina())


@app.post("/api/atualizacao")
def api_atualizacao_pedir():
    acao = (request.get_json(silent=True) or {}).get("acao")
    if atual["estado"] in ("a_procurar", "a_instalar"):
        pass                                           # ja esta a tratar disso
    elif acao == "instalar":
        threading.Thread(target=instalar_atualizacao, daemon=True).start()
    elif modo_atualizar(load_cfg()):
        threading.Thread(target=verificar_atualizacao, daemon=True).start()
    time.sleep(0.3)
    return jsonify(atualizacao_para_pagina())


@app.get("/api/definicoes")
def api_definicoes():
    return jsonify(definicoes_para_pagina())


@app.post("/api/definicoes")
def api_definicoes_gravar():
    erro = guardar_definicoes(request.get_json(silent=True) or {})
    return jsonify({"ok": not erro, "erro": erro, **definicoes_para_pagina()})


@app.post("/api/voz")
def api_voz():
    """Um pedido ao assistente (o texto que a pagina ouviu) -> resposta para mostrar e dizer."""
    texto = str((request.get_json(silent=True) or {}).get("texto") or "")[:300]
    try:
        r = responder(texto)
    except Exception as e:  # noqa: BLE001
        log(f"Assistente: erro com «{texto}»: {e!r}")
        r = {"texto": "Desculpa, houve um erro a tratar disso.", "fala": "Desculpa, houve um erro a tratar disso.",
             "acao": None, "ouvi": texto}
    log(f"Assistente: «{texto}» -> {r['texto']}")
    return jsonify(r)


_conversa = []                                       # ultimas perguntas ao Gemini (para "e amanha?")
_pesquisa = {"ate": 0.0}                             # se a conta nao deixa pesquisar, so tenta outra vez no dia seguinte


def perguntar_gemini(pergunta):
    """Perguntas que as regras do painel nao sabem: o Gemini responde (com a pesquisa do Google, se a conta deixar)."""
    cfg = load_cfg()
    chave = cfg.get("voz_gemini_chave")
    if not chave:
        return None
    agora = dt.datetime.now()
    del _conversa[:-6]
    if _conversa and time.time() - _conversa[-1][0] > 180:
        _conversa.clear()                             # conversa velha: comeca de novo
    sitio = (cfg.get("tempo") or {}).get("nome") or "Portugal"
    sistema = (f"És o assistente de voz de um painel em casa, em {sitio}. Hoje é {nome_dia(agora.date())}, "
               f"{agora.day} de {MESES[agora.month - 1]} de {agora.year}, {agora:%H:%M}. Responde em português de Portugal, "
               "em uma a três frases curtas, porque a resposta vai ser dita em voz alta: sem listas, sem markdown, "
               "sem links, números por extenso só quando for natural. Se não souberes, diz que não sabes.")
    conteudo = [{"role": r, "parts": [{"text": x}]} for _, p, rsp in _conversa for r, x in (("user", p), ("model", rsp))]
    conteudo.append({"role": "user", "parts": [{"text": pergunta}]})
    corpo = {"system_instruction": {"parts": [{"text": sistema}]}, "contents": conteudo,
             "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400}}
    modelo = cfg.get("voz_gemini_modelo") or next(iter(gemini_modelos(chave)[1]), None)
    if not modelo:
        log("Assistente: não consegui ver os modelos do Gemini (sem ligação ou chave inválida)")
        return None
    for pesquisar in ((True, False) if time.time() >= _pesquisa["ate"] else (False,)):
        if pesquisar:
            corpo["tools"] = [{"google_search": {}}]
        else:
            corpo.pop("tools", None)
        t0 = time.time()
        estado_h, r = api_pedido(GEMINI_URL, "POST", f"/v1beta/models/{modelo}:generateContent",
                                 json.dumps(corpo).encode("utf-8"),
                                 {"x-goog-api-key": chave, "Content-Type": "application/json"}, tempo=25)
        if estado_h == 200:
            partes = ((r.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            txt = " ".join(x.get("text", "") for x in partes if not x.get("thought")).strip()
            txt = re.sub(r"[*#_`]+", "", re.sub(r"\s*\[\d+(?:,\s*\d+)*\]", "", txt))   # sem markdown nem [1]
            txt = " ".join(txt.split())
            if txt:
                log(f"Assistente: o Gemini respondeu{' (com pesquisa)' if pesquisar else ''} em {time.time() - t0:.1f} s")
                _conversa.append((time.time(), pergunta, txt))
                return txt
        erro = str((r.get("error") or {}).get("message") or r)[:160] if isinstance(r, dict) else str(r)[:160]
        if pesquisar:                                 # a conta gratuita pode nao deixar pesquisar: responde sem pesquisa
            log(f"Assistente: a pesquisa do Google não deu ({estado_h}: {erro}); respondo sem ela")
            _pesquisa["ate"] = time.time() + 6 * 3600
            continue
        log(f"Assistente: o Gemini não respondeu à pergunta ({estado_h}: {erro})")
    return None


def decidir_pedido(ouvi, chamado=False):
    """O que se ouviu -> resposta: so chamou (falta o pedido), ignorar (era conversa) ou a resposta ao pedido.
    chamado: a pagina ja confirmou que chamaram o assistente (depois do «Sim?»)."""
    chamou, pedido = tirar_chamada(ouvi)
    chamou = chamou or chamado
    pedido = re.sub(r"^(?:sim|diz|diga)(?=[\s,.!?…]|$)[\s,.!?…]*", "", pedido, flags=re.IGNORECASE)   # o «Sim?» do painel, se ficou gravado
    if not pedido:
        return {"so_chamada": chamou, "ignorar": not chamou, "ouvi": ouvi}
    r = responder(pedido)
    # o que as regras nao sabem (ou so sabem do dia de hoje) vai ao Gemini
    if r["texto"].startswith(("Desculpa, não percebi", "Hoje não há jogos")):
        if not chamou and r["texto"].startswith("Desculpa"):   # nao chamaram e nao e um pedido: era conversa
            return {"ignorar": True, "ouvi": ouvi}
        try:
            txt = perguntar_gemini(pedido)
        except Exception as e:  # noqa: BLE001
            log(f"Assistente: o Gemini não respondeu à pergunta: {e}")
            txt = None
        if txt:
            r = {"texto": txt, "fala": para_falar(txt), "acao": None}
    log(f"Assistente: «{pedido}» -> {r['texto']}")
    r["ouvi"] = pedido
    return r


@app.post("/api/voz/ouvir")
def api_voz_ouvir():
    """A pagina manda a gravacao (WAV) do que se disse depois do nome; o Gemini percebe-a. Com ?so=texto devolve so o
    texto (a pagina manda-o antes de a pessoa acabar de se calar, e pode deita-lo fora se ela voltar a falar)."""
    wav = request.get_data(cache=False)
    if not wav or len(wav) > 4_000_000 or wav[:4] != b"RIFF":
        return jsonify({"erro": "gravação inválida"}), 400
    t0 = time.time()
    try:
        ouvi = transcrever(wav)
    except Exception as e:  # noqa: BLE001
        log(f"Assistente: a transcrição falhou: {e}")
        return jsonify({"erro": msg_erro(e, "")})
    log(f"Assistente: o Gemini ouviu «{ouvi}» em {time.time() - t0:.1f} s "
        f"({(len(wav) - 44) / 32000:.1f} s de som)")
    if request.args.get("so") == "texto":
        return jsonify({"ouvi": ouvi})
    return jsonify(decidir_pedido(ouvi))


@app.post("/api/voz/pedido")
def api_voz_pedido():
    d = request.get_json(silent=True) or {}
    return jsonify(decidir_pedido(str(d.get("ouvi") or "")[:500], bool(d.get("chamado"))))


@app.post("/api/voz/aquecer")
def api_voz_aquecer():
    """Chamaram o assistente: abre ja a ligacao a Google, enquanto a pessoa diz o pedido."""
    cfg = load_cfg()
    if cfg.get("voz_gemini_chave"):
        threading.Thread(target=aquecer_api, args=(GEMINI_URL,), daemon=True).start()
    return jsonify({"ok": True})


@app.post("/api/voz/registo")
def api_voz_registo():
    """O que a pagina fez ao ouvir (vai para o painel.log, para se perceber um problema)."""
    for linha in ((request.get_json(silent=True) or {}).get("linhas") or [])[:20]:
        log("Assistente (página): " + str(linha)[:200])
    return jsonify({"ok": True})


_tts = {"p": None}
_tts_lock = threading.Lock()


def falar_termux(texto):
    """Fala pelo Termux:API. O termux-tts-speak fica aberto (le uma frase por linha): assim o motor de voz ja esta
    pronto e a resposta comeca logo, em vez de esperar 1-3 s a arrancar de cada vez."""
    prog = shutil.which("termux-tts-speak")
    linha = " ".join(str(texto or "").split())[:500]
    if not prog or not linha:
        return False
    cfg = load_cfg()
    args = [prog, "-l", "pt", "-n", "PT", "-r", f"{num(cfg, 'voz_velocidade') / 100:g}", "-p", f"{num(cfg, 'voz_tom') / 100:g}"]
    with _tts_lock:
        for _ in range(2):
            p = _tts["p"]
            if p is not None and p.poll() is None and _tts.get("args") != args:   # mudou a velocidade ou o tom
                try:
                    p.stdin.close()
                except OSError:
                    pass
                p = None
            if p is None or p.poll() is not None:
                try:
                    _tts["args"] = args
                    p = _tts["p"] = subprocess.Popen(args, stdin=subprocess.PIPE,
                                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                     text=True, encoding="utf-8")
                except OSError:
                    return False
            try:
                p.stdin.write(linha + "\n")
                p.stdin.flush()
                return True
            except (OSError, ValueError):
                try:
                    p.kill()
                except OSError:
                    pass
                _tts["p"] = None
    return False


@app.post("/api/voz/falar")
def api_voz_falar():
    """A pagina nao pode falar antes de alguem lhe tocar (regra do Chrome): fala o Termux (Termux:API), se houver."""
    return jsonify({"ok": falar_termux(str((request.get_json(silent=True) or {}).get("texto") or ""))})


@app.get("/voz/<nome>")
def voz_ficheiro(nome):
    """O reconhecedor e o modelo para ouvir a palavra de chamada (ficam guardados no navegador depois da 1.a vez)."""
    caminho = {"vosk.js": VOZ_JS, "modelo-pt.tar.gz": VOZ_MODELO}.get(nome)
    if not caminho or not os.path.isfile(caminho):
        return Response(status=404)
    return send_file(caminho, mimetype="application/javascript" if nome.endswith(".js") else "application/octet-stream",
                     conditional=True, max_age=30 * 86400)


_ultimo_pedido = [0.0]


@app.post("/api/calendario/atualizar")
def api_calendario_atualizar():
    if time.time() - _ultimo_pedido[0] > 10:
        _ultimo_pedido[0] = time.time()
        github_acordar.set()
        cal_acordar.set()
        tempo_acordar.set()
    return jsonify({"ok": True})


PAGINA = r"""<!doctype html>
<html lang="pt"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="theme-color" content="#000000">
<meta name="color-scheme" content="dark">
<meta name="mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.json">
<link rel="icon" href="/icone-192.png">
<title>Painel</title>
<style>
/* Google Sans Flex (SIL Open Font License): eixos de peso e arredondamento */
@font-face{font-family:"GSF";src:url(/fonte.woff2) format("woff2-variations"),url(/fonte.woff2) format("woff2");
           font-weight:1 1000;font-display:block}
/* Material 3 (Pixel), tema escuro neutro com azul de destaque */
:root{--bg:#000;--c2:#191919;--c3:#252525;--c4:#303030;--on:#EDEDED;--onv:#A6A6A6;--out:#6E6E6E;
      --pri:#A8C7FA;--onpri:#062E6F;--pric:#0B3D80;--onpric:#D3E3FD;--azc:#14294A;--secc:#2B4A75;--onsecc:#E3EDFF;
      --hh:#FFFFFF;--mm:#A8C7FA;--warn:#F3C969;--errc:#5E1612;--onerrc:#FFDAD6;--vivo:#FF6B5F}
*{box-sizing:border-box;margin:0;-webkit-tap-highlight-color:transparent;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
html{height:100%;touch-action:manipulation;-webkit-text-size-adjust:100%}
body{height:100%;background:var(--bg);color:var(--on);overflow:hidden;-webkit-font-smoothing:antialiased;
     font-family:"GSF","Google Sans",Roboto,system-ui,sans-serif}
svg{display:block}
button{font:inherit;color:inherit;border:0;background:none;padding:0;cursor:pointer}
button:disabled{opacity:.3;cursor:default}
.v{display:none!important}

#app{position:fixed;top:0;left:0;right:0;bottom:0;padding:14px 16px;display:grid;
     grid-template-columns:minmax(0,1fr) minmax(0,1.12fr);grid-column-gap:14px}

/* ---------- Esquerda: relogio em duas linhas, com o dia, o tempo e os botoes ao lado ---------- */
.esq{min-width:0;min-height:0;display:flex;flex-direction:column}
.topo{flex:none;display:flex;align-items:stretch}
.relogio{flex:none;line-height:.82;font-weight:540;font-variation-settings:"ROND" 100;font-feature-settings:"tnum";
         letter-spacing:-.02em;cursor:pointer;margin-left:-.03em}
#hh{color:var(--hh)}#mm{color:var(--mm)}
.lado{flex:1;min-width:0;display:flex;flex-direction:column;justify-content:space-between;margin-left:16px;padding:4px 0 1px}
.info{min-width:0}
.clima{display:flex;align-items:center;margin-top:12px;min-width:0}
.tempo{display:flex;align-items:center;font-size:24px;font-weight:500;white-space:nowrap;margin:0 6px 0 -8px;
       padding:2px 10px 2px 8px;border-radius:18px;cursor:pointer;transition:background .15s}
.tempo.ativo{background:var(--c3)}
.tempo svg{width:30px;height:30px;margin-right:6px;flex:none}
.dt{min-width:0}
#dsem{font-size:22px;font-weight:600;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#ddia{font-size:16px;line-height:1.25;color:var(--onv);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.atalhos{display:flex}
.prox{display:flex;align-items:center;font-size:16px;font-weight:500;color:var(--onv);white-space:nowrap}
.prox svg{fill:var(--onv);margin-right:4px}
.at{display:flex;align-items:center;justify-content:center;width:46px;height:40px;border-radius:20px;flex:none;
    background:var(--c3);margin-right:6px;transition:background .15s,transform .1s}
.at svg{fill:var(--on)}
.at.ativo{background:var(--pri)}.at.ativo svg{fill:var(--onpri)}
.at img{display:block;width:26px;height:26px;border-radius:50%}
.at.ativo img{box-shadow:0 0 0 2px var(--onpri)}
.at:active{transform:scale(.92)}

/* Agenda: lista compacta (jogo do dia em cima, depois os proximos eventos) */
.agenda{flex:1 1 auto;min-height:0;margin-top:12px;display:flex;flex-direction:column;gap:4px;overflow:hidden}
.evs{display:contents}
.it{flex:none;background:var(--c2);border-radius:6px}
.it.pri{border-top-left-radius:22px;border-top-right-radius:22px}
.it.ult{border-bottom-left-radius:22px;border-bottom-right-radius:22px}
.ev{display:flex;align-items:center;padding:8px 14px 8px 13px;cursor:pointer}
.ev .cor{width:4px;height:32px;border-radius:2px;margin-right:12px;flex:none}
.ev .tx{flex:1;min-width:0}
.ev b{display:block;font-size:16px;font-weight:500;line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ev small{display:block;font-size:13px;line-height:1.3;color:var(--onv);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fx{flex:none;margin-left:10px;font-size:13px;font-weight:600;line-height:1;color:var(--onpric);background:var(--azc);
    border-radius:12px;padding:6px 8px;white-space:nowrap}
.ev.agora{background:var(--azc)}.ev.agora .fx{background:var(--pri);color:var(--onpri)}
.ev.passou{opacity:.5}
.aperta .ev small{display:none}.aperta .ev .cor{height:20px}
.agenda.rola{overflow-y:auto;scrollbar-width:none}.agenda.rola::-webkit-scrollbar{display:none}
.pcl{display:flex;align-items:center;padding:8px 10px 8px 12px}
.pcl .pci{width:44px;height:44px;border-radius:22px;margin-right:12px}
.pcl .tx{flex:1;min-width:0}
.pcl .tx b{display:block;font-size:17px;font-weight:500;line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pcl .tx small{display:block;font-size:13px;line-height:1.3;color:var(--onv);overflow:hidden;text-overflow:ellipsis}
.pcl .tx code{font:11.5px "Roboto Mono",monospace;color:var(--on)}
.pcl .bton{margin-left:10px}
/* previsao dos proximos 7 dias (toca no tempo) */
.prev{display:flex;align-items:center;justify-content:space-between;padding:8px 10px}
.pd{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;text-align:center}
.pdd{font-size:13px;font-weight:600;color:var(--onv)}.pd.hj .pdd{color:var(--pri)}
.pd svg{width:30px;height:30px;margin:4px 0 4px}
.pd b{font-size:16px;font-weight:600;font-feature-settings:"tnum"}
.pd small{font-size:13px;color:var(--onv);font-feature-settings:"tnum"}
.pch{font-size:12px;font-weight:600;color:#8AB4F8;height:14px;margin-top:1px}
.pd{cursor:pointer}.pd.passou{opacity:.4}
.prev.horas{flex-direction:column;align-items:stretch;justify-content:center;cursor:pointer}
.phc{display:flex;align-items:baseline;justify-content:space-between;padding:0 6px 4px;white-space:nowrap}
.phc b{font-size:13px;font-weight:600;color:var(--pri)}.phc span{font-size:12px;color:var(--onv)}
.phl{display:flex}
@media (min-height:321px){body:not(.comjogo) .horas.rod{padding-top:4px;padding-bottom:4px}body:not(.comjogo) .horas.rod .pd svg{width:26px;height:26px;margin:1px 0 0}}
.phr{font-size:12px;line-height:15px;color:var(--onv);text-align:center;margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.comjogo .phr{display:none}
.seg{display:flex;flex:none}
.seg button{height:34px;padding:0 13px;background:var(--c4);color:var(--onv);font-size:14px;font-weight:600}
.seg button:first-child{border-radius:17px 0 0 17px}.seg button:last-child{border-radius:0 17px 17px 0;margin-left:2px}
.seg button.on{background:var(--pri);color:var(--onpri)}
body:not(.comjogo) .prev{flex:1 1 auto}
.comjogo .prev{padding:4px 6px}   /* com jogo: o dia por cima e o icone ao lado da maxima */
.comjogo .pd{display:grid;grid-template-columns:auto auto;justify-content:center;align-items:center;column-gap:1px}
.comjogo .pdd{grid-column:1/3;font-size:12px}.comjogo .pd svg{width:19px;height:19px;margin:1px 0 0}
.comjogo .pd b{font-size:13px}.comjogo .pd small,.comjogo .pch{display:none}
.comjogo .phc{padding-bottom:1px}.comjogo .phc b{font-size:12px}.comjogo .phc span{font-size:11px}

/* sem jogo, o cartao do PC ocupa o espaco todo dos eventos */
body:not(.comjogo) .pcl{flex:1 1 auto;padding:12px 16px 12px 18px}
body:not(.comjogo) .pcl .pci{width:56px;height:56px;border-radius:28px;margin-right:14px}
body:not(.comjogo) .pcl .pci svg{width:28px;height:28px}
body:not(.comjogo) .pcl .tx b{font-size:20px}body:not(.comjogo) .pcl .tx small{font-size:14px;margin-top:2px}
body:not(.comjogo) .pcl .bton{height:46px;padding:0 20px;border-radius:23px;font-size:16px;margin-left:14px}
.msg{padding:11px 16px 12px}
.msg b{display:block;font-size:16px;font-weight:500}
.qmsg{font-size:13px;line-height:1.45;margin-top:4px;color:var(--onv)}
.qmsg code{display:inline-block;background:rgba(255,255,255,.08);border-radius:8px;padding:4px 8px;margin-top:4px;font:12px "Roboto Mono",monospace;color:var(--on)}
.msg.erro{background:var(--errc)}.msg.erro b,.msg.erro .qmsg{color:var(--onerrc)}

/* Jogo do dia (FC Porto / Selecao) */
.jogo{padding:8px 14px 8px}
.jl{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;column-gap:12px}
.je{font-size:16px;font-weight:500;color:var(--onv);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.je.c{text-align:right}.je.nos{color:var(--on);font-weight:600}
.js{font-size:22px;font-weight:700;line-height:1.1;font-feature-settings:"tnum";white-space:nowrap}
.js.hora{font-size:19px;font-weight:600}
.jsub{display:flex;align-items:center;justify-content:center;font-size:13px;color:var(--onv);margin-top:2px;white-space:nowrap;overflow:hidden}
.jvivo{width:7px;height:7px;border-radius:50%;background:var(--vivo);margin-right:6px;flex:none}
.jvivo+b{color:var(--on);font-weight:600}
.jgolo{background:var(--onpric);color:var(--pric);border-radius:7px;padding:0 6px;margin-right:6px;font-weight:700;font-size:12px}
.jogo.golo{background:var(--pric)}.jogo.golo .je,.jogo.golo .jsub,.jogo.golo .jsub b{color:var(--onpric)}

.xb{width:34px;height:34px;border-radius:17px;background:var(--c3);display:flex;align-items:center;justify-content:center;flex:none}
.xb svg{fill:var(--on)}

/* ---------- Direita: calendario do mes, ou o computador / GitHub ---------- */
.palco{min-width:0;min-height:0;display:flex}
.mes,.vista{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;background:var(--c2);border-radius:28px}
.mes{padding:10px 10px 8px}
.vista{padding:10px 12px 14px 20px}
.mcab{display:flex;align-items:center;height:42px;flex:none;padding-left:10px}
#mtit{flex:1;min-width:0;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:20px}
#mtit b{font-weight:500}#mtit span{font-weight:400;color:var(--onv);margin-left:6px}
.aviso{width:28px;height:28px;display:flex;align-items:center;justify-content:center;flex:none}
.aviso:empty{display:none}.aviso svg{fill:var(--warn)}
.nb{width:34px;height:34px;border-radius:17px;background:var(--c3);display:flex;align-items:center;justify-content:center;flex:none;margin-left:4px}
.nb svg{fill:var(--on)}
.nb.lv{background:none;width:30px;margin-left:2px;position:relative}.nb.lv svg{fill:var(--onv)}
#bdef.novo::after{content:"";position:absolute;top:3px;right:2px;width:8px;height:8px;border-radius:4px;background:var(--pri)}   /* ha versao nova */
.gira svg{-webkit-animation:gira 1s linear infinite;animation:gira 1s linear infinite}
@-webkit-keyframes gira{to{-webkit-transform:rotate(360deg)}}@keyframes gira{to{transform:rotate(360deg)}}
.sem{display:flex;flex:none;margin:4px 0 2px}
.sem span{flex:1;text-align:center;font-size:12px;font-weight:600;color:var(--onv)}
#grelha{flex:1;min-height:0;display:flex;flex-direction:column}
.sl{flex:1;min-height:0;display:flex}
.dd{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.n{width:34px;height:34px;line-height:34px;border-radius:50%;text-align:center;font-size:15px;font-feature-settings:"tnum"}
.fora .n{color:var(--out);opacity:.6}.fora .pts{opacity:.45}
.sel .n{background:var(--secc);color:var(--onsecc);font-weight:600}
.hoje .n{background:var(--pri);color:var(--onpri);font-weight:700}
.pts{display:flex;height:5px;margin-top:2px}
.pts i{width:5px;height:5px;border-radius:50%;margin:0 1.5px}

.vcab{flex:none;display:flex;align-items:center;height:42px}
.vt{font-size:20px;font-weight:500;white-space:nowrap}
.vl{flex:1;min-width:0;text-align:right;font-size:13px;color:var(--onv);margin:0 10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vcorpo{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;padding-right:8px}

/* Computador */
.pc{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding-bottom:6px}
.pci{width:76px;height:76px;border-radius:38px;background:var(--c3);display:flex;align-items:center;justify-content:center;flex:none}
.pci svg{fill:var(--onv)}
.pci.lig{background:var(--pri)}.pci.lig svg{fill:var(--onpri)}
.pci.anda{background:var(--pric);-webkit-animation:pulsa 1.6s ease-in-out infinite;animation:pulsa 1.6s ease-in-out infinite}
.pci.anda svg{fill:var(--onpric)}
@-webkit-keyframes pulsa{50%{opacity:.45}}@keyframes pulsa{50%{opacity:.45}}
.pce{font-size:24px;font-weight:500;margin-top:14px}
.pcs{font-size:14px;color:var(--onv);margin-top:4px}
.pc .qmsg{max-width:290px;margin-top:10px}
.ligar{flex:none;display:flex;align-items:center;height:48px;padding:0 24px 0 18px;border-radius:24px;background:var(--pri);margin-top:16px;
       color:var(--onpri);font-size:16px;font-weight:600;transition:transform .1s}
.ligar svg{fill:var(--onpri);margin-right:8px}.ligar:active{transform:scale(.94)}

/* GitHub: colunas = semanas, linhas = dias (segunda em cima) */
.ghw{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center}
.ghc{margin:0 auto}
.ghm{position:relative;height:17px;font-size:12px;color:var(--onv)}
.ghm span{position:absolute;top:0;white-space:nowrap}
.ghg{display:grid;grid-auto-flow:column;gap:4px;justify-content:start}
.ghg i{border-radius:3px;background:var(--c3)}
.ghg .l1{background:#0F3563}.ghg .l2{background:#1E5BB5}.ghg .l3{background:#4C8DF6}.ghg .l4{background:#A8C7FA}
.ghg .vz{background:transparent}.ghg .hj{box-shadow:0 0 0 1.5px var(--on)}
.ghst{display:flex;margin-top:14px}
.ghst div{flex:1;min-width:0;background:var(--c3);border-radius:16px;padding:8px 12px 8px;margin-right:6px}
.ghst div:last-child{margin-right:0}
.ghst b{display:block;font-size:20px;font-weight:600;font-feature-settings:"tnum"}
.ghst small{display:block;font-size:12px;color:var(--onv);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}

/* Despertadores: lista com interruptores, e o editor (hora + dias) */
.vbt{width:34px;height:34px;border-radius:17px;background:var(--pri);display:flex;align-items:center;justify-content:center;flex:none;margin-right:6px}
.vbt svg{fill:var(--onpri)}
.alista{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;gap:4px;overflow-y:auto;scrollbar-width:none;margin-top:4px}
.alista::-webkit-scrollbar{display:none}
.al{flex:none;display:flex;align-items:center;padding:8px 10px 8px 18px;background:var(--c3);border-radius:6px;cursor:pointer}
.al.pri{border-top-left-radius:20px;border-top-right-radius:20px}.al.ult{border-bottom-left-radius:20px;border-bottom-right-radius:20px}
.alh{flex:1;min-width:0}
.alh b{display:block;font-size:30px;font-weight:500;line-height:1.12;font-feature-settings:"tnum"}
.alh small{display:block;font-size:13px;color:var(--onv);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.al.off .alh b{color:var(--onv)}
.al.son{background:var(--azc);cursor:default}.al.son .alh b{font-size:17px;color:var(--onpric)}
.sw{width:52px;height:32px;border-radius:16px;background:var(--c4);border:2px solid var(--out);position:relative;flex:none;transition:background .15s,border-color .15s}
.sw i{position:absolute;left:6px;top:6px;width:16px;height:16px;border-radius:50%;background:var(--out);transition:left .15s,top .15s,width .15s,height .15s,background .15s}
.sw.on{background:var(--pri);border-color:var(--pri)}.sw.on i{left:22px;top:2px;width:24px;height:24px;background:var(--onpri)}
.btxt{height:38px;padding:0 16px;border-radius:19px;color:var(--pri);font-size:15px;font-weight:600;flex:none}
.bfil{height:40px;padding:0 24px;border-radius:20px;background:var(--pri);color:var(--onpri);font-size:15px;font-weight:600;flex:none}
.alf{flex:1;min-height:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.sel2{display:flex;align-items:center}
.col{display:flex;flex-direction:column;align-items:center}
.st{width:76px;height:30px;border-radius:15px;background:var(--c3);display:flex;align-items:center;justify-content:center;touch-action:none}
.st svg{fill:var(--on);pointer-events:none}.st:active{background:var(--c4)}
.num{font-size:56px;font-weight:500;line-height:1.15;font-feature-settings:"tnum";font-variation-settings:"ROND" 100}
.dp{font-size:46px;color:var(--onv);margin:0 10px 4px}
.afalta{font-size:13px;color:var(--onv);margin-top:6px;white-space:nowrap}
.dias{display:flex;margin-top:12px}
.dia{width:34px;height:34px;border-radius:17px;background:var(--c3);margin:0 4px;font-size:14px;font-weight:600;color:var(--onv)}
.dia.on{background:var(--pri);color:var(--onpri)}
.acoes{display:flex;align-items:center;justify-content:flex-end;align-self:stretch;margin-top:14px}
.acoes .btxt{margin-right:auto}

/* Definicoes: grupos de linhas, como nas definicoes do Pixel */
.defs{flex:1 1 auto;min-height:0;overflow-y:auto;scrollbar-width:none;padding-bottom:4px}
.defs::-webkit-scrollbar{display:none}
.dsec{font-size:13px;font-weight:600;color:var(--pri);margin:16px 0 8px 8px}
.dsec:first-child{margin-top:4px}
.dg{display:flex;flex-direction:column;gap:4px}
.dr{display:flex;align-items:center;min-height:54px;padding:8px 8px 8px 16px;background:var(--c3);border-radius:6px}
.dg .dr:first-child{border-top-left-radius:18px;border-top-right-radius:18px}
.dg .dr:last-child{border-bottom-left-radius:18px;border-bottom-right-radius:18px}
.dr.lk{cursor:pointer}
.dtx{flex:1;min-width:0;margin-right:10px}
.dtx b{display:block;font-size:15px;font-weight:500;line-height:1.25}
.dtx small{display:block;font-size:13px;line-height:1.3;color:var(--onv);margin-top:1px;overflow:hidden;text-overflow:ellipsis}
.dtx code{font:11.5px "Roboto Mono",monospace;color:var(--on)}
.stp{display:flex;align-items:center;flex:none}
.stp button{width:34px;height:34px;border-radius:17px;background:var(--c4);display:flex;align-items:center;justify-content:center;touch-action:none}
.stp button svg{fill:var(--on);pointer-events:none}.stp button:active{background:var(--out)}
.stp span{min-width:62px;text-align:center;font-size:15px;font-weight:600;font-feature-settings:"tnum"}
.din{flex:0 1 150px;min-width:0;height:38px;border:0;border-radius:12px;background:var(--c4);color:var(--on);padding:0 12px;
     font:inherit;font-size:15px;outline:none;-webkit-user-select:text;user-select:text}
.din:focus{box-shadow:inset 0 0 0 2px var(--pri)}
.dmais{display:flex;align-items:center;color:var(--pri);font-weight:600;font-size:15px}
.dmais svg{fill:var(--pri);margin-right:8px}
.chips{display:flex;flex-wrap:wrap;margin:-3px}
.chip{height:32px;padding:0 12px;margin:4px;border-radius:10px;border:1px solid var(--out);font-size:14px;color:var(--onv)}
.chip.on{background:var(--secc);border-color:var(--secc);color:var(--onsecc)}
.vl.erro{color:var(--err,#FFB4AB)}
.bton{height:36px;padding:0 16px;border-radius:18px;background:var(--c4);color:var(--on);font-size:14px;font-weight:600;flex:none;display:flex;align-items:center}
.bton svg{fill:var(--on);margin-right:6px}.bton.pri{background:var(--pri);color:var(--onpri)}.bton.pri svg{fill:var(--onpri)}
.dr.nova{background:var(--azc)}.dr.nova .dtx b{color:var(--onpric)}
.dtx b svg{display:inline-block;vertical-align:-4px;margin-right:10px;fill:var(--onv)}
.ord{display:flex;flex:none;margin-right:10px}
.ord button{width:34px;height:34px;border-radius:17px;background:var(--c4);display:flex;align-items:center;justify-content:center;margin-left:4px}
.ord button svg{fill:var(--on)}

/* Despertador a tocar: ocupa o ecra todo */
.toque{position:fixed;top:0;left:0;right:0;bottom:0;z-index:20;background:#000;display:flex;flex-direction:column;align-items:center;justify-content:center}
.tq-ic{width:72px;height:72px;border-radius:36px;background:var(--pric);display:flex;align-items:center;justify-content:center;
       -webkit-animation:pulsa 1.6s ease-in-out infinite;animation:pulsa 1.6s ease-in-out infinite}
.tq-ic svg{fill:var(--onpric)}
.tq-h{font-size:84px;font-weight:540;line-height:1;margin-top:14px;color:var(--mm);font-variation-settings:"ROND" 100;font-feature-settings:"tnum"}
.tq-s{font-size:17px;color:var(--onv);margin-top:8px}
.tq-b{display:flex;margin-top:24px}
.tq-b button{height:56px;min-width:150px;padding:0 26px;border-radius:28px;font-size:18px;font-weight:600;margin:0 8px}
.tq-adiar{background:var(--c3)}.tq-parar{background:var(--pri);color:var(--onpri)}

/* Assistente de voz: so um icone pequeno no cabecalho da direita, a seguir ao titulo (a resposta e falada) */
.assist{position:fixed;left:50%;bottom:12px;z-index:15;margin-left:-19px}
.as-ic{position:relative;width:38px;height:38px;border-radius:50%;background:var(--pri);
       display:flex;align-items:center;justify-content:center}
.as-ic svg{fill:var(--onpri)}
.assist.ouvir .as-ic{-webkit-animation:onda 1.3s ease-out infinite;animation:onda 1.3s ease-out infinite}
@-webkit-keyframes onda{0%{box-shadow:0 0 0 0 rgba(168,199,250,.55)}100%{box-shadow:0 0 0 14px rgba(168,199,250,0)}}
@keyframes onda{0%{box-shadow:0 0 0 0 rgba(168,199,250,.55)}100%{box-shadow:0 0 0 14px rgba(168,199,250,0)}}
.assist.pensar .as-ic svg{-webkit-animation:pulsa 1s ease-in-out infinite;animation:pulsa 1s ease-in-out infinite}
.assist.pensar .as-ic:after{content:'';position:absolute;top:-8px;left:-8px;right:-8px;bottom:-8px;border-radius:50%;
  border:3px solid transparent;border-top-color:var(--pri);-webkit-animation:roda .9s linear infinite;animation:roda .9s linear infinite}
@-webkit-keyframes roda{to{-webkit-transform:rotate(360deg)}}@keyframes roda{to{transform:rotate(360deg)}}
.as-on{display:none;align-items:center;height:20px}
.as-on i{width:4px;height:100%;margin:0 2px;border-radius:2px;background:var(--onpri);
  -webkit-animation:barra .9s ease-in-out infinite;animation:barra .9s ease-in-out infinite}
.as-on i:nth-child(2){-webkit-animation-delay:-.45s;animation-delay:-.45s}.as-on i:nth-child(3){-webkit-animation-delay:-.2s;animation-delay:-.2s}
.as-on i:nth-child(4){-webkit-animation-delay:-.65s;animation-delay:-.65s}
@-webkit-keyframes barra{0%,100%{-webkit-transform:scaleY(.3)}50%{-webkit-transform:scaleY(1)}}
@keyframes barra{0%,100%{transform:scaleY(.3)}50%{transform:scaleY(1)}}
.assist.falar .as-ic svg{display:none}.assist.falar .as-on{display:flex}
.assist.erro .as-ic{background:var(--errc)}.assist.erro .as-ic svg{fill:var(--onerrc)}
.assist.espera .as-ic{background:var(--c3)}.assist.espera .as-ic svg{fill:var(--onv);-webkit-animation:pulsa 2.4s ease-in-out infinite;animation:pulsa 2.4s ease-in-out infinite}
/* so se o telemovel nao conseguir falar: a resposta aparece escrita por cima do icone */
.as-tx{display:none}
.assist.txt .as-tx{display:block;position:fixed;left:16px;right:16px;bottom:14px;padding:12px 18px;background:var(--c3);
  border-radius:24px;box-shadow:0 8px 28px rgba(0,0,0,.65)}
.as-q{font-size:14px;line-height:1.3;color:var(--onv);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.as-q:empty{display:none}
.as-r{font-size:19px;font-weight:500;line-height:1.3;margin-top:2px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical}

/* ---------- Modo descanso (painel sem ligacao): so a hora e o dia ---------- */
.descanso #app{grid-template-columns:1fr}
.descanso .palco,.descanso .agenda,.descanso .atalhos,.descanso .clima,.descanso .assist{display:none!important}
.descanso .topo{display:flex!important}
.descanso .esq{justify-content:center;align-items:center}
.descanso .lado{flex:none;justify-content:center;margin-left:30px}
.descanso #dsem{font-size:34px}.descanso #ddia{font-size:24px;margin-top:6px}

@media (max-height:320px){
  .lado{margin-left:14px;padding-top:2px}.tempo{font-size:21px}.tempo svg{width:26px;height:26px}.clima{margin-top:8px}.prox{font-size:15px}
  #dsem{font-size:19px}#ddia{font-size:15px}.at{height:34px;width:42px}.at img{width:22px;height:22px}
  .vbt{width:30px;height:30px}.alh b{font-size:24px}.al{padding:4px 10px 4px 16px}
  .st{height:24px}.num{font-size:44px}.dp{font-size:36px}.afalta{margin-top:4px}.dias{margin-top:8px}.dia{width:30px;height:30px}
  .acoes{margin-top:8px}.bfil{height:36px}.btxt{height:34px}
  .dr{min-height:48px;padding:4px 8px 4px 14px}.stp button{width:30px;height:30px}.din{height:34px}
  .tq-ic{width:56px;height:56px}.tq-h{font-size:66px;margin-top:10px}.tq-b{margin-top:18px}.tq-b button{height:48px}
  .agenda{margin-top:8px}
  .ev{padding:4px 12px 4px 12px}.ev b{font-size:15px}.ev small{font-size:12px}.ev .cor{height:28px}.fx{font-size:12px;padding:4px 8px}
  .msg{padding:8px 14px 8px}
  .pd svg{width:22px;height:22px;margin:2px 0 1px}.pd b{font-size:14px}.pd small{font-size:12px}.pch{font-size:11px;height:12px;margin-top:0}
  .pdd{font-size:12px}body:not(.comjogo) .prev{padding:4px 8px}
  .phc{padding-bottom:0}.phc b{font-size:12px}.phc span{font-size:11px}.comjogo .phc{display:none}.phr{display:none}
  .pcl{padding:4px 8px 4px 10px}.pcl .pci{width:36px;height:36px;margin-right:10px}.pcl .tx b{font-size:15px}.pcl .tx small{font-size:12px}
  .pcl .bton{height:32px;padding:0 12px}
  body:not(.comjogo) .pcl .pci{width:48px;height:48px}body:not(.comjogo) .pcl .tx b{font-size:18px}body:not(.comjogo) .pcl .bton{height:40px}
  .jogo{padding:4px 12px 6px}.je{font-size:15px}.js{font-size:19px}.js.hora{font-size:16px}.jsub{font-size:12px;margin-top:1px}
  .n{width:28px;height:28px;line-height:28px;font-size:14px}.pts{height:4px}.pts i{width:4px;height:4px}
  .mcab,.vcab{height:36px}.nb,.xb{width:30px;height:30px}
  .pci{width:58px;height:58px}.pce{font-size:20px;margin-top:10px}.ligar{height:42px;margin-top:12px}
  .ghst{margin-top:10px}.ghst div{padding:6px 10px 8px}.ghst b{font-size:17px}
  .assist{margin-left:-16px}.as-ic{width:32px;height:32px}.as-ic svg{width:20px;height:20px}.as-on{height:16px}.as-on i{width:3px}
  .assist.txt .as-tx{padding:8px 16px}.as-r{font-size:17px;-webkit-line-clamp:2}
}
@media (orientation:portrait){
  body{overflow:auto}
  #app{position:static;display:block;height:auto}
  .esq{margin-bottom:14px}.agenda{flex:none}.palco{height:420px}
}
</style></head><body class="descanso">
<div id="app">
  <section class="esq">
    <div class="topo">
      <div id="relogio" class="relogio" title="Toca para ecrã inteiro"><div id="hh">--</div><div id="mm">--</div></div>
      <div class="lado">
        <div class="info"><div class="dt"><div id="dsem">&nbsp;</div><div id="ddia">&nbsp;</div></div>
          <div class="clima"><div id="tempo" class="tempo v"></div><div id="prox" class="prox v"></div></div></div>
        <div class="atalhos">
          <button id="bpc" class="at" aria-label="Computador"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M21 2H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h7v2H8v2h8v-2h-2v-2h7c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H3V4h18v12z"/></svg></button>
          <button id="bgh" class="at" aria-label="GitHub"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M16.9 11a5 5 0 0 0-9.8 0H2v2h5.1a5 5 0 0 0 9.8 0H22v-2h-5.1zM12 15c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3z"/></svg></button>
          <button id="bal" class="at" aria-label="Despertadores"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M22 5.72 17.4 1.86l-1.29 1.53 4.6 3.86L22 5.72zM7.88 3.39 6.6 1.86 2 5.71l1.29 1.53 4.59-3.85zM12.5 8H11v6l4.75 2.85.75-1.23-4-2.37V8zM12 4c-4.97 0-9 4.03-9 9s4.02 9 9 9a9 9 0 0 0 0-18zm0 16c-3.87 0-7-3.13-7-7s3.13-7 7-7 7 3.13 7 7-3.13 7-7 7z"/></svg></button>
        </div>
      </div>
    </div>
    <div id="agenda" class="agenda"><section id="jogo" class="it jogo v"></section><div id="evs" class="evs"></div></div>
  </section>

  <section class="palco">
    <div id="mesq" class="mes">
      <div class="mcab"><button id="mtit">&nbsp;</button><span id="est" class="aviso"></span>
        <button id="bdef" class="nb lv" aria-label="Definições"><svg width="20" height="20" viewBox="0 0 24 24"><path d="M19.14 12.94c.04-.3.06-.61.06-.94 0-.32-.02-.64-.07-.94l2.03-1.58a.49.49 0 0 0 .12-.61l-1.92-3.32a.488.488 0 0 0-.59-.22l-2.39.96c-.5-.38-1.03-.7-1.62-.94l-.36-2.54a.484.484 0 0 0-.48-.41h-3.84c-.24 0-.43.17-.47.41l-.36 2.54c-.59.24-1.13.57-1.62.94l-2.39-.96c-.22-.08-.47 0-.59.22L2.74 8.87c-.12.21-.08.47.12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 1.58a.49.49 0 0 0-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.47-.41l.36-2.54c.59-.24 1.13-.56 1.62-.94l2.39.96c.22.08.47 0 .59-.22l1.92-3.32c.12-.22.07-.47-.12-.61l-2.01-1.58zM12 15.6c-1.98 0-3.6-1.62-3.6-3.6s1.62-3.6 3.6-3.6 3.6 1.62 3.6 3.6-1.62 3.6-3.6 3.6z"/></svg></button>
        <button id="ant" class="nb" aria-label="Mês anterior"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M15.4 7.4 14 6l-6 6 6 6 1.4-1.4L10.8 12z"/></svg></button>
        <button id="seg" class="nb" aria-label="Mês seguinte"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M10 6 8.6 7.4 13.2 12l-4.6 4.6L10 18l6-6z"/></svg></button></div>
      <div class="sem"><span>S</span><span>T</span><span>Q</span><span>Q</span><span>S</span><span>S</span><span>D</span></div>
      <div id="grelha"></div>
    </div>
    <div id="vista" class="vista v"></div>
  </section>
</div>
<div id="toque" class="toque v">
  <div class="tq-ic"><svg width="38" height="38" viewBox="0 0 24 24"><path d="M22 5.72 17.4 1.86l-1.29 1.53 4.6 3.86L22 5.72zM7.88 3.39 6.6 1.86 2 5.71l1.29 1.53 4.59-3.85zM12.5 8H11v6l4.75 2.85.75-1.23-4-2.37V8zM12 4c-4.97 0-9 4.03-9 9s4.02 9 9 9a9 9 0 0 0 0-18zm0 16c-3.87 0-7-3.13-7-7s3.13-7 7-7 7 3.13 7 7-3.13 7-7 7z"/></svg></div>
  <div id="tqh" class="tq-h">--:--</div><div id="tqs" class="tq-s">Despertador</div>
  <div class="tq-b"><button id="tqa" class="tq-adiar">Adiar</button><button id="tqp" class="tq-parar">Parar</button></div>
</div>
<div id="assist" class="assist v" role="status" aria-live="polite"><div class="as-ic"><svg width="26" height="26" viewBox="0 0 24 24"><path d="M12 14c1.66 0 2.99-1.34 2.99-3L15 5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm5.3-3c0 3-2.54 5.1-5.3 5.1S6.7 14 6.7 11H5c0 3.41 2.72 6.23 6 6.72V21h2v-3.28c3.28-.48 6-3.3 6-6.72h-1.7z"/></svg><span class="as-on"><i></i><i></i><i></i><i></i></span></div>
  <div class="as-tx"><div id="asq" class="as-q"></div><div id="asr" class="as-r"></div></div>
</div>

<script>
'use strict';
/* ================= utilitarios ================= */
var $=function(s){return document.querySelector(s)};
var esc=function(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})};
var p2=function(n){return ('0'+n).slice(-2)};
var DS=['Domingo','Segunda','Terça','Quarta','Quinta','Sexta','Sábado'],DC=['dom','seg','ter','qua','qui','sex','sáb'];
var MS=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
var ML=['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'];
/* ================= lingua (Definicoes -> Lingua). Os textos estao escritos em portugues; em ingles troca-os aqui ================= */
var L=__LINGUA__;
var EN={'Hoje':'Today','Amanhã':'Tomorrow','Ontem':'Yesterday','a começar':'starting','a terminar':'ending','em ':'in ',
 'Agora · até ':'Now · until ','Até ':'Until ','Todo o dia':'All day','Desde as ':'Since ','visto às ':'seen at ',
 ' · visto às ':' · seen at ','daqui a ':'in ','amanhã':'tomorrow','toca ':'rings ','agora':'now',
 'Sem eventos':'No events','Liga o Google Calendar':'Connect Google Calendar',
 'No Termux: <code>python painel.py --calendario</code>':'In Termux: <code>python painel.py --calendario</code>',
 'Calendário indisponível':'Calendar unavailable','A ler o calendário…':'Reading the calendar…','Agenda livre':'Nothing scheduled',
 'Nada marcado nos próximos meses':'Nothing in the coming months','Sem previsão':'No forecast',
 'Ainda não há previsão para os próximos dias.':'There is no forecast for the coming days yet.','‹ 7 dias':'‹ 7 days',
 'Não consegui ligar':'Couldn’t turn it on','A ligar…':'Turning on…','Pode demorar até um minuto':'It can take up to a minute',
 'Ligado':'On','Desligado':'Off','A procurar…':'Searching…','Sem rede':'No network',
 'Não consigo ver o PC na rede':'Can’t see the PC on the network','Ligar':'Turn on','Erro desconhecido':'Unknown error',
 'Para o ligares daqui: <code>python painel.py --ligar &lt;MAC&gt;</code>':'To turn it on from here: <code>python painel.py --ligar &lt;MAC&gt;</code>',
 'Hoje, hora por confirmar':'Today, time TBC','Terminou':'Full time','GOLO':'GOAL',
 'no último ano':'in the last year','dia seguido':'day in a row','dias seguidos':'days in a row','esta semana':'this week',
 'Falta o utilizador':'Username missing','No Termux corre':'In Termux run','Não consegui ler o GitHub':'Couldn’t read GitHub',
 'A carregar o GitHub…':'Loading GitHub…',' contribuição':' contribution',' contribuições':' contributions','Nenhuma contribuição':'No contributions',
 'Uma vez':'Once','Todos os dias':'Every day','Dias úteis':'Weekdays','Fim de semana':'Weekends','Despertadores':'Alarms',
 'Sem despertadores':'No alarms','Toca em + para criar um':'Tap + to create one','Para tocar som, no Termux: ':'For sound, in Termux: ',
 'Editar':'Edit','Novo despertador':'New alarm','Apagar':'Delete','Guardar':'Save','Cancelar':'Cancel',
 'Sem ligação ao painel':'No connection to the dashboard','Despertador das ':'Alarm · ','Adiar ':'Snooze ','Adiar':'Snooze',
 'Despertador':'Alarm','Parar':'Stop','Adiado · toca às ':'Snoozed · rings at ',
 'Definições':'Settings','A carregar…':'Loading…','Painel':'Dashboard','Atualizar os dados':'Refresh data',
 'Calendário, tempo e GitHub':'Calendar, weather and GitHub','Agora':'Now','Repositório':'Repository',
 'No GitHub, onde procurar versões novas':'On GitHub, where to look for new versions','utilizador/nome':'user/name',
 'Versão instalada':'Installed version','Atualizações':'Updates',
 'Escreve o repositório em baixo para o painel ver se há versões novas':'Enter the repository below so the dashboard can check for new versions',
 'A atualizar…':'Updating…','O painel reinicia-se sozinho dentro de segundos':'The dashboard restarts by itself in a few seconds',
 'Há uma versão nova':'A new version is available','Atualizar':'Update','Não consegui ver se há versões novas':'Couldn’t check for new versions',
 'Tentar':'Retry','Tens a versão mais recente':'You’re up to date','Pelo GitHub':'From GitHub','Procurar':'Check',
 'Botões':'Buttons','Escondido':'Hidden','Computador':'Computer','Ecrã':'Screen','Apagar à noite':'Off at night',
 'Se o PC estiver desligado':'While the PC is off','Das':'From','Até às':'Until','Apagar de dia':'Off during the day',
 'Esperar':'Wait','Depois de o PC desligar':'After the PC turns off','Brilho':'Brightness','Automático de dia':'Automatic during the day',
 'Brilho de dia':'Daytime brightness','Baixar ao fim do dia':'Lower in the evening',
 'Desce aos poucos até ao brilho da noite':'Fades gradually to the night brightness','A partir das':'Starting at',
 'Brilho da noite':'Night brightness','Demora a descer':'Fade time','Placa de rede':'Network card','MAC, para o ligar':'MAC, to turn it on',
 'Verificar a cada':'Check every','Tempo':'Weather','Localidade':'Location','Ex.: Porto':'E.g. Porto','Atualizar a cada':'Refresh every',
 'Calendário':'Calendar','Calendário ':'Calendar ','Juntar outro':'Add another','Ligar o Google Calendar':'Connect Google Calendar',
 'O endereço é secreto: ':'The address is secret: ','Meses que se podem ver':'Months you can browse','Ler a cada':'Read every',
 'Utilizador':'User','sim':'yes','não':'no','Futebol':'Football',' competição':' competition',' competições':' competitions',
 'Juntar equipa':'Add team','Em jogo, ver a cada':'During a match, check every','Calar ao fim de':'Silence after','Equipa':'Team',
 'Nova equipa':'New team','Nome':'Name','Número na ESPN':'ESPN number','No endereço da equipa (…/id/437/…)':'In the team’s address (…/id/437/…)',
 'Competições':'Competitions','Ex.: Benfica':'E.g. Benfica','Ex.: 437':'E.g. 437','Guardado':'Saved','A guardar…':'Saving…',
 'Não consegui guardar':'Couldn’t save','Atualizado':'Refreshed','o_teu_utilizador':'your_username','Língua':'Language',
 'Proteção do ecrã':'Screen protection','Mexe tudo 1 ou 2 píxeis de vez em quando':'Shifts everything 1–2 pixels now and then',
 'No Termux: <code>python painel.py ':'In Termux: <code>python painel.py ','Sem ligação ao Google: ':'No connection to Google: ',
 'Nascer e pôr do sol':'Sunrise and sunset','A ouvir…':'Listening…','A ouvir (sem internet)…':'Listening (offline)…',
 'Este navegador não reconhece voz.':'This browser can\'t recognise speech.','Sem internet para perceber o pedido.':'No internet to understand the request.',
 'O microfone não está autorizado: no Chrome, toca no cadeado ao lado do endereço e permite o microfone.':'The microphone is not allowed: in Chrome, tap the lock next to the address and allow the microphone.',
 'Não consegui ouvir':'Couldn\'t listen','Não ouvi nada.':'I didn\'t hear anything.',
 'Diz o pedido…':'Say your request…','A perceber…':'Understanding…','Não ouvi o pedido.':'I didn\'t hear the request.',
 'Não consegui perceber: ':'Couldn\'t understand: ','Para perceber melhor, no Termux: ':'To understand better, in Termux: ',
 'Não ouvi nada: o microfone não está a dar som.':'I didn\'t hear anything: the microphone is giving no sound.',
 'Não percebi. Fala um pouco mais perto e devagar.':'I didn\'t understand. Speak a little closer and slower.',
 'Não ouvi nada. A partir de agora uso o reconhecimento do telemóvel: diz «{n}» outra vez.':'I didn\'t hear anything. From now on I\'ll use the phone\'s own recogniser: say «{n}» again.','Não consegui ligar o microfone.':'Couldn\'t turn on the microphone.',
 'Falta instalar, no Termux: ':'Not installed yet. In Termux: ','Desligado: o microfone não está a ouvir.':'Off: the microphone is not listening.','A preparar… (da primeira vez demora um pouco)':'Getting ready… (the first time takes a while)',
 'A ouvir. Diz «{n}» e faz o pedido.':'Listening. Say «{n}» and make your request (in Portuguese).',
 'A palavra para o chamar':'The word that wakes it up','Voz':'Voice','Ouvir':'Listen','Mudar':'Change',
 'Velocidade':'Speed','Tom':'Pitch','Normal':'Normal','Mais grave ou mais agudo':'Lower or higher',
 'Para outras vozes: Definições do Android → Saída de texto para voz':'For other voices: Android Settings → Text-to-speech output',
 'Voz do Android':'Android voice','Chamo-me {n}. É assim que eu falo.':'Chamo-me {n}. É assim que eu falo.','Toca no ecrã uma vez para eu começar a ouvir.':'Tap the screen once so I can start listening.',
 'Não está a funcionar: ':'Not working: ','A começar…':'Starting…','não consegui carregar o reconhecedor':'couldn\'t load the recogniser',
 'o modelo demorou demasiado a carregar':'the model took too long to load','o modelo não carregou':'the model didn\'t load',
 'este navegador não deixa usar o microfone':'this browser doesn\'t allow the microphone','sem autorização para usar o microfone':'no permission to use the microphone',
 'Assistente':'Assistant','Assistente de voz':'Voice assistant','Vento até ':'Wind up to ','Sol ':'Sun ','Vento ':'Wind ',
 /* mensagens do servidor */
 'Hora inválida.':'Invalid time.','Endereço físico inválido (ex.: AA:BB:CC:DD:EE:FF).':'Invalid physical address (e.g. AA:BB:CC:DD:EE:FF).',
 'Isso não parece um utilizador do GitHub.':'That doesn’t look like a GitHub user.','Escreve o repositório assim: utilizador/nome':'Write the repository like this: user/name',
 'Lista de botões inválida.':'Invalid button list.','Cada equipa precisa de um nome e do número da ESPN.':'Each team needs a name and its ESPN number.',
 'No máximo 6 equipas.':'At most 6 teams.','Valor inválido.':'Invalid value.','Já tens 20 despertadores.':'You already have 20 alarms.',
 'Não encontrei essa localidade. Experimenta outro nome.':'Couldn’t find that place. Try another name.',
 'Só se pode mudar no próprio telemóvel.':'Can only be changed on the phone itself.','Hora inválida':'Invalid time'};
function tr(s){if(L!=='en'||s==null)return s;if(EN[s]!=null)return EN[s];
  var PRE='Escolhe pelo menos uma competição para ';if(s.indexOf(PRE)===0)return 'Choose at least one competition for '+s.slice(PRE.length);
  return s;}
function dataLonga(d){return L==='en'?d.getDate()+' '+ML[d.getMonth()]:d.getDate()+' de '+ML[d.getMonth()];}
if(L==='en'){DS=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];DC=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
  MS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  ML=['January','February','March','April','May','June','July','August','September','October','November','December'];
  document.documentElement.lang='en';}
function d0(d){return new Date(d.getFullYear(),d.getMonth(),d.getDate());}
function mais(d,n){return new Date(d.getFullYear(),d.getMonth(),d.getDate()+n);}
function inicioMes(d){return new Date(d.getFullYear(),d.getMonth(),1);}
function dloc(s){var p=s.split('-');return new Date(+p[0],+p[1]-1,+p[2]);}
function chave(d){return d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate());}
function hm(d){return p2(d.getHours())+':'+p2(d.getMinutes());}
function difDias(a,b){return Math.round((d0(a)-d0(b))/864e5);}
function rotulo(d){var x=difDias(d,new Date());if(x===0)return tr('Hoje');if(x===1)return tr('Amanhã');
  return DS[d.getDay()]+', '+d.getDate()+' '+MS[d.getMonth()];}
function rotuloDia(d){var x=difDias(d,new Date());if(x===0)return tr('Hoje');if(x===1)return tr('Amanhã');if(x===-1)return tr('Ontem');
  return DS[d.getDay()]+', '+dataLonga(d);}
function falta(ms){var m=Math.round(ms/6e4);return m<1?tr('a começar'):(m<60?m+' min':Math.floor(m/60)+' h');}
function mostra(el,sim){el.classList.toggle('v',!sim);}
function paisagem(){return innerWidth>=innerHeight;}

/* estado da pagina */
var S={ver:__VERSAO__,rev:-1,evs:[],idx:{},cal:null,mes:null,sel:null,vista:null,toque:0,falhas:0,ecra:undefined,
       min:'',dia:'',pc:'',pcp:null,tempo:'',gh:null,grev:-1,ghDias:[],ghDica:0,ghFoto:undefined,fut:null,
       al:null,alK:'',alEd:null,alT:0,def:null,defEq:null,botoes:['pc','github','alarme']};
/* sel: dia escolhido no calendario (a lista do dia fica a esquerda) | vista: 'pc' ou 'github' (no lugar do mes) */

/* ================= icones ================= */
function svg(w,p){return '<svg width="'+w+'" height="'+w+'" viewBox="0 0 24 24"><path d="'+p+'"/></svg>';}
var P_PC='M21 2H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h7v2H8v2h8v-2h-2v-2h7c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H3V4h18v12z';
var ICO_LIGAR=svg(20,'M13 3h-2v10h2V3zm4.83 2.17-1.42 1.42C17.99 7.86 19 9.81 19 12c0 3.87-3.13 7-7 7s-7-3.13-7-7c0-2.19 1.01-4.14 2.58-5.42L6.17 5.17C4.23 6.82 3 9.26 3 12c0 4.97 4.03 9 9 9s9-4.03 9-9c0-2.74-1.23-5.18-3.17-6.83z');
var P_AL='M22 5.72 17.4 1.86l-1.29 1.53 4.6 3.86L22 5.72zM7.88 3.39 6.6 1.86 2 5.71l1.29 1.53 4.59-3.85zM12.5 8H11v6l4.75 2.85.75-1.23-4-2.37V8zM12 4c-4.97 0-9 4.03-9 9s4.02 9 9 9a9 9 0 0 0 0-18zm0 16c-3.87 0-7-3.13-7-7s3.13-7 7-7 7 3.13 7 7-3.13 7-7 7z';
var ICO_MAIS=svg(22,'M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z');
var ICO_CIMA=svg(24,'M12 8l-6 6 1.41 1.41L12 10.83l4.59 4.58L18 14z'),ICO_BAIXO=svg(24,'M16.59 8.59 12 13.17 7.41 8.59 6 10l6 6 6-6z');
var ICO_X=svg(18,'M19 6.4 17.6 5 12 10.6 6.4 5 5 6.4 10.6 12 5 17.6 6.4 19 12 13.4 17.6 19 19 17.6 13.4 12z');
var ICO_NUVEM=svg(20,'M19.35 10.04A7.49 7.49 0 0 0 12 4c-1.48 0-2.85.43-4.01 1.17l1.46 1.46a5.497 5.497 0 0 1 8.05 4.87v.5H19a3 3 0 0 1 1.33 5.69l1.46 1.46A4.983 4.983 0 0 0 19.35 10.04zM3 5.27l2.75 2.74C2.56 8.15 0 10.77 0 14c0 3.31 2.69 6 6 6h11.73l2 2L21 20.73 4.27 4 3 5.27zM7.73 10l8 8H6c-2.21 0-4-1.79-4-4s1.79-4 4-4h1.73z');
/* icones do tempo, simples e coloridos como os do Pixel */
var CSOL='#FDD663',CNUV='#E3E3E3';
function g(t,x){return '<g transform="'+t+'">'+x+'</g>';}
var SOL='<circle cx="12" cy="12" r="4.6" fill="'+CSOL+'"/><path d="M12 2.6v2.1M12 19.3v2.1M2.6 12h2.1M19.3 12h2.1M5.4 5.4l1.5 1.5M17.1 17.1l1.5 1.5M5.4 18.6l1.5-1.5M17.1 6.9l1.5-1.5" stroke="'+CSOL+'" stroke-width="1.9" stroke-linecap="round"/>';
var LUA='<path fill="'+CNUV+'" d="M13.5 3.2a8.8 8.8 0 1 0 7.3 13.7A7.2 7.2 0 0 1 13.5 3.2z"/>';
function nuvem(c){return '<path fill="'+(c||CNUV)+'" d="M7 19.5a4.5 4.5 0 0 1-.9-8.91 6.2 6.2 0 0 1 11.83-1.07A5 5 0 0 1 17.5 19.5z"/>';}
function iconeTempo(c,dia){var x,cima=g('translate(0 -3.5)',nuvem());
  if(c===0)x=dia?SOL:LUA;
  else if(c<=2)x=g('translate(.5 .5) scale(.62)',dia?SOL:LUA)+g('translate(3.4 4.2) scale(.86)',nuvem());
  else if(c===3)x=g('translate(-1.5 -2.5) scale(.8)',nuvem('#8F8F8F'))+g('translate(3 3.2) scale(.86)',nuvem());
  else if(c===45||c===48)x='<path d="M4 8h16M3 12h18M5 16h14" stroke="'+CNUV+'" stroke-width="2" stroke-linecap="round"/>';
  else if(c>=95)x=cima+'<path fill="'+CSOL+'" d="M12.6 15.2 9.6 19.6h2.4l-1 3.6 3.6-5h-2.4l1.1-3z"/>';
  else if((c>=71&&c<=77)||c===85||c===86)x=cima+'<g fill="#fff"><circle cx="8" cy="19.4" r="1.3"/><circle cx="12" cy="21" r="1.3"/><circle cx="16" cy="19.4" r="1.3"/></g>';
  else x=cima+'<path d="M8.2 18.6l-1 2.6M12.2 18.6l-1 2.6M16.2 18.6l-1 2.6" stroke="#8AB4F8" stroke-width="2" stroke-linecap="round"/>';
  return '<svg viewBox="0 0 24 24">'+x+'</svg>';}

/* ================= relogio ================= */
function emDescanso(){return document.body.classList.contains('descanso');}
function ajustarRelogio(){   /* o maior tamanho que deixa espaco para a agenda (mede o texto em vez de adivinhar) */
  var W=innerWidth,H=innerHeight,R=$('#relogio'),fs,max,w,baixo=H<=320;
  if(emDescanso())fs=Math.min((H-60)/1.64,W*0.3);
  else if(!paisagem())fs=Math.min(150,W*0.36);
  else fs=(H-28-(baixo?9:12)-(baixo?96:108))/1.64;
  R.style.fontSize=fs+'px';
  var nb=S.botoes.length,lb=16+Math.max(baixo?140:150,nb*(baixo?48:52)-6);   /* largura do lado: data, tempo e botoes */
  if(!emDescanso()&&paisagem()){max=$('.esq').clientWidth-lb;w=R.offsetWidth;
    if(w>max)R.style.fontSize=Math.max(40,fs*max/w)+'px';}
  desenharAgenda();}
function modoDescanso(sim){if(sim===emDescanso())return;document.body.classList.toggle('descanso',sim);ajustarRelogio();}
function relogio(){var d=new Date(),h=hm(d);
  var preso=(S.vista==='pc'&&S.pcp&&S.pcp.a_ligar)||(document.activeElement&&document.activeElement.tagName==='INPUT');
  /* enquanto o PC liga, ou enquanto escreves numa definicao, a vista fica aberta */
  if(S.toque&&Date.now()-S.toque>60000&&!preso){S.toque=0;  /* 1 minuto sem toques: volta ao inicio */
    if(S.sel||S.vista||(S.mes&&+S.mes!==+inicioMes(d))){voltar();}}
  if(h===S.min)return;
  S.min=h;deslocar();$('#hh').textContent=p2(d.getHours());$('#mm').textContent=p2(d.getMinutes());$('#tqh').textContent=h;
  var k=chave(d);
  if(k!==S.dia){S.dia=k;$('#dsem').textContent=DS[d.getDay()];$('#ddia').textContent=dataLonga(d);
    S.mes=null;desenharMes();}
  desenharAgenda();if(S.vista==='alarme'&&!S.alEd)desenharVista();}

/* ================= protecao do ecra: o conteudo muda 1 ou 2 pixeis de 3 em 3 minutos ================= */
var DESL=[[0,0],[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1],[2,0],[2,2],[0,2],[-2,2],[-2,0],[-2,-2],[0,-2],[2,-2]];
function deslocar(){var p=S.protecao===false?[0,0]:DESL[Math.floor(Date.now()/18e4)%DESL.length],k=p.join();
  if(k===S.desl)return;S.desl=k;$('#app').style.transform=k==='0,0'?'':'translate('+p[0]+'px,'+p[1]+'px)';}

/* ================= tempo ================= */
function desenharTempo(t){var k=JSON.stringify(t||null);if(k===S.tempo)return;S.tempo=k;S.tempoD=t||null;
  var el=$('#tempo');mostra(el,!!t);if(S.vista==='tempo')desenharAgenda();
  if(t){el.innerHTML=iconeTempo(t.codigo,t.dia)+Math.round(t.temp)+'°';el.title=t.desc||'';}
  ajustarRelogio();}

/* ================= PC ================= */
function pcLigado(p){return !!(p&&p.ligado===true);}
function desenharPC(p){var k=JSON.stringify(p);if(k===S.pc)return;
  if(S.pcp&&S.pcp.a_ligar&&pcLigado(p)&&S.vista==='pc')S.toque=Date.now();   /* acabou de ligar: deixa ver mais 1 min */
  S.pc=k;S.pcp=p;if(S.vista==='pc')desenharAgenda();}
function linhaHoras(x,i){var d=dloc(x.d),agora=new Date(),h='',hoje=i===0;   /* algumas horas do dia escolhido */
  var nome=i===0?tr('Hoje'):(i===1?tr('Amanhã'):DS[d.getDay()]+', '+d.getDate()+' '+MS[d.getMonth()]);
  x.horas.forEach(function(y){var passou=hoje&&y.h+3<=agora.getHours();
    h+='<div class="pd'+(passou?' passou':'')+'"><span class="pdd">'+p2(y.h)+(L==='en'?':00':'h')+'</span>'+iconeTempo(y.cod,y.dia)
      +'<b>'+y.t+'°</b><span class="pch">'+(y.chuva!=null&&y.chuva>=20?y.chuva+'%':'')+'</span></div>';});
  var r=rodapeDia(x);
  return '<div class="it prev horas'+(r?' rod':'')+'" data-prevvolta="1"><div class="phc"><b>'+esc(nome)+' · '+x.max+'° / '+x.min+'°</b>'
    +'<span>'+tr('‹ 7 dias')+'</span></div><div class="phl">'+h+'</div>'+r+'</div>';}
function rodapeDia(x){var p=[];   /* nascer e por do sol, UV e vento (vem no mesmo pedido do tempo) */
  if(x.sol&&x.sol[0]&&x.sol[1])p.push(tr('Sol ')+x.sol[0]+' – '+x.sol[1]);
  if(x.uv!=null)p.push('UV '+x.uv);if(x.vento!=null)p.push(tr('Vento ')+x.vento+' km/h');
  return p.length?'<div class="phr">'+p.join(' · ')+'</div>':'';}
function linhaPrevisao(){var t=S.tempoD||{},ds=t.dias||[],h='';   /* no lugar dos proximos eventos (volta a tocar no tempo, ou espera 1 min) */
  if(!ds.length)return msgLinha('',tr('Sem previsão'),tr('Ainda não há previsão para os próximos dias.'));
  if(S.prevDia!=null&&ds[S.prevDia]&&(ds[S.prevDia].horas||[]).length)return linhaHoras(ds[S.prevDia],S.prevDia);
  ds.forEach(function(x,i){var d=dloc(x.d),nm=i===0?tr('Hoje'):DC[d.getDay()].charAt(0).toUpperCase()+DC[d.getDay()].slice(1);
    h+='<div class="pd'+(i===0?' hj':'')+'" data-pd="'+i+'" title="'+esc(d.getDate()+' '+MS[d.getMonth()])+'"><span class="pdd">'+nm+'</span>'+iconeTempo(x.cod,true)
      +'<b>'+x.max+'°</b><small>'+x.min+'°</small><span class="pch">'+(x.chuva!=null&&x.chuva>=20?x.chuva+'%':'')+'</span></div>';});
  return '<div class="it prev">'+h+'</div>';}
function linhaPC(){var p=S.pcp||{},v=p.visto?new Date(p.visto):null,vt=v?tr('visto às ')+hm(v):'',dd;
  /* o computador fica no lugar dos proximos eventos (volta a tocar no botao, ou espera 1 min) */
  var linha=function(cls,tit,sub,dir){return '<div class="it pcl"><div class="pci '+cls+'">'+svg(24,P_PC)+'</div>'
    +'<div class="tx"><b>'+tit+'</b>'+(sub?'<small>'+sub+'</small>':'')+'</div>'+(dir||'')+'</div>';};
  if(S.pcErro)return linha('',tr('Não consegui ligar'),esc(S.pcErro));
  if(p.a_ligar)return linha('anda',tr('A ligar…'),tr('Pode demorar até um minuto'));
  if(p.ligado===true){dd=p.desde?new Date(p.desde):null;return linha('lig',tr('Ligado'),dd?tr('Desde as ')+hm(dd)+(vt?' · '+vt:''):vt.charAt(0).toUpperCase()+vt.slice(1));}
  if(p.ligado==null&&!p.sem_rede)return linha('',tr('A procurar…'),'');
  var t=p.sem_rede?tr('Sem rede'):tr('Desligado'),sb=p.sem_rede?tr('Não consigo ver o PC na rede'):vt.charAt(0).toUpperCase()+vt.slice(1);
  if(p.pode_ligar)return linha('',t,sb,'<button class="bton pri" data-ligar="1">'+ICO_LIGAR+tr('Ligar')+'</button>');
  return linha('',t,tr('Para o ligares daqui: <code>python painel.py --ligar &lt;MAC&gt;</code>'));}

/* ================= futebol ================= */
function jogoDoMomento(){var js=(S.fut&&S.fut.jogos)||[],i;          /* em direto > o proximo de hoje > o ultimo */
  for(i=0;i<js.length;i++)if(js[i].estado==='in')return js[i];
  for(i=0;i<js.length;i++)if(js[i].estado==='pre')return js[i];
  return js.length?js[js.length-1]:null;}
function desenharJogo(f){if(f)S.fut=f;var el=$('#jogo'),j=jogoDoMomento(),ver=!!j;
  document.body.classList.toggle('comjogo',ver);
  if(ver){var nos=function(t){return t.id===j.seguida?' nos':'';},meio,sub,d;
    if(j.estado==='pre'){d=new Date(j.inicio);meio='<span class="js hora">'+(j.hora_certa?hm(d):tr('Hoje'))+'</span>';
      sub=(j.hora_certa?tr('Hoje'):tr('Hoje, hora por confirmar'))+' · '+esc(j.liga);}
    else{meio='<span class="js">'+j.casa.golos+' – '+j.fora.golos+'</span>';
      sub=j.estado==='in'?(j.golo?'<span class="jgolo">'+tr('GOLO')+(j.golo_nosso?'!':'')+'</span>':'<i class="jvivo"></i>')
        +'<b>'+esc(j.fase||j.relogio)+'</b>&nbsp;· '+esc(j.liga):esc(j.fase||tr('Terminou'))+' · '+esc(j.liga);}
    el.className='it jogo'+(j.estado==='in'&&j.golo?' golo':'');
    el.innerHTML='<div class="jl"><span class="je c'+nos(j.casa)+'">'+esc(j.casa.nome)+'</span>'+meio
      +'<span class="je'+nos(j.fora)+'">'+esc(j.fora.nome)+'</span></div><div class="jsub">'+sub+'</div>';}
  mostra(el,ver);desenharAgenda();vigiarJogo();}
function jogoAtivo(){var js=(S.fut&&S.fut.jogos)||[],i,a=Date.now();
  for(i=0;i<js.length;i++)if(js[i].estado==='in'||(js[i].estado==='pre'&&js[i].inicio-a<10*60000))return true;
  return false;}
var aEsperarJogo=false;
function vigiarJogo(){       /* durante o jogo a pagina fica a espera do painel: o golo aparece logo que ele o sabe */
  if(aEsperarJogo||!jogoAtivo()||document.hidden)return;aEsperarJogo=true;
  pedir('/api/futebol?rev='+(S.fut?S.fut.rev:-1),45000)
    .then(function(f){aEsperarJogo=false;desenharJogo(f);})
    .catch(function(){aEsperarJogo=false;setTimeout(vigiarJogo,5000);});}

/* ================= GitHub ================= */
var ICO_GH=null;
function fotoGitHub(f){var b=$('#bgh');if(ICO_GH===null)ICO_GH=b.innerHTML;if(f===S.ghFoto)return;S.ghFoto=f;
  if(!f){b.innerHTML=ICO_GH;return;}
  var im=new Image();im.alt='';im.onload=function(){b.innerHTML='';b.appendChild(im);};
  im.src='/api/github/foto?v='+f;}                   /* sem foto (ou se falhar) fica o simbolo */
function desenharGitHub(g){var antes=JSON.stringify(S.gh);fotoGitHub(g&&g.configurado?g.foto||null:null);
  if(g&&g.dias){S.ghDias=g.dias;S.grev=g.rev;delete g.dias;antes='';}
  S.gh=g||null;if(S.vista==='github'&&antes!==JSON.stringify(S.gh))desenharVista();}
function ghAtivo(x){return !!x&&(x.n!=null?x.n>0:x.l>0);}
function ghNumeros(){var ds=S.ghDias,idx={},i,comN=true,tot=S.gh?S.gh.total:null,h='',d,seq=0,n,k;
  var caixa=function(v,t){return '<div><b>'+v+'</b><small>'+t+'</small></div>';};
  for(i=0;i<ds.length;i++){idx[ds[i].d]=ds[i];if(ds[i].n==null)comN=false;}
  if(tot==null&&comN){tot=0;for(i=0;i<ds.length;i++)tot+=ds[i].n;}
  d=new Date();d.setHours(0,0,0,0);if(!ghAtivo(idx[chave(d)]))d.setDate(d.getDate()-1);   /* hoje ainda pode vir */
  while(seq<400&&ghAtivo(idx[chave(d)])){seq++;d.setDate(d.getDate()-1);}
  if(tot!=null)h+=caixa(tot,tr('no último ano'));
  h+=caixa(seq,seq===1?tr('dia seguido'):tr('dias seguidos'));
  if(comN){d=new Date();d.setHours(0,0,0,0);n=0;k=(d.getDay()+6)%7;
    for(i=0;i<=k;i++){if(idx[chave(d)])n+=idx[chave(d)].n;d.setDate(d.getDate()-1);}
    h+=caixa(n,tr('esta semana'));}
  return h;}
function vistaGitHub(){var g=S.gh||{};
  if(!g.configurado)return painelAberto('GitHub','<div class="pc"><div class="pce">'+tr('Falta o utilizador')+'</div><div class="qmsg">'+tr('No Termux corre')+'<br><code>python painel.py --github o_teu_utilizador</code></div></div>');
  if(!S.ghDias.length)return painelAberto('GitHub',g.ok===false?'<div class="pc"><div class="pce">'+tr('Não consegui ler o GitHub')+'</div><div class="pcs">'+esc(g.erro||'')+'</div></div>'
    :'<div class="pc"><div class="pcs">'+tr('A carregar o GitHub…')+'</div></div>');
  painelAberto('GitHub','<div class="ghw"><div class="ghc" id="ghc"><div class="ghm" id="ghm"></div><div class="ghg" id="ghg"></div></div><div class="ghst" id="ghst"></div></div>');
  var C=$('#vista .vcorpo'),gr=$('#ghg'),st=$('#ghst'),gap=3;
  st.innerHTML=ghNumeros();
  /* quadrados: cerca de 19 semanas na largura, sem passar da altura que sobra */
  var W=C.clientWidth,alto=C.clientHeight-17-st.offsetHeight-14-6;
  var lado=Math.max(6,Math.min(18,Math.floor((W+gap)/19)-gap,Math.floor((alto-6*gap)/7)));
  var sem=Math.max(4,Math.min(53,Math.floor((W+gap)/(lado+gap))));
  gr.style.gridTemplateRows='repeat(7,'+lado+'px)';gr.style.gridAutoColumns=lado+'px';
  $('#ghc').style.width=(sem*(lado+gap)-gap)+'px';
  var idx={},i;for(i=0;i<S.ghDias.length;i++)idx[S.ghDias[i].d]=S.ghDias[i];
  var hoje=new Date();hoje.setHours(0,0,0,0);
  var ini=new Date(hoje);ini.setDate(ini.getDate()-((ini.getDay()+6)%7)-7*(sem-1));   /* segunda-feira da 1.a semana */
  var h='',m='',ult=-9,d=new Date(ini),k,x;
  for(i=0;i<sem;i++){x=mais(ini,7*i);if(x.getDate()<=7&&i-ult>=3){m+='<span style="left:'+i*(lado+gap)+'px">'+MS[x.getMonth()]+'</span>';ult=i;}}
  for(i=0;i<sem*7;i++){k=chave(d);x=idx[k];
    if(d>hoje)h+='<i class="vz"></i>';
    else h+='<i class="l'+(x?x.l:0)+(+d===+hoje?' hj':'')+'" data-g="'+k+'"></i>';
    d.setDate(d.getDate()+1);}
  gr.innerHTML=h;$('#ghm').innerHTML=m;}
function dicaGitHub(k){var x=null,i,d=dloc(k);for(i=0;i<S.ghDias.length;i++)if(S.ghDias[i].d===k)x=S.ghDias[i];
  var vt=$('#vista .vt'),vl=$('#vista .vl');if(!vt||!vl)return;   /* no titulo fica o dia; ao lado, quantas contribuicoes */
  vt.textContent=d.getDate()+' '+MS[d.getMonth()];
  vl.textContent=x&&x.n!=null?(x.n?x.n+(x.n===1?tr(' contribuição'):tr(' contribuições')):tr('Nenhuma contribuição')):'—';
  clearTimeout(S.ghDica);S.ghDica=setTimeout(function(){var a=$('#vista .vt'),b=$('#vista .vl');
    if(a&&S.vista==='github')a.textContent='GitHub';if(b&&S.vista==='github')b.textContent='';},4000);}

/* ================= eventos ================= */
function ordem(a,b){return ((b.todo?1:0)-(a.todo?1:0))||(a.i-b.i)||(a.t<b.t?-1:(a.t>b.t?1:0));}
function preparar(lista){var evs=[],idx={};
  lista.forEach(function(e){var x={t:e.titulo,l:e.local,c:e.cor,todo:e.todo};
    if(e.todo){x.i=dloc(e.ini);x.f=dloc(e.fim);}else{x.i=new Date(e.ini);x.f=new Date(e.fim);x.z=x.f<=x.i;}
    evs.push(x);
    var ult=x.todo?mais(x.f,-1):d0(new Date(Math.max(x.i.getTime(),x.f.getTime()-1)));
    for(var d=d0(x.i),n=0;d<=ult&&n<62;d=mais(d,1),n++){var k=chave(d);(idx[k]||(idx[k]=[])).push(x);}});
  for(var k in idx)idx[k].sort(ordem);
  evs.sort(function(a,b){return (a.i-b.i)||ordem(a,b);});
  S.evs=evs;S.idx=idx;}
function acabou(x,agora){return x.todo?x.f<=d0(agora):(x.z?x.i.getTime()+18e5:x.f.getTime())<=agora.getTime();}
function aDecorrer(x,agora){return !x.todo&&x.i<=agora&&agora<x.f;}
function proximos(agora,n){var hoje=d0(agora),r=[];   /* por dia; no mesmo dia, primeiro os que tem hora */
  S.evs.forEach(function(x){if(!acabou(x,agora))r.push({x:x,k:x.i<hoje?hoje:d0(x.i)});});
  r.sort(function(a,b){return (a.k-b.k)||((a.x.todo?1:0)-(b.x.todo?1:0))||(a.x.i-b.x.i);});
  return r.slice(0,n);}
function horario(x,dia){var fimDia=mais(dia,1);
  if(x.todo){var ult=mais(x.f,-1);return ult>dia?tr('Até ')+DC[ult.getDay()]+', '+ult.getDate()+' '+MS[ult.getMonth()]:tr('Todo o dia');}
  var a=x.i<dia?'…':hm(x.i);if(x.z)return a;
  return a+' – '+(x.f<=fimDia?hm(x.f):DC[x.f.getDay()]+' '+hm(x.f));}

/* ================= agenda (esquerda) ================= */
function linhaEv(x,sub,fx,cls,k){
  return '<div class="it ev'+(cls||'')+'"'+(k?' data-k="'+k+'"':'')+'><i class="cor" style="background:'+esc(x.c)+'"></i>'
    +'<div class="tx"><b>'+esc(x.t)+'</b><small>'+esc(sub)+'</small></div>'+(fx?'<span class="fx">'+esc(fx)+'</span>':'')+'</div>';}
function proximaLinha(x,k,agora){var hoje=difDias(k,agora)===0,sub,fx='',cls='',f;
  if(aDecorrer(x,agora)){f=falta(x.f-agora);sub=tr('Agora · até ')+hm(x.f);fx=f===tr('a começar')?tr('a terminar'):(L==='en'?f+' left':'faltam '+f);cls=' agora';}
  else{sub=(hoje?'':rotulo(k)+' · ')+horario(x,k);
    if(hoje&&!x.todo){f=falta(x.i-agora);fx=f===tr('a começar')?f:tr('em ')+f;}}
  return linhaEv(x,sub+(x.l?' · '+x.l:''),fx,cls,chave(k));}
function msgLinha(cls,tit,msg){return '<div class="it msg'+(cls?' '+cls:'')+'"><b>'+esc(tit)+'</b>'+(msg?'<div class="qmsg">'+msg+'</div>':'')+'</div>';}
function cantos(box){var its=box.querySelectorAll('.it'),vis=[],i;   /* lista em blocos: so o primeiro e o ultimo bem redondos */
  for(i=0;i<its.length;i++){its[i].classList.remove('pri','ult');if(!its[i].classList.contains('v'))vis.push(its[i]);}
  if(vis.length){vis[0].classList.add('pri');vis[vis.length-1].classList.add('ult');}}
function desenharAgenda(){var c=S.cal,agora=new Date(),h='',A=$('#agenda');
  if(S.vista==='pc'){$('#evs').innerHTML=linhaPC();A.removeAttribute('data-dia');return encaixarAgenda();}
  if(S.vista==='tempo'){$('#evs').innerHTML=linhaPrevisao();A.removeAttribute('data-dia');return encaixarAgenda();}
  if(S.sel){var dia=dloc(S.sel),l=S.idx[S.sel]||[],r=difDias(dia,agora)===-1?tr('Ontem'):rotulo(dia);
    /* dia escolhido no calendario: os eventos desse dia no lugar dos proximos (volta a tocar no dia, ou espera 1 min) */
    if(!l.length)h=msgLinha('',tr('Sem eventos'),esc(rotuloDia(dia)));
    l.forEach(function(x){var ag=aDecorrer(x,agora);
      h+=linhaEv(x,r+' · '+horario(x,dia)+(x.l?' · '+x.l:''),ag?tr('agora'):'',ag?' agora':(acabou(x,agora)?' passou':''));});
    if(A.getAttribute('data-dia')!==S.sel)A.scrollTop=0;A.setAttribute('data-dia',S.sel);
    $('#evs').innerHTML=h;return encaixarAgenda();}
  A.removeAttribute('data-dia');
  if(!c)h='';
  else if(!c.configurado)h=msgLinha('',tr('Liga o Google Calendar'),tr('No Termux: <code>python painel.py --calendario</code>'));
  else if(!S.evs.length&&c.ok===false&&!c.t)h=msgLinha('erro',tr('Calendário indisponível'),esc(c.erro||''));
  else if(!S.evs.length&&c.ok===null)h=msgLinha('',tr('A ler o calendário…'));
  else{var px=proximos(agora,4);
    if(!px.length)h=msgLinha('',tr('Agenda livre'),tr('Nada marcado nos próximos meses'));
    px.forEach(function(p){h+=proximaLinha(p.x,p.k,agora);});}
  $('#evs').innerHTML=h;encaixarAgenda();}
function encaixarAgenda(){var A=$('#agenda'),E=$('#evs');A.classList.remove('aperta','rola');
  if(S.sel||S.vista==='pc'||S.vista==='tempo'){if(A.scrollHeight>A.clientHeight+1)A.classList.add('rola');}     /* o dia mostra tudo: desliza se nao couber */
  else if(paisagem()&&!emDescanso()){   /* mostra so as linhas que cabem inteiras */
    while(A.scrollHeight>A.clientHeight+1&&E.children.length>1)E.removeChild(E.lastElementChild);
    if(A.scrollHeight>A.clientHeight+1)A.classList.add(E.querySelector('.msg')?'rola':'aperta');}
  else while(E.children.length>3)E.removeChild(E.lastElementChild);
  cantos(A);}

/* ================= vista da direita (computador / GitHub no lugar do mes) ================= */
function painelAberto(titulo,corpo,lado,extra){var V=$('#vista');mostra($('#mesq'),false);mostra(V,true);
  V.innerHTML='<div class="vcab"><span class="vt">'+esc(titulo)+'</span><span class="vl">'+esc(lado||'')+'</span>'+(extra||'')
    +'<button class="xb" data-fechar="1" aria-label="Fechar">'+ICO_X+'</button></div><div class="vcorpo">'+corpo+'</div>';}
function desenharVista(){
  if(S.vista==='github')return vistaGitHub();
  if(S.vista==='alarme')return S.alEd?vistaEditor():vistaAlarmes();
  if(S.vista==='def')return S.defEq?vistaEquipa():vistaDefinicoes();
  var V=$('#vista');if(!V.classList.contains('v')){mostra(V,false);V.innerHTML='';mostra($('#mesq'),true);}}
function desenharQuadro(){desenharAgenda();desenharVista();}

/* ================= despertadores ================= */
var DSC=L==='en'?['Mon','Tue','Wed','Thu','Fri','Sat','Sun']:['Seg','Ter','Qua','Qui','Sex','Sáb','Dom'];       /* 0 = segunda, como no servidor */
function diasTexto(d){if(!d.length)return tr('Uma vez');if(d.length===7)return tr('Todos os dias');
  if(d.join()==='0,1,2,3,4')return tr('Dias úteis');if(d.join()==='5,6')return tr('Fim de semana');
  return d.map(function(i){return DSC[i];}).join(', ');}
function quando(t){var ms=t-Date.now();   /* "daqui a 25 min", "amanha", "segunda" */
  return ms<864e5?tr('daqui a ')+daqui(ms):(difDias(t,new Date())===1?tr('amanhã'):(L==='en'?DS[t.getDay()]:DS[t.getDay()].toLowerCase()));}
function daqui(ms){var t=Math.max(1,Math.round(ms/6e4)),h=Math.floor(t/60),m=t%60;
  return h?h+' h'+(m?' '+m+' min':''):m+' min';}
function desenharAlarmes(a){var k=JSON.stringify(a||null);if(k===S.alK)return;S.alK=k;S.al=a||null;a=S.al||{};
  var px=$('#prox'),perto=a.prox&&a.prox-Date.now()<864e5;mostra(px,!!perto);   /* proximo despertador nas proximas 24 h */
  if(perto)px.innerHTML=svg(18,P_AL)+hm(new Date(a.prox));
  $('#bal').classList.toggle('ativo',S.vista==='alarme');
  mostra($('#toque'),!!a.a_tocar);bipes(!!a.a_tocar&&!a.som);
  if(a.a_tocar&&a.a_tocar.desde!==S.tocouDesde){S.tocouDesde=a.a_tocar.desde;var nm=a.a_tocar.nome;   /* lembrete: diz o que e */
    if(nm&&typeof falar==='function')setTimeout(function(){falar(/^Temporizador/.test(nm)?'Terminou o '+nm.charAt(0).toLowerCase()+nm.slice(1)+'.':'Lembrete: '+nm+'.');},800);}
  if(a.a_tocar){$('#tqh').textContent=hm(new Date());$('#tqs').textContent=a.a_tocar.nome||(tr('Despertador das ')+a.a_tocar.hora);
    $('#tqa').textContent=tr('Adiar ')+(a.soneca_min||5)+' min';}
  clearTimeout(S.alT);                                     /* a hora certa a pagina pergunta logo (o som vem do Termux) */
  if(a.prox){var ms=a.prox-Date.now()+1200;if(ms>0&&ms<864e5)S.alT=setTimeout(function(){atualizar();setTimeout(atualizar,3000);},ms);}
  if(S.vista==='alarme'&&!S.alEd)desenharVista();}
function vistaAlarmes(){var a=S.al||{lista:[]},h='';
  if(a.soneca)h+='<div class="al son"><div class="alh"><b>'+tr('Adiado · toca às ')+hm(new Date(a.soneca.t))+(a.soneca.nome?' · '+esc(a.soneca.nome):'')+'</b></div>'
    +'<button class="btxt" data-semsoneca="1">'+tr('Cancelar')+'</button></div>';
  a.lista.forEach(function(x){var sub=x.em?(x.nome||rotulo(new Date(x.em*1000))):(x.nome?x.nome+' · ':'')+diasTexto(x.dias);
    if(x.ativo&&x.prox&&x.prox===a.prox&&!a.soneca)sub+=' · '+quando(new Date(x.prox));   /* o proximo a tocar */
    else if(x.ativo&&x.prox&&!x.dias.length&&!x.em)sub+=' · '+(L==='en'?rotulo(new Date(x.prox)):rotulo(new Date(x.prox)).toLowerCase());
    h+='<div class="al'+(x.ativo?'':' off')+'" data-al="'+esc(x.id)+'"><div class="alh"><b>'+p2(x.h)+':'+p2(x.m)+'</b><small>'+esc(sub)+'</small></div>'
      +'<button class="sw'+(x.ativo?' on':'')+'" data-sw="'+esc(x.id)+'" aria-label="Ligar ou desligar"><i></i></button></div>';});
  if(!a.lista.length&&!a.soneca)h='<div class="pc"><div class="pci">'+svg(38,P_AL)+'</div><div class="pce">'+tr('Sem despertadores')+'</div>'
    +'<div class="pcs">'+tr('Toca em + para criar um')+'</div></div>';
  if(a.lista.length&&a.som===false)h+='<div class="qmsg" style="padding:6px 4px">'+tr('Para tocar som, no Termux: ')+'<code>pkg install play-audio</code></div>';
  painelAberto(tr('Despertadores'),a.lista.length||a.soneca?'<div class="alista">'+h+'</div>':h,'',
    '<button class="vbt" data-novo="1" aria-label="Novo despertador">'+ICO_MAIS+'</button>');
  var LS=$('#vista .alista');if(LS){var r=LS.querySelectorAll('.al'),i;for(i=0;i<r.length;i++){r[i].classList.toggle('pri',i===0);r[i].classList.toggle('ult',i===r.length-1);}}}
function proxLocal(f){var a=new Date(),i,x;
  for(i=0;i<8;i++){x=new Date(a.getFullYear(),a.getMonth(),a.getDate()+i,f.h,f.m);
    if(x>a&&(!f.dias.length||f.dias.indexOf((x.getDay()+6)%7)>=0))return x;}
  return null;}
function vistaEditor(){var f=S.alEd,i,d='';
  for(i=0;i<7;i++)d+='<button class="dia" data-dia="'+i+'">'+(L==='en'?'MTWTFSS':'STQQSSD').charAt(i)+'</button>';
  painelAberto(f.id?tr('Editar'):tr('Novo despertador'),'<div class="alf"><div class="sel2">'
    +'<div class="col"><button class="st" data-st="h,1" aria-label="Mais uma hora">'+ICO_CIMA+'</button><span id="fh" class="num"></span>'
    +'<button class="st" data-st="h,-1" aria-label="Menos uma hora">'+ICO_BAIXO+'</button></div><span class="dp">:</span>'
    +'<div class="col"><button class="st" data-st="m,1" aria-label="Mais um minuto">'+ICO_CIMA+'</button><span id="fm" class="num"></span>'
    +'<button class="st" data-st="m,-1" aria-label="Menos um minuto">'+ICO_BAIXO+'</button></div></div>'
    +'<div id="afalta" class="afalta"></div><div class="dias">'+d+'</div>'
    +'<div class="acoes">'+(f.id?'<button class="btxt" data-apagar="1">'+tr('Apagar')+'</button>':'')
    +'<button class="bfil" data-guardar="1">'+tr('Guardar')+'</button></div></div>');
  formAlarme();}
function formAlarme(){var f=S.alEd,b=document.querySelectorAll('#vista .dia'),i,x;if(!f||!$('#fh'))return;
  $('#fh').textContent=p2(f.h);$('#fm').textContent=p2(f.m);
  for(i=0;i<b.length;i++)b[i].classList.toggle('on',f.dias.indexOf(i)>=0);
  x=proxLocal(f);$('#afalta').textContent=(f.dias.length?diasTexto(f.dias)+' · ':'')+(x?tr('toca ')+quando(x):'');}
function passo(c,d){var f=S.alEd;if(!f)return;tocou();
  if(c==='h')f.h=(f.h+d+24)%24;else f.m=(f.m+d+60)%60;formAlarme();}
var rep=0;
function pararRep(){clearTimeout(rep);rep=0;}
$('#vista').addEventListener('pointerdown',function(e){var b=e.target.closest?e.target.closest('[data-st]'):null;if(!b)return;
  e.preventDefault();pararRep();var p=b.getAttribute('data-st').split(','),c=p[0],d=+p[1];passo(c,d);
  rep=setTimeout(function r(){passo(c,d);rep=setTimeout(r,c==='h'?160:70);},450);});   /* manter o dedo: anda sozinho */
['pointerup','pointercancel'].forEach(function(t){document.addEventListener(t,pararRep);});
function pedirAlarme(url,dados){tocou();
  return fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(dados||{})})
    .then(function(r){return r.json();}).then(function(r){if(r.alarmes){S.alK='';desenharAlarmes(r.alarmes);}return r;})
    .catch(function(){return {ok:false,erro:tr('Sem ligação ao painel')};});}
function cliqueAlarmes(e){var t=function(s){return e.target.closest(s);},b;
  if(t('[data-novo]')){S.alEd={id:'',h:7,m:30,dias:[],ativo:true};desenharVista();return true;}
  if((b=t('[data-sw]'))){var id=b.getAttribute('data-sw'),x=null;(S.al.lista||[]).forEach(function(y){if(y.id===id)x=y;});
    if(x){b.classList.toggle('on',!x.ativo);pedirAlarme('/api/alarmes',{id:x.id,h:x.h,m:x.m,dias:x.dias,ativo:!x.ativo});}return true;}
  if(t('[data-semsoneca]')){pedirAlarme('/api/alarmes/parar',{adiar:false});return true;}
  if((b=t('[data-al]'))){var k=b.getAttribute('data-al');(S.al.lista||[]).forEach(function(y){
    if(y.id===k)S.alEd={id:y.id,h:y.h,m:y.m,dias:y.dias.slice(),ativo:true};});desenharVista();return true;}
  if((b=t('[data-dia]'))){var i=+b.getAttribute('data-dia'),f=S.alEd,j=f.dias.indexOf(i);
    if(j>=0)f.dias.splice(j,1);else{f.dias.push(i);f.dias.sort();}tocou();formAlarme();return true;}
  if(t('[data-guardar]')){pedirAlarme('/api/alarmes',S.alEd).then(function(r){
    if(r.ok){S.alEd=null;desenharVista();}else{var a=$('#afalta');if(a)a.textContent=tr(r.erro)||tr('Não consegui guardar');}});return true;}
  if(t('[data-apagar]')){var id2=S.alEd.id;S.alEd=null;pedirAlarme('/api/alarmes/apagar',{id:id2}).then(function(){desenharVista();});return true;}
  return false;}
/* sem play-audio: a propria pagina tenta tocar (o navegador pode nao deixar sem um toque antes) */
var som=null;
function bipes(sim){if(!sim){if(som){clearInterval(som.t);try{som.c.close();}catch(e){}som=null;}return;}
  if(som)return;var C=window.AudioContext||window.webkitAudioContext;if(!C)return;
  try{var c=new C();if(c.resume)c.resume().catch(function(){});
    var toca=function(){var t=c.currentTime;[1047,1319,1568,2093].forEach(function(f,i){var o=c.createOscillator(),g=c.createGain(),a=t+i*.22;
      o.frequency.value=f;o.connect(g);g.connect(c.destination);g.gain.setValueAtTime(.0001,a);
      g.gain.exponentialRampToValueAtTime(.35,a+.01);g.gain.exponentialRampToValueAtTime(.0001,a+.7);o.start(a);o.stop(a+.75);});};
    toca();som={c:c,t:setInterval(toca,2600)};}catch(e){}}
$('#tqp').onclick=function(){mostra($('#toque'),false);bipes(false);pedirAlarme('/api/alarmes/parar',{adiar:false});};
$('#tqa').onclick=function(){mostra($('#toque'),false);bipes(false);pedirAlarme('/api/alarmes/parar',{adiar:true});};

/* ================= assistente de voz (portugues de Portugal) =================
   Liga-se nas Definicoes: o microfone fica a escuta da palavra «Painel»; depois disso, o pedido e percebido pelo
   reconhecimento de voz do Chrome (Google, precisa de internet); sem internet usa o Vosk do proprio telemovel.
   O painel trata o pedido e a resposta e dita pela voz portuguesa do Android. */
var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
var V={falhasGoogle:0,cfg:{falar:true,chamar:false,instalado:false,v:0,tts:false},ocupado:false,rec:null,tFecho:0,tFala:0,tRec:0,semGoogle:false,
       vozPt:undefined,ultimoToque:'',
       k:{estado:'',erro:'',modelo:null,pModelo:null,rec:null,cmd:null,ctx:null,stream:null,no:null,taxa:48000,
          seg:null,fila:[],atraso:0,falou:0,uttFala:0,saltadas:0,chao:0.01,pre:[],ultimo:0,parcial:0,pausa:true,modo:'palavra',iniciando:false}};
function mostrarAssist(est,q,r){var A=$('#assist');A.className='assist '+est;$('#asq').textContent=q||'';$('#asr').textContent=r||'';
  sitioAssist(A);clearTimeout(V.tFecho);}
/* o icone fica no cabecalho do lado direito (mes ou vista aberta), logo a seguir ao titulo; sem cabecalho, fica em baixo */
function sitioAssist(A){var cs=document.querySelectorAll('.palco .mcab,.palco .vcab'),c=null,t,r,x,w=A.offsetWidth,i,rg;
  for(i=0;i<cs.length&&!c;i++){r=cs[i].getBoundingClientRect();if(r.width&&r.height)c=cs[i];}
  if(!c||!w){A.style.left=A.style.top=A.style.bottom=A.style.marginLeft='';return;}
  r=c.getBoundingClientRect();t=c.querySelector('#mtit,.vt');x=r.left+r.width/2-w/2;
  if(t){try{rg=document.createRange();rg.selectNodeContents(t);x=Math.min(rg.getBoundingClientRect().right+14,r.right-w-96);}catch(e){}}
  A.style.left=Math.round(x)+'px';A.style.top=Math.round(r.top+(r.height-w)/2)+'px';A.style.bottom='auto';A.style.marginLeft='0';}
function reposAssist(){var A=$('#assist');if(A&&!A.classList.contains('v'))sitioAssist(A);}
function semVoz(){var A=$('#assist');if(!A.classList.contains('v'))A.classList.add('txt');}   /* nao deu para falar: mostra escrito */
function tempoFecho(t){return $('#assist').classList.contains('txt')?Math.max(4000,(t||'').length*45):700;}
function fecharAssist(){clearTimeout(V.tFecho);clearTimeout(V.tFala);clearInterval(V.tRec);calarVoz();
  if(V.rec){try{V.rec.abort();}catch(e){}V.rec=null;}
  var k=V.k;if(k.cmd){try{k.cmd.remove();}catch(e){}k.cmd=null;}k.modo='palavra';k.g=null;
  mostra($('#assist'),false);V.ocupado=false;retomarChamada();}
function fecharDepois(ms){clearTimeout(V.tFecho);V.tFecho=setTimeout(fecharAssist,ms);}
function erroAssist(msg){mostrarAssist('erro',V.ultimoPedido||'',msg);registoVoz('erro: '+msg);
  falar(msg.replace(/\s*\([^)]*\)/g,'').replace(/(respondeu \d+):.*$/,'$1'),function(){V.ocupado=false;fecharDepois(Math.max(1200,tempoFecho(msg)));});}
function calarVoz(){try{if(window.speechSynthesis)speechSynthesis.cancel();}catch(e){}}

function ouvirPedido(){
  if(V.ocupado&&V.rec){try{V.rec.stop();}catch(e){}return;}
  V.ocupado=true;V.ultimoPedido='';clearTimeout(V.tFala);calarVoz();
  mostrarAssist('ouvir',tr('A ouvir…'),'');
  if(V.k.modelo&&(!V.cfg.google||V.semGoogle||!SR)){silenciarChamada();return ouvirVosk();}   /* o mesmo microfone: nao o larga */
  pausarChamada();
  if(SR)setTimeout(function(){if(V.ocupado&&!V.rec)ouvirGoogle();},V.k.ctx?500:0);   /* o Android larga o microfone */
  else erroAssist(tr('Este navegador não reconhece voz.'));}
function silenciarChamada(){var k=V.k;k.pausa=true;fimFrase();k.parcial=0;}   /* deixa de ouvir «Painel», sem largar o microfone */
function largarGoogle(msg){V.semGoogle=true;V.falhasGoogle=0;   /* o reconhecimento do Google nao funciona aqui: usa o do telemovel */
  registoVoz('passo a usar o reconhecimento do telemóvel ('+msg+')');}
/* Fim do pedido: nao fica a espera do reconhecedor. Quando deixa de chegar texto novo durante 1,2 s, da o pedido por
   terminado e usa o que ouviu (no Android o reconhecimento as vezes nao acaba sozinho, ou acaba sem o texto "final"). */
var CALADO=1200,SEM_FALA=7000,MAXIMO=15000;
function ouvirGoogle(){var r,final='',parcial='',erro='',feito=false,inicio=Date.now(),ultimo=0,parou=0,som=false;
  try{r=new SR();}catch(e){return V.k.modelo?ouvirVosk():erroAssist(tr('Este navegador não reconhece voz.'));}
  V.rec=r;r.lang='pt-PT';r.interimResults=true;r.maxAlternatives=1;r.continuous=false;
  var texto=function(){return (final||parcial).trim();};
  var parar=function(porque){if(parou||feito)return;parou=Date.now();registoVoz('google: parar ('+porque+')');try{r.stop();}catch(e){}};
  var concluir=function(){if(feito)return;feito=true;clearInterval(V.tRec);if(V.rec===r)V.rec=null;
    try{r.abort();}catch(e){}
    var tx=texto();registoVoz('google: fim, som='+(som?'sim':'não')+', erro='+(erro||'-')+', texto=«'+tx+'»');
    if(tx){V.falhasGoogle=0;return enviarPedido(tx);}
    if(V.k.modelo&&(!erro||erro==='no-speech')&&++V.falhasGoogle>=2){largarGoogle('2 vezes sem texto');
      return erroAssist(tr('Não ouvi nada. A partir de agora uso o reconhecimento do telemóvel: diz «{n}» outra vez.').replace('{n}',nomeVoz()));}
    if(/network|service-not-allowed|language-not-supported|audio-capture/.test(erro)&&V.k.modelo){   /* sem Google: ouve com o Vosk */
      if(erro!=='network')V.semGoogle=true;return ouvirVosk();}
    erroAssist(erro==='not-allowed'?tr('O microfone não está autorizado: no Chrome, toca no cadeado ao lado do endereço e permite o microfone.')
      :erro==='network'?tr('Sem internet para perceber o pedido.')
      :(erro&&erro!=='no-speech'&&erro!=='aborted')?tr('Não consegui ouvir')+' ('+erro+').':tr('Não ouvi nada.'));};
  r.onaudiostart=function(){som=true;registoVoz('google: microfone aberto');};
  r.onresult=function(e){var f='',p='',i;for(i=0;i<e.results.length;i++){
      if(e.results[i].isFinal)f+=e.results[i][0].transcript;else p+=e.results[i][0].transcript;}
    final=f;parcial=p;ultimo=Date.now();mostrarAssist('ouvir',(f+p)||tr('A ouvir…'),'');
    if(f&&!p)parar('texto final');};
  r.onspeechend=function(){if(texto())parar('acabou de falar');};
  r.onerror=function(e){erro=e.error||'erro';};
  r.onend=function(){concluir();};
  try{r.start();}catch(e){V.rec=null;registoVoz('google: nao arrancou ('+e+')');return V.k.modelo?ouvirVosk():erroAssist(tr('Não consegui ligar o microfone.'));}
  registoVoz('google: a ouvir');
  clearInterval(V.tRec);
  V.tRec=setInterval(function(){var a=Date.now();
    if(parou&&a-parou>1500)return concluir();                       /* pediu para parar e o Chrome nao acabou */
    if(!som&&!ultimo&&a-inicio>2500&&V.k.modelo){                     /* o Google nao conseguiu o microfone */
      feito=true;clearInterval(V.tRec);if(V.rec===r)V.rec=null;try{r.abort();}catch(e){}
      largarGoogle('o Google não recebeu som');return setTimeout(ouvirVosk,400);}
    if(ultimo&&a-ultimo>CALADO)return parar('calado');               /* ja ha texto e nao chega mais */
    if(!ultimo&&a-inicio>SEM_FALA)return parar(som?'sem fala':'sem som');
    if(a-inicio>MAXIMO)parar('maximo');},200);}
/* palavras e frases que o assistente percebe: o reconhecedor do telemovel fica muito mais certeiro so com elas */
var GRAM_PEDIDO=JSON.stringify(['que horas são','que dia é hoje','diz me as horas',
  'como está o tempo','como vai estar o tempo hoje','como vai estar o tempo amanhã','que tempo vai fazer amanhã','vai chover hoje',
  'vai chover amanhã','está frio','qual é a temperatura','o tempo esta semana','o tempo no fim de semana','a previsão para amanhã',
  'o que tenho hoje','o que tenho amanhã','tenho alguma coisa amanhã','qual é o próximo evento','a minha agenda de hoje',
  'acorda me às','acorda me amanhã às','acorda me daqui a','põe um despertador para as','despertador para as','alarme para as',
  'todos os dias','nos dias úteis','ao fim de semana','de segunda a sexta',
  'temporizador de minutos','temporizador de uma hora','avisa me daqui a minutos','lembra me de','lembra me daqui a',
  'que despertadores tenho','quais são os despertadores','desliga o despertador','desliga o despertador das','apaga o despertador das',
  'cancela o temporizador','liga o despertador das','desliga todos os despertadores',
  'para','pára','chega','já acordei','adia','mais cinco minutos',
  'liga o computador','o computador está ligado','como está o jogo','qual é o resultado','quando joga o porto','o porto joga hoje',
  'resultado do benfica','resultado do sporting','como está portugal','quantas contribuições tenho','mostra o github',
  'abre as definições','mostra os despertadores','mostra a previsão','mostra o computador','fecha','volta','atualiza',
  'olá','bom dia','boa tarde','boa noite','obrigado','obrigada','como estás','como te chamas','o que sabes fazer','ajuda','conta uma piada',
  'um uma dois duas três quatro cinco seis sete oito nove dez onze doze treze catorze quatorze quinze dezasseis dezesseis dezassete dezessete dezoito dezanove dezenove vinte trinta quarenta cinquenta',
  'e meia','e um quarto','menos um quarto','meio dia','meia noite','da manhã','da tarde','da noite','horas','hora','minutos','minuto','segundos',
  'segunda','terça','quarta','quinta','sexta','sábado','domingo','segundas','terças','quartas','quintas','sextas','sábados','domingos','feira',
  'hoje','amanhã','depois de amanhã','dia','no dia',
  'ligar à mãe','ligar ao pai','ligar à avó','ligar ao avô','comprar pão','tirar o bolo do forno','regar as plantas','tomar o medicamento',
  'levar o lixo','estudar','ir ao ginásio','jantar','almoço','reunião','aula','trabalho','[unk]']);
function semUnk(t){return String(t||'').replace(/\[unk\]/g,' ').replace(/\s+/g,' ').trim();}
function ouvirVosk(){var k=V.k,feito=false,texto='',ultimo=0,inicio=Date.now(),rc=null;mostrarAssist('ouvir',tr('A ouvir…'),'');
  var concluir=function(tx){if(feito)return;feito=true;clearInterval(V.tRec);k.modo='palavra';k.cmd=null;
    if(rc){try{rc.remove();}catch(e){}}tx=semUnk(tx||texto);
    registoVoz('telemóvel: fim, volume máximo '+Math.round(k.pico*1000)/1000+', texto=«'+tx+'»');
    if(tx)return enviarPedido(tx);
    erroAssist(k.pico<0.003?tr('Não ouvi nada: o microfone não está a dar som.'):tr('Não percebi. Fala um pouco mais perto e devagar.'));};
  ligarMic().then(function(){if(k.cmd){try{k.cmd.remove();}catch(e){}}
    rc=new k.modelo.KaldiRecognizer(k.taxa,GRAM_PEDIDO);k.cmd=rc;k.pico=0;
    rc.on('partialresult',function(m){var p=semUnk((m.result||{}).partial);
      if(!feito&&p&&p!==texto){texto=p;ultimo=Date.now();mostrarAssist('ouvir',p,'');}});
    rc.on('result',function(m){var tx=semUnk((m.result||{}).text);if(tx)concluir(tx);});
    setTimeout(function(){if(!feito)k.modo='pedido';},200);registoVoz('telemóvel: a ouvir o pedido');inicio=Date.now();
    clearInterval(V.tRec);
    V.tRec=setInterval(function(){var a=Date.now();
      if(ultimo&&a-ultimo>CALADO)return concluir();                 /* o texto deixou de mudar: acabou */
      if((!ultimo&&a-inicio>SEM_FALA)||a-inicio>MAXIMO)concluir();},200);
  }).catch(function(e){registoVoz('telemóvel: microfone falhou ('+(e&&e.name||e)+')');erroAssist(tr('Não consegui ligar o microfone.'));});}
var vozReg=[];
function registoVoz(m){vozReg.push(m);if(vozReg.length>1)return;   /* fica no painel.log (para perceber o que correu mal) */
  setTimeout(function(){var l=vozReg.splice(0);fetch('/api/voz/registo',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({linhas:l})}).catch(function(){});},400);}
function enviarPedido(tx){V.ultimoPedido=tx;mostrarAssist('pensar',tx,'');tocou();
  fetch('/api/voz',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texto:tx})})
    .then(function(r){return r.json();}).then(function(r){mostrarAssist('falar',tx,r.texto);fazerAcao(r.acao);
      falar(r.fala||r.texto,function(){V.ocupado=false;fecharDepois(tempoFecho(r.texto));});})
    .catch(function(){erroAssist(tr('Sem ligação ao painel'));});}
function fazerAcao(a){if(!a)return;tocou();
  if(a.acao==='abrir'){if(S.vista!==a.vista)abrir(a.vista);if(a.vista==='def')carregarDef();
    if(a.vista==='pc')fetch('/api/pc/verificar',{method:'POST'}).catch(function(){});}
  else if(a.acao==='fechar')voltar();
  else if(a.acao==='dia'){if(S.sel!==a.k){S.sel=null;escolherDia(a.k);}}
  else if(a.acao==='alarmes'){S.alK='';if(S.vista!=='alarme')abrir('alarme');setTimeout(atualizar,300);}}

/* falar: a voz portuguesa do Android (pelo Chrome). Antes de alguem tocar no ecra o Chrome nao deixa a pagina falar;
   nesse caso, se houver Termux:API, fala o Termux. */
function vozesPt(){var vs=[];try{vs=speechSynthesis.getVoices();}catch(e){}
  return vs.filter(function(v){return (v.lang||'').replace('_','-').toLowerCase()==='pt-pt';});}
function vozPt(){if(V.vozPt)return V.vozPt;var vs=vozesPt(),i,m=null,qual=(S.def&&S.def.v&&S.def.v.voz_escolha)||V.cfg.voz||'';
  for(i=0;i<vs.length;i++){if(vs[i].name===qual){m=vs[i];break;}if(!m||(vs[i].localService&&!m.localService))m=vs[i];}
  if(vs.length)V.vozPt=m;return m;}
function vozNum(k,c){var v=S.def&&S.def.v&&S.def.v[k];return v?v/100:(V.cfg[c]||1);}
function falarServidor(t){fetch('/api/voz/falar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texto:t})}).catch(function(){});}
/* dizer: a voz do Chrome. fim(true) quando acaba; fim(false, porque) se nao deu (sem toque no ecra, nao comecou...) */
function dizer(t,limite,fim,inicio){var feito=false,tm=0,u,acaba=function(ok,porque){if(feito)return;feito=true;clearTimeout(tm);fim(ok,porque);};
  if(!window.speechSynthesis||!window.SpeechSynthesisUtterance)return acaba(false,'o Chrome não tem voz');
  if(V.vozBloqueada)return acaba(false,'o Chrome só deixa falar depois de um toque no ecrã');
  try{u=new SpeechSynthesisUtterance(t);var vz=vozPt();u.lang='pt-PT';if(vz)u.voice=vz;
    u.rate=vozNum('voz_velocidade','vel');u.pitch=vozNum('voz_tom','tom');
    u.onstart=function(){clearTimeout(tm);if(inicio)inicio();
      tm=setTimeout(function(){acaba(true);},Math.min(30000,4000+t.length*110));};   /* as vezes o Android nao avisa o fim */
    u.onend=function(){acaba(true);};
    u.onerror=function(e){var er=e&&e.error;if(er==='interrupted'||er==='canceled'){feito=true;clearTimeout(tm);return;}
      if(er==='not-allowed'){V.vozBloqueada=true;return acaba(false,'o Chrome só deixa falar depois de um toque no ecrã');}
      acaba(false,'erro da voz: '+er);};
    tm=setTimeout(function(){try{speechSynthesis.cancel();}catch(x){}
      V.vozBloqueada=true;                                    /* ate ao proximo toque no ecra, fala logo o Termux */
      acaba(false,'a voz do Chrome não começou');},limite);
    if(speechSynthesis.speaking||speechSynthesis.pending)speechSynthesis.cancel();
    speechSynthesis.speak(u);}catch(e){acaba(false,'erro da voz: '+e);}}
function falar(t,depois){var feito=false,est=Math.min(25000,1500+t.length*70),t0=Date.now();
  var acabou=function(){if(feito)return;feito=true;clearTimeout(V.tFala);if(depois)depois();retomarChamada();};
  if(!V.cfg.falar||!t){if(t)semVoz();return acabou();}
  silenciarChamada();                                         /* enquanto fala, nao se ouve a si propria */
  V.tFala=setTimeout(acabou,est+8000);
  dizer(t,2500,function(ok,porque){if(ok)return acabou();
      if(V.cfg.tts){registoVoz('falei pelo Termux ('+porque+')'+(V.tCalou?', '+(Date.now()-V.tCalou)+' ms depois de te calares':''));V.tCalou=0;falarServidor(t);clearTimeout(V.tFala);V.tFala=setTimeout(acabou,est);}
      else{registoVoz('não consegui falar ('+porque+')');semVoz();acabou();}},
    function(){var a=Date.now();registoVoz('comecei a falar '+(a-t0)+' ms depois de ter a resposta'
      +(V.tCalou?' ('+(a-V.tCalou)+' ms depois de te calares)':''));V.tCalou=0;});}
if(window.speechSynthesis&&speechSynthesis.addEventListener)speechSynthesis.addEventListener('voiceschanged',function(){V.vozPt=undefined;
  if(S.vista==='def'&&!S.defEq&&!(document.activeElement&&document.activeElement.tagName==='INPUT'))vistaDefinicoes();});

/* chamar por «Painel»: o Vosk ouve so essa palavra, no proprio telemovel. Para gastar pouco, so lhe passa o som
   quando ha alguem a falar perto (o resto do tempo so mede o volume). */
function nomeVoz(){return V.cfg.nome||'Painel';}
function chaveNome(){return nomeVoz().toLowerCase().replace(/\s+/g,' ').trim();}
function gramatica(){var n=chaveNome();return JSON.stringify([n,'olá '+n,'ei '+n,'[unk]']);}
function temNome(t){return (' '+String(t||'').toLowerCase()+' ').indexOf(' '+chaveNome()+' ')>=0;}
function estadoChamada(e,erro){var k=V.k,A=$('#assist'),antes=k.estado;k.estado=e;k.erro=erro||'';var l=$('#dvoz');if(l)l.textContent=textoChamada();
  if(e==='toque'&&!V.ocupado){mostrarAssist('espera','','');if(antes!=='toque')registoVoz('à espera de um toque no ecrã: o Chrome não deixa ouvir antes');}
  else if(A&&A.classList.contains('espera'))mostra(A,false);}
function textoChamada(){var k=V.k,ligado=S.def&&S.def.v?S.def.v.voz_chamar:V.cfg.chamar;
  if(!ligado)return tr('Desligado: o microfone não está a ouvir.');
  if(!V.cfg.instalado)return tr('Falta instalar, no Termux: ')+'python painel.py --voz instalar';
  return {preparar:tr('A preparar… (da primeira vez demora um pouco)'),
    ouvir:tr('A ouvir. Diz «{n}» e faz o pedido.').replace('{n}',nomeVoz())+(V.cfg.nuvem?'':' '+tr('Para perceber melhor, no Termux: ')+'python painel.py --voz gemini'),
    toque:tr('Toca no ecrã uma vez para eu começar a ouvir.'),erro:tr('Não está a funcionar: ')+k.erro}[k.estado]||tr('A começar…');}
function carregarVosk(){var k=V.k;if(k.pModelo)return k.pModelo;estadoChamada('preparar');
  k.pModelo=new Promise(function(sim,nao){if(window.Vosk)return sim();var sc=document.createElement('script');
      sc.src='/voz/vosk.js?v='+V.cfg.v;sc.onload=function(){sim();};sc.onerror=function(){nao(new Error(tr('não consegui carregar o reconhecedor')));};
      document.head.appendChild(sc);})
    .then(function(){return new Promise(function(sim,nao){var m=new Vosk.Model(location.origin+'/voz/modelo-pt.tar.gz?v='+V.cfg.v),t;
      t=setTimeout(function(){nao(new Error(tr('o modelo demorou demasiado a carregar')));},240000);
      m.on('load',function(x){clearTimeout(t);if(x.result)sim(m);else nao(new Error(tr('o modelo não carregou')));});
      m.on('error',function(x){clearTimeout(t);nao(new Error(x.error||tr('o modelo não carregou')));});});})
    .then(function(m){k.modelo=m;return m;});
  k.pModelo.catch(function(e){k.pModelo=null;estadoChamada('erro',String(e&&e.message||e));});
  return k.pModelo;}
function ligarMic(){var k=V.k;if(k.stream)return Promise.resolve();
  return navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}})
    .then(function(st){k.stream=st;var C=window.AudioContext||window.webkitAudioContext,src;
      if(!k.ctx){try{k.ctx=new C({sampleRate:16000});}catch(e){k.ctx=new C();}}      /* 16 kHz: 3 vezes menos trabalho */
      try{src=k.ctx.createMediaStreamSource(st);}catch(e){try{k.ctx.close();}catch(x){}k.ctx=new C();src=k.ctx.createMediaStreamSource(st);}
      k.taxa=k.ctx.sampleRate;k.npre=Math.ceil(0.4*k.taxa/2048);
      var pr=k.ctx.createScriptProcessor(2048,1,1);pr.onaudioprocess=processarAudio;
      src.connect(pr);pr.connect(k.ctx.destination);k.no={src:src,pr:pr};
      k.ctx.onstatechange=function(){if(k.ctx&&k.ctx.state==='running'&&k.estado==='toque')estadoChamada('ouvir');};
      if(k.ctx.state==='suspended')k.ctx.resume().catch(function(){});});}
function desligarMic(){var k=V.k;if(k.no){try{k.no.src.disconnect();k.no.pr.disconnect();}catch(e){}k.no.pr.onaudioprocess=null;k.no=null;}
  if(k.stream){k.stream.getTracks().forEach(function(x){x.stop();});k.stream=null;}}
/* O reconhecedor (no telemovel) pode ser mais lento do que o som: conta-se o que lhe foi dado e o que ja respondeu.
   Cada frase so lhe da os primeiros 2 s (o «Painel» vem no inicio) e, se ele estiver atrasado, a frase salta-se:
   assim nunca acumula atraso (era isso que fazia demorar a responder ou nao responder). */
var SEG_MAX=2000,ATRASO_MAX=1200;
function darVosk(b){var k=V.k;k.rec.acceptWaveformFloat(b,k.taxa);k.fila.push(Date.now());}
function contaVosk(){var k=V.k,t=k.fila.shift();if(t)k.atraso=Date.now()-t;}
function atrasoVosk(){var k=V.k,a=Date.now();
  if(k.fila.length&&a-k.fila[0]>10000){registoVoz('o reconhecedor deixou de responder há 10 s: recomeço');k.fila=[];}
  return k.fila.length?a-k.fila[0]:0;}
function fimFrase(){var k=V.k,g=k.seg;k.seg=null;k.parcial=0;
  if(g&&g.ms&&k.rec){try{k.rec.retrieveFinalResult();k.fila.push(Date.now());}catch(x){}}}
function processarAudio(e){var k=V.k,d=e.inputBuffer.getChannelData(0),s=0,i,agora,c,ms,novo=false,g,dar;
  if(k.modo==='pedido'){if(k.cmd){k.cmd.acceptWaveformFloat(d,k.taxa);for(i=0;i<d.length;i+=8)if(Math.abs(d[i])>k.pico)k.pico=Math.abs(d[i]);}return;}
  for(i=0;i<d.length;i+=4)s+=d[i]*d[i];var rms=Math.sqrt(s/(d.length/4)),fala=rms>Math.max(k.chao*2.5,0.004);
  k.chao=rms<k.chao?k.chao*0.8+rms*0.2:k.chao*0.995+rms*0.005;               /* ruido de fundo do quarto */
  agora=Date.now();if(fala)k.falou=agora;
  if(k.modo==='gravar')return gravarPedaco(d,fala,agora);
  if(k.modo!=='palavra'||k.pausa||!k.rec)return;
  c=new Float32Array(d);ms=d.length/k.taxa*1000;
  if(fala&&!k.seg){novo=true;k.seg={ms:0,fala:agora,falaMs:0,saltar:atrasoVosk()>ATRASO_MAX};k.utt=k.pre.slice();k.uttFala=0;
    if(k.seg.saltar&&!(k.saltadas++%10))registoVoz('o reconhecedor está '+atrasoVosk()+' ms atrasado: não ouço esta frase');}
  if(k.seg){g=k.seg;if(fala){g.fala=agora;g.falaMs+=ms;k.uttFala=g.falaMs;}
    k.utt.push(c);if(k.utt.length*d.length>12*k.taxa)k.utt.shift();
    dar=g.saltar?[]:(novo?k.pre.slice(-2):[]);if(!g.saltar&&g.ms<SEG_MAX)dar.push(c);   /* ao reconhecedor so 0,25 s de antes: chega mais depressa a palavra */
    for(i=0;i<dar.length&&k.seg===g&&k.modo==='palavra';i++){g.ms+=ms;darVosk(dar[i]);}   /* pode chamar ja (chamado) */
    if(k.seg===g&&agora-g.fala>=(g.saltar||g.ms>=SEG_MAX?400:900))fimFrase();}
  k.pre.push(c);if(k.pre.length>(k.npre||3))k.pre.shift();}
/* depois de «Painel»: grava ate o pedido acabar. Serve dizer tudo de seguida («Painel, que horas sao?») ou com uma pausa
   («Painel» ... «que horas sao?»). Acaba quando, depois de haver pedido, ha 0,9 s de silencio. */
function duracaoMs(ps,taxa){var n=0;(ps||[]).forEach(function(p){n+=p.length;});return n/taxa*1000;}
function gravarPedido(repetir){var k=V.k,a=Date.now(),falava=a-(k.falou||0)<350,utt=repetir?[]:(k.utt||[]),antes=repetir?0:k.uttFala;
  V.ocupado=true;calarVoz();silenciarChamada();clearTimeout(V.tFecho);
  mostrarAssist('ouvir',repetir?tr('Diz o pedido…'):tr('A ouvir…'),'');
  k.g={pedacos:utt.slice(),t0:a,silencio:falava?0:(k.falou||a),pausa:!falava,cont:0,nova:0,pedido:false,repetiu:!!repetir,
       antes:duracaoMs(utt,k.taxa),avisou:false,ultFala:k.falou||a,esp:null};
  if(!repetir)fetch('/api/voz/aquecer',{method:'POST'}).catch(function(){});   /* abre ja a ligacao a Google */
  k.modo='gravar';
  if(!falava&&antes>=1300)return acabarGravacao('já tinha acabado');   /* disse tudo antes de eu dar por ela */
  registoVoz(repetir?'a gravar outra vez':'a gravar o pedido ('+(falava?'ainda a falar':'calado há '+(a-k.falou)+' ms')+')');
  if(repetir)avisar(tr('Não percebi. Diz outra vez.'));}
/* «Sim?»: diz-se quando, depois de «Painel», a pessoa espera. O som continua a ser gravado (pode comecar a falar por
   cima), mas a propria voz nao conta como pedido. Sem voz no Chrome, fica so o icone (sem bips). */
function avisar(t){var k=V.k,g=k.g;if(!g)return;g.avisou=true;g.aviso=Date.now();g.durante=0;g.ini=0;
  dizer(t||tr('Sim?'),1500,function(ok,porque){if(k.g!==g)return;if(!ok)registoVoz('não disse «Sim?» ('+porque+'): só o ícone');
      setTimeout(function(){if(k.g!==g)return;var a=Date.now(),eco=g.ini?a-g.ini:0;g.aviso=0;g.t0=a;g.pausa=true;g.nova=0;g.cont=0;
        if(g.durante>=eco+500){g.pedido=true;registoVoz('falou por cima do aviso');}      /* comecou o pedido durante o «Sim?» */
        if(!g.silencio&&a-(k.falou||0)>300)g.silencio=a;},ok?250:200);},
    function(){g.ini=Date.now();registoVoz('disse «Sim?» '+(g.ini-g.aviso)+' ms depois');});}
function gravarPedaco(d,fala,agora){var k=V.k,g=k.g,ms=d.length/k.taxa*1000;if(!g)return;
  g.pedacos.push(new Float32Array(d));
  if(g.aviso){if(fala)g.durante+=ms;return;}                 /* a dizer «Sim?»: grava, mas nao conta */
  if(fala){g.ultFala=agora;if(g.esp)cancelarAntecipada(g);
    if(g.silencio&&agora-g.silencio>=300)g.pausa=true;g.silencio=0;
    if(g.pausa)g.nova+=ms;else g.cont+=ms;
    if(g.nova>=250||g.cont>=800)g.pedido=true;}
  else if(!g.silencio)g.silencio=agora;
  /* mal se cala, o pedido ja vai sendo percebido; se voltar a falar, deita-se fora. Aos 0,7 s de silencio acaba. */
  if(g.pedido&&g.silencio&&!g.esp&&V.cfg.nuvem&&agora-g.silencio>=250)antecipar(g);
  if(g.pedido&&g.silencio&&agora-g.silencio>=700)return acabarGravacao('calou-se');
  if(!g.pedido&&!g.avisou&&!g.verif&&g.silencio&&agora-g.silencio>=450)     /* disse o nome e ficou a espera */
    return V.cfg.nuvem&&!g.repetiu?verificarNome(g):avisar();
  if(!g.pedido&&agora-g.t0>=6000&&!(g.verif&&!g.avisou)){if(!g.avisou)return acabarGravacao('sem pedido');
    registoVoz('não disse nada depois do aviso');return fecharAssist();}
  if(agora-g.t0>=10000)acabarGravacao('máximo');}
function fazerWav(ps,taxa){var n=0,i,j,o=0;ps.forEach(function(p){n+=p.length;});var x=new Float32Array(n);
  ps.forEach(function(p){x.set(p,o);o+=p.length;});
  var r=16000/taxa,m=Math.floor(n*r),y=new Int16Array(m),v,ini,fim,s;
  for(i=0;i<m;i++){if(taxa===16000)v=x[i];
    else{ini=Math.floor(i/r);fim=Math.max(ini+1,Math.min(n,Math.floor((i+1)/r)));s=0;for(j=ini;j<fim;j++)s+=x[j];v=s/(fim-ini);}
    v=Math.max(-1,Math.min(1,v||0));y[i]=v<0?v*32768:v*32767;}
  var b=new ArrayBuffer(44+m*2),dv=new DataView(b),w=function(p,t){for(var q=0;q<t.length;q++)dv.setUint8(p+q,t.charCodeAt(q));};
  w(0,'RIFF');dv.setUint32(4,36+m*2,true);w(8,'WAVE');w(12,'fmt ');dv.setUint32(16,16,true);dv.setUint16(20,1,true);
  dv.setUint16(22,1,true);dv.setUint32(24,16000,true);dv.setUint32(28,32000,true);dv.setUint16(32,2,true);dv.setUint16(34,16,true);
  w(36,'data');dv.setUint32(40,m*2,true);new Int16Array(b,44).set(y);return b;}
/* tira o silencio do principio e do fim (menos para enviar e para a Google ouvir) */
function cortarSilencio(ps){var k=V.k,lim=Math.max(k.chao*2.5,0.004),i,j,s,d,ini=-1,fim=-1;
  for(i=0;i<ps.length;i++){d=ps[i];s=0;for(j=0;j<d.length;j+=8)s+=d[j]*d[j];if(Math.sqrt(s/(d.length/8))>lim){if(ini<0)ini=i;fim=i;}}
  return ini<0?ps:ps.slice(Math.max(0,ini-2),Math.min(ps.length,fim+3));}
function transcreverWav(wav,ctl){return fetch('/api/voz/ouvir?so=texto',{method:'POST',headers:{'Content-Type':'audio/wav'},body:wav,
  signal:ctl?ctl.signal:undefined}).then(function(r){return r.json();});}
function antecipar(g){var ctl=window.AbortController?new AbortController():null;
  g.esp={t:Date.now(),ctl:ctl,p:transcreverWav(fazerWav(cortarSilencio(g.pedacos),V.k.taxa),ctl)};g.esp.p.catch(function(){});}
function cancelarAntecipada(g){if(g.esp&&g.esp.ctl){try{g.esp.ctl.abort();}catch(e){}}g.esp=null;g.cancelou=(g.cancelou||0)+1;}
/* Antes de dizer «Sim?», confirma com a Google que foi mesmo o nome (o reconhecedor do telemovel as vezes confunde-o
   com um ruido ou com outra palavra: assim um falso alarme fica calado, sem «Sim?» nem bips). Continua a gravar. */
function verificarNome(g){var k=V.k;g.verif=Date.now();
  transcreverWav(fazerWav(cortarSilencio(g.pedacos),k.taxa)).then(function(r){if(r.erro)throw {msg:r.erro};
      return fetch('/api/voz/pedido',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ouvi:r.ouvi||''})})
        .then(function(x){return x.json();});})
    .then(function(r){if(k.g!==g||!V.ocupado)return;
      if(r.ignorar){registoVoz('falso alarme (ouvi «'+(r.ouvi||'')+'»): fico calado');return fecharAssist();}
      registoVoz('confirmei o nome em '+(Date.now()-g.verif)+' ms');
      if(g.pedido){g.avisou=true;return;}                   /* entretanto comecou o pedido: continua a gravar */
      if(r.so_chamada)return avisar();
      k.g=null;k.modo='palavra';responderVoz(r,g);})         /* o pedido ja vinha junto */
    .catch(function(){if(k.g===g&&!g.avisou&&!g.pedido)avisar();});}   /* sem Internet: avisa na mesma */
function responderVoz(r,g){
  if(r.erro)return erroAssist(tr('Não consegui perceber: ')+r.erro);
  if(r.ignorar){registoVoz('ignorado: «'+(r.ouvi||'')+'»');return fecharAssist();}   /* nao era comigo */
  if(r.so_chamada)return g.repetiu?erroAssist(tr('Não ouvi o pedido.')):gravarPedido(true);
  V.ultimoPedido=r.ouvi;mostrarAssist('falar',r.ouvi,r.texto);fazerAcao(r.acao);
  falar(r.fala||r.texto,function(){V.ocupado=false;fecharDepois(tempoFecho(r.texto));});}
function acabarGravacao(motivo){var k=V.k,g=k.g;if(!g)return;k.g=null;k.modo='palavra';
  var ps=cortarSilencio(g.pedacos),esp=g.esp,a=Date.now();V.tCalou=g.ultFala||a;
  registoVoz('gravei '+(Math.round(duracaoMs(ps,k.taxa)/100)/10)+' s ('+motivo+'; antes '+Math.round(g.antes||0)+' ms, seguido '+Math.round(g.cont)
    +' ms, depois da pausa '+Math.round(g.nova)+' ms'+(esp?'; já ia a ser percebido há '+(a-esp.t)+' ms':'')+(g.cancelou?'; '+g.cancelou+'× voltou a falar':'')+')');
  mostrarAssist('pensar',tr('A perceber…'),'');
  (esp?esp.p:transcreverWav(fazerWav(ps,k.taxa))).then(function(r){if(!V.ocupado)return null;
      if(r.erro)throw {msg:r.erro};
      return fetch('/api/voz/pedido',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({ouvi:r.ouvi||'',chamado:!!(g.avisou||g.repetiu)})}).then(function(x){return x.json();});})
    .then(function(r){if(!r||!V.ocupado)return;responderVoz(r,g);})
    .catch(function(e){if(!V.ocupado)return;erroAssist(e&&e.msg?tr('Não consegui perceber: ')+e.msg:tr('Sem ligação ao painel'));});}
function chamado(n){var k=V.k,a=Date.now();if(V.ocupado||k.pausa||a-k.ultimo<3000)return;
  if(k.uttFala<300){                                         /* som curto demais para ser o nome: um estalo, um ruido */
    if(a-(k.falou||0)<250&&(n||0)<4)return setTimeout(function(){chamado((n||0)+1);},150);   /* ainda esta a falar: espera */
    k.parcial=0;return registoVoz('ignorei um som curto ('+Math.round(k.uttFala)+' ms) que parecia «'+nomeVoz()+'»');}
  k.ultimo=a;k.parcial=0;
  fimFrase();                                                /* esquece o que ja ouviu (senao a palavra voltava a disparar) */
  registoVoz('ouvi «'+nomeVoz()+'» (o reconhecedor deu por ela '+k.atraso+' ms depois do som)');tocou();
  if(V.cfg.nuvem&&k.stream)gravarPedido();else ouvirPedido();}
function iniciarChamada(){var k=V.k;if(!V.cfg.chamar||!V.cfg.instalado||k.iniciando||V.ocupado||document.hidden)return;
  if(k.rec&&k.stream){k.pausa=false;return estadoChamada(k.ctx&&k.ctx.state==='suspended'?'toque':'ouvir');}
  if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia)return estadoChamada('erro',tr('este navegador não deixa usar o microfone'));
  k.iniciando=true;
  carregarVosk().then(function(m){return ligarMic().then(function(){
      if(!k.rec){k.rec=new m.KaldiRecognizer(k.taxa,gramatica());k.rec.setWords(true);k.recNome=chaveNome();
        k.rec.on('partialresult',function(x){contaVosk();   /* com a nuvem a confirmar, responde a 1.a leitura; sem ela, a 2.a */
          if(temNome((x.result||{}).partial)){if(++k.parcial>=(V.cfg.nuvem?1:2))chamado();}else k.parcial=0;});
        k.rec.on('result',function(x){contaVosk();var r=x.result||{},ws=r.result||[],ok=false;k.parcial=0;
          ws.forEach(function(w){if(w.word===chaveNome()&&(w.conf==null||w.conf>=0.6))ok=true;});
          if(ok||((!ws.length||chaveNome().indexOf(' ')>0)&&temNome(r.text)))chamado();});}
      if(V.ocupado||!V.cfg.chamar||document.hidden){desligarMic();return;}
      k.pausa=false;estadoChamada(k.ctx.state==='suspended'?'toque':'ouvir');});})
    .catch(function(e){if(V.k.estado!=='erro')estadoChamada('erro',e&&e.name==='NotAllowedError'?tr('sem autorização para usar o microfone'):String(e&&e.message||e));})
    .then(function(){k.iniciando=false;});}
function pausarChamada(){var k=V.k;k.pausa=true;fimFrase();if(k.modo!=='pedido')desligarMic();}
function retomarChamada(){if(V.ocupado)return;if(V.cfg.chamar&&V.cfg.instalado)iniciarChamada();}
function pararChamada(){var k=V.k;pausarChamada();desligarMic();if(k.rec){try{k.rec.remove();}catch(e){}k.rec=null;}k.fila=[];
  if(k.modelo){try{k.modelo.terminate();}catch(e){}k.modelo=null;k.pModelo=null;}
  if(k.ctx){try{k.ctx.close();}catch(e){}k.ctx=null;}estadoChamada('');}
function vozConfig(c){if(!c)return;var k=JSON.stringify(c);if(k===V.cfgK)return;V.cfgK=k;
  var antes=V.cfg;V.cfg=c;if(antes.voz!==c.voz)V.vozPt=null;
  if(c.chamar&&c.instalado){if((antes.v!==c.v&&V.k.modelo)||(V.k.rec&&V.k.recNome!==chaveNome()))pararChamada();iniciarChamada();}
  else if(V.k.rec||V.k.modelo||V.k.estado)pararChamada();
  var l=$('#dvoz');if(l)l.textContent=textoChamada();}
document.addEventListener('pointerdown',function(){var k=V.k;V.vozBloqueada=false;   /* o Chrome so deixa ouvir/falar depois de um toque */
  if(k.ctx&&k.ctx.state==='suspended')k.ctx.resume().then(function(){if(k.estado==='toque')estadoChamada('ouvir');}).catch(function(){});},true);
$('#assist').onclick=function(e){e.stopPropagation();if(this.classList.contains('espera'))return;fecharAssist();};   /* tocar no icone cancela */

/* ================= botoes (quais e por que ordem: nas Definicoes) ================= */
var BOT={pc:{el:'#bpc',vista:'pc',p:P_PC},github:{el:'#bgh',vista:'github',
  p:'M16.9 11a5 5 0 0 0-9.8 0H2v2h5.1a5 5 0 0 0 9.8 0H22v-2h-5.1zM12 15c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3z'},
  alarme:{el:'#bal',vista:'alarme',p:P_AL}};
function desenharBotoes(l){if(!l)return;var k=JSON.stringify(l);if(k===S.botoesK)return;S.botoesK=k;S.botoes=l;
  var A=$('.atalhos'),id;
  for(id in BOT){var b=$(BOT[id].el);mostra(b,l.indexOf(id)>=0);
    if(l.indexOf(id)<0&&S.vista===BOT[id].vista){S.vista=null;desenharVista();}}   /* botao escondido: fecha a vista dele */
  l.forEach(function(i){if(BOT[i])A.appendChild($(BOT[i].el));});                 /* poe-nos pela ordem escolhida */
  mostra(A,l.length>0);ajustarRelogio();}

/* ================= definicoes ================= */
var NUM={noite_espera_min:[0,60,1,' min'],pc_verificar_min:[1,60,1,' min'],calendario_min:[5,240,5,' min'],tempo_min:[10,240,10,' min'],
  meses_agenda:[1,12,1,''],brilho_noite:[1,100,5,' %'],brilho_transicao_min:[0,240,10,' min'],futebol_seg:[3,60,1,' s'],
  soneca_min:[1,30,1,' min'],alarme_max_min:[1,60,1,' min'],brilho_dia:[5,100,5,' %'],voz_velocidade:[60,150,5,' %'],voz_tom:[60,150,5,' %']};
var ICO_MENOS=svg(20,'M19 13H5v-2h14v2z'),ICO_MAIS2=svg(20,'M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z');
function hhmm(m){m=((m%1440)+1440)%1440;return p2(Math.floor(m/60))+':'+p2(m%60);}
function minDe(t){var p=String(t||'00:00').split(':');return (+p[0])*60+(+p[1]);}
function valorTxt(k){var v=S.def.v[k];if((k==='voz_velocidade'||k==='voz_tom')&&+v===100)return tr('Normal');if(NUM[k])return v+NUM[k][3];return v||'';}
function dSec(t){return '<div class="dsec">'+t+'</div>';}
function dRow(tit,sub,dir,extra){return '<div class="dr'+(extra||'')+'"><div class="dtx"><b>'+tit+'</b>'+(sub?'<small>'+sub+'</small>':'')+'</div>'+(dir||'')+'</div>';}
function dSw(id,on){return '<button class="sw'+(on?' on':'')+'" data-liga="'+id+'" aria-label="Ligar ou desligar"><i></i></button>';}
function dStp(k){return '<div class="stp"><button data-num="'+k+',-1" aria-label="Menos">'+ICO_MENOS+'</button><span id="dv_'+k+'">'+esc(valorTxt(k))
  +'</span><button data-num="'+k+',1" aria-label="Mais">'+ICO_MAIS2+'</button></div>';}
function dTx(k,ph,extra){return '<input class="din" data-tx="'+k+'" value="'+esc(S.def.v[k]||'')+'" placeholder="'+esc(ph)+'" autocomplete="off" spellcheck="false"'+(extra||'')+'>';}
var ICO_REFR=svg(18,'M17.65 6.35A7.96 7.96 0 0 0 12 4a8 8 0 1 0 7.73 10h-2.08A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z');
function linhaAtualizacao(){var a=S.def.atual||{},inf=(a.info||'').split('|'),hv=a.t?tr(' · visto às ')+hm(new Date(a.t)):'';
  if(!a.modo)return dRow(tr('Atualizações'),tr('Escreve o repositório em baixo para o painel ver se há versões novas'));
  if(a.estado==='a_procurar')return dRow(tr('Atualizações'),tr('A procurar…'));
  if(a.estado==='a_instalar')return dRow(tr('A atualizar…'),tr('O painel reinicia-se sozinho dentro de segundos'));
  if(a.estado==='nova')return dRow(tr('Há uma versão nova'),esc(inf[0]+(inf[1]?' · '+inf[1]:'')),
    '<button class="bton pri" data-instalar="1">'+tr('Atualizar')+'</button>',' nova');
  if(a.estado==='erro')return dRow(tr('Não consegui ver se há versões novas'),esc(a.erro||''),'<button class="bton" data-procurar="1">'+tr('Tentar')+'</button>');
  return dRow(a.estado==='atual'?tr('Tens a versão mais recente'):tr('Atualizações'),a.estado==='atual'?tr('Pelo GitHub')+hv:tr('Pelo GitHub'),
    '<button class="bton" data-procurar="1">'+tr('Procurar')+'</button>');}
/* a voz: o Chrome no Android so tem uma por lingua (a escolhida nas Definicoes do Android); noutros pode haver varias */
var ICO_SOM=svg(18,'M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05c1.48-.73 2.5-2.25 2.5-4.02z');
function linhaVoz(){var vs=vozesPt(),vz=vozPt(),nome=vz&&vs.length>1?vz.name:tr('Voz do Android');
  return dRow(tr('Voz'),esc(nome)+(vs.length>1?'':' · '+tr('Para outras vozes: Definições do Android → Saída de texto para voz')),
    (vs.length>1?'<button class="bton" data-mudarvoz="1">'+tr('Mudar')+'</button> ':'')+'<button class="bton" data-ouvirvoz="1">'+ICO_SOM+tr('Ouvir')+'</button>');}
function vistaDefinicoes(){var D=S.def,v,h='',cmd=function(c){return tr('No Termux: <code>python painel.py ')+c+'</code>';};
  if(!D)return painelAberto(tr('Definições'),'<div class="pc"><div class="pcs">'+tr('A carregar…')+'</div></div>');
  v=D.v;
  h+=dSec(tr('Painel'))+'<div class="dg">'
    +dRow(tr('Língua'),'','<div class="seg"><button data-lingua="pt"'+(L==='pt'?' class="on"':'')+'>Português</button>'
      +'<button data-lingua="en"'+(L==='en'?' class="on"':'')+'>English</button></div>')
    +dRow(tr('Atualizar os dados'),tr('Calendário, tempo e GitHub'),'<button class="bton" data-refrescar="1">'+ICO_REFR+tr('Agora')+'</button>')
    +linhaAtualizacao()
    +((D.atual||{}).modo!=='git'?dRow(tr('Repositório'),tr('No GitHub, onde procurar versões novas'),dTx('github_repo',tr('utilizador/nome'))):'')
    +dRow(tr('Versão instalada'),esc(D.versao))+'</div>';
  var lb=v.botoes,nomes={};(D.botoes_todos||[]).forEach(function(x){nomes[x.id]=x.nome;});
  h+=dSec(tr('Botões'))+'<div class="dg">';
  lb.forEach(function(id,i){h+=dRow(svg(20,BOT[id].p)+esc(tr(nomes[id])),'','<div class="ord">'
    +'<button data-bmov="'+id+',-1" aria-label="Para cima"'+(i===0?' disabled':'')+'>'+svg(20,'M12 8l-6 6 1.41 1.41L12 10.83l4.59 4.58L18 14z')+'</button>'
    +'<button data-bmov="'+id+',1" aria-label="Para baixo"'+(i===lb.length-1?' disabled':'')+'>'+svg(20,'M16.59 8.59 12 13.17 7.41 8.59 6 10l6 6 6-6z')+'</button></div>'
    +dSw('b_'+id,true));});
  (D.botoes_todos||[]).forEach(function(x){if(lb.indexOf(x.id)<0)h+=dRow(svg(20,BOT[x.id].p)+esc(tr(x.nome)),tr('Escondido'),dSw('b_'+x.id,false));});
  h+='</div>';
  h+=dSec(tr('Ecrã'))+'<div class="dg">'
    +dRow(tr('Proteção do ecrã'),tr('Mexe tudo 1 ou 2 píxeis de vez em quando'),dSw('protecao',v.protecao_ecra))
    +dRow(tr('Apagar à noite'),tr('Se o PC estiver desligado'),dSw('noite',!!v.noite_inicio))
    +(v.noite_inicio?dRow(tr('Das'),'',dStp('noite_inicio'))+dRow(tr('Até às'),'',dStp('noite_fim')):'')
    +dRow(tr('Apagar de dia'),tr('Se o PC estiver desligado'),dSw('dia',!!v.dia_inicio))
    +(v.dia_inicio?dRow(tr('Das'),'',dStp('dia_inicio'))+dRow(tr('Até às'),'',dStp('dia_fim')):'')
    +dRow(tr('Esperar'),tr('Depois de o PC desligar'),dStp('noite_espera_min'))+'</div>';
  h+=dSec(tr('Brilho'))+'<div class="dg">'
    +dRow(tr('Automático de dia'),'',dSw('bauto',v.brilho_dia==='auto'))
    +(v.brilho_dia!=='auto'?dRow(tr('Brilho de dia'),'',dStp('brilho_dia')):'')
    +dRow(tr('Baixar ao fim do dia'),tr('Desce aos poucos até ao brilho da noite'),dSw('tarde',!!v.brilho_inicio))
    +(v.brilho_inicio?dRow(tr('A partir das'),'',dStp('brilho_inicio'))+dRow(tr('Brilho da noite'),'',dStp('brilho_noite'))
      +dRow(tr('Demora a descer'),'',dStp('brilho_transicao_min')):'')+'</div>';
  h+=dSec(tr('Computador'))+'<div class="dg">'
    +dRow(tr('Placa de rede'),tr('MAC, para o ligar'),dTx('pc_mac','AA:BB:CC:DD:EE:FF'))
    +dRow(tr('Verificar a cada'),'IP: '+esc(D.pc_ip||'—'),dStp('pc_verificar_min'))+'</div>';
  h+=dSec(tr('Tempo'))+'<div class="dg">'
    +dRow(tr('Localidade'),'',dTx('tempo',tr('Ex.: Porto')))+dRow(tr('Atualizar a cada'),'',dStp('tempo_min'))+'</div>';
  h+=dSec(tr('Calendário'))+'<div class="dg">';
  D.calendarios.forEach(function(c,i){h+=dRow(tr('Calendário ')+(i+1),esc(c));});
  h+=dRow(D.calendarios.length?tr('Juntar outro'):tr('Ligar o Google Calendar'),tr('O endereço é secreto: ')+cmd('--calendario'))
    +dRow(tr('Meses que se podem ver'),'',dStp('meses_agenda'))+dRow(tr('Ler a cada'),'',dStp('calendario_min'))+'</div>';
  h+=dSec('GitHub')+'<div class="dg">'
    +dRow(tr('Utilizador'),'Token: '+(D.token_gh?tr('sim'):tr('não'))+' · '+cmd('--github token'),dTx('github',tr('o_teu_utilizador')))+'</div>';
  h+=dSec(tr('Futebol'))+'<div class="dg">';
  v.futebol.forEach(function(e,i){var n=e.ligas.length;
    h+=dRow(esc(e.nome),n+(n===1?tr(' competição'):tr(' competições')),dSw('eq'+i,e.ativo),' lk" data-eq="'+i);});
  h+=(v.futebol.length<6?'<div class="dr lk" data-eq="-1"><span class="dmais">'+ICO_MAIS2+tr('Juntar equipa')+'</span></div>':'')
    +dRow(tr('Em jogo, ver a cada'),'',dStp('futebol_seg'))+'</div>';
  h+=dSec(tr('Assistente'))+'<div class="dg">'
    +dRow(tr('Assistente de voz'),'<span id="dvoz">'+esc(textoChamada())+'</span>',dSw('voz_chamar',v.voz_chamar))
    +dRow(tr('Nome'),tr('A palavra para o chamar'),dTx('voz_nome','Painel'))
    +linhaVoz()
    +dRow(tr('Velocidade'),'',dStp('voz_velocidade'))+dRow(tr('Tom'),tr('Mais grave ou mais agudo'),dStp('voz_tom'))+'</div>';
  h+=dSec(tr('Despertadores'))+'<div class="dg">'
    +dRow(tr('Adiar'),'',dStp('soneca_min'))+dRow(tr('Calar ao fim de'),'',dStp('alarme_max_min'))+'</div>';
  var antes=$('#vista .defs'),topo=antes?antes.scrollTop:0;   /* volta ao mesmo sitio da lista */
  painelAberto(tr('Definições'),'<div class="defs">'+h+'</div>','');
  $('#vista .defs').scrollTop=topo;}
function vistaEquipa(){var e=S.defEq.e,ch='';
  S.def.ligas.forEach(function(l){ch+='<button class="chip'+(e.ligas.indexOf(l.slug)>=0?' on':'')+'" data-lg="'+esc(l.slug)+'">'+esc(l.nome)+'</button>';});
  painelAberto(S.defEq.i>=0?tr('Equipa'):tr('Nova equipa'),'<div class="defs">'+dSec(tr('Equipa'))+'<div class="dg">'
    +dRow(tr('Nome'),'','<input class="din" data-eqc="nome" value="'+esc(e.nome)+'" placeholder="Ex.: Benfica" autocomplete="off">')
    +dRow(tr('Número na ESPN'),tr('No endereço da equipa (…/id/437/…)'),
      '<input class="din" data-eqc="id" value="'+esc(e.id)+'" placeholder="Ex.: 437" inputmode="numeric" autocomplete="off">')+'</div>'
    +dSec(tr('Competições'))+'<div class="chips">'+ch+'</div>'
    +'<div class="acoes">'+(S.defEq.i>=0?'<button class="btxt" data-eqapagar="1">'+tr('Apagar')+'</button>':'')
    +'<button class="bfil" data-eqguardar="1">'+tr('Guardar')+'</button></div></div>','');}
function avisoDef(t,erro){var l=$('#vista .vl');if(!l)return;l.textContent=t;l.classList.toggle('erro',!!erro);
  clearTimeout(S.defAv);S.defAv=setTimeout(function(){var m=$('#vista .vl');if(m){m.textContent='';m.classList.remove('erro');}},erro?7000:2500);}
var pendDef={},tDef=0;
function guardarDef(o,redesenhar,ja){var k;for(k in o)pendDef[k]=o[k];clearTimeout(tDef);   /* junta os toques seguidos num so pedido */
  tDef=setTimeout(function(){var d=pendDef;pendDef={};
    fetch('/api/definicoes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})
      .then(function(r){return r.json();}).then(function(r){
        if(!r.v){avisoDef(tr(r.erro)||tr('Não consegui guardar'),true);return;}
        var ok=r.ok,erro=r.erro;delete r.ok;delete r.erro;S.def=r;
        if(!ok){if(S.vista==='def'&&!S.defEq)vistaDefinicoes();avisoDef(tr(erro),true);return;}
        if(r.voz)vozConfig(r.voz);
        if(redesenhar&&S.vista==='def'&&!S.defEq)vistaDefinicoes();
        avisoDef(tr('Guardado'));setTimeout(atualizar,1500);if('github_repo' in d)setTimeout(function(){seguirAtualizacao(0);},400);})
      .catch(function(){avisoDef(tr('Sem ligação ao painel'),true);});},ja?0:700);}
function carregarDef(){fetch('/api/definicoes').then(function(r){return r.json();}).then(function(r){S.def=r;
  if(S.vista==='def'&&!S.defEq)vistaDefinicoes();}).catch(function(){});}
function passoDef(k,d){var v=S.def.v,n,c;tocou();
  if(NUM[k]){c=NUM[k];n=(k==='brilho_dia'&&v[k]==='auto')?60:+v[k];n=Math.max(c[0],Math.min(c[1],n+d*c[2]));
    if(k!=='brilho_dia'&&n%c[2]&&c[2]>1)n=Math.round(n/c[2])*c[2];v[k]=n;}
  else v[k]=hhmm(minDe(v[k])+d*15);                       /* horas: de 15 em 15 min */
  var el=$('#dv_'+k);if(el)el.textContent=valorTxt(k);var o={};o[k]=v[k];guardarDef(o);}
var repD=0;
$('#vista').addEventListener('pointerdown',function(e){var b=e.target.closest?e.target.closest('[data-num]'):null;if(!b)return;
  e.preventDefault();clearTimeout(repD);var p=b.getAttribute('data-num').split(','),k=p[0],d=+p[1];passoDef(k,d);
  repD=setTimeout(function r(){passoDef(k,d);repD=setTimeout(r,110);},450);});
['pointerup','pointercancel'].forEach(function(t){document.addEventListener(t,function(){clearTimeout(repD);});});
$('#vista').addEventListener('change',function(e){var t=e.target;if(!t.getAttribute||!S.def)return;
  var k=t.getAttribute('data-tx');if(!k)return;var o={};o[k]=t.value.trim();S.def.v[k]=o[k];avisoDef(tr('A guardar…'));guardarDef(o,true,true);});
$('#vista').addEventListener('keydown',function(e){if(e.key==='Enter'&&e.target.blur)e.target.blur();});   /* Concluido = guardar */
$('#vista').addEventListener('input',function(e){tocou();var t=e.target,c=t.getAttribute&&t.getAttribute('data-eqc');
  if(c&&S.defEq)S.defEq.e[c]=t.value.trim();});
var tAtual=0;
function seguirAtualizacao(n){clearTimeout(tAtual);      /* enquanto procura/instala, pergunta de 1,5 em 1,5 s */
  fetch('/api/atualizacao').then(function(r){return r.json();}).then(function(a){if(!S.def)return;S.def.atual=a;
    $('#bdef').classList.toggle('novo',a.estado==='nova');
    if(S.vista==='def'&&!S.defEq)vistaDefinicoes();
    if((a.estado==='a_procurar'||a.estado==='a_instalar')&&n<60)tAtual=setTimeout(function(){seguirAtualizacao(n+1);},1500);})
    .catch(function(){if(n<60)tAtual=setTimeout(function(){seguirAtualizacao(n+1);},3000);});}   /* a reiniciar: tenta outra vez */
function pedirAtualizacao(acao){tocou();
  fetch('/api/atualizacao',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({acao:acao})})
    .then(function(r){return r.json();}).then(function(a){S.def.atual=a;vistaDefinicoes();seguirAtualizacao(0);
      if(acao==='instalar'){var tI=setInterval(atualizar,2500);setTimeout(function(){clearInterval(tI);},90000);}})   /* recarrega mal o painel volte */
    .catch(function(){avisoDef(tr('Sem ligação ao painel'),true);});}
function cliqueDefinicoes(e){var t=function(s){return e.target.closest(s);},b,v=S.def&&S.def.v;if(!v)return false;
  if((b=t('[data-ouvirvoz]'))){V.vozBloqueada=false;falar(tr('Chamo-me {n}. É assim que eu falo.').replace('{n}',v.voz_nome||nomeVoz()));return true;}
  if((b=t('[data-mudarvoz]'))){var vs=vozesPt(),at=vozPt(),i=Math.max(0,vs.indexOf(at)),nv=vs[(i+1)%vs.length];
    if(nv){v.voz_escolha=nv.name;V.vozPt=null;guardarDef({voz_escolha:nv.name},true);V.vozBloqueada=false;
      falar(tr('Chamo-me {n}. É assim que eu falo.').replace('{n}',v.voz_nome||nomeVoz()));}return true;}
  if((b=t('[data-refrescar]'))){tocou();b.classList.add('gira');fetch('/api/calendario/atualizar',{method:'POST'}).catch(function(){});
    avisoDef(tr('A atualizar…'));setTimeout(atualizar,1500);setTimeout(atualizar,5000);
    setTimeout(function(){b.classList.remove('gira');avisoDef(tr('Atualizado'));atualizar();},9000);return true;}
  if(t('[data-procurar]')){pedirAtualizacao('procurar');return true;}
  if((b=t('[data-lingua]'))){var lg=b.getAttribute('data-lingua');tocou();if(lg===L)return true;   /* muda e recarrega a pagina */
    fetch('/api/definicoes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lingua:lg})})
      .then(function(){location.reload();}).catch(function(){avisoDef(tr('Sem ligação ao painel'),true);});return true;}
  if((b=t('[data-bmov]'))){var pm=b.getAttribute('data-bmov').split(','),l3=v.botoes.slice(),a=l3.indexOf(pm[0]),z=a+(+pm[1]);tocou();
    if(a<0||z<0||z>=l3.length)return true;l3.splice(a,1);l3.splice(z,0,pm[0]);v.botoes=l3;desenharBotoes(l3);
    vistaDefinicoes();guardarDef({botoes:l3});return true;}
  if(t('[data-instalar]')){pedirAtualizacao('instalar');return true;}
  if((b=t('[data-liga]'))){var id=b.getAttribute('data-liga'),o={};tocou();
    if(id==='noite'){o.noite_inicio=v.noite_inicio?null:'23:30';o.noite_fim=v.noite_inicio?null:'07:30';}
    else if(id==='dia'){o.dia_inicio=v.dia_inicio?null:'08:00';o.dia_fim=v.dia_inicio?null:'17:00';}
    else if(id==='tarde')o.brilho_inicio=v.brilho_inicio?null:'21:00';
    else if(id==='bauto')o.brilho_dia=v.brilho_dia==='auto'?60:'auto';
    else if(id==='protecao'){o.protecao_ecra=!v.protecao_ecra;S.protecao=o.protecao_ecra;deslocar();}
    else if(id==='voz_chamar'){o[id]=!v[id];v[id]=o[id];var c2=JSON.parse(JSON.stringify(V.cfg));c2.chamar=o[id]&&c2.instalado;vozConfig(c2);}
    else if(id.indexOf('b_')===0){var bi=id.slice(2),bl=v.botoes.slice(),bp=bl.indexOf(bi);
      if(bp>=0)bl.splice(bp,1);else bl.push(bi);o.botoes=bl;desenharBotoes(bl);}
    else if(id.indexOf('eq')===0){var ie=+id.slice(2),le=JSON.parse(JSON.stringify(v.futebol));le[ie].ativo=!le[ie].ativo;o.futebol=le;}
    for(var k in o)v[k]=o[k];vistaDefinicoes();guardarDef(o,true,true);return true;}
  if((b=t('[data-eq]'))){var j=+b.getAttribute('data-eq'),x=j>=0?v.futebol[j]:{id:'',nome:'',ligas:[],ativo:true};tocou();
    S.defEq={i:j,e:JSON.parse(JSON.stringify(x))};desenharVista();return true;}
  if((b=t('[data-lg]'))){var g=b.getAttribute('data-lg'),LG=S.defEq.e.ligas,q=LG.indexOf(g);tocou();
    if(q>=0)LG.splice(q,1);else LG.push(g);b.classList.toggle('on',q<0);return true;}
  if(t('[data-eqguardar]')||t('[data-eqapagar]')){var l2=JSON.parse(JSON.stringify(v.futebol)),E=S.defEq;tocou();
    if(t('[data-eqapagar]'))l2.splice(E.i,1);else if(E.i>=0)l2[E.i]=E.e;else l2.push(E.e);
    fetch('/api/definicoes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({futebol:l2})})
      .then(function(r){return r.json();}).then(function(r){if(!r.ok){avisoDef(tr(r.erro)||tr('Não consegui guardar'),true);return;}
        delete r.ok;delete r.erro;S.def=r;
        S.defEq=null;desenharVista();avisoDef(tr('Guardado'));setTimeout(atualizar,1500);})
      .catch(function(){avisoDef(tr('Sem ligação ao painel'),true);});return true;}
  return false;}

/* ================= mes ================= */
function limitesMes(){var a=inicioMes(new Date()),n=S.cal?S.cal.meses:3;
  return [new Date(a.getFullYear(),a.getMonth()-1,1),new Date(a.getFullYear(),a.getMonth()+n,1)];}
function desenharMes(){
  var agora=new Date(),hoje=chave(agora);if(!S.mes)S.mes=inicioMes(agora);
  var m=S.mes,desl=(m.getDay()+6)%7,ini=mais(m,-desl),dias=new Date(m.getFullYear(),m.getMonth()+1,0).getDate();
  var sem=Math.ceil((desl+dias)/7),h='';
  $('#mtit').innerHTML='<b>'+ML[m.getMonth()].charAt(0).toUpperCase()+ML[m.getMonth()].slice(1)+'</b>'
    +(m.getFullYear()!==agora.getFullYear()?'<span>'+m.getFullYear()+'</span>':'');
  for(var w=0;w<sem;w++){h+='<div class="sl">';
    for(var i=0;i<7;i++){var d=mais(ini,w*7+i),k=chave(d),l=S.idx[k]||[],pts='';
      for(var j=0;j<l.length&&j<3;j++)pts+='<i style="background:'+esc(l[j].c)+'"></i>';
      h+='<button class="dd'+(d.getMonth()!==m.getMonth()?' fora':'')+(k===hoje?' hoje':'')+(k===S.sel?' sel':'')
        +'" data-k="'+k+'"><span class="n">'+d.getDate()+'</span><span class="pts">'+pts+'</span></button>';}
    h+='</div>';}
  $('#grelha').innerHTML=h;
  var lim=limitesMes();$('#ant').disabled=m<=lim[0];$('#seg').disabled=m>=lim[1];}
function estadoCab(){var c=S.cal,e=$('#est'),t='';
  if(c&&c.configurado&&c.ok===false&&(S.evs.length||c.t))t=tr('Sem ligação ao Google: ')+(c.erro||'');
  e.innerHTML=t?ICO_NUVEM:'';e.title=t;}

/* ================= toques ================= */
function tocou(){S.toque=Date.now();}
function botoes(){$('#bpc').classList.toggle('ativo',S.vista==='pc');$('#tempo').classList.toggle('ativo',S.vista==='tempo');$('#bgh').classList.toggle('ativo',S.vista==='github');
  $('#bal').classList.toggle('ativo',S.vista==='alarme');
  desenharJogo();}
function voltar(){S.sel=null;S.vista=null;S.alEd=null;S.defEq=null;S.prevDia=null;if(document.activeElement&&document.activeElement.blur)document.activeElement.blur();S.mes=null;S.toque=0;botoes();desenharMes();desenharQuadro();reposAssist();}
function fechar(){S.sel=null;S.vista=null;S.alEd=null;S.defEq=null;botoes();desenharMes();desenharQuadro();reposAssist();}
function abrir(v){tocou();S.vista=S.vista===v?null:v;S.alEd=null;S.defEq=null;S.prevDia=null;if(S.sel){S.sel=null;desenharMes();}botoes();desenharQuadro();reposAssist();}
function escolherDia(k){tocou();var d=dloc(k);S.sel=(S.sel===k)?null:k;S.vista=null;botoes();
  if(d.getMonth()!==S.mes.getMonth()||d.getFullYear()!==S.mes.getFullYear()){
    var lim=limitesMes(),m=inicioMes(d);if(m>=lim[0]&&m<=lim[1])S.mes=m;}
  desenharMes();desenharQuadro();}
$('#bpc').onclick=function(){abrir('pc');
  if(S.vista==='pc'){fetch('/api/pc/verificar',{method:'POST'}).catch(function(){});
    setTimeout(atualizar,12000);setTimeout(atualizar,33000);}};
$('#bgh').onclick=function(){abrir('github');};
$('#bal').onclick=function(){abrir('alarme');};
$('#tempo').onclick=function(){abrir('tempo');};
$('#bdef').onclick=function(){abrir('def');carregarDef();};
$('#grelha').onclick=function(e){var b=e.target.closest?e.target.closest('.dd'):null;if(b)escolherDia(b.getAttribute('data-k'));};
$('#evs').onclick=function(e){if(!e.target.closest)return;if(e.target.closest('[data-ligar]')){ligarPC();return;}
  var q=e.target.closest('[data-pd]');if(q){tocou();S.prevDia=+q.getAttribute('data-pd');desenharAgenda();return;}   /* um dia: as horas */
  if(e.target.closest('[data-prevvolta]')){tocou();S.prevDia=null;desenharAgenda();return;}                        /* volta aos 7 dias */
  var r=e.target.closest('[data-k]');if(r)escolherDia(r.getAttribute('data-k'));};
function mudarMes(n){tocou();var m=S.mes,lim=limitesMes(),x=new Date(m.getFullYear(),m.getMonth()+n,1);
  if(x<lim[0]||x>lim[1])return;S.mes=x;desenharMes();}
$('#ant').onclick=function(){mudarMes(-1);};$('#seg').onclick=function(){mudarMes(1);};
$('#mtit').onclick=voltar;
$('#vista').onclick=function(e){if(!e.target.closest)return;
  if(e.target.closest('[data-fechar]')){if(S.alEd||S.defEq){S.alEd=null;S.defEq=null;tocou();desenharVista();}else fechar();return;}   /* nos editores, o X volta a lista */
  if(S.vista==='alarme'&&cliqueAlarmes(e))return;
  if(S.vista==='def'&&cliqueDefinicoes(e))return;
  var q=e.target.closest('[data-g]');if(q){tocou();dicaGitHub(q.getAttribute('data-g'));}};
function ligarPC(){tocou();S.pcErro='';if(S.pcp){S.pcp.a_ligar=true;S.pc='';}desenharAgenda();   /* responde logo, sem esperar */
  fetch('/api/pc/ligar',{method:'POST'}).then(function(r){return r.json();}).then(function(r){
    if(!r.ok){if(S.pcp){S.pcp.a_ligar=false;S.pc='';}S.pcErro=r.erro||tr('Erro desconhecido');desenharAgenda();
      setTimeout(function(){S.pcErro='';desenharAgenda();},10000);}
  }).catch(function(){}).then(function(){setTimeout(atualizar,800);});}

/* ================= dados: um pedido a cada 30 s (os eventos e o GitHub so vem quando mudam) ================= */
function pedir(url,ms){var c=window.AbortController?new AbortController():null,t;   /* fetch que desiste ao fim de ms */
  return Promise.race([fetch(url,c?{signal:c.signal}:{}),new Promise(function(_,nao){t=setTimeout(function(){if(c)c.abort();nao(new Error('tempo'));},ms);})])
    .then(function(r){clearTimeout(t);return r.json();},function(e){clearTimeout(t);throw e;});}
var aPedir=false;
function atualizar(){if(aPedir)return;aPedir=true;
  pedir('/api/tudo?rev='+S.rev+'&grev='+S.grev,20000).then(function(r){aPedir=false;
    if(r.versao!==S.ver||(r.lingua&&r.lingua!==L)){location.reload();return;}
    if(S.protecao!==r.protecao){S.protecao=r.protecao;deslocar();}
    S.falhas=0;modoDescanso(false);$('#bdef').classList.toggle('novo',!!r.atualizacao);
    if(!pendDef.botoes)desenharBotoes(r.botoes);desenharPC(r.pc);desenharGitHub(r.github);desenharTempo(r.tempo);
    if(r.futebol&&(!S.fut||r.futebol.rev!==S.fut.rev))desenharJogo(r.futebol);
    desenharAlarmes(r.alarmes);vozConfig(r.voz);
    vigiarJogo();
    if(r.ecra!==S.ecra){S.ecra=r.ecra;acordado();}
    var c=r.cal,antes=S.cal?[S.cal.configurado,S.cal.ok,S.cal.erro,S.cal.t].join('|'):'',novos=!!c.eventos;
    if(novos){preparar(c.eventos);S.rev=c.rev;delete c.eventos;}
    S.cal=c;
    if(novos)desenharMes();
    if(novos||antes!==[c.configurado,c.ok,c.erro,c.t].join('|'))desenharAgenda();
    estadoCab();
  }).catch(function(){aPedir=false;if(++S.falhas>=2)modoDescanso(true);});}   /* painel parado: so hora e dia */

/* ================= ecra: inteiro (toca na hora) e sempre ligado (exceto a noite) ================= */
$('#relogio').onclick=function(){var el=document.documentElement;
  if(document.fullscreenElement||document.webkitFullscreenElement){(document.exitFullscreen||document.webkitExitFullscreen).call(document);return;}
  var rq=el.requestFullscreen||el.webkitRequestFullscreen;if(!rq)return;
  var lock=function(){try{screen.orientation.lock('landscape').catch(function(){});}catch(e){}};
  var p=rq.call(el);if(p&&p.then)p.then(lock);else lock();};
var trinco=null;
function acordado(){
  if(S.ecra===false){if(trinco){try{trinco.release();}catch(e){}trinco=null;}return;}   /* noite: o Android pode apagar o ecra */
  try{if(navigator.wakeLock&&!trinco)navigator.wakeLock.request('screen').then(function(t){trinco=t;
    t.addEventListener('release',function(){trinco=null;});}).catch(function(){});}catch(e){}}
document.addEventListener('visibilitychange',function(){if(!document.hidden){acordado();atualizar();vigiarJogo();retomarChamada();}
  else{if(V.ocupado)fecharAssist();pausarChamada();}});
document.addEventListener('contextmenu',function(e){e.preventDefault();});
document.addEventListener('selectstart',function(e){if(e.target.tagName!=='INPUT')e.preventDefault();});
window.addEventListener('resize',function(){ajustarRelogio();if(S.vista==='github')desenharVista();});

if(L==='en'){var sp=document.querySelectorAll('.sem span');for(var i=0;i<7;i++)sp[i].textContent='MTWTFSS'.charAt(i);}
$('#tqp').textContent=tr('Parar');$('#tqs').textContent=tr('Despertador');
relogio();ajustarRelogio();desenharMes();atualizar();acordado();
if(document.fonts&&document.fonts.ready)document.fonts.ready.then(ajustarRelogio);
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(function(){});
function aoMinuto(){relogio();setTimeout(aoMinuto,60050-Date.now()%60000);}   /* acorda so quando o minuto muda */
aoMinuto();setInterval(relogio,5000);setInterval(atualizar,30000);
</script></body></html>
"""


if __name__ == "__main__":
    if "--calendario" in sys.argv:
        i = sys.argv.index("--calendario")
        sys.exit(configurar_calendario(sys.argv[i + 1:]))
    if "--tempo" in sys.argv:
        i = sys.argv.index("--tempo")
        sys.exit(configurar_tempo(sys.argv[i + 1:]))
    if "--noite" in sys.argv:
        i = sys.argv.index("--noite")
        sys.exit(configurar_noite(sys.argv[i + 1:]))
    if "--ecra" in sys.argv:
        i = sys.argv.index("--ecra")
        alvo = (sys.argv[i + 1:] or ["teste"])[0].lower()
        if alvo not in ("teste", "ligar", "desligar"):
            print("Uso: python painel.py --ecra teste   (ou ligar / desligar)")
            sys.exit(1)
        sys.exit(testar_ecra(alvo))
    if "--tarde" in sys.argv:
        i = sys.argv.index("--tarde")
        sys.exit(configurar_tarde(sys.argv[i + 1:]))
    if "--futebol" in sys.argv:
        sys.exit(configurar_futebol(sys.argv[sys.argv.index("--futebol") + 1:]))
    if "--alarme" in sys.argv:
        sys.exit(configurar_alarme(sys.argv[sys.argv.index("--alarme") + 1:]))
    if "--dia" in sys.argv:
        sys.exit(configurar_dia(sys.argv[sys.argv.index("--dia") + 1:]))
    if "--github" in sys.argv:
        sys.exit(configurar_github(sys.argv[sys.argv.index("--github") + 1:]))
    if "--ligar" in sys.argv:
        cfg = load_cfg()
        i = sys.argv.index("--ligar")
        if i + 1 < len(sys.argv):
            if not normalizar_mac(sys.argv[i + 1]):
                print("Endereço inválido. Exemplo: python painel.py --ligar AA:BB:CC:DD:EE:FF")
                sys.exit(1)
            gravar_cfg("pc_mac", normalizar_mac(sys.argv[i + 1]))
            cfg = load_cfg()
        try:
            print(f"Sinal enviado para {ligar_pc(cfg)}. O PC deve ligar-se dentro de segundos.")
        except Exception as e:  # noqa: BLE001
            print("Não deu:", e)
            sys.exit(1)
        sys.exit(0)
    if "--brilho" in sys.argv:
        i = sys.argv.index("--brilho")
        alvo = (sys.argv[i + 1:] or [""])[0].lower()
        if alvo != "auto" and not (alvo.isdigit() and int(alvo) <= 100):
            print("Uso: python painel.py --brilho 30   (0-100 %, ou auto)")
            sys.exit(1)
        sys.exit(0 if enviar_brilho(alvo if alvo == "auto" else int(alvo), detalhado=True) else 1)
    if "--voz" in sys.argv:
        sys.exit(configurar_voz(sys.argv[sys.argv.index("--voz") + 1:]))
    if "--arranque" in sys.argv:
        sys.exit(configurar_arranque(sys.argv[1:]))
    cfg = load_cfg()
    if "--testar" in sys.argv:
        ip, mac = cfg.get("pc_host"), normalizar_mac(cfg.get("pc_mac"))
        if not ip_valido(ip):
            print("Falta o IP do PC (pc_host) no config.json.")
            sys.exit(1)
        print("A ver se o PC responde (até 30 s)...")
        ok, onde = verificar(cfg, confirmar=True, procurar=True)
        if ok is None:
            print("Este Android não deixa ver a rede; o modo noite fica só pelas horas.")
            sys.exit(1)
        if onde != ip:
            gravar_cfg("pc_host", onde)
            print(f"O PC mudou de IP ({ip} -> {onde}); já guardei o novo.")
        print(f"PC ligado ({onde}, {mac or 'placa de rede ainda não guardada'})." if ok else
              f"O PC ({ip}) não respondeu: está desligado.")
        if not mac:
            print("Para o poderes ligar pelo painel: python painel.py --ligar <MAC>")
        sys.exit(0)
    def sair(*_):
        os._exit(0)

    limpar_cfg_antiga()
    signal.signal(signal.SIGTERM, sair)
    signal.signal(signal.SIGHUP, sair)
    carregar_cache(cfg)
    for parte in (loop_pc, loop_cal, loop_tempo, loop_ecra, loop_github, loop_futebol, loop_alarmes,
                  loop_atualizacoes, loop_medir_gemini, vigiar_ficheiro):
        em_fundo(parte)
    host = "0.0.0.0" if cfg["aberto_na_rede"] else "127.0.0.1"
    print(f"Painel {VERSAO_NOME} em http://localhost:{cfg['porta_painel']}  (Ctrl+C para parar)")
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)   # sem uma linha no registo por cada pedido
    app.run(host=host, port=int(cfg["porta_painel"]), threaded=True)
