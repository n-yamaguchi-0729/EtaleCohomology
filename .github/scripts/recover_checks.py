"""Verify cached objects on a hosted runner. Never compile the library here."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import threading
import time
import urllib.request
import zipfile

# BEGIN shared validation
REPO = 'n-yamaguchi-0729/EtaleCohomology'
BUILD = '4db3b059a9aecd858f0888156d2d8af5d05c016c'
RUN = 52884385951
OBJECTS = 18307477686
ZIP_SHA = 'acf01ef168397fd0160bb0c296a4101c92a587b9e8d54cb576583b9446c56491'
OBJECT_SHA = 'bd3419528617a6e17150fe9223b46f1f37f33af8500fbf2adee9ad8405969f13'
OBJECT_BYTES = 7235749619
PLAN = '6bf1b21cc0c1548407bd4eb4857184b9bd460e42b251bb6c7663f9a39fb85e0a'
INVENTORY = [18296453099, '61ea7afcc5d777c26bc3a1ef5a38b3d3acd478869c3b08054e9d2f04b4ad5d72', 110868]
RECEIPT_02 = [18325389264, 'f03214ab4abdd9cffde5504f1d1d6b1858d0cafed2c88e8a2de57f16c98f7ca7', 347831]
JOB_IDS = {'check-01': 164063390947, 'check-02': 164063393216,
           'check-03': 164063391060, 'check-04': 164063390892}
SHARDS = set(JOB_IDS)
PREFIX = 'verify / Full verification '
GATE = 'verify / Require coverage for the exact commit'


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def plan_guard(plan):
    data = dict(plan)
    require(data.pop('commit') == BUILD and data['fileCount'] == 1563
            and set(data['groups']) == SHARDS, 'Wrong scope')
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(fingerprint == PLAN, 'Changed source, manifest, roots or scope')


def original(get):
    """Return only authenticated, closed outcomes for this exact public build."""
    base = f'runs/{RUN}'
    run = get(base)
    require(run['status'] == 'completed' and run['conclusion'] == 'failure',
            'Wait for check-04 and the final coverage gate to finish')
    require(run['id'] == RUN and run['workflow_id'] == 474350778 and run['run_attempt'] == 2
            and run['head_branch'] == 'main' and run['head_sha'] == BUILD
            and run['event'] == 'workflow_dispatch' and run['name'] == 'Continue from checkpoint'
            and run['path'] == '.github/workflows/resume-proofs.yml'
            and all(run[k]['full_name'] == REPO and run[k]['id'] == 1517782338 and not run[k]['private']
                    for k in ('repository','head_repository')), 'Unexpected original run')
    rows = get(base + '/jobs?per_page=100')
    jobs = {j['name']: j for j in rows['jobs']}
    require(len(jobs) == rows['total_count'] == len(rows['jobs']) == 7
            and set(jobs) == {PREFIX+k for k in SHARDS} | {'verify / audit','verify / build',GATE}
            and all(j['run_id']==RUN and j['head_sha']==BUILD and j['run_attempt']==2 and j['status']=='completed'
                    for j in jobs.values()), 'Incomplete or changed job list')
    for kind, jid, step in [('audit',164063391210,'Validate the pinned exporter and both kernels before the full build'),
                            ('build',164063392571,'Build all sources and recheck their traces')]:
        job = jobs['verify / '+kind]
        steps = {s['name']:s['conclusion'] for s in job['steps']}
        require(job['id']==jid and job['conclusion']=='success' and steps[step]=='success'
                and (kind!='build' or steps['Bundle the checked build']=='success'), 'Missing original '+kind)
    gate = jobs[GATE]
    require(gate['conclusion']=='failure' and any(s['name']=='Reject failed, skipped or interrupted checks'
            and s['conclusion']=='failure' for s in gate['steps']), 'Unexpected final gate')
    rows = get(base + '/artifacts?per_page=100')
    items = {a['name']: a for a in rows['artifacts']}
    require(len(items)==rows['total_count']==len(rows['artifacts'])
            and not any(n.startswith('verified-') for n in items), 'Unexpected or duplicate evidence')

    def artifact(name):
        item = items[name]
        source = item['workflow_run']
        require(source['id']==RUN and source['head_sha']==BUILD and source['head_branch']=='main'
                and not item['expired'] and re.fullmatch('sha256:[0-9a-f]{64}',item['digest'])
                and type(item['id']) is int and item['id'] > 0, 'Unavailable artifact '+name)
        return [item['id'],item['digest'][7:],item['size_in_bytes']]

    require(artifact('lean-objects') == [OBJECTS,ZIP_SHA,7235750105]
            and artifact('source-inventory')==INVENTORY and artifact('check-02')==RECEIPT_02,
            'Build, inventory or successful receipt changed')
    pins = dict(gate=gate['id'],failed={},passed={})
    for label,jid in JOB_IDS.items():
        job = jobs[PREFIX+label]
        steps = {s['name']:s for s in job['steps']}
        check = steps['Require strict inventory, export coverage, NanoDa and official Lean replay']
        require(job['id']==jid and check['number']==8 and check['started_at']
                and steps['Check archive and recover the full build']['conclusion']=='success',
                'Wrong execution step '+label)
        result = job['conclusion']
        if result=='success':
            require(check['conclusion']=='success' and label in ('check-02','check-04'),
                    'Unexpected success or missing proof '+label)
            pins['passed'][label] = artifact(label)
            continue
        require(label!='check-02' and result in ('failure','timed_out') and label not in items
                and check['conclusion'] in ('failure','cancelled','timed_out',None),
                'Ambiguous failure or existing proof for '+label)
        notes = get(f'check-runs/{jid}/annotations?per_page=100')
        msgs = [n['message'] for n in notes if n['annotation_level']=='failure']
        lost = any(m.startswith('The hosted runner lost communication with the server.') for m in msgs)
        terminated = 'Process completed with exit code 143.' in msgs
        timed = result=='timed_out' and any('maximum execution time' in m for m in msgs)
        require((label=='check-01' and terminated) or (label=='check-03' and terminated)
                or (label=='check-04' and (lost or terminated or timed)), 'Not an established interruption '+label)
        pins['failed'][label] = [result,check['conclusion'],hashlib.sha256(json.dumps(msgs).encode()).hexdigest()]
    require(set(pins['passed']) | set(pins['failed']) == SHARDS and 'check-02' in pins['passed']
            and {'check-01','check-03'} <= set(pins['failed']), 'Unexpected recovery set')
    return pins

PINS = {'gate': 164191320291, 'failed': {'check-01': ['failure', 'failure', '61d1054581a4b6f0b71d2e9bdad90829eb74a618fa62bb87af0c7208f0a0219b'], 'check-03': ['failure', 'failure', '61d1054581a4b6f0b71d2e9bdad90829eb74a618fa62bb87af0c7208f0a0219b'], 'check-04': ['failure', 'failure', '61d1054581a4b6f0b71d2e9bdad90829eb74a618fa62bb87af0c7208f0a0219b']}, 'passed': {'check-02': [18325389264, 'f03214ab4abdd9cffde5504f1d1d6b1858d0cafed2c88e8a2de57f16c98f7ca7', 347831]}}
V = Path('.github/scripts/publication/verification')
TEMP = Path(os.getenv('RUNNER_TEMP', '/tmp'))
OUTPUT = Path('tmp/checks')
SHARD = os.getenv('GROUP_NAME', '')
def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def get(path, file=None):
    url = 'https://api.github.com/repos/' + REPO + ('/' if path.startswith('check-runs/') else '/actions/') + path
    for i in range(4):
        request = urllib.request.Request(url, headers={'User-Agent': 'Etale-proof-recovery'})
        request.add_unredirected_header('Authorization', 'Bearer ' + os.environ['GH_TOKEN'])
        try:
            with urllib.request.urlopen(request, timeout=150) as response:
                if file is None:
                    return json.load(response)
                with file.open('wb') as dest:
                    shutil.copyfileobj(response, dest, 4 * 1024 * 1024)
                return
        except OSError:
            if i == 3:
                raise
            time.sleep(3 * (i + 1))


def verifier_processes(proc=Path('/proc')):
    # Never log command arguments or environment. Inspect only descendant Lean processes.
    found = []
    seen = set()
    queue = [os.getpid()]
    ticks = os.sysconf('SC_CLK_TCK')
    while queue:
        pid = queue.pop()
        if pid in seen:
            continue
        seen.add(pid)
        path = proc / str(pid)
        try:
            for children in path.glob('task/*/children'):
                queue.extend(map(int, children.read_text().split()))
            if (path / 'comm').read_text().strip() != 'lean':
                continue
            fields = (path / 'stat').read_text().rsplit(')', 1)[1].split()
            sample = dict(pid=pid, startTick=int(fields[19]), state=fields[0],
                          cpuSeconds=round((int(fields[11]) + int(fields[12])) / ticks, 2),
                          majorFaults=int(fields[9]))
            for line in (path / 'status').read_text().splitlines():
                if line.startswith(('VmRSS:', 'VmSwap:')):
                    sample[line.split(':')[0] + 'KiB'] = int(line.split()[1])
            found.append(sample)
        except (OSError, IndexError, ValueError):
            continue
    return found


def last_batch(path):
    try:
        with path.open('rb') as log:
            log.seek(max(0, path.stat().st_size - 8192))
            for row in reversed(log.read().splitlines()):
                if row.startswith(b'REPLAY_BATCH ') or row.startswith(b'REPLAY_COMPLETE '):
                    return row[:500].decode('utf8', 'replace')
    except OSError:
        pass
    return None


def extra_swap_gib(free_bytes, swap_bytes):
    # The compiler objects and checker tools are already unpacked. Keep room for export and logs.
    unit = 1024**3
    return max(0, min(40 - (swap_bytes + unit - 1) // unit, free_bytes // unit - 9))


def extend_swap():
    require(os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted' and SHARD in PINS['failed'],
            'Unexpected verifier')
    def swap_bytes():
        return next(int(line.split()[1]) * 1024 for line in Path('/proc/meminfo').read_text().splitlines()
                    if line.startswith('SwapTotal:'))
    free = shutil.disk_usage(TEMP).free
    before = swap_bytes()
    amount = extra_swap_gib(free, before)
    print('Available bytes before replay setup:', free, 'swap bytes:', before, 'adding GiB:', amount, flush=True)
    if amount:
        path = TEMP / 'replay-extra.swap'
        require(not path.exists() and not path.is_symlink(), 'Unexpected swap file')
        for command in (['install', '-m', '600', '/dev/null'], ['fallocate', '-l', f'{amount}G'],
                        ['mkswap'], ['swapon']):
            sp.run(['sudo', *command, str(path)], check=True)
        require(swap_bytes() >= before + amount * 1024**3 - 1024**2, 'Swap increment not active')
    print('Active swap bytes:', swap_bytes(), 'remaining disk bytes:', shutil.disk_usage(TEMP).free, flush=True)


def require_first_dispatch():
    sha = os.environ['GITHUB_SHA']
    require(os.environ['GITHUB_RUN_ATTEMPT'] == '1'
            and os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch'
            and re.fullmatch(r'[a-f0-9]{40}', sha), 'Manual first attempt on main required')
    rows = get(f'workflows/recover-checks.yml/runs?head_sha={sha}&per_page=100')
    runs = rows['workflow_runs']
    require(len(runs) == rows['total_count'] == 1
            and all(r['head_sha'] == sha and r['head_branch'] == 'main' and
                    r['path'] == '.github/workflows/recover-checks.yml' and
                    r['head_repository']['full_name'] == REPO for r in runs)
            and min(r['id'] for r in runs) == int(os.environ['GITHUB_RUN_ID']),
            'Missing or duplicate dispatch for this recovery commit')


def select():
    require(os.environ['GITHUB_REPOSITORY'] == REPO and os.environ['GITHUB_REF'] == 'refs/heads/main'
            and SHARD in SHARDS, 'Invalid recovery target')
    require(sp.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == BUILD,
            'Wrong checkout for the saved build')
    require_first_dispatch()
    plan_guard(json.loads(Path('tmp/evidence/plan.json').read_bytes()))
    require(original(get) == PINS, 'Original outcomes or artifacts changed')
    source_run, source_sha = RUN, BUILD
    job = {'id': JOB_IDS[SHARD]}
    reuse = SHARD in PINS['passed']
    require(reuse != (SHARD in PINS['failed']), 'Invalid proof selection')
    label = SHARD if reuse else 'lean-objects'
    rows = get(f'runs/{source_run}/artifacts?name={label}&per_page=100')
    matches = [a for a in rows['artifacts'] if a['name'] == label and not a['expired']]
    require(len(matches) == 1, 'Missing or ambiguous evidence')
    item = matches[0]
    require(item['workflow_run']['head_sha'] == source_sha and item['workflow_run']['id'] == source_run,
            'Artifact not from the pinned build')
    if reuse:
        artifact_id, checksum, size = PINS['passed'][SHARD]
        require(size == item['size_in_bytes'], 'Receipt length changed')
        require(item['id'] == artifact_id and item['digest'] == 'sha256:' + checksum,
                'Receipt differs from the pinned successful artifact')
    else:
        require(item['id'] == OBJECTS and item['digest'] == 'sha256:' + ZIP_SHA, 'Wrong build artifact')
    if not reuse:
        require(item['size_in_bytes'] == 7235750105 and shutil.disk_usage(TEMP).free > 2*OBJECT_BYTES + 2*1024**3,
                'Insufficient space for the pinned ZIP and archive')
    archive = TEMP / 'original.zip'
    get(f"artifacts/{item['id']}/zip", archive)
    require('sha256:' + digest(archive) == item['digest'], 'GitHub artifact checksum mismatch')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if reuse:
            require(len(names) == len(set(names)) and 'final.json' in names, 'Invalid receipt layout')
            OUTPUT.mkdir(parents=True)
            for name in names:
                require(re.fullmatch(r'[A-Za-z0-9_.-]+\.(json|log)', name), 'Unexpected receipt path')
                with z.open(name) as f, (OUTPUT / name).open('xb') as out:
                    shutil.copyfileobj(f, out)
            sys.path.insert(0, str(V.resolve()))
            from check_release import verify_receipt
            verify_receipt(OUTPUT, SHARD, json.loads(Path('tmp/evidence/plan.json').read_bytes()))
        else:
            require(sorted(names) == ['objects.sha256', 'objects.tar.zst'], 'Unexpected archive')
            obj = TEMP / 'objects.tar.zst'
            require(z.getinfo(obj.name).file_size == OBJECT_BYTES
                    and z.read('objects.sha256').decode().split() == [OBJECT_SHA,obj.name],
                    'Cached object length or recorded digest changed')
            with z.open(obj.name) as f, obj.open('xb') as out:
                shutil.copyfileobj(f, out, 4 * 1024 * 1024)
            require(digest(obj) == OBJECT_SHA, 'Build content mismatch')
    archive.unlink()
    print('Reusing checked receipt' if reuse else 'Recovering interrupted check from cached objects',
          SHARD, 'original job', job['id'], 'artifact', item['id'], flush=True)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        print('verify=' + ('false' if reuse else 'true'), file=f)


def snapshot():
    values = {row.split(':')[0]: int(row.split()[1]) * 1024
              for row in Path('/proc/meminfo').read_text().splitlines()
              if row.startswith(('MemAvailable:', 'SwapFree:', 'SwapTotal:'))}
    directory = Path('/sys/fs/cgroup')
    for line in Path('/proc/self/cgroup').read_text().splitlines():
        if line.startswith('0::') and (directory / line[3:].lstrip('/')).is_dir():
            directory = directory / line[3:].lstrip('/')
            break
    for key in ['memory.current', 'memory.high', 'memory.max', 'memory.peak',
                'memory.swap.current', 'memory.events', 'memory.pressure', 'cpu.stat']:
        path = directory / key
        if path.is_file():
            values[key] = path.read_text().strip().replace('\n', ' ')
    values['replayBatch'] = last_batch(OUTPUT / 'replay.log')
    values['lean'] = verifier_processes()
    values['diskFreeBytes'] = shutil.disk_usage(TEMP).free
    values['diskFreeInodes'] = os.statvfs(TEMP).f_favail
    values['utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    values['stage'] = next((k for k in ['replay', 'nanoda', 'coverage', 'export', 'selection',
                                         'inventory', 'build'] if (OUTPUT / (k + '.json')).exists()), 'init')
    print('Runner resources:', json.dumps(values), flush=True)
    with Path('tmp/resources.log').open('a') as f:
        print(json.dumps(values), file=f)


def no_build(command):
    require(command[:5] == ['lake', '--no-ansi', '--rehash', '--wfail', 'build']
            and len(command) > 5 and all(x.startswith('+') for x in command[5:]),
            'Unexpected Lake invocation')
    return [*command[:3], '--no-build', *command[3:]]


SOURCE_REPLAY = 'd3f583e9297dd099c8950123d35a29757ff1b28e804504ec1777453690e482c2'
ORDERED_SHA = 'beb1324655341982ac1adcf26afcd62e8985d07ba8a3bead43c82a69650aff07'
ORDERED_REPLAY = r'''      -- Certify the entire private dependency closure before projecting the
      -- exported interface. Recheck all five original bodies in that interface.
      -- Then use only the exact verified constants as the seed for the rest.
      let focus := "Nyll.ClassFieldTheory.LubinTate.FiniteLevel.ParameterCongruence".toName
      let divisor := "Nyll.ClassFieldTheory.LubinTate.FiniteLevel.DivisionPolynomial".toName
      let active := env.header.moduleNames.contains focus
      let seed ← if active then importModules #[{module := focus}] {} (trustLevel := 0)
                 else pure replayEnv
      let seedNames := seed.header.moduleNames
      let names := seedNames ++ env.header.moduleNames
      let mut groups : Array (Array Name) := Array.replicate names.size #[]
      for (n, _) in env.constants.map₁ do
        let some origin := env.getModuleIdxFor? n
          | throw <| IO.userError s!"No origin for imported declaration {n}"
        let slot := match seed.getModuleIdxFor? n with
          | some idx => idx.toNat
          | none => seedNames.size + origin.toNat
        unless slot < names.size do throw <| IO.userError s!"Invalid origin for {n}"
        groups := groups.modify slot (fun xs => xs.push n)
      -- Lean resolves repeated equational theorems in import order. Check
      -- both proofs in separate environments without their names preloaded.
      let mut variants : Std.HashMap Name ConstantInfo := {}
      if active then
        unless seedNames.back? == some focus do throw <| IO.userError "Unexpected module order"
        for (n, sub) in seed.constants.map₁ do
          let some info := env.constants.map₁[n]?
            | throw <| IO.userError s!"Unexpected seedNames constant {n}"
          if info == sub && info.value? true == sub.value? true then continue
          let .thmInfo x := info
            | throw <| IO.userError s!"Changed root declaration kind {n}"
          let .thmInfo y := sub
            | throw <| IO.userError s!"Changed dependency declaration kind {n}"
          unless x.name == n && y.name == n && x.type == y.type &&
              x.levelParams == y.levelParams && x.all == y.all &&
              !info.isUnsafe && !sub.isUnsafe && !info.isPartial && !sub.isPartial &&
              (seed.getModuleIdxFor? n).map (·.toNat) != some (seedNames.size - 1) do
            throw <| IO.userError s!"Mismatched theorem signature or focus proof {n}"
          variants := variants.insert n sub
      if !variants.isEmpty then
        -- Verify every divergent original body with its own dependency
        -- closure before checking the other body in the focus import.
        let mut stack := #["String.ofList".toName, "Char.ofNat".toName, "Eq".toName]
        for (n, _) in variants do stack := stack.push n
        let mut inputs : Std.HashMap Name ConstantInfo := {}
        while !stack.isEmpty do
          let n := stack.back!
          stack := stack.pop
          if inputs.contains n then continue
          let some info := env.constants.map₁[n]?
            | throw <| IO.userError s!"Missing root dependency {n}"
          unless info.name == n do throw <| IO.userError s!"Wrong dependency key {n}"
          inputs := inputs.insert n info
          if !info.isUnsafe && !info.isPartial then
            for dep in info.getUsedConstantsAsSet do
              if !inputs.contains dep then stack := stack.push dep
            if let .inductInfo val := info then
              for dep in val.all do stack := stack.push dep
        IO.println s!"REPLAY_VARIANTS BEGIN count={variants.size} closure={inputs.size}"
        (← IO.getStdout).flush
        let initial ← mkEmptyEnvironment (trustLevel := 0)
        for (n, _) in variants do
          unless (initial.toKernelEnv.find? n).isNone do
            throw <| IO.userError s!"Preloaded root theorem {n}"
        let rootChecked ← Lean.Kernel.Environment.replay inputs initial.toKernelEnv
        for (n, _) in variants do
          let some original := inputs[n]? | throw <| IO.userError s!"Missing original {n}"
          let some (.thmInfo actual) := rootChecked.find? n
            | throw <| IO.userError s!"Missing replayed root theorem {n}"
          unless original == ConstantInfo.thmInfo actual && original.value? true == some actual.value do
            throw <| IO.userError s!"Changed root proof {n}"
          IO.println s!"REPLAY_VARIANTS ROOT {n}"
        (← IO.getStdout).flush
      let mut alternateCount := 0
      let mut didProject := false
      let mut checked := replayEnv.toKernelEnv
      let mut count := 0
      let mut seen : Std.HashSet Name := {}
      let mut todo := #["String.ofList".toName, "Char.ofNat".toName, "Eq".toName]
      let mut pending : Std.HashMap Name ConstantInfo := {}
      let mut start := 0
      for i in [:names.size] do
        todo := todo ++ groups[i]!
        while !todo.isEmpty do
          let n := todo.back!
          todo := todo.pop
          if seen.contains n then continue
          let some original := env.constants.map₁[n]? | continue
          -- The root variant already passed in isolation above.
          let info := variants[n]?.getD original
          if n != info.name then
            throw <| IO.userError s!"Inconsistent entry {n}"
          seen := seen.insert n
          pending := pending.insert n info
          if !info.isUnsafe && !info.isPartial then
            for dep in info.getUsedConstantsAsSet do
              if !seen.contains dep then todo := todo.push dep
            if let .inductInfo val := info then
              for dep in val.all do todo := todo.push dep
        if i + 1 == names.size || pending.size >= 12000 ||
            (names[i]!.getRoot == "Nyll".toName && !pending.isEmpty) then
          if !pending.isEmpty then
            IO.println s!"REPLAY_BATCH {start}-{i} last={names[i]!} checked={count}/{env.constants.map₁.size} next={pending.size}"
            (← IO.getStdout).flush
            if active && i + 1 == seedNames.size then
              unless count + pending.size == seed.constants.map₁.size do
                throw <| IO.userError "Incomplete private dependency seedNames"
              for (n, info) in seed.constants.map₁ do
                unless seen.contains n do throw <| IO.userError s!"Unchecked seedNames constant {n}"
                unless info.isUnsafe || info.isPartial || pending.contains n || (checked.find? n).isSome do
                  throw <| IO.userError s!"No kernel evidence for {n}"
              let api ← importModules #[{module := divisor}] {} (trustLevel := 0) (level := .exported)
              let mut required := #["String.ofList".toName, "Char.ofNat".toName, "Eq".toName]
              for (_, info) in pending do
                for dep in info.getUsedConstantsAsSet do required := required.push dep
              let mut audited : Std.HashSet Name := {}
              while !required.isEmpty do
                let n := required.back!
                required := required.pop
                if audited.contains n || pending.contains n then continue
                audited := audited.insert n
                let some shown := api.constants.map₁[n]?
                  | throw <| IO.userError s!"Missing interface constant {n}"
                let some actual := seed.constants.map₁[n]?
                  | throw <| IO.userError s!"Unverified interface constant {n}"
                unless shown.name == actual.name && shown.type == actual.type &&
                    shown.levelParams == actual.levelParams && !pending.contains n do
                  throw <| IO.userError s!"Interface signature changed for {n}"
                unless (checked.find? n).isSome && !actual.isUnsafe && !actual.isPartial &&
                    !shown.isUnsafe && !shown.isPartial do
                  throw <| IO.userError s!"Unverified public dependency {n}"
                unless (shown == actual && shown.value? true == actual.value? true) ||
                    (shown matches .axiomInfo _) do
                  throw <| IO.userError s!"Interface body changed for {n}"
                for dep in shown.getUsedConstantsAsSet do
                  if !audited.contains dep then required := required.push dep
              let mut localEnv := api.toKernelEnv
              let order := #[
                "LubinTate.standardLubinTatePolynomial_map_eq_of_parameter_eq",
                "LubinTate.standardLubinTatePolynomialIterate_map_eq_of_parameter_eq",
                "LubinTate.standardLubinTatePrimitivePolynomial_map_eq_of_parameter_eq",
                "LubinTate.standardLubinTatePrimitivePolynomial_eval₂_eq_of_parameter_eq",
                "LubinTate.standardLubinTatePrimitivePolynomial_eval₂_sub_mem_of_parameter_sub_mem"]
              unless pending.size == order.size do
                throw <| IO.userError "Unexpected ParameterCongruence batch"
              for label in order do
                let n := label.toName
                let some info := pending[n]?
                  | throw <| IO.userError s!"Missing focus theorem {n}"
                unless info.isTheorem && !info.isUnsafe && !info.isPartial && (localEnv.find? n).isNone do
                  throw <| IO.userError s!"Unexpected focus entry {n}"
                for dep in info.getUsedConstantsAsSet do
                  if pending.contains dep && (localEnv.find? dep).isNone then
                    throw <| IO.userError s!"Out-of-order dependency {dep} of {n}"
                let single : Std.HashMap Name ConstantInfo := ({} : Std.HashMap Name ConstantInfo).insert n info
                IO.println s!"REPLAY_FOCUS BEGIN {n}"
                (← IO.getStdout).flush
                localEnv ← Lean.Kernel.Environment.replay single localEnv
                if (localEnv.find? n).isNone then
                  throw <| IO.userError s!"Missing replayed focus theorem {n}"
                IO.println s!"REPLAY_FOCUS END {n}"
                (← IO.getStdout).flush
              for (n, original) in pending do
                let some (.thmInfo t) := localEnv.find? n
                  | throw <| IO.userError s!"Missing checked theorem {n}"
                unless original == ConstantInfo.thmInfo t && original.value? true == some t.value do
                  throw <| IO.userError s!"Replayed proof changed for {n}"
              checked := seed.toKernelEnv
              didProject := true
              IO.println s!"REPLAY_SCOPED certified={seed.constants.map₁.size} focus={pending.size}"
              (← IO.getStdout).flush
            else
              for (n, _) in pending do
                if variants.contains n && (checked.find? n).isSome then
                  throw <| IO.userError s!"Preloaded dependency theorem {n}"
              checked ← Lean.Kernel.Environment.replay pending checked
            for (n, info) in pending do
              if !info.isUnsafe && !info.isPartial && (checked.find? n).isNone then
                throw <| IO.userError s!"Missing replayed declaration {n}"
              if let some expected := variants[n]? then
                let some (.thmInfo actual) := checked.find? n
                  | throw <| IO.userError s!"Missing replayed dependency theorem {n}"
                unless !didProject && expected == ConstantInfo.thmInfo actual &&
                    expected.value? true == some actual.value do
                  throw <| IO.userError s!"Changed dependency proof {n}"
                alternateCount := alternateCount + 1
                IO.println s!"REPLAY_VARIANTS DEPENDENCY {n}"
            count := count + pending.size
            pending := {}
          start := i + 1
      unless didProject == active && pending.isEmpty && seen.size == count && count == env.constants.map₁.size && count > 0 do
        throw <| IO.userError s!"Incomplete kernel replay {count}/{env.constants.map₁.size}"
      unless alternateCount == variants.size do
        throw <| IO.userError "Incomplete duplicate proof coverage"
      IO.println s!"REPLAY_VARIANTS END count={alternateCount}"
      IO.println s!"REPLAY_COMPLETE {count}/{env.constants.map₁.size}"
'''

def replay_driver(base, target):
    require(digest(base) == SOURCE_REPLAY, 'Unrecognized Lean kernel wrapper')
    text = base.read_text(encoding='utf-8')
    a = text.index('      let constants : Std.HashMap')
    b = text.index('      IO.println <| Json.compress', text.index('      discard <| Lean.Kernel.Environment.replay', a))
    with target.open('xb') as stream:
        stream.write((text[:a] + ORDERED_REPLAY + text[b:]).encode('utf-8'))
    require(digest(target) == ORDERED_SHA, 'Exact replay driver mismatch')
    return target


def audit_batches(path):
    checked = 0
    sizes, end = [], []
    for row in path.read_text(encoding='utf-8').splitlines():
        if row.startswith('REPLAY_BATCH '):
            m = re.fullmatch(r'REPLAY_BATCH [0-9]+-[0-9]+ last=.+ checked=([0-9]+)/([0-9]+) next=([0-9]+)', row)
            require(m and not end and int(m[1]) == checked and int(m[3]) > 0, 'Wrong replay batch')
            sizes.append(int(m[2]))
            checked += int(m[3])
        if row.startswith('REPLAY_COMPLETE '):
            end.append(row)
        if row.startswith('{'):
            item = json.loads(row)
            if item['phase'] == 'inventory':
                sizes.append(item['constant_count'])
    require(checked > 0 and len(sizes) >= 2 and set(sizes) == {checked}
            and end == [f'REPLAY_COMPLETE {checked}/{checked}'], 'Incomplete replay accounting')
    return checked


def verify():
    """Use all seven upstream stages. Require cached objects and exact official kernel replay."""
    sys.path.insert(0, str(V.resolve()))
    from verify import Pipeline

    class CachedPipeline(Pipeline):

        def inputs(self):
            super().inputs()
            self.driver = replay_driver(V / 'ReplayKernel.lean', TEMP / 'ReplayExact.lean')
            self.sealed[str(self.driver)] = ORDERED_SHA
            self.sealed[__file__] = digest(Path(__file__))

        def check_replay(self):
            detail = super().check_replay()
            detail['replayDriver'] = 'ReplayExact.lean'
            detail['replayDriverSha256'] = ORDERED_SHA
            detail['recoveryScriptSha256'] = self.sealed[__file__]
            detail['submittedConstants'] = audit_batches(self.out / 'replay.log')
            return detail

        def stage(self, name, command=None, **options):
            if name == 'build':
                command = no_build(command)
                print('Read-only Lake check:', command[:6], flush=True)
            if name == 'replay':
                expect = ['lake', 'env', str(self.lean), '-j1', '-s65536', '-DautoImplicit=false',
                          '--run', str((V / 'ReplayKernel.lean').resolve()), *self.manifest['roots']]
                require(command == expect and self.phase == 'full', 'Changed kernel replay or roots')
                command = [*expect[:7], str(self.driver), *expect[8:]]
            result = super().stage(name, command, **options)
            if name == 'coverage':
                import gc
                self.inventory = {}
                self.summary = {}
                gc.collect()
            return result

    tools = TEMP / 'tools'
    args = argparse.Namespace(package_root=Path.cwd(), manifest=Path('tmp/evidence/modules.json'),
                              config=Path('.github/scripts/proof-manifest-config.json'),
                              output=OUTPUT, shard=SHARD, phase='full', nanoda_threads=1,
                              exporter_checkout=tools / 'lean4export',
                              nanoda_checkout=tools / 'nanoda_lib',
                              nanoda_binary=tools / 'nanoda_lib/target/release/nanoda_bin')
    stop = threading.Event()

    def monitor():
        while not stop.wait(30):
            snapshot()

    snapshot()
    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        return CachedPipeline(args).execute()
    finally:
        stop.set()
        watcher.join()
        snapshot()


def isolation_available():
    controllers = Path('/sys/fs/cgroup/cgroup.controllers')
    return (Path('/run/systemd/system').is_dir() and controllers.is_file()
            and 'memory' in controllers.read_text().split())


def run_isolated():
    """Reserve memory for the hosted runner and keep diagnostics outside the verifier."""
    require(os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted' and SHARD in SHARDS,
            'Expected a hosted runner and a valid group')
    total = int(Path('/proc/meminfo').read_text().splitlines()[0].split()[1]) * 1024
    cmd = [sys.executable, str(Path(__file__).resolve()), 'verify']
    snapshot()
    # Limit the unprivileged verifier separately so the runner can report failures.
    if isolation_available():
        high = total * 78 // 100
        hard = total - 2 * 1024**3
        require(hard > high, 'Insufficient runner memory')
        unit = 'proof-' + SHARD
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
    print('Memory isolation unavailable; using low priority with host telemetry.', flush=True)
    return sp.run(['nice', '-n', '5', *cmd]).returncode


if __name__ == '__main__':
    if sys.argv[1:] == ['select']:
        select()
    elif sys.argv[1:] == ['reserve']:
        extend_swap()
    elif sys.argv[1:] == ['isolate']:
        sys.exit(run_isolated())
    elif sys.argv[1:] == ['verify']:
        sys.exit(verify())
    else:
        raise SystemExit('Expected select, isolate or verify')
