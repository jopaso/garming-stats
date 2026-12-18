"""Inicio de sesión en Garmin Connect con tokens y doble factor.

El correo y la contraseña salen del entorno. Los tokens se guardan en el
volumen (GARMIN_TOKEN_DIR), nunca en el repositorio. Si la cuenta tiene
verificación en dos pasos, el primer login necesita un código de un solo uso:
`--mfa-code`, la variable GARMIN_MFA_CODE o el archivo `mfa_code` de esa carpeta.
Después bastan los tokens, que Garmin renueva solos.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


class GarminLoginError(RuntimeError):
    pass


def token_dir() -> Path:
    raw = os.getenv("GARMIN_TOKEN_DIR") or os.getenv("DATA_DIR") or "data"
    path = Path(raw)
    if path.name != "garmin" and os.getenv("GARMIN_TOKEN_DIR") is None:
        path = path / "garmin"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _consume_code_file(folder: Path) -> str | None:
    path = folder / "mfa_code"
    if not path.exists():
        return None
    code = path.read_text(encoding="utf-8").strip()
    path.unlink(missing_ok=True)
    return code or None


def _save_state(folder: Path, state) -> None:
    path = folder / "mfa_state.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    path.chmod(0o600)


def _load_state(folder: Path):
    path = folder / "mfa_state.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def connect(mfa_code: str | None = None, *, interactive: bool = False):
    """Devuelve un cliente garminconnect ya autenticado."""
    try:
        from garminconnect import (  # type: ignore
            Garmin,
            GarminConnectAuthenticationError,
        )
    except ImportError as exc:
        raise GarminLoginError(
            "Falta garminconnect. Instálalo con pip install -r fetch/requirements.txt"
        ) from exc

    folder = token_dir()
    email = os.getenv("GARMIN_EMAIL") or None
    password = os.getenv("GARMIN_PASSWORD") or None
    code = (mfa_code or os.getenv("GARMIN_MFA_CODE") or _consume_code_file(folder) or "").strip() or None

    if interactive:
        def prompt() -> str:
            typed = input("Código de verificación de Garmin (MFA): ").strip()
            if not typed:
                raise GarminLoginError("No se ha introducido el código MFA")
            return typed

        client = Garmin(email, password, prompt_mfa=prompt, return_on_mfa=False)
        try:
            client.login(str(folder))
        except GarminConnectAuthenticationError as exc:
            raise GarminLoginError(f"Garmin ha rechazado el inicio de sesión: {exc}") from exc
        return client

    client = Garmin(email, password, return_on_mfa=True)
    try:
        status, state = client.login(str(folder))
    except GarminConnectAuthenticationError as exc:
        raise GarminLoginError(f"Garmin ha rechazado el inicio de sesión: {exc}") from exc

    if status == "needs_mfa":
        pending = state if state is not None else _load_state(folder)
        if pending is None:
            raise GarminLoginError("Garmin pide MFA y no hay estado de sesión para continuar")
        if not code:
            try:
                _save_state(folder, pending)
            except TypeError as exc:
                raise GarminLoginError(
                    "Garmin pide un código MFA. Ejecuta `python -m fetch.login` en una terminal "
                    "o repite el sync con --mfa-code."
                ) from exc
            raise GarminLoginError(
                "Garmin pide verificación en dos pasos. Repite el comando con "
                "--mfa-code CODIGO (caduca enseguida) o escribe el código en "
                f"{folder / 'mfa_code'} y vuelve a lanzar el sync. "
                "Cuando entre, los tokens quedan guardados y no hará falta repetirlo."
            )
        try:
            client.resume_login(pending, code)
        except Exception as exc:
            raise GarminLoginError(f"El código MFA no ha servido: {exc}") from exc
        dumper = getattr(getattr(client, "client", None), "dump", None)
        if dumper:
            dumper(str(folder))
        state_path = folder / "mfa_state.json"
        state_path.unlink(missing_ok=True)
        # El código de entorno no se borra aquí: quien despliega debe vaciar GARMIN_MFA_CODE.
    return client
