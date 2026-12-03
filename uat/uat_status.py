#!/usr/bin/env python3
"""Reads PRIFull (read only), compares each test record with the load files, and writes status.json.
Run: python3 uat_status.py   (needs the sf CLI logged in to the org alias PRIFull)"""
import json, subprocess, shutil, sys, time
from pathlib import Path
here = Path(__file__).parent
ALIAS = sys.argv[1] if len(sys.argv) > 1 else 'PRIFull'
sf = shutil.which('sf') or 'sf'
base = json.loads((here / 'uat_baseline.json').read_text())

def q(soql):
    p = subprocess.run([sf, 'data', 'query', '--target-org', ALIAS, '--query', soql, '--json'], capture_output=True, text=True)
    try: j = json.loads(p.stdout)
    except Exception: return None
    if p.returncode != 0: return None
    return j['result']

def norm(v):
    if v is None: return ''
    if isinstance(v, bool): return 'true' if v else 'false'
    s = str(v).strip()
    if s.lower() in ('true', 'false'): return s.lower()
    if len(s) >= 10 and s[4:5] == '-' and s[7:8] == '-': return s[:10]
    try: return repr(float(s)) if s != '' else ''
    except ValueError: return s

records, errors = {}, []
for obj, spec in base.items():
    key, fields = spec['key'], spec['fields']
    res = q(f"SELECT {key}, {', '.join(fields)} FROM {obj} WHERE Is_Test__c = true")
    if res is None:
        errors.append(f'{obj}: query failed'); continue
    seen = {}
    for r in res['records']:
        seen.setdefault(r[key], []).append(r)
    for k, exp in spec['rows'].items():
        got = seen.get(k)
        if not got:
            records[f'{obj}|{k}'] = {'state': 'missing', 'diffs': []}; continue
        diffs = []
        for f in fields:
            if not any(norm(g.get(f)) == norm(exp[f]) for g in got):
                diffs.append({'field': f, 'expected': exp[f], 'now': norm(got[0].get(f))})
        records[f'{obj}|{k}'] = {'state': 'changed' if diffs else 'ok', 'diffs': diffs}

def count(soql):
    r = q(soql)
    return None if r is None else r['totalSize']
created = {
 'Cases on test policies': count("SELECT Id FROM Case WHERE Policy_Id__r.Is_Test__c = true"),
 'Renewal policies (2027THRRRG9...)': count("SELECT Id FROM InsurancePolicy WHERE Name LIKE '2027THRRRG9%'"),
 'Certificates on test policies': count("SELECT Id FROM Certificate__c WHERE Policy__r.Is_Test__c = true"),
 'Additional Insureds added during UAT': count("SELECT Id FROM Additional_Insured__c WHERE Insurance_Policy__r.Is_Test__c = true AND Is_Test__c = false"),
 'Participants added during UAT': count("SELECT Id FROM InsurancePolicyParticipant WHERE InsurancePolicy.Is_Test__c = true AND Is_Test__c = false"),
 'Policy transactions added during UAT': count("SELECT Id FROM InsurancePolicyTransaction WHERE InsurancePolicy.Is_Test__c = true AND Is_Test__c = false"),
}
out = {'generated': time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()), 'org': ALIAS, 'records': records, 'created': created, 'errors': errors}
(here / 'status.json').write_text(json.dumps(out, indent=1))
print('status.json written:', sum(1 for v in records.values() if v['state'] == 'ok'), 'ok,', sum(1 for v in records.values() if v['state'] == 'changed'), 'changed,', sum(1 for v in records.values() if v['state'] == 'missing'), 'missing', ('| ' + '; '.join(errors)) if errors else '')
