"""Estrutura de diretórios e verificação do ambiente para uso de LLMs."""
import json, os, platform, re, shutil, subprocess, sys
from datetime import datetime, timezone
from functools import lru_cache
from importlib import metadata

import psutil

from monitor import agora, consultar_gpu, gb, numero
from config import CONFIG

IGNORAR = {"drive", "__pycache__", "node_modules"}  # "drive" = Google Drive montado
PACOTES = ("torch", "transformers", "accelerate", "bitsandbytes", "safetensors",
           "huggingface_hub", "vllm", "llama-cpp-python")
FERRAMENTAS = ("git", "cmake", "gcc", "nvcc", "nvidia-smi")
# Valores de referência para modelos de ~7B quantizados em 4 bits; ajuste conforme o modelo
MINIMOS = {"python": (3, 10), "ram_gb": 8, "disco_livre_gb": 20, "vram_gb": 6}


def executar(*comando, timeout=60):
    """Saída do comando, ou None se ele não existir ou falhar."""
    try:
        return subprocess.check_output(comando, text=True, timeout=timeout,
                                       stderr=subprocess.DEVNULL)
    except (subprocess.SubprocessError, OSError):
        return None


class ColetorDiretorios:
    """Lista nomes e metadados abaixo de uma raiz; não lê o conteúdo dos arquivos."""

    def __init__(self, raiz=None, max_itens=None):
        self.raiz = os.path.realpath(raiz or CONFIG.diretorios_raiz)
        self.max_itens = max_itens or CONFIG.diretorios_max_itens

    @staticmethod
    def _oculto(nome):
        return nome.startswith(".") or nome in IGNORAR

    def _resolver(self, caminho):
        alvo = os.path.realpath(os.path.join(self.raiz, caminho))
        if os.path.commonpath([self.raiz, alvo]) != self.raiz:
            raise PermissionError("Caminho fora da raiz permitida")
        relativo = os.path.relpath(alvo, self.raiz)
        if relativo != "." and any(map(self._oculto, relativo.split(os.sep))):
            raise PermissionError("Diretório não liberado para listagem")
        if not os.path.isdir(alvo):
            raise FileNotFoundError("Diretório não encontrado")
        return alvo

    def _listar(self, pasta, nivel, total):
        itens = []
        try:
            with os.scandir(pasta) as entradas:
                ordenadas = sorted(entradas, key=lambda e: e.name.lower())
        except OSError:
            return itens
        for entrada in ordenadas:
            if self._oculto(entrada.name):
                continue
            if total["itens"] >= self.max_itens:
                total["truncado"] = True
                break
            try:
                dados = entrada.stat(follow_symlinks=False)
            except OSError:
                continue
            total["itens"] += 1
            item = {"nome": entrada.name,
                    "caminho": os.path.relpath(entrada.path, self.raiz),
                    "modificado_em": datetime.fromtimestamp(dados.st_mtime, timezone.utc).isoformat()}
            if entrada.is_symlink():
                item["tipo"] = "link"
            elif entrada.is_dir():
                item["tipo"] = "diretorio"
                total["diretorios"] += 1
                if nivel > 1:
                    item["conteudo"] = self._listar(entrada.path, nivel - 1, total)
            else:
                item.update(tipo="arquivo", tamanho_bytes=dados.st_size)
                total["arquivos"] += 1
                total["bytes"] += dados.st_size
            itens.append(item)
        return itens

    def coletar(self, caminho="", profundidade=3):
        alvo = self._resolver(caminho)
        total = {"itens": 0, "diretorios": 0, "arquivos": 0, "bytes": 0, "truncado": False}
        conteudo = self._listar(alvo, profundidade, total)
        return {"coletado_em": agora(), "raiz": alvo, "profundidade": profundidade,
                "resumo": total, "conteudo": conteudo}


@lru_cache(maxsize=1)
def info_torch():
    """Consulta o PyTorch em outro processo, sem carregá-lo na memória da API."""
    codigo = ("import json, torch; print(json.dumps({'cuda_disponivel': torch.cuda.is_available(),"
              "'cuda_build': torch.version.cuda}))")
    saida = executar(sys.executable, "-c", codigo)
    try:
        return json.loads(saida.strip().splitlines()[-1])
    except (AttributeError, IndexError, ValueError):
        return None


class VerificadorAmbiente:
    def python(self):
        return {"versao": platform.python_version(), "executavel": sys.executable,
                "sistema": platform.platform()}

    def gpu(self):
        placas = [{"nome": g["name"], "driver": g["driver_version"],
                   "vram_total_mb": numero(g["memory.total"])}
                  for g in consultar_gpu("name", "driver_version", "memory.total")]
        return {"ativa": bool(placas), "placas": placas}

    def cuda(self):
        nvcc = re.search(r"release ([\d.]+)", executar("nvcc", "--version") or "")
        driver = re.search(r"CUDA Version:\s*([\d.]+)", executar("nvidia-smi") or "")
        torch = info_torch()
        return {"instalado": bool(nvcc) or bool(torch and torch["cuda_build"]),
                "toolkit_nvcc": nvcc and nvcc.group(1),
                "maximo_suportado_driver": driver and driver.group(1),
                "torch": torch}

    def pacotes(self):
        versoes = {}
        for nome in PACOTES:
            try:
                versoes[nome] = metadata.version(nome)
            except metadata.PackageNotFoundError:
                versoes[nome] = None
        return versoes

    def coletar(self):
        gpu = self.gpu()
        ram = gb(psutil.virtual_memory().total)
        disco = gb(shutil.disk_usage("/").free)
        vram = gb(max((p["vram_total_mb"] or 0 for p in gpu["placas"]), default=0) * 1024 ** 2)
        checagens = {
            "python": sys.version_info[:2] >= MINIMOS["python"],
            "ram": ram >= MINIMOS["ram_gb"],
            "disco": disco >= MINIMOS["disco_livre_gb"],
            "vram": vram >= MINIMOS["vram_gb"],
        }
        base = all(checagens[c] for c in ("python", "ram", "disco"))
        cuda = self.cuda()
        return {
            "coletado_em": agora(),
            "python": self.python(), "gpu": gpu, "cuda": cuda,
            "recursos": {"ram_total_gb": ram, "disco_livre_gb": disco, "vram_gb": vram},
            "pacotes": self.pacotes(),
            "ferramentas": {f: bool(shutil.which(f)) for f in FERRAMENTAS},
            "minimos": MINIMOS, "checagens": checagens,
            "apto": {"llm_cpu": base,
                     "llm_gpu": base and checagens["vram"] and cuda["instalado"]},
        }
