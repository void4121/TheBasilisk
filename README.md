# OSINT Platform
Modular, self-hosted OSINT workbench (cases + link-analysis graph + plugin transforms). See `AGENTS.md` and `docs/`.

## Quick start (Kali)
```
sudo apt install python3-venv nodejs npm      # Node 18+ needed only to BUILD the UI
make setup
make build && make run                        # open http://127.0.0.1:8000
```
Development: `make dev-api` and `make dev-web` in two terminals (UI on http://127.0.0.1:5173).
Only use against targets you own or are authorized to assess. Do not expose this app beyond localhost yet (no auth).
