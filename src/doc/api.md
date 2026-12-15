API Monitor Colab: uso das rotas
Guia rápido para consumir a API e interpretar os retornos.
Acesso
• URL externa: https://api.dixavado.dpdns.org
• URL dentro do Colab: http://127.0.0.1:7171
• Iniciar: %run -i api.py e depois %run -i tunel.py
• Método e formato: todas as rotas usam GET e respondem em JSON (/api/uso envia um stream)
• Autenticação: com o túnel ativo, envie o token no cabeçalho Authorization: Bearer SEU_TOKEN ou em ?token=SEU_TOKEN
curl -sS -H "Authorization: Bearer SEU_TOKEN" "https://api.dixavado.dpdns.org/api/info"
Rotas
Rota
Para que serve
/api/info
Totais de hardware
/api/uso/atual
Consumo mais recente
/api/uso
Consumo em tempo real (stream)
/api/diretorios
Estrutura de pastas e arquivos
/api/requiriments
Ambiente e requisitos para LLMs
/api/llama
llama-server em execução e modelos disponíveis
/api/processos
Processos-chave (llama-server e túneis cloudflare) com pid e timestamps
/api/info
• coletado_em: data e hora em UTC
• ram: total_gb
• cpu: modelo, nucleos_fisicos, threads
• gpu: lista com id, nome, vram_total_mb (vazia sem GPU)
• armazenamento: total_gb por caminho (/ e /content/drive, se existir)
/api/uso/atual
Consulte a cada 2 segundos. Logo após iniciar, pode retornar {}.
• seq, coletado_em: número e horário da coleta
• ram: usado_gb, livre_gb, percentual
• cpu: percentual, por_thread
• gpu: id, uso_percentual, vram_usada_mb, temperatura_c
• armazenamento: usado_gb, livre_gb, percentual por caminho
/api/uso
Stream (Server-Sent Events) com os mesmos campos de /api/uso/atual, uma linha data: {...} por coleta. Aceita até 10 conexões. Não funciona no túnel rápido sem login.
curl -N "https://api.dixavado.dpdns.org/api/uso?token=SEU_TOKEN"
/api/diretorios
Parâmetros opcionais:
• caminho: pasta relativa a /content (padrão: a própria /content)
• profundidade: de 1 a 6 (padrão: 3)
curl -sS "https://api.dixavado.dpdns.org/api/diretorios?caminho=sample_data&profundidade=2&token=SEU_TOKEN"
Retorno:
• coletado_em, raiz, profundidade
• resumo: itens, diretorios, arquivos, bytes, truncado
• conteudo: lista com nome, caminho, modificado_em, tipo (diretorio, arquivo ou link)
• Arquivos trazem tamanho_bytes; pastas dentro da profundidade trazem conteudo
Não lê o conteúdo dos arquivos. Ignora itens ocultos, drive, __pycache__ e node_modules, e para em 2000 itens.
/api/requiriments
• python: versao, executavel, sistema
• gpu: ativa, placas (nome, driver, vram_total_mb)
• cuda: instalado, toolkit_nvcc, maximo_suportado_driver, torch (cuda_disponivel, cuda_build)
• recursos: ram_total_gb, disco_livre_gb, vram_gb
• pacotes: versão de cada biblioteca de LLM, ou null se ausente
• ferramentas: true ou false para cada uma
• minimos e checagens: valores exigidos e resultado de python, ram, disco, vram
• apto: llm_cpu, llm_gpu
Mínimos de referência: Python 3.10, 8 GB de RAM, 20 GB livres e 6 GB de VRAM.
/api/llama
llama-server em execução e modelos disponíveis (sem parâmetros):
• coletado_em, total: quantidade de llama-server rodando
• servidores: lista com pid, nome, cmdline, cwd, iniciado_em (UTC),
  porta, saudavel (health check), modelos (ids disponíveis via /v1/models)
Se nenhum llama-server estiver ativo: total: 0 e servidores: [].
curl -sS "https://api.dixavado.dpdns.org/api/llama?token=SEU_TOKEN"
/api/processos
Processos-chave do notebook detectados dinamicamente (sem parâmetros):
• coletado_em, total: quantidade total de processos de interesse
• llama_servers, tunnels_cloudflare: quantos de cada tipo
• llama: lista (pid, nome, cmdline, iniciado_em, usado_em)
• tunel: lista (pid, nome, cmdline, modo rapido|conta, url, iniciado_em, usado_em)
• processos: todos os itens reunidos
usado_em = última atividade observada (mtime do log do processo).
curl -sS "https://api.dixavado.dpdns.org/api/processos?token=SEU_TOKEN"
Erros
Código
Significado
401
Token ausente ou incorreto
403
Pasta não liberada
404
Pasta ou rota inexistente
422
Parâmetro inválido
503
Limite de streams atingido
502 ou 1033
API ou túnel parado no Colab