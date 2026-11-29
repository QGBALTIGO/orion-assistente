"""Read-only official consultation, for operation with an authorized MS taxpayer A1."""

import argparse
from getpass import getpass
from pathlib import Path

from app.fiscal.authorizer import consult, tls_context
from app.fiscal.certificates import inspect_a1
from app.fiscal.domain import cnpj


def main():
    parser = argparse.ArgumentParser(description="Consultar o serviço em homologação de MS")
    parser.add_argument("--modelo", choices=("55", "65", "57", "58"), required=True)
    parser.add_argument("--cnpj", required=True)
    parser.add_argument("--a1", type=Path, required=True)
    args = parser.parse_args()
    with args.a1.open("rb") as handle:
        raw = handle.read(65537)
    key, cert, chain, _ = inspect_a1(raw, getpass("Senha do A1: "), cnpj(args.cnpj))
    result = consult(args.modelo, tls_context(key, cert, chain))
    print(f"MS homologação modelo {args.modelo} — {result.code} — {result.reason}")


if __name__ == "__main__":
    main()
