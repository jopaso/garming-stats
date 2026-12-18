"""Primer inicio de sesión, pensado para una terminal.

    python -m fetch.login

Pide el código MFA por teclado si Garmin lo exige y guarda los tokens en el
volumen. No escribe la contraseña ni el código en el registro.
"""

from __future__ import annotations

from fetch.garmin_auth import GarminLoginError, connect


def main() -> int:
    try:
        connect(interactive=True)
    except GarminLoginError as exc:
        print(f"ERROR: {exc}")
        return 1
    print("Sesión guardada. Ya puedes lanzar python -m fetch.sync sin contraseña nueva.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
