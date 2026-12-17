"""Regression boundary: an approved story must fit the existing audio consumer."""
from copy import deepcopy
import unittest
from studio.store import Problem
from tests.test_story import StoryPipelineHarness, screenplay_source


def mismatch(source, case):
    source = deepcopy(source)
    source['lines'] = source['lines'][:1]
    source['beats'][5]['spoken'] = ''
    if case == 'title':
        source['packages'][1]['title'] = 'Quiet ending: ' + 'x' * 160
    elif case == 'lines':
        source['lines'] += [dict(id=f'ENDING{i}', character='ROBOT', package_id='PACKAGE2',
                                 start_frame=360 + i * 3, end_frame=363 + i * 3, text='Oh.') for i in range(101)]
        source['beats'][5]['spoken'] = ' '.join(['Oh.'] * 101)
    elif case == 'bytes':
        source['packages'][1]['title'] += ' (silence)'
        source['actions'] = [dict(id=f'ACTION{i}', start_frame=360 + i, end_frame=380 + i,
                                  label='Action label: ' + 'x' * 3000) for i in range(18)]
    return source


class StoryAudioEnvelopeTests(StoryPipelineHarness):
    def reject_before_registration(self, case, detail):
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        before = self.store.project(self.project)
        plans = self.service.get_story(self.project)['plans']
        source = mismatch(screenplay_source(self.service.get_story(self.project), self.pins), case)
        source.update(artifact_id=first['artifact_id'], expected_version=first['version_id'])
        claim = self.claim('script')
        with self.assertRaisesRegex(Problem, 'PACKAGE2.*' + detail):
            self.service.save_story_screenplay(self.project, source, claim['task_id'], claim['token'])
        after = self.store.project(self.project)
        self.assertEqual(after['artifacts'], before['artifacts'])
        self.assertEqual(after['scenes'], before['scenes'])
        self.assertEqual(self.service.get_story(self.project)['plans'], plans)

    def test_174_character_title_rejected_before_registration(self):
        self.reject_before_registration('title', '160')

    def test_101_scene_local_lines_rejected_before_registration(self):
        self.reject_before_registration('lines', '100 lines')

    def test_55959_byte_silent_draft_rejected_before_registration(self):
        self.reject_before_registration('bytes', '50|byte')

    def test_casting_utf8_growth_is_bounded_before_audio_job(self):
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        scene = self.store.project(self.project)['scenes'][0]
        draft = self.service.get_story_audio_draft(self.project, scene['id'])['source']
        draft['characters']['ROBOT']['voice'] = '🎙' * 1025
        with self.store.db() as db, self.assertRaisesRegex(Problem, 'PACKAGE1.*4096'):
            self.service.guard_audio(db, self.project, scene['id'], draft)

    def test_approval_transaction_rechecks_legacy_bypassed_drafts(self):
        from unittest.mock import patch
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        before = self.store.project(self.project)['scenes']
        plans = self.service.get_story(self.project)['plans']
        previous = first
        for case in ('title', 'lines', 'bytes'):
            with self.subTest(case=case):
                source = mismatch(screenplay_source(self.service.get_story(self.project), self.pins), case)
                source.update(artifact_id=first['artifact_id'], expected_version=previous['version_id'])
                # Simulate a registered legacy draft that bypassed only the new
                # preflight. Real receipt/source/rendered text remain intact.
                with patch('studio.story_contracts.audio_draft', return_value={}):
                    previous = self.save_script(source)
                record = self.store.get_version(previous['version_id'])
                # A passing pre-transaction check must not replace revalidation
                # inside Store.review's immediate transaction.
                with patch.object(self.store, 'checks', return_value={'passed': True}), self.assertRaisesRegex(Problem, 'PACKAGE2'):
                    self.store.review(previous['version_id'], 'approved')
                self.assertEqual(self.store.project(self.project)['scenes'], before)
                self.assertEqual(self.service.get_story(self.project)['plans'], plans)
                self.assertEqual(self.store.get_version(previous['version_id'])['version']['reviews'], record['version']['reviews'])

    def test_retrieval_rejects_tampered_projection_and_leaves_active_plan(self):
        from unittest.mock import patch
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        before = self.store.project(self.project)['scenes']
        plans = self.service.get_story(self.project)['plans']
        original = self.service._source
        def substituted(*args, **kwargs):
            source, artifact, version = original(*args, **kwargs)
            if args[3] == 'screenplay':
                source = mismatch(source, 'title')
            return source, artifact, version
        with patch.object(self.service, '_source', side_effect=substituted), self.assertRaisesRegex(Problem, 'PACKAGE2.*160'):
            self.service.get_story_audio_draft(self.project, before[1]['id'])
        self.assertEqual(self.store.project(self.project)['scenes'], before)
        self.assertEqual(self.service.get_story(self.project)['plans'], plans)

    def test_exact_control_budget_and_plus_one_include_pacing_and_pcm_paths(self):
        from studio.store import encode
        from studio.audio import AudioService
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        scene = self.store.project(self.project)['scenes'][0]
        canonical = self.service.get_story_audio_draft(self.project, scene['id'])['source']
        source = deepcopy(canonical)
        source['characters']['ROBOT'].update(voice='🎙', rate=-10, rate_wpm=600)
        source['lines'][0]['audio_file'] = '/tmp/recording.wav'
        growth = len(encode(source).encode()) - len(encode(canonical).encode())
        source['characters']['ROBOT']['voice'] += 'x' * (4096 - growth)
        with self.store.db() as db:
            self.service.guard_audio(db, self.project, scene['id'], source)
        self.assertEqual(len(encode(source).encode()) - len(encode(canonical).encode()), 4096)
        source['characters']['ROBOT']['voice'] += 'x'
        with self.assertRaisesRegex(Problem, 'PACKAGE1.*4096'):
            AudioService(self.store).prepare_director(self.project, scene['id'], source)
        with self.store.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs WHERE project_id=?', (self.project,)).fetchone()[0], 0)

    def test_http_screenplay_errors_name_package_and_do_not_register(self):
        import importlib
        import os
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        self.ready_comic()
        first = self.save_script()
        self.approve_result(first, 'screenplay')
        before = self.store.project(self.project)
        plans = self.service.get_story(self.project)['plans']
        claim = self.claim('script')
        with patch.dict(os.environ, {'DIRECTOR_DATA': self.temp.name, 'DIRECTOR_NO_SEED': '1'}):
            module = importlib.import_module('studio.app')
        with patch.object(module, 'store', self.store), TestClient(module.app) as client:
            for case, detail in [('title', '160'), ('lines', '100 lines'), ('bytes', '50 KB')]:
                with self.subTest(case=case):
                    source = mismatch(screenplay_source(self.service.get_story(self.project), self.pins), case)
                    source.update(artifact_id=first['artifact_id'], expected_version=first['version_id'])
                    response = client.post(f'/api/projects/{self.project}/story/screenplay',
                        headers={'x-director-token': module.DIRECTOR_TOKEN},
                        json=dict(source=source, task_id=claim['task_id'], token=claim['token']))
                    self.assertEqual(response.status_code, 400, response.text)
                    self.assertIn('PACKAGE2', response.json()['detail'])
                    self.assertIn(detail, response.json()['detail'])
        after = self.store.project(self.project)
        self.assertEqual(after['artifacts'], before['artifacts'])
        self.assertEqual(after['scenes'], before['scenes'])
        self.assertEqual(self.service.get_story(self.project)['plans'], plans)

    def test_valid_title_and_line_boundaries_activate_and_prepare_exact_draft(self):
        import json
        from unittest.mock import patch
        from studio.audio import AudioService
        self.ready_comic()
        source = mismatch(screenplay_source(self.service.get_story(self.project), self.pins), 'lines')
        source['lines'].pop()
        source['beats'][5]['spoken'] = ' '.join(['Oh.'] * 100)
        source['packages'][1]['title'] = 'é' * 160
        saved = self.save_script(source)
        self.approve_result(saved, 'screenplay')
        scene = self.store.project(self.project)['scenes'][1]
        draft = self.service.get_story_audio_draft(self.project, scene['id'])['source']
        self.assertEqual(draft['title'], 'é' * 160)
        self.assertEqual(len(draft['lines']), 100)
        self.assertEqual(draft['revision'], saved['version_id'])
        self.assertEqual(draft['characters']['ROBOT']['voice'], '')
        draft['characters']['ROBOT']['voice'] = 'Explicit fixture voice'
        capabilities = {'available': True, 'platform': 'darwin', 'voices': [{'id': 'Explicit fixture voice'}]}
        # Only native platform discovery is replaced; preparation and all
        # source/scene/job gates are real. No synthesis is needed for handoff.
        with patch('studio.audio.get_speech_capabilities', return_value=capabilities):
            ticket = AudioService(self.store).prepare_director(self.project, scene['id'], draft)
        self.assertEqual(json.loads(ticket.source_json), draft)


class PureStoryAudioBoundaryTests(unittest.TestCase):
    def fixture(self):
        from tests.test_story import premise
        self.premise = premise('a' * 64)
        return screenplay_source({'context_sha256': 'a' * 64, 'scene_snapshot': []},
            {key: {'version_id': 'version_fixture', 'sha256': 'b' * 64} for key in ('premise', 'sample', 'comic_pages')})

    def validate(self, source):
        from studio.story_contracts import screenplay_source as validate
        return validate(source, self.premise, [f'PAGE{i:02}' for i in range(1, 11)], 24)

    def test_160_character_title_and_100_lines_keep_exact_content_blank_voices(self):
        from studio.story_contracts import audio_draft
        from studio.audio_contracts import validate_source
        source = mismatch(self.fixture(), 'lines')
        source['lines'].pop()
        source['beats'][5]['spoken'] = ' '.join(['Oh.'] * 100)
        source['packages'][1]['title'] = 'é' * 160
        before = deepcopy(source)
        self.validate(source)
        draft = audio_draft(source, self.premise['cast'], source['packages'][1])
        self.assertEqual(source, before)
        self.assertEqual(draft['title'], 'é' * 160)
        self.assertEqual([line['text'] for line in draft['lines']], ['Oh.'] * 100)
        self.assertEqual(draft['characters']['ROBOT']['voice'], '')
        self.assertEqual(draft['lines'][0]['start'], 0)
        self.assertEqual(draft['lines'][-1]['slot_end'], 10)
        with self.assertRaisesRegex(Problem, 'voice'):
            validate_source(draft)  # Consumer still needs explicit casting.
        draft['characters']['ROBOT']['voice'] = 'Explicit voice'
        validate_source(draft)
        source['packages'][1]['title'] += 'é'
        with self.assertRaisesRegex(Problem, 'PACKAGE2.*160'):
            self.validate(source)

    def test_exact_utf8_envelope_reserves_controls_and_max_revision_then_plus_one_fails(self):
        from studio.story_contracts import audio_draft
        from studio.audio_contracts import validate_source
        from studio.store import encode
        source = self.fixture()
        source['lines'] = source['lines'][:1]
        source['beats'][5]['spoken'] = ''
        source['actions'] = [dict(id=f'ACTION{i}', start_frame=360, end_frame=400, label='é') for i in range(18)]
        # Independent serialized length fills a legal canonical payload to the
        # specified 45,904-byte boundary, including a maximum-length revision.
        baseline = audio_draft(source, self.premise['cast'], source['packages'][1])
        remaining = 45904 - len(encode(baseline).encode('utf-8'))
        for action in source['actions']:
            count = min(3999, remaining)
            action['label'] += 'x' * count
            remaining -= count
        self.assertEqual(remaining, 0)
        original = deepcopy(source)
        self.validate(source)
        draft = audio_draft(source, self.premise['cast'], source['packages'][1])
        self.assertEqual(source, original)
        self.assertEqual(len(encode(draft).encode('utf-8')), 45904)
        self.assertEqual(draft['lines'], [])
        self.assertEqual(draft['characters']['ROBOT']['voice'], '')
        self.assertEqual([x['label'] for x in draft['actions']], [x['label'] for x in source['actions']])
        draft['characters']['ROBOT']['voice'] = 'x' * 4096
        self.assertEqual(len(validate_source(draft).encode('utf-8')), 50000)
        draft['characters']['ROBOT']['voice'] += 'x'
        with self.assertRaisesRegex(Problem, '50 KB'):
            validate_source(draft)
        # Same character count, one additional UTF-8 byte: must be rejected.
        source['actions'][0]['label'] = 'é' + source['actions'][0]['label'][1:-1] + 'é'
        with self.assertRaisesRegex(Problem, 'PACKAGE2.*45904'):
            self.validate(source)

    def test_multicharacter_cast_and_escaped_voice_text_share_one_budget(self):
        from studio.story_contracts import audio_draft
        from studio.audio_contracts import validate_source
        source = self.fixture()
        self.premise['cast'] += [dict(id='BIRD', name='Bird', color='#123456', design='Small bird')]
        source['cast_ids'].append('BIRD')
        source['lines'][1]['character'] = 'BIRD'
        self.validate(source)
        draft = audio_draft(source, self.premise['cast'], source['packages'][1])
        self.assertEqual(list(draft['characters']), ['ROBOT', 'BIRD'])
        self.assertEqual([c['voice'] for c in draft['characters'].values()], ['', ''])
        draft['characters']['BIRD']['voice'] = 'Voice "quoted" \\ path'
        validate_source(draft)  # Non-speaking ROBOT remains legitimately blank.
