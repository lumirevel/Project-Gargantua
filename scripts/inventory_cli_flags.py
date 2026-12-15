#!/usr/bin/env python3
"""Inventory of renderer CLI flags: where each is parsed and who passes it."""
import re, os, json, glob, collections, sys
R = sys.argv[1]; OUT = sys.argv[2]
flag_re = re.compile(r'"(--[a-z0-9][a-z0-9-]+)"')
parsed = collections.defaultdict(set)
for f in glob.glob(f'{R}/Blackhole/Sources/**/*.swift', recursive=True):
    for m in flag_re.finditer(open(f, encoding='utf-8').read()):
        parsed[m.group(1)].add(os.path.relpath(f, R))
any_re = re.compile(r'(?<![A-Za-z0-9-])(--[a-z0-9][a-z0-9-]+)')
def scan(paths):
    hits = collections.defaultdict(set)
    for f in paths:
        try: s = open(f, encoding='utf-8', errors='ignore').read()
        except Exception: continue
        for m in any_re.finditer(s): hits[m.group(1)].add(f)
    return hits
H = os.path.expanduser('~/bh_toolchain')
groups = {
  'pipeline': [f'{R}/Blackhole/run_pipeline.sh'],
  'repo_scripts': glob.glob(f'{R}/scripts/*') + glob.glob(f'{R}/Blackhole/scripts/*'),
  'contract_docs': glob.glob(f'{R}/docs/realism/*.md'),
  'gui_app': [f for f in glob.glob(f'{R}/Blackhole*/**/*.swift', recursive=True) if '/Sources/' not in f] + glob.glob(f'{R}/BlackholeGUI/**/*.swift', recursive=True),
  'toolchain_harness': glob.glob(f'{H}/mri_tools/**/*.sh', recursive=True) + glob.glob(f'{H}/mri_tools/**/*.py', recursive=True),
}
use = {g: scan(p) for g, p in groups.items()}
# pipeline route defaults: append_swift_default --flag
pdef = collections.Counter(re.findall(r'append_swift_default\s+(--[a-z0-9-]+)', open(groups['pipeline'][0]).read()))
rows = []
for fl in sorted(parsed):
    rows.append({'flag': fl, 'parsedIn': sorted(parsed[fl]),
                 **{g: len(use[g].get(fl, ())) for g in groups}, 'pipelineDefaults': pdef.get(fl, 0)})
json.dump(rows, open(OUT, 'w'), indent=1)
n = len(rows)
def cnt(pred): return sum(1 for r in rows if pred(r))
print('parsed flags', n)
print('used by toolchain harness', cnt(lambda r: r['toolchain_harness'] > 0))
print('used by repo scripts', cnt(lambda r: r['repo_scripts'] > 0))
print('mentioned in docs', cnt(lambda r: r['contract_docs'] > 0))
print('set by pipeline defaults', cnt(lambda r: r['pipelineDefaults'] > 0))
print('in GUI sources', cnt(lambda r: r['gui_app'] > 0))
orph = [r['flag'] for r in rows if not any(r[g] for g in groups) and not r['pipelineDefaults']]
print('referenced nowhere outside the parser', len(orph)); print(' '.join(orph))
only_pipe = [r['flag'] for r in rows if r['pipeline'] and not (r['toolchain_harness'] or r['repo_scripts'] or r['contract_docs'])]
print('pipeline-only (no harness/script/doc)', len(only_pipe))
