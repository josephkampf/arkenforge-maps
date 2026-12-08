"""Minimal .NET BinaryFormatter (NRBF) reader that keeps byte offsets."""
import struct

PRIM_SIZE = {1: 1, 2: 1, 6: 8, 7: 2, 8: 4, 9: 8, 10: 1, 11: 4, 12: 8, 13: 8, 14: 2, 15: 4, 16: 8}
PRIM_FMT = {1: '<?', 2: '<B', 6: '<d', 7: '<h', 8: '<i', 9: '<q', 10: '<b', 11: '<f', 12: '<q', 13: '<q', 14: '<H', 15: '<I', 16: '<Q'}


class Ref:
    def __init__(self, idref):
        self.idref = idref

    def __repr__(self):
        return f"Ref({self.idref})"


class Obj:
    def __init__(self, oid, cls, start):
        self.oid, self.cls, self.start = oid, cls, start
        self.fields = {}
        self.end = None
        self.form = None  # 'full' (record 5/4) or 'withid' (record 1)
        self.offs = {}

    def __repr__(self):
        return f"<{self.cls.name}#{self.oid}>"


class Arr:
    def __init__(self, oid, start, kind):
        self.oid, self.start, self.kind = oid, start, kind
        self.items = []
        self.end = None
        self.item_spans = []

    def __repr__(self):
        return f"<Arr#{self.oid} {self.kind} n={len(self.items)}>"


class Str:
    def __init__(self, oid, val, start, end):
        self.oid, self.val, self.start, self.end = oid, val, start, end

    def __repr__(self):
        return f"Str#{self.oid}({self.val!r})"


class ClassInfo:
    def __init__(self, oid, name, members, types, extra, lib):
        self.oid, self.name, self.members, self.types, self.extra, self.lib = oid, name, members, types, extra, lib


class Reader:
    def __init__(self, data):
        self.d = data
        self.p = 0
        self.classes = {}
        self.objects = {}
        self.libs = {}
        self.top = []

    def u8(self):
        v = self.d[self.p]
        self.p += 1
        return v

    def i32(self):
        v = struct.unpack_from('<i', self.d, self.p)[0]
        self.p += 4
        return v

    def lps(self):
        n = 0
        shift = 0
        while True:
            b = self.u8()
            n |= (b & 0x7f) << shift
            shift += 7
            if not b & 0x80:
                break
        s = self.d[self.p:self.p + n].decode('utf-8')
        self.p += n
        return s

    def prim(self, t):
        if t == 18:
            return self.lps()
        if t == 5:
            return self.lps()
        if t == 3:
            b = self.d[self.p]
            n = 1 if b < 0x80 else 2 if b < 0xe0 else 3 if b < 0xf0 else 4
            s = self.d[self.p:self.p + n].decode('utf-8')
            self.p += n
            return s
        v = struct.unpack_from(PRIM_FMT[t], self.d, self.p)[0]
        self.p += PRIM_SIZE[t]
        return v

    def classinfo(self):
        oid = self.i32()
        name = self.lps()
        n = self.i32()
        members = [self.lps() for _ in range(n)]
        return oid, name, members

    def typeinfo(self, n):
        types = [self.u8() for _ in range(n)]
        extra = []
        for t in types:
            if t in (0, 7):
                extra.append(self.u8())
            elif t == 3:
                extra.append(self.lps())
            elif t == 4:
                extra.append((self.lps(), self.i32()))
            else:
                extra.append(None)
        return types, extra

    def read_members(self, obj):
        ci = obj.cls
        for i, m in enumerate(ci.members):
            t = ci.types[i] if ci.types else 2
            if t == 0:
                obj.offs[m] = self.p
                obj.fields[m] = self.prim(ci.extra[i])
            else:
                obj.fields[m] = self.record()

    def record(self):
        start = self.p
        rt = self.u8()
        if rt == 0:
            self.p += 16
            return ('header',)
        if rt == 12:
            lid = self.i32()
            self.libs[lid] = self.lps()
            return self.record()  # library precedes the actual value
        if rt in (5, 4, 3, 2):
            oid, name, members = self.classinfo()
            types, extra = (self.typeinfo(len(members)) if rt in (5, 4) else (None, None))
            lib = self.i32() if rt in (5, 3) else None
            ci = ClassInfo(oid, name, members, types, extra, lib)
            self.classes[oid] = ci
            o = Obj(oid, ci, start)
            o.form = 'full'
            o.vstart = self.p
            self.objects[oid] = o
            self.read_members(o)
            o.end = self.p
            return o
        if rt == 1:
            oid = self.i32()
            mid = self.i32()
            o = Obj(oid, self.classes[mid], start)
            o.form = 'withid'
            o.vstart = self.p
            self.objects[oid] = o
            self.read_members(o)
            o.end = self.p
            return o
        if rt == 6:
            oid = self.i32()
            s = Str(oid, self.lps(), start, None)
            s.end = self.p
            self.objects[oid] = s
            return s
        if rt == 8:
            t = self.u8()
            return self.prim(t)
        if rt == 9:
            return Ref(self.i32())
        if rt == 10:
            return None
        if rt == 13:
            return ('nulls', self.u8())
        if rt == 14:
            return ('nulls', self.i32())
        if rt == 15:
            oid = self.i32()
            n = self.i32()
            t = self.u8()
            a = Arr(oid, start, ('prim', t))
            if t == 2:
                a.items = self.d[self.p:self.p + n]
                self.p += n
            else:
                a.items = [self.prim(t) for _ in range(n)]
            a.end = self.p
            self.objects[oid] = a
            return a
        if rt in (16, 17):
            oid = self.i32()
            n = self.i32()
            a = Arr(oid, start, 'obj' if rt == 16 else 'str')
            self.fill(a, n, None)
            self.objects[oid] = a
            return a
        if rt == 7:
            oid = self.i32()
            atype = self.u8()
            rank = self.i32()
            lens = [self.i32() for _ in range(rank)]
            if atype in (3, 4, 5):
                [self.i32() for _ in range(rank)]
            t = self.u8()
            ex = None
            if t in (0, 7):
                ex = self.u8()
            elif t == 3:
                ex = self.lps()
            elif t == 4:
                ex = (self.lps(), self.i32())
            n = 1
            for l in lens:
                n *= l
            a = Arr(oid, start, ('binary', t, ex))
            a.hdr = self.d[start + 5:self.p]
            self.fill(a, n, ex if t == 0 else None)
            self.objects[oid] = a
            return a
        if rt == 11:
            return ('end',)
        raise ValueError(f"unknown record {rt} at {start}")

    def fill(self, a, n, prim):
        i = 0
        while i < n:
            s = self.p
            if prim is not None:
                a.items.append(self.prim(prim))
                a.item_spans.append((s, self.p))
                i += 1
                continue
            v = self.record()
            a.item_spans.append((s, self.p))
            if isinstance(v, tuple) and v and v[0] == 'nulls':
                a.items.extend([None] * v[1])
                i += v[1]
            else:
                a.items.append(v)
                i += 1
        a.end = self.p

    def parse(self):
        while self.p < len(self.d):
            v = self.record()
            self.top.append(v)
            if isinstance(v, tuple) and v[0] == 'end':
                break
        return self


def load(path):
    with open(path, 'rb') as f:
        return Reader(f.read()).parse()


def resolve(r, v):
    while isinstance(v, Ref):
        v = r.objects.get(v.idref)
    return v
