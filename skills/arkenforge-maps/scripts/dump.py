import sys; sys.path.insert(0,'.')
import nrbf
r=nrbf.load(sys.argv[1])
seen=set()
def show(v,ind=0,name=''):
    pad='  '*ind
    if isinstance(v,nrbf.Ref):
        t=r.objects.get(v.idref)
        if v.idref in seen or t is None: print(f"{pad}{name}: {v}"); return
        v=t
    if isinstance(v,nrbf.Obj):
        if v.oid in seen: print(f"{pad}{name}: {v} (seen)"); return
        seen.add(v.oid)
        if v.cls.name.startswith('FoW'): print(f"{pad}{name}: {v}"); return
        print(f"{pad}{name}: {v} [{v.form} @{v.start}-{v.end}]")
        for k,x in v.fields.items(): show(x,ind+1,k)
    elif isinstance(v,nrbf.Arr):
        seen.add(v.oid)
        if isinstance(v.kind,tuple) and v.kind[0]=='prim':
            print(f"{pad}{name}: {v} {str(v.items[:8])[:80]}"); return
        print(f"{pad}{name}: {v} @{v.start}-{v.end}")
        for i,x in enumerate(v.items):
            if x is not None: show(x,ind+1,f"[{i}]")
    elif isinstance(v,nrbf.Str):
        print(f"{pad}{name}: {v}"[:200])
    else:
        print(f"{pad}{name}: {v!r}"[:200])
root=r.top[1]
show(root)
