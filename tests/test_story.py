"""Managed story contracts use real local helpers and labeled technical images."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image, ImageDraw
from studio.store import Store, Problem
from studio import production
try:
    from studio.story import StoryService
except ImportError:
    StoryService = None

CONTEXT = {'mode':'new_fiction_narrator','language':'English','direction':'Warm original fiction, short concrete sentences.','provenance':'User selected a new English fiction narrator on 2026-11-08.'}

def premise(context_hash):
    return dict(schema_version=1,context_sha256=context_hash,audience='Curious adults',logline='A robot saves a seed.',cast=[dict(id='ROBOT',name='Pip',color='#4477AA',design='Copper robot with one blue eye')],conflict='The last seed needs water.',beginning='Pip finds a seed.',change='Pip gives up its own water.',ending='A leaf opens.',emotional_intent='Tender hope',target_seconds=24,hooks=[dict(id=f'H{i}',formula_id='the-question',text=f'Why would Pip risk {i+1} drops to save your last seed?') for i in range(5)],selected_hook_id='H0',titles=[dict(id=f'T{i}',text=f'Pip Saved {i+1} Drops for One Seed') for i in range(10)],selected_title_id='T0',thumbnail=dict(expression='Concern turning to hope',framing='Close on eye and seed',text='ONE LEAF',background='Dry ochre garden'),research_pin=None)

class StoryHarness(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(StoryService,'Managed story service is missing')
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.store=Store(self.temp.name); self.service=StoryService(self.store)
        self.project=production.create_project(self.store,dict(topic='Robot garden',audience='Curious adults',style='Illustrated',format='short',target_seconds=24))['id']
        self.state=self.service.start_story(self.project,CONTEXT,1)
    def claim(self,stage=None):
        return self.store.claim(self.project,'story test',stage=stage)
    def save_premise(self):
        c=self.claim(); r=self.service.save_story_premise(self.project,premise(self.state['context_sha256']),c['task_id'],c['token']); self.store.finish_claim(c['task_id'],c['token']); return r

class StoryTests(StoryHarness):
    def test_enrollment_immutable_and_generic_bypass_fails_closed(self):
        self.assertTrue(self.state['managed']); self.assertEqual(self.service.start_story(self.project,CONTEXT,1)['context_sha256'],self.state['context_sha256'])
        with self.assertRaises(Problem): self.service.start_story(self.project,{**CONTEXT,'direction':'changed'},1)
        for kind,stage in [('premise','premise'),('comic','comic'),('script','script')]:
            with self.assertRaisesRegex(Problem,'managed|Managed'):
                self.store.add_version(self.project,dict(title='Spoof',kind=kind,stage=stage,content='unrelated',metadata={'story':{'role':'premise'}}))
        with self.assertRaises(Problem): self.store.save_scene(self.project,dict(title='detached',duration=12))
    def test_actual_five_hooks_ten_titles_receipts_and_no_autoapproval(self):
        r=self.save_premise(); state=self.service.get_story(self.project)
        self.assertTrue(r['review_required']); self.assertFalse(self.store.project(self.project)['stage_status'][0]['complete'])
        source=state['artifacts'][0]['source']; self.assertEqual(len(source['evidence']['hooks']['result']),5); self.assertEqual(len(source['evidence']['titles']['result']),10)
        self.assertEqual(len(source['panels']['hooks']),2); self.assertEqual(len(source['panels']['titles']),3)
        self.assertTrue(self.store.checks(r['version_id'])['passed']); self.store.review(r['version_id'],'approved')
        self.assertEqual(self.store.next_action(self.project)['stage'],'comic')
        receipt=source['evidence']['hooks']; path,_=self.store.file_path(receipt['version_id'],receipt['file_index']); path.write_text('{}')
        self.assertFalse(self.store.checks(r['version_id'])['passed'])
    def test_wrong_claim_and_invalid_candidate_counts(self):
        c=self.claim()
        for s in [dict(premise(self.state['context_sha256']),hooks=[]),dict(premise(self.state['context_sha256']),target_seconds=True)]:
            with self.assertRaises(Problem): self.service.save_story_premise(self.project,s,c['task_id'],c['token'])
        with self.assertRaises(Problem): self.service.save_story_premise(self.project,premise(self.state['context_sha256']),c['task_id'],'wrong')
        self.assertEqual(self.store.project(self.project)['artifacts'],[])

if __name__=='__main__': unittest.main()

# These fixtures are labeled technical test material, never approved pilot media.
def request_source(state,premise_pin,role='sample',sample_pin=None,tool='supplied-file-import'):
    source=dict(schema_version=1,context_sha256=state['context_sha256'],role=role,premise=premise_pin,entries=[dict(page_id=f'PAGE{i:02}',ordinal=i,beat=f'Robot tends seed, beat {i}',prompt=f'Illustrated copper robot in garden, meaningful story beat {i}',reference_pins=[],expected_format='PNG') for i in range(1,2 if role=='sample' else 11)],style='Warm illustrated ochre garden; permanent robot design.',cast_locks={'ROBOT':'Copper robot with one blue eye'},tool=tool,attempt_ceiling=1,allowance=dict(disclosure='Isolated technical import, no paid generation.',max_cost=0,unit='credits'),origin=dict(generator='Pillow technical fixture',prompt_evidence='Test-only labeled shape pages, not production art.',original_evidence='Created inside isolated temporary test directory.') if tool=='supplied-file-import' else None)
    if role=='comic_pages': source['sample']=sample_pin
    return source

def screenplay_source(state,pins):
    return dict(schema_version=1,context_sha256=state['context_sha256'],premise=pins['premise'],sample=pins['sample'],comic=pins['comic_pages'],cast_ids=['ROBOT'],beats=[dict(id=f'BEAT{i}',page_ids=[f'PAGE{i:02}'],on_screen=f'Robot cares for seed; page {i}',spoken=('Why would Pip risk 1 drops to save your last seed?' if i==1 else 'The garden gave one leaf back.' if i==6 else ''),purpose='Build tenderness') for i in range(1,11)],narrative_scenes=[dict(id='NARRATIVE1',entry_state='Dry garden',exit_state='First leaf',purpose='Choose care',emotion='Hope',continuity='Copper robot keeps blue eye')],shots=[dict(id='SHOT1',start_frame=0,end_frame=401,page_ids=['PAGE01','PAGE02','PAGE03','PAGE04','PAGE05'],narrative_scene_id='NARRATIVE1',camera='Slow wide push'),dict(id='SHOT2',start_frame=401,end_frame=720,page_ids=['PAGE06','PAGE07','PAGE08','PAGE09','PAGE10'],narrative_scene_id='NARRATIVE1',camera='Close on seed')],packages=[dict(id=f'PACKAGE{i}',start_frame=(i-1)*360,end_frame=i*360,title=f'Robot garden {i}',purpose='Give water',emotion='Hope',start_state='Seed dry' if i==1 else 'Water falls',end_state='Water falls' if i==1 else 'First leaf',locked='Copper body and blue eye',flexible='Camera angle',voice_notes='Warm short sentences') for i in (1,2)],lines=[dict(id='LINE1',character='ROBOT',package_id='PACKAGE1',start_frame=15,end_frame=180,text='Why would Pip risk 1 drops to save your last seed?'),dict(id='LINE2',character='ROBOT',package_id='PACKAGE2',start_frame=390,end_frame=660,text='The garden gave one leaf back.')],actions=[dict(id='ACTION1',start_frame=330,end_frame=410,label='Drop falls across package boundary')],selected_hook_id='H0',hook_explanation='A concrete question about risk and care.',payoff='The leaf repays the sacrifice.',closing_ask='Would you save the seed?',adaptation_notes='All ten pages contribute; two continuous natural shots cross production divisions.',planned_seconds=24,fps=30,expected_scenes=state['scene_snapshot'],generation_direction='Preserve blue eye, copper body, leaf timing and gentle camera motion.')

class StoryPipelineHarness(StoryHarness):
    def setUp(self):
        super().setUp(); self.pins={}
    def approve_result(self,r,role):
        self.store.review(r['version_id'],'approved'); self.pins[role]={'version_id':r['version_id'],'sha256':self.store.get_version(r['version_id'])['version']['hash']}; return r
    def image_files(self,count):
        paths=[]
        for i in range(count):
            path=Path(self.temp.name)/f'fixture-{i}.png'; im=Image.new('RGB',(320,320),(180+i*3,130,75)); d=ImageDraw.Draw(im); d.rectangle((20+i,30,220,200+i*4),fill=(35+i*3,90,120)); d.text((25,250),f'TECHNICAL FIXTURE {i}',fill='white'); im.save(path); paths.append(str(path))
        return paths
    def ready_premise(self): return self.approve_result(self.save_premise(),'premise')
    def images(self,role):
        self.state=self.service.get_story(self.project); c=self.claim('comic'); req=request_source(self.state,self.pins['premise'],role,self.pins.get('sample')); r=self.service.save_story_image_request(self.project,req,c['task_id'],c['token']); self.store.review(r['version_id'],'approved')
        count=1 if role=='sample' else 10
        source=dict(schema_version=1,context_sha256=self.state['context_sha256'],role=role,premise=self.pins['premise'],request_version_id=r['version_id'],attempt_id=None,pages=[dict(page_id=e['page_id'],file_index=i+2,beat=e['beat'],continuity='Copper body, one blue eye, garden state progresses') for i,e in enumerate(req['entries'])],provenance=dict(mode='supplied-file-import',origin=req['origin']))
        if role=='comic_pages': source['sample']=self.pins['sample']
        saved=self.service.register_story_images(self.project,source,self.image_files(count),c['task_id'],c['token']); self.store.finish_claim(c['task_id'],c['token']); return self.approve_result(saved,role)
    def ready_comic(self):
        self.ready_premise(); self.images('sample'); self.assertFalse(self.store.project(self.project)['stage_status'][1]['complete']); self.images('comic_pages'); self.state=self.service.get_story(self.project)
    def save_script(self,source=None):
        c=self.claim('script'); r=self.service.save_story_screenplay(self.project,source or screenplay_source(self.service.get_story(self.project),self.pins),c['task_id'],c['token']); self.store.finish_claim(c['task_id'],c['token']); return r

class StoryPipelineTests(StoryPipelineHarness):
    def test_actual_ten_page_decode_approval_activates_nonblank_scene_local_audio(self):
        self.ready_comic(); r=self.save_script(); self.assertEqual(self.store.project(self.project)['scenes'],[])
        self.store.review(r['version_id'],'changes_requested','Revise the ending'); self.assertEqual(self.store.project(self.project)['scenes'],[])
        self.store.review(r['version_id'],'approved'); state=self.service.get_story(self.project); scenes=self.store.project(self.project)['scenes']; self.assertEqual(len(scenes),2)
        self.assertEqual(len(state['active_plan']['data']['after']),2)
        draft=self.service.get_story_audio_draft(self.project,scenes[1]['id']); self.assertEqual(draft['source']['lines'][0]['text'],'The garden gave one leaf back.'); self.assertEqual(draft['source']['lines'][0]['start'],1); self.assertEqual(draft['source']['characters']['ROBOT']['voice'],'')
        self.assertEqual([s['id'] for s in draft['source']['shots']],['SHOT1','SHOT2']); self.assertAlmostEqual(draft['source']['shots'][0]['end'],41/30)
        self.store.review(r['version_id'],'approved'); self.assertEqual([s['revision'] for s in self.store.project(self.project)['scenes']],[1,1]); self.assertEqual(len(self.service.get_story(self.project)['plans']),1)
    def test_image_decode_rejects_corruption_flat_transparent_and_duplicate_pixels(self):
        from studio.story_contracts import image_info
        for raw in [b'not a png',b'\x89PNG\r\n\x1a\n']:
            with self.assertRaises(Problem): image_info(raw)
        for mode,color in [('RGB','red'),('RGBA',(20,40,60,0))]:
            path=Path(self.temp.name)/'flat.png'; Image.new(mode,(320,320),color).save(path)
            with self.assertRaises(Problem): image_info(path.read_bytes())
        paths=self.image_files(1); raw=Path(paths[0]).read_bytes(); im=Image.open(paths[0]); path=Path(self.temp.name)/'same.webp'; im.save(path,lossless=True)
        self.assertEqual(image_info(raw)['pixel_sha256'],image_info(path.read_bytes())['pixel_sha256'])
    def test_plan_invalid_contracts_and_stale_snapshot_fail_without_scenes(self):
        self.ready_comic(); c=self.claim('script'); good=screenplay_source(self.state,self.pins)
        mutations=[lambda s:s['shots'][1].update(start_frame=402),lambda s:s['shots'][0].update(end_frame=True),lambda s:s['packages'][0].update(end_frame=361),lambda s:s['lines'][0].update(end_frame=400),lambda s:s['lines'][0].update(character='UNKNOWN'),lambda s:s['beats'].pop(),lambda s:s.update(expected_scenes=[{}]),lambda s:s.update(fps=30.0)]
        for mutate in mutations:
            s=deepcopy(good); mutate(s)
            with self.assertRaises(Problem): self.service.save_story_screenplay(self.project,s,c['task_id'],c['token'])
        self.assertEqual(self.store.project(self.project)['scenes'],[])
    def test_compatible_revision_keeps_ids_history_and_stales_downstream(self):
        self.ready_comic(); first=self.save_script(); self.approve_result(first,'screenplay'); scenes=self.store.project(self.project)['scenes']; oldids=[s['id'] for s in scenes]
        # A retained approved downstream note is enough to demonstrate ordinary source staleness.
        downstream=self.store.add_version(self.project,dict(title='Retained downstream',kind='notes',stage='audio',scene_id=oldids[0],content='Downstream evidence',inputs=list(p['version_id'] for p in self.pins.values())))
        self.store.review(downstream['version_id'],'approved')
        source=screenplay_source(self.service.get_story(self.project),self.pins); source.update(artifact_id=first['artifact_id'],expected_version=first['version_id']); source['lines'][1]['text']='Pip saw the leaf open.'; source['beats'][5]['spoken']='Pip saw the leaf open.'
        second=self.save_script(source); self.assertEqual(self.service.get_story(self.project)['active_plan']['version_id'],first['version_id']); self.store.review(second['version_id'],'approved')
        self.assertEqual([s['id'] for s in self.store.project(self.project)['scenes']],oldids); self.assertEqual([s['revision'] for s in self.store.project(self.project)['scenes']],[2,2]); self.assertTrue(self.store.get_version(downstream['version_id'])['version']['stale']); self.assertEqual(len(self.service.get_story(self.project)['plans']),2)
    def test_premise_revision_runs_actual_helpers_under_revision_stage_lease(self):
        first=self.ready_premise(); c=self.claim('premise'); source=premise(self.state['context_sha256']); source.update(artifact_id=first['artifact_id'],expected_version=first['version_id']); source['hooks'][0]['text']='Why would your robot save a seed before its own battery?'; r=self.service.save_story_premise(self.project,source,c['task_id'],c['token']); self.assertEqual(len(r['story']['artifacts'][-1]['source']['evidence']['hooks']['result']),5); self.store.review(r['version_id'],'approved')
    def test_generation_attempt_requires_authorization_records_unknown_and_blocks_new_request_retry(self):
        self.ready_premise(); c=self.claim('comic'); req=request_source(self.state,self.pins['premise'],tool='active-session:imagegen'); r=self.service.save_story_image_request(self.project,req,c['task_id'],c['token'])
        with self.assertRaises(Problem): self.service.begin_story_image_attempt(self.project,r['version_id'],c['task_id'],c['token'])
        self.store.review(r['version_id'],'approved'); attempt=self.service.begin_story_image_attempt(self.project,r['version_id'],c['task_id'],c['token'])
        result=dict(status='unknown',evidence='Provider response uncertain, no invented receipt.',correlation=None,returned_files=[]); self.service.record_story_image_attempt(self.project,attempt['attempt_id'],result,c['task_id'],c['token'])
        req.update(artifact_id=r['artifact_id'],expected_version=r['version_id']); req['entries'][0]['prompt']+=' Camera change.'; r2=self.service.save_story_image_request(self.project,req,c['task_id'],c['token']); self.store.review(r2['version_id'],'approved')
        with self.assertRaisesRegex(Problem,'unresolved'): self.service.begin_story_image_attempt(self.project,r2['version_id'],c['task_id'],c['token'])
        self.service.record_story_image_attempt(self.project,attempt['attempt_id'],dict(result,status='failed',evidence='Reconciled: no returned image or charged execution.'),c['task_id'],c['token']); self.service.begin_story_image_attempt(self.project,r2['version_id'],c['task_id'],c['token'])
    def test_audio_guard_rejects_script_direction_or_timing_substitution(self):
        self.ready_comic(); r=self.save_script(); self.approve_result(r,'screenplay'); scene=self.store.project(self.project)['scenes'][0]; draft=self.service.get_story_audio_draft(self.project,scene['id'])['source']
        for mutate in [lambda s:s['lines'][0].update(text='unrelated'),lambda s:s.update(generation_prompt=''),lambda s:s['lines'][0].update(start=0),lambda s:s['characters']['ROBOT'].update(color='#000000')]:
            source=deepcopy(draft); mutate(source)
            with self.store.db() as db,self.assertRaises(Problem): self.service.guard_audio(db,self.project,scene['id'],source)
        cast=deepcopy(draft); cast['characters']['ROBOT'].update(voice='explicit installed voice',rate=0,rate_wpm=150)
        with self.store.db() as db: self.service.guard_audio(db,self.project,scene['id'],cast)

class StoryContractTests(unittest.TestCase):
    def test_beat_and_canonical_spoken_text_must_match_and_hook_is_consumed(self):
        from studio.story_contracts import screenplay_source as validate
        p=premise('a'*64); s=screenplay_source({'context_sha256':'a'*64,'scene_snapshot':[]},{k:{'version_id':'version_fixture','sha256':'b'*64} for k in ('premise','sample','comic_pages')})
        s['beats'][0]['spoken']='unrelated readable narration'
        with self.assertRaisesRegex(Problem,'spoken|dialogue|hook'): validate(s,p,[f'PAGE{i:02}' for i in range(1,11)],24)
    def test_silent_package_is_valid_with_actual_shots_and_action(self):
        from studio.story_contracts import screenplay_source as validate
        p=premise('a'*64); s=screenplay_source({'context_sha256':'a'*64,'scene_snapshot':[]},{k:{'version_id':'version_fixture','sha256':'b'*64} for k in ('premise','sample','comic_pages')}); s['lines']=s['lines'][:1]
        for b in s['beats']: b['spoken']=''
        s['beats'][0]['spoken']=s['lines'][0]['text']
        self.assertIsInstance(validate(s,p,[f'PAGE{i:02}' for i in range(1,11)],24),dict)

class StoryBoundaryTests(StoryPipelineHarness):
    def test_changed_helper_input_invalidates_upstream_readiness(self):
        r=self.ready_premise(); state=self.service.get_story(self.project); src=next(a['source'] for a in state['artifacts'] if a['role']=='premise'); receipt=src['evidence']['hooks']; path,_=self.store.file_path(receipt['version_id'],0); payload=json.loads(path.read_text()); original=Path(payload['youtube_execution']['input_files'][0]['path']); original.write_text('unrelated hooks\n')
        self.assertFalse(self.store.project(self.project)['stage_status'][0]['complete'],'Changed helper evidence must invalidate managed upstream readiness')
    def test_mid_activation_database_failure_rolls_back_review_and_all_scenes(self):
        import sqlite3
        self.ready_comic(); r=self.save_script()
        with self.store.db(True) as db: db.execute("CREATE TRIGGER fail_second_scene BEFORE INSERT ON scenes WHEN NEW.ordinal=2 BEGIN SELECT RAISE(ABORT,'test mid-batch fault'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.store.review(r['version_id'],'approved')
        self.assertEqual(self.store.project(self.project)['scenes'],[]); self.assertEqual(self.service.get_story(self.project)['plans'],[]); self.assertFalse(any(x['decision']=='approved' for x in self.store.get_version(r['version_id'])['version']['reviews']))
    def test_topology_and_running_job_conflicts_preserve_previous_plan(self):
        self.ready_comic(); first=self.save_script(); self.approve_result(first,'screenplay'); before=self.store.project(self.project)['scenes']
        source=screenplay_source(self.service.get_story(self.project),self.pins); source.update(artifact_id=first['artifact_id'],expected_version=first['version_id']); source['packages'][1]['id']='OTHER'; source['lines'][1]['package_id']='OTHER'; bad=self.save_script(source)
        with self.assertRaisesRegex(Problem,'topology'): self.store.review(bad['version_id'],'approved')
        self.assertEqual(self.store.project(self.project)['scenes'],before)
        source=screenplay_source(self.service.get_story(self.project),self.pins); source.update(artifact_id=first['artifact_id'],expected_version=bad['version_id']); revision=self.save_script(source); job=self.store.create_job(self.project,'scratch_audio',before[0]['id'])
        with self.assertRaisesRegex(Problem,'jobs'): self.store.review(revision['version_id'],'approved')
        self.assertEqual(self.service.get_story(self.project)['active_plan']['version_id'],first['version_id']); self.assertEqual(self.store.project(self.project)['scenes'],before)
        self.store.update_job(job,'failed',{'message':'test isolated job ended'}); claim=self.store.claim(self.project,'downstream audio',before[0]['id'])
        with self.assertRaisesRegex(Problem,'claims'): self.store.review(revision['version_id'],'approved')
        self.store.finish_claim(claim['task_id'],claim['token'],True); self.store.review(revision['version_id'],'approved')
    def test_silent_package_draft_renders_deliberate_positive_pcm_without_voice(self):
        from studio.audio import AudioService
        self.ready_comic(); source=screenplay_source(self.service.get_story(self.project),self.pins); source['lines']=source['lines'][:1]; source['beats'][5]['spoken']=''; r=self.save_script(source); self.approve_result(r,'screenplay'); scene=self.store.project(self.project)['scenes'][1]
        draft=self.service.get_story_audio_draft(self.project,scene['id']); self.assertFalse(draft['voice_selection_required']); self.assertFalse(draft['speech_required']); self.assertEqual(draft['source']['lines'],[])
        prepared=AudioService(self.store).prepare_director(self.project,scene['id'],draft['source']); result=AudioService(self.store).execute(prepared); self.assertTrue(result['timing_passed']); self.assertEqual(result['duration'],12); self.assertEqual(self.store.get_version(result['version_id'])['version']['metadata']['engine'],'deliberate silent PCM')
    def test_audio_prepare_and_commit_reject_substituted_canonical_source(self):
        from studio.audio import AudioService
        from dataclasses import replace
        self.ready_comic(); r=self.save_script(); self.approve_result(r,'screenplay'); scene=self.store.project(self.project)['scenes'][0]; source=self.service.get_story_audio_draft(self.project,scene['id'])['source']; source['lines'][0]['text']='Substituted dialogue'
        with self.assertRaisesRegex(Problem,'screenplay'): AudioService(self.store).prepare_director(self.project,scene['id'],source)
    def test_manual_and_wan_sprite_compatibility_no_revision_stage_override(self):
        for workflow in ['comic-to-wan','sprite-to-flow']:
            p=self.store.create_project(dict(title='Legacy fixture',workflow_id=workflow)); self.assertFalse(self.service.get_story(p['id'])['managed'])
            with self.assertRaises(Problem): self.store.claim(p['id'],'bad',stage='premise')
            with self.assertRaises(Problem): self.service.start_story(p['id'],CONTEXT,1)

class StoryRevisionTests(StoryPipelineHarness):
    def test_revision_cannot_change_total_approved_runtime(self):
        self.ready_comic(); first=self.save_script(); self.approve_result(first,'screenplay')
        source=screenplay_source(self.service.get_story(self.project),self.pins); source.update(artifact_id=first['artifact_id'],expected_version=first['version_id'],planned_seconds=22); source['packages'][1]['end_frame']=660; source['shots'][1]['end_frame']=660; source['lines'][1]['end_frame']=630
        revision=self.save_script(source)
        with self.assertRaisesRegex(Problem,'runtime'): self.store.review(revision['version_id'],'approved')
        self.assertEqual(self.service.get_story(self.project)['active_plan']['version_id'],first['version_id'])
    def test_concurrent_same_version_approval_is_scene_idempotent(self):
        from concurrent.futures import ThreadPoolExecutor
        self.ready_comic(); r=self.save_script()
        with ThreadPoolExecutor(max_workers=2) as executor: results=list(executor.map(lambda _:self.store.review(r['version_id'],'approved'),range(2)))
        self.assertEqual(len(results),2); self.assertEqual([s['revision'] for s in self.store.project(self.project)['scenes']],[1,1]); self.assertEqual(len(self.service.get_story(self.project)['plans']),1)
    def test_audio_commit_guard_rechecks_exact_canonical_draft(self):
        from studio.audio import AudioService
        from dataclasses import replace
        self.ready_comic(); source=screenplay_source(self.service.get_story(self.project),self.pins); source['lines']=source['lines'][:1]; source['beats'][5]['spoken']=''; r=self.save_script(source); self.approve_result(r,'screenplay'); scene=self.store.project(self.project)['scenes'][1]; draft=self.service.get_story_audio_draft(self.project,scene['id'])['source']; audio=AudioService(self.store); ticket=audio.prepare_director(self.project,scene['id'],draft)
        draft['generation_prompt']='substituted direction'; changed=replace(ticket,source_json=json.dumps(draft))
        with self.store.db() as db,self.assertRaisesRegex(Problem,'screenplay'): audio._guard(changed,db)

class StoryContractIdTests(unittest.TestCase):
    def test_nested_page_and_package_identifiers_fail_with_clear_problem(self):
        from studio.story_contracts import screenplay_source as validate
        p=premise('a'*64); good=screenplay_source({'context_sha256':'a'*64,'scene_snapshot':[]},{k:{'version_id':'version_fixture','sha256':'b'*64} for k in ('premise','sample','comic_pages')})
        for mutate in [lambda s:s['beats'][0].update(page_ids=[{}]),lambda s:s['shots'][0].update(page_ids=[[]]),lambda s:s['lines'][0].update(package_id=[]),lambda s:s['shots'][0].update(narrative_scene_id={})]:
            source=deepcopy(good); mutate(source)
            with self.assertRaises(Problem): validate(source,p,[f'PAGE{i:02}' for i in range(1,11)],24)

    def test_package_two_and_fifteen_second_boundaries_preserve_natural_shots(self):
        from studio.story_contracts import screenplay_source as validate
        p=premise('a'*64); s=screenplay_source({'context_sha256':'a'*64,'scene_snapshot':[]},{k:{'version_id':'version_fixture','sha256':'b'*64} for k in ('premise','sample','comic_pages')})
        s['planned_seconds']=17; s['packages'][0]['end_frame']=60; s['packages'][1].update(start_frame=60,end_frame=510); s['shots'][1]['end_frame']=510; s['lines'][0]['end_frame']=55; s['lines'][1].update(start_frame=90,end_frame=450)
        timing=validate(s,p,[f'PAGE{i:02}' for i in range(1,11)],24.5); self.assertEqual(timing['runtime_delta_seconds'],-7.5); self.assertEqual(s['shots'][0]['end_frame'],401)

class StoryDownstreamTests(StoryPipelineHarness):
    def test_script_revision_stales_real_approved_audio_without_deleting_history(self):
        from studio.audio import AudioService
        self.ready_comic(); source=screenplay_source(self.service.get_story(self.project),self.pins); source['lines']=source['lines'][:1]; source['beats'][5]['spoken']=''; first=self.save_script(source); self.approve_result(first,'screenplay'); scene=self.store.project(self.project)['scenes'][1]
        draft=self.service.get_story_audio_draft(self.project,scene['id'])['source']; audio=AudioService(self.store); result=audio.execute(audio.prepare_director(self.project,scene['id'],draft)); self.store.review(result['version_id'],'approved')
        action=self.store.next_action(self.project,scene['id']); self.assertEqual(action['stage'],'boards')
        revised=deepcopy(source); revised.update(artifact_id=first['artifact_id'],expected_version=first['version_id'],expected_scenes=self.service.get_story(self.project)['scene_snapshot']); revised['generation_direction']+=' Hold the ending camera.'; revision=self.save_script(revised); self.store.review(revision['version_id'],'approved')
        record=self.store.get_version(result['version_id']); self.assertTrue(record['version']['stale']); self.assertEqual(record['version']['status'],'approved')
        self.assertEqual(len(self.service.get_story(self.project)['plans']),2); self.assertEqual(self.store.get_version(first['version_id'])['version']['status'],'approved')

class StoryOptionalDirectionTests(unittest.TestCase):
    def test_present_empty_optional_direction_remains_valid_and_exact(self):
        from studio.story_contracts import screenplay_source as validate
        p=premise('a'*64); source=screenplay_source({'context_sha256':'a'*64,'scene_snapshot':[]},{k:{'version_id':'version_fixture','sha256':'b'*64} for k in ('premise','sample','comic_pages')}); source['generation_direction']=''
        for package in source['packages']:
            for key in ('locked','flexible','voice_notes'): package[key]=''
        self.assertIsInstance(validate(source,p,[f'PAGE{i:02}' for i in range(1,11)],24),dict); self.assertEqual(source['generation_direction'],'')

class StoryAllowanceTests(StoryPipelineHarness):
    def test_oversized_integer_allowance_fails_as_problem_without_registration(self):
        self.ready_premise(); claim=self.claim('comic'); source=request_source(self.service.get_story(self.project),self.pins['premise']); source['allowance']['max_cost']=10**1000
        with self.assertRaises(Problem): self.service.save_story_image_request(self.project,source,claim['task_id'],claim['token'])
        self.assertEqual(self.service.get_story(self.project)['requests'],[])

class StoryRequestDraftTests(StoryPipelineHarness):
    def test_pending_and_rejected_request_drafts_preserve_approved_media_script_and_audio(self):
        self.ready_comic(); script=self.save_script(); self.approve_result(script,'screenplay')
        state=self.service.get_story(self.project); before_scenes=state['scene_snapshot']; before_plan=state['active_plan']; scene_id=before_scenes[0]['id']; before_audio=self.service.get_story_audio_draft(self.project,scene_id)
        originals={a['source']['role']:a for a in state['requests'] if a['is_latest']}
        media={a['role']:a for a in state['artifacts'] if a['role'] in ('sample','comic_pages','screenplay') and a['approved']}
        claim=self.claim('comic')
        for role in ('sample','comic_pages'):
            with self.subTest(request_role=role):
                original=originals[role]; request=deepcopy(original['source']); request.update(artifact_id=original['artifact_id'],expected_version=original['version_id']); request['entries'][0]['prompt']+=' A proposed camera change.'
                draft=self.service.save_story_image_request(self.project,request,claim['task_id'],claim['token'])
                for rejected in (False,True):
                    if rejected: self.store.review(draft['version_id'],'changes_requested','Keep the already approved request and media.')
                    current=self.service.get_story(self.project)
                    for accepted in media.values():
                        version=next(a for a in current['artifacts'] if a['version_id']==accepted['version_id']); self.assertTrue(version['approved']); self.assertFalse(version['stale'],version['issues']); self.assertTrue(self.store.checks(version['version_id'])['passed'])
                    self.assertEqual(current['active_plan'],before_plan); self.assertEqual(current['scene_snapshot'],before_scenes); self.assertEqual(self.service.get_story_audio_draft(self.project,scene_id),before_audio)
                with self.assertRaisesRegex(Problem,'newer managed source'):
                    self.service.begin_story_image_attempt(self.project,original['version_id'],claim['task_id'],claim['token'])
                old_media=deepcopy(media[role]['source']); old_media.pop('image_data'); old_media.update(artifact_id=media[role]['artifact_id'],expected_version=media[role]['version_id'])
                with self.assertRaisesRegex(Problem,'newer managed source'):
                    self.service.register_story_images(self.project,old_media,self.image_files(1 if role=='sample' else 10),claim['task_id'],claim['token'])
        self.store.finish_claim(claim['task_id'],claim['token'],True)
    def test_reference_pin_keeps_current_approval_despite_new_draft_and_checks_original_bytes(self):
        self.ready_premise(); path=self.image_files(1)[0]
        ref=self.store.add_version(self.project,dict(title='Technical reference',kind='reference',stage='premise',content='Original reviewed technical reference.'),[('reference.png',Path(path))]); self.store.review(ref['version_id'],'approved')
        self.store.add_version(self.project,dict(artifact_id=ref['artifact_id'],expected_version=ref['version_id'],title='Technical reference',kind='reference',stage='premise',content='Unapproved proposed reference revision.'))
        claim=self.claim('comic'); source=request_source(self.service.get_story(self.project),self.pins['premise']); source['entries'][0]['reference_pins']=[dict(version_id=ref['version_id'],file_index=0,sha256=self.store.get_version(ref['version_id'])['version']['files'][0]['sha256'])]
        request=self.service.save_story_image_request(self.project,source,claim['task_id'],claim['token']); self.store.review(request['version_id'],'approved'); self.assertTrue(self.store.checks(request['version_id'])['passed'])
        original,_=self.store.file_path(ref['version_id'],0); original.write_bytes(b'changed source bytes')
        with self.assertRaisesRegex(Problem,'reference file changed'):
            self.service.begin_story_image_attempt(self.project,request['version_id'],claim['task_id'],claim['token'])
