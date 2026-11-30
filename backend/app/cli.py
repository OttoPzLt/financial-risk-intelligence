"""Linea de comandos de operacion.

Ejemplos::

    python -m app.cli seed
    python -m app.cli create-user --username otto            # pide la contrasenia sin mostrarla
    python -m app.cli etl --group diario --trigger manual
    python -m app.cli etl --job crypto --force
    python -m app.cli bank --load --monitor
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import sys

from sqlalchemy import select

from app.db.seed import run_seed
from app.db.session import SessionLocal


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="fri")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    cu = sub.add_parser("create-user")
    cu.add_argument("--username", required=True)
    cu.add_argument("--role", default="admin", choices=["admin", "analyst", "viewer"])
    cu.add_argument("--password-env", help="Leer la contrasenia de esta variable de entorno (CI)")
    e = sub.add_parser("etl")
    g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--job")
    g.add_argument("--group")
    e.add_argument("--trigger", default="schedule", choices=["schedule", "manual", "api"])
    e.add_argument("--force", action="store_true")
    e.add_argument("--fail-on-error", action="store_true")
    b = sub.add_parser("bank")
    b.add_argument("--load", action="store_true")
    b.add_argument("--monitor", action="store_true")
    b.add_argument("--customers", type=int, default=700)
    args = p.parse_args(argv)

    db = SessionLocal()
    try:
        if args.cmd == "seed":
            print(json.dumps(run_seed(db)))
        elif args.cmd == "create-user":
            from app.core.security import hash_password
            from app.models import User

            pw = os.environ.get(args.password_env) if args.password_env else getpass.getpass("Contrasenia: ")
            if not pw:
                print("Contrasenia vacia", file=sys.stderr)
                return 2
            user = db.execute(select(User).where(User.username == args.username)).scalar_one_or_none()
            if user:
                user.password_hash = hash_password(pw)
                user.token_version += 1
                user.failed_attempts = 0
                user.locked_until = None
                print(f"Contrasenia actualizada para {args.username}")
            else:
                db.add(User(username=args.username, password_hash=hash_password(pw), role=args.role))
                print(f"Usuario {args.username} creado")
            db.commit()
        elif args.cmd == "etl":
            from app.etl.pipeline import GROUPS, run_job

            jobs = [args.job] if args.job else GROUPS[args.group]
            failed = False
            for code in jobs:
                run = run_job(db, code, trigger=args.trigger, force=args.force)
                print(json.dumps({"job": code, "status": run.status, "loaded": run.rows_loaded, "extracted": run.rows_extracted,
                                  "duplicates": run.duplicates, "rejected": run.rows_rejected, "api_calls": run.api_calls,
                                  "seconds": run.duration_seconds, "error": (run.error_message or "")[:300]}))
                failed |= run.status == "failed"
            return 1 if failed and args.fail_on_error else 0
        elif args.cmd == "bank":
            from app.banking.service import load_synthetic, run_monitoring

            if args.load:
                print(json.dumps(load_synthetic(db, n_customers=args.customers)))
            if args.monitor:
                res = run_monitoring(db)
                print(json.dumps({k: res[k] for k in ("transactions", "alerts_created", "threshold", "simulated_investigations")}))
                print(json.dumps(res["layers_test"], indent=1))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
