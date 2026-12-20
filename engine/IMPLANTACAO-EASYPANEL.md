# Implantar o motor no EasyPanel

O motor Python (`engine/`) roda como um serviço **App** no EasyPanel, a partir deste repositório.
A interface do Lovable conversa com ele por HTTPS usando uma API Key.

## 1. Gerar a API Key

Gere uma chave aleatória com pelo menos 32 caracteres, por exemplo:

```sh
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Guarde-a: ela vai no EasyPanel, no Lovable e no n8n.

## 2. Criar o serviço no EasyPanel

1. No projeto do EasyPanel, crie um serviço **App** (ex.: `crawler`).
2. **Source → GitHub**: repositório `agentesecreto-crawler`, branch `main` (ou esta branch, para testar antes).
3. **Source → Build path**: `/engine`. **Build → Dockerfile**, arquivo `Dockerfile`. O contexto de build é a pasta `engine/`.
4. **Environment**:
   ```
   CRAWLER_API_KEY=<a chave gerada no passo 1>
   CRAWLER_BROWSER=1
   ```
   Só essas duas variáveis. `CRAWLER_ENGINE_URL` **não** vai aqui: ela é configurada no Lovable (passo 4).
   Use `CRAWLER_BROWSER=0` se o servidor tiver pouca memória; páginas que dependem de JavaScript serão relatadas como erro, nunca simuladas.
5. **Domains**: adicione um domínio (ex.: `crawler.seudominio.com.br`) com HTTPS ativo, apontando para a **porta 8000**.
6. **Resources** (recomendado): 1 GB de memória. Se houver opção de `shm_size`, use 256 MB para o Chromium.
7. Clique em **Deploy**. O primeiro build demora alguns minutos porque baixa a imagem oficial do Playwright (com o Chromium já incluso).

O contêiner já traz um `HEALTHCHECK` em `/livez`, que não exige chave e não expõe dados.

## 3. Verificar

```sh
curl https://crawler.seudominio.com.br/livez
# {"status":"ok"}

curl -H "X-API-Key: SUA_CHAVE" https://crawler.seudominio.com.br/health
# {"status":"ok","browser_enabled":true,"retention_seconds":1800}
```

## 4. Conectar a interface do Lovable

No Lovable, em **Secrets**, configure:

```
CRAWLER_ENGINE_URL=https://crawler.seudominio.com.br
CRAWLER_API_KEY=<a mesma chave>
```

Recarregue a página e clique em **Verificar**: o status deve mudar para "Motor conectado".

## 5. Usar no n8n

Nó **HTTP Request**, com o header `X-API-Key: <chave>` em todas as chamadas:

1. `POST /crawl` com o JSON `{"url": "https://exemplo.com.br", "include_subdomains": false, "max_depth": 3, "max_pages": 50}`. A resposta traz o `id`.
2. `GET /crawl/{id}` em loop (nó Wait de ~5 s) até `status` ser `completed` ou `failed`.
3. `GET /crawl/{id}/markdown` para o Markdown consolidado, ou `GET /crawl/{id}/results?offset=0&limit=50` para os documentos por página (siga `next_offset` até ser `null`).

Os resultados ficam na memória por 30 minutos e se perdem se o serviço reiniciar.

## Limites do motor

- Até 2 execuções simultâneas e 8 guardadas ao mesmo tempo; 15 minutos por execução.
- Até 500 páginas, profundidade 10, 8 MiB por página e 16 MiB de resultados por execução.
- Intervalo mínimo de 1 s entre requisições (ou o `Crawl-delay` do robots.txt, se maior).
- `exemplo.com` e `www.exemplo.com` são tratados como o mesmo site; outros subdomínios só com "Incluir subdomínios".

## Desenvolvimento local

```sh
pip install -r engine/requirements-dev.txt
python -m pytest engine/tests
CRAWLER_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))") docker compose -f engine/compose.yml up --build
# ou: docker build -t crawler engine/
```

## Interface no EasyPanel (opcional, em vez do Lovable)

A interface também pode rodar no EasyPanel, no mesmo projeto do motor. Ela não usa Supabase nem Lovable Cloud: só precisa do endereço e da chave do motor. Em uso consome perto de 40–250 MB de RAM; o build usa mais por alguns minutos.

1. Crie outro serviço **App** (ex.: `interface`) no mesmo projeto.
2. **Source → GitHub**: mesmo repositório e branch. **Build path**: `/` (raiz). **Build → Dockerfile**, arquivo `Dockerfile` (o da raiz, não o de `engine/`).
3. **Environment**:
   ```
   CRAWLER_ENGINE_URL=http://n8n_crawler:8000
   CRAWLER_API_KEY=<a mesma chave do motor>
   ```
   `n8n_crawler` é o nome interno do motor no EasyPanel (`<projeto>_<serviço>`). HTTP sem TLS só é aceito para esses nomes internos; um domínio público precisa de HTTPS.
4. **Domains**: um domínio com HTTPS apontando para a **porta 3000**.
5. **Deploy** e abra o domínio: o painel deve mostrar "Motor conectado".

Com a interface e o n8n no mesmo projeto falando com o motor pela rede interna (`http://n8n_crawler:8000`), o domínio público do motor deixa de ser necessário e pode ser removido. A página não tem login: quem tiver o endereço da interface consegue iniciar extrações.
