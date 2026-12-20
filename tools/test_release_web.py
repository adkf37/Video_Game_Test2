import subprocess
import unittest
from unittest.mock import patch

import release_web as web


def traffic(revision):
    return [{'revisionName': revision, 'percent': 100}]


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(web.os.environ, RELEASE='image')
        env.start()
        self.addCleanup(env.stop)
        self.active = 'old'
        self.staged = False
        self.moves = []
        self.checks = []
        self.fail = None

    def cloud(self, command, *args):
        if command == 'describe':
            routes = traffic(self.active)
            if self.staged:
                routes.append(dict(tag=web.TAG, revisionName='new', url='https://preview'))
            return {'status': {'traffic': routes}}
        if command == 'update':
            self.assertIn('--no-traffic', args)
            self.assertIn('--tag=' + web.TAG, args)
            self.staged = True
            return
        self.assertEqual(command, 'update-traffic')
        self.active = args[0].split('=')[1]
        self.moves.append(self.active)
        if self.fail == 'timeout' and self.active == 'new':
            raise subprocess.TimeoutExpired('update', 30)

    def verify(self, url):
        self.checks.append((url, self.active))
        if self.fail == url:
            raise ValueError('bad assets')

    def deploy(self):
        with patch.object(web, 'cloud', self.cloud), patch.object(web, 'verify', self.verify), \
                patch.object(web, 'live_version', return_value='old-build') as version:
            try:
                web.release()
            finally:
                self.reads = version.call_count

    def test_success(self):
        self.deploy()
        self.assertEqual(self.moves, ['new'])
        self.assertEqual(self.checks, [('https://preview', 'old'), (web.PUBLIC, 'new')])

    def test_staging_failure(self):
        self.fail = 'https://preview'
        with self.assertRaises(ValueError):
            self.deploy()
        self.assertEqual(self.moves, [])

    def test_restore_on_failure(self):
        self.fail = web.PUBLIC
        with self.assertRaises(ValueError):
            self.deploy()
        self.assertEqual(self.moves, ['new', 'old'])
        self.assertEqual(self.reads, 2)

    def test_ambiguous_promotion_failure(self):
        self.fail = 'timeout'
        with self.assertRaises(subprocess.TimeoutExpired):
            self.deploy()
        self.assertEqual(self.moves, ['new', 'old'])

    def test_external_change(self):
        self.active = 'unrelated'
        with patch.object(web, 'cloud', self.cloud), self.assertRaises(RuntimeError):
            web.restore('old', 'old-build', 'new')
        self.assertEqual(self.moves, [])


if __name__ == '__main__':
    unittest.main()
