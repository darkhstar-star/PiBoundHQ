"""Check rendered Compose parity and stable release version consistency."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
IMAGE = 'ghcr.io/darkhstar-star/piboundhq'


def verify_tag(tag):
    assert re.fullmatch(r'v\d+\.\d+\.\d+', tag), 'Expected a stable vX.Y.Z tag'
    version = tag[1:]
    for file, expected in {
        'README.md': f'Current version: {version}',
        'server.py': f"'version': '{version}'",
        'static/index.html': f'PiBoundHQ {version} ·',
        'preview.html': f'PiBoundHQ {version} ·',
        'compose.registry.yaml': f'{IMAGE}:{version}',
        'prepare_truenas.py': f'twinhole:{version}',
    }.items():
        assert expected in (ROOT / file).read_text(), f'{file} does not match {tag}'


def verify_compose(local_path, registry_path):
    local = json.loads(Path(local_path).read_text())
    registry = json.loads(Path(registry_path).read_text())
    assert set(local['services']) == set(registry['services']) == {'twinhole'}
    assert set(local['volumes']) == set(registry['volumes']) == {'twinhole-data'}
    local_service = local['services']['twinhole']
    registry_service = registry['services']['twinhole']
    assert 'build' in local_service and 'build' not in registry_service
    local_service.pop('build')
    assert registry_service.pop('image').startswith(IMAGE + ':')
    assert local_service.pop('image') == 'twinhole:local'
    assert local == registry, 'Registry and local Compose definitions have drifted'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compose', nargs='*')
    parser.add_argument('--tag')
    args = parser.parse_args()
    if args.tag and not args.compose:
        verify_tag(args.tag)
    elif len(args.compose) == 2 and not args.tag:
        verify_compose(*args.compose)
    else:
        parser.error('Pass two rendered Compose JSON files or --tag vX.Y.Z')
