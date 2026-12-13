# Agentic AI Social Media Manager

I am building this because posting content by hand on every platform eats time I do not have. The idea is simple to say and harder to build: agents help research, draft, prepare media, and schedule posts, and I stay in control of what actually goes out.

It is new and still moving fast. I built the first version over a couple of days in December 2026, writing the plan in phases first (`PHASE1.md`, `P0.md` through `P4.md`, plus the fixes and hardening notes) so the system would have a shape before the code piled up.

Dashboard: https://agentic-ai-social-media-manager.vercel.app

![Dashboard](dashboard.png)

## How it is put together

This is not one app with a chat box on top. It is a few services that each do one job:

- `backend/` — FastAPI service that owns the API and the agent workflows (LangGraph)
- Background workers on Celery and Redis for the slow work: transcription, media processing, scheduling, analytics
- `frontend/` — Next.js dashboard where I review and approve what the agents produce
- `facebook-mcp-server/` — a small MCP server so agents can talk to Facebook through tools instead of scraping screens
- `services/` — media pipeline pieces: faster-whisper transcription, FFmpeg caption burn-in, background removal, text-to-speech
- PostgreSQL for state, Docker Compose to run the whole stack, including a separate verify stack

Content comes in from RSS feeds, YouTube, and platform APIs. Some integrations are wired but stay off until their API keys and OAuth are configured. I would rather have them visibly off than pretend they work.

## Stack

Python, FastAPI, Celery, Redis, PostgreSQL, LangGraph, Next.js, TypeScript, Docker Compose, FFmpeg, Playwright.

## Running it

You need Docker and your own API keys. Copy `.env.example` to `.env`, fill in what you have, then:

```bash
docker compose up --build
```

There is also `docker-compose.verify.yml` for checking the stack without touching the main one, and `.env.nodocker.example` if you want to run the pieces directly on your machine.

## Status

Work in progress, honestly. The architecture and the media pipeline are real, the phase plans in this repo show where it is going, and I am still connecting platforms one by one. If you are reading this to judge the engineering, start with `AGENTS.md` and the phase files, then look at how the workers are split.
