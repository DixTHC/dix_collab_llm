"""Verificação dinâmica dos processos-chave do notebook:
   llama-server e túneis Cloudflare (cloudflared).

Uso standalone (Colab/terminal):
    python processos.py

Uso no projeto (integração com a API):
    from processos import VerificadorProcessos
    dados = VerificadorProcessos().coletar()   # dict JSON

Retorna, para cada processo: pid, nome, cmdline, iniciado_em (UTC),
usado_em (UTC — última atividade observada), e agrupado por tipo
(llama-server / túnel cloudflare) com quantidades.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import psutil

from monitor import agora
from config import CONFIG

NOMES_ALVO = {"llama-server", "cloudflared"}
LOG_CLOUDFLARED = CONFIG.cloudflared_log
LOG_LLAMA = CONFIG.llama_log


def mtime_utc(caminho):
    """Timestamp UTC da última modificação do arquivo, ou None."""
    try:
        return datetime.fromtimestamp(Path(caminho).stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


class VerificadorProcessos:
    """Lista os processos de interesse e os descreve dinamicamente."""

    def _processos(self):
        encontrados = []
        for p in psutil.process_iter(["name", "create_time", "cmdline"]):
            try:
                nome = p.info["name"] or ""
            except (psutil.Error, OSError):
                continue
            if nome in NOMES_ALVO:
                encontrados.append(p)
        return encontrados

    @staticmethod
    def _info(p):
        iniciado = datetime.fromtimestamp(p.create_time(), timezone.utc).isoformat()
        try:
            cmdline = p.cmdline() or []
        except (psutil.Error, OSError):
            cmdline = []
        return {"pid": p.pid, "nome": p.name(), "cmdline": cmdline,
                "iniciado_em": iniciado}

    @staticmethod
    def _url_do_log():
        """Última URL pública impressa pelo cloudflared no log, ou None."""
        try:
            texto = Path(LOG_CLOUDFLARED).read_text(errors="ignore")
        except OSError:
            return None
        achado = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", texto)
        return achado.group() if achado else None

    def coletar(self):
        todos = []
        for p in self._processos():
            info = self._info(p)

            if info["nome"] == "cloudflared":
                # "--url" indica túnel rápido; sem ele, túnel com login (chave).
                info["modo"] = "rapido" if "--url" in info["cmdline"] else "conta"
                info["url"] = self._url_do_log()
                info["usado_em"] = mtime_utc(LOG_CLOUDFLARED)

            elif info["nome"] == "llama-server":
                info["usado_em"] = mtime_utc(LOG_LLAMA)

            todos.append(info)

        llama = [x for x in todos if x["nome"] == "llama-server"]
        tunel = [x for x in todos if x["nome"] == "cloudflared"]

        return {"coletado_em": agora(),
                "total": len(todos),
                "llama_servers": len(llama),
                "tunnels_cloudflare": len(tunel),
                "llama": llama,
                "tunel": tunel,
                "processos": todos}


if __name__ == "__main__":
    print(json.dumps(VerificadorProcessos().coletar(), ensure_ascii=False, indent=2))
