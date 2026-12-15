
# Monitor standalone da API Monitor Colab.
# Uso: python app.py   (ou %run -i app.py no Colab)
#
# URL e token vêm do .env (src/.env → config.py): API_URL_EXTERNA e API_TOKEN.
import sys
import time
from pathlib import Path

import requests
from datetime import datetime

# Garante que o módulo config.py (em src/) seja encontrável.
_RAIZ = Path(__file__).resolve().parent
_SRC = _RAIZ / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from config import CONFIG  # noqa: E402

URL = CONFIG.api_url_externa or "https://api.dixavado.dpdns.org"
TOKEN = CONFIG.api_token
if not TOKEN:
    raise SystemExit("Defina API_TOKEN no arquivo src/.env para monitorar a API externa.")

H = {"Authorization": f"Bearer {TOKEN}"}

ROTAS_EXTRA = ("/api/llama", "/api/processos", "/api/requiriments")

try:
    info = requests.get(f"{URL}/api/info", headers=H, timeout=15)
    info.raise_for_status()
    print("API INFO:", info.json())

    for rota in ROTAS_EXTRA:
        try:
            r = requests.get(f"{URL}{rota}", headers=H, timeout=15)
            r.raise_for_status()
            print(f"\n[{datetime.now():%H:%M:%S}] {rota}:")
            print(r.json())
        except requests.RequestException as e:
            print(f"\n[{rota}] Erro: {e}")

    while True:
        r = requests.get(f"{URL}/api/uso/atual", headers=H, timeout=15)
        r.raise_for_status()

        print(f"\n[{datetime.now():%H:%M:%S}]")
        print(r.json())

        time.sleep(2)

except KeyboardInterrupt:
    print("\nMonitoramento encerrado.")

except requests.RequestException as e:
    print("Erro na API:", e)
