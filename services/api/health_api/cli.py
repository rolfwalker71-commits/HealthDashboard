"""Kommandozeile für den Betrieb: `python -m health_api.cli apply-deletions [--ledger PFAD]`."""
import argparse
import asyncio

from .account import apply_ledger
from .config import get_settings
from .db import session_maker


async def _apply(path: str) -> int:
    async with session_maker()() as db:
        return await apply_ledger(db, path)


def main() -> None:
    ap = argparse.ArgumentParser(prog="health_api.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("apply-deletions", help="Löschprotokoll nach einer Wiederherstellung erneut anwenden")
    d.add_argument("--ledger", default=None)
    args = ap.parse_args()
    if args.cmd == "apply-deletions":
        path = args.ledger or get_settings().deletion_ledger
        if not path:
            raise SystemExit("Kein Löschprotokoll konfiguriert (HEALTH_DELETION_LEDGER oder --ledger).")
        print(f"{asyncio.run(_apply(path))} Konto/Konten erneut gelöscht.")


if __name__ == "__main__":
    main()
