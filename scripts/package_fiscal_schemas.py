"""Reproduce the pinned offline schema bundle from verified NFePHP checkouts."""

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib
import json
import subprocess


PACKAGES = {
    "nfe": ("bc862a89ad89408d52c741bb0c9bebbfe6daf6aa", "PL_010h", "4.00", "NFe", "nfe"),
    "cte": ("6e8bca42c51644cae3c0508a0c4dafefffe40009", "PL_CTe_400_RTC", "4.00", "CTe", "cte"),
    "mdfe": ("0831983a55ea0ab86d656cd36dc3cbd1794e57fa", "PL_MDFe_300b", "3.00", "MDFe", "mdfe"),
}
OUT = Path(__file__).resolve().parents[1] / "app/fiscal/resources/schemas.zip"


def package(paths):
    files, manifest = {}, {}
    for family, (revision, folder, version, prefix, bare) in PACKAGES.items():
        root = paths[family]
        if (
            subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            != revision
        ):
            raise ValueError("Revisão inesperada de " + family)
        source = root / "schemes" / folder
        suffix = "" if family == "nfe" else prefix
        names = [
            bare,
            "proc" + prefix,
            "consSit" + prefix,
            "consStatServ" + suffix,
            "retConsSit" + prefix,
            "retConsStatServ" + suffix,
        ]
        if family == "nfe":
            names.extend(["enviNFe","retEnviNFe"])
        if family == "mdfe":
            names.extend(["consMDFeNaoEnc", "retConsMDFeNaoEnc"])
        queue = [name + "_v" + version + ".xsd" for name in names]
        if family == "nfe":
            queue.extend(name + "_v1.00.xsd" for name in ("envEventoCancNFe", "retEnvEventoCancNFe","procEventoCancNFe","envCCe","retEnvCCe","procCCeNFe"))
        while queue:
            name = queue.pop()
            if Path(name).name != name:
                raise ValueError("Referência XSD externa")
            key = family + "/" + name
            if key in files:
                continue
            data = (source / name).read_bytes()
            files[key] = data
            queue.extend(
                e.attrib["schemaLocation"] for e in ET.fromstring(data) if "schemaLocation" in e.attrib
            )
        license_path = next(root.glob("LICENSE*"))
        files[family + "/LICENSE.txt"] = license_path.read_bytes()
        manifest[family] = {
            "repository": "https://github.com/nfephp-org/sped-" + family,
            "commit": revision,
            "directory": folder,
            "files": {
                k.split("/", 1)[1]: hashlib.sha256(v).hexdigest()
                for k, v in sorted(files.items())
                if k.startswith(family + "/")
            },
        }
    files["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode()
    with ZipFile(OUT, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for family in PACKAGES:
        parser.add_argument("--" + family, required=True, type=Path)
    package(vars(parser.parse_args()))
