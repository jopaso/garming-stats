"""Planificador del contenedor de sincronización.

Actividades cada SYNC_INTERVAL_SECONDS (15 min por defecto). Salud a las horas
de HEALTH_SYNC_HOURS (7 y 21, en la zona TZ). Una copia de la base al día en
/data/backups, dentro del volumen y fuera de git.
"""

from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fetch.sync import run


def _hours() -> set[int]:
    raw = os.getenv("HEALTH_SYNC_HOURS", "7,21")
    found = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            found.add(int(part) % 24)
    return found or {7, 21}


def _backup(db_file: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    dest = folder / f"endurance-{stamp}.db"
    if dest.exists() or not db_file.exists():
        return
    source = sqlite3.connect(db_file)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    copies = sorted(folder.glob("endurance-*.db"))
    for old in copies[:-14]:
        old.unlink(missing_ok=True)
    print(f"Copia de seguridad: {dest}")


def main() -> None:
    interval = int(os.getenv("SYNC_INTERVAL_SECONDS", "900"))
    tz = ZoneInfo(os.getenv("TZ") or os.getenv("TIMEZONE") or "Europe/Madrid")
    data_dir = Path(os.getenv("DATA_DIR") or "data")
    db_file = Path(os.getenv("DATABASE_PATH") or data_dir / "endurance.db")
    print(f"Planificador activo. Intervalo de actividades: {interval}s. Salud a las {sorted(_hours())}.")
    # La primera vez recupera salud aunque no sea la hora prevista.
    # Los siguientes arranques esperan a las 7:00 y a las 21:00.
    try:
        from api.app.db import connect, init_db

        init_db()
        with connect() as probe:
            done = probe.execute(
                "SELECT value FROM sync_state WHERE key = 'health_backfill_done'"
            ).fetchone()
        if done is None:
            run(scope="health")
    except Exception as exc:
        print(f"[salud inicial] {exc}")
    last_activity = 0.0
    health_done: set[str] = set()
    while True:
        now = time.time()
        if now - last_activity >= interval:
            try:
                run(scope="activities", with_gpx=True)
            except Exception as exc:
                print(f"[actividades] {exc}")
            last_activity = time.time()
        local = datetime.now(tz)
        slot = f"{local.date().isoformat()}T{local.hour:02d}"
        if local.hour in _hours() and slot not in health_done:
            try:
                run(scope="health")
                health_done.add(slot)
            except Exception as exc:
                print(f"[salud] {exc}")
        try:
            _backup(db_file, data_dir / "backups")
        except Exception as exc:
            print(f"[copia] {exc}")
        # No acumula huecos de más de un día.
        if len(health_done) > 48:
            health_done.clear()
        time.sleep(30)


if __name__ == "__main__":
    main()
