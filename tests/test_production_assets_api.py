"""Production-assets endpoints and tool registration share one contract."""
import importlib
import json
from pathlib import Path
import subprocess
import sys
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import agent_tools
from studio.store import ROOT, Store
from tests import test_production_assets


class ProductionAssetsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {'DIRECTOR_DATA': self.temp, 'DIRECTOR_NO_SEED': '1'}))
        self.module = importlib.import_module('studio.app')
        self.store = Store(self.temp)
        self.enterContext(patch.object(self.module, 'store', self.store))
        self.client = self.enterContext(TestClient(self.module.app))
        self.headers = {'x-director-token':self.module.DIRECTOR_TOKEN}
        project = self.store.create_project({'title': 'Manual fixture'})
        self.project = project['id']
        self.scene = self.store.save_scene(self.project, {'title': 'Manual scene', 'duration': 10})
        self.route = f'/api/projects/{self.project}/production-assets/{self.scene}'

    def test_read_matches_shared_agent_and_keeps_manual_projects_unmanaged(self):
        response = self.client.get(self.route)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), agent_tools.get_production_assets(self.project, self.scene))
        self.assertFalse(response.json()['managed'])
        request = Path(self.temp) / 'asset-read.json'
        request.write_text(json.dumps({'project_id': self.project, 'scene_id': self.scene}))
        result = subprocess.run([sys.executable, '-m', 'studio.cli', 'get_production_assets', '--json-file', str(request)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), response.json())

    def test_writes_are_protected_and_no_shared_approval_exists(self):
        for suffix in ('image-requests', 'image-attempts', 'image-results', 'visuals', 'final-audio'):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.client.post(f'{self.route}/{suffix}', json={}).status_code, 403)
        self.assertFalse(any('approv' in name for name in agent_tools.TOOLS))

    def test_strict_json_and_multipart_fail_before_import(self):
        for raw in ('[]', '{"source":{},"source":{}}', '{"source":NaN}', '{"source":1e999}'):
            response = self.client.post(self.route + '/image-requests', content=raw,
                                        headers={**self.headers, 'content-type': 'application/json'})
            self.assertEqual(response.status_code, 400, response.text)
        response = self.client.post(self.route + '/visuals', json={'file_paths':['/tmp/asset-sentinel']}, headers=self.headers)
        self.assertEqual(response.status_code, 400, response.text)
        too_many = [('files', ('fake.png', b'x')) for _ in range(33)]
        response = self.client.post(self.route + '/visuals', data={'manifest':'{}'}, files=too_many, headers=self.headers)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertFalse(self.store.project(self.project)['artifacts'])

    def test_managed_multipart_final_audio_accepts_zero_files_and_rejects_generic_board(self):
        fixture = test_production_assets.AssetFixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.enterContext(patch.object(self.module, 'store', fixture.store))
        fixture.ready_timing()
        claim = fixture.lease()
        base = f'/api/projects/{fixture.project}'
        unsafe = self.client.post(base + '/artifacts', data={'payload':json.dumps(
            {'title':'Technical spoof','kind':'storyboard','stage':'boards','scene_id':fixture.scene,'content':'Forgery'})},
                                  headers=self.headers)
        self.assertEqual(unsafe.status_code, 409, unsafe.text)
        route = f'{base}/production-assets/{fixture.scene}/final-audio'
        body = json.dumps({'source':fixture.silent_audio_source(),'task_id':claim['task_id'],'token':claim['token']})
        response = self.client.post(route, files=[('manifest', (None, body))], headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()
        self.assertEqual(saved['status'], 'in_review')
        self.assertNotIn(claim['token'], response.text)
        self.assertFalse(fixture.state_for_assets()['final_audio_ready'])
