#!/usr/bin/env python3
"""Prepare a TrueNAS Custom App, reusing the existing dashboard data volume."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
RECEIPT = ROOT / 'migration-state.json'
OUTPUT = ROOT / 'truenas-app.yaml'

def docker(*args, capture=False):
    return subprocess.run(['docker', *args], cwd=ROOT, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout

def deployment(container, env_path):
    if (container.get('Config', {}).get('Labels') or {}).get('com.docker.compose.project', '').startswith('ix-'):
        raise ValueError('This container is already managed by TrueNAS. Update it from Apps instead.')
    mounts = [m for m in container.get('Mounts', []) if m.get('Destination') == '/data']
    if len(mounts) != 1 or mounts[0].get('Type') != 'volume' or not mounts[0].get('Name'):
        raise ValueError('Expected the existing named /data volume. No migration changes were made.')
    name = mounts[0]['Name']
    bindings = container.get('HostConfig', {}).get('PortBindings', {}).get('8080/tcp') or []
    if not bindings:
        raise ValueError('Cannot find the current published dashboard port.')
    binding = bindings[0]
    host = binding.get('HostIp') or '0.0.0.0'
    if ':' in host:
        host = '[' + host + ']'
    port = binding['HostPort']
    # JSON is valid YAML. Avoid hand-escaping dataset paths or volume names.
    return {
      'services': {'twinhole': {
        'image': 'twinhole:4.1.0', 'pull_policy': 'never', 'restart': 'unless-stopped',
        'ports': [f'{host}:{port}:8080'], 'env_file': [str(env_path)],
        'environment': {'DATA_DIR': '/data'}, 'volumes': ['existing-data:/data'],
        'read_only': True, 'tmpfs': ['/tmp'], 'cap_drop': ['ALL'],
        'security_opt': ['no-new-privileges:true']
      }},
      'volumes': {'existing-data': {'external': True, 'name': name}},
      'x-portals': [{'host': binding.get('HostIp') or '0.0.0.0', 'name': 'Web UI', 'path': '/', 'port': int(port), 'scheme': 'http'}]
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', help='Existing container ID if Compose cannot locate it.')
    parser.add_argument('--handover', action='store_true', help='Stop the old container after preparation; then install via TrueNAS Apps.')
    parser.add_argument('--rollback', action='store_true', help='Restart the old container after stopping the new app in TrueNAS.')
    args = parser.parse_args()
    if args.rollback:
        saved = json.loads(RECEIPT.read_text())
        docker('update', '--restart=' + saved['restart_policy'], saved['container'])
        docker('start', saved['container'])
        print('Old dashboard restarted. Keep the TrueNAS app stopped until migration is retried.')
        return
    if args.handover:
        saved = json.loads(RECEIPT.read_text())
        if not OUTPUT.is_file():
            raise ValueError('Run preparation first.')
        # Clear restart policy first, so a host reboot cannot start two dashboards on the same port.
        docker('update', '--restart=no', saved['container'])
        try:
            docker('stop', saved['container'])
        except subprocess.CalledProcessError:
            docker('update', '--restart=' + saved['restart_policy'], saved['container'])
            raise
        print('Old dashboard stopped. Install truenas-app.yaml in Apps > Discover Apps > Install via YAML.')
        print('The existing data volume is preserved. Do not run docker compose up again after migration.')
        return
    env = ROOT / '.env'
    if not env.is_file():
        raise ValueError('Keep this updated folder beside your existing .env file. The password is not copied into generated YAML.')
    container_id = args.container
    if not container_id:
        ids = docker('compose', 'ps', '-a', '-q', 'twinhole', capture=True).strip().splitlines()
        if len(ids) != 1:
            raise ValueError('Cannot identify the old container. Run again with --container CONTAINER_ID from docker ps -a.')
        container_id = ids[0]
    container = json.loads(docker('inspect', container_id, capture=True))[0]
    config = deployment(container, env)
    current_id = container['Id']
    policy = container.get('HostConfig', {}).get('RestartPolicy', {}).get('Name') or 'no'
    if policy == 'on-failure':
        count = container.get('HostConfig', {}).get('RestartPolicy', {}).get('MaximumRetryCount', 0)
        if count: policy += ':' + str(count)
    if RECEIPT.exists():
        old = json.loads(RECEIPT.read_text())
        if old['container'] != current_id:
            raise ValueError('A migration record exists for a different container. Check it before continuing.')
        policy = old['restart_policy']
    # Verify the data volume is present before doing any build or handover.
    docker('volume', 'inspect', config['volumes']['existing-data']['name'], capture=True)
    docker('build', '-t', 'twinhole:4.1.0', '.')
    OUTPUT.write_text(json.dumps(config, indent=2) + '\n')
    RECEIPT.write_text(json.dumps({'container': current_id, 'restart_policy': policy}, indent=2) + '\n')
    print('\nPrepared ' + str(OUTPUT))
    print('The old dashboard is still running. Next: sudo python3 prepare_truenas.py --handover')
    print('Then paste truenas-app.yaml into TrueNAS Apps > Discover Apps > Install via YAML; name the app twinhole.')
    print('Keep this folder and its .env file in place; the TrueNAS app references the .env by absolute path.')

if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, IndexError, KeyError) as error:
        print('Migration stopped: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
