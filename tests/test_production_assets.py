"""Production asset authority uses the real approved story and scratch renderer."""
import hashlib
from pathlib import Path
from copy import deepcopy
import zipfile
import json
import subprocess
from array import array
from unittest.mock import patch

from PIL import Image, ImageDraw
import unittest

from studio.audio import AudioService
from studio.store import Problem
from tests import test_story

try:
    from studio.production_assets import ProductionAssetsService
except ImportError:
    ProductionAssetsService = None


class AssetFixture(test_story.StoryPipelineHarness):
    def ready_timing(self, *, speaking=False):
        self.ready_comic()
        source = test_story.screenplay_source(self.service.get_story(self.project), self.pins)
        source['lines'] = source['lines'][:1]
        source['beats'][5]['spoken'] = ''
        self.approve_result(self.save_script(source), 'screenplay')
        self.scene = self.store.project(self.project)['scenes'][0 if speaking else 1]['id']
        return self.measure_scene(self.scene, speaking=speaking)

    def tone(self, name, samples):
        from studio.asset_contracts import wav
        path = Path(self.temp.name) / (name + '.wav')
        path.write_bytes(wav(array('h', [1000, -1000]) * (samples // 2)))
        return path

    def measure_scene(self, scene, *, speaking=False):
        audio = AudioService(self.store)
        draft = self.service.get_story_audio_draft(self.project, scene)['source']
        if speaking:
            draft['lines'][0]['audio_file'] = str(self.tone('technical-scratch', 48000))
            draft['characters']['ROBOT']['voice'] = 'Fixture supplied PCM'
            claim = self.store.claim(self.project, 'technical scratch recording', scene)
            self.scratch = audio.render_scratch_audio(self.project, scene, draft, claim['task_id'], claim['token'])
            self.store.finish_claim(claim['task_id'], claim['token'])
        else:
            self.scratch = audio.execute(audio.prepare_director(self.project, scene, draft))
        self.store.review(self.scratch['version_id'], 'approved')
        return self.scratch

    def assets(self):
        self.assertIsNotNone(ProductionAssetsService, 'The measured production assets service is missing')
        return ProductionAssetsService(self.store)


    rights = {'basis': 'Authored for technical QA', 'evidence': 'Fixture register 12',
              'allowed_use': 'Local technical review', 'credit': 'Technical author', 'consent': ''}

    origin = {'service': 'Local technical artwork', 'asset_id': 'QA12',
              'contributor': 'Technical author', 'evidence': 'Fixture register 12'}

    def lease(self):
        return self.store.claim(self.project, 'technical test', self.scene, stage='boards')

    def invoke(self, method, claim, *args):
        return getattr(self.assets(), method)(self.project, self.scene, *args, claim['task_id'], claim['token'])

    def state_for_assets(self):
        return self.assets().get_production_assets(self.project, self.scene)

    def envelope(self, role, payload, target=None):
        return dict(schema_version=1, role=role, expected_target=target,
                    context=self.state_for_assets()['context'], payload=payload)

    def technical_art(self, name, color):
        path = Path(self.temp.name) / (name + '.png')
        image = Image.new('RGB', (320, 300), '#DDBB88')
        ImageDraw.Draw(image).ellipse((30, 40, 180, 220), fill=color)
        image.save(path)
        return path

    def image_request(self, claim, generated=False, target=None):
        projection = self.state_for_assets()['projection']
        shot_ids = [shot['shot_id'] for shot in projection['shots']]
        outputs = [('CLEAN', 'clean_reference', shot_ids)] + [
            (f'ART{i + 1}', 'panel_art', [shot_id]) for i, shot_id in enumerate(shot_ids)]
        payload = dict(slot_id='SCENE_ART', tool='active-session:imagegen' if generated else 'supplied-file-import',
                       entries=[dict(output_id=id, asset_role=role, identity_ids=['GARDEN'], shot_ids=shots,
                                     prompt='Warm ochre technical garden with visible dry soil.',
                                     source_pins=[projection['comic_pages'][0]['pin']], format='PNG')
                                for id, role, shots in outputs], style_lock='Ochre garden', cast_locks=[],
                       rights=self.rights, allowance=dict(call_count=int(generated), cost_disclosure='Technical QA only',
                                                        external_reference_use='Private local reference review'))
        return self.invoke('save_asset_image_request', claim, self.envelope('image_request', payload, target))

    def clean_source(self, request, attempt=None, reuse_pin=None):
        projection = self.state_for_assets()['projection']
        payload = dict(identity_defs=[{'id': 'GARDEN', 'class': 'location', 'description': 'Ochre garden',
                                       'continuity_lock': 'Dry ochre soil', 'source_pins': [projection['comic_pages'][0]['pin']]}],
                       entries=[dict(output_id='CLEAN', file_ordinal=0, identity_ids=['GARDEN'],
                                     shot_ids=[shot['shot_id'] for shot in projection['shots']], allowed_flow_role='ingredient',
                                     provenance={**self.origin, 'service': 'active-session:imagegen'} if attempt else self.origin,
                                     rights=self.rights, reuse_pin=reuse_pin)],
                       request_bindings=[] if reuse_pin else [dict(output_id='CLEAN', request_version_id=request, attempt_id=attempt)])
        return self.envelope('clean_references', payload)

    def board_source(self, request, clean, attempt=None):
        proj = self.state_for_assets()['projection']
        pins = [dict(output_id=f'ART{i + 1}', request_version_id=request, attempt_id=attempt)
                for i in range(len(proj['shots']))]
        panels = [dict(shot_id=shot['shot_id'], global_frames=shot['global_frames'], local_frames=shot['local_frames'],
                       artwork=dict(output_id=f'ART{i+1}', file_ordinal=i, input_pin=None), comic_page_ids=shot['comic_page_ids'],
                       cast_ids=[], location_ids=['GARDEN'], prop_ids=[], action_ids=shot['action_ids'],
                       dialogue_ids=shot['dialogue_ids'], cue_ids=shot['cue_ids'], blocking='Hold the seed at frame center.',
                       eye_line='Camera faces the dry planting bed.', screen_direction='Left to right.',
                       composition='Wide view of the empty garden.')
                  for i, shot in enumerate(proj['shots'])]
        return self.envelope('storyboard', dict(exact_motion_prompt='Hold the seed at center; drift left to right, then settle.',
                                                opening_visual_promise='Show the fragile plant in the dry garden.',
                                                skill_source_pins=proj['skill_source_pins'], panels=panels,
                                                identity_usage={'character': [], 'location': ['GARDEN'], 'prop': [],
                                                                'absent': {'character': 'Narration is offscreen.',
                                                                           'location': '', 'prop': 'No separate prop.'}},
                                                ordered_flow_references={'ingredients': [clean], 'frames': []}, request_bindings=pins))

    def silent_audio_source(self, target=None):
        payload = dict(service_selections=[], voices=[],
                       music=dict(intent='omitted', rationale='Deliberately quiet technical QA scene.'),
                       sound=dict(intent='omitted', rationale='Deliberately quiet technical QA scene.'), clips=[], cues=[])
        return self.envelope('final_audio', payload, target)


    def supplied_scene(self, claim):
        request = self.image_request(claim)
        self.store.review(request['version_id'], 'approved')
        paths = [self.technical_art(name, color) for name, color in zip(('CLEAN', 'ART1', 'ART2'),
                                                                      ('#4422FF', '#221199', '#22AA66'))]
        clean = self.invoke('register_asset_visuals', claim, self.clean_source(request['version_id']), [str(paths[0])])
        self.store.review(clean['version_id'], 'approved')
        pin = dict(version_id=clean['version_id'], file_index=1, sha256=hashlib.sha256(paths[0].read_bytes()).hexdigest(),
                   role='ingredient')
        board_source = self.board_source(request['version_id'], pin)
        board = self.invoke('register_asset_visuals', claim, board_source, [str(path) for path in paths[1:]])
        self.store.review(board['version_id'], 'approved')
        return request, clean, board, pin

    def final_voice_source(self, target=None):
        audio = self.silent_audio_source(target)
        payload = audio['payload']
        payload.update(service_selections=[dict(id='SOURCE', name='Technical author recording', kind='source_recording')],
                       voices=[dict(cast_id='ROBOT', service_id='SOURCE', voice_model='QA recording A', intent='supplied')],
                       clips=[dict(clip_id='CLIPA', file_ordinal=0, role='voice', rights={**self.rights, 'consent':'Author consent for QA'},
                                   origin={**self.origin, 'service':'Technical author recording'}, line_id='LINE1', cue_id=None,
                                   service_id='SOURCE')],
                       cues=[dict(clip_id='CLIPA', start_frame=15, track_id='ROBOT')])
        return audio


class ProductionAssetTests(AssetFixture):
    def test_context_pins_measured_mix_and_crossing_shot_frames(self):
        self.ready_timing()
        state = self.assets().get_production_assets(self.project, self.scene)
        mix, _ = self.store.file_path(self.scratch['version_id'], 0)
        self.assertEqual(state['context']['scratch_mix_sha256'], hashlib.sha256(mix.read_bytes()).hexdigest())
        self.assertEqual(state['context']['scratch_audio_version_id'], self.scratch['version_id'])
        self.assertEqual([(row['shot_id'], row['global_frames'], row['local_frames']) for row in state['projection']['shots']],
                         [('SHOT1', [360, 401], [0, 41]), ('SHOT2', [401, 720], [41, 360])])
        self.assertFalse(state['boards_ready'])
        self.assertFalse(state['final_audio_ready'])

    def test_tampered_measured_mix_and_generic_board_do_not_establish_readiness(self):
        self.ready_timing()
        with self.assertRaises(Problem):
            self.store.add_version(self.project, dict(title='Forged board', kind='storyboard', stage='boards',
                                                       scene_id=self.scene, content='untrusted'))
        mix, _ = self.store.file_path(self.scratch['version_id'], 0)
        mix.write_bytes(b'changed')
        state = self.assets().get_production_assets(self.project, self.scene)
        self.assertIsNone(state['context'])
        self.assertTrue(state['blockers'])


    def test_generated_returns_need_every_verified_output_across_roles(self):
        self.ready_timing()
        claim = self.lease()
        request = self.image_request(claim, generated=True)
        self.store.review(request['version_id'], 'approved')
        attempt = self.invoke('begin_asset_image_attempt', claim, request['version_id'])
        paths = [self.technical_art(name, color) for name, color in zip(('CLEAN', 'ART1', 'ART2'),
                                                                      ('#4422FF', '#221199', '#22AA66'))]
        result = dict(status='returned', evidence='Exact technical output declarations.', correlation='FixtureCallA',
                      returned_files=[dict(output_id=path.stem, name=path.name,
                                           sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for path in paths])
        self.invoke('record_asset_image_attempt', claim, attempt['attempt_id'], result)
        self.assertEqual(self.state_for_assets()['attempts'][0]['status'], 'returned')
        self.assertEqual(self.state_for_assets()['attempts'][0]['verified_count'], 0)
        clean_source = self.clean_source(request['version_id'], attempt['attempt_id'])
        with self.assertRaises(Problem):
            self.invoke('register_asset_visuals', claim, clean_source, [str(paths[1])])
        clean = self.invoke('register_asset_visuals', claim, clean_source, [str(paths[0])])
        self.store.review(clean['version_id'], 'approved')
        clean_pin = dict(version_id=clean['version_id'], file_index=1, sha256=result['returned_files'][0]['sha256'],
                         role='ingredient')
        self.assertEqual(self.state_for_assets()['attempts'][0]['verified_count'], 1)
        board_source = self.board_source(request['version_id'], clean_pin, attempt['attempt_id'])
        board = self.invoke('register_asset_visuals', claim, board_source, [str(path) for path in paths[1:]])
        self.assertEqual(self.state_for_assets()['attempts'][0]['status'], 'succeeded')
        self.assertEqual(self.state_for_assets()['attempts'][0]['verified_count'], 3)
        self.assertEqual(self.invoke('record_asset_image_attempt', claim, attempt['attempt_id'], result)['status'], 'succeeded')
        self.assertEqual(self.invoke('register_asset_visuals', claim, board_source,
                                     [str(path) for path in paths[1:]])['version_id'], board['version_id'])
        self.store.review(board['version_id'], 'approved')
        state = self.state_for_assets()
        self.assertTrue(state['boards_ready'])
        self.assertFalse(state['final_audio_ready'])
        self.assertNotIn(claim['token'], json.dumps(state))
        manifest, _ = self.store.file_path(board['version_id'], 0)
        contents = json.loads(manifest.read_bytes())
        labeled, _ = self.store.file_path(board['version_id'], contents['payload']['panels'][0]['labeled_file_index'])
        with Image.open(labeled) as image:
            self.assertGreater(image.height, 300)
        archive = self.store.export_project(self.project)
        with zipfile.ZipFile(archive) as zipped:
            overview = zipped.read('production-assets.json')
            self.assertNotIn(self.temp.name.encode(), overview)
            self.assertNotIn(claim['token'].encode(), overview)
            self.assertIn(board['version_id'].encode(), overview)

    def test_unknown_call_blocks_new_approved_request_revision(self):
        self.ready_timing()
        claim = self.lease()
        request = self.image_request(claim, generated=True)
        self.store.review(request['version_id'], 'approved')
        attempt = self.invoke('begin_asset_image_attempt', claim, request['version_id'])
        self.invoke('record_asset_image_attempt', claim, attempt['attempt_id'],
                    dict(status='unknown', evidence='Interrupted before retrieval.', correlation=None, returned_files=[]))
        target = dict(artifact_id=request['artifact_id'], expected_version=request['version_id'])
        revision = self.image_request(claim, generated=True, target=target)
        self.store.review(revision['version_id'], 'approved')
        with self.assertRaises(Problem):
            self.invoke('begin_asset_image_attempt', claim, revision['version_id'])
        self.invoke('record_asset_image_attempt', claim, attempt['attempt_id'],
                    dict(status='failed', evidence='Tool confirmed the call failed.', correlation=None, returned_files=[]))
        self.assertEqual(self.invoke('begin_asset_image_attempt', claim, revision['version_id'])['status'], 'in_progress')

    def test_silent_final_audition_is_independent_and_tampering_invalidates(self):
        self.ready_timing()
        claim = self.lease()
        result = self.invoke('register_final_audio', claim, self.silent_audio_source(), [])
        self.store.review(result['version_id'], 'approved')
        state = self.state_for_assets()
        self.assertTrue(state['final_audio_ready'])
        self.assertFalse(state['boards_ready'])
        manifest = next(a['manifest'] for a in state['artifacts'] if a['version_id'] == result['version_id'])
        audition = manifest['payload']['audition']
        self.assertEqual(audition['measurement']['samples'], 576000)
        self.assertTrue(audition['measurement']['silent'])
        music = next(track for track in audition['stems'] if track['role'] == 'music')
        path, _ = self.store.file_path(result['version_id'], music['file_index'])
        path.write_bytes(b'changed')
        self.assertFalse(self.state_for_assets()['final_audio_ready'])

    def test_strict_source_rejects_boolean_indices_and_private_text_before_capture(self):
        self.ready_timing()
        claim = self.lease()
        request = self.image_request(claim)
        self.store.review(request['version_id'], 'approved')
        source = self.clean_source(request['version_id'])
        path = self.technical_art('CLEAN', '#4422FF')
        before = self.state_for_assets()['artifacts']
        for bad in (True, -1, 32):
            variant = deepcopy(source)
            variant['payload']['entries'][0]['file_ordinal'] = bad
            with self.assertRaises(Problem):
                self.invoke('register_asset_visuals', claim, variant, [str(path)])
        source['payload']['entries'][0]['provenance']['evidence'] = '/private/tmp/asset-sentinel'
        with self.assertRaises(Problem):
            self.invoke('register_asset_visuals', claim, source, [str(path)])
        self.assertEqual(self.state_for_assets()['artifacts'], before)


    def test_spoken_final_audio_uses_real_audition_not_first_short_clip(self):
        self.ready_timing(speaking=True)
        claim = self.lease()
        source = self.final_voice_source()
        path = self.tone('technical-final', 45600)
        result = self.invoke('register_final_audio', claim, source, [str(path)])
        self.assertEqual(result['status'], 'in_review')
        checks = self.store.checks(result['version_id'])
        self.assertTrue(checks['passed'], checks)
        self.store.review(result['version_id'], 'approved')
        selected = next(row['manifest']['payload'] for row in self.state_for_assets()['artifacts'] if row['role'] == 'final_audio')
        self.assertEqual(selected['audition']['file_index'], 1)
        self.assertEqual(selected['clips'][0]['file_index'], 2)
        self.assertEqual(selected['cues'][0]['end_sample'], 69600)
        self.assertEqual(selected['cues'][0]['end_frame'], 44)

    def test_final_audio_overrun_is_retained_and_rights_or_truncation_are_rejected(self):
        self.ready_timing(speaking=True)
        claim = self.lease()
        path = self.tone('overrun', 48000 * 7)
        source = self.final_voice_source()
        no_rights = deepcopy(source)
        no_rights['payload']['clips'][0]['rights']['consent'] = ''
        with self.assertRaises(Problem):
            self.invoke('register_final_audio', claim, no_rights, [str(path)])
        truncated = Path(self.temp.name) / 'truncated.wav'
        truncated.write_bytes(path.read_bytes()[:-1])
        with self.assertRaises(Problem):
            self.invoke('register_final_audio', claim, source, [str(truncated)])
        self.assertFalse(self.state_for_assets()['artifacts'])
        result = self.invoke('register_final_audio', claim, source, [str(path)])
        self.assertEqual(result['status'], 'draft')
        self.assertTrue(result['timing_issues'])
        with self.assertRaises(Problem):
            self.store.review(result['version_id'], 'approved')
        original, _ = self.store.file_path(result['version_id'], 2)
        self.assertEqual(original.read_bytes(), path.read_bytes())
        self.assertFalse(self.state_for_assets()['final_audio_ready'])

    def test_final_approval_rechecks_registered_pcm_inside_immediate_transaction(self):
        self.ready_timing()
        selected = self.invoke('register_final_audio', self.lease(), self.silent_audio_source(), [])
        before = self.store.get_version(selected['version_id'])['version']['reviews']
        music, _ = self.store.file_path(selected['version_id'], 2)
        def changed_after_check(version_id):
            music.write_bytes(b'changed mid-review')
            return {'passed': True}
        with patch.object(self.store, 'checks', side_effect=changed_after_check), self.assertRaises(Problem):
            self.store.review(selected['version_id'], 'approved')
        self.assertEqual(self.store.get_version(selected['version_id'])['version']['reviews'], before)

    def test_managed_flow_accepts_exact_clean_order_and_rejects_review_pixels(self):
        from studio.film import FilmService
        from tests.test_film import future
        self.ready_timing()
        lease = self.lease()
        _, _, board, pin = self.supplied_scene(lease)
        self.store.finish_claim(lease['task_id'], lease['token'])
        target = Path(self.temp.name) / 'test-previs.mp4'
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i',
                        'color=s=32x32:r=30:d=12', '-c:v', 'libx264', str(target)], check=True)
        inputs = self.store.next_action(self.project, self.scene)['inputs']
        preview = self.store.add_version(self.project, dict(title='Technical test previs', kind='previs', stage='blender',
                                          scene_id=self.scene, content='Technical fixture only.', inputs=inputs,
                                          prompt='Approved previs camera move.', metadata={'duration':12}),
                                         [('preview.mp4', target), ('fixture.blend', b'Technical fixture')])
        self.store.review(preview['version_id'], 'approved')
        lease = self.lease()
        audio = self.invoke('register_final_audio', lease, self.silent_audio_source(), [])
        self.store.review(audio['version_id'], 'approved')
        self.assertFalse(self.store.get_version(preview['version_id'])['version']['stale'])
        self.store.finish_claim(lease['task_id'], lease['token'])
        film = FilmService(self.store)
        lease = self.store.claim(self.project, 'Flow capability contract fixture', self.scene)
        settings = {'account_ref': 'technical fixture', 'model': 'Observed fixture model', 'input_mode': 'ingredients', 'duration': 12,
                    'aspect_ratio': '9:16', 'outputs': 1}
        c = film.record_capability(self.project, {**settings, 'credit_cost': 1, 'upload_supported': True, 'download_supported': True,
                                   'evidence': 'Offline technical fixture.', 'expires_at': future()}, lease['task_id'], lease['token'])
        ref = {k: pin[k] for k in ('version_id', 'file_index', 'role')}
        payload = dict(capability_id=c['id'], settings=settings, prompt='Approved previs camera move.', references=[ref])
        package = film.prepare_package(self.project, self.scene, payload, lease['task_id'], lease['token'])
        self.assertIn(audio['version_id'], {row['version_id'] for row in package['data']['sources']})
        self.assertEqual(package['data']['references'][0]['sha256'], pin['sha256'])
        for bad in ([{**ref, 'version_id':board['version_id'], 'file_index':2}], [{**ref,'role':'first_frame'}]):
            with self.assertRaises(Problem):
                film.prepare_package(self.project, self.scene, {**payload, 'references': bad}, lease['task_id'], lease['token'])
        self.store.finish_claim(lease['task_id'], lease['token'], True)
        lease = self.lease()
        new_audio = self.silent_audio_source(dict(artifact_id=audio['artifact_id'], expected_version=audio['version_id']))
        new_audio['payload']['music']['rationale'] = 'The director selected a new deliberate omission for this QA scene.'
        replacement = self.invoke('register_final_audio', lease, new_audio, [])
        self.store.review(replacement['version_id'], 'approved')
        self.assertTrue(self.state_for_assets()['boards_ready'])
        self.assertFalse(film.get_state(self.project)['packages'][0]['current'])


    def test_cross_scene_clean_reuse_requires_exact_local_review(self):
        self.ready_timing()
        first_lease = self.lease()
        request = self.image_request(first_lease)
        self.store.review(request['version_id'], 'approved')
        clean_file = self.technical_art('source-clean', '#2255AA')
        origin = self.invoke('register_asset_visuals', first_lease, self.clean_source(request['version_id']), [str(clean_file)])
        self.store.review(origin['version_id'], 'approved')
        self.store.finish_claim(first_lease['task_id'], first_lease['token'])
        source_pin = dict(version_id=origin['version_id'], file_index=1, sha256=hashlib.sha256(clean_file.read_bytes()).hexdigest())
        self.scene = self.store.project(self.project)['scenes'][0]['id']
        self.measure_scene(self.scene, speaking=True)
        lease = self.lease()
        request = self.image_request(lease)
        self.store.review(request['version_id'], 'approved')
        board_art = self.technical_art('second-scene', '#CCAA33')
        with self.assertRaises(Problem):
            self.invoke('register_asset_visuals', lease, self.board_source(request['version_id'], {**source_pin, 'role':'ingredient'}),
                        [str(board_art)])
        draft = self.clean_source(request['version_id'], reuse_pin=source_pin)
        local = self.invoke('register_asset_visuals', lease, draft, [str(clean_file)])
        local_pin = {**source_pin, 'version_id':local['version_id'], 'role':'ingredient'}
        source = self.board_source(request['version_id'], local_pin)
        with self.assertRaises(Problem):
            self.invoke('register_asset_visuals', lease, source, [str(board_art)])
        self.store.review(local['version_id'], 'approved')
        board = self.invoke('register_asset_visuals', lease, source, [str(board_art)])
        self.store.review(board['version_id'], 'approved')
        self.assertTrue(self.state_for_assets()['boards_ready'])
        self.assertEqual(self.store.get_version(local['version_id'])['version']['files'][1]['sha256'], source_pin['sha256'])

    def test_reencoded_marked_review_cannot_become_clean_reference(self):
        self.ready_timing()
        lease = self.lease()
        request, clean, board, pin = self.supplied_scene(lease)
        labeled, _ = self.store.file_path(board['version_id'], 2)
        copy = Path(self.temp.name) / 'renamed-review.png'
        with Image.open(labeled) as image:
            image.save(copy, compress_level=0)
        self.assertNotEqual(copy.read_bytes(), labeled.read_bytes())
        original = self.clean_source(request['version_id'])
        with self.assertRaisesRegex(Problem, 'review artwork cannot be relabeled'):
            self.invoke('register_asset_visuals', lease, original, [str(copy)])

    def test_stale_lease_cannot_publish_or_spend(self):
        self.ready_timing()
        lease = self.lease()
        request = self.image_request(lease, generated=True)
        self.store.review(request['version_id'], 'approved')
        self.store.finish_claim(lease['task_id'], lease['token'])
        with self.assertRaises(Problem):
            self.invoke('begin_asset_image_attempt', lease, request['version_id'])
        self.assertFalse(self.state_for_assets()['attempts'])


if __name__ == '__main__':
    unittest.main()
