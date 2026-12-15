"""Coleta de informações do llama-server e dos modelos disponíveis.

Uso standalone (Colab/terminal):
    python llama.py

Uso no projeto (integração com a API):
    from llama import ColetorLlama
    coletor = ColetorLlama()
    dados = coletor.coletar()   # dict JSON

Campos retornados por servidor:
    pid, nome, cmdline, cwd, iniciado_em (UTC), porta,
    saudavel (bool), modelos (lista de ids disponíveis)
"""
import json
import os
from datetime import datetime, timezone
from urllib.request import Request, urlopen

import psutil

from monitor import agora
from config import CONFIG

NOME_ALVO = "llama-server"
PORTA_PADRAO = CONFIG.llama_porta
TIMEOUT = 5


def http_json(url, api_key=None, timeout=TIMEOUT):
    """GET simples; retorna o JSON decodificado ou None em qualquer falha."""
    try:
        cabecalhos = {"Accept": "application/json"}
        if api_key:
            cabecalhos["Authorization"] = f"Bearer {api_key}"
        with urlopen(Request(url, headers=cabecalhos), timeout=timeout) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except Exception:
        return None


def extrair_par(cmdline, *chaves):
    """Valor logo após a primeira ocorrência de uma das chaves, ou None."""
    for i, argumento in enumerate(cmdline):
        if argumento in chaves and i + 1 < len(cmdline):
            return cmdline[i + 1]
    return None


class ColetorLlama:
    """Localiza os llama-server em execução e descreve servidor e modelos."""

    def __init__(self, porta_padrao=PORTA_PADRAO):
        self.porta_padrao = porta_padrao

    def _processos(self):
        """Todos os processos cujo nome é 'llama-server' (qualquer nº)."""
        encontrados = []
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"] == NOME_ALVO:
                    encontrados.append(p)
            except (psutil.Error, OSError):
                continue
        return encontrados

    @staticmethod
    def _info_processo(p):
        """pid, nome, cmdline, cwd e quando foi iniciado (UTC)."""
        iniciado = datetime.fromtimestamp(p.create_time(), timezone.utc).isoformat()
        try:
            cmdline = p.cmdline() or []
        except (psutil.Error, OSError):
            cmdline = []
        try:
            cwd = p.cwd()
        except (psutil.Error, OSError):
            cwd = None
        return {"pid": p.pid, "nome": p.name(), "cmdline": cmdline,
                "cwd": cwd, "iniciado_em": iniciado}

    def _porta(self, cmdline):
        """Porta do processo (--port/-p), ou a padrão quando não informada."""
        valor = extrair_par(cmdline, "--port", "-p")
        if valor and valor.isdigit() and 0 < int(valor) <= 65535:
            return int(valor)
        return self.porta_padrao

    @staticmethod
    def _api_key(cmdline):
        return extrair_par(cmdline, "--api-key")

    def _modelos(self, base, api_key):
        """Lista de modelos disponíveis: /v1/models ou fallback /props."""
        dados = http_json(f"{base}/v1/models", api_key)
        if isinstance(dados, dict) and isinstance(dados.get("data"), list):
            ids = [m.get("id") for m in dados["data"] if isinstance(m, dict) and m.get("id")]
            if ids:
                return ids
        props = http_json(f"{base}/props", api_key)
        if isinstance(props, dict) and props.get("model_path"):
            return [os.path.basename(props["model_path"])]
        return []

    def coletar(self):
        """JSON com total de servidores e detalhes de cada llama-server."""
        servidores = []
        for p in self._processos():
            info = self._info_processo(p)
            porta = self._porta(info["cmdline"])
            chave = self._api_key(info["cmdline"])
            base = f"http://{CONFIG.llama_host}:{porta}"

            saude = http_json(f"{base}/health", chave)
            saudavel = bool(isinstance(saude, dict) and saude.get("status") == "ok")

            info.update(porta=porta, saudavel=saudavel, modelos=self._modelos(base, chave))
            servidores.append(info)

        return {"coletado_em": agora(), "total": len(servidores), "servidores": servidores}


if __name__ == "__main__":
    print(json.dumps(ColetorLlama().coletar(), ensure_ascii=False, indent=2))
