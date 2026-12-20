"""Stage a revision without traffic. Promote only verified builds and roll back failed checks."""
import json
import os
import subprocess
import sys
import time
from urllib.request import urlopen

PUBLIC = 'https://dogsledkart.cloud.run'
TAG = 'game-candidate'


def cloud(command, *args):
    output = subprocess.check_output([
        'gcloud', 'run', 'services', command, 'dogsled-kart',
        '--project=' + os.environ['PROJECT'], '--region=' + os.environ['REGION'],
        '--quiet', '--format=json', *args], text=True)
    return json.loads(output) if output.strip() else {}


def status():
    return cloud('describe')['status']['traffic']


def serving(traffic):
    active = [t for t in traffic if t.get('percent', 0) > 0]
    if len(active) != 1 or active[0]['percent'] != 100:
        raise RuntimeError('Unexpected traffic split. Leaving it untouched.')
    return active[0]['revisionName']


def verify(origin):
    subprocess.run([sys.executable, 'tools/verify_web.py', origin], check=True, timeout=180)


def live_version():
    with urlopen(PUBLIC + '/build.json', timeout=12) as response:
        return json.load(response)['version']


def restore(previous, version, candidate):
    current = serving(status())
    if current == candidate:
        print('Restoring', previous, flush=True)
        cloud('update-traffic', '--to-revisions=' + previous + '=100')
    elif current != previous:
        raise RuntimeError('Traffic changed outside this deployment. Refusing to overwrite it.')
    for attempt in range(8):
        try:
            if serving(status()) == previous and live_version() == version:
                print('Verified previous release', previous, version, flush=True)
                return
        except (OSError, ValueError):
            pass
        time.sleep(4)
    raise RuntimeError('Could not confirm rollback. Check Cloud Run traffic immediately.')


def release():
    previous = serving(status())
    version = live_version()
    print('Previous release', previous, version, flush=True)
    cloud('update', '--image=' + os.environ['RELEASE'], '--no-traffic', '--tag=' + TAG)
    traffic = status()
    staged, = [t for t in traffic if t.get('tag') == TAG]
    candidate = staged['revisionName']
    if serving(traffic) != previous or candidate == previous:
        raise RuntimeError('Unexpected revision during staging')
    print('Testing', candidate, 'before promotion', flush=True)
    verify(staged['url'])
    if serving(status()) != previous:
        raise RuntimeError('Traffic changed during verification')
    try:
        cloud('update-traffic', '--to-revisions=' + candidate + '=100', '--remove-tags=' + TAG)
        verify(PUBLIC)
        if serving(status()) != candidate:
            raise RuntimeError('Candidate does not have all traffic')
    except Exception:
        print('Release failed. Checking and restoring traffic.', flush=True)
        restore(previous, version, candidate)
        raise
    print('Verified 100% of traffic on', candidate, flush=True)


if __name__ == '__main__':
    release()
