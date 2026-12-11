<div align="center">

# Profit BI

**Plataforma de Business Intelligence multi-tenant com dashboards gerados automaticamente por Inteligência Artificial — agora 100% Python.**

Arraste uma planilha. Em segundos, um LLM projeta KPIs, gráficos e filtros — pronto para compartilhar por link público.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Jinja2](https://img.shields.io/badge/Jinja2-B41717?style=for-the-badge&logo=jinja&logoColor=white)](https://jinja.palletsprojects.com/)
[![HTMX](https://img.shields.io/badge/HTMX-3366CC?style=for-the-badge&logo=htmx&logoColor=white)](https://htmx.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Plotly](https://img.shields.io/badge/Plotly-3F4F75?style=for-the-badge&logo=plotly&logoColor=white)](https://plotly.com/python/)
[![License](https://img.shields.io/badge/license-MIT-green?style=for-the-badge)](#-licença)

![Status](https://img.shields.io/badge/status-MVP%20Python-brightgreen?style=for-the-badge)
[![CI](https://github.com/jonata1200/profit-bi/actions/workflows/ci.yml/badge.svg)](https://github.com/jonata1200/profit-bi/actions/workflows/ci.yml)

</div>

---

## 🧠 Sobre o projeto

O Profit BI nasceu de uma dor real: **empresas pequenas e médias que dependem de planilhas soltas** e ferramentas de BI caras demais para o que precisam. A proposta é simples — transformar um `.xlsx` ou `.csv` cru em um painel executivo profissional, sem configurar gráfico por gráfico.

Esta é a **versão Python** do projeto, migrada da stack original Next.js/React. O backend, a autenticação, o ETL, a IA, as agregações e o compartilhamento são 100% Python. O frontend usa **Jinja2 + HTMX + Tailwind**, com Plotly para os gráficos — sem React ou TypeScript.

### ✨ O que já funciona no MVP

- 🔐 **Autenticação própria** — e-mail/senha com Argon2, sessões em banco e cookie HttpOnly
- 🏢 **Multi-tenant** — workspaces isolados e escopo aplicado em todas as consultas
- 📤 **Upload de CSV/XLSX/XLS** — parsing no servidor com pandas, limite de 10 MB e 50 mil linhas
- 🧹 **ETL automático** — limpeza de linhas, normalização de números brasileiros, datas e múltiplas abas
- 🧭 **Mapeamento de colunas** — revise número/data/texto/ignorar antes de processar
- 🤖 **Dashboards por IA** — OpenCode Go (`deepseek-v4.1-flash`, API compatível com OpenAI) ou fallback determinístico
- 📊 **KPIs e gráficos** — linha, área, barra, pizza e dispersão com Plotly
- 🔎 **Filtros dinâmicos** — filtros categóricos via query string
- 🔗 **Link público** — token único, senha com Argon2, expiração e contador de visualizações
- 👤 **Perfil e workspace** — configurações básicas da conta
- ⚙️ **Qualidade** — Pytest, Ruff, SQLAlchemy 2, Alembic, Docker

---

## 🗺️ Arquitetura

```mermaid
flowchart LR
    subgraph INPUT
        A[📁 CSV / XLSX / XLS]
    end

    subgraph ETL["ETL + IA"]
        B[FastAPI<br/>upload]
        C[pandas<br/>limpeza + tipos]
        D[LLM<br/>OpenCode Go]
        E[Layout JSON<br/>KPIs + gráficos + filtros]
    end

    subgraph DATA
        F[(PostgreSQL)]
        G[SQLAlchemy + Alembic<br/>7 tabelas]
    end

    subgraph RENDER
        H[Engine de<br/>agregação]
        I[Jinja2 + HTMX + Plotly]
        J[/🔗 Link público/]
    end

    A --> B
    B --> C
    C --> G
    G --> F
    C --> D
    D --> E
    E --> H
    F --> H
    H --> I
    I --> J
```

### Fluxo resumido

1. **Upload** — o arquivo é enviado para `/dashboard/upload`; pandas lê CSV/XLSX, remove linhas vazias e detecta os tipos das colunas.
2. **Mapeamento** — o usuário revisa a classificação e confirma o processamento.
3. **Persistência** — dataset e linhas são salvos em PostgreSQL (JSONB por linha, índice GIN).
4. **IA** — uma amostra do schema e até 8 linhas vão para o LLM; se a IA falhar ou não estiver configurada, um gerador determinístico monta o layout.
5. **Renderização** — a engine de agregação aplica filtros, calcula KPIs e gera figuras Plotly no servidor.
6. **Compartilhamento** — um token público permite acesso sem login, com senha e expiração opcionais.

---

## 🛠️ Stack

| Camada | Tecnologias |
|--------|-------------|
| **Backend** | Python 3.12+, FastAPI, Uvicorn, Pydantic 2 |
| **Frontend** | Jinja2, HTMX, Alpine.js, Tailwind CSS 4 (CDN no MVP) |
| **Gráficos** | Plotly (Python gera as figuras; Plotly.js renderiza) |
| **Banco** | PostgreSQL + SQLAlchemy 2.0 + Alembic |
| **ETL** | pandas, openpyxl, xlrd |
| **IA** | OpenAI Python SDK → OpenCode Go (OpenAI-compatible; Ollama opcional) |
| **Autenticação** | pwdlib/Argon2, sessões em banco, CSRF token |
| **Qualidade** | Pytest, Ruff, Docker, uv |

---

## 🚀 Começando

### Pré-requisitos

- **Python 3.12+**
- **uv** — [instalação](https://docs.astral.sh/uv/getting-started/installation/)
- **PostgreSQL 16** — local, Docker ou Neon/Railway
- Docker Desktop *(opcional, apenas para o banco local)*

### Instalação

```bash
# 1. Clone o repositório
git clone https://github.com/jonata1200/profit-bi.git
cd profit-bi

# 2. Instale as dependências (inclui ferramentas de desenvolvimento)
uv sync --extra dev

# 3. Configure o ambiente
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
# cole o resultado em SECRET_KEY no .env
```

### Banco de dados

**Opção A — PostgreSQL local com Docker (recomendado em desenvolvimento)**

```bash
docker compose up -d db
uv run alembic upgrade head
```

O `.env` deve apontar para:

```env
DATABASE_URL="postgresql+psycopg://profitbi:profitbi@localhost:5432/profitbi"
```

**Opção B — Neon / PostgreSQL externo**

Crie o banco, copie a connection string para `DATABASE_URL` e rode `uv run alembic upgrade head`.

> O fluxo recomendado é `AUTO_CREATE_TABLES=false` + `alembic upgrade head` antes de subir a aplicação. O Docker Compose já executa as migrations automaticamente no entrypoint. Não use `AUTO_CREATE_TABLES=true` e Alembic ao mesmo tempo para evitar conflito de criação de tabelas.

### Executar

```bash
uv run uvicorn profit_bi.main:app --reload
```

Acesse [http://localhost:8000](http://localhost:8000), crie sua conta e envie a primeira planilha.

Também é possível iniciar com:

```bash
uv run profit-bi
```

### Docker

```bash
cp .env.example .env
# edite SECRET_KEY (obrigatório) e, se quiser, OPENCODE_API_KEY
docker compose up --build
```

O app fica em [http://localhost:8000](http://localhost:8000). O Compose sobe PostgreSQL + Redis, aplica as migrations automaticamente e executa a aplicação como usuário non-root. O PostgreSQL escuta apenas em `127.0.0.1:5432`.

---

## 🧪 Testes e qualidade

```bash
uv run pytest              # suíte de auth, upload, agregação, share, páginas e regressões
uv run pytest --cov=profit_bi
uv run ruff check .        # lint
```

Os testes usam SQLite em memória/arquivo e não exigem PostgreSQL. A aplicação em produção usa PostgreSQL.

---

## 🔐 Variáveis de ambiente

Validadas com Pydantic Settings em `profit_bi/config.py`. Copie `.env.example` como ponto de partida.

| Variável | Obrigatória | Descrição |
|----------|:-----------:|-----------|
| `SECRET_KEY` | ✅ | Chave de assinatura de cookies e CSRF (mín. 32 chars) |
| `DATABASE_URL` | ✅ | Connection string PostgreSQL (`postgresql+psycopg://...`) |
| `BASE_URL` | — | URL pública da aplicação (padrão: `http://localhost:8000`) |
| `ENVIRONMENT` | — | `development` ou `production` |
| `AUTO_CREATE_TABLES` | — | Cria tabelas no boot (padrão: `false`; use Alembic) |
| `POSTGRES_PASSWORD` | — | Senha do PostgreSQL no Docker Compose |
| `REDIS_URL` | — | Rate limit distribuído (ex.: `redis://redis:6379/0`) |
| `TRUST_PROXY_HEADERS` | — | Confia em `X-Forwarded-For` apenas atrás de proxy confiável |
| `TRUSTED_PROXY_COUNT` | — | Número de proxies confiáveis (padrão: `1`) |
| `WEB_CONCURRENCY` | — | Workers do Uvicorn no Docker (padrão: `2`) |
| `AI_PROVIDER` | — | `opencode` (padrão) ou `ollama` |
| `OPENCODE_API_KEY` | — | Chave pessoal/service account do OpenCode Go |
| `OPENCODE_BASE_URL` | — | Padrão: `https://opencode.ai/inference/go/openai/v1` |
| `OPENCODE_MODEL` | — | Padrão: `deepseek-v4.1-flash` |
| `OLLAMA_API_KEY` | — | Alternativa opcional: chave da Ollama Cloud |
| `OLLAMA_MODEL` | — | Alternativa: `gemma4:31b-cloud` |
| `OLLAMA_BASE_URL` | — | Alternativa: `https://ollama.com/v1` |
| `AI_REQUEST_TIMEOUT_SECONDS` / `AI_MAX_RETRIES` | — | Timeout e retry da chamada à IA |
| `AI_GENERATION_TIMEOUT_SECONDS` | — | Tempo máximo antes de recuperar geração travada |
| `AI_SAMPLE_ROWS` / `AI_INCLUDE_SAMPLE_VALUES` | — | Quantidade de linhas e envio de valores à IA |
| `NUMBER_LOCALE` | — | `pt-BR` (padrão) ou `en-US` |
| `UPLOAD_TEMP_TTL_HOURS` | — | TTL dos uploads temporários (padrão: `24`) |
| `DASHBOARD_PAGE_SIZE` | — | Itens por página na lista de painéis (padrão: `12`) |
| `VIEW_CACHE_TTL_SECONDS` | — | TTL do cache de agregações (padrão: `60`) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | — | Google OAuth (próxima fase) |
| `META_APP_ID` / `META_APP_SECRET` | — | Meta Ads (próxima fase) |

> Sem `OPENCODE_API_KEY`, o app usa o gerador determinístico de dashboards. Para usar Ollama local/cloud, defina `AI_PROVIDER="ollama"` e configure `OLLAMA_API_KEY`/`OLLAMA_BASE_URL`.

### OpenCode Go

1. Assine Go, Go Plus ou Go Teams em [opencode.ai/console](https://opencode.ai/console).
2. Crie uma **personal API key** em Console → API keys.
3. No `.env`:

```env
AI_PROVIDER="opencode"
OPENCODE_API_KEY="oc_sk_..."
OPENCODE_MODEL="deepseek-v4.1-flash"
```

A aplicação usa o endpoint OpenAI-compatible `https://opencode.ai/inference/go/openai/v1`, envia o header `x-opencode-session` estável por dashboard e usa o modelo configurado em `OPENCODE_MODEL`. A lista de modelos Go pode ser consultada em `https://opencode.ai/inference/go/v1/models`.

> Para usar **DeepSeek V4.1 Flash**, habilite a região **Global** em Settings › Privacy no Console do OpenCode. Caso contrário, o modelo pode ser bloqueado pela política de privacidade do workspace.

---

## 📁 Estrutura

```text
profit-bi/
├── profit_bi/
│   ├── main.py              # app FastAPI, rotas públicas, exception handlers
│   ├── config.py            # Pydantic Settings
│   ├── database.py          # engine + SessionLocal
│   ├── models.py            # SQLAlchemy (users, sessions, workspaces, datasets, dashboards...)
│   ├── schemas.py           # Pydantic (layout do dashboard)
│   ├── security.py          # Argon2, sessões, CSRF, cookies de share
│   ├── dependencies.py      # usuário/sessão atual
│   ├── routers/             # auth, dashboard, share
│   └── services/            # ai, aggregation, etl, rate_limit, view_cache, workspaces
├── templates/               # Jinja2 (landing, auth, dashboard, share, legal, erros)
├── static/                  # CSS, JS, logo e favicon
├── tests/                   # Pytest
├── alembic/                 # migrations
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── .env.example
```

---

## 🗺️ Roadmap

- [x] Autenticação e-mail/senha + sessões
- [x] Workspaces multi-tenant
- [x] Upload CSV/XLSX + ETL + mapeamento
- [x] Geração de dashboard com IA + fallback
- [x] KPIs, gráficos Plotly e filtros
- [x] Link público com senha/expiração
- [x] Perfil e configurações
- [x] Testes e lint
- [ ] Login com Google
- [ ] Chat e insights com IA
- [ ] Histórico de versões na interface
- [ ] Integrações Google Sheets, Google Analytics e Meta Ads
- [ ] Troca de senha e avatar
- [x] Rate limiting com Redis (fallback em memória)
- [ ] Worker assíncrono (Celery/RQ) para gerações longas
- [x] CI com PostgreSQL e validação de migrations
- [ ] CD/deploy automatizado
- [ ] Exportação para PDF
- [ ] Tema escuro

---

## 🔒 Segurança

- Senhas com **Argon2**; sessões com token aleatório armazenado apenas como hash.
- Cookie de sessão **HttpOnly**, `SameSite=Lax` e `Secure` em produção.
- **CSRF token** em todas as mutações autenticadas.
- Escopo de **workspace** em todas as consultas de datasets/dashboards.
- Senha de link público com **Argon2** e cookie de acesso assinado (HMAC), sem senha na URL.
- Limite de upload (10 MB / 50 mil linhas) e rate limiting com Redis (fallback em memória para desenvolvimento).
- CSP/HSTS em produção, `noindex` em links públicos e dependências de CDN fixadas com **SRI**.
- A IA recebe apenas schema, classificação e uma pequena amostra — não o dataset completo. Defina `AI_INCLUDE_SAMPLE_VALUES=false` para enviar somente o schema, sem valores.

> **Nota:** sem `REDIS_URL`, o rate limiting usa memória local e é adequado para uma única instância. Com Redis, o contador é compartilhado entre workers/instâncias.

---

## 📄 Licença

Distribuído sob a licença MIT. Veja o arquivo [`LICENSE`](LICENSE) para mais detalhes.

---

<div align="center">

Desenvolvido com ❤️ por **Jonata Jesus**

[![GitHub](https://img.shields.io/badge/GitHub-100000?style=for-the-badge&logo=github&logoColor=white)](https://github.com/jonata1200)

</div>
