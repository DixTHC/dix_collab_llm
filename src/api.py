"""Servidor FastAPI. Uso no notebook: %run -i api.py

Configuração via .env (ver config.py / .env.example):
    API_PORTA, API_HOST, API_MAX_STREAMS, API_PREFIXO, MONITOR_INTERVALO, ...
"""
import asyncio, json, socket, threading, time

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from config import CONFIG
from collect import ColetorDiretorios, VerificadorAmbiente
from monitor import InfoHardware, MonitorUso
from llama import ColetorLlama
from processos import VerificadorProcessos


class ServidorAPI:
    """FastAPI em thread separada, para não bloquear o notebook."""

    def __init__(self, info, monitor,
                 porta=CONFIG.api_porta, host=CONFIG.api_host,
                 max_streams=CONFIG.api_max_streams, prefixo=CONFIG.api_prefixo):
        self.info, self.monitor = info, monitor
        self.porta, self.host = porta, host
        self.max_streams = max_streams
        self.prefixo = prefixo            # ex.: "/api" → "/api/info"
        self.streams = 0
        self.diretorios = ColetorDiretorios()
        self.ambiente = VerificadorAmbiente()
        self.llama = ColetorLlama()
        self.processos = VerificadorProcessos()
        self._server = self._thread = None
        self.app = FastAPI(title="Monitor Colab")
        self._rotas()

    def _rotas(self):
        pref = self.prefixo  # prefixo configurável de todas as rotas

        @self.app.get(f"{pref}/info")
        def api_info():  # síncrona: o FastAPI executa fora do event loop
            return self.info.coletar()

        @self.app.get(f"{pref}/diretorios")
        def api_diretorios(caminho: str = "", profundidade: int = Query(3, ge=1, le=6)):
            try:
                return self.diretorios.coletar(caminho, profundidade)
            except PermissionError as erro:
                raise HTTPException(403, str(erro))
            except (FileNotFoundError, ValueError) as erro:
                raise HTTPException(404, str(erro))

        @self.app.get(f"{pref}/requiriments")
        def api_requiriments():
            return self.ambiente.coletar()

        @self.app.get(f"{pref}/llama")
        def api_llama():
            """llama-server em execução e modelos disponíveis."""
            return self.llama.coletar()

        @self.app.get(f"{pref}/processos")
        def api_processos():
            """Processos-chave (llama-server e túneis cloudflare) com pid e timestamps."""
            return self.processos.coletar()

        @self.app.get(f"{pref}/uso/atual")
        def api_uso_atual():
            return self.monitor.atual

        @self.app.get(f"{pref}/uso")
        async def api_uso(request: Request):
            if self.streams >= self.max_streams:
                raise HTTPException(503, "Limite de conexões de stream atingido")
            return StreamingResponse(
                self._eventos(request), media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def _eventos(self, request):
        """Server-Sent Events: envia somente quando há uma coleta nova."""
        self.streams += 1
        ultimo = None
        try:
            while not self.monitor.parado.is_set() and not await request.is_disconnected():
                dados = self.monitor.atual
                if dados and dados["seq"] != ultimo:
                    ultimo = dados["seq"]
                    yield f"data: {json.dumps(dados, ensure_ascii=False)}\n\n"
                await asyncio.sleep(self.monitor.intervalo / 2)
        finally:
            self.streams -= 1

    def iniciar(self):
        if self._thread and self._thread.is_alive():
            print("Servidor já está em execução.")
            return
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", self.porta)) == 0:
                raise RuntimeError(f"Porta {self.porta} ocupada. Reinicie o ambiente de execução.")
        self.monitor.iniciar()
        self._server = uvicorn.Server(uvicorn.Config(
            self.app, host=self.host, port=self.porta, log_level="warning",
            loop="asyncio", timeout_graceful_shutdown=3))
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        limite = time.time() + 10
        while not self._server.started:
            if not self._thread.is_alive() or time.time() > limite:
                self.parar()
                raise RuntimeError("Falha ao iniciar o servidor.")
            time.sleep(0.1)
        print(f"API ativa em http://127.0.0.1:{self.porta}  "
              f"(prefixo {self.prefixo}: info, uso, uso/atual, diretorios, "
              f"requiriments, llama, processos)")

    def url_publica(self):
        """Link do proxy do Colab (funciona no seu navegador, logado na sessão)."""
        try:
            from google.colab.output import eval_js
            return eval_js(f"google.colab.kernel.proxyPort({self.porta})")
        except ImportError:
            return f"http://127.0.0.1:{self.porta}"

    def parar(self):
        self.monitor.parar()
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=10)


if __name__ == "__main__":
    if "api" in globals():  # permite reexecutar sem conflito de porta
        api.parar()

    info = InfoHardware()
    info.exportar(CONFIG.info_arquivo)
    api = ServidorAPI(info, MonitorUso(intervalo=CONFIG.monitor_intervalo))
    api.iniciar()
    print("Acesso pelo navegador:", api.url_publica())
