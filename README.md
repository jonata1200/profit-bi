<div align="center">

# Profit BI

**Business Intelligence multi-tenant com dashboards gerados por IA a partir de planilhas.**

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![MIT](https://img.shields.io/badge/license-MIT-green?style=for-the-badge)](LICENSE)
[![CI](https://github.com/jonata1200/profit-bi/actions/workflows/ci.yml/badge.svg)](https://github.com/jonata1200/profit-bi/actions/workflows/ci.yml)

</div>

---

## O que é

Envie um CSV/XLSX e receba um dashboard executivo com KPIs, gráficos e filtros. A IA analisa o schema e projeta o layout; sem chave de IA, um gerador determinístico mantém o app funcional.

- Upload de CSV/XLSX com ETL no servidor (pandas)
- KPIs, gráficos Plotly e filtros
- Link público com senha e expiração
- Multi-tenant com workspaces isolados
- FastAPI + Jinja2/HTMX + PostgreSQL + Redis

---

## Screenshots

Capturas reais da aplicação com uma base de demonstração de vendas.

### Landing page

<p align="center">
  <img src="docs/screenshots/landing-light.png" alt="Landing page no tema claro" width="49%" />
  <img src="docs/screenshots/landing-dark.png" alt="Landing page no tema escuro" width="49%" />
</p>

### Dashboard

<p align="center">
  <img src="docs/screenshots/dashboard-light.png" alt="Dashboard no tema claro" width="49%" />
  <img src="docs/screenshots/dashboard-dark.png" alt="Dashboard no tema escuro" width="49%" />
</p>

### Dashboard BI

<p align="center">
  <img src="docs/screenshots/bi-light.png" alt="Dashboard BI no tema claro" width="49%" />
  <img src="docs/screenshots/bi-dark.png" alt="Dashboard BI no tema escuro" width="49%" />
</p>

### Mobile

<p align="center">
  <img src="docs/screenshots/landing-mobile-light.png" alt="Landing page mobile no tema claro" width="23%" />
  <img src="docs/screenshots/landing-mobile-dark.png" alt="Landing page mobile no tema escuro" width="23%" />
  <img src="docs/screenshots/bi-mobile-light.png" alt="Dashboard BI mobile no tema claro" width="23%" />
  <img src="docs/screenshots/bi-mobile-dark.png" alt="Dashboard BI mobile no tema escuro" width="23%" />
</p>

---

## Quick start — Docker (recomendado)

Pré-requisitos: Docker Desktop e internet no navegador (os CDNs do frontend usam SRI).

```powershell
cd profit-bi
Copy-Item .env.example .env   # se ainda não existir
notepad .env                  # defina SECRET_KEY e, opcionalmente, OPENCODE_API_KEY
docker compose up -d --build
```

Gere um `SECRET_KEY` com:

```powershell
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Acesse **http://localhost:8000**.

O Compose sobe PostgreSQL + Redis, aplica as migrations e executa a app como usuário non-root.

```powershell
docker compose ps          # status
docker compose logs -f app # logs
docker compose down        # parar (mantém dados)
docker compose down -v     # parar e apagar os volumes
```

> No Linux/macOS, use `cp .env.example .env`.

---

## IA — OpenCode Go

O provider padrão é o **OpenCode Go** (`deepseek-v4.1-flash`), via API compatível com OpenAI.

1. Em [opencode.ai/console](https://opencode.ai/console), assine Go/Go Plus/Go Teams.
2. Crie uma **personal API key** em Console → API keys.
3. Para o DeepSeek V4.1 Flash, habilite **Global** em Settings → Privacy → Regions.
4. No `.env`:

```env
OPENCODE_API_KEY="oc_sk_..."
OPENCODE_MODEL="deepseek-v4.1-flash"
```

Reaplique o ambiente:

```powershell
docker compose up -d
```

- Endpoint: `https://opencode.ai/inference/go/openai/v1`
- Modelos disponíveis: `https://opencode.ai/inference/go/v1/models`
- Sem chave, o app usa o fallback determinístico.

---

## Desenvolvimento local (sem Docker)

Pré-requisitos: Python 3.12+, `uv` e PostgreSQL (local ou Neon).

```powershell
uv sync --extra dev
Copy-Item .env.example .env
# edite SECRET_KEY, DATABASE_URL e BASE_URL
uv run alembic upgrade head
uv run uvicorn profit_bi.main:app --reload
```

Acesse **http://localhost:8000**.

A interface possui **tema claro e tema escuro**. A preferência fica salva no `localStorage` (`profitbi-theme`) e é aplicada antes da primeira pintura para evitar flash de tema. Sem preferência salva, o sistema operacional define o tema inicial.

O CSS do Tailwind é compilado em build-time e versionado em `static/css/tailwind.css`. Ao alterar classes nos templates, regenere-o:

```powershell
npm install
npm run build:css
```

<details>
<summary>Modo demonstração com SQLite (sem PostgreSQL)</summary>

```env
DATABASE_URL="sqlite:///./profitbi.db"
AUTO_CREATE_TABLES="true"
```

```powershell
uv run uvicorn profit_bi.main:app --reload
```

Use apenas para testes locais. Não combine `AUTO_CREATE_TABLES=true` com Alembic.
</details>

---

## Testes e qualidade

```powershell
uv sync --extra dev
uv run pytest -q
uv run ruff check .
```

O CI do GitHub roda Ruff, migrations e a suíte completa contra **PostgreSQL 16**.

---

## Variáveis principais

| Variável | Descrição |
|---|---|
| `SECRET_KEY` | Obrigatória; mínimo 32 caracteres |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) |
| `BASE_URL` | URL pública, ex.: `http://localhost:8000` |
| `OPENCODE_API_KEY` | Chave do OpenCode Go |
| `OPENCODE_MODEL` | Padrão: `deepseek-v4.1-flash` |
| `REDIS_URL` | Rate limit distribuído; vazio usa memória local |
| `AUTO_CREATE_TABLES` | Padrão `false`; use Alembic em produção |

Todas as variáveis estão documentadas em [`.env.example`](.env.example). O `.env` é local e está no `.gitignore`.

---

## Arquitetura

```text
Upload CSV/XLSX
   → pandas (ETL + tipos)
   → PostgreSQL (SQLAlchemy + Alembic)
   → OpenCode Go / fallback determinístico
   → engine de agregação
   → Jinja2 + HTMX + Plotly
   → link público /share/<token>
```

```text
profit_bi/            app FastAPI (routers, services, models, security)
templates/            Jinja2
static/               CSS, JS, favicon
alembic/              migrations
tests/                Pytest
Dockerfile / docker-compose.yml
```

---

## Segurança

- Senhas com Argon2; sessões em banco com cookie HttpOnly.
- CSRF em mutações autenticadas e nos formulários de login/registro.
- Escopo de workspace em todas as consultas.
- Share com senha Argon2, expiração e cookie vinculado à senha.
- CSP/HSTS, `noindex` em links públicos e CDNs com SRI.
- Upload limitado a 10 MB / 50 mil linhas; rate limit via Redis.

---

## Roadmap

- [ ] Troca de senha e avatar
- [ ] Chat e insights com IA
- [ ] Worker assíncrono para gerações longas e deploy automatizado

---

## Licença

MIT — veja [LICENSE](LICENSE).

Desenvolvido por **Jonata Jesus** · [GitHub](https://github.com/jonata1200)
