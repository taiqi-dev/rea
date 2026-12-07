"""Inspect selected Squirrel closures in an explicitly supplied Battle Brothers archive."""
import argparse
import dataclasses
import pathlib
import re
import struct
import sys
import zipfile

OP = """LINE LOAD LOADINT LOADFLOAT DLOAD TAILCALL CALL PREPCALL PREPCALLK GETK MOVE NEWSLOT DELETE SET GET EQ NE ADD SUB MUL DIV MOD BITW RETURN LOADNULLS LOADROOT LOADBOOL DMOVE JMP JCMP JZ SETOUTER GETOUTER NEWOBJ APPENDARRAY COMPARITH INC INCL PINC PINCL CMP EXISTS INSTANCEOF AND OR NEG NOT BWNOT CLOSURE YIELD RESUME FOREACH POSTFOREACH CLONE TYPEOF PUSHTRAP POPTRAP THROW NEWSLOTA GETBASE CLOSE""".split()
CMP = {0: ">", 2: ">=", 3: "<", 4: "<=", 5: "<=>"}
JUMPS = {"JMP", "JCMP", "JZ", "AND", "OR", "FOREACH", "POSTFOREACH", "PUSHTRAP"}
MAX_MEMBER = 1 << 20
MASK = (1 << 32) - 1

def decrypt(data):
    # Read-block convention documented by Adam Milazzo. No script is loaded into a VM.
    n = len(data) // 4
    if n < 2:
        return data
    key = (238473842, 20047425, 14005, 978629342)
    delta = 0x9e3779b9
    words = list(struct.unpack_from(f"<{n}I", data))
    total = (6 + 52 // n) * delta & MASK
    y = words[0]
    while total:
        e = (total >> 2) & 3
        for p in range(n - 1, -1, -1):
            z = words[p - 1]
            mix = ((z >> 5 ^ y << 2) + (y >> 3 ^ z << 4)) ^ ((total ^ y) + (key[(p & 3) ^ e] ^ z))
            y = words[p] = (words[p] - mix) & MASK
        total = (total - delta) & MASK
    return struct.pack(f"<{n}I", *words) + data[n * 4:]

@dataclasses.dataclass
class Proto:
    source: object
    name: object
    offset: int
    instructions_offset: int
    end: int
    literals: list
    params: list
    outers: list
    locals: list
    lines: list
    instructions: list
    protos: list

class Reader:
    def __init__(self, data, encrypted=True):
        self.data = data
        self.pos = 0
        self.encrypted = encrypted

    def take(self, count):
        if not 0 <= count <= len(self.data) - self.pos:
            raise ValueError(f"invalid read size {count} at {self.pos:#x}")
        out = self.data[self.pos:self.pos+count]
        self.pos += count
        return decrypt(out) if self.encrypted else out

    def expect(self, tag):
        out = self.take(len(tag))
        if out != tag:
            raise ValueError(f"unexpected tag {out!r} at {self.pos - len(tag):#x} expected {tag!r}")

    def u32(self):
        return struct.unpack("<I", self.take(4))[0]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def obj(self):
        kind = self.u32() & 0xffffff
        if kind == 0x10:
            return self.take(self.i32()).decode("utf-8", "backslashreplace")
        if kind == 1:
            return None
        if kind == 2:
            return self.i32()
        if kind == 4:
            return struct.unpack("<f", self.take(4))[0]
        if kind == 8:
            return bool(self.i32())
        raise ValueError(f"unrecognized object type {kind:#x} at {self.pos-4:#x}")

    def proto(self, depth=0):
        if depth > 36:
            raise ValueError("closure nesting exceeds study bound")
        start = self.pos
        self.expect(b"TRAP")
        source, name = self.obj(), self.obj()
        self.expect(b"TRAP")
        counts = [self.i32() for _ in range(8)]
        if not all(0 <= n <= len(self.data)//4 for n in counts):
            raise ValueError(f"invalid prototype counts {counts!r} at {self.pos:#x}")
        lit, params, outer, local, lines, defaults, instr, functions = counts
        self.expect(b"TRAP")
        literals = [self.obj() for _ in range(lit)]
        self.expect(b"TRAP")
        parameters = [self.obj() for _ in range(params)]
        self.expect(b"TRAP")
        outers = [(self.u32(), self.obj(), self.obj()) for _ in range(outer)]
        self.expect(b"TRAP")
        locals_ = [(self.obj(), self.u32(), self.u32(), self.u32()) for _ in range(local)]
        self.expect(b"TRAP")
        line_infos = list(struct.iter_unpack("<ii", self.take(8 * lines)))
        self.expect(b"TRAP")
        self.take(4 * defaults)
        self.expect(b"TRAP")
        code = self.pos
        instructions = list(struct.iter_unpack("<iBBBB", self.take(8 * instr)))
        for i,(b,op,a,c,d) in enumerate(instructions):
            if op >= len(OP):
                raise ValueError(f"bad opcode {op} at {code + 8*i:#x}")
            dest = i + b + (0 if OP[op] == "POSTFOREACH" else 1)
            if OP[op] in JUMPS and not 0 <= dest <= instr:
                raise ValueError(f"bad jump {dest} at {code + 8*i:#x}")
        self.expect(b"TRAP")
        children = [self.proto(depth+1) for _ in range(functions)]
        self.i32()
        self.take(1)
        self.i32()
        return Proto(source, name, start, code, self.pos, literals, parameters, outers, locals_, line_infos, instructions, children)

    def parse(self):
        for tag in (b"\xfa\xfa", b"RIQS", b"\x01\x00\x00\x00", b"\x04\x00\x00\x00", b"\x04\x00\x00\x00"):
            self.expect(tag)
        root = self.proto()
        self.expect(b"LIAT")
        if self.pos != len(self.data):
            raise ValueError(f"trailing bytes at {self.pos:#x}")
        return root

def archive_member(archive, name):
    info = archive.getinfo(name)
    if info.is_dir() or info.file_size > MAX_MEMBER:
        raise ValueError(f"{name}: unsuitable study input")
    with archive.open(info) as f:
        # Match the study reader: validate lengths and structure without a CRC calculation.
        f._expected_crc = None
        blob = f.read(MAX_MEMBER + 1)
    if len(blob) != info.file_size:
        raise ValueError(f"{name}: member length differs from directory entry")
    return blob

def flat(p, path=""):
    label = f"{path}/{p.name or '[anonymous]'}"
    yield label, p
    for index, child in enumerate(p.protos):
        yield from flat(child, f"{label}[{index}]")

def show(v):
    if isinstance(v, str):
        v = v if len(v) <= 105 else v[:100] + "…"
        return repr(v)
    if isinstance(v, float):
        return f"{v:.7g}"
    return repr(v)

def disassemble(p, first=0, last=None, brief=False):
    regs = {i: str(v) for i, v in enumerate(p.params)}
    tasks = {}
    jump_targets = {i + b + (0 if OP[op] == "POSTFOREACH" else 1) for i,(b,op,a,c,d) in enumerate(p.instructions) if OP[op] in JUMPS}
    for i,(b,op,a,c,d) in enumerate(p.instructions):
        op = OP[op]
        if i in jump_targets:
            regs = {i: str(v) for i, v in enumerate(p.params)}
            tasks.clear()
        locals_now = {index: name for name,index,start,end in p.locals if start <= i <= end and isinstance(name,str)}
        def r(n):
            return locals_now.get(n, regs.get(n, f"r{n}"))
        def put(n, val):
            if n == 255:
                return val
            if len(val) >= 140:
                regs.pop(n, None)
            else:
                regs[n] = val
            return f"{locals_now.get(n, 'r'+str(n))} = {val}"
        def k(n):
            return show(p.literals[n]) if 0 <= n < len(p.literals) else f"lit[{n}]?"
        def prop(base, field):
            if re.fullmatch(r"'[A-Za-z_][A-Za-z_0-9]*'", field):
                return f"{base}.{field[1:-1]}"
            return f"{base}[{field}]"
        def f32(n):
            return show(struct.unpack("<f", struct.pack("<i", n))[0])
        def out_name(n):
            return str(p.outers[n][2]) if 0 <= n < len(p.outers) else f"outer[{n}]"
        mark = f"@{i + b + 1}"
        s = ""
        if op == "LOAD": s = put(a, k(b))
        elif op == "LOADINT": s = put(a, str(b))
        elif op == "LOADFLOAT": s = put(a, f32(b))
        elif op == "LOADBOOL": s = put(a, str(bool(b)))
        elif op == "DLOAD": s = f"{put(a,k(b))} | {put(c,k(d))}"
        elif op == "LOADROOT": s = put(a, "::")
        elif op == "LOADNULLS":
            for n in range(a, a+b): regs[n] = "null"
            s = f"r{a}..r{a+b-1} = null"
        elif op == "MOVE": s = put(a, r(b))
        elif op == "DMOVE": s = f"{put(a,r(b))} | {put(c,r(d))}"
        elif op == "GETK": s = put(a, prop(r(c), k(b)))
        elif op == "GET": s = put(a, prop(r(b), r(c)))
        elif op in {"PREPCALLK","PREPCALL"}:
            receiver = r(c)
            fn = prop(receiver, k(b) if op.endswith("K") else r(b))
            tasks[a] = fn
            regs[d] = receiver
            s = put(a, fn)
        elif op in {"CALL","TAILCALL"}:
            fn = tasks.pop(b, r(b))
            s = put(a, f"{fn}({', '.join(r(n) for n in range(c+1,c+d))})")
        elif op in {"SET","NEWSLOT","NEWSLOTA"}:
            s = f"{prop(r(b),r(c))} = {r(d)}"
            if op != "NEWSLOTA" and a != 255: regs[a] = r(d)
        elif op in {"ADD","SUB","MUL","DIV","MOD","EQ","NE","CMP","BITW"}:
            oper = {"ADD":"+","SUB":"-","MUL":"*","DIV":"/","MOD":"%","EQ":"==","NE":"!=","CMP":CMP.get(d,"?"),"BITW":{0:"&",2:"|",3:"^",4:"<<",5:">>",6:">>>"}.get(d,"?")}[op]
            right = k(b) if op in {"EQ","NE"} and d else r(b)
            s = put(a, f"({r(c)} {oper} {right})")
        elif op == "COMPARITH": s = put(a, f"{prop(r((b >> 16) & 65535),r(c))} {chr(d)}= {r(b & 65535)}")
        elif op in {"INC","PINC","INCL","PINCL"}:
            step = d if d < 128 else d - 256
            s = f"{prop(r(b),r(c)) if op in {'INC','PINC'} else r(b)} += {step}"
            regs.pop(a,None)
        elif op in {"NEG","NOT","BWNOT"}: s = put(a,f"{ {'NEG':'-','NOT':'!','BWNOT':'~'}[op]}{r(b)}")
        elif op == "RETURN": s = f"return {r(b)}" if a != 255 else "return"
        elif op == "JMP": s = f"jump {mark}"
        elif op == "JCMP": s = f"if !({r(c)} {CMP.get(d,'?')} {r(a)}) jump {mark}"
        elif op == "JZ": s = f"if !({r(a)}) jump {mark}"
        elif op in {"AND","OR"}:
            s = f"if {'!' if op=='AND' else ''}({r(c)}) jump {mark}, r{a}={r(c)}"
            regs.pop(a,None)
        elif op == "FOREACH": s = f"foreach {r(a)} -> key r{c}, value r{c+1}, end {mark}"
        elif op == "POSTFOREACH": s = f"generator end @{i+b}"
        elif op == "NEWOBJ": s = put(a, {0:"{}",1:"[]",2:"class"}.get(d,"new"))
        elif op == "APPENDARRAY":
            val = [lambda: r(b), lambda: k(b), lambda: str(b), lambda: f32(b), lambda: str(bool(b))]
            s = f"{r(a)} append {val[c]() if c < len(val) else f'({b},{c})'}"
        elif op == "EXISTS": s = put(a, f"({r(c)} in {r(b)})")
        elif op == "CLONE": s = put(a, f"clone {r(b)}")
        elif op == "CLOSURE": s = put(a, f"function[{b}] {p.protos[b].name if 0<=b<len(p.protos) else '?'}")
        elif op == "GETOUTER": s = put(a, out_name(b))
        elif op == "SETOUTER": s = f"{out_name(b)} = {r(c)}"
        elif op == "GETBASE": s = put(a, "base")
        elif op == "LINE": s = f"source line {b}"
        if first <= i and (last is None or i < last):
            target = ">" if i in jump_targets else " "
            if brief:
                if op not in {"LINE","LOAD","LOADINT","LOADFLOAT","LOADBOOL","LOADROOT","LOADNULLS","DLOAD","MOVE","DMOVE","GET","GETK","PREPCALL","PREPCALLK","NEWOBJ","CLOSE","POSTFOREACH"}:
                    print(f"{target}{i:03} {s or op}")
            else:
                print(f"{target}{i:03} {op:11} {a:3} {b:6} {c:3} {d:3}  {s}")

def comparable(left, right, path=""):
    key = f"{path}/{left.name or '[anonymous]'}"
    counts = [0,0,0]
    changes = []
    counts[0] += 1
    if left.instructions != right.instructions or left.params != right.params or left.outers != right.outers or len(left.protos) != len(right.protos):
        counts[1] += 1
        changes.append(("code",key,len(left.instructions),len(right.instructions)))
    if left.literals != right.literals:
        counts[2] += 1
        indices = [i for i,(a,b) in enumerate(zip(left.literals,right.literals)) if a!=b]
        changes.append(("constants",key,len(left.literals),len(right.literals),len(indices)))
    for i,(a,b) in enumerate(zip(left.protos,right.protos)):
        nested, items = comparable(a,b,f"{key}[{i}]")
        counts = [x+y for x,y in zip(counts,nested)]
        changes.extend(items)
    return counts,changes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["list","index","dis","js","compare","check"])
    parser.add_argument("member")
    parser.add_argument("selection", nargs="?", default=".")
    parser.add_argument("--archive", type=pathlib.Path, required=True, help="archive to read")
    parser.add_argument("--overlay", type=pathlib.Path, help="override archive for compare")
    parser.add_argument("--first", type=int,default=0)
    parser.add_argument("--last", type=int)
    parser.add_argument("--brief",action="store_true")
    args = parser.parse_args()
    if (args.action == "compare") != (args.overlay is not None):
        parser.error("compare requires --overlay; other actions take only --archive")
    with zipfile.ZipFile(args.archive) as archive:
        regex = re.compile(args.member, re.I)
        members = [x.filename for x in archive.infolist() if not x.is_dir() and regex.search(x.filename)]
        if not members:
            parser.exit(1, f"No archive members matched {args.member!r}.\n")
        if args.action == "list":
            print("\n".join(members))
            return
        if args.action == "js":
            for name in members:
                print(f"== {name}")
                for i,line in enumerate(archive_member(archive,name).decode("utf-8-sig").splitlines(),1):
                    if re.search(args.selection,line,re.I) and i >= args.first and (args.last is None or i < args.last):
                        print(f"{i:4} {line}")
            return
        if args.action == "compare":
            with zipfile.ZipFile(args.overlay) as override:
                override_names = set(override.namelist())
                for name in members:
                    if name not in override_names:
                        print(f"{name} | absent")
                        continue
                    a = Reader(archive_member(archive,name)).parse()
                    b = Reader(archive_member(override,name)).parse()
                    counts, changes = comparable(a,b)
                    print(f"{name} | prototypes={counts[0]} codeChanged={counts[1]} constantsChanged={counts[2]}")
                    for row in changes:
                        if row[0] == "code" or re.search(args.selection,row[1],re.I): print(" ",*row)
            return
        if args.action == "check":
            matched = parsed = code_count = 0
            failures = []
            for name in members:
                matched += 1
                try:
                    root = Reader(archive_member(archive,name)).parse()
                    code_count += sum(len(p.instructions) for _,p in flat(root))
                    parsed += 1
                except Exception as ex:
                    failures.append((name,str(ex)))
            print(f"matched={matched} parsed={parsed} instructions={code_count} failures={len(failures)}")
            for f in failures: print(*f, sep=" | ")
            if failures or not matched: sys.exit(1)
            return
        wanted = re.compile(args.selection,re.I)
        for name in members:
            root = Reader(archive_member(archive,name)).parse()
            print(f"== {name} [{args.archive}] {root.source}")
            for label,p in flat(root):
                if wanted.search(label) if args.action == "index" else wanted.fullmatch(str(p.name)) or wanted.fullmatch(label):
                    lo=p.instructions_offset
                    hi=lo+len(p.instructions)*8
                    print(f"{label} {p.params} | n={len(p.instructions)} instr=0x{lo:x}..0x{hi:x} proto=0x{p.offset:x}..0x{p.end:x}")
                    if args.action == "dis":
                        disassemble(p,args.first,args.last,args.brief)

if __name__ == "__main__":
    main()
