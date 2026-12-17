"""HTTP bodies and shared tools enforce managed story authority."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from studio import agent_tools, production
from studio.store import Store,ROOT
from tests.test_story import CONTEXT,premise

class StoryApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.enterContext(patch.dict(os.environ,{'DIRECTOR_DATA':self.temp.name,'DIRECTOR_NO_SEED':'1'}))
        self.module=importlib.import_module('studio.app'); self.store=Store(self.temp.name); self.enterContext(patch.object(self.module,'store',self.store)); self.client=self.enterContext(TestClient(self.module.app)); self.headers={'x-director-token':self.module.DIRECTOR_TOKEN}
        self.project=production.create_project(self.store,dict(topic='Robot garden',audience='Curious adults',style='Illustrated',format='short',target_seconds=24))['id']; self.route=f'/api/projects/{self.project}/story'
    def test_protected_enrollment_readiness_and_strict_bodies(self):
        self.assertEqual(self.client.get(self.route).status_code,200)
        body=dict(context=CONTEXT,expected_revision=1)
        self.assertEqual(self.client.post(self.route+'/start',json=body).status_code,403)
        response=self.client.post(self.route+'/start',json=body,headers=self.headers); self.assertEqual(response.status_code,200,response.text); self.assertTrue(response.json()['managed'])
        for payload in [dict(body,project_id='wrong'),dict(context=CONTEXT),dict(body,context={**CONTEXT,'global_voice':'invented'})]:
            self.assertEqual(self.client.post(self.route+'/start',json=payload,headers=self.headers).status_code,400)
        for raw in ['[]','{bad','{"context":NaN}','{"context":1e999}',' '*(1024*1024+1)]:
            self.assertEqual(self.client.post(self.route+'/start',content=raw,headers=self.headers).status_code,400)
    def test_agent_enrollment_requires_premise_claim_and_no_approval_tool(self):
        required={'start_story','get_story','save_story_premise','save_story_image_request','begin_story_image_attempt','record_story_image_attempt','register_story_images','save_story_screenplay','get_story_audio_draft'}
        self.assertTrue(required<=agent_tools.TOOLS.keys(),'Shared managed story tools are missing')
        self.assertFalse(any('approv' in name for name in agent_tools.TOOLS))
        with self.assertRaises(Exception): agent_tools.start_story(self.project,CONTEXT,1,'missing','wrong')
        claim=agent_tools.claim_task(self.project,'Agent')
        state=agent_tools.start_story(self.project,CONTEXT,1,claim['task_id'],claim['token']); self.assertTrue(state['managed'])
        path=Path(self.temp.name)/'read.json'; path.write_text(json.dumps({'project_id':self.project})); r=subprocess.run([sys.executable,'-m','studio.cli','get_story','--json-file',str(path)],cwd=ROOT,capture_output=True,text=True); self.assertEqual(r.returncode,0,r.stderr); self.assertTrue(json.loads(r.stdout)['managed'])
    def test_http_source_requires_exact_lease_and_generic_bypass_fails(self):
        response=self.client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1),headers=self.headers); self.assertEqual(response.status_code,200,response.text)
        state=response.json(); c=self.store.claim(self.project,'API test'); body=dict(source=premise(state['context_sha256']),task_id=c['task_id'],token=c['token'])
        for bad in [dict(body,project_id='wrong'),dict(body,token='wrong'),dict(source={})]: self.assertIn(self.client.post(self.route+'/premise',json=bad,headers=self.headers).status_code,(400,409))
        r=self.client.post(self.route+'/premise',json=body,headers=self.headers); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['review_required']); self.assertEqual(self.store.get_version(r.json()['version_id'])['version']['status'],'in_review')
        payload=dict(title='Bypass',kind='script',stage='script',content='unrelated')
        r=self.client.post(f'/api/projects/{self.project}/artifacts',data={'payload':json.dumps(payload)},headers=self.headers); self.assertEqual(r.status_code,409,r.text)
        r=self.client.post(self.route+'/images',json=dict(source={},file_paths=['/etc/passwd']),headers=self.headers); self.assertEqual(r.status_code,400,r.text)

    def test_nested_candidate_id_types_return_400_without_partial_artifacts(self):
        response=self.client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1),headers=self.headers); self.assertEqual(response.status_code,200,response.text); state=response.json(); claim=self.store.claim(self.project,'nested source test')
        for field,value in [('formula_id',[]),('formula_id',{}),('id',False)]:
            source=premise(state['context_sha256']); source['hooks'][0][field]=value
            response=self.client.post(self.route+'/premise',json=dict(source=source,task_id=claim['task_id'],token=claim['token']),headers=self.headers); self.assertEqual(response.status_code,400,response.text)
        self.assertEqual(self.store.project(self.project)['artifacts'],[])

    def test_multipart_actual_image_upload_uses_controlled_bytes_and_rejects_corruption(self):
        from PIL import Image, ImageDraw
        from tests.test_story import request_source
        self.client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1),headers=self.headers); state=self.client.get(self.route).json(); claim=self.store.claim(self.project,'API art test')
        result=self.client.post(self.route+'/premise',json=dict(source=premise(state['context_sha256']),task_id=claim['task_id'],token=claim['token']),headers=self.headers); self.assertEqual(result.status_code,200,result.text); p=result.json(); self.store.review(p['version_id'],'approved'); self.store.finish_claim(claim['task_id'],claim['token']); pin={'version_id':p['version_id'],'sha256':self.store.get_version(p['version_id'])['version']['hash']}; claim=self.store.claim(self.project,'API art test')
        request=request_source(state,pin); result=self.client.post(self.route+'/image-requests',json=dict(source=request,task_id=claim['task_id'],token=claim['token']),headers=self.headers); self.assertEqual(result.status_code,200,result.text); r=result.json(); self.store.review(r['version_id'],'approved')
        source=dict(schema_version=1,context_sha256=state['context_sha256'],role='sample',premise=pin,request_version_id=r['version_id'],attempt_id=None,pages=[dict(page_id='PAGE01',file_index=2,beat=request['entries'][0]['beat'],continuity='Technical robot illustration fixture')],provenance=dict(mode='supplied-file-import',origin=request['origin'])); payload=json.dumps(dict(source=source,task_id=claim['task_id'],token=claim['token']))
        bad=self.client.post(self.route+'/images',data={'payload':payload},files=[('files',('fake.png',b'not an image','image/png'))],headers=self.headers); self.assertEqual(bad.status_code,400,bad.text)
        path=Path(self.temp.name)/'sample.png'; im=Image.new('RGB',(320,320),'#BBAA77'); ImageDraw.Draw(im).rectangle((20,40,180,230),fill='#226688'); im.save(path)
        response=self.client.post(self.route+'/images',data={'payload':payload},files=[('files',('misleading.txt',path.read_bytes(),'text/plain'))],headers=self.headers); self.assertEqual(response.status_code,200,response.text); result=response.json(); self.assertTrue(result['review_required']); media=self.client.get(f"/api/media/{result['version_id']}/2"); self.assertEqual(media.content,path.read_bytes()); self.assertEqual(media.headers['content-type'],'image/png')

    def test_malformed_token_arrays_are_client_errors_without_enrollment_or_attempts(self):
        client=self.enterContext(TestClient(self.module.app,raise_server_exceptions=False))
        for token in (['bad'],{'bad':'token'},True):
            response=client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1,task_id='task_bad',token=token),headers=self.headers); self.assertIn(response.status_code,(400,409),response.text)
            self.assertFalse(self.client.get(self.route).json()['managed'])
        self.client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1),headers=self.headers)
        for suffix,body in [('image-results',dict(attempt_id='image_attempt_bad',result={},task_id='task_bad',token=['bad'])),('premise',dict(source={},task_id='task_bad',token=['bad']))]:
            response=client.post(self.route+'/'+suffix,json=body,headers=self.headers); self.assertIn(response.status_code,(400,409),response.text)
        state=self.client.get(self.route).json(); self.assertEqual(state['artifacts'],[]); self.assertEqual(state['attempts'],[])
    def test_malformed_request_ids_attempt_ids_and_huge_allowance_are_client_errors(self):
        from io import BytesIO
        from PIL import Image,ImageDraw
        from tests.test_story import request_source
        client=self.enterContext(TestClient(self.module.app,raise_server_exceptions=False))
        self.client.post(self.route+'/start',json=dict(context=CONTEXT,expected_revision=1),headers=self.headers); state=self.client.get(self.route).json(); claim=self.store.claim(self.project,'malformed image payload test')
        saved=self.client.post(self.route+'/premise',json=dict(source=premise(state['context_sha256']),task_id=claim['task_id'],token=claim['token']),headers=self.headers).json(); self.store.review(saved['version_id'],'approved'); self.store.finish_claim(claim['task_id'],claim['token']); pin=dict(version_id=saved['version_id'],sha256=self.store.get_version(saved['version_id'])['version']['hash']); claim=self.store.claim(self.project,'malformed image payload test')
        request=request_source(state,pin,tool='active-session:imagegen'); huge=json.loads(json.dumps(request)); huge['allowance']['max_cost']=10**1000
        response=client.post(self.route+'/image-requests',json=dict(source=huge,task_id=claim['task_id'],token=claim['token']),headers=self.headers); self.assertIn(response.status_code,(400,409),response.text); self.assertEqual(self.client.get(self.route).json()['requests'],[])
        result=self.client.post(self.route+'/image-requests',json=dict(source=request,task_id=claim['task_id'],token=claim['token']),headers=self.headers); self.assertEqual(result.status_code,200,result.text); registered=result.json(); self.store.review(registered['version_id'],'approved')
        before=self.client.get(self.route).json(); im=Image.new('RGB',(320,320),'#BBAA77'); ImageDraw.Draw(im).rectangle((20,40,180,230),fill='#226688'); buffer=BytesIO(); im.save(buffer,format='PNG'); raw=buffer.getvalue()
        base=dict(schema_version=1,context_sha256=state['context_sha256'],role='sample',premise=pin,request_version_id=registered['version_id'],attempt_id=None,pages=[dict(page_id='PAGE01',file_index=2,beat=request['entries'][0]['beat'],continuity='Technical image fixture')],provenance=dict(mode='active-session:imagegen',attempt_id=None))
        for key,value in [('request_version_id',[]),('request_version_id',{}),('attempt_id',[]),('attempt_id',{}),('attempt_id',None)]:
            source=json.loads(json.dumps(base)); source[key]=value
            if key=='attempt_id': source['provenance']['attempt_id']=value
            payload=json.dumps(dict(source=source,task_id=claim['task_id'],token=claim['token'])); response=client.post(self.route+'/images',data={'payload':payload},files=[('files',('fixture.png',raw,'image/png'))],headers=self.headers); self.assertIn(response.status_code,(400,409),response.text)
        after=self.client.get(self.route).json(); self.assertEqual(after['artifacts'],before['artifacts']); self.assertEqual(after['attempts'],[])
