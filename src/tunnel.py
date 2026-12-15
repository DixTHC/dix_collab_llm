# Cloudflare Tunnel para a API do api.py (rápido sem login, ou com a chave da sua conta)
# Execute antes: %run -i api.py   e depois: %run -i tunel.py
import os, re, secrets, subprocess, time, urllib.request
from getpass import getpass
from urllib.parse import parse_qs

from fastapi.responses import PlainTextResponse
from config import CONFIG

BIN = CONFIG.cloudflared_bin
LOG = CONFIG.cloudflared_log
FONTE = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"


class ExigirToken:
    """Aceita 'Authorization: Bearer <token>' ou '?token=<token>'."""

    def __init__(self, app, token):
        self.app, self.token = app, token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            header = dict(scope["headers"]).get(b"authorization", b"").removeprefix(b"Bearer ")
            query = parse_qs(scope["query_string"]).get(b"token", [b""])[0]
            if not any(secrets.compare_digest(v, self.token) for v in (header, query)):
                return await PlainTextResponse("Não autorizado", 401)(scope, receive, send)
        await self.app(scope, receive, send)


def escolher_tunel():
    """Pergunta o modo. Retorna (chave, hostname); (None, None) = túnel rápido."""
    print("[1] Túnel rápido (sem login, URL temporária)")
    print("[2] Túnel com login (chave da sua conta Cloudflare)")
    opcao = ""
    while opcao not in ("1", "2"):
        opcao = input("Escolha 1 ou 2: ").strip()
    if opcao == "1":
        return None, None

    entrada = os.environ.get("TUNNEL_TOKEN") or getpass("Cole a chave do túnel (fica oculta): ")
    chave = re.search(r"eyJ[\w+/=-]+", entrada)  # aceita a chave ou o comando inteiro do painel
    if not chave:
        raise ValueError("Chave inválida: ela começa com 'eyJ'.")
    host = input("Hostname público configurado (ex.: api.seudominio.com): ").strip()
    return chave.group(), re.sub(r"^https?://|/+$", "", host)


class TunelCloudflare:
    def __init__(self, porta=CONFIG.api_porta, chave=None, host=None, log=None):
        self.porta = porta
        self.chave = chave
        self.host = host
        self.log = log or CONFIG.cloudflared_log
        self.processo = None
        self.url = None

    def instalar(self):
        if not os.path.exists(BIN):
            urllib.request.urlretrieve(FONTE, f"{BIN}.tmp")
            os.chmod(f"{BIN}.tmp", 0o755)
            os.replace(f"{BIN}.tmp", BIN)

    def _comando(self):
        base = [BIN, "tunnel", "--no-autoupdate"]
        if self.chave:  # a chave vai por variável de ambiente, fora da lista de processos
            return base + ["run"], {**os.environ, "TUNNEL_TOKEN": self.chave}
        env = {k: v for k, v in os.environ.items() if k != "TUNNEL_TOKEN"}
        return base + ["--url", f"http://127.0.0.1:{self.porta}"], env

    def _verificar(self, log):
        """Retorna o endereço quando o túnel estiver pronto, senão None."""
        if self.chave:
            if "Registered tunnel connection" not in log:
                return None
            return f"https://{self.host}" if self.host else "(hostname definido no painel)"
        achado = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", log)
        return achado.group() if achado else None

    def iniciar(self, espera=45):
        self.instalar()
        comando, env = self._comando()
        with open(self.log, "w") as log:  # log em arquivo: não trava por buffer cheio
            self.processo = subprocess.Popen(comando, env=env, stdout=log, stderr=subprocess.STDOUT)
        limite = time.time() + espera
        while time.time() < limite and self.processo.poll() is None:
            with open(self.log) as log:
                self.url = self._verificar(log.read())
            if self.url:
                return self.url
            time.sleep(1)
        self.parar()
        raise RuntimeError(f"Túnel não iniciou. Confira a chave e o log em {self.log}")

    def parar(self):
        if self.processo and self.processo.poll() is None:
            self.processo.terminate()
            try:
                self.processo.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.processo.kill()


chave, host = escolher_tunel()  # pergunta antes de parar o que já está rodando

if "tunel" in globals():
    tunel.parar()
api.parar()  # o token precisa ser registrado antes de o servidor subir

# Token e chave do llama vêm do .env; gerados automaticamente se vazios.
TOKEN = CONFIG.api_token or globals().get("TOKEN") or secrets.token_urlsafe(24)
api = ServidorAPI(info, MonitorUso(intervalo=CONFIG.monitor_intervalo))
api.app.add_middleware(ExigirToken, token=TOKEN)


api.iniciar()
tunel = TunelCloudflare(api.porta, chave, host)
print("URL:  ", tunel.iniciar())
print("Token:", TOKEN)
print("Uso em tempo real:", "/api/uso (stream) ou /api/uso/atual" if chave else "/api/uso/atual")