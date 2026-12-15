# start.py - Assistente de inicializacao do Monitor Colab (ServerPulse)
# Uso no Colab (apos clonar o repositorio):
#     cd api_collab/src
#     %run -i start.py
#
# Fluxo:
#   1) Verifica/instala dependencias (requirements.txt)
#   2) Pergunta as preferencias (modo tunel, portas, llama-server, dominios)
#   3) Inicia a API local (FastAPI em 127.0.0.1:API_PORTA)
#   4) Configura / ajusta / inicia / reinicia o llama-server
#   5) Sobe os tuneis Cloudflare (rapido ou com dominio proprio)
#      -> api.dominio para a API e llm.dominio para o llama-server
#
# As variaveis (api, tunel, llama...) ficam no namespace do notebook
# para que celulas seguintes continuem usando-as (mesmo padrao de %run -i).
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Caminhos e ambiente
# ---------------------------------------------------------------------------
SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import CONFIG, carregar_env  # noqa: E402
from monitor import agora  # noqa: E402

REQUIREMENTS = SRC / "requirements.txt"


# ---------------------------------------------------------------------------
# Helpers de interacao (Colab / terminal)
# ---------------------------------------------------------------------------
def perguntar(rotulo, padrao=None):
    """Pergunta livre com valor padrao entre colchetes."""
    sufixo = f" [{padrao}]" if padrao not in (None, "") else ""
    valor = input(f"{rotulo}{sufixo}: ").strip()
    return valor if valor else (padrao or "")


def escolher(rotulo, opcoes, padrao=1):
    """Menu numerado; retorna o indice escolhido (1-base)."""
    print(f"\n{rotulo}")
    for i, (nome, _desc) in enumerate(opcoes, 1):
        print(f"  [{i}] {nome}")
    while True:
        resp = input(f"Escolha (padrao {padrao}): ").strip()
        if not resp:
            resp = str(padrao)
        if resp.isdigit() and 1 <= int(resp) <= len(opcoes):
            return int(resp)
        print("Opcao invalida.")


def sim(rotulo, padrao=True):
    """Pergunta sim/nao."""
    sufixo = "S/n" if padrao else "s/N"
    resp = input(f"{rotulo} [{sufixo}]: ").strip().lower()
    if not resp:
        return padrao
    return resp in ("s", "sim", "y", "yes")


# ---------------------------------------------------------------------------
# Passo 1 - Dependencias
# ---------------------------------------------------------------------------
def verificar_dependencias():
    faltando = []
    for modulo in ("fastapi", "uvicorn", "psutil", "requests"):
        try:
            __import__(modulo)
        except ImportError:
            faltando.append(modulo)
    if not faltando:
        print("[OK] Dependencias presentes.")
        return
    print(f"Instalando dependencias ausentes: {', '.join(faltando)}")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q",
                           "-r", str(REQUIREMENTS)])


# ---------------------------------------------------------------------------
# Passo 2 - Configuracao (escreve o .env local)
# ---------------------------------------------------------------------------
def gravar_env(valores):
    """Atualiza src/.env preservando o restante; cria a partir do example."""
    alvo = SRC / ".env"
    if not alvo.exists() and (SRC / ".env.example").exists():
        shutil.copy(SRC / ".env.example", alvo)
    linhas = []
    if alvo.exists():
        linhas = alvo.read_text(encoding="utf-8").splitlines()
    # Substitui ou acrescenta cada CHAVE=valor
    for chave, valor in valores.items():
        if valor is None:
            continue
        novo = f"{chave}={valor}"
        achou = False
        for i, linha in enumerate(linhas):
            if re.match(rf"^{chave}\s*=", linha):
                linhas[i] = novo
                achou = True
                break
        if not achou:
            linhas.append(novo)
    alvo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    carregar_env()  # re-le o .env para o CONFIG atualizar


def configurar_ambiente():
    """Pergunta os valores principais e grava no .env."""
    print("\n" + "=" * 60)
    print("CONFIGURACAO DO AMBIENTE")
    print("=" * 60)

    porta_api = perguntar("Porta da API", str(CONFIG.api_porta))
    prefixo = perguntar("Prefixo das rotas da API", CONFIG.api_prefixo)
    intervalo = perguntar("Intervalo de coleta (s)", str(CONFIG.monitor_intervalo))

    token_api = CONFIG.api_token or perguntar("Token da API (vazio = gerar)", "")
    if not token_api:
        token_api = secrets.token_urlsafe(24)

    porta_llm = perguntar("Porta do llama-server", str(CONFIG.llama_porta))
    ctx = perguntar("Contexto do modelo (tokens)", str(CONFIG.llama_ctx_size))
    paralelo = perguntar("Paralelismo", str(CONFIG.llama_paralelo))

    gravar_env({
        "API_PORTA": porta_api,
        "API_PREFIXO": prefixo,
        "MONITOR_INTERVALO": intervalo,
        "API_TOKEN": token_api,
        "LLAMA_PORTA": porta_llm,
        "LLAMA_CTX_SIZE": ctx,
        "LLAMA_PARALELO": paralelo,
    })
    print("\n[OK] Configuracao gravada em src/.env")
    return token_api


# ---------------------------------------------------------------------------
# Passo 3 - Iniciar a API (com token protegendo as rotas via tunel)
# ---------------------------------------------------------------------------
def iniciar_api(token):
    from api import ServidorAPI  # importa apos o .env estar gravado
    from monitor import InfoHardware, MonitorUso
    from tunnel import ExigirToken

    global api, info
    if "api" in globals() and api is not None:
        try:
            api.parar()
        except Exception:
            pass

    print("\n" + "=" * 60)
    print("INICIANDO A API LOCAL")
    print("=" * 60)
    info = InfoHardware()
    info.exportar(CONFIG.info_arquivo)
    api = ServidorAPI(info, MonitorUso(intervalo=CONFIG.monitor_intervalo))
    if token:
        api.app.add_middleware(ExigirToken, token=token)
    api.iniciar()
    print("[OK] API ativa em", api.url_publica())


# ---------------------------------------------------------------------------
# Passo 4 - llama-server (configurar / ajustar / iniciar / reiniciar)
# ---------------------------------------------------------------------------
def localizar_binario_llama():
    """Caminhos comuns do binario llama-server no Colab."""
    candidatos = [
        "/content/llama.cpp/build/bin/llama-server",
        "/content/llama.cpp/llama-server",
        str(Path.home() / "llama.cpp/build/bin/llama-server"),
    ]
    for caminho in candidatos:
        if os.path.isfile(caminho):
            return caminho
    achado = shutil.which("llama-server")
    return achado


def localizar_modelo():
    """Primeiro .gguf encontrado em /content (limitado a algumas pastas)."""
    raizes = ["/content/models", "/content", str(Path.home())]
    vistos = set()
    for raiz in raizes:
        if not os.path.isdir(raiz):
            continue
        for pasta, subpastas, arquivos in os.walk(raiz):
            subpastas[:] = [s for s in subpastas
                            if s not in ("drive", "__pycache__", "node_modules")]
            if pasta in vistos or len(vistos) > 40:
                subpastas[:] = []
                continue
            vistos.add(pasta)
            for nome in arquivos:
                if nome.lower().endswith(".gguf"):
                    return os.path.join(pasta, nome)
    return None


def processo_llama():
    """Retorna o processo psutil 'llama-server' ativo, ou None."""
    import psutil
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"] == "llama-server":
                return p
        except (psutil.Error, OSError):
            continue
    return None


def configurar_llama():
    """Detecta estado e pergunta o que fazer com o llama-server."""
    print("\n" + "=" * 60)
    print("LLAMA-SERVER")
    print("=" * 60)

    import psutil
    ativo = processo_llama()
    if ativo is not None:
        print(f"-> llama-server DETECTADO (PID {ativo.pid}).")
        acao = escolher("O que deseja fazer?",
                        [("Apenas usar o que esta rodando", ""),
                         ("Ajustar e reiniciar com novos parametros", ""),
                         ("Encerrar e nao usar", "")])
        if acao == 1:
            return "usar_atual"
        if acao == 3:
            try:
                ativo.terminate()
                ativo.wait(timeout=10)
            except (psutil.Error, psutil.TimeoutExpired):
                ativo.kill()
            print("[OK] llama-server encerrado.")
            return "sem_llm"
        # acao == 2 -> reiniciar abaixo
        return reiniciar_llama(ativo)
    else:
        print("-> Nenhum llama-server ativo.")
        if not sim("Deseja iniciar o llama-server?", padrao=True):
            return "sem_llm"
        return iniciar_llama()


def comando_llama_atual(p):
    """Reaproveita o comando/cwd/ambiente do processo ativo."""
    import psutil
    try:
        return p.cmdline() or [], p.cwd(), p.environ()
    except (psutil.Error, OSError):
        return [], "/content", {}


def substituir_parametros(comando):
    """Remove os parametros que serao substituidos pelo .env."""
    remover = {"--api-key": 1, "--ctx-size": 1, "-c": 1, "--parallel": 1,
               "--cache-type-k": 1, "--cache-type-v": 1, "--port": 1, "-p": 1}
    novo, i = [], 0
    while i < len(comando):
        arg = comando[i]
        if arg in remover:
            i += 1 + remover[arg]
            continue
        novo.append(arg)
        i += 1
    return novo


def subir_llama(cmdline, cwd, env, porta, ctx, paralelo, chave, log):
    """Sobe o llama-server e aguarda o /health responder."""
    os.makedirs(os.path.dirname(log), exist_ok=True) if os.path.dirname(log) else None
    with open(log, "w") as f:
        llama = subprocess.Popen(cmdline, cwd=cwd, env=env,
                                 stdout=f, stderr=subprocess.STDOUT)
    globals()["LLAMA_PROCESS"] = llama
    globals()["LLM_KEY"] = chave

    health = f"http://{CONFIG.llama_host}:{porta}/health"
    print(f"-> Aguardando /health em {health} (max 300s)...")
    limite = time.time() + 300
    import requests
    while time.time() < limite:
        if llama.poll() is not None:
            raise RuntimeError(f"llama-server encerrou cedo. Veja {log}")
        try:
            if requests.get(health, timeout=3).status_code == 200:
                print("[OK] llama-server pronto (PID", llama.pid, ")")
                return llama
        except requests.RequestException:
            pass
        time.sleep(3)
    raise RuntimeError(f"Timeout ao aguardar o llama-server. Veja {log}")


def reiniciar_llama(p):
    """Ajusta e reinicia reaproveitando o comando do processo atual."""
    cmdline, cwd, ambiente = comando_llama_atual(p)
    if not cmdline:
        print("! Nao foi possivel ler o comando do processo; iniciando do zero.")
        return iniciar_llama()

    porta = perguntar("Porta", str(CONFIG.llama_porta))
    ctx = perguntar("Contexto (tokens)", str(CONFIG.llama_ctx_size))
    paralelo = perguntar("Paralelismo", str(CONFIG.llama_paralelo))
    chave = CONFIG.llm_key or secrets.token_urlsafe(32)

    gravar_env({"LLAMA_PORTA": porta, "LLAMA_CTX_SIZE": ctx,
                "LLAMA_PARALELO": paralelo, "LLM_KEY": chave})

    novo_comando = substituir_parametros(cmdline) + [
        "--port", str(porta),
        "--ctx-size", str(ctx),
        "--parallel", str(paralelo),
        "--cache-type-k", "q8_0",
        "--cache-type-v", "q8_0",
        "--api-key", chave,
    ]
    print(f"-> Encerrando processo atual (PID {p.pid})...")
    p.terminate()
    try:
        p.wait(timeout=15)
    except Exception:
        p.kill()
        p.wait(timeout=5)

    return subir_llama(novo_comando, cwd, ambiente, porta, ctx, paralelo,
                       chave, CONFIG.llama_log)


def iniciar_llama():
    """Inicia do zero: localiza binario e modelo e monta o comando."""
    binario = localizar_binario_llama()
    if not binario:
        caminho = perguntar("Caminho do binario llama-server (ex.: /content/llama.cpp/build/bin/llama-server)")
        if caminho and os.path.isfile(caminho):
            binario = caminho
        else:
            print("[X] Binario llama-server nao encontrado. Abortando etapa LLM.")
            return "sem_llm"

    modelo = localizar_modelo()
    if not modelo:
        modelo = perguntar("Caminho do modelo .gguf (ex.: /content/models/llama.gguf)")
    if not modelo or not os.path.isfile(modelo):
        print("[X] Modelo .gguf nao encontrado. Abortando etapa LLM.")
        return "sem_llm"

    porta = perguntar("Porta", str(CONFIG.llama_porta))
    ctx = perguntar("Contexto (tokens)", str(CONFIG.llama_ctx_size))
    paralelo = perguntar("Paralelismo", str(CONFIG.llama_paralelo))
    chave = CONFIG.llm_key or secrets.token_urlsafe(32)

    gravar_env({"LLAMA_PORTA": porta, "LLAMA_CTX_SIZE": ctx,
                "LLAMA_PARALELO": paralelo, "LLM_KEY": chave})

    comando = [binario, "-m", modelo,
               "--port", str(porta),
               "--ctx-size", str(ctx),
               "--parallel", str(paralelo),
               "--cache-type-k", "q8_0",
               "--cache-type-v", "q8_0",
               "--api-key", chave]
    return subir_llama(comando, os.path.dirname(binario), os.environ,
                       porta, ctx, paralelo, chave, CONFIG.llama_log)


# ---------------------------------------------------------------------------
# Passo 5 - Tuneis Cloudflare (rapido ou com dominio proprio)
# ---------------------------------------------------------------------------
def iniciar_tunel_rapido(porta, rotulo, log=None):
    """Tunel rapido (sem login): URL temporaria para a porta indicada."""
    from tunnel import TunelCloudflare
    tunel = TunelCloudflare(porta=porta, chave=None, host=None, log=log)
    url = tunel.iniciar()
    print(f"[OK] Tunel {rotulo}: {url}")
    return tunel, url


def iniciar_tunel_conta(porta, hostname, rotulo):
    """Tunel com login usando TUNNEL_TOKEN (ingress rules no painel)."""
    from tunnel import TunelCloudflare
    chave = re.search(r"eyJ[\w+/=-]+", CONFIG.tunnel_token)
    if not chave:
        raise RuntimeError("TUNNEL_TOKEN invalido (deve comecar com eyJ).")
    tunel = TunelCloudflare(porta=porta, chave=chave.group(), host=hostname)
    url = tunel.iniciar()
    print(f"[OK] Tunel {rotulo}: {url}")
    return tunel, url


def iniciar_tunels(llm_ativo):
    global tunel, tunel_llm
    print("\n" + "=" * 60)
    print("TUNEIS CLOUDFLARE")
    print("=" * 60)

    modo = escolher("Modo do tunel:",
                    [("Rapido (sem login, URL temporaria)", ""),
                     ("Com login (meu dominio: api.dominio / llm.dominio)", "")],
                    padrao=1)

    if modo == 1:
        tunel, url_api = iniciar_tunel_rapido(CONFIG.api_porta, "API",
                                              log=CONFIG.cloudflared_log)
        if llm_ativo:
            tunel_llm, url_llm = iniciar_tunel_rapido(
                CONFIG.llama_porta, "LLM", log=f"{CONFIG.cloudflared_log}.llm")
        return

    # Modo com login
    token = CONFIG.tunnel_token or perguntar(
        "Chave do tunel (eyJ...; cole o comando do painel se preferir)", "")
    host_api = CONFIG.tunnel_hostname or perguntar(
        "Hostname para a API (ex.: api.seudominio.com)", "")
    if token:
        gravar_env({"TUNNEL_TOKEN": token})
    if host_api:
        gravar_env({"TUNNEL_HOSTNAME": host_api})

    tunel, url_api = iniciar_tunel_conta(CONFIG.api_porta, host_api, "API")
    if llm_ativo:
        host_llm = perguntar(
            "Hostname para o LLM (ex.: llm.seudominio.com; vazio = pular)", "")
        if host_llm:
            gravar_env({"TUNNEL_HOSTNAME_LLM": host_llm})
            tunel_llm, url_llm = iniciar_tunel_conta(
                CONFIG.llama_porta, host_llm, "LLM")
        else:
            print("[i] Sem hostname para LLM - use a porta do tunel ou o proxy do Colab.")
    print("\n[i] No painel do tunel, configure ingress rules:")
    print(f"   api.seudominio.com -> http://127.0.0.1:{CONFIG.api_porta}")
    if llm_ativo:
        print(f"   llm.seudominio.com -> http://127.0.0.1:{CONFIG.llama_porta}")


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("  ServerPulse // Monitor Colab - start.py")
    print("=" * 60)
    verificar_dependencias()

    token_api = configurar_ambiente()

    iniciar_api(token_api)

    estado_llm = configurar_llama()
    llm_ativo = estado_llm not in ("sem_llm", None)

    iniciar_tunels(llm_ativo)

    print("\n" + "=" * 60)
    print("RESUMO")
    print("=" * 60)
    print(f"API local   : http://127.0.0.1:{CONFIG.api_porta}{CONFIG.api_prefixo}")
    print(f"Token API   : {token_api}")
    if llm_ativo:
        print(f"LLM local   : http://{CONFIG.llama_host}:{CONFIG.llama_porta}  (key: {globals().get('LLM_KEY', '')})")
    if "url_api" in globals():
        print(f"API publica : {url_api}")
    if "url_llm" in globals():
        print(f"LLM publica : {url_llm}")
    print("\nUso em tempo real:", f"{CONFIG.api_prefixo}/uso (stream) ou {CONFIG.api_prefixo}/uso/atual")


if __name__ == "__main__":
    main()
