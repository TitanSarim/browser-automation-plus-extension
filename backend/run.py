"""Start the API server: python run.py"""
from __future__ import annotations

import uvicorn

from app.config import API_HOST, API_PORT


if __name__ == "__main__":
    import argparse
    from app import agent_state, config
    parser = argparse.ArgumentParser()
    parser.add_argument("--paused", action="store_true", help="Start with browser work paused")
    parser.add_argument("--dry-run", action="store_true", help="Do not submit applications")
    args = parser.parse_args()
    if args.paused:
        agent_state.STATE["kill_switch"] = True
    if args.dry_run:
        config.set_dry_run(True)
    # reload=False on Windows avoids orphaned reloader processes holding the port.
    uvicorn.run("app.main:app", host=API_HOST, port=API_PORT, reload=False)
