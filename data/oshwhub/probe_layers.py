import glob, os, sys
sys.path.insert(0, '.')
import epro
from collections import Counter
rows=[]
for p in sorted(glob.glob('*.epro2')):
    try:
        proj, epru = epro.open_epro2(p, workdir=os.path.splitext(p)[0]+'_x')
        docs = epro.load_epru(epru)
        d = epro.pcb_docs(docs)[0]
        g = epro.pcb_geometry(d)
        layers = sorted({t['layer'] for t in g['tracks']})
        phys = [e for e in d['elements'] if e['type']=='LAYER_PHYS' and e['p']]
        nphys = len(phys)
        rows.append((os.path.basename(p).replace('ProPrj_','').split('_2026')[0][:26], nphys, layers))
    except Exception as e:
        rows.append((p[:26], -1, str(e)[:40]))
rows.sort(key=lambda r: (r[1], r[0]))
print(f"{'board':28s} {'LAYER_PHYS':>10s}  track_layers")
for n, c, l in rows:
    print(f"{n:28s} {c:10d}  {l}")
