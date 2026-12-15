"""Coleta de totais e de consumo de RAM, CPU, GPU e armazenamento."""
import json, os, platform, shutil, subprocess, threading
from datetime import datetime, timezone

import psutil

from config import CONFIG

GB = 1024 ** 3
CAMINHOS = ("/", "/content/drive")


def gb(valor):
    return round(valor / GB, 2)


def agora():
    return datetime.now(timezone.utc).isoformat()


def numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):  # ex.: "[N/A]"
        return None


def exportar_json(dados, caminho):
    """Escrita atômica: quem lê nunca encontra o arquivo pela metade."""
    tmp = f"{caminho}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)


def consultar_gpu(*campos):
    """Retorna um dicionário por GPU, ou [] se não houver GPU NVIDIA disponível."""
    if not shutil.which("nvidia-smi"):
        return []
    try:
        saida = subprocess.check_output(
            ["nvidia-smi", f"--query-gpu={','.join(campos)}", "--format=csv,noheader,nounits"],
            text=True, timeout=5, stderr=subprocess.DEVNULL)
    except (subprocess.SubprocessError, OSError):
        return []
    return [dict(zip(campos, (v.strip() for v in linha.split(","))))
            for linha in saida.strip().splitlines()]


class Coletor:
    """Base comum: cada subclasse define ram(), cpu(), gpu() e disco(uso)."""

    def __init__(self, caminhos=CAMINHOS):
        self.caminhos = caminhos

    def armazenamento(self):
        resultado = {}
        for caminho in self.caminhos:
            try:
                resultado[caminho] = self.disco(psutil.disk_usage(caminho))
            except OSError:  # caminho inexistente (ex.: Drive não montado)
                pass
        return resultado

    def coletar(self):
        return {"coletado_em": agora(), "ram": self.ram(), "cpu": self.cpu(),
                "gpu": self.gpu(), "armazenamento": self.armazenamento()}


class InfoHardware(Coletor):
    """Totais disponíveis na máquina."""

    def ram(self):
        return {"total_gb": gb(psutil.virtual_memory().total)}

    def cpu(self):
        modelo = platform.processor()
        try:
            with open("/proc/cpuinfo") as f:
                modelo = next(l.split(":", 1)[1].strip() for l in f if l.startswith("model name"))
        except (OSError, StopIteration):
            pass
        return {"modelo": modelo,
                "nucleos_fisicos": psutil.cpu_count(logical=False),
                "threads": psutil.cpu_count()}

    def gpu(self):
        return [{"id": int(g["index"]), "nome": g["name"],
                 "vram_total_mb": numero(g["memory.total"])}
                for g in consultar_gpu("index", "name", "memory.total")]

    def disco(self, uso):
        return {"total_gb": gb(uso.total)}

    def exportar(self, caminho=None):
        caminho = caminho or CONFIG.info_arquivo
        exportar_json(self.coletar(), caminho)
        return caminho


class MonitorUso(Coletor):
    """Uma única thread coleta o consumo; todos os clientes leem o mesmo cache."""

    def __init__(self, intervalo=None, arquivo=None, caminhos=CAMINHOS):
        super().__init__(caminhos)
        self.intervalo = max(intervalo if intervalo is not None else CONFIG.monitor_intervalo, 0.5)
        self.arquivo = arquivo if arquivo is not None else CONFIG.monitor_arquivo_uso
        self.atual = {}
        self.parado = threading.Event()
        self._thread = None
        self._seq = 0

    def ram(self):
        m = psutil.virtual_memory()
        return {"usado_gb": gb(m.total - m.available), "livre_gb": gb(m.available),
                "percentual": m.percent}

    def cpu(self):
        nucleos = psutil.cpu_percent(percpu=True)
        return {"percentual": round(sum(nucleos) / len(nucleos), 1), "por_thread": nucleos}

    def gpu(self):
        return [{"id": int(g["index"]),
                 "uso_percentual": numero(g["utilization.gpu"]),
                 "vram_usada_mb": numero(g["memory.used"]),
                 "temperatura_c": numero(g["temperature.gpu"])}
                for g in consultar_gpu("index", "utilization.gpu", "memory.used", "temperature.gpu")]

    def disco(self, uso):
        return {"usado_gb": gb(uso.used), "livre_gb": gb(uso.free), "percentual": uso.percent}

    def coletar(self):
        self._seq += 1
        return {"seq": self._seq, **super().coletar()}

    def _loop(self):
        psutil.cpu_percent(percpu=True)  # descarta a primeira leitura (sempre 0)
        while not self.parado.wait(self.intervalo):
            try:
                self.atual = self.coletar()
                if self.arquivo:
                    exportar_json(self.atual, self.arquivo)
            except Exception as erro:  # uma falha não derruba o monitor
                print(f"[monitor] {erro}")

    def iniciar(self):
        if self._thread and self._thread.is_alive():
            return
        self.parado.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def parar(self):
        self.parado.set()
        if self._thread:
            self._thread.join(timeout=10)