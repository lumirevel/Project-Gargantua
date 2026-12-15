#!/usr/bin/env python3
"""Gate decisions for docs/realism/mri_profile7_color_factor_v1.md (formal run directory O)."""
import sys, json
O = sys.argv[1]; res, ok = {}, {}
f1 = dict(l.split() for l in open(O + '/f1.txt'))
res['F1'] = f1; ok['F1'] = len(f1) == 11 and all(v == '0' for v in f1.values())
f2 = dict(l.split() for l in open(O + '/f2.txt'))
res['F2'] = f2; ok['F2'] = set(f2) == {'f1.25', 'f1.3'} and all(v == '0' for v in f2.values())
f3 = json.load(open(O + '/p7/f3.json')); res['F3'] = f3
ok['F3'] = all(max(f3[f]['absDevP99']) <= 0.01 and max(f3[f]['absDevMaxBright']) <= 0.02 for f in ('1.1', '1.0')) \
    and f3['1.0']['medianMeasuredLnRatio'][1] >= 0.3
f4 = dict(l.split() for l in open(O + '/f4.txt')); res['F4'] = f4
ok['F4'] = f4.get('newDefault==explicit1.0') == '0' and f4.get('oldDefault==storedBaseline') == '0' and f4.get('newDefault==oldDefault') == '1'
ns = [l.rstrip('\n').split('\t') for l in open(O + '/f5_numstat.txt') if l.strip()]
files = {n[2]: (int(n[0]), int(n[1])) for n in ns}
added = [l[1:] for l in open(O + '/f5.diff') if l.startswith('+') and not l.startswith('+++')]
removed = [l[1:] for l in open(O + '/f5.diff') if l.startswith('-') and not l.startswith('---')]
oldexpr = 'float fCol = ((C.realismProfile >= 2u && C.realismProfile != 8u) || comp_thin_hybrid_debug_active(C)) ? max(P.diskColorFactor, 1.24) : max(P.diskColorFactor, 1.0);'
newexpr = oldexpr.replace('C.realismProfile != 8u)', 'C.realismProfile != 8u && C.realismProfile != 7u)')
rem_ok = sorted(r.strip() for r in removed) == sorted([oldexpr, oldexpr, 'append_swift_default --fcol "1.25"'])
add_code = [a.strip() for a in added if not a.strip().startswith(('//', '#'))]
add_ok = sorted(add_code) == sorted([newexpr, newexpr, 'append_swift_default --fcol "1.0"'])
res['F5'] = {'files': files, 'removedOk': rem_ok, 'addedCodeOk': add_ok, 'addedCommentLines': len(added) - len(add_code)}
ok['F5'] = set(files) == {'Blackhole/Metal/Compose/helpers.metalh', 'Blackhole/run_pipeline.sh'} and rem_ok and add_ok
ok = {k: bool(v) for k, v in ok.items()}; res['pass'] = ok; res['allPass'] = all(ok.values())
json.dump(res, open(O + '/gates.json', 'w'), indent=1)
print(json.dumps({'pass': ok, 'allPass': res['allPass'], 'F5': res['F5'], 'F4': f4, 'F2': f2},  indent=1))
