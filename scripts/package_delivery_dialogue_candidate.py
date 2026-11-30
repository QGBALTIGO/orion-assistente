"""Build one reviewed runtime overlay on an immutable running Orion image.

Run from a full Orion checkout. This command never pushes to a registry or
changes Railway. The manifest records Git sources and the bytes verified in
both containers. CI can publish the exact local tag after qualifying it.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


REGISTRY = 'ghcr.io/qgbaltigo/orion-assistente-'
SERVICES = {
    'api': ('121f48cd09cb2a2dd923eef5edf3e826bc3f842f5ea6c4e1553ceb131dc34386',
            '00e2948286b7700e173b64197d929e76e804120c', '/srv/app'),
    'bridge': ('4580a86c16bb345fa4a25c937d9e025ad4359b871a5b09b416dd6c7d539d7c10',
               '6c0b1c6d8a74d0f7bd2c8be5d9b61e383bdc543c', '/srv/qr'),
}
# This pinned bridge image predates the confirmed Git module. Keep the sole
# observed discrepancy explicit so that unrelated file omissions still fail.
BRIDGE_MODULE_ABSENT_FROM_IMAGE = 'qr-bridge/src/delivery-confirmation.mjs'
BRIDGE_RUNTIME_SOURCE = 'qr-bridge/src/device-runtime.mjs'
BRIDGE_CONFIRMATION_LINES = (
    b"import {deliveryPresentationFromPermit} from './delivery-confirmation.mjs';",
    b"        const deliveryPresentation=canRecheck?deliveryPresentationFromPermit(permit,expected):null;",
    b"          ...(deliveryPresentation?{deliveryPresentation}:{}),",
)
API_FILES = frozenset('''app/commercial_service.py app/delivery_address.py app/delivery_cash_change.py
app/delivery_conversation_address.py app/delivery_conversation_edits.py app/delivery_conversation_events.py
app/delivery_conversation_exchange.py app/delivery_conversation_progress.py app/delivery_conversation_schedule.py
app/delivery_customer_requests.py app/delivery_handoff.py app/delivery_inbound_media.py app/delivery_logistics.py
app/delivery_receiving.py app/delivery_repeat_orders.py app/delivery_split_orders.py app/delivery_storefront.py
app/delivery_telemetry.py app/delivery_whatsapp.py app/inbox_control.py app/inbox_conversations.py
app/inbox_runtime.py app/qr_channels.py app/static/orion-conversations.js app/static/orion-suite.js
app/subscription_device_schemas.py app/subscription_devices.py'''.split())
BRIDGE_FILES = frozenset('''qr-bridge/src/channel-broker.mjs qr-bridge/src/channel-manager.mjs qr-bridge/src/channel-session.mjs
qr-bridge/src/chatbot-input.mjs qr-bridge/src/delivery-confirmation.mjs qr-bridge/src/delivery-input.mjs
qr-bridge/src/device-runtime.mjs'''.split())
OPTIONAL_API_FILES = frozenset({
    'app/delivery_product_text.py', 'app/delivery_whatsapp_catalog.py',
    'app/delivery_late_messages.py', 'app/delivery_orders.py', 'app/static/orion-delivery-orders.js',
})
QUALIFICATION_SCRIPTS = frozenset('''scripts/delivery_simulation_cases.py scripts/evaluate_delivery_audio.py
scripts/qualify_delivery_dialogue.sh scripts/review_delivery_transcripts.py scripts/run_delivery_lab.sh
scripts/simulate_delivery_conversations.py scripts/package_delivery_dialogue_candidate.py
scripts/qualify_delivery_runtime_images.sh scripts/qualify_delivery_test_store.py'''.split())


def git(*args):
    return subprocess.check_output(['git', *args])


def sha(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def pins(service):
    digest, revision, _ = SERVICES[service]
    image = REGISTRY + ('api' if service == 'api' else 'qr-bridge')
    return image + '@sha256:' + digest, revision


def files_for(service, base_ref, revision):
    if not all(re.fullmatch('[0-9a-f]{40}', ref) for ref in (base_ref, revision)):
        raise ValueError('Use full immutable Git SHAs')
    subprocess.run(['git', 'merge-base', '--is-ancestor', base_ref, revision], check=True)
    roots = ['app', 'scripts', 'alembic', 'alembic.ini', 'landing', 'Dockerfile', 'pyproject.toml', 'requirements.lock'] if service == 'api' else ['qr-bridge']
    tokens = git('diff', '--no-renames', '--name-status', '-z', base_ref, revision, '--', *roots).decode().split('\0')
    if tokens.pop() or len(tokens) % 2:
        raise RuntimeError('Invalid source diff')
    selected = {}
    required = API_FILES if service == 'api' else BRIDGE_FILES
    allowed = required | OPTIONAL_API_FILES if service == 'api' else required
    for status, path in zip(tokens[::2], tokens[1::2], strict=True):
        if path in QUALIFICATION_SCRIPTS or path.startswith('qr-bridge/test/'):
            continue
        if path in ('Dockerfile', 'requirements.lock', 'pyproject.toml'):
            continue  # Validated below; test-only Python requirements stay in CI.
        if path not in allowed or status not in ('A', 'M'):
            raise ValueError(f'Unreviewed runtime delta for {service}: {status} {path}')
        mode = git('ls-tree', '--format=%(objectmode)', revision, '--', path).decode().strip()
        if mode != '100644':
            raise ValueError(f'Unexpected Git mode {mode}: {path}')
        selected[path] = status
    if not required <= selected.keys():
        raise ValueError('Incomplete runtime source delta: '+', '.join(sorted(required - selected.keys())))
    return selected


def validate_dependencies(base, revision):
    import tomllib

    def blob(ref, path):
        return git('cat-file', 'blob', f'{ref}:{path}')

    before = tomllib.loads(blob(base, 'pyproject.toml').decode())
    after = tomllib.loads(blob(revision, 'pyproject.toml').decode())
    if before != after:
        before['project']['optional-dependencies']['test'].append('reportlab==4.4.9')
        if before != after:
            raise ValueError('Additional Python project changes need release review')
    def lock(ref):
        return {line.strip() for line in blob(ref, 'requirements.lock').decode().splitlines()
                if line.strip() and not line.lstrip().startswith('#')}
    previous, current = lock(base), lock(revision)
    if previous - current or current - previous != {'charset-normalizer==3.5.2','reportlab==4.4.9'}:
        raise ValueError('Unexpected runtime requirement changes')
    for pin in ('Pillow==13.0.0', 'pypdf==6.21.4'):
        if pin not in current:
            raise ValueError(f'Missing reviewed dependency pin {pin}')
    older = blob(base, 'Dockerfile')
    requested = older.replace(b'postgresql-client-16 ffmpeg \\', b'postgresql-client-16 ffmpeg tesseract-ocr tesseract-ocr-por \\')
    if requested == older or requested != blob(revision, 'Dockerfile'):
        raise ValueError('Additional API build changes need release review')


# Read only the explicitly allowed source files. Missing and non-regular files
# have different meanings when adding a module to an independently patched image.
READ_PY = """import base64,json,sys
from pathlib import Path
root=Path.cwd().resolve()
result={}
for name in json.loads(sys.argv[1]):
    p=root/name
    if p.parent.resolve()!=p.parent or p.is_symlink(): raise RuntimeError('Unexpected symlink '+name)
    if not p.exists(): result[name]=None; continue
    if not p.is_file() or p.stat().st_size>8000000: raise RuntimeError('Unexpected source '+name)
    result[name]=base64.b64encode(p.read_bytes()).decode('ascii')
print(json.dumps(result))"""
READ_JS = """const fs=require('node:fs'), p=require('node:path'), data={};
for(const name of JSON.parse(process.argv[1])){
  const file=p.resolve(name), parent=p.dirname(file);
  if(fs.realpathSync(parent)!==parent) throw Error('Unexpected symlink '+name);
  const s=fs.lstatSync(file,{throwIfNoEntry:false});
  if(!s){data[name]=null;continue;}
  if(!s.isFile()||s.size>8000000) throw Error('Unexpected source '+name);
  data[name]=fs.readFileSync(file).toString('base64');
}process.stdout.write(JSON.stringify(data));"""


def read_image(service, image, names):
    binary, command = ('python', READ_PY) if service == 'api' else ('node', READ_JS)
    flag = '-c' if service == 'api' else '-e'
    raw = subprocess.check_output(['docker', 'run', '--rm', '--platform', 'linux/amd64', '--network', 'none',
                                   '--read-only', '--entrypoint', binary, image, flag, command, json.dumps(names)])
    entries = json.loads(raw)
    if set(entries) != set(names):
        raise ValueError('Image source inventory mismatch')
    return {name: None if data is None else base64.b64decode(data, validate=True) for name,data in entries.items()}


def merged_source(name, live, base, wanted, stage):
    if live == base or live == wanted:
        return wanted
    if base is None or live is None:
        raise ValueError(f'Source presence conflicts with reviewed addition/change: {name}')
    ours, ancestor, theirs = [stage / n for n in ('live','ancestor','candidate')]
    for path,data in ((ours,live),(ancestor,base),(theirs,wanted)):
        path.write_bytes(data)
    result = subprocess.run(['git','merge-file','--stdout','--diff3',str(ours),str(ancestor),str(theirs)],
                            check=False, capture_output=True)
    if result.returncode == 0:
        return result.stdout
    if 1 <= result.returncode <= 127:
        # The release repository already uses this restricted fallback for clean
        # adjacent, disjoint line edits. Overlapping live work remains a failure.
        from package_delivery_release import merge_disjoint_lines
        merged = merge_disjoint_lines(base, live, wanted)
        if merged is not None:
            return merged
    raise ValueError(f'Live source conflict in {name}: live={sha(live)}, base={sha(base)}, candidate={sha(wanted)}')


def config(image):
    data = json.loads(subprocess.check_output(['docker','image','inspect',image]))[0]
    if data['Os'] != 'linux' or data['Architecture'] != 'amd64':
        raise ValueError('Expected Linux amd64')
    return data['Config']


def build(args):
    service, before, revision = args.service, args.base_ref, args.revision
    base, verified_git = pins(service)
    if args.base_image != base or before != verified_git:
        raise ValueError(f'{service} base differs from the reviewed Railway digest or Git comparison ref')
    if not re.fullmatch(r'[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9._-]{0,127}', args.tag):
        raise ValueError('Use a local Docker tag')
    paths = files_for(service,before,revision)
    if service == 'api':
        validate_dependencies(before,revision)
    destination = {path:path.removeprefix('qr-bridge/') for path in paths}
    if args.plan:
        print(json.dumps({'base_image':base, 'base_ref':before, 'revision':revision,'service':service,'files':list(paths)}, indent=2))
        return
    subprocess.run(['docker','pull','--platform','linux/amd64',base],check=True)
    settings = config(base)
    workdir = SERVICES[service][2]
    if settings['WorkingDir'] != workdir:
        raise ValueError('Unexpected base image workdir')
    live = read_image(service, base, list(destination.values()))
    bridge_predates_confirmation = service == 'bridge' and live[destination[BRIDGE_MODULE_ABSENT_FROM_IMAGE]] is None
    manifest = {'service':service,'base_image':base,'base_ref':before,'revision':revision,'files':{}}
    with tempfile.TemporaryDirectory(prefix='orion-dialogue-') as temp:
        stage = Path(temp)
        overlay = stage/'overlay'
        overlay.mkdir()
        desired = {}
        for path,status in paths.items():
            name = destination[path]
            orig = None if status == 'A' else git('cat-file','blob',f'{before}:{path}')
            source = git('cat-file','blob',f'{revision}:{path}')
            merge_base = orig
            if bridge_predates_confirmation and path == BRIDGE_MODULE_ABSENT_FROM_IMAGE:
                merge_base = None
            if bridge_predates_confirmation and path == BRIDGE_RUNTIME_SOURCE:
                for line in BRIDGE_CONFIRMATION_LINES:
                    if merge_base.count(line + b"\n") != 1 or line in (live[name] or b""):
                        raise ValueError('Unexpected confirmation wiring in the pinned bridge predecessor')
                    merge_base = merge_base.replace(line + b"\n", b"", 1)
            data = merged_source(path, live[name], merge_base, source, stage)
            output = overlay/name
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_bytes(data)
            desired[name] = data
            manifest['files'][path] = {'source_before':sha(orig),'source_after':sha(source),
                                       'live_before':sha(live[name]),'live_after':sha(data)}
        steps = [f'FROM {base}', 'COPY overlay/ ./']
        if service == 'api':
            prior_user = settings['User']
            if not re.fullmatch(r'(?:appuser|10001)(?::(?:appuser|10001))?', prior_user or ''):
                raise ValueError('Unexpected API process user; will not change runtime privileges')
            steps += ['USER root',
                'RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por && rm -rf /var/lib/apt/lists/*',
                'RUN python -m pip install --no-deps --only-binary=:all: Pillow==13.0.0 pypdf==6.21.4 && python -m pip check',
                'USER '+prior_user,
                "RUN tesseract --list-langs | grep -Fx por && tesseract --list-langs | grep -Fx eng && ffmpeg -version >/dev/null && ffprobe -version >/dev/null",
                "RUN python -c \"from PIL import Image; from pypdf import PdfReader, apply_configuration; from app import delivery_inbound_media, delivery_whatsapp; from app.main import app\""]
        else:
            runtime = desired['src/device-runtime.mjs']
            session = desired["src/channel-session.mjs"]
            if not all(line in runtime for line in BRIDGE_CONFIRMATION_LINES) or b"buildAssistantPresentation(nativeDelivery" not in session:
                raise ValueError('The bridge runtime does not route the reviewed confirmation presentation')
            steps += ['RUN '+ ' && '.join('node --check '+name for name in desired)]
        steps += [f'LABEL org.opencontainers.image.revision="{revision}" org.opencontainers.image.base.name="{base}"']
        (stage/'Dockerfile').write_text('\n'.join(steps)+'\n')
        subprocess.run(['docker','build','--platform','linux/amd64','--tag',args.tag,str(stage)],check=True)
        packaged = config(args.tag)
        for key in ('WorkingDir','Entrypoint','Cmd','User','Env','ExposedPorts','Healthcheck','Volumes'):
            if packaged.get(key) != settings.get(key):
                raise ValueError(f'Unexpected runtime configuration change: {key}')
        if packaged['Labels'].get('org.opencontainers.image.revision') != revision:
            raise ValueError('Image release label mismatch')
        final = read_image(service,args.tag,list(desired))
        if final != desired:
            raise ValueError('Packaged source bytes differ from reviewed overlay')
    args.manifest.parent.mkdir(parents=True,exist_ok=True)
    args.manifest.write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    print(f'Validated local candidate for {service}: {args.tag} ({len(paths)} runtime files)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--service', choices=tuple(SERVICES), required=True)
    parser.add_argument('--base-image', required=True)
    parser.add_argument('--base-ref', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--manifest', type=Path, default=Path('delivery-dialogue-manifest.json'))
    parser.add_argument('--plan', action='store_true', help='Validate the Git delta and print its inventory without Docker')
    build(parser.parse_args())
