# -*- coding: utf-8 -*-
"""给 pending_v4 的 387 条和 v4 已剖的 145 条打上 标准版/专业版 标签。"""
import json, re, requests, collections, time, sys

h = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
ROOT = r'D:\MOD\LCEDA-PILOT\data\oshwhub'


def kind(uuid):
    try:
        r = requests.get(f'https://oshwhub.com/api/project/{uuid}', timeout=15, headers=h)
        j = r.json()
        res = j.get('result') or {}
        path = res.get('path')
        if not path:
            return 'no-path', ''
        t = requests.get(f'https://oshwhub.com/{path}', timeout=15, headers=h).text
        m = re.search(r'detail_(std|pro)__\w+">([^<]+)<', t)
        if m:
            return m.group(2), path
        return 'unknown', path
    except Exception as e:
        return 'err', str(e)[:60]


pend = json.load(open(ROOT + r'\pending_v4.json', encoding='utf-8'))
out = []
cnt = collections.Counter()
for i, it in enumerate(pend):
    k, path = kind(it['uuid'])
    cnt[k] += 1
    out.append({'uuid': it['uuid'], 'name': it.get('name'), 'kind': k, 'path': path})
    if (i + 1) % 25 == 0:
        print(i + 1, dict(cnt), flush=True)
json.dump(out, open(ROOT + r'\pending_v4_types.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('PENDING', dict(cnt))

recs = [json.loads(l) for l in open(ROOT + r'\fingerprints_v4.jsonl', encoding='utf-8') if l.strip()]
cnt2 = collections.Counter()
out2 = []
for r in recs:
    k, path = kind(r['uuid'])
    cnt2[k] += 1
    out2.append({'uuid': r['uuid'], 'name': r.get('name'), 'kind': k})
json.dump(out2, open(ROOT + r'\v4_types.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('V4-145', dict(cnt2))
