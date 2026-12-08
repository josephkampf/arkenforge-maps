"""NRBF (.NET BinaryFormatter) writer for Arkenforge files, built on nrbf.py.

Reads with a lossless subclass of nrbf.Reader, then re-serialises the whole
object graph. Class metadata is emitted dynamically: the first object of a
class written gets the full class record, later ones get ClassWithId pointing
at it, so cloned objects appended at the end are always valid.

    r = read(path)
    data = write(r)        # bytes; round-trips byte-identical on untouched maps

Self-test:  python3 -I nrbfw.py roundtrip <file.rwmap> [...]
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nrbf
from nrbf import Obj, Arr, Str, Ref, ClassInfo


class Typed:
    """A MemberPrimitiveTyped (record 8) value: keeps its primitive type code."""
    __slots__ = ("t", "v")
    def __init__(self, t, v): self.t, self.v = t, v
    def __repr__(self): return f"Typed({self.t},{self.v!r})"


class LReader(nrbf.Reader):
    def __init__(self, data):
        super().__init__(data)
        self.header = data[1:17] if data[:1] == b"\x00" else None
        self._pending_libs = []

    def record(self):
        start = self.p
        rt = self.d[self.p]
        if rt == 12:
            self.p += 1
            lid = self.i32()
            self.libs[lid] = self.lps()
            self._pending_libs.append(lid)
            return self.record()
        if rt == 8:
            self.p += 1
            t = self.u8()
            return Typed(t, self.prim(t))
        pend, self._pending_libs = self._pending_libs, []
        v = super().record()
        if pend and isinstance(v, (Obj, Arr, Str)):
            v.pre_libs = pend
        if isinstance(v, Obj):
            v.rt = self.d[start]
        return v


def read(path):
    with open(path, "rb") as f:
        return LReader(f.read()).parse()


class W:
    def __init__(self, r):
        self.r = r
        self.b = bytearray()
        self.libs_done = set()
        self.cls_id = {}          # id(ClassInfo) -> object id that carried its full record

    # -- primitives
    def oid(self, o): return o.oid
    def rid(self, idref): return idref
    def u8(self, v): self.b.append(v)
    def i32(self, v): self.b += struct.pack("<i", v)
    def lps(self, s):
        e = s.encode("utf-8")
        n = len(e)
        while True:
            c = n & 0x7f
            n >>= 7
            self.u8(c | (0x80 if n else 0))
            if not n: break
        self.b += e
    def prim(self, t, v):
        if t in (18, 5): return self.lps(v)
        if t == 3: self.b += v.encode("utf-8"); return
        self.b += struct.pack(nrbf.PRIM_FMT[t], v)

    def libid(self, lid): return lid
    def lib(self, lid):
        if lid is None or lid in self.libs_done: return
        self.libs_done.add(lid)
        self.u8(12); self.i32(self.libid(lid)); self.lps(self.r.libs[lid])

    def typeinfo(self, types, extra):
        for t in types: self.u8(t)
        for t, ex in zip(types, extra):
            if t in (0, 7): self.u8(ex)
            elif t == 3: self.lps(ex)
            elif t == 4: self.lps(ex[0]); self.i32(self.libid(ex[1]))

    def libs_for(self, v):
        for lid in getattr(v, "pre_libs", ()): self.lib(lid)
        if isinstance(v, Obj):
            ci = v.cls
            if ci.lib is not None: self.lib(ci.lib)
            for t, ex in zip(ci.types or (), ci.extra or ()):
                if t == 4: self.lib(ex[1])
        if isinstance(v, Arr) and isinstance(v.kind, tuple) and v.kind[0] == "binary" and v.kind[1] == 4:
            self.lib(v.kind[2][1])

    # -- records
    def value(self, v, prim_type=None):
        if v is None: self.u8(10); return
        if isinstance(v, Ref): self.u8(9); self.i32(self.rid(v.idref)); return
        if isinstance(v, Typed): self.u8(8); self.u8(v.t); self.prim(v.t, v.v); return
        if isinstance(v, tuple) and v and v[0] == "header": return
        self.libs_for(v)
        if isinstance(v, Str):
            self.u8(6); self.i32(self.oid(v)); self.lps(v.val); return
        if isinstance(v, Obj): return self.obj(v)
        if isinstance(v, Arr): return self.arr(v)
        raise TypeError(f"cannot write {v!r}")

    def obj(self, o):
        ci = o.cls
        key = id(ci)
        if key in self.cls_id:
            self.u8(1); self.i32(self.oid(o)); self.i32(self.cls_id[key])
        else:
            self.cls_id[key] = self.oid(o)
            rt = getattr(o, "rt", None) or (5 if ci.types is not None and ci.lib is not None else
                                            4 if ci.types is not None else 3 if ci.lib is not None else 2)
            if rt == 1:   # was ClassWithId in the source but is first here: promote to full
                rt = 5 if ci.lib is not None else 4
            self.u8(rt); self.i32(self.oid(o)); self.lps(ci.name); self.i32(len(ci.members))
            for m in ci.members: self.lps(m)
            if rt in (5, 4): self.typeinfo(ci.types, ci.extra)
            if rt in (5, 3): self.i32(self.libid(ci.lib))
        for i, m in enumerate(ci.members):
            t = ci.types[i] if ci.types else 2
            v = o.fields[m]
            if t == 0: self.prim(ci.extra[i], v)
            else: self.value(v)

    def items(self, items, prim):
        if prim is not None:
            for x in items: self.prim(prim, x)
            return
        i, n = 0, len(items)
        while i < n:
            if items[i] is None:
                j = i
                while j < n and items[j] is None: j += 1
                run = j - i
                if run == 1: self.u8(10)
                elif run < 256: self.u8(13); self.u8(run)
                else: self.u8(14); self.i32(run)
                i = j
            else:
                self.value(items[i]); i += 1

    def arr(self, a):
        k = a.kind
        if isinstance(k, tuple) and k[0] == "prim":
            self.u8(15); self.i32(self.oid(a)); self.i32(len(a.items)); self.u8(k[1])
            if k[1] == 2: self.b += bytes(a.items)
            else:
                for x in a.items: self.prim(k[1], x)
            return
        if k in ("obj", "str"):
            self.u8(16 if k == "obj" else 17); self.i32(self.oid(a)); self.i32(len(a.items))
            return self.items(a.items, None)
        # BinaryArray (7): rewrite the header with the current length (rank 1 only)
        self.u8(7); self.i32(self.oid(a))
        hdr = bytearray(a.hdr)
        atype, rank = hdr[0], struct.unpack_from("<i", hdr, 1)[0]
        if rank == 1 and atype == 0:
            struct.pack_into("<i", hdr, 5, len(a.items))
        self.b += hdr
        self.items(a.items, k[2] if k[1] == 0 else None)

    def doc(self):
        r = self.r
        self.u8(0); self.b += r.header
        for v in r.top[1:]:
            if isinstance(v, tuple) and v[0] == "end": break
            self.value(v)
        self.u8(11)
        return bytes(self.b)


class WBfs(W):
    """Write in BinaryFormatter's own order: root first, then every object that
    is referenced (not inline) in FIFO order of first reference. Records that
    nothing references are dropped. This is what Arkenforge produces, and what
    its loader needs: a clone appended out of order is reported as corrupt."""
    def doc(self):
        r = self.r
        inline = set()
        def scan(v):
            if isinstance(v, Obj):
                for x in v.fields.values():
                    if isinstance(x, (Obj, Arr, Str)): inline.add(id(x))
            elif isinstance(v, Arr) and not (isinstance(v.kind, tuple) and v.kind[0] == "prim"):
                for x in v.items:
                    if isinstance(x, (Obj, Arr, Str)): inline.add(id(x))
        for o in r.objects.values(): scan(o)
        self.inline = inline
        self.ids, self.npos, self.nneg, self.libs_new = {}, 1, -1, {}
        self.queued = set()
        self.queue = []
        if self.renumber: self._num(r.top[1])    # root id (1) is taken before any library
        self.u8(0); self.b += r.header
        self.value(r.top[1])
        i = 0
        while i < len(self.queue):
            self.value(self.queue[i]); i += 1
        self.u8(11)
        return bytes(self.b)

    renumber = False
    def _num(self, o):
        k = id(o)
        if k not in self.ids:
            # one counter for everything; value types get the negated number
            self.ids[k] = -self.npos if o.oid < 0 else self.npos
            self.npos += 1
        return self.ids[k]
    def oid(self, o): return self._num(o) if self.renumber else o.oid
    def libid(self, lid):
        if not self.renumber: return lid
        if lid not in self.libs_new: self.libs_new[lid] = self.npos; self.npos += 1
        return self.libs_new[lid]
    def rid(self, idref):
        if not self.renumber: return idref
        return self._num(self.r.objects[idref])

    def value(self, v, prim_type=None):
        if isinstance(v, Ref):
            t = self.r.objects.get(v.idref)
            if t is not None and id(t) not in self.inline and id(t) not in self.queued:
                self.queued.add(id(t)); self.queue.append(t)
        return super().value(v, prim_type)


def write(r): return W(r).doc()
def write_bfs(r, renumber=False):
    w = WBfs(r); w.renumber = renumber; return w.doc()


if __name__ == "__main__" and sys.argv[1:2] == ["roundtrip"]:
    for p in [a for a in sys.argv[2:] if not a.startswith("--")]:
        src = open(p, "rb").read()
        rr = read(p)
        out = write_bfs(rr, "--renumber" in sys.argv) if "--bfs" in sys.argv else write(rr)
        same = out == src
        print(f"{'IDENTICAL' if same else 'DIFFERS'}  {len(src)} -> {len(out)}  {p}")
        if not same:
            i = next((k for k in range(min(len(src), len(out))) if src[k] != out[k]), None)
            print("   first difference at byte", i, src[i - 8:i + 16].hex() if i else "", out[i - 8:i + 16].hex() if i else "")
