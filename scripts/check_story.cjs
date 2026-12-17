const { chromium } = require('../.tools/browser/node_modules/playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
(async () => {
  const probe = require('node:net').createServer();
  await new Promise(resolve => probe.listen(0, '127.0.0.1', resolve));
  const port = probe.address().port;
  await new Promise(resolve => probe.close(resolve));
  const base = `http://127.0.0.1:${port}`;
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'flow-production-smoke-'));
  const log = fs.openSync('.tools/story-browser-server.log', 'w');
  const server = spawn('.venv/bin/python', ['-m','uvicorn','studio.app:app','--host','127.0.0.1','--port',String(port)], {env:{...process.env,DIRECTOR_DATA:directory,DIRECTOR_NO_SEED:'1'},stdio:['ignore',log,log]});
  let browser;
  try {
    let ready=false;
    for(let i=0;i<80;i++) {if(server.exitCode!==null)throw new Error('Temporary server exited; see .tools/story-browser-server.log');try {const r=await fetch(`${base}/api/session`); if(r.ok){ready=true;break;}}catch{} await new Promise(r=>setTimeout(r,100));}
    assert(ready,'Temporary server did not start');
    browser=await chromium.launch({headless:true});
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(5000);
    await page.goto(`${base}/`);
    await page.getByRole('button',{name:/new project/i}).first().click();
    const flowMode = page.getByRole('button',{name:/Google Flow film/});
    await flowMode.waitFor();
    assert((await flowMode.getAttribute('class')).includes('active'), 'Flow must be the default');
    await page.getByLabel('Project title',{exact:true}).fill('Flow production browser fixture');
    await page.getByLabel('Topic',{exact:true}).fill('A robot learns gardening');
    await page.getByLabel('Audience',{exact:true}).fill('Curious adults');
    await page.getByLabel('Visual style',{exact:true}).fill('Illustrated');
    await page.getByLabel('Target duration (seconds)',{exact:true}).fill('24');
    await page.getByRole('button',{name:'Create project',exact:true}).click();
    await page.getByRole("region",{name:"Story production",exact:true}).getByText("Manual story workflow — structured production unverified",{exact:true}).waitFor();
    const region=page.getByRole('region',{name:'Story production',exact:true});
    assert(await region.getByRole('button',{name:'Start managed story',exact:true}).isDisabled());
    await region.getByLabel('Narrator direction',{exact:true}).fill('Technical browser fixture: warm new English fiction narrator.');
    await region.getByLabel('Context provenance',{exact:true}).fill('Explicit disposable test selection, not user production context.');
    await region.getByRole('checkbox').check();
    await region.getByRole('button',{name:'Start managed story',exact:true}).click();
    await region.getByText('Managed active-session comic and screenplay',{exact:true}).waitFor();
    const id=(await(await fetch(`${base}/api/projects`)).json())[0].id;
    const env={...process.env,DIRECTOR_DATA:directory,DIRECTOR_NO_SEED:'1'};
    async function python(code,input={}){return new Promise((resolve,reject)=>{const child=spawn('.venv/bin/python',['-c',code],{env,stdio:['pipe','pipe','pipe']});let out='',err='';child.stdout.on('data',x=>out+=x);child.stderr.on('data',x=>err+=x);child.on('exit',c=>c===0?resolve(JSON.parse(out)):reject(new Error(err)));child.stdin.end(JSON.stringify(input));});}
    async function agent(name,args){return python('import json,sys\nfrom studio import agent_tools as t\na=json.load(sys.stdin)\nprint(json.dumps(getattr(t,a["name"])(**a["args"])))',{name,args});}
    const claim=stage=>agent('claim_task',{project_id:id,agent_name:'disposable story browser agent',stage});
    const finish=c=>agent('finish_task',{task_id:c.task_id,token:c.token});
    const auth=await(await fetch(`${base}/api/session`)).json();
    async function post(url,body,expected=200){const r=await fetch(base+'/api'+url,{method:'POST',headers:{'Content-Type':'application/json','X-Director-Token':auth.token},body:JSON.stringify(body)});assert.equal(r.status,expected,await r.clone().text());return r.json();}
    const state=()=>agent('get_story',{project_id:id});
    const project=async()=>await(await fetch(`${base}/api/projects/${id}`)).json();
    async function refresh(){await region.getByRole('button',{name:'Refresh story',exact:true}).click();}
    async function review(saved,decision='approved'){
      await refresh();
      const card=region.locator('.story-artifact').filter({has:page.getByText(saved.version_id,{exact:true})});
      await card.getByRole('button',{name:'Open exact version for review',exact:true}).click();
      const panel=page.locator('.review-card');
      if(decision==='approved')await panel.getByRole('button',{name:/^Approve v/}).click();
      else {await panel.getByRole('textbox').first().fill('Technical fixture changes requested.');await panel.getByRole('button',{name:'Request changes',exact:true}).click();}
      await page.getByText(decision==='approved'?'Version approved. The workflow has been updated.':'Feedback saved on this version.',{exact:true}).waitFor();
      // Verify persisted review rather than relying on a notice from an earlier action.
      for(let i=0;i<50;i++){const st=await state();if(st.artifacts.find(a=>a.version_id===saved.version_id)?.status===decision)return;await page.waitForTimeout(40);}
      throw new Error('Review was not persisted');
    }
    const examples=JSON.parse(fs.readFileSync('.superpowers/sdd/2026-11-08-comic-screenplay/task-1-examples.json','utf8'));
    let st=await state();const ctx=st.context_sha256;
    const source=structuredClone(examples.premise);source.context_sha256=ctx;
    let c=await claim('premise');
    await post(`/projects/${id}/story/premise`,{source:{...source,hooks:[]},task_id:c.task_id,token:c.token},400);
    const premise=await agent('save_story_premise',{project_id:id,source,task_id:c.task_id,token:c.token});await finish(c);
    await refresh();await region.getByRole('heading',{name:'yt-script · scored hook shortlist',exact:true}).waitFor();
    await region.getByRole('heading',{name:'yt-package · title shortlist',exact:true}).waitFor();
    assert(!(await project()).stage_status[0].complete);await review(premise);
    st=await state();const pin=role=>{const a=st.artifacts.find(a=>a.role===role&&a.approved);return{version_id:a.version_id,sha256:a.sha256};};
    const premisePin=pin('premise');
    const files=await python('import json,os\nfrom PIL import Image,ImageDraw\nfrom pathlib import Path\npaths=[]\nfor i in range(11):\n p=Path(os.environ["DIRECTOR_DATA"])/f"technical-page-{i}.png";im=Image.new("RGB",(400,520),(130+i*7,95,65));d=ImageDraw.Draw(im);d.rectangle((20+i,30,360,190+i*4),fill=(20,100+i*8,160));d.rectangle((35,260,330-i*4,430),fill=(210,200,90+i*4));d.text((25,470),f"TECHNICAL QA FIXTURE {i} - NOT STORY ART",fill="white");im.save(p);paths.append(str(p))\nprint(json.dumps(paths))');
    const origin={generator:'Pillow labeled technical browser fixture',prompt_evidence:'Two colored rectangles and explicit TECHNICAL QA label; no model called.',original_evidence:'Synthetic pipeline fixture only, not user artwork.'};
    function imageRequest(role,tool='supplied-file-import'){
      const r=structuredClone(role==='sample'?examples.image_request_sample:examples.image_request_pages);r.context_sha256=ctx;r.premise=premisePin;r.tool=tool;r.allowance={max_cost:0,unit:'credits',disclosure:'Technical browser fixture, zero generation or paid calls.'};r.entries.forEach(e=>{e.reference_pins=role==='sample'?[]:[{version_id:pin('sample').version_id,file_index:2,sha256:st.artifacts.find(a=>a.role==='sample'&&a.approved).files[2].sha256}];e.prompt=`Technical QA fixture ${e.page_id}: labeled colored rectangles, not finished story art.`;});
      if(role==='comic_pages')r.sample=pin('sample');
      r.origin=tool==='supplied-file-import'?origin:null;
      return r;
    }
    c=await claim('comic');let req=imageRequest('sample','active-session:imagegen');
    let savedReq=await agent('save_story_image_request',{project_id:id,source:req,task_id:c.task_id,token:c.token});
    await post(`/projects/${id}/story/image-attempts`,{request_version_id:savedReq.version_id,task_id:c.task_id,token:c.token},409);
    await review(savedReq);
    const attempt=await agent('begin_story_image_attempt',{project_id:id,request_version_id:savedReq.version_id,task_id:c.task_id,token:c.token});
    await post(`/projects/${id}/story/image-attempts`,{request_version_id:savedReq.version_id,task_id:c.task_id,token:c.token},409);
    for(const status of ['unknown','failed'])await agent('record_story_image_attempt',{project_id:id,attempt_id:attempt.attempt_id,result:{status,evidence:status==='unknown'?'Test has not invoked imagegen; no provider outcome observed.':'Reconciled fixture: imagegen never called; no returned files or spend.',correlation:null,returned_files:[]},task_id:c.task_id,token:c.token});
    req={...imageRequest('sample'),artifact_id:savedReq.artifact_id,expected_version:savedReq.version_id};
    savedReq=await agent('save_story_image_request',{project_id:id,source:req,task_id:c.task_id,token:c.token});await review(savedReq);
    async function upload(role,savedRequest,count){
      const body=structuredClone(role==='sample'?examples.sample:examples.comic);body.context_sha256=ctx;body.premise=premisePin;body.request_version_id=savedRequest.version_id;body.attempt_id=null;body.provenance={mode:'supplied-file-import',origin};if(role==='comic_pages')body.sample=pin('sample');
      body.pages.forEach((p,i)=>{p.file_index=i+2;p.continuity='Labeled technical rectangles; not production artwork.';});
      const form=new FormData();form.append('payload',JSON.stringify({source:body,task_id:c.task_id,token:c.token}));
      for(let i=0;i<count;i++)form.append('files',new Blob([fs.readFileSync(files[role==='sample'?0:i+1])],{type:'image/png'}),`fixture-${i}.png`);
      const r=await fetch(`${base}/api/projects/${id}/story/images`,{method:'POST',headers:{'X-Director-Token':auth.token},body:form});assert.equal(r.status,200,await r.clone().text());return r.json();
    }
    const badForm=new FormData();badForm.append('payload','{}');badForm.append('files',new Blob(['not an image']),'fake.png');const bad=await fetch(`${base}/api/projects/${id}/story/images`,{method:'POST',headers:{'X-Director-Token':auth.token},body:badForm});assert.equal(bad.status,400);
    const sample=await upload('sample',savedReq,1);await review(sample);assert(!(await project()).stage_status[1].complete);st=await state();
    const pagesReq=await agent('save_story_image_request',{project_id:id,source:imageRequest('comic_pages'),task_id:c.task_id,token:c.token});await review(pagesReq);
    const comic=await upload('comic_pages',pagesReq,10);await finish(c);await review(comic);st=await state();
    assert.equal(await region.getByRole('img',{name:/^Comic page/}).count(),10);
    const screenplay=structuredClone(examples.screenplay);screenplay.context_sha256=ctx;screenplay.premise=premisePin;screenplay.sample=pin('sample');screenplay.comic=pin('comic_pages');
    c=await claim('script');const script=await agent('save_story_screenplay',{project_id:id,source:screenplay,task_id:c.task_id,token:c.token});await finish(c);
    assert.equal((await project()).scenes.length,0);await review(script,'changes_requested');assert.equal((await project()).scenes.length,0);await review(script);
    const p=await project();assert.equal(p.scenes.length,3);assert(p.scenes.every(s=>s.duration===8));
    for(const scene of p.scenes){const d=await agent('get_story_audio_draft',{project_id:id,scene_id:scene.id});assert(d.source.lines[0].text.trim());assert.equal(d.source.characters.NARRATOR.voice,'');assert.equal(d.source.characters.CHAR_ROBOT.voice,'');}
    await refresh();await region.getByText(`Active approved plan: ${script.version_id} · 3 scene packages`,{exact:true}).waitFor();
    await page.screenshot({path:'.tools/story-desktop.png',fullPage:true});await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Story mobile overflow');await page.screenshot({path:'.tools/story-mobile.png',fullPage:true});await page.setViewportSize({width:1440,height:1000});
    await page.getByRole('button',{name:'Scratch audio',exact:true}).click();const dialog=page.getByRole('dialog');
    await dialog.getByLabel('Line 1',{exact:true}).waitFor();assert.equal(await dialog.getByLabel('Line 1',{exact:true}).inputValue(),screenplay.lines[0].text);
    assert.equal(await dialog.getByLabel('Scratch voice for CHAR_ROBOT',{exact:true}).count(),0,'Silent cast must not require a voice');assert.equal(await dialog.getByLabel('Scratch voice for NARRATOR',{exact:true}).inputValue(),'');assert(await dialog.getByRole('button',{name:'Generate scratch audio',exact:true}).isDisabled());
    await dialog.getByRole('button',{name:'Edit full timing source',exact:true}).click();
    let release;await page.route(`**/story/audio-draft?scene_id=${p.scenes[1].id}`,async route=>{const r=await route.fetch();await new Promise(resolve=>release=resolve);await route.fulfill({response:r});});
    await dialog.getByLabel('Scene package',{exact:true}).selectOption(p.scenes[1].id);for(let i=0;i<50&&!release;i++)await page.waitForTimeout(20);assert(release);
    await dialog.getByLabel('Scene package',{exact:true}).selectOption(p.scenes[2].id);await page.waitForFunction(text=>document.querySelector('textarea[aria-label="Line 1"]')?.value===text,screenplay.lines[2].text);release();await page.waitForTimeout(150);assert.equal(await dialog.getByLabel('Line 1',{exact:true}).inputValue(),screenplay.lines[2].text);await page.unroute(`**/story/audio-draft?scene_id=${p.scenes[1].id}`);
    await dialog.getByLabel('Source JSON',{exact:true}).fill('{"invalid":"preserved dirty edit"}');await dialog.getByLabel('Scene package',{exact:true}).selectOption(p.scenes[0].id);assert.equal(await dialog.getByLabel('Source JSON',{exact:true}).inputValue(),'{"invalid":"preserved dirty edit"}');assert(await dialog.getByRole('button',{name:'Generate scratch audio',exact:true}).isDisabled());
    await dialog.getByRole('button',{name:'Discard edits and load approved scene draft',exact:true}).click();await page.waitForFunction(text=>document.querySelector('textarea[aria-label="Line 1"]')?.value===text,screenplay.lines[0].text);
    const voices=await(await fetch(`${base}/api/audio-voices`)).json();const voice=voices.voices.find(v=>v.language.startsWith('en'));assert(voice);await dialog.getByLabel('Scratch voice for NARRATOR',{exact:true}).selectOption(voice.id);assert(await dialog.getByRole('button',{name:'Generate scratch audio',exact:true}).isEnabled());await page.screenshot({path:'.tools/story-audio-desktop.png',fullPage:true});await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
    st=await state();const revision={...screenplay,artifact_id:script.artifact_id,expected_version:script.version_id,expected_scenes:st.scene_snapshot};c=await claim('script');const pending=await agent('save_story_screenplay',{project_id:id,source:revision,task_id:c.task_id,token:c.token});await finish(c);assert.equal((await state()).active_plan.version_id,script.version_id);await agent('get_story_audio_draft',{project_id:id,scene_id:p.scenes[0].id});await review(pending,'changes_requested');assert.equal((await state()).active_plan.version_id,script.version_id);await agent('get_story_audio_draft',{project_id:id,scene_id:p.scenes[0].id});
    assert.deepEqual((await project()).scenes.map(s=>s.id),p.scenes.map(s=>s.id));const stages=(await project()).stage_status;assert(stages.slice(0,3).every(s=>s.complete));assert(stages.slice(3).every(s=>!s.complete),'No later gate may advance');assert.deepEqual(errors,[]);
    // Exact historical review handoff must override a conflicting artifact search.
    const historyProject=await project();
    const historicalArtifact=historyProject.artifacts.find(a=>a.id===script.artifact_id);
    const historicalVersion=historicalArtifact.versions.find(v=>v.id===script.version_id);
    const premiseArtifact=historyProject.artifacts.find(a=>a.id===premise.artifact_id);
    assert.equal(historicalArtifact.latest.id,pending.version_id,'Historical target must differ from latest screenplay');
    assert.notEqual(historicalVersion.id,historicalArtifact.latest.id);
    const historyCard=region.locator('.story-artifact').filter({has:page.getByText(pending.version_id,{exact:true})});
    await historyCard.getByText('Source files and history',{exact:true}).click();
    await page.getByLabel('Search artifacts',{exact:true}).fill(premiseArtifact.title);
    assert.equal(await page.locator('.editor-heading h3').innerText(),premiseArtifact.title,'Search fixture must exclude screenplay and resolve premise before handoff');
    await historyCard.getByRole('button',{name:`Open v${historicalVersion.number}`,exact:true}).click();
    assert.equal(await page.getByLabel('Artifact version',{exact:true}).inputValue(),historicalVersion.id,'Historical review handoff must select the exact advertised version despite conflicting search');
    assert.equal(await page.locator('.editor-heading h3').innerText(),historicalArtifact.title,'Historical review handoff must select its screenplay artifact');
    assert.equal(await page.locator('.review-card .panel-heading .micro').innerText(),`V${historicalVersion.number}`,'Human review controls must belong to the exact historical version');
    assert(await page.locator('.review-card').getByRole('button',{name:`Approve v${historicalVersion.number}`,exact:true}).isDisabled(),'Already approved historical screenplay must retain its own review controls');
    assert.equal((await state()).active_plan.version_id,script.version_id,'Opening historical review must not mutate the approved plan');
    // A compatible, explicitly reviewed revision may deliberately silence one package.
    st=await state();const silent=structuredClone(revision);silent.expected_version=pending.version_id;silent.expected_scenes=st.scene_snapshot;
    silent.lines=silent.lines.filter(line=>line.package_id!=='PACKAGE2');silent.beats.find(beat=>beat.id==='BEAT05').spoken='';
    c=await claim('script');const silentVersion=await agent('save_story_screenplay',{project_id:id,source:silent,task_id:c.task_id,token:c.token});await finish(c);await review(silentVersion);
    await page.getByRole('button',{name:'Scratch audio',exact:true}).click();await dialog.getByLabel('Scene package',{exact:true}).selectOption(p.scenes[1].id);
    try {
      await dialog.getByText('Deliberately silent package. No spoken lines or voice casting required; generation creates measured silent PCM.',{exact:true}).waitFor();
    } catch(error) {
      console.error('SILENT DIALOG:',await dialog.innerText());
      console.error('SELECTED SCENE:',await dialog.getByLabel('Scene package',{exact:true}).inputValue());
      console.error('CANONICAL SILENT SOURCE:',JSON.stringify(await agent('get_story_audio_draft',{project_id:id,scene_id:p.scenes[1].id})));
      await dialog.getByRole('button',{name:'Edit full timing source',exact:true}).click();
      console.error('VISIBLE SOURCE:',await dialog.getByLabel('Source JSON',{exact:true}).inputValue());
      await page.screenshot({path:'.tools/story-silent-failure.png',fullPage:true});
      throw error;
    }
    assert.equal(await dialog.getByLabel('Line 1',{exact:true}).count(),0);assert.equal(await dialog.getByRole('combobox',{name:/^Scratch voice/}).count(),0);assert(await dialog.getByRole('button',{name:'Generate scratch audio',exact:true}).isEnabled());
    await dialog.getByRole('button',{name:'Edit full timing source',exact:true}).click();
    const silentSource=JSON.parse(await dialog.getByLabel('Source JSON',{exact:true}).inputValue());const malformedDisabled=[];
    for(const variant of ['missing','object']){
      const malformed=structuredClone(silentSource);if(variant==='missing')delete malformed.lines;else malformed.lines={};
      await dialog.getByLabel('Source JSON',{exact:true}).fill(JSON.stringify(malformed));malformedDisabled.push(await dialog.getByRole('button',{name:'Generate scratch audio',exact:true}).isDisabled());
    }
    assert.deepEqual(malformedDisabled,[true,true],'Missing/nonarray lines must not masquerade as deliberate silence');
    await dialog.getByRole('button',{name:'Discard edits and load approved scene draft',exact:true}).click();await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
    // A late project fetch must not replace a newer project selection.
    const other=await agent('create_production_project',{payload:{topic:'Second disposable story project',audience:'Technical audience',style:'Labeled technical fixtures',format:'short',target_seconds:24}});
    await refresh();const otherId=other.id;assert(otherId);
    await page.locator('.project-card').filter({hasText:'Second disposable story project'}).click();
    await region.getByText('Manual story workflow — structured production unverified',{exact:true}).waitFor();
    let releaseProject;await page.route(`${base}/api/projects/${id}`,async route=>{const response=await route.fetch();await new Promise(resolve=>releaseProject=resolve);await route.fulfill({response});});
    await page.locator('.project-card').filter({hasText:'Flow production browser fixture'}).click();
    for(let i=0;i<50&&!releaseProject;i++)await page.waitForTimeout(20);assert(releaseProject);
    await page.locator('.project-card').filter({hasText:'Second disposable story project'}).click();await page.waitForTimeout(120);releaseProject();await page.waitForTimeout(250);
    assert(await page.locator('.project-card.selected').filter({hasText:'Second disposable story project'}).count(),'Late previous project response replaced newer selection');
    await region.getByText('Manual story workflow — structured production unverified',{exact:true}).waitFor();await page.unroute(`${base}/api/projects/${id}`);
    assert.deepEqual(errors,[]);
    console.log('PASS: enrollment, real shared-agent/helper authoring, human exact-version reviews including historical selection under conflicting search, sample and 10 ordered multipart PNGs, honest attempt history, rejected/pending screenplay, 3x8s scenes/nonempty audio, explicit spoken-only casting, dirty edits/delayed scene and project races, deliberate silent package, malformed inputs, no later gates, desktop/mobile/no pageerrors.');

  } finally {if(browser)await browser.close(); if(server.exitCode===null){server.kill("SIGTERM"); await new Promise(r=>server.once("exit",r));} fs.closeSync(log);fs.rmSync(directory,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
