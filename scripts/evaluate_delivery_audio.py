"""Offline QA: run real Delivery audio through the normalizer and Orion's local PT recognizer.

Run with qr-transcriber/requirements.txt installed and an already downloaded
multilingual faster-whisper model. Contacts, providers and billing are unused.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.subscription_device_audio import _normalize_audio

# Independent labels written from the fixture scripts, before recognition.
REQUIRED = {
    "preco": ("preco", "agua", "vinte|20"),
    "retirada": ("nao", "retirar|retirada", "entrega"),
    "correcao": ("dois|2", "botijoes|botijao", "um so|1 so"),
    "endereco": ("flores", "cento e dois|102"),
    "comprovante": ("paguei", "pix", "conferir|confere"),
    "pendencia": ("entrega", "falar", "pessoa"),
}
# Each ordered claim has a business meaning. Alternate expressions may preserve it.
# Contradictory polarity, addresses and quantities fail even when a keyword is present.
SEMANTIC = {
    "preco": (
        ("preço", r"preco|valor|quanto (?:custa|esta|ta)"),
        ("água", r"agua"),
        ("20 L", r"(?:vinte|20) (?:l|lt|litros?)"),
    ),
    "retirada": (
        (
            "recusa da retirada",
            r"nao (?:posso|consigo|quero|tenho como) (?:ir )?(?:retirar|buscar|pegar)|(?:retirar|buscar|retirada) nao|sem poder retirar",
        ),
        (
            "entrega solicitada",
            r"(?:preciso|quero|pe[cç]o|prefiro|necessito)(?: de| da| que)? (?:entrega|entregar|entregue|que entregue)|(?:pode|tem como) (?:entregar|trazer)",
        ),
    ),
    "correcao": (
        ("produto", r"botijao|botijoes|gas"),
        (
            "corrigiu de dois para um",
            r"(?:dois|2).*?(?:na verdade|melhor|(?:so|apenas|somente) |deixa).*?(?:um|1)",
        ),
    ),
    "endereco": (
        ("logradouro Flores", r"(?:rua|travessa|avenida) (?:das )?flores"),
        ("número 102", r"cento e dois|102"),
    ),
    "comprovante": (
        (
            "declarou pagamento",
            r"paguei|ja (?:foi )?pago|fiz (?:o )?(?:pagamento|pix)|efetuei (?:o )?(?:pagamento|pix)",
        ),
        ("Pix", r"pix"),
        (
            "solicitou conferência",
            r"conferir|confere|conferem|verificar|verifica|confirmar|confirma|checar",
        ),
    ),
    "pendencia": (
        (
            "rastreio de entrega",
            r"(?:cade|onde (?:esta|ta)|o que houve com) (?:a |o )?(?:minha |meu )?(?:entrega|pedido)",
        ),
        (
            "solicitou pessoa",
            r"(?:falar|conversar) (?:com )?(?:(?:uma?|o|a) )?(?:pessoa|atendente|alguem|equipe|humano)",
        ),
    ),
}
NEGATED = {
    "preco": r"(?:cinco|dez|5|10) (?:l|lt|litros?)",
    "retirada": r"nao (?:preciso|quero) (?:de )?entrega|nao (?:entregue|mande|traga)",
    "comprovante": r"nao (?:paguei|foi pago|fiz)|(?:agendei|agendado)",
    "pendencia": r"nao (?:quero|preciso) (?:de )?(?:falar|conversar)",
    "correcao": r"(?:na verdade|melhor|deixa) (?:dois|2)",
}


def assess(name, transcript):
    clean = canonical(transcript)
    lexical = [
        term
        for term in REQUIRED[name]
        if not re.search(r"\b(?:" + term + r")\b", clean)
    ]
    missing = [
        label
        for label, pattern in SEMANTIC[name]
        if not re.search(r"\b(?:" + pattern + r")\b", clean)
    ]
    if name in NEGATED and re.search(r"\b(?:" + NEGATED[name] + r")\b", clean):
        missing.append("contradição")
    return {
        "lexical_passed": not lexical,
        "missing_lexical": lexical,
        "passed": not missing,
        "missing": missing,
    }


TRANSFORMS = {
    "limpo": "anull",
    "baixo": "volume=0.12",
    "muito-baixo": "volume=0.025",
    "rapido": "atempo=1.32",
    "muito-rapido": "atempo=1.58",
    "lento": "atempo=0.78",
    "voz-grave": "asetrate=43500,aresample=48000",
    "voz-aguda": "asetrate=53000,aresample=48000",
    "telefone": "highpass=f=350,lowpass=f=2600",
    "eco": "aecho=0.8:0.5:90:0.25",
    "inicio-silencioso": "adelay=700",
    "silencio-final": "apad=pad_dur=0.7",
    "ruido-suave": "anoisesrc=color=white:amplitude=0.018:seed=307[n];[0:a][n]amix=inputs=2:duration=first:normalize=0",
    "ruido-intenso": "anoisesrc=color=pink:amplitude=0.21:seed=503[n];[0:a][n]amix=inputs=2:duration=first:normalize=0",
    "vento": "anoisesrc=color=brown:amplitude=0.2:seed=72,lowpass=f=280[n];[0:a][n]amix=inputs=2:duration=first:normalize=0",
    "motor": "aevalsrc=0.07*sin(2*PI*85*t)+0.04*sin(2*PI*170*t):s=48000[n];[0:a][n]amix=inputs=2:duration=first:normalize=0",
    "musica-sintetica": "aevalsrc=0.035*sin(2*PI*330*t)+0.03*sin(2*PI*392*t):s=48000[n];[0:a][n]amix=inputs=2:duration=first:normalize=0",
    "interrupcao-curta": "volume=enable='between(t,0.7,0.78)':volume=0",
}


def variants(source, effect):
    process = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(source),
            "-filter_complex_threads",
            "1",
            "-filter_complex",
            effect,
            "-c:a",
            "libopus",
            "-b:a",
            "22k",
            "-ac",
            "1",
            "-threads",
            "1",
            "-f",
            "ogg",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
        timeout=20,
    )
    return bytearray(process.stdout)


def canonical(txt):
    return " ".join(
        re.findall(
            "[a-z0-9]+",
            unicodedata.normalize("NFKD", txt.casefold())
            .encode("ascii", "ignore")
            .decode(),
        )
    )


def recognizer(model, engine, guidance):
    # Separate offline implementations let us measure an engine with different weights.
    # We never acquire credentials or contact a provider here.
    if engine == "whispercpp":
        import numpy as np
        from pywhispercpp.model import Model

        if not model.is_file():
            raise ValueError("Informe um arquivo local de pesos GGML.")
        params = {
            "language": "pt",
            "no_context": True,
            "n_threads": 2,
            "print_progress": False,
            "print_realtime": False,
            "print_timestamps": False,
            "temperature": 0.0,
        }
        if guidance:
            params["initial_prompt"] = guidance
        cpp = Model(str(model.resolve()), redirect_whispercpp_logs_to=None, **params)

        def recognize(audio):
            decoded = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-threads",
                    "1",
                    "-f",
                    "ogg",
                    "-i",
                    "pipe:0",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-f",
                    "f32le",
                    "pipe:1",
                ],
                input=audio,
                capture_output=True,
                check=True,
                timeout=12,
            )
            segments = cpp.transcribe(np.frombuffer(decoded.stdout, dtype="<f4").copy())
            return " ".join(
                segment.text.strip() for segment in segments if segment.text.strip()
            )

        return recognize
    spec = importlib.util.spec_from_file_location(
        "orion_local_asr", ROOT / "qr-transcriber/app.py"
    )
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    os.environ["QR_ASR_MODEL"] = str(model.resolve())
    os.environ.setdefault("QR_ASR_CPU_THREADS", "2")
    service._model = service._create_model()
    if guidance:
        original = service._model.transcribe
        service._model.transcribe = lambda *args, **kwargs: original(
            *args, initial_prompt=guidance, **kwargs
        )
    return lambda audio: service._recognize(audio, "pt")


async def run(model, output, inputs, conditions, engine, use_vocabulary):
    from fastapi import HTTPException

    common_words = "Distribuidora de gás e água mineral. Botijão, galão, regulador, mangueira, vasilhame, entrega, retirada, Pix, troco, bairro e endereço."
    recognize = recognizer(model, engine, common_words if use_vocabulary else None)
    out = []
    for name, expected in REQUIRED.items():
        for scenario in conditions:
            filtergraph = TRANSFORMS[scenario]
            row = {"fixture": name, "condition": scenario, "required": list(expected)}
            start = time.perf_counter()
            try:
                data = variants(inputs / f"{name}.ogg", filtergraph)
                audio, duration = await _normalize_audio(data, "audio/ogg", 300)
                transcript = recognize(bytes(audio))
                row.update(
                    transcript=transcript,
                    **assess(name, transcript),
                    model=model.name,
                    engine=engine,
                    domain_vocabulary=use_vocabulary,
                    corpus=inputs.name,
                    duration=round(duration, 3),
                )
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
                HTTPException,
            ) as error:
                row.update(error=type(error).__name__, passed=False)
            row["elapsed_seconds"] = round(time.perf_counter() - start, 3)
            out.append(row)
            checkpoint = output.with_suffix(".tmp")
            checkpoint.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
            checkpoint.replace(output)
    durations = sorted(row["elapsed_seconds"] for row in out)
    print(
        json.dumps(
            {
                "executed": len(out),
                "passed": sum(row["passed"] for row in out),
                "elapsed_p50": statistics.median(durations),
                "elapsed_p95": durations[int(len(out) * 0.95)],
                "elapsed_p99": durations[int(len(out) * 0.99)],
                "service": engine,
                "domain_vocabulary": use_vocabulary,
                "model": model.name,
                "corpus": inputs.name,
                "lexical_passed": sum(bool(row.get("lexical_passed")) for row in out),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--model", type=Path, required=True)
    args.add_argument("--output", type=Path, required=True)
    args.add_argument(
        "--inputs", type=Path, default=ROOT / "tests/fixtures/audio/delivery"
    )
    args.add_argument(
        "--conditions", nargs="+", choices=tuple(TRANSFORMS), default=tuple(TRANSFORMS)
    )
    args.add_argument(
        "--engine", choices=["faster-whisper", "whispercpp"], default="faster-whisper"
    )
    args.add_argument("--domain-vocabulary", action="store_true")
    options = args.parse_args()
    asyncio.run(
        run(
            options.model,
            options.output,
            options.inputs,
            options.conditions,
            options.engine,
            options.domain_vocabulary,
        )
    )
