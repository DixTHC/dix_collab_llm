"""Configuração central do projeto via arquivo .env.

Prioridade (a primeira que existir vence):
    1. Variáveis já presentes no ambiente (ex.: definidas no Colab/OS);
    2. Arquivo .env no diretório deste módulo (src/.env);
    3. Arquivo .env no diretório de trabalho (CWD);
    4. Valores padrão definidos abaixo.

Uso:
    from config import CONFIG
    print(CONFIG.api_porta)          # 7171
    print(CONFIG.api_prefixo)        # "/api"

Não depende de pacotes externos: o carregador é um parser simples de
`CHAVE=valor`, aceitando comentários (#), aspas simples/duplas e espaços.
"""
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Valores padrão (usados quando a variável não existe em lugar nenhum)
# ---------------------------------------------------------------------------
PADRAO = {
    # API (servidor FastAPI)
    "API_PORTA": "7171",
    "API_HOST": "127.0.0.1",
    "API_MAX_STREAMS": "10",
    "API_PREFIXO": "/api",          # prefixo de todas as rotas (ex.: /api/info)
    "API_TOKEN": "",                # token exigido pelo túnel; vazio = gerado
    "API_URL_EXTERNA": "https://api.dixavado.dpdns.org",

    # Monitor de uso (intervalos e arquivos)
    "MONITOR_INTERVALO": "2.0",
    "MONITOR_ARQUIVO_USO": "/content/uso.json",
    "INFO_ARQUIVO": "/content/info.json",

    # llama-server
    "LLAMA_PORTA": "8080",
    "LLAMA_HOST": "127.0.0.1",
    "LLAMA_CTX_SIZE": "32768",
    "LLAMA_PARALELO": "1",
    "LLAMA_LOG": "/content/llama.log",
    "LLM_KEY": "",                  # chave da API do llama; vazio = gerada

    # Túnel Cloudflare
    "TUNNEL_TOKEN": "",             # chave do túnel com login; vazio = rápido
    "TUNNEL_HOSTNAME": "",          # hostname público (modo com login)
    "CLOUDFLARED_BIN": "/content/cloudflared",
    "CLOUDFLARED_LOG": "/content/cloudflared.log",

    # Diretórios
    "DIRETORIOS_RAIZ": "/content",
    "DIRETORIOS_MAX_ITENS": "2000",
}


def _parse_linha(linha):
    """Converte uma linha 'CHAVE=valor' em (chave, valor), ou None."""
    linha = linha.strip()
    if not linha or linha.startswith("#") or "=" not in linha:
        return None
    chave, _, valor = linha.partition("=")
    chave = chave.strip()
    valor = valor.strip()
    # Remove aspas simples ou duplas ao redor do valor
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("'", '"'):
        valor = valor[1:-1]
    # Remove comentário inline precedido de espaço (ex.: 7171 # api)
    if " #" in valor:
        valor = valor.split(" #", 1)[0].rstrip()
    return chave, valor


def _arquivos_env():
    """Caminhos de .env na ordem de prioridade (existentes ou não)."""
    base = Path(__file__).resolve().parent          # src/.env
    atual = Path.cwd() / ".env"                     # CWD/.env
    return [base / ".env", atual]


def carregar_env():
    """Preenche os.environ com os valores do .env (sem sobrescrever)."""
    carregados = {}
    for arquivo in _arquivos_env():
        if not arquivo.is_file():
            continue
        with open(arquivo, encoding="utf-8") as f:
            for linha in f:
                par = _parse_linha(linha)
                if par:
                    chave, valor = par
                    carregados.setdefault(chave, valor)
    for chave, valor in carregados.items():
        os.environ.setdefault(chave, valor)


class Config:
    """Acesso tipado às configurações (int/float/str)."""

    def __init__(self):
        carregar_env()
        self._vals = {**PADRAO}
        for chave in PADRAO:
            if os.environ.get(chave):
                self._vals[chave] = os.environ[chave]

    # ---- API ----
    @property
    def api_porta(self):
        return int(self._vals["API_PORTA"])

    @property
    def api_host(self):
        return self._vals["API_HOST"]

    @property
    def api_max_streams(self):
        return int(self._vals["API_MAX_STREAMS"])

    @property
    def api_prefixo(self):
        """Prefixos normalizado: começa com '/', sem barra final ('/api')."""
        pref = self._vals["API_PREFIXO"].strip() or "/api"
        if not pref.startswith("/"):
            pref = "/" + pref
        return pref.rstrip("/")

    @property
    def api_token(self):
        return self._vals["API_TOKEN"]

    @property
    def api_url_externa(self):
        return self._vals["API_URL_EXTERNA"]

    # ---- Monitor ----
    @property
    def monitor_intervalo(self):
        return float(self._vals["MONITOR_INTERVALO"])

    @property
    def monitor_arquivo_uso(self):
        return self._vals["MONITOR_ARQUIVO_USO"]

    @property
    def info_arquivo(self):
        return self._vals["INFO_ARQUIVO"]

    # ---- llama-server ----
    @property
    def llama_porta(self):
        return int(self._vals["LLAMA_PORTA"])

    @property
    def llama_host(self):
        return self._vals["LLAMA_HOST"]

    @property
    def llama_ctx_size(self):
        return int(self._vals["LLAMA_CTX_SIZE"])

    @property
    def llama_paralelo(self):
        return int(self._vals["LLAMA_PARALELO"])

    @property
    def llama_log(self):
        return self._vals["LLAMA_LOG"]

    @property
    def llm_key(self):
        return self._vals["LLM_KEY"]

    # ---- Túnel ----
    @property
    def tunnel_token(self):
        return self._vals["TUNNEL_TOKEN"]

    @property
    def tunnel_hostname(self):
        return self._vals["TUNNEL_HOSTNAME"]

    @property
    def cloudflared_bin(self):
        return self._vals["CLOUDFLARED_BIN"]

    @property
    def cloudflared_log(self):
        return self._vals["CLOUDFLARED_LOG"]

    # ---- Diretórios ----
    @property
    def diretorios_raiz(self):
        return self._vals["DIRETORIOS_RAIZ"]

    @property
    def diretorios_max_itens(self):
        return int(self._vals["DIRETORIOS_MAX_ITENS"])

    def __repr__(self):
        chaves = "api_porta, api_prefixo, llama_porta, llama_host, monitor_intervalo"
        return f"<Config {chaves}>"


CONFIG = Config()
