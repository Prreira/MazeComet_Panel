"""Testes das partes que mais facilmente se estragam: as frases do assistente, a protecao de endereco e o registo.
Correr:  python testes.py     (nao mexe no teu config.json: trabalha numa copia temporaria)"""
import datetime as dt
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error

pasta = tempfile.mkdtemp()
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "painel.py"), pasta)
sys.path.insert(0, pasta)
import painel as P  # noqa: E402

falhas = []


def igual(nome, obtido, esperado):
    if obtido != esperado:
        falhas.append(f"{nome}: esperava {esperado!r}, deu {obtido!r}")


N = P.normalizar_pedido
HORAS = {"acorda-me às sete e meia": (7, 30), "despertador às 6:45": (6, 45), "às 7 da tarde": (19, 0),
         "às oito menos um quarto": (7, 45), "às oito menos dez": (7, 50), "às 8 menos 15": (7, 45),
         "às 12 menos 15 da noite": (23, 45), "às dez para as oito": (7, 50), "às oito e um quarto": (8, 15),
         "às 12 da noite": (0, 0), "às 12 e meia da noite": (0, 30), "ao meio-dia e meia": (12, 30),
         "à meia-noite e meia": (0, 30), "à uma e meia": (1, 30), "às 19h30": (19, 30), "às 24:00": None}
for frase, esperado in HORAS.items():
    igual("hora " + frase, P.achar_hora(N(frase)), esperado)
DURACOES = {"temporizador de 10 minutos": 600, "daqui a uma hora e meia": 5400, "temporizador de 1h30": 5400,
            "daqui a 1h30": 5400, "daqui a um quarto de hora": 900, "temporizador de meia hora": 1800,
            "em 45 segundos": 45, "temporizador de 2 horas e 15": 8100, "às 1h30": None}
for frase, esperado in DURACOES.items():
    igual("duracao " + frase, P.achar_duracao(N(frase)), esperado)
igual("temporizador 1h30", P.responder("temporizador de 1h30")["texto"].split(" a contar")[0], "Temporizador de 1 hora e 30 minutos")
igual("lembrete 1h30", P.responder("lembra-me daqui a 1h30 de ligar à mãe")["texto"],
      "Está bem, lembro-te de ligar à mãe daqui a 1 hora e 30 minutos.")
igual("despertador menos um quarto", P.responder("despertador às oito menos um quarto")["texto"].split(" às ")[-1], "07:45.")
hoje = dt.date(2026, 12, 20)
for frase, esperado in {"amanhã": dt.date(2026, 12, 21), "sexta": dt.date(2026, 12, 25), "dia 5": dt.date(2027, 1, 5)}.items():
    igual("dia " + frase, P.achar_dia(N(frase), hoje), esperado)

c = P.app.test_client()
igual("localhost responde", c.get("/api/definicoes", base_url="http://localhost:8080").status_code, 200)
igual("127.0.0.1 responde", c.get("/api/definicoes", base_url="http://127.0.0.1:8080").status_code, 200)
igual("endereco de fora recusado", c.get("/api/definicoes", base_url="http://evil.example:8080").status_code, 403)
igual("pedido de fora nao muda nada", c.post("/api/definicoes", json={"github_repo": "x/y"}, base_url="http://evil.example").status_code, 403)

# o pedido que muda alguma coisa so vale vindo do telemovel e da propria pagina (nao de outro site nem de outro aparelho)
for rota in ("/api/alarmes/parar", "/api/pc/ligar", "/api/voz", "/api/calendario/atualizar"):
    igual("POST de outro site " + rota, c.post(rota, json={}, headers={"Origin": "http://evil.example"}, base_url="http://localhost:8080").status_code, 403)
    igual("POST de outro aparelho " + rota, c.post(rota, json={}, environ_overrides={"REMOTE_ADDR": "192.168.1.77"}, base_url="http://localhost:8080").status_code, 403)
igual("POST da propria pagina", c.post("/api/alarmes/parar", json={}, headers={"Origin": "http://localhost:8080"}, base_url="http://localhost:8080").status_code, 200)

# despertadores: quando tocam, e uma hora absurda nao os estraga a todos
D = dt.datetime
diario = {"h": 7, "m": 0, "dias": [], "ativo": True}
igual("toca hoje", P.proximo_toque(diario, D(2026, 12, 20, 6, 59)), D(2026, 12, 20, 7, 0))
igual("toca amanha", P.proximo_toque(diario, D(2026, 12, 20, 7, 0)), D(2026, 12, 21, 7, 0))
igual("so aos sabados", P.proximo_toque(dict(diario, dias=[5]), D(2026, 12, 20, 6, 0)), D(2026, 12, 26, 7, 0))
unica = D(2026, 12, 20, 8, 30).timestamp()
igual("hora exata", P.proximo_toque({"em": unica}, D(2026, 12, 20, 8, 0)), D(2026, 12, 20, 8, 30))
igual("hora exata ja passou", P.proximo_toque({"em": unica}, D(2026, 12, 20, 9, 0)), None)
bons = P.alarmes_cfg({"alarmes": [{"id": "a", "h": 7, "m": 0, "em": 1e30}, {"id": "b", "h": 7, "m": 1, "em": "nan"},
                                  {"id": "c", "h": 7, "m": 2, "em": -5}, {"id": "d", "h": 7, "m": 3}]})
igual("hora exata absurda fica de fora", [a["id"] for a in bons], ["d"])
igual("guardar hora exata absurda", P.guardar_alarme({"h": 8, "m": 0, "em": "1e30"}), "Hora inválida.")
igual("pagina com alarmes", c.get("/api/tudo", base_url="http://localhost:8080").status_code, 200)

# janela da noite (passa da meia-noite)
igual("dentro da noite", P.janela_horas("23:30", "07:30", D(2026, 12, 20, 23, 45)), 15)
igual("fim da noite", P.janela_horas("23:30", "07:30", D(2026, 12, 21, 7, 30)), None)
igual("noite mal escrita", P.janela_horas("xx", "07:30", D(2026, 12, 21, 1, 0)), None)

# o calendario comprimido tambem tem limite depois de descomprimido
import gzip  # noqa: E402
import io  # noqa: E402
import urllib.request  # noqa: E402
bomba = gzip.compress(b"0" * (41 * 1024 * 1024))


class _R(io.BytesIO):
    headers = {"Content-Encoding": "gzip"}
    __enter__ = lambda self: self  # noqa: E731
    __exit__ = lambda self, *a: None  # noqa: E731


urllib.request.urlopen = lambda *a, **k: _R(bomba)
try:
    P.descarregar("https://exemplo.invalid/x.ics")
    igual("gzip enorme recusado", "aceitou", "recusou")
except RuntimeError:
    pass

# atualizar: so se instala a ultima versao publicada (nunca o ramo principal)
P.pedir_gh = lambda url, binario=False: (_ for _ in ()).throw(urllib.error.HTTPError(url, 404, "x", {}, None))
try:
    P.ultima_versao("a/b")
    igual("sem releases", "aceitou", "recusou")
except RuntimeError as e:
    igual("sem releases: mensagem", "Releases" in str(e), True)

# sem ligacao a lista de modelos do Gemini vem vazia: nao pode dar erro de lista
P.gravar_cfg("voz_gemini_chave", "chave-de-teste")
P.api_pedido = lambda *a, **k: (0, {})
igual("gemini sem modelos", P.perguntar_gemini("que dia e hoje"), None)

# o registo roda a 1 MB (mesmo com a saida ja aberta pelo shell, como no arranque automatico)
reg = os.path.join(pasta, "painel.log")
with open(reg, "w") as f:
    f.write("x" * 1_100_000)
subprocess.run([sys.executable, "-c", f"import sys;sys.path.insert(0,{pasta!r});import painel;painel.log('depois')"],
               stdout=open(reg, "a"), stderr=subprocess.STDOUT, check=True)
igual("registo rodou", os.path.exists(reg + ".1"), True)
igual("registo novo so tem a linha nova", open(reg).read().count("depois"), 1)

shutil.rmtree(pasta, ignore_errors=True)
print("FALHAS:", len(falhas))
for x in falhas:
    print(" -", x)
sys.exit(1 if falhas else 0)
