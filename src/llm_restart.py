
# reiniciar_llama.py
# Uso no Colab: %run -i reiniciar_llama.py
#
# Configuração via .env (ver config.py): LLAMA_PORTA, LLAMA_CTX_SIZE,
# LLAMA_PARALELO, LLAMA_LOG, LLM_KEY.

import secrets
import subprocess
import time

import psutil
import requests

from config import CONFIG

# =========================================================
# CONFIGURAÇÕES (vindas do .env / config.py)
# =========================================================

HOST = CONFIG.llama_host
PORT = CONFIG.llama_porta
CTX_SIZE = CONFIG.llama_ctx_size
PARALLEL = CONFIG.llama_paralelo

LOG = CONFIG.llama_log
HEALTH_URL = f"http://{HOST}:{PORT}/health"

# Reutiliza a chave anterior, se existir
LLM_KEY = CONFIG.llm_key or globals().get("LLM_KEY") or secrets.token_urlsafe(32)

# =========================================================
# LOCALIZAR LLAMA-SERVER
# =========================================================

processo = next(
    (
        p for p in psutil.process_iter(["name"])
        if p.info["name"] == "llama-server"
    ),
    None
)

if processo is None:
    raise RuntimeError(
        "llama-server não está em execução. "
        "Inicie-o primeiro pela célula original."
    )

# Preservar comando, diretório e ambiente
comando = processo.cmdline()
pasta = processo.cwd()
ambiente = processo.environ()

# =========================================================
# REMOVER PARÂMETROS QUE SERÃO SUBSTITUÍDOS
# =========================================================

parametros_substituir = {
    "--api-key": 1,
    "--ctx-size": 1,
    "-c": 1,
    "--parallel": 1,
    "--cache-type-k": 1,
    "--cache-type-v": 1,
}

novo_comando = []
i = 0

while i < len(comando):
    argumento = comando[i]

    if argumento in parametros_substituir:
        i += 1 + parametros_substituir[argumento]
        continue

    novo_comando.append(argumento)
    i += 1

# =========================================================
# APLICAR CONFIGURAÇÕES ATUALIZADAS
# =========================================================

novo_comando += [
    "--ctx-size", str(CTX_SIZE),
    "--parallel", str(PARALLEL),
    "--cache-type-k", "q8_0",
    "--cache-type-v", "q8_0",
    "--api-key", LLM_KEY,
]

# =========================================================
# ENCERRAR PROCESSO ANTERIOR
# =========================================================

print("Encerrando llama-server anterior...")

processo.terminate()

try:
    processo.wait(timeout=15)
except psutil.TimeoutExpired:
    processo.kill()
    processo.wait(timeout=5)

# =========================================================
# INICIAR NOVO SERVIDOR
# =========================================================

print(f"Iniciando llama-server com contexto {CTX_SIZE:,}...")

with open(LOG, "w") as log:
    llama = subprocess.Popen(
        novo_comando,
        cwd=pasta,
        env=ambiente,
        stdout=log,
        stderr=subprocess.STDOUT
    )

# Disponibilizar variáveis no notebook
globals()["LLM_KEY"] = LLM_KEY
globals()["LLAMA_PROCESS"] = llama

# =========================================================
# AGUARDAR SERVIDOR
# =========================================================

print("Aguardando carregamento do modelo...")

limite = time.time() + 300
servidor_pronto = False

while time.time() < limite:

    if llama.poll() is not None:
        break

    try:
        resposta = requests.get(
            HEALTH_URL,
            timeout=3
        )

        if resposta.status_code == 200:
            servidor_pronto = True
            break

    except requests.RequestException:
        pass

    time.sleep(3)

# =========================================================
# RESULTADO
# =========================================================

if servidor_pronto:
    print("\n" + "=" * 45)
    print("LLAMA-SERVER INICIADO COM SUCESSO")
    print("=" * 45)
    print("Endereço:", HEALTH_URL)
    print("Contexto:", f"{CTX_SIZE:,} tokens")
    print("Paralelismo:", PARALLEL)
    print("Cache K:", "q8_0")
    print("Cache V:", "q8_0")
    print("API Key:", LLM_KEY)
    print("PID:", llama.pid)
    print("Log:", LOG)

else:
    raise RuntimeError(
        f"Falha ao iniciar llama-server. "
        f"Verifique o log: {LOG}"
    )
