#!/usr/bin/env python3

import json
import subprocess
import sys

from pathlib import Path
from importlib.metadata import version, PackageNotFoundError


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "versions.json"
REQUIREMENTS = ROOT / "requirements-sdk.txt"
CONSTRAINTS = ROOT / "constraints.txt"


def log(message):
    print(f"[CISEI-SDK-UPDATE] {message}", flush=True)


def installed_version(package):
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def run_pip(*args):
    subprocess.run(
        [sys.executable, "-m", "pip", *args],
        check=True,
    )


def main():
    log("Iniciando verificação dos SDKs.")

    for path in (MANIFEST, REQUIREMENTS, CONSTRAINTS):
        if not path.is_file():
            raise FileNotFoundError(path)

    expected = json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )

    for package, target in expected.items():
        current = installed_version(package)

        log(
            f"{package}: "
            f"instalado={current or 'ausente'} "
            f"oficial={target}"
        )

    log("Sincronizando SDKs e dependências.")

    run_pip(
        "install",
        "--no-cache-dir",
        "--no-index",
        "--find-links", str(ROOT),
        "--upgrade",
        "--upgrade-strategy", "only-if-needed",
        "-r", str(REQUIREMENTS),
        "-c", str(CONSTRAINTS),
    )

    log("Validando dependências.")

    run_pip("check")

    log("Validando versões finais.")

    for package, target in expected.items():
        current = installed_version(package)

        if current != target:
            raise RuntimeError(
                f"{package}: esperado={target}, "
                f"encontrado={current}"
            )

        log(f"{package}=={current}: OK")

    log("Atualização concluída com sucesso.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log(f"ERRO: {exc}")
        sys.exit(1)
