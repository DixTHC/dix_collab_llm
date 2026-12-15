# dix_collab_llm

Monitor Colab (ServerPulse): API + dashboard de telemetria para ambientes Colab com LLMs (llama.cpp / llama-server).

## Componentes

```
api_collab/
├── app.py              # Monitor standalone (consome a API externa via .env)
├── src/
│   ├── api.py          # Servidor FastAPI (rotas configuráveis via prefixo)
│   ├── config.py       # Configuração central via .env
│   ├── monitor.py      # Coleta de CPU/RAM/GPU/disco (InfoHardware, MonitorUso)
│   ├── collect.py      # Diretórios (/api/diretorios) e ambiente (/api/requiriments)
│   ├── llama.py        # llama-server em execução + modelos disponíveis (/api/llama)
│   ├── processos.py    # Processos-chave: llama-server e túneis Cloudflare (/api/processos)
│   ├── tunnel.py       # Cloudflare Tunnel (rápido ou com login)
│   ├── llm_restart.py  # Reinicia o llama-server com parâmetros do .env
│   ├── .env.example    # Modelo de configuração (copie para .env)
│   ├── requirements.txt
│   └── doc/api.md      # Documentação das rotas
└── www/                # Dashboard web (HTML/CSS/JS, abas, stream SSE)
```

## Rotas da API

| Rota | Descrição |
|---|---|
| `GET /api/info` | Totais de hardware |
| `GET /api/uso/atual` | Consumo mais recente |
| `GET /api/uso` | Consumo em tempo real (stream SSE) |
| `GET /api/diretorios` | Estrutura de pastas e arquivos |
| `GET /api/requiriments` | Ambiente e requisitos para LLMs |
| `GET /api/llama` | llama-server em execução e modelos disponíveis |
| `GET /api/processos` | Processos-chave (llama-server e túneis Cloudflare) com PID e timestamps |

O prefixo das rotas é configurável via `API_PREFIXO` no `.env` (padrão `/api`).

## Configuração

```bash
cd src
cp .env.example .env    # edite os valores
pip install -r requirements.txt
```

As principais variáveis em `.env`: `API_PORTA`, `API_PREFIXO`, `API_TOKEN`, `MONITOR_INTERVALO`, `LLAMA_PORTA`, `LLAMA_CTX_SIZE`, `LLM_KEY`, `TUNNEL_TOKEN`, `TUNNEL_HOSTNAME`, `DIRETORIOS_RAIZ`.

## Uso no Colab

```python
%run -i api.py     # sobe o FastAPI em 127.0.0.1:7171
%run -i tunel.py   # cria o túnel Cloudflare (URL pública + token)
%run -i llm_restart.py  # (opcional) reinicia o llama-server
```

## Segurança

- O arquivo `.env` contém tokens e **não deve ser versionado** (já está no `.gitignore`).
- Rotas exigem `Authorization: Bearer <token>` ou `?token=<token>` quando o túnel está ativo.

Veja `src/doc/api.md` para a documentação detalhada das rotas.
