"""Check a strict extension of a previously verified Lean environment."""
import hashlib,json,os,re,shutil,subprocess as sp,sys,threading,time,zipfile
from pathlib import Path
import recover_checks as old
V=Path('.github/scripts/publication/verification').resolve()
SCRIPTS=Path(__file__).resolve().parent
sys.path[:0]=[str(V),str(V.parents[1])]
from verify import digest,read_json,write_json,utc,LEAN_COMMIT,NANODA_COMMIT,require,check_nanoda_output,wait_command
import check_release,exact_replay,resume_proofs as parent
TEMP=Path(os.getenv('RUNNER_TEMP','/tmp'))
TABLE=read_json(SCRIPTS/'ec-chain.json')
FAMILIES=TABLE['families']
LABELS=set(TABLE['receipts'])
UPSTREAM=dict(zip(FAMILIES,[None,*list(FAMILIES)[:-1]]))
REQUEST=os.getenv('GROUP_NAME','')
GROUP='base' if REQUEST in FAMILIES else REQUEST
FAMILY=REQUEST if GROUP=='base' else 'base-5'
NEED=UPSTREAM.get(FAMILY) if GROUP=='base' else FAMILY
DRIVER=SCRIPTS/'ReplayDelta.lean'
ROOTS=TEMP/'common.json'
SEED=TEMP/'previous.json'
ANCESTOR=Path('tmp/ancestor').resolve()
BASE=Path('tmp/base').resolve() if GROUP=='base' else ANCESTOR
HOME=PROOF=Path('tmp/checks').resolve()
STAGES=['build','inventory','selection','export','coverage','nanoda']
LAST='3c07c9da72dff313cbc983a7122ef67ec788f00f'
RECOVERY=53073771270
JOBS={'check-01':164347142643,'check-03':164347142355,'check-04':164347142348}
WF='.github/workflows/continue-kernel.yml'

def original(get):
    require(old.original(get)==old.PINS,'Original build changed')
    path=f'runs/{RECOVERY}'
    r=get(path)
    require(r['id']==RECOVERY and r['run_attempt']==1 and r['head_sha']==LAST and r['head_branch']=='main'
        and r['path']=='.github/workflows/recover-checks.yml' and r['event']=='workflow_dispatch'
        and r['status']=='completed' and r['conclusion'] in ('cancelled','failure','timed_out')
        and r['repository']['full_name']==r['head_repository']['full_name']==old.REPO,'Changed earlier run')
    rows=get(path+'/jobs?per_page=100')
    jobs={j['name']:j for j in rows['jobs']}
    require(len(jobs)==rows['total_count']==5 and jobs['Recover check-02']['conclusion']=='success'
        and jobs['Recover check-02']['id']==164347142119 and jobs['Require complete recovery']['conclusion']=='skipped',
        'Original outcome changed')
    artifacts=get(path+'/artifacts?per_page=100')
    items={a['name']:a for a in artifacts['artifacts']}
    require(len(items)==artifacts['total_count']==4,'Ambiguous evidence')
    for label,jid in JOBS.items():
        j=jobs['Recover '+label]
        require(j['id']==jid and j['head_sha']==LAST and j['run_id']==RECOVERY and j['conclusion']=='cancelled'
            and any(s['name']=='Verify the failed scope without recompiling' and s['conclusion']=='cancelled' for s in j['steps']),
            'Wrong interrupted job')
        require(any('exceeded the maximum execution time of 6h0m0s' in a['message']
                for a in get(f'check-runs/{jid}/annotations?per_page=100') if a['annotation_level']=='failure'),
                'Unknown cancellation')
        a=items[label]
        require([a['id'],a['digest']]==[TABLE['receipts'][label][0],'sha256:'+TABLE['receipts'][label][1]]
                and not a['expired'] and a['workflow_run']['head_sha']==LAST and a['workflow_run']['id']==RECOVERY,
                'Unknown previous proof artifact')

PREVIOUS='a8d24ff788adbae017d4badc697f8b1a0ad3ff1b'
PRIOR_RUN=53112085416
INHERITED={'base-seed','base-math','base-1'}
CHECKPOINT='6c94881b3e4ddb36608c4669e314cb9c431f6c6b1dae5de62d41ff81bf350711'
INVENTORY='f6c9a4977bc6e6f74846375d268fa1e031a5e1d76bd6f4057b969669a0a5557f'

def previous(get):
    path=f'runs/{PRIOR_RUN}'
    r=get(path)
    require(r['id']==PRIOR_RUN and r['run_attempt']==1 and r['head_sha']==PREVIOUS and r['head_branch']=='main'
        and r['path']==WF and r['event']=='workflow_dispatch' and r['status']=='completed' and r['conclusion']=='failure'
        and r['repository']['full_name']==r['head_repository']['full_name']==old.REPO,'Changed kernel attempt')
    rows=get(path+'/jobs?per_page=100')
    jobs={j['name']:j for j in rows['jobs']}
    ids={'base-seed':164468072732,'base-math':164473944877,'base-1':164481322447,'base-2':164503927810}
    require(set(jobs)==set(FAMILIES)|LABELS|{'complete'} and len(jobs)==rows['total_count']==len(rows['jobs'])
        and all(jobs[k]['id']==v for k,v in ids.items()) and all(j['head_sha']==PREVIOUS and j['run_id']==PRIOR_RUN
        and j['conclusion']==('success' if k in INHERITED else 'failure' if k=='base-2' else 'skipped')
        for k,j in jobs.items()),'Changed predecessor results')
    a,=[a for a in get(path+'/artifacts?per_page=100')['artifacts'] if a['name']=='base-1']
    require(a['id']==18395211565 and a['digest']=='sha256:42ae7b5c23cd94429fbf1087af9f415d3db983bb46f19ce59d0e083e7e5a8e1e' and not a['expired']
            and a['workflow_run']['id']==PRIOR_RUN and a['workflow_run']['head_sha']==PREVIOUS,'Unexpected base-1')

INTERRUPTED='18ebf5300428f15afb20dae03cf01c5dd2958077'
INTERRUPTED_RUN=53130777856
CERTIFIED_2='68b0a374004a4d6e3da756fd0137b063ee3d50ac82e01defcf647dafa32d87fa'

def checked_base2(get):
    path=f'runs/{INTERRUPTED_RUN}'
    r=get(path)
    require(r['id']==INTERRUPTED_RUN and r['run_attempt']==1 and r['head_sha']==INTERRUPTED
            and r['path']==WF and r['head_branch']=='main' and r['event']=='workflow_dispatch'
            and r['status']=='completed' and r['conclusion']=='cancelled'
            and r['repository']['full_name']==r['head_repository']['full_name']==old.REPO,'Unexpected timeout')
    rows=get(path+'/jobs?per_page=100')
    jobs={j['name']:j for j in rows['jobs']}
    require(set(jobs)==(set(FAMILIES)-INHERITED)|LABELS|{'complete'}
            and len(jobs)==len(rows['jobs'])==rows['total_count'] and jobs['base-2']['id']==164526577665
            and jobs['base-3']['id']==164583311517 and all(j['head_sha']==INTERRUPTED
            and j['run_id']==INTERRUPTED_RUN and j['run_attempt']==1
            and j['conclusion']=={'base-2':'success','base-3':'cancelled'}.get(k,'skipped')
            for k,j in jobs.items()) and any(s['name']=='Check the next import closure'
            and s['conclusion']=='cancelled' for s in jobs['base-3']['steps']),'Different interruption')
    a,=[a for a in get(path+'/artifacts?per_page=100')['artifacts'] if a['name']=='base-2']
    require(a['id']==18405406697 and a['digest']=='sha256:43c493af3cbf10fc926fecadd002bb9fcae92bfea9749174683fce761a7b9c3a'
            and a['size_in_bytes']==11129660 and not a['expired'] and a['workflow_run']['id']==INTERRUPTED_RUN
            and a['workflow_run']['head_sha']==INTERRUPTED,'Unexpected base-2 artifact')

LOST_HEAD='86fce8ac111a75f70dde5bf2f1e6c39a86376e0d'
LOST_RUN=53199792692
LOST_JOB=164744062589

def verify_transfer_failure(get):
    path=f'runs/{LOST_RUN}'
    r=get(path)
    require(r['id']==LOST_RUN and r['head_sha']==LOST_HEAD and r['run_attempt']==1
            and r['path']==WF and r['head_branch']=='main' and r['event']=='workflow_dispatch'
            and r['repository']['full_name']==r['head_repository']['full_name']==old.REPO
            and r['status']=='completed' and r['conclusion']=='failure','Changed interrupted download')
    rows=get(path+'/jobs?per_page=100')
    jobs={j['name']:j for j in rows['jobs']}
    require(set(jobs)==(set(FAMILIES)-INHERITED-{'base-2'})|LABELS|{'complete'}
            and len(jobs)==len(rows['jobs'])==rows['total_count'] and jobs['base-3']['id']==LOST_JOB
            and all(j['head_sha']==LOST_HEAD and j['run_attempt']==1 and j['run_id']==LOST_RUN and
                j['conclusion']==('failure' if k=='base-3' else 'skipped') for k,j in jobs.items()),
            'A later stage may have already finished')
    steps={s['number']:s for s in jobs['base-3']['steps']}
    require(all(steps[n]['conclusion']=='success' for n in range(1,7))
            and steps[7]['name'].startswith('Run actions/download-artifact@')
            and steps[7]['status']=='in_progress' and steps[7]['conclusion'] is None
            and all(steps[n]['status']=='pending' for n in range(8,13))
            and get(path+'/artifacts?per_page=100')['total_count']==0
            and any(s['annotation_level']=='failure' and 'hosted runner lost communication' in s['message']
                    for s in get(f'check-runs/{LOST_JOB}/annotations?per_page=100')),
            'Not a lost runner during the first download')

def gate():
    e=os.environ
    sha=e['GITHUB_SHA']
    rid=e['GITHUB_RUN_ID']
    def git(*a):return sp.check_output(['git',*a],text=True).strip()
    require(e['GITHUB_REPOSITORY']==old.REPO and e['GITHUB_REF']=='refs/heads/main'
        and e['GITHUB_EVENT_NAME']=='workflow_dispatch' and e['GITHUB_RUN_ATTEMPT']=='1'
        and git('rev-parse','HEAD')==sha and git('rev-parse','HEAD^')==LOST_HEAD and git('rev-parse','HEAD~2')==INTERRUPTED and git('rev-parse','HEAD~3')==PREVIOUS
        and git('rev-parse','HEAD~4')==LAST
        and git('rev-parse','HEAD~5')==old.BUILD and REQUEST not in INHERITED|{'base-2'}
        and GROUP in LABELS|{'base'} and set(JOBS)==LABELS,'Unexpected scope or repository')
    files=[WF]+['.github/scripts/'+n for n in ('ec_chain.py','ec-chain.json','ReplayDelta.lean')]
    require(git('diff','--name-status',LAST,PREVIOUS).splitlines()==['A\t'+n for n in sorted(files)],'Unexpected source change')
    files.remove('.github/scripts/ec-chain.json')
    require(git('diff','--name-status',PREVIOUS,LOST_HEAD).splitlines()==['M\t'+n for n in sorted(files)],'Unexpected repair')
    require(git('diff','--name-status',PREVIOUS,INTERRUPTED).splitlines()==['M\t'+n for n in sorted(files)]
            and git('diff','--name-status',INTERRUPTED,LOST_HEAD).splitlines()==['M\t'+n for n in sorted(files)],
            'Unexpected changes to proof inputs')
    require(git('diff','--name-status',LOST_HEAD,sha).splitlines()==
            ['A\t.github/scripts/ec_bundle.py','M\t.github/scripts/ec_chain.py','M\t'+WF],
            'Unexpected changes to the certified verifier')
    verify_transfer_failure(old.get)
    previous(old.get)
    checked_base2(old.get)
    runs=old.get('workflows/continue-kernel.yml/runs?per_page=100')
    require(len(runs['workflow_runs'])==runs['total_count']==4 and
        {(str(r['id']),r['head_sha']) for r in runs['workflow_runs']}=={(rid,sha),(str(PRIOR_RUN),PREVIOUS),(str(INTERRUPTED_RUN),INTERRUPTED),(str(LOST_RUN),LOST_HEAD)},
        'Unexpected additional dispatch')
    original(old.get)
    write_json(ROOTS,FAMILIES[FAMILY]['roots'])
    if NEED:write_json(SEED,FAMILIES[NEED]['roots'])
    write_json(TEMP/'producer.json',dict(group=GROUP,run=rid,rev=sha,base=str(INTERRUPTED_RUN) if NEED=='base-2' else rid,proof=''))
    if GROUP!='base':
        aid,checksum,_=TABLE['receipts'][GROUP]
        download(f'artifacts/{aid}/zip',checksum,HOME)

def download(path,checksum,dest):
    file=TEMP/('receipt-'+dest.name+'.zip')
    old.get(path,file)
    require(digest(file)==checksum,'Receipt digest mismatch')
    dest.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(file) as z:
        for name in z.namelist():
            require(Path(name).name==name and not name.startswith('.') and name.endswith(('.log','.json')),
                    'Unexpected receipt member')
            with (dest/name).open('xb') as f:f.write(z.read(name))
    file.unlink()

def sealed(path,group,plan,check_paths):
    require(group in LABELS and read_json(path/'replay.json')['passed'] is False
            and read_json(path/'final.json')['passed'] is False,'Wrong unfinished proof')
    scope=read_json(path/'scope.json')
    inputs=read_json(path/'inputs.json')
    require(check_release.digest(scope)==plan['groups'][group] and inputs['moduleManifest']==scope and
        inputs['sourceCommit']==old.BUILD==plan['commit'] and inputs['shard']==group and inputs['phase']=='full',
        'Wrong original scope')
    files=inputs['fileSha256']
    baseline=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    if check_paths:
        require(read_json(Path('tmp/evidence/modules.json'))==inputs['fullModuleManifest'],'Source inventory changed')
        for s,h in files.items():
            p=Path(s)
            if p.is_relative_to(TEMP/'tools'):continue
            require(p.is_file() and digest(p)==h,'Different original input '+s)
    evidence=[]
    for stage in STAGES:
        f=path/(stage+'.json')
        row=read_json(f)
        require(row['stage']==stage and row['status']=='finished' and row['exitCode']==0 and row['passed'] is True and
            row['inputsBeforeSha256']==row['inputsAfterSha256']==baseline,'Incomplete proof stage')
        require([h for k,h in row['artifactSha256'].items() if Path(k).name==stage+'.log']==[digest(path/(stage+'.log'))],
            'Different stage log')
        for k,h in row['artifactSha256'].items():
            item=path/Path(k).name
            if item.is_file():require(digest(item)==h,'Changed retained file')
        evidence.append(dict(stage=stage,passed=True,receipt=str(f),sha256=digest(f)))
    require(read_json(path/'build.json')['command']==['lake','--no-ansi','--rehash','--no-build','--wfail','build',
        *['+'+root for root in scope['roots']]],'Unrecognized cache check')
    cnt=read_json(path/'selection.json')['validation']['safeRootCount']
    coverage=read_json(path/'coverage.json')['validation']
    nano=read_json(path/'nanoda.json')
    exp=read_json(path/'export.json')['artifactSha256']
    config=read_json(path/'nanoda-config.json')
    require(cnt>0 and coverage['selectedRootCount']==cnt==nano['checker']['selectedDeclarations']
        and coverage['completeSafeUnion'] is True and read_json(path/'inventory.json')['validation']['moduleCoverageExact'] is True
        and exp[config['export_file_path']]==nano['checker']['exportSha256'] and nano['checker']['commit']==NANODA_COMMIT
        and config['unpermitted_axiom_hard_error'] and not config['unsafe_permit_all_axioms']
        and set(config['permitted_axioms'])=={'Quot.sound','Classical.choice','propext'}
        and nano['validation']==check_nanoda_output(path/'nanoda.log',cnt) and nano['validation']['strictThreeAxioms'] is True,
        'Unverified NanoDa scope')
    return scope,evidence,cnt,baseline

def finish():
    start=utc()
    plan=read_json(Path('tmp/evidence/plan.json'))
    old.plan_guard(plan)
    scope,stages,cnt,baseline=sealed(HOME,GROUP,plan,True)
    for n in ('replay.log','replay.json','final.json','resources.log'):
        f=HOME/n
        if f.exists():f.rename(HOME/('interrupted-'+n))
    roots=scope['roots']
    who=identity()
    now=attest(roots,'scope-start')
    seed=attest(read_json(ROOTS),'seed-start')
    bound_parent(now,seed)
    common=check_base(seed)
    with (HOME/'interrupted-replay.log').open() as f:
        original=next(json.loads(l) for l in f if l.startswith('{'))
    require(original['loaded_modules']==now['modules'] and original['roots']==roots and
            set(scope['moduleRows'])<=set(now['modules']),'Original import closure differs')
    cmd=['lake','env','lean','-j1','-s65536','-DautoImplicit=false','--run',str(DRIVER),str(ROOTS),*roots]
    log=HOME/'replay.log'
    with log.open('wb') as out:
        clock=time.monotonic()
        proc=sp.Popen(cmd,stdout=out,stderr=sp.STDOUT)
        usage=wait_command(proc,'replay',log,clock)
        require(proc.returncode==0,'Kernel rejected this extension')
    summary=result(log,roots,now,common)
    inventory,_=exact_replay.records(log)
    require(summary['total']==original['constant_count']==TABLE['receipts'][GROUP][2] and
        all(original[k]==inventory[k] for k in ('unsafe_skipped_count','partial_skipped_count','loaded_modules','roots')),
        'Earlier replay inventory changed')
    require(now==attest(roots,'scope-end') and seed==attest(read_json(ROOTS),'seed-end') and
            common==check_base(seed) and identity()==who,'Different replay inputs')
    for stage in stages:require(stage['sha256']==digest(HOME/(stage['stage']+'.json')),'Changed evidence')
    info=dict(officialKernelReplay='PASS',axiomPolicyEnforcedBySeparateInventory=True,counts=summary,
        certificateSha256=digest(BASE/'certificate.json'),verifiedIdentity=who,proofRun=RECOVERY,
        proofArtifact=TABLE['receipts'][GROUP][:2])
    receipt=HOME/'replay.json'
    write_json(receipt,dict(stage='replay',passed=True,status='finished',startedUtc=start,completedUtc=utc(),
        command=cmd,exitCode=0,commandResources=usage,validation=info,artifactSha256={str(log):digest(log)},
        originalInputsSha256=baseline))
    stages.append(dict(stage='replay',passed=True,receipt=str(receipt),sha256=digest(receipt)))
    write_json(HOME/'final.json',dict(passed=True,fullPassed=True,phasePassed=True,phase='full',status='finished',exitCode=0,
        startedUtc=read_json(HOME/'build.json')['startedUtc'],replayStart=start,completedUtc=utc(),sourceCommit=old.BUILD,
        shard=GROUP,requiredStages=STAGES+['replay'],stages=stages,inputsSha256=digest(HOME/'inputs.json'),
        safeSelectedDeclarations=cnt,originalProofRun=RECOVERY))
    check_release.verify_receipt(HOME,GROUP,plan)
    shutil.copy2(BASE/'certificate.json',HOME/'certificate.json')


def identity():
    require(read_json(ROOTS)==FAMILIES[FAMILY]['roots'],'Unexpected common roots')
    source=read_json(TEMP/'producer.json')
    require(source['group']==GROUP and sp.check_output(['git','rev-parse','HEAD'],text=True).strip()==old.BUILD,
            'Wrong restored revision')
    prefix=Path(sp.check_output(['lake','env','lean','--print-prefix'],text=True).strip())
    require(LEAN_COMMIT in sp.check_output(['lake','env','lean','--version'],text=True),'Wrong Lean')
    return dict(revision=source['rev'], source=old.BUILD, plan=parent.PLAN, archive=old.ZIP_SHA,
                driver=digest(DRIVER), worker=digest(Path(__file__)), roots=digest(ROOTS),
                lean=digest(prefix/'bin/lean'),shared={p.name:digest(p) for p in sorted((prefix/'lib/lean').glob('libleanshared*.so'))},
                kernel=digest(prefix/'src/lean/Lean/Replay.lean'))

def attest(roots,label):
    path=TEMP/(label+'.ndjson')
    with path.open('w') as out:
        sp.run(['lake','env','lean','-j1','-s65536','-DautoImplicit=false','--run',str(V/'ReplayKernel.lean'),
                '--attest',label,*roots],stdout=out,check=True)
    row,=exact_replay.records(path)
    require(row['phase']=='artifacts' and row['label']==label,'Wrong import record')
    modules=[x['module'] for x in row['modules']]
    require(set(roots)<=set(modules),'Missing imports')
    hashes=exact_replay.snapshot(row)
    return {'modules':modules,'hashes':hashes}

def result(path,roots,objects,base=None):
    inventory,finish=exact_replay.records(path)
    require(inventory['phase']=='inventory' and inventory['roots']==roots and
            inventory['loaded_modules']==objects['modules'] and finish['phase']=='replay' and
            finish['kernel']=='official Lean 4.37.0' and finish['result']=='PASS','Wrong replay scope')
    n=inventory['constant_count']
    inherited=base['total'] if base else 0
    safe=base['checkedSafe']+base['reusedSafe'] if base else 0
    variants=finish['variants']
    require(type(variants) is int and 0<=variants<=safe and
            n==finish['total'] and finish['reused']==inherited-variants and finish['reusedSafe']==safe-variants and
            finish['checkedSafe']>variants and n==finish['checkedSafe']+safe-variants+
            inventory['unsafe_skipped_count']+inventory['partial_skipped_count'],'Incomplete replay')
    seen=inherited
    markers=[]; changed=[]; alpha=[]
    for line in path.read_text().splitlines():
        if line.startswith('REPLAY_BATCH '):
            match=re.fullmatch(r'REPLAY_BATCH [0-9]+-[0-9]+ last=.+ checked=(\d+)/(\d+) next=(\d+)',line)
            require(match and int(match[1])==seen and int(match[2])==n and int(match[3])>0,'Missing batch')
            seen+=int(match[3])
        elif line.startswith('REPLAY_ALPHA '): alpha.append(line.replace('REPLAY_ALPHA ','REPLAY_VARIANT ',1))
        elif line.startswith('REPLAY_VARIANT '): changed.append(line)
        elif line.startswith('REPLAY_COMPLETE '): markers.append(line)
    require(len(alpha)==len(set(alpha)) and set(alpha)<=set(changed),'Missing alpha variant body')
    if roots==FAMILIES['base-2']['roots']:
        require(hashlib.sha256(json.dumps(inventory,sort_keys=True).encode()).hexdigest()==INVENTORY,
                'Different base-2 inventory')
    require(len(changed)==len(set(changed))==variants,'Missing variant proof')
    require(seen==n and markers==[f'REPLAY_COMPLETE {n}/{n}'],'Missing completion')
    return finish

def bound_parent(child,parent_objects):
    require(set(parent_objects['modules'])<=set(child['modules']) and
            all(child['hashes'].get(k)==v for k,v in parent_objects['hashes'].items()),
            'Parent objects differ from this scope')

def lineage(path,label,who,producer):
    if label in INHERITED:
        require(producer==str(PRIOR_RUN) and (label!='base-1' or digest(path/'certificate.json')==CHECKPOINT),
                'Changed inherited certificate')
        who=dict(who,revision=PREVIOUS,driver='e9192604cfecd208ec569a351b14d2bfefe4fa24451ba0f9e2e50e0fc4567acc',
                 worker='b7450564c4b942085e3be75f64aeeb3ce76babc11e701a86b284da2de0e6ffb4')
    elif label=='base-2':
        require(producer==str(INTERRUPTED_RUN) and digest(path/'certificate.json')==CERTIFIED_2,
                'Changed base-2 certificate')
        who=dict(who,revision=INTERRUPTED,driver='a23003226a8418adc7afd5940b722b5bc5e7e9d1213cd68829d278e97285cbdb',
                 worker='571eaf1d619aa9dc74cd39fe322cb8b221bef2fd2e4843f05f19fd96c59af2d4')
    else:
        require(producer==read_json(TEMP/'producer.json')['run'],'Unexpected producer')
    cert=read_json(path/'certificate.json')
    roots=FAMILIES[label]['roots']
    key=hashlib.sha256((json.dumps(roots,ensure_ascii=False,indent=2)+'\n').encode()).hexdigest()
    require(cert['family']==label and cert['identity']==dict(who,roots=key) and
            cert['producer']==producer and cert['log']==digest(path/'kernel.log') and
            len(cert['objects']['modules'])==len(cert['objects']['hashes'])>0,
            'Invalid common kernel checkpoint')
    lower=UPSTREAM[label]
    prior=None
    if lower:
        nested=path/'previous'
        require(cert['previousHash']==digest(nested/'certificate.json') and cert['previousRun'],
                'Missing previous common proof')
        prior=lineage(nested,lower,who,cert['previousRun'])
        bound_parent(cert['objects'],prior['objects'])
    else:
        require(not cert['previousHash'] and not cert['previousRun'],'Unexpected initial checkpoint')
    require(cert['summary']==result(path/'kernel.log',roots,cert['objects'],prior['summary'] if prior else None),
            'Common replay coverage changed')
    return cert

def thrashing(samples):
    if len(samples)<21:return False
    rows=samples[-21:]
    marker=rows[-1]['progress']
    if not marker.startswith('REPLAY_BATCH '):return False
    for row in rows:
        pressure=re.search(r'full avg10=([0-9.]+)',row['pressure'])
        if row['phase']!='base' or row['progress']!=marker or row['swap'] < 22*1024**3 or not pressure:
            return False
        if float(pressure[1])<20:return False
    from datetime import datetime
    delta=[(datetime.fromisoformat(b['utc'])-datetime.fromisoformat(a['utc'])).total_seconds()
           for a,b in zip(rows,rows[1:])]
    return min(delta)>=44 and max(delta)<90 and sum(delta)>=900

def checked_base_process(command,stream):
    import json, signal, os
    with sp.Popen(command,stdout=stream,start_new_session=True) as proc:
        try:
            while True:
                try:
                    rc=proc.wait(timeout=45)
                    if rc:raise sp.CalledProcessError(rc,command)
                    return
                except sp.TimeoutExpired:pass
                records=Path('tmp/measurements.log').read_text().splitlines()
                if len(records)<21:continue
                try:samples=[json.loads(s) for s in records[-21:]]
                except json.JSONDecodeError:continue
                if thrashing(samples) and proc.poll() is None:
                    raise RuntimeError('No completed replay batch for 15 minutes under sustained swap pressure: '+str(samples[-1]))
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=15)
                except sp.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait()


def certify():
    BASE.mkdir(parents=True)
    roots=read_json(ROOTS)
    who=identity()
    state=read_json(TEMP/'producer.json')
    prior=None
    arg='--fresh'
    if NEED:
        require(read_json(SEED)==FAMILIES[NEED]['roots'],'Different imported scope')
        prior=lineage(ANCESTOR,NEED,who,state['base'])
        require(prior['objects']==attest(read_json(SEED),'seed-before'),'Different common objects')
        arg=str(SEED)
    before=attest(roots,'common-before')
    if prior:bound_parent(before,prior['objects'])
    log=BASE/'kernel.log'
    with log.open('x') as stream:
        checked_base_process(['lake','env','lean','-j1','-s65536','-DautoImplicit=false','--run',
                str(DRIVER),arg,*roots],stream)
    summary=result(log,roots,before,prior['summary'] if prior else None)
    require(before==attest(roots,'common-after') and who==identity(),'Base inputs changed')
    if prior:
        require(prior==lineage(ANCESTOR,NEED,who,state['base']) and
                prior['objects']==attest(read_json(SEED),'seed-after'),'Parent proof changed')
        shutil.copytree(ANCESTOR,BASE/'previous')
    write_json(BASE/'certificate.json',dict(identity=who,objects=before,summary=summary,log=digest(log),
             producer=state['run'],family=FAMILY,previousRun=state['base'],
             previousHash=digest(ANCESTOR/'certificate.json') if prior else ''))
    lineage(BASE,FAMILY,who,state['run'])
    print('Verified common closure',FAMILY,summary,flush=True)

def check_base(now):
    cert=lineage(BASE,FAMILY,identity(),read_json(TEMP/'producer.json')['base'])
    require(cert['objects']==now,'Unverified or different common closure')
    return cert['summary']

def sample(mode):
    parent.OUTPUT=PROOF
    parent.snapshot()
    log=(BASE/'kernel.log' if mode=='base' else PROOF/'replay.log')
    progress=''
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-16384))
            marks=[s for s in f.read().decode(errors='replace').splitlines() if s.startswith('REPLAY_')]
            if marks:progress=marks[-1][:240]
    cg=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().strip().split('::')[1].lstrip('/')
    row=dict(phase=mode,utc=utc(),progress=progress,cpuUsec=int((cg/'cpu.stat').read_text().split()[1]),
             rssAndCache=int((cg/'memory.current').read_text()),swap=int((cg/'memory.swap.current').read_text()),
             available=shutil.disk_usage(TEMP).free,pressure=(cg/'memory.pressure').read_text().splitlines()[-1])
    with Path('tmp/measurements.log').open('a') as f: print(json.dumps(row),file=f)
    print('RESOURCE',row,flush=True)

def execute(mode):
    require(mode in ('base','proof','replay') and (mode=='base')==(GROUP=='base'),'Unexpected mode')
    state=read_json(TEMP/'producer.json')
    require(not state['proof'] or mode=='replay','Do not duplicate earlier proof stages')
    stop=threading.Event()
    def observe():
        while not stop.wait(45): sample(mode)
    sample(mode)
    thread=threading.Thread(target=observe,daemon=True)
    thread.start()
    try:
        {'base':certify,'replay':finish}[mode]()
    finally:
        stop.set()
        thread.join()
        sample(mode)
    rows=[json.loads(s) for s in Path('tmp/resources.log').read_text().splitlines()]
    for row in rows:
        events=row['memory.events'].split()
        values=dict(zip(events[::2],events[1::2]))
        require(int(row['memory.max'])>int(row['memory.high'])>0 and row['SwapTotal']>=8192*1024**2
                and values['oom_kill']==values['oom']=='0','Verifier resource failure')
    where={'base':BASE,'proof':PROOF,'replay':HOME}[mode]
    for name in ('resources.log','measurements.log'):
        shutil.copy2(Path('tmp')/name,where/name)

def isolated(mode):
    """Reserve memory for the hosted runner and keep diagnostics outside the verifier."""
    require(os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted' and GROUP in LABELS|{'base'},
            'Expected a hosted runner and a valid group')
    total = int(Path('/proc/meminfo').read_text().splitlines()[0].split()[1]) * 1024
    cmd = [sys.executable, str(Path(__file__).resolve()), 'run', mode]
    print('Free disk before verifier',shutil.disk_usage(TEMP).free,flush=True)
    # Limit the unprivileged verifier separately so the runner can report failures.
    if old.isolation_available():
        high = total * 78 // 100
        hard = total - 2 * 1024**3
        require(hard > high, 'Insufficient runner memory')
        unit = 'proof-' + GROUP + '-' + mode
        options = ['sudo', 'systemd-run', '--quiet', '--wait', '--pipe', '--collect',
                   '--uid=' + str(os.getuid()), '--gid=' + str(os.getgid()),
                   '--working-directory=' + str(Path.cwd()), '-p', 'MemoryAccounting=yes',
                   '-p', 'LimitSTACK=67108864', '-p', 'Nice=5']
        env = {k: os.environ[k] for k in ('PATH', 'HOME', 'USER', 'RUNNER_TEMP', 'GROUP_NAME',
               'LANG', 'ELAN_HOME', 'MATHLIB_CACHE_DIR', 'PYTHONDONTWRITEBYTECODE',
               'RUST_BACKTRACE', 'LEAN_NUM_THREADS', 'GITHUB_WORKSPACE') if k in os.environ}
        options += ['--setenv=' + key + '=' + value for key, value in env.items()]
        probe = ('cg=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup); '
                     'test "$(cat "$cg/memory.high")" = "$1" && test "$(cat "$cg/memory.max")" = "$2"')
        page = os.sysconf('SC_PAGE_SIZE')
        high -= high % page
        hard -= hard % page
        options.extend(['-p', 'MemoryHigh=' + str(high), '-p', 'MemoryMax=' + str(hard)])
        if sp.run([*options, '/bin/sh', '-ec', probe, 'probe', str(high), str(hard)]).returncode == 0:
            print('Isolated verifier; memory.high', high, 'memory.max', hard, flush=True)
            rc = sp.run([*options, '--unit=' + unit, *cmd]).returncode
            sp.run(['sudo', 'journalctl', '--no-pager', '-u', unit + '.service', '-n', '15'])
            return rc
    raise RuntimeError('Hosted verifier memory isolation unavailable')

def reserve():
    require(os.environ['RUNNER_ENVIRONMENT']=='github-hosted' and GROUP in LABELS|{'base'},'Expected hosted verifier')
    def swap():
        return int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines()
                        if s.startswith('SwapTotal:')))//1024
    before=swap()
    size=min(24576-before,shutil.disk_usage(TEMP).free//1024**2-10240)
    if size>=1024:
        path=TEMP/'proof.swap'
        require(not path.exists() and not path.is_symlink(),'Unexpected swap file')
        for cmd in (['install','-m','600','/dev/null'],['fallocate','-l',f'{size}M'],['mkswap'],['swapon']):
            sp.run(['sudo',*cmd,str(path)],check=True)
    print('Swap MiB before and after:',before,swap(),flush=True)
    require(swap()>=8192,'Too little swap for NanoDa on this runner')



if __name__=='__main__':
    if sys.argv[1:]==['gate']:gate()
    elif sys.argv[1:]==['reuse02']:
        require(old.original(old.get)==old.PINS,'Invalid producer')
        aid,sha,_=old.RECEIPT_02
        download(f'artifacts/{aid}/zip',sha,Path('tmp/receipts/check-02'))
    elif sys.argv[1:]==['isolate']:
        reserve()
        sys.exit(isolated('base' if GROUP=='base' else 'replay'))
    elif len(sys.argv)==3 and sys.argv[1]=='run' and sys.argv[2] in ('base','replay'):
        execute(sys.argv[2])
    else:raise SystemExit('Unexpected command')
