# Changelog

All notable changes to **RPM-Shop** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Scaffolded Python FastAPI + SQLite backend (`backend/db.py`, `backend/main.py`, `backend/requirements.txt`) with REST APIs for shopping list items, recipes, serving scaling, and `/ws` WebSocket real-time sync.
- Added [AGENT.md](AGENT.md), [GEMINI.md](GEMINI.md), and [CHANGELOG.md](CHANGELOG.md).

### Changed
- Updated [shopping_list_app_architecture.md](shopping_list_app_architecture.md) for self-hosting on Asahi Linux (Apple Silicon) behind Cloudflare Tunnel and Cloudflare Access.
- Refined [README.md](README.md) to separate out planned features across Core Shopping List, Recipe Book & List Integration, and Quality of Life.
