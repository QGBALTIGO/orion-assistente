"""Save a private, reproducible simulation with the official local RTC calculator."""

import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from app.fiscal.rtc_calculator import simulate


def save(source, destination, port):
    with source.open("rb") as file:
        raw = file.read(131073)
    result, manifest = simulate(raw, port)
    with NamedTemporaryFile(dir=destination.parent) as temporary:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("operacao.json", raw)
            archive.writestr("memoria.json", result)
            archive.writestr(
                "versoes-e-hashes.json", json.dumps(manifest, ensure_ascii=False)
            )
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, destination)


def main():
    parser = argparse.ArgumentParser(
        description="Simular IBS/CBS e IS na calculadora oficial offline."
    )
    parser.add_argument("operacao", type=Path)
    parser.add_argument("arquivo", type=Path)
    parser.add_argument("--porta", type=int, default=8080)
    args = parser.parse_args()
    if not 1 <= args.porta <= 65535:
        parser.error("Confira a porta local da calculadora.")
    save(args.operacao, args.arquivo, args.porta)
    print("Simulação e memória de cálculo gravadas.")


if __name__ == "__main__":
    main()
