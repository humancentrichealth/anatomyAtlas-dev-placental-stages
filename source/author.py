# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Wave 67 placental development. Native workflow adapted from Wave 65–66 multi-cavity producers."""
import io
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, unpack_from

HERE = Path(__file__).resolve().parent
SYNTH = Path("C:/github/synth/target-prod/debug/synth.exe")
SYNTH_SHA = "8f482ddbda9bf10644d927b88e6f6a25159f6f4ace2f8bcd087a06382a177e04"
JOB = "DEV-PLACENTAL-STAGES"
PRODUCER = "w67-p5-placental-stages-t1-t3"
ASSET = "urn:qualia:anatomy:medical-atlas:development:placenta:maternal-fetal-chorion-frondosum-amnion-decidua-basalis-and-umbilical-cord-insertion-series-ga08-ga18-ga28-skl2:r2"
SLUG = ASSET.split(":")[-2]
WALL = ASSET + "#uteroplacental-membranes-and-cord-tissue"
CAVITIES = {
    "sac": ("chorionic-amniotic-sac-lumen","Chorionic-amniotic sac lumen"),
    "cord": ("umbilical-two-artery-one-vein-cord-lumen","Umbilical cord vessels: two arteries and one vein"),
    "maternal": ("uteroplacental-decidual-intervillous-chamber","Maternal decidual intervillous chamber"),
}
COPYRIGHT = "Copyright (c) 2026 Timothy Charles Holborn"
LICENSE = "CC BY-NC-ND 4.0"
LICENSE_URI = "https://creativecommons.org/licenses/by-nc-nd/4.0/"
RIGHTS = dict(copyright=COPYRIGHT, license=LICENSE, licenseIri=LICENSE_URI)
NOTICE = f"# {COPYRIGHT}\n# {LICENSE} {LICENSE_URI}\n"
SEAL_DIR = "native-fields"
PLANES = {}
N = 72


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def pin(path, expected=None):
    actual = sha(path)
    if expected and actual != expected:
        raise SystemExit(f"digest mismatch {path}\n expected {expected}\n actual   {actual}")
    return {"path": Path(path).as_posix(), "sha256": actual, "bytes": Path(path).stat().st_size}

def write_text(path, text, overwrite=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        prior = path.read_text(encoding="utf-8")
        if prior != text and not overwrite:
            raise SystemExit(f"refusing to overwrite differing {path}")
        if prior == text:
            return pin(path)
    path.write_text(text, encoding="utf-8", newline="\n")
    return pin(path)

def write_json(path, doc, overwrite=False):
    return write_text(path, json.dumps(doc, indent=2, ensure_ascii=False) + "\n", overwrite=overwrite)

def assemble_vibe(name, keys):
    parts = ",".join(f'{{key: "{key}", mesh: {key}}}' for key in keys)
    return f'let {name} = capability.invoke("hypermedia.manifold.sweep_assembly_profile", {{title: "{name}", parts: [{parts}]}});'

def native(args, log, check=True):
    if sha(SYNTH) != SYNTH_SHA:
        raise RuntimeError("Pinned Synth executable digest changed")
    env = dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result = subprocess.run([str(SYNTH),*map(str,args)],cwd=HERE,env=env,
                            capture_output=True,encoding="utf-8",timeout=2400)
    log.write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"Pinned Synth failed ({result.returncode}), see {log}")
    return result

def invoke(name, operation, args):
    return f'let {name} = capability.invoke("hypermedia.{operation}", {args});'

def seal(scope, resolution):
    return invoke("sealed","manifold.seal_sdf_brick_10d",
                  f'{{mesh:wall_mesh,entity_iri:"{ASSET}",wall_iri:"{WALL}",lumen_iri:"{cavity(scope)}",'
                  f'resolution:{resolution},padding:0.004,narrow_band_voxels:4.0}}')

def preflight(vibe):
    if any(Path(f).parent == HERE.parent.parent for f in re.findall(r'"([^"\n]+\.q42)"', vibe)):
        raise RuntimeError("Vault output resolves to production root")
    denied = r'boolean_3d"\s*,\s*\{[^}]*op\s*:\s*"union"|seal_leaf_assembly_10d|compile_vertebrate_anatomy_10d|import_mesh|fovea_cutter|scale\s*:\s*\[\s*-\d'
    if re.search(denied,vibe):
        raise RuntimeError("Generated Vibe contains a forbidden operation")

def source(blocks, resources, inputs=()):
    files=[f'{{key:"{filename}",resource:{resource}}}' for filename,resource in resources.items()]
    files += [f'{{key:"{name}",kind:"{kind}",input:"{name}"}}' for name,kind in inputs]
    return "\n".join([*blocks,"let mut asset = {files:["+",\n".join(files)+"]};",""])

def execute_vibe(folder,vibe,out,inputs=()):
    folder.mkdir(parents=True,exist_ok=True)
    preflight(vibe)
    file=folder/"source.vibe"
    if file.exists() and file.read_text(encoding="utf-8") != vibe:
        raise RuntimeError(f"Retain existing source and use a new run: {file}")
    if (folder/out).exists():
        if not (folder/"export").is_dir():
            raise RuntimeError(f"Existing native bundle lacks its export: {folder/out}")
        return
    file.write_text(vibe,encoding="utf-8")
    args=["produce","--profile","files","--quality-profile","production16","--source",file]
    for key,kind,path in inputs:
        args.extend(["--input",key,kind,path])
    native([*args,"--out",folder/out,"--export-dir",folder/"export"],folder/"produce.log")

def cavity(scope):
    return ASSET+"#"+CAVITIES[scope][0]



def inspect_leaf(path):
    raw = path.read_bytes()
    if raw[:6] != b"10d\0\2\0":
        raise RuntimeError(f"Expected v2 10D: {path}")
    table, count = unpack_from("<II", raw, 56)
    sections = {}
    for row in range(table, table + count*24, 24):
        offset, length = unpack_from("<II", raw, row+4)
        sections[raw[row]] = raw[offset:offset+length]
    identity = sections[15]
    typed = {unpack_from("<H", identity, row+8)[0]
             for row in range(112, len(identity), 48)}
    mesh = sections[1]
    flags, vertices, triangles = unpack_from("<HxxII", mesh)
    end = 40 + 6*vertices
    points = list(iter_unpack("<HHH", mesh[40:end]))
    faces = [tuple(points[index] for index in tri)
             for tri in iter_unpack("<HHH" if flags & 1 else "<III", mesh[end:])]
    edges = Counter()
    directed = Counter()
    incident = defaultdict(list)
    for index, (a, b, c) in enumerate(faces):
        for vertex in (a, b, c):
            incident[vertex].append(index)
        for edge in ((a,b), (b,c), (c,a)):
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    pending = set(range(len(faces)))
    shells = []
    while pending:
        active = [pending.pop()]
        six_volume = 0
        size = 0
        while active:
            i = active.pop()
            a, b, c = faces[i]
            size += 1
            six_volume += (a[0]*(b[1]*c[2]-b[2]*c[1])
                           - a[1]*(b[0]*c[2]-b[2]*c[0])
                           + a[2]*(b[0]*c[1]-b[1]*c[0]))
            for point in (a, b, c):
                for neighbor in incident[point]:
                    if neighbor in pending:
                        pending.remove(neighbor)
                        active.append(neighbor)
        shells.append({"triangles": size, "signedSixVolumeQuantized": six_volume})
    return {
        "meshTriangles": triangles, "meshVertices": vertices,
        "coordinateWeldedVertices": len(set(points)), "coordinateWeldedEdges": len(edges),
        "coordinateWeldedEulerCharacteristic": len(set(points))-len(edges)+triangles,
        "hasHolo": 0x306 in typed, "hasSdfb": 0x307 in typed and 0x18 in sections,
        "hasCbld": 0x305 in typed, "hasSkl2": 0x10 in sections, "hasAref": 0x301 in typed,
        "boundaryEdges": sum(n == 1 for n in edges.values()),
        "nonmanifoldEdges": sum(n > 2 for n in edges.values()),
        "unbalancedEdges": sum(directed[a,b] != directed[b,a] for a,b in edges),
        "degenerateFaces": sum(len(set(face)) < 3 for face in faces),
        "shells": sorted(shells, key=lambda shell: abs(shell["signedSixVolumeQuantized"]), reverse=True),
    }

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({**RIGHTS,**data},indent=2)+"\n",encoding="utf-8")

def sha_mesh(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    for row in range(table,table+count*24,24):
        if raw[row]==1:
            offset,length=unpack_from("<II",raw,row+4)
            return sha256(raw[offset:offset+length]).hexdigest()
    raise RuntimeError(f"No inline mesh in {path}")

def decode_geometry(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    entry=next(row for row in range(table,table+count*24,24) if raw[row]==1)
    offset,length=unpack_from("<II",raw,entry+4)
    mesh=raw[offset:offset+length]
    flags,_,nv,nt,*bounds=unpack_from("<HHII6f",mesh)
    end=40+nv*6
    coords=[tuple(lo+(hi-lo)*k/65535 for lo,hi,k in zip(bounds[:3],bounds[3:],vertex))
            for vertex in iter_unpack("<HHH",mesh[40:end])]
    faces=list(iter_unpack("<HHH" if flags&1 else "<III",mesh[end:]))
    if len(faces)!=nt:
        raise RuntimeError(f"Unexpected section mesh layout for {path}")
    return coords,faces

def section_contours(mesh, plane, retain_points=False):
    points, faces = mesh
    distances=[sum(a*b for a,b in zip(p,plane))+plane[3] for p in points]
    pivot=max(range(3),key=lambda i:abs(plane[i]))
    u,v=[i for i in range(3) if i != pivot]
    links=defaultdict(set)
    for a,b,c in faces:
        cross=[]
        for i,j in ((a,b),(b,c),(c,a)):
            di,dj=distances[i],distances[j]
            if (di < 0)==(dj < 0):
                continue
            t=di/(di-dj)
            cross.append(tuple(round(points[i][k]+t*(points[j][k]-points[i][k]),8) for k in (u,v)))
        if len(cross)==2 and cross[0] != cross[1]:
            a,b=cross
            links[a].add(b)
            links[b].add(a)
    if any(len(adj)!=2 for adj in links.values()):
        raise ValueError("Non-closed section intersection")
    unseen=set(links)
    rings=[]
    while unseen:
        first=unseen.pop()
        ring=[first]
        prev,current=first,min(links[first])
        while current != first:
            unseen.remove(current)
            ring.append(current)
            prev,current=current,next(p for p in links[current] if p!=prev)
        rings.append(ring)
    def inside(point, ring):
        x,y=point
        return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
                   for a,b in zip(ring,ring[1:]+ring[:1]))%2
    results=[]
    for ring in rings:
        nested=sum(inside(ring[0],other) for other in rings if other is not ring)%2==1
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))/(2*abs(plane[pivot]))
        mins=[min(p[k] for p in ring) for k in range(2)]
        maxs=[max(p[k] for p in ring) for k in range(2)]
        results.append(dict(enclosedPositiveContour=nested,areaM2=area,
                            axes=[u,v],boundsM=[mins,maxs],vertices=len(ring)))
        if retain_points: results[-1]["points"] = ring
    return sorted(results,key=lambda row:-row["areaM2"])



def sub(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def edge_hits(source, target):
    target_a, target_b, target_c = target
    v, w = sub(target_b,target_a), sub(target_c,target_a)
    for a,b in zip(source,source[1:]+source[:1]):
        direction = sub(b,a)
        p = cross(direction,w)
        det = dot(v,p)
        if abs(det) < 1e-17:
            continue
        tvec = sub(a,target_a)
        u = dot(tvec,p)/det
        if not -1e-8 <= u <= 1+1e-8:
            continue
        q = cross(tvec,v)
        h = dot(direction,q)/det
        if h < -1e-8 or h+u > 1+1e-8:
            continue
        t = dot(w,q)/det
        if 1e-6 < t < 1-1e-6:
            return True
    return False


def intersection_screen(mesh):
    from itertools import product
    points,faces = mesh
    index = defaultdict(list)
    size = .003
    triangles = [tuple(points[i] for i in face) for face in faces]
    lower = [tuple(min(p[k] for p in tri) for k in range(3)) for tri in triangles]
    upper = [tuple(max(p[k] for p in tri) for k in range(3)) for tri in triangles]
    crossings = []
    tested = 0
    for i,tri in enumerate(triangles):
        cells = list(product(*(range(math.floor(a/size),math.floor(b/size)+1)
                               for a,b in zip(lower[i],upper[i]))))
        for j in {j for cell in cells for j in index[cell]}:
            other = triangles[j]
            if any(a in other for a in tri):
                continue
            if any(upper[i][k] < lower[j][k] or upper[j][k] < lower[i][k] for k in range(3)):
                continue
            tested += 1
            if edge_hits(tri,other) or edge_hits(other,tri):
                crossings.append([i,j])
        for cell in cells:
            index[cell].append(i)
    return {"testedAabbOverlaps":tested, "properNonAdjacentCrossings":crossings,
            "coordinateToleranceM":.000003}


def section_member(scope):
    return f"{scope}-section-source.10d"


def normalize(plane):
    magnitude=math.sqrt(sum(v*v for v in plane[:3]))
    return [v/magnitude for v in plane]


def read_cbor(stream):
    # QBDL v1 writes a definite-length CBOR footer.
    def take(count):
        data = stream.read(count)
        if len(data) != count:
            raise ValueError("Truncated CBOR footer")
        return data

    header = take(1)[0]
    kind, extra = divmod(header, 32)
    if extra >= 28:
        raise ValueError("Unsupported CBOR header")
    value = extra if extra < 24 else int.from_bytes(take(1 << (extra - 24)), "big")
    if kind == 0:
        return value
    if kind == 1:
        return -1 - value
    if kind == 2:
        return take(value)
    if kind == 3:
        return take(value).decode("utf-8")
    if kind == 4:
        return [read_cbor(stream) for _ in range(value)]
    if kind == 5:
        return {read_cbor(stream): read_cbor(stream) for _ in range(value)}
    if kind == 7 and extra in (20, 21, 22):
        return {20: False, 21: True, 22: None}[extra]
    raise ValueError("Unsupported CBOR type in package index")

def verify_hmc_members(bundle, export, names):
    """Verify native bundle contents against their indexed and exported bytes."""
    verified = {}
    with bundle.open("rb") as stream:
        header = stream.read(64)
        version, flags, count, start, size, total = unpack_from("<HHIQQQ", header, 4)
        if header[:4] != b"QBDL" or version != 1 or total != bundle.stat().st_size or start+size != total:
            raise RuntimeError(f"Invalid QBDL bundle structure: {bundle}")
        stream.seek(start)
        index = io.BytesIO(stream.read(size))
        rows = read_cbor(index)
        entries = {row["key"]:row for row in rows}
        if count != len(entries) or index.tell() != size:
            raise RuntimeError(f"Invalid QBDL member index: {bundle}")
        for name in names:
            key = "outputs/" + name
            row = entries[key]
            offset,length = row["offset"],row["length"]
            if offset < 64 or offset%(4096 if flags & 1 else 64) or offset+length > start:
                raise RuntimeError(f"Invalid QBDL member extent: {key}")
            stream.seek(offset)
            data = stream.read(length)
            digest = sha256(data).hexdigest()
            if digest != bytes(row["sha256"]).hex() or digest != sha(export/name):
                raise RuntimeError(f"QBDL member digest mismatch: {key}")
            verified[key] = digest
    return verified


def renderer_graph(field):
    from collections import deque
    from functools import lru_cache
    from itertools import product
    raw=field.read_bytes()
    version,encoding,count=unpack_from("<HBxI",raw,4)
    if raw[:4]!=b"SDFB" or version not in (2,3) or encoding!=1:
        raise ValueError(f"Unrecognized signed field: {field}")
    origin=unpack_from("<3f",raw,12)
    bases=unpack_from("<3f",raw,24)
    scale=unpack_from("<f",raw,36)[0]
    stride=(len(raw)-64)//count
    bricks={}
    for start in range(64,len(raw),stride):
        x,y,z,level=unpack_from("<IIIB",raw,start)
        bricks[level,x,y,z]=start+64
    top=max(k[0] for k in bricks)
    size=[(n*8-1)*2**top+1 for n in unpack_from("<3I",raw,40)]
    spacing=[d/2**top for d in bases]
    @lru_cache(maxsize=200000)
    def sdf(p, level=top):
        x,y,z=p
        key=(level,x//8,y//8,z//8)
        if key in bricks:
            return unpack_from("<h",raw,bricks[key]+2*(x%8+8*(y%8)+64*(z%8)))[0]*scale
        if level==0:
            return 32767*scale
        axes=[[(v//2,1.)] if not v%2 else [(v//2,.5),(v//2+1,.5)] for v in p]
        return sum(wx*wy*wz*sdf((i,j,k),level-1)
                   for (i,wx),(j,wy),(k,wz) in product(*axes))
    def cell(p):
        return tuple(max(0,min(n-1,round((w-o)/d)))
                     for w,o,d,n in zip(p,origin,spacing,size))
    def metres(p):
        return tuple(o+i*d for i,o,d in zip(p,origin,spacing))
    steps=[tuple(s*v for v in edge) for edge in product((0,1),repeat=3) if any(edge) for s in (-1,1)]
    def trace(a,b,permit):
        parent={a:None}
        queue=deque((a,))
        while queue:
            current=queue.popleft()
            if current==b:
                steps_taken=[]
                while current is not None:
                    steps_taken.append(current)
                    current=parent[current]
                return steps_taken[::-1]
            for edge in steps:
                p=tuple(i+j for i,j in zip(current,edge))
                if (p not in parent and all(0<=i<n for i,n in zip(p,size)) and permit(metres(p)) and sdf(p)>0):
                    parent[p]=current
                    queue.append(p)
        raise RuntimeError(f"Renderer positive path absent from {metres(a)} to {metres(b)}")


    def region(seed):
        if sdf(seed)<=0:
            raise RuntimeError(f"Expected positive lumen at {metres(seed)}, got {sdf(seed)}")
        visited={seed}
        queue=deque((seed,))
        while queue:
            p=queue.popleft()
            for e in steps:
                q=tuple(a+b for a,b in zip(p,e))
                if q not in visited and all(0<=a<b for a,b in zip(q,size)) and sdf(q)>0:
                    visited.add(q)
                    queue.append(q)
        return visited

    def boundary(cells):
        return any(any(a in (0,n-1) for a,n in zip(point,size)) for point in cells)

    def sample(point):
        node=cell(point)
        return {"nearestNodeM":metres(node),"signedDistanceM":sdf(node)}

    if field.name=="cord.sdfb":
        detected={}
        centers=[]
        for key in VESSELS:
            initial=vessel_ring(.024,key,18)
            final=vessel_ring(.051,key,18)
            point=lambda row:tuple(sum(p[k] for p in row)/len(row) for k in range(3))
            low,high=cell(point(initial)),cell(point(final))
            comp=region(low)
            if high not in comp or boundary(comp) or any(comp & other for other in centers):
                raise RuntimeError(f"Umbilical {key} failed independent internal 14-edge connectivity")
            centers.append(comp)
            path=trace(low,high,lambda _:True)
            detected[key]={"positiveNodes":len(comp),"routeM":[metres(p) for p in path],
                           "minimumPositiveNodeM":min(sdf(x) for x in path)}
        tissues={"WhartonsJellyPosterior":sample((-.037,.035,.010)),
                 "distalCropBoundary":sample((-.023,.058,.012))}
        if not all(v["signedDistanceM"]<0 for v in tissues.values()):
            raise RuntimeError(f"Cord tissue witness missing: {tissues}")
        regions={"independentVesselComponents":detected,"negativeTissueWitnesses":tissues}
    else:
        amnion=region(cell((.029,.061,.016)))
        maternal=region(cell((-.019,-.021,-.056)))
        if amnion & maternal or boundary(amnion) or boundary(maternal):
            raise RuntimeError("Primary signed sac and maternal chamber touch one another or exterior")
        septum=[sample((.022,y,.009)) for y in (-.005,-.001,.002)]
        if not any(d["signedDistanceM"]<0 for d in septum):
            raise RuntimeError("Chorionic plate gap lacks a negative tissue witness")
        details={}
        for key in VESSELS:
            row=vessel_ring(.035,key,18)
            point=tuple(sum(p[k] for p in row)/len(row) for k in range(3))
            node=cell(point)
            details[key]={"sample":sample(point),"sharesAmnioticSignedComponent":node in amnion,
                          "sharesMaternalSignedComponent":node in maternal}
            if node in amnion and sdf(node)>0:
                witness=trace(node,cell((.029,.061,.016)),lambda _:True)
                details[key]["pathToOffTargetAmnioticWitnessM"]=[metres(p) for p in witness]
        regions={"amnioticPositiveNodes":len(amnion),"maternalPositiveNodes":len(maternal),
                 "separateInternalComponents":True,"plateTissueWitnesses":septum,
                 "finiteGridCordVesselChecks":details}
    return {"sha256":sha(field),"dimensions":size,"spacingM":spacing,"refinementLevel":top,
            "neighborCount":len(steps),**regions}


def q(value):
    return json.dumps(value,ensure_ascii=False)


def numseq(items):
    return "["+", ".join(f"{v:.9f}".rstrip("0").rstrip(".") if v else "0" for v in items)+"]"


def selected_field_folder(attempt, scope):
    """Pinned descriptor sources use a bounded decoder lattice."""
    return attempt/SEAL_DIR/scope


def primary_field_folder(attempt):
    # The refined field is a valid signed diagnostic but exceeds the pinned native decoder buffer.
    return selected_field_folder(attempt,"sac")

def descriptor_pass(attempt, cuts):
    folder=attempt/"native-descriptors-b"
    blocks=[f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}",'requires [capability("capability.invoke")];']
    inputs={}
    resources={}
    for i,(key,row) in enumerate(cuts.items()):
        scope=row["scope"]
        filename=section_member(scope)
        inputs[filename]=(filename,"10d",selected_field_folder(attempt,scope)/"export"/filename)
        binding=f"descriptor_{i}"
        blocks.append(invoke(binding,"manifold.configure_interactive_cutaway",
                             '{source:'+q(filename)+',plane_abcd:'+numseq(row["plane"])+'}'))
        resources["sections/"+key+".json"]=binding+".descriptor"
    execute_vibe(folder,source(blocks,resources),SLUG+".hmc",list(inputs.values()))
    return folder/"export"


def sparql(vault,query,log,limit=1500):
    ret=native(["sparql","--vault",vault,"--query",query,"--limit",limit,"--format","json"],log)
    return json.loads(ret.stdout)["bindings"]


def confirm_identity(run):
    results={}
    for key,base,vault,items in (("fma",FMA_BASE,FMA_VAULT,FMA_IDENTITIES),
                                 ("uberon",UBERON_BASE,UBERON_VAULT,UBERON_IDENTITIES)):
        check={}
        for number,label in items.items():
            iri=base+str(number)
            rows=sparql(vault,f"SELECT ?label WHERE {{ <{iri}> <http://www.w3.org/2000/01/rdf-schema#label> ?label }}",
                        run/f"{key}-{number}-label.log",16)
            labels=[row["?label"] for row in rows]
            if not any(value.split("@",1)[0]==label for value in labels):
                raise RuntimeError(f"Pinned source IRI {iri} expected {label}: {labels}")
            check[iri]=labels
        results[key]={"vault":pin(vault),"labels":check}
    save(run/"identity.json",{"ontologyReadback":results,"pinnedSynth":pin(SYNTH,SYNTH_SHA)})
    return results


LABEL = "Maternal–fetal placental, membrane and three-vessel cord insertion series, GA08–GA28"
NS = "https://schema.qualiadb.org/medical-atlas#"
FMA_VAULT = Path("C:/github/ontology/biomedical/FMA/fma.q42")
UBERON_VAULT = Path("C:/github/ontology/biomedical/uberon/uberon.q42")
FMA_BASE = "http://purl.org/sig/ont/fma/fma"
UBERON_BASE = "http://purl.obolibrary.org/obo/UBERON_"
FMA_IDENTITIES = {63934:"Placenta",80223:"Amnion",85541:"Umbilical cord",
                  18820:"Umbilical artery",70317:"Umbilical vein",323121:"Chorion laeve",
                  86477:"Decidua basalis",86478:"Decidua capsularis",323114:"Intervillous space"}
UBERON_IDENTITIES = {"0001987":"placenta","0000305":"amnion","0002331":"umbilical cord",
                     "0000453":"decidua basalis","8600025":"intervillous space"}
PREFIX = NOTICE+f"""@prefix a: <{NS}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix fma: <{FMA_BASE}> .
@prefix uberon: <{UBERON_BASE}> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
"""


def frag(key):
    return f"<{ASSET}#{key}>"


def cavity_iri_gate(run,cuts,attempt):
    export=run/"export"
    leaf=export/(SLUG+".10d")
    raw=leaf.read_bytes()
    table,count=unpack_from("<II",raw,56)
    sections={}
    for row in range(table,table+count*24,24):
        offset,length=unpack_from("<II",raw,row+4)
        sections[raw[row]]=raw[offset:offset+length]
    semantic_sections={k:len(v) for k,v in sections.items() if b"CBLD" in v}
    semantic_blob=b"".join(sections[k] for k in semantic_sections)
    strings={scope:cavity(scope).encode() in raw for scope in CAVITIES}
    semantic_strings={scope:cavity(scope).encode() in semantic_blob for scope in CAVITIES}
    reports={}
    for name,row in cuts.items():
        desc=export/"sections"/(name+".json")
        source_10d=export/section_member(row["scope"])
        data=json.loads(desc.read_bytes())
        groups={group["surface_region"]:group["iri"] for group in data["pick_groups"] if group["index_count"]>0}
        valid=(groups.get(2)==cavity(row["scope"]) and groups.get(1)==WALL and
               data["source_sha256"]==sha(source_10d) and data["lumen_triangles"]>=350 and
               data["cut_wall_triangles"]>=200)
        reports[name]={**row,"label":CUT_LABELS[name][0],"reason":CUT_LABELS[name][1],
                       "pass":valid,"wallTriangles":data["cut_wall_triangles"],
                       "lumenTriangles":data["lumen_triangles"],"pickGroups":groups,
                       "source":pin(source_10d),"descriptor":pin(desc)}
    raw_geo=json.loads((attempt/"plane-registration.json").read_bytes())["exactControls"]
    exact={name:{"plane":plane,"contours":raw_geo[name],
                 "lumenPickEnabled":False,"case":"full-GA18-mixed-parent"} for name,plane in EXACT_PLANES.items()}
    vessel_ids={key:(ASSET+"#"+key).encode() in semantic_blob
                for key in ("umbilical-artery-a","umbilical-artery-b","umbilical-vein")}
    passed=(all(strings.values()) and all(semantic_strings.values()) and all(vessel_ids.values())
            and all(report["pass"] for report in reports.values()))
    save(run/"cavity-iri-gate.json",{"pass":passed,"primaryStringTable":strings,
         "primaryCbldStrings":semantic_strings,"semanticSectionTags":list(semantic_sections),
         "sections":reports,"exactControls":exact,"primaryThreeVesselCbldIds":vessel_ids})
    if not passed:
        raise RuntimeError(f"Native cutaway semantic gate failed, strings {strings}, CBLD {semantic_strings}")
    return reports


def reopen_overlay(run):
    strict=run/"strict"
    strict.mkdir(exist_ok=True)
    main=run/f"{SLUG}.hmc"
    replay=strict/main.name
    if not replay.exists():
        native(["produce","--reopen",main,"--out",replay,"--export-dir",strict/"export"],run/"reopen.log")
    if sha(replay)!=sha(main):
        raise RuntimeError("Strict replay digest differs from canonical HMC")
    return replay


def preview_overlay(run):
    dest=run/"preview"
    if not dest.exists():
        native(["preview","--asset",run/"export"/(SLUG+".10d"),"--out",dest,"--hmc",run/(SLUG+".hmc"),
                "--asset-key",f"outputs/{SLUG}.10d"],run/"preview.log")
    for view in ("front","side","three-quarter"):
        if not (dest/f"{view}-view-assumed.png").is_file():
            raise RuntimeError(f"Missing native {view} view")
    return dest


def verify_overlay(run):
    result=native(["verify-outputs",run/"export"],run/"verify.log")
    report=json.loads(result.stdout)
    if report["overall_technical_status"]!="pass":
        raise RuntimeError("Native output verification failed")
    return report


def validate_overlay(run,metrics):
    model_inputs={
        "height_or_length_m":(.162,"Derived"),
        "body_mass_kg":("Unspecified for local specimen","ModelAssumption"),
        "cortical_bmd_g_cm3":("Unspecified for nonosseous specimen","ModelAssumption"),
        "kinematic_solver_regime":("SKL2 declarative placental expansion anchor registration","ModelAssumption"),
        "joint_swing_twist_limits":([.16,.16,-.16,.16],"ModelAssumption"),
        "musculotendon_actuation_pathways":("Unspecified for a placental teaching preparation","ModelAssumption"),
        "multiscale_strata_l0_l6":(["L0","L1","L2","L3","L4","L5","L6QuantumPhysics"],"Derived"),
    }
    fields=[{"name":key,"value":value,"claim_basis":basis} for key,(value,basis) in model_inputs.items()]
    payload={"subject_class":"HumanAnatomy","asset_10d_path":str(run/"export"/(SLUG+".10d")),
             "fields":fields,"data_ttl":(run/"element.n3").read_text(encoding="utf-8"),
             "shapes_ttl":(run/"element.shacl.ttl").read_text(encoding="utf-8")}
    save(run/"parameter-ledger.json",{"subjectClass":"HumanAnatomy","fields":fields,"measuredGeometry":metrics,
                                     "unknowns":list(CAVEATS)})
    init={"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":PRODUCER,"version":"1"}}
    requests=[
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":init},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"synth_validate_model","arguments":payload}},
    ]
    env=dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result=subprocess.run([str(SYNTH),"mcp"],cwd=HERE,env=env,input="\n".join(map(json.dumps,requests))+"\n",
                          capture_output=True,encoding="utf-8",timeout=180,check=True)
    (run/"validate.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    response=next(row["result"] for row in map(json.loads,result.stdout.splitlines()) if row.get("id")==2)
    data=response.get("structuredContent")
    if data is None:
        data=json.loads(response["content"][0]["text"])
    if response.get("isError") or data.get("status")!="pass" or not data["shacl_extension_validation"]["conforms"]:
        raise RuntimeError("Native HumanAnatomy and SHACL conformance failed")
    return data




def verify_graphs(run,cuts):
    iri=lambda p:f"<{NS}{p}>"
    queries={
        "cavities":f"SELECT ?lumen WHERE {{ <{ASSET}> {iri('namedCavity')} ?lumen }}",
        "sections":f"SELECT ?section ?lumen ?plane ?hash WHERE {{ ?section {iri('intendedLumen')} ?lumen . ?section {iri('planeABCD')} ?plane . ?section {iri('sourceSHA256')} ?hash }}",
        "control":f"SELECT ?section ?alt WHERE {{ ?section {iri('isolatingAlternative')} ?alt }}",
        "stages":f"SELECT ?stage ?member WHERE {{ ?stage {iri('stageNativeMember')} ?member }}",
        "triples":"SELECT ?s ?p ?o WHERE { ?s ?p ?o }",
    }
    results={}
    for stem in ("element",SLUG):
        results[stem]={key:sorted(sparql(run/f"{stem}.q42",query,run/f"sparql-{stem}-{key}.log"),key=lambda r:json.dumps(r,sort_keys=True)) for key,query in queries.items()}
    doc=results["element"]
    sections={(ASSET+"#"+key,cavity(row["scope"]),numseq(row["plane"]),
               sha(run/"export"/section_member(row["scope"]))) for key,row in cuts.items()}
    actual={(row["?section"],row["?lumen"],row["?plane"],row["?hash"]) for row in doc["sections"]}
    passed=(results["element"]==results[SLUG] and sections==actual and len(doc["cavities"])==3 and
            len(doc["control"])==3 and len(doc["stages"])==3)
    save(run/"semantic-parity.json",{"parity":passed,"queryResults":{k:v for k,v in doc.items() if k!="triples"},
         "triples":len(doc["triples"]),"vaults":{key:pin(run/f"{key}.q42") for key in results}})
    if not passed:
        raise RuntimeError("Q42 cavity and section parity failed")



STAGES={
    8: {"scale":(.50,.56,.52),"sac":.78,"plate":.73,"rim":.80,"cord":.76,"membranes":"separate"},
    18:{"scale":(1.,1.,1.),"sac":1.,"plate":1.,"rim":1.,"cord":1.,"membranes":"apposed"},
    28:{"scale":(1.29,1.26,1.30),"sac":1.04,"plate":1.13,"rim":1.10,"cord":1.11,"membranes":"apposed"},
}
VESSELS={
    "artery_a":(-.0085,.0020,.00345,.00320),
    "artery_b":(.0058,.0077,.00360,.00330),
    "vein":(.0040,-.0068,.00545,.00490),
}
CORD_CROP=(.019,.056)
CORD_CUT=.035


def scaled(rows,stage):
    return [[tuple(a*b for a,b in zip(point,STAGES[stage]["scale"])) for point in row] for row in rows]


def ring(y,xc,zc,rx,rz,relief=0,phase=0):
    result=[]
    for i in range(N):
        t=math.tau*i/N
        m=1+relief*(.46*math.cos(5*t+.2+phase)+.32*math.sin(3*t-.4)+.19*math.cos(8*t+.15))
        result.append((xc+rx*m*math.cos(t),y,zc+rz*m*math.sin(t)))
    return result


def loft(name,rings,stage,invert=False,caps=False,samples=2):
    rows=scaled(rings[::-1] if invert else rings,stage)
    points=json.dumps([[[round(v,9) for v in p] for p in r] for r in rows],separators=(",",":"))
    return invoke(name,"manifold.loft",
                  f'{{sections:{points},interpolation:"cubic",samples:{samples},caps:{str(caps).lower()}}}')


def joined(blocks,name,parts):
    blocks.append(assemble_vibe(name+"_joined",parts))
    blocks.append(invoke(name,"manifold.realize_instances",
                          '{instances:{prototype:'+name+'_joined.mesh,points:[[0,0,0]]}}'))


def tapered_end(blocks,key,b,center,sign,stage,invert=True):
    pole=[center]*len(b)
    rows=[pole,b] if sign<0 else [b,pole]
    blocks.append(loft(key,rows,stage,invert=invert,samples=1))
    blocks.append(invoke(key+"_clean","manifold.realize_instances",
                         '{instances:{prototype:'+key+',points:[[0,0,0]]}}'))
    return key+"_clean"


def cord_center(y,stage):
    if stage==8:
        return (-.022+.004*math.sin(22*y),.010+.073*y)
    return (-.025+.0046*math.sin(42*y+.18),.009+.074*y+.0018*math.sin(21*y))


def cord_ring(y,stage):
    cx,cz=cord_center(y,stage)
    scale=STAGES[stage]["cord"]
    rr=.0187*(1+.045*math.sin(54*y+.25))
    if y<.017:
        rr+=.0029*max(0,(.017-y)/.017)
    if y>.057:
        rr*=1-.70*min(1,(y-.057)/.013)
    return ring(y,cx,cz,rr*scale,rr*.94*scale,.075,19*y)


def vessel_ring(y,key,stage,taper=1.):
    u,v,rx,rz=VESSELS[key]
    scale=STAGES[stage]["cord"]
    theta=16*y-.45 if stage!=8 else 11*y-.24
    cx,cz=cord_center(y,stage)
    dx=scale*(u*math.cos(theta)-v*math.sin(theta))
    dz=scale*(u*math.sin(theta)+v*math.cos(theta))
    return ring(y,cx+dx,cz+dz,rx*scale*taper,rz*scale*taper,.042)


def envelope(stage):
    sw=STAGES[stage]
    profiles=[
        (-.040,0,-.023,.036,.025,.08),(-.037,0,-.023,.069,.051,.18),
        (-.031,0,-.020,.087,.068,.23),(-.025,-.002,-.016,.094,.078,.28),
        (-.017,-.002,-.015,.096,.080,.23),(-.008,-.001,-.009,.089,.075,.21),
        (.002,-.002,-.001,.083,.069,.14),(.015,-.002,.004,.080,.061,.10),
        (.033,-.003,.008,.082,.060,.07),(.056,-.003,.010,.083,.057,.06),
        (.077,-.003,.013,.076,.052,.06),(.098,-.002,.014,.061,.044,.06),
        (.111,-.001,.014,.045,.035,.07),(.119,0,.012,.025,.022,.06),
        (.122,0,.011,.008,.008,.02),
    ]
    result=[]
    for y,x,z,rx,rz,detail in profiles:
        width=sw["plate"] if y<0 else sw["rim"]+.045*(1-sw["rim"])*math.sin(10*y)
        if stage==8 and y>0:
            width+=.14*math.exp(-((y-.049)/.025)**2)
        if stage==28 and y>0:
            width=1.04
        result.append(ring(y,x,z,rx*width,rz*width,detail if stage!=28 or y>0 else detail*1.24))
    return result


def sac_rows(stage):
    sx=STAGES[stage]["sac"]
    start=.009 if stage!=8 else .014
    top=.108 if stage!=8 else .096
    sac_profiles=[
       (start,-.006,.011,.052,.040,.08),(.027,-.005,.011,.064,.045,.075),
       (.048,-.004,.013,.068,.047,.055),(.069,-.003,.015,.065,.044,.06),
       (.087,-.002,.016,.055,.038,.06),(.101,-.001,.014,.035,.027,.05),
       (top,0,.014,.018,.016,.04),
    ]
    if stage==8:
        sac_profiles=sac_profiles[:-2]+[(.089,-.004,.013,.033,.026,.05),(top,-.004,.013,.012,.010,.04)]
    cup=[ring(y,x,z,rx*sx,rz*sx,detail) for y,x,z,rx,rz,detail in sac_profiles]
    return cup,sac_profiles


def sac_and_cord(blocks,stage):
    # The cavity boundary starts at the cord's specimen tip, runs down the cord,
    # then spreads continuously over the chorionic plate and up the amniotic wall.
    cup,sac_profiles=sac_rows(stage)
    cord_ys=[.006,.012,.017,.019,.025,.031,.035,.041,.049,.056,.060,.065,.069]
    cord=[cord_ring(y,stage) for y in cord_ys]
    foot=cord[0]
    plate=[foot]
    for f in (.27,.55,.78):
        plate.append([tuple((1-f)*a+f*b for a,b in zip(p,q)) for p,q in zip(foot,cup[0])])
    plate.append(cup[0])
    names=["sac_cord_surface","implantation_fetal_plate","amniotic_inner_wall"]
    blocks.append(loft(names[0],cord[::-1],stage,invert=True))
    blocks.append(loft(names[1],plate,stage,invert=True))
    blocks.append(loft(names[2],cup,stage,invert=True))
    cx,cz=cord_center(.069,stage)
    names.append(tapered_end(blocks,"cord_tip",cord[-1],(cx,.071,cz),-1,stage,True))
    names.append(tapered_end(blocks,"amniotic_crown",cup[-1],
                           (sac_profiles[-1][1],sac_profiles[-1][0]+.002,sac_profiles[-1][2]),1,stage,True))
    joined(blocks,"sac_inner",names)
    return "sac_inner"


def intervillous(blocks,stage):
    d=STAGES[stage]["plate"]
    profiles=[(-.032,-.001,-.024,.028,.022,.12),(-.029,-.001,-.022,.047,.038,.20),
              (-.024,-.002,-.020,.067,.052,.20),(-.019,-.004,-.019,.071,.058,.23),
              (-.014,-.004,-.019,.067,.056,.22),(-.010,-.004,-.018,.058,.048,.20)]
    bowl=[ring(y,x,z,rx*d,rz*d,relief) for y,x,z,rx,rz,relief in profiles]
    # Chorionic rooted villous projection based on the registered Wave 65 topology.
    stem=[
      ring(-.0094,.006,-.020,.016*d,.013*d,.30,0.3),
      ring(-.013,.008,-.021,.012*d,.010*d,.32,0.4),
      ring(-.017,.007,-.021,.0135*d,.0095*d,.41,.7),
      ring(-.021,.006,-.020,.010*d,.0083*d,.40,1.0),
      ring(-.024,.005,-.019,.006*d,.0058*d,.35,1.3),
      ring(-.027,.004,-.019,.0024*d,.0021*d,.20,1.5),
    ]
    shoulder=[bowl[-1]]
    for f in (.30,.60,.83):
        shoulder.append([tuple((1-f)*a+f*b for a,b in zip(p,q)) for p,q in zip(bowl[-1],stem[0])])
    shoulder.append(stem[0])
    parts=["intervillous_side","chorionic_roof","villous_relief"]
    blocks.append(loft(parts[0],bowl,stage,invert=True))
    blocks.append(loft(parts[1],shoulder,stage,invert=True))
    blocks.append(loft(parts[2],stem,stage,invert=True))
    parts.append(tapered_end(blocks,"maternal_floor_cap",bowl[0],(-.001,-.033,-.024),-1,stage))
    parts.append(tapered_end(blocks,"maternal_villus_tip",stem[-1],(.004,-.0276,-.019),1,stage))
    joined(blocks,"maternal_inner",parts)
    return "maternal_inner"


def vessel_parts(blocks,stage,local=False):
    suffix="local" if local else "attached"
    parts=[]
    stations=[.019,.025,.031,.035,.041,.049,.056] if local else [.006,.012,.017,.019,.025,.031,.035,.041,.049,.056,.060]
    for key in VESSELS:
        rows=[vessel_ring(y,key,stage,1 if local or y not in (stations[0],stations[-1]) else .53)
              for y in stations]
        name=key+"_"+suffix
        blocks.append(loft(name,rows,stage,invert=True,caps=True))
        parts.append(name)
    return parts


def geometry(stage,components=False,local=False):
    blocks=[f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}",'requires [capability("capability.invoke")];',
            f"// Local maternal/fetal axis +Y. GA{stage:02d} uses obstetric age."]
    if local:
        rails=[cord_ring(y,stage) for y in (.016,.019,.025,.031,.035,.041,.049,.056,.059)]
        blocks.append(loft("cord_local_shell",rails,stage,caps=True))
        vessels=vessel_parts(blocks,stage,True)
        joined(blocks,"wall_mesh",["cord_local_shell",*vessels])
        if components:
            joined(blocks,"vessels_probe",vessels)
        return blocks
    blocks.append(loft("maternal_fetal_envelope",envelope(stage),stage,caps=True))
    amnion=sac_and_cord(blocks,stage)
    maternal=intervillous(blocks,stage)
    vessels=vessel_parts(blocks,stage)
    parts=["maternal_fetal_envelope",amnion,maternal,*vessels]
    if stage==8:
        crescent=[ring(y,x,z,rx,rz,.15) for y,x,z,rx,rz in [
             (.024,.058,.010,.003,.005),(.030,.061,.011,.005,.009),
             (.042,.062,.012,.0055,.011),(.052,.063,.012,.0055,.011),
             (.065,.058,.012,.0045,.009),(.072,.054,.011,.003,.005)]]
        blocks.append(loft("extraembryonic_coelom",crescent,stage,invert=True,caps=True))
        parts.append("extraembryonic_coelom")
    joined(blocks,"wall_mesh",parts)
    if components:
        joined(blocks,"vessels_probe",vessels)
    return blocks


def geometry_probe(attempt,stage,local=False):
    folder=attempt/("cord-local-probe" if local else f"ga{stage:02d}-geometry")
    blocks=geometry(stage,components=True,local=local)
    members={"wall":"wall_mesh","vessels":"vessels_probe"}
    if not local:
        members.update({"sac":"sac_inner","maternal":"maternal_inner"})
        if stage==8:
            members["coelom"]="extraembryonic_coelom"
    resources={}
    for name,mesh in members.items():
        blocks.append(invoke("leaf_"+name,"manifold.compile_10d",'{mesh:'+mesh+',entity_iri:'+q(ASSET+"#"+name)+'}'))
        resources[name+".10d"]="leaf_"+name
    execute_vibe(folder,source(blocks,resources),"geometry.hmc")
    return folder


def candidate_planes():
    return {
        "midsagittal-cord-insertion-oblique":("midsagittal-cord-insertion","sac",normalize((1,.80,0,-.061))),
        "coronal-chorion-decidua-basalis-posterior":("coronal-chorion-decidua-basalis","maternal",[0,0,1,.057]),
        "axial-three-vessel-umbilical-cord":("axial-three-vessel-umbilical-cord","cord",[0,1,0,-CORD_CUT]),
    }


EXACT_PLANES={
    "midsagittal-cord-insertion":[1,0,0,0],
    "coronal-chorion-decidua-basalis":[0,0,1,0],
    "axial-three-vessel-umbilical-cord":[0,1,0,-CORD_CUT],
}


def registered_planes(attempt):
    gross=attempt/"ga18-geometry"/"export"
    local=attempt/"cord-local-probe"/"export"
    refs={k:decode_geometry(gross/(k+".10d")) for k in ("sac","maternal","vessels")}
    targets={key:{scope:section_contours(mesh,plane) for scope,mesh in refs.items()}
             for key,plane in EXACT_PLANES.items()}
    results={}
    for key,(roster,scope,plane) in candidate_planes().items():
        observed={name:section_contours(mesh,plane) for name,mesh in refs.items()}
        if scope=="cord":
            loops=section_contours(decode_geometry(local/"vessels.10d"),plane)
            if len(loops)!=3 or len(observed["vessels"])!=3:
                raise RuntimeError(f"Native cord must show exactly three true vessel loops: {observed}")
            if any(abs(a["areaM2"]-b["areaM2"])>1e-7 for a,b in zip(loops,observed["vessels"])):
                raise RuntimeError("Local cord contours do not register to the primary vessel geometry")
        elif not observed[scope] or any(v for name,v in observed.items() if name!=scope):
            raise RuntimeError(f"Plane {key} crosses the wrong compartment: {observed}")
        results[key]={"roster":roster,"scope":scope,"plane":plane,"registration":observed,
                      "angleDegrees":math.degrees(math.acos(min(1.,dot(plane[:3],EXACT_PLANES[roster][:3])))),
                      "offsetM":-plane[3]}
    save(attempt/"plane-registration.json",{"exactControls":targets,"selected":results})
    return results,targets


def metrology(attempt,stage,local=False):
    folder=geometry_probe(attempt,stage,local)
    file=folder/"export"/"wall.10d"
    stats=inspect_leaf(file)
    intersections=intersection_screen(decode_geometry(file))
    save(folder/"geometry-receipt.json",{"asset":pin(file),"stats":stats,"globalIntersectionScreen":intersections})
    if any(stats[k] for k in ("boundaryEdges","nonmanifoldEdges","unbalancedEdges","degenerateFaces")) or intersections["properNonAdjacentCrossings"]:
        raise RuntimeError(f"GA{stage:02d} geometry gate failed: {folder/'geometry-receipt.json'}")
    return folder


def rig_source():
    children=[(cavity(scope),.030,.09) for scope in CAVITIES]
    children.extend((ASSET+"#"+name,.025,.12) for name in ("chorionic-plate","decidua-basalis","whartons-jelly",
                     "umbilical-artery-a","umbilical-artery-b","umbilical-vein","GA08","GA18","GA28"))
    joints=[f'{{iri:"{ASSET}",swing_twist_rad:[0.0,0.0,0.0,0.0]}}']
    for iri,length,swing in children:
        joints.append(f'{{iri:"{iri}",parent:0,bone_length_m:{length},'
                      f'swing_twist_rad:[{swing},{swing},-{swing},{swing}],'
                      'epistemic_tier:6,observation_method:0,confidence_q8:128}')
    return invoke("rigged","kinetics.compile_skl2_rig","{source:sealed.asset,joints:["+",".join(joints)+"]}")


def field_zone(attempt,scope,refined=False):
    folder=attempt/SEAL_DIR/("sac-refined" if refined else scope)
    blocks=geometry(18,local=scope=="cord")
    op=seal(scope,56 if scope=="sac" else 48)
    if refined:
        op=op[:-3] + ",refinement_bounds:[[-0.031,0.049,0.001],[-0.004,0.074,0.033]]});"
    blocks.append(op)
    outputs={section_member(scope):"sealed.asset",scope+".sdfb":"sealed.field"}
    if scope=="sac":
        blocks.append(rig_source())
        outputs[SLUG+".10d"]="rigged.container_10d"
        outputs[SLUG+".sdfb"]="sealed.field"
    execute_vibe(folder,source(blocks,outputs),"field.hmc")


def main():
    attempt=HERE/"attempt-b"
    action=sys.argv[1] if len(sys.argv)>1 else "ga18"
    if action=="sac-refined":
        field_zone(attempt,"sac",refined=True)
    elif action in CAVITIES:
        field_zone(attempt,action)
    elif action=="cord-geometry":
        metrology(attempt,18,local=True)
    elif action=="planes":
        registered_planes(attempt)
    else:
        metrology(attempt,int(action[2:]))





def sector_leaf(name,rings,stage,low,high,samples=2):
    def arc(row,delta):
        cx=sum(p[0] for p in row)/len(row)
        cz=sum(p[2] for p in row)/len(row)
        result=[]
        for n in range(-8,9):
            x,y,z=row[n%len(row)]
            width=math.hypot(x-cx,z-cz)
            result.append((x+delta*(x-cx)/width,y,z+delta*(z-cz)/width))
        return result
    rows=[arc(row,high)+arc(row,low)[::-1] for row in rings]
    return loft(name,rows,stage,caps=True,samples=samples)


def coelom_profile():
    return [ring(y,x,z,rx,rz,.15) for y,x,z,rx,rz in [
        (.024,.058,.010,.003,.005),(.030,.061,.011,.005,.009),
        (.042,.062,.012,.0055,.011),(.052,.063,.012,.0055,.011),
        (.065,.058,.012,.0045,.009),(.072,.054,.011,.003,.005)]]


def stage_dissection(attempt,stage):
    folder=attempt/f"ga{stage:02d}-dissection-b"
    blocks=geometry(stage)
    cut_z=STAGES[stage]["scale"][2]*.011
    blocks.append(invoke("laminar_view","manifold.bisect_plane",
                         '{mesh:wall_mesh,plane_origin:'+numseq([0,0,cut_z])+
                         ',plane_normal:[0,0,1],clear_outer:true,clear_inner:false,fill_cap:false}'))
    blocks.append(invoke("sectioned_stage","manifold.compile_10d",
                         '{mesh:laminar_view,entity_iri:'+q(ASSET+f"#GA{stage:02d}-section")+'}'))
    resources={"registered-dissection.10d":"sectioned_stage"}
    cup,_=sac_rows(stage)
    membrane=cup[1:5]
    blocks.append(sector_leaf("registered_amnion",membrane,stage,0,.0014))
    if stage==8:
        blocks.append(sector_leaf("registered_chorion",coelom_profile()[1:5],stage,0,.0018))
        blocks.append(sector_leaf("registered_capsularis",envelope(stage)[10:14],stage,-.0021,0))
    else:
        blocks.append(sector_leaf("registered_chorion",membrane,stage,.0014,.0029))
    outer=envelope(stage)
    layer_end=[((a[0]+b[0])/2,-.034,(a[2]+b[2])/2) for a,b in zip(outer[1],outer[2])]
    blocks.append(loft("registered_basalis",[outer[0],outer[1],layer_end],stage,caps=True))
    anatomy={
        "amnion":"registered_amnion","chorion-laeve":"registered_chorion","decidua-basalis":"registered_basalis",
    }
    if stage==8:
        anatomy["decidua-capsularis"]="registered_capsularis"
    for key,mesh in anatomy.items():
        handle=mesh+"_asset"
        blocks.append(invoke(handle,"manifold.compile_10d",
                             '{mesh:'+mesh+',entity_iri:'+q(ASSET+f"#GA{stage:02d}-{key}")+'}'))
        resources[key+".10d"]=handle
    execute_vibe(folder,source(blocks,resources),"teaching-dissection.hmc")
    return folder


def stage_reviews(attempt):
    receipt={}
    for stage,data in STAGES.items():
        gross=attempt/f"ga{stage:02d}-geometry"
        geo=gross/"export"
        detail=stage_dissection(attempt,stage)
        membrane={name:decode_geometry(detail/"export"/(name+".10d"))[0]
                  for name in ("amnion","chorion-laeve")}
        amnion=membrane["amnion"]
        chorion=membrane["chorion-laeve"]
        # Every claim derives from actual quantized native vertices in a common registered frame.
        band=.000014
        first=[p for p in amnion if .034*data["scale"][1]<p[1]<.064*data["scale"][1]]
        later=[p for p in chorion if .034*data["scale"][1]<p[1]<.064*data["scale"][1]]
        nearest=[min(math.dist(p,q) for q in later) for p in first]
        contact=sum(distance<=band for distance in nearest)
        gap=min(nearest)
        if (stage==8 and (contact or gap<.002)) or (stage!=8 and contact<40):
            raise RuntimeError(f"GA{stage:02d} membrane separation/apposition failed ({contact}, {gap})")
        wallpoints,_=decode_geometry(geo/"wall.10d")
        bounds=[[min(p[k] for p in wallpoints) for k in range(3)],[max(p[k] for p in wallpoints) for k in range(3)]]
        cord_plane=[0,1,0,-CORD_CUT*data["scale"][1]]
        vessels=section_contours(decode_geometry(geo/"vessels.10d"),cord_plane)
        if len(vessels)!=3 or vessels[0]["areaM2"]<1.6*vessels[1]["areaM2"]:
            raise RuntimeError(f"GA{stage:02d} does not have a dominant vein and two arterial loops")
        vessels=[{**row,"label":label} for label,row in zip(("umbilical vein","umbilical artery B","umbilical artery A"),vessels)]
        relief_path=geo/"maternal.10d"
        files={"whole":pin(geo/"wall.10d"),"maternalChamberWithRootedStem":pin(relief_path),
               "exactDissection":pin(detail/"export"/"registered-dissection.10d"),
               "amnion":pin(detail/"export"/"amnion.10d"),"chorionLaeve":pin(detail/"export"/"chorion-laeve.10d"),
               "deciduaBasalis":pin(detail/"export"/"decidua-basalis.10d")}
        if stage==8:
            files["extraembryonicCoelom"]=pin(geo/"coelom.10d")
            files["deciduaCapsularis"]=pin(detail/"export"/"decidua-capsularis.10d")
        volumes={}
        for name in ("sac","maternal","coelom"):
            leaf=geo/(name+".10d")
            if leaf.exists():
                vertices,faces=decode_geometry(leaf)
                volume=abs(sum(dot(vertices[a],cross(vertices[b],vertices[c])) for a,b,c in faces))/6
                volumes[name]=volume*1e6
        receipt[f"GA{stage:02d}"]={"daysObstetric":stage*7,"stageMembraneMode":data["membranes"],
            "geometricTeachingVolumesML":volumes,"normativeGAFluidVolumeClaim":False,
            "concordantInterfaceVertices":contact,"closestComparedVertexSeparationM":gap,
            "coordinateToleranceM":band,"modelBoundsM":bounds,"exactCordPlaneABCD":cord_plane,
            "vesselContours":vessels,"registrationFrame":"Maternal basal plate to fetal +Y","members":files}
        for native_file,out in ((geo/"wall.10d",gross/"preview"),
                                (detail/"export"/"registered-dissection.10d",detail/"preview")):
            if not out.exists():
                native(["preview","--asset",native_file,"--out",out],out.parent/(out.name+".log"))
    if len({row["members"]["whole"]["sha256"] for row in receipt.values()})!=3:
        raise RuntimeError("The age reference states must be independent native shapes")
    save(attempt/"stage-registration.json",receipt)
    return receipt


def cord_control(attempt):
    folder=attempt/"cord-control-b"
    blocks=geometry(18,local=True)
    blocks.append(invoke("cut_tissue","manifold.bisect_plane",
                         '{mesh:wall_mesh,plane_origin:[0,0.035,0],plane_normal:[0,1,0],'
                         'clear_outer:true,clear_inner:false,fill_cap:false}'))
    blocks.append(invoke("cord_section","manifold.compile_10d",
                         '{mesh:cut_tissue,entity_iri:'+q(ASSET+"#axial-three-vessel-cord-control")+'}'))
    execute_vibe(folder,source(blocks,{"open-cord-section.10d":"cord_section"}),"cord-section.hmc")
    if not (folder/"preview").exists():
        native(["preview","--asset",folder/"export"/"open-cord-section.10d","--out",folder/"preview"],folder/"preview.log")
    return folder




REFERENCES={
    "https://pubmed.ncbi.nlm.nih.gov/10486489/":"Boyd collection histology for early maternal arterial connection to the intervillous space.",
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC6251668/":"Early trophoblast plugs and maternal intervillous access, studied by contrast-enhanced ultrasound and histopathology.",
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC4476638/":"Human fetal membrane histology, smooth chorion and changing relation to capsular and parietal decidua.",
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC4623771/":"Sonographic study of human cord vessels and Wharton jelly across gestation.",
}
W65_REFERENCE=Path("C:/github/synth/production/anatomy-wave65/dev-placental-villus-r2/attachment.py")
CAVEATS=(
    "Reference developmental states at 8, 18 and 28 obstetric weeks, nominally 56, 126 and 196 days from last menstrual period. These native teaching shapes are synthetic. Individual fetal growth, placental implantation site, dimensions and clinical placental grade are unspecified.",
    "Three-ply understanding uses an early extraembryonic-coelomic crescent in a local membrane sector and later apposed amnion and smooth chorion laminae. GA08 local separate coelom is deliberately not a complete surrounding cavity, and patch thicknesses are teaching choices.",
    "The basal villous projection is rooted to fetal chorionic tissue along its native seam and descends into the maternal intervillous region. The cavity is a local maternal teaching chamber with closed crop boundaries. Maternal arterial and venous openings, full villous trees, capillary branching and actual perfusion are outside this reference. GA08 chamber existence is not a continuous high-flow maternal blood claim.",
    "The eccentric fetal-side cord root is continuous with the chorionic plate. Two smaller arterial lumina and one larger venous lumen occupy its Wharton jelly matrix; fetal and placental terminal sampling limits are closed analytically. Progressive vessel coiling is a shape assumption and no Doppler, flow, or risk inference is provided.",
    "The pinned 56³ primary is loadable and resolves distinct maternal and amniotic components. It samples two distal off-target links from umbilical artery B and the vein to the amniotic component. The same intact wall refined field removes both links but the pinned indexed surface decoder cannot allocate its working lattice, so the refined SDFB is a signed diagnostic only. Sac and maternal cutaway planes exclude all fetal vessel contours. The same-frame local 48³ cord field verifies three independent lumen routes and supports the aggregate axial picker.",
    "Placental span, stage wall thickness and cord dimensions use teaching coordinates, with emphasis on local structures and specimen enlargement. Dissections and native tissue patches give comparative geometry. The expansion SKL2 is a static staged registration, without patient-derived compliance or interpolation proof.",
)
CUT_LABELS={
    "midsagittal-cord-insertion-oblique":("Midsagittal cord insertion, oblique sac section",
        "The exact mid-sagittal plane intersects distinct amniotic and maternal regions. The measured oblique plane isolates the amniotic compartment, with the exact mixed-wall dissection retained for the insertion relationship."),
    "coronal-chorion-decidua-basalis-posterior":("Posterior coronal chorion–decidua basalis",
        "The prescribed middle coronal plane crosses amniotic and maternal rooms. A measured posterior offset to Z = −57 mm isolates the maternal intervillous chamber beneath the chorionic plate."),
    "axial-three-vessel-umbilical-cord":("Axial three-vessel umbilical cord",
        "The prescribed Y = 35 mm axial plane passes sac plus cord in the full parent. Rule 9b uses a same-frame shaft crop retaining all three contour areas on that exact plane and resolves the blood lumina with the single aggregate picker."),
}


def field_review(attempt):
    base=attempt/SEAL_DIR
    geom=attempt/"ga18-geometry"/"export"/"wall.10d"
    local=attempt/"cord-local-probe"/"export"/"wall.10d"
    meshes={"wholeProbe":sha_mesh(geom),"localProbe":sha_mesh(local)}
    checks={}
    for key in CAVITIES:
        root=selected_field_folder(attempt,key)/"export"
        meshes[key]=sha_mesh(root/section_member(key))
        checks[key]=renderer_graph(root/(key+".sdfb"))
        save(attempt/f"signed-{key}.json",checks[key])
    primary=primary_field_folder(attempt)/"export"
    meshes["riggedPrimary"]=sha_mesh(primary/(SLUG+".10d"))
    checks["riggedPrimary"]=renderer_graph(primary/(SLUG+".sdfb"))
    save(attempt/"signed-primary-select.json",checks["riggedPrimary"])
    if len({meshes[k] for k in ("sac","maternal","wholeProbe","riggedPrimary")})!=1 or meshes["cord"]!=meshes["localProbe"]:
        raise RuntimeError("Whole-wall or cord-source native mesh digest drift")
    save(attempt/"field-registration.json",{"inlineMeshSHA256":meshes,"signedTopology":checks})
    return checks


def graph_stage(stage):
    return f"GA{stage:02d}"


def main_document(run,attempt,cuts,stage_report):
    parent="urn:qualia:anatomy:medical-atlas:frame:uteroplacental-local-registration"
    tether=ASSET+"#decidua-basalis"
    rows=[f'<{ASSET}> a a:AnatomicalAsset .',
          f'<{ASSET}> rdfs:label {q(LABEL)} .',
          f'<{ASSET}> dct:rights {q(COPYRIGHT)} .',
          f'<{ASSET}> dct:license <{LICENSE_URI}> .',
          f'<{ASSET}> a:containedIn <{parent}> .',
          f'<{ASSET}> a:suspendedBy <{tether}> .',
          f'<{ASSET}> skos:closeMatch uberon:0001987 .',
          f'<{ASSET}> a:species <http://purl.obolibrary.org/obo/NCBITaxon_9606> .']
    for key,(fragment,label) in CAVITIES.items():
        rows.extend((f'<{ASSET}> a:namedCavity <{cavity(key)}> .',
                     f'<{cavity(key)}> a:partOf <{ASSET}> .',
                     f'<{cavity(key)}> rdfs:label {q(label)} .'))
    for key,label,ref in (
        ("chorionic-plate","Fetal-facing chorionic plate",None),
        ("chorion-frondosum","Villous chorion frondosum",None),
        ("chorion-laeve","Smooth chorion laeve","fma:323121"),
        ("amnion","Amnion","fma:80223"),
        ("decidua-basalis","Maternal decidua basalis","fma:86477"),
        ("decidua-capsularis","Decidua capsularis","fma:86478"),
        ("whartons-jelly","Wharton jelly of the umbilical cord",None),
        ("umbilical-artery-a","Umbilical artery A","fma:18820"),
        ("umbilical-artery-b","Umbilical artery B","fma:18820"),
        ("umbilical-vein","Umbilical vein","fma:70317"),
        ("cord-insertion","Umbilical cord insertion on fetal side","uberon:0002331"),
        ("GA08-extraembryonic-coelom","Early extraembryonic coelom, local witness",None),
    ):
        rows.append(f'{frag(key)} rdfs:label {q(label)} ; a:partOf <{ASSET}>'+(
                    f' ; skos:closeMatch {ref} .' if ref else ' .'))
    rows.extend((
        f'{frag("cord-insertion")} a:attachesTo {frag("chorionic-plate")} .',
        f'{frag("chorion-frondosum")} a:partOf {frag("chorionic-plate")} .',
        f'{frag("chorion-frondosum")} a:projectsInto <{cavity("maternal")}> .',
        f'<{cavity("maternal")}> skos:closeMatch fma:323114 .',
        f'<{cavity("maternal")}> a:faces {frag("decidua-basalis")} .',
        f'<{cavity("maternal")}> a:separatedFrom <{cavity("cord")}> .',
        f'<{cavity("sac")}> a:boundedBy {frag("amnion")} .',
        f'<{cavity("cord")}> a:containedIn {frag("whartons-jelly")} .',
    ))
    for key in ("umbilical-artery-a","umbilical-artery-b","umbilical-vein"):
        rows.append(f'<{cavity("cord")}> a:aggregateVessel {frag(key)} .')
    for stage,data in stage_report.items():
        term=frag(stage)
        mem="outputs/stages/"+stage.lower()+"/placental-state.10d"
        rows.extend((f'<{ASSET}> a:hasAgeState {term} .',
                     f'{term} a a:ObstetricAgeState .',
                     f'{term} a:gestationalDay {data["daysObstetric"]} .',
                     f'{term} a:ageBasis "obstetric gestational age from last menstrual period" .',
                     f'{term} a:stageNativeMember {q(mem)} .',
                     f'{term} a:stageSHA256 {q(data["members"]["whole"]["sha256"])} .',
                     f'{term} a:membraneRelationship {q(data["stageMembraneMode"])} .'))
        for scope in ("amnion","chorion-laeve","decidua-basalis"):
            rows.append(f'{term} a:registeredTissueMember {q("outputs/stages/"+stage.lower()+"/"+scope+".10d")} .')
    for uri,description in REFERENCES.items():
        rows.append(f'<{ASSET}> dct:source <{uri}> . <{uri}> rdfs:comment {q(description)} .')
    for entry in CAVEATS:
        rows.append(f'<{ASSET}> rdfs:comment {q(entry)} .')
    for key,row in cuts.items():
        term=frag(key)
        file=selected_field_folder(attempt,row["scope"])/"export"/section_member(row["scope"])
        label,reason=CUT_LABELS[key]
        rows.extend((
            f'{term} a a:NamedSection .',
            f'{term} rdfs:label {q(label)} .',
            f'{term} a:rosterSection {q(row["roster"])} .',
            f'{term} a:intendedLumen <{cavity(row["scope"])}> .',
            f'{term} a:planeABCD {q(numseq(row["plane"]))} .',
            f'{term} a:angleFromPrescribedDegrees {row["angleDegrees"]:.9f} .',
            f'{term} a:signedCoordinateOffsetM {row["offsetM"]:.9f} .',
            f'{term} a:sourceSHA256 {q(sha(file))} .',
            f'{term} a:selectionReason {q(reason)} .',
            f'{term} a:descriptorMember {q("outputs/sections/"+key+".json")} .',
        ))
        ctrl=frag("exact-full-"+row["roster"])
        rows.extend((
            f'{ctrl} a a:MixedLumenMorphologySection .',
            f'{ctrl} a:planeABCD {q(numseq(EXACT_PLANES[row["roster"]]))} .',
            f'{ctrl} a:isolatingAlternative {term} .',
            f'{ctrl} a:lumenPickEnabled false .',
            f'{ctrl} a:fullStageMember "outputs/stages/ga18/placental-state.10d" .',
        ))
    return PREFIX+"\n".join(rows)+"\n",parent,tether


def prepare_overlay(run,attempt,cuts,stage_report):
    graph,parent,tether=main_document(run,attempt,cuts,stage_report)
    for stem in ("element",SLUG):
        write_text(run/f"{stem}.n3",graph)
        vault=run/f"{stem}.q42"
        if not vault.exists():
            native(["compile","--source",run/f"{stem}.n3","--out",vault,"--format","n3"],run/f"compile-{stem}.log")
    rights=PREFIX+f'<{ASSET}> dct:rights {q(COPYRIGHT)} ; dct:creator "Timothy Charles Holborn" ; dct:license <{LICENSE_URI}> .\n'
    write_text(run/"authorship.n3",rights)
    write_text(run/"rights/authorship.n3",rights)
    write_text(run/"partonomy-rules.n3",PREFIX+"""{ ?a a:partOf ?b . ?b a:partOf ?c . } => { ?a a:partOf ?c . } .
{ ?a a:containedIn ?b . ?b a:containedIn ?c . } => { ?a a:containedIn ?c . } .
""")
    write_text(run/"element.shacl.ttl",PREFIX+"""
@prefix sh: <http://www.w3.org/ns/shacl#> .
a:AssetShape a sh:NodeShape .
a:AssetShape sh:targetClass a:AnatomicalAsset .
a:AssetShape sh:property a:CavityProperty .
a:AssetShape sh:property a:AgeProperty .
a:CavityProperty sh:path a:namedCavity .
a:CavityProperty sh:minCount 3 .
a:CavityProperty sh:maxCount 3 .
a:CavityProperty sh:nodeKind sh:IRI .
a:AgeProperty sh:path a:hasAgeState .
a:AgeProperty sh:minCount 3 .
a:AgeProperty sh:maxCount 3 .
a:AgeProperty sh:nodeKind sh:IRI .
a:SectionShape a sh:NodeShape .
a:SectionShape sh:targetClass a:NamedSection .
a:SectionShape sh:property a:LumenProperty .
a:SectionShape sh:property a:HashProperty .
a:SectionShape sh:property a:PlaneProperty .
a:LumenProperty sh:path a:intendedLumen .
a:LumenProperty sh:minCount 1 .
a:LumenProperty sh:maxCount 1 .
a:LumenProperty sh:nodeKind sh:IRI .
a:HashProperty sh:path a:sourceSHA256 .
a:HashProperty sh:minCount 1 .
a:HashProperty sh:maxCount 1 .
a:PlaneProperty sh:path a:planeABCD .
a:PlaneProperty sh:minCount 1 .
a:PlaneProperty sh:maxCount 1 .
""")
    write_text(run/"element.shex",NOTICE+f"""PREFIX a: <{NS}>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
START = @<AnatomicalAsset>
<AnatomicalAsset> {{ a:namedCavity @<Lumen> {{3}} ; a:hasAgeState @<AgeState> {{3}} }}
<Lumen> {{ a:partOf IRI ; rdfs:label LITERAL }}
<AgeState> {{ a:stageNativeMember LITERAL ; a:stageSHA256 LITERAL ; a:gestationalDay LITERAL }}
<Section> {{ a:intendedLumen @<Lumen> ; a:planeABCD LITERAL ; a:sourceSHA256 LITERAL }}
<Payload> @<LoadedHmcPayload> OR @<WireframeStub>
<LoadedHmcPayload> {{ a:containsSection @<Section> + }}
<WireframeStub> {{ rdfs:label LITERAL }}
""")
    manifest=NOTICE+f"""schema: yaml-ld-q42/v2
"@id": {q(ASSET)}
"@type": HumanAnatomy
label: {q(LABEL)}
license: {q(LICENSE_URI)}
copyright: {q(COPYRIGHT)}
species: Homo sapiens
age_basis: obstetric gestational age from last menstrual period
parent_cavity_id: {q(parent)}
suspended_by_id: {q(tether)}
coordinate_frame: "+Y faces fetal side, teaching metres in a common placental frame"
primary_stage: GA18
primary_field_scope: "Loadable coarse 56³ whole wall; two off-target distal fetal-vessel links documented"
diagnostic_refined_field: "outputs/diagnostics/ga18-refined-signed-field.sdfb"
cutaway_field_scope: "Coarse whole-wall sac and maternal bindings plus independent same-frame 48³ cord crop"
primary: {q("outputs/"+SLUG+".10d")}
field: {q("outputs/"+SLUG+".sdfb")}
element_graph: "outputs/element.q42"
anatomical_graph: {q("outputs/"+SLUG+".q42")}
strata:
  L0: "Static signed amniotic and maternal boundaries plus local cord field"
  L1: "SKL2 expansion anchor registration"
  L2: "Membrane contact and separation modeled without mechanical constants"
  L3: "Transplacental exchange kinetics unbound"
  L4: "Villous relief, amnion, chorion, basal and capsular decidua, umbilical vessel contours"
  L5: "Whole uterine and developmental environment outside this crop"
  L6: L6QuantumPhysics
stage_states:
"""
    for key,data in stage_report.items():
        manifest+=f'  {key}:\n    days_obstetric: {data["daysObstetric"]}\n    membranes: {data["stageMembraneMode"]}\n    native_10d: outputs/stages/{key.lower()}/placental-state.10d\n'
    manifest+="sections:\n"
    for key,row in cuts.items():
        label,reason=CUT_LABELS[key]
        manifest+=f'  {key}:\n    roster_key: {row["roster"]}\n    display_label: {q(label)}\n    source_stage: GA18\n    plane_abcd: {numseq(row["plane"])}\n    angle_degrees: {row["angleDegrees"]:.9f}\n    signed_coordinate_offset_m: {row["offsetM"]:.9f}\n    cavity_iri: {q(cavity(row["scope"]))}\n    reason: {q(reason)}\n'
    write_text(run/"manifest.q42.yaml",manifest)
    write_text(run/"species.md",f"# {LABEL}\n\n{COPYRIGHT}\n\n{LICENSE} {LICENSE_URI}\n\n"+
               "\n\n".join(CAVEATS)+"\n\n## Sources\n\n"+
               "\n".join(f"- {desc} [Reference]({uri})" for uri,desc in REFERENCES.items())+"\n")

def produce_overlay(run,attempt,cuts,descriptors):
    inputs={}
    records=[]
    def retain(key,kind,path,alias=None):
        alias=alias or key
        inputs.setdefault(alias,(alias,kind,path))
        records.append(f'{{key:{q(key)},kind:{q(kind)},input:{q(alias)}}}')
    for scope in CAVITIES:
        folder=selected_field_folder(attempt,scope)
        retain(section_member(scope),"10d",folder/"export"/section_member(scope))
        retain(scope+".sdfb","sdfb",folder/"export"/(scope+".sdfb"))
        retain(f"authoring/{scope}.vibe","vibe",folder/"source.vibe")
    primary=primary_field_folder(attempt)/"export"
    retain(SLUG+".10d","10d",primary/(SLUG+".10d"))
    retain(SLUG+".sdfb","sdfb",primary/(SLUG+".sdfb"),"primary-sdf-input")
    for key in cuts:
        member=f"sections/{key}.json"
        retain(member,"json",descriptors/member)
    retain("authoring/section-descriptors.vibe","vibe",descriptors.parent/"source.vibe")
    for stage in STAGES:
        tag=f"ga{stage:02d}"
        gross=attempt/(tag+"-geometry")
        dissection=attempt/(tag+"-dissection-b")
        retain(f"stages/{tag}/placental-state.10d","10d",gross/"export"/"wall.10d")
        retain(f"stages/{tag}/maternal-chamber.10d","10d",gross/"export"/"maternal.10d")
        retain(f"stages/{tag}/vessel-lumina.10d","10d",gross/"export"/"vessels.10d")
        retain(f"authoring/{tag}-state.vibe","vibe",gross/"source.vibe")
        retain(f"authoring/{tag}-dissection.vibe","vibe",dissection/"source.vibe")
        for path in dissection.glob("export/*.10d"):
            retain(f"stages/{tag}/{path.name}","10d",path)
        if stage==8:
            retain("stages/ga08/extraembryonic-coelom.10d","10d",gross/"export"/"coelom.10d")
    cord=attempt/"cord-control-b"
    retain("dissection/axial-three-vessel-cord.10d","10d",cord/"export"/"open-cord-section.10d")
    retain("authoring/cord-dissection.vibe","vibe",cord/"source.vibe")
    roots=attempt/"interface-details"
    retain("authoring/interface-details.vibe","vibe",roots/"source.vibe")
    for item in roots.glob("export/*.10d"):
        retain("dissection/"+item.name,"10d",item)
    retain("receipts/refinement-adjudication.json","json",attempt/"refinement-adjudication.json")
    retain("diagnostics/ga18-refined-signed-field.sdfb","sdfb",attempt/SEAL_DIR/"sac-refined"/"export"/"sac.sdfb","refined-sdf-diagnostic")
    retain("receipts/stage-registration.json","json",attempt/"stage-registration.json")
    retain("receipts/exact-and-companion-planes.json","json",attempt/"plane-registration.json")
    for key,kind in {
        "element.n3":"n3","element.q42":"q42",SLUG+".n3":"n3",SLUG+".q42":"q42",
        "authorship.n3":"n3","rights/authorship.n3":"n3","partonomy-rules.n3":"n3","manifest.q42.yaml":"yaml",
        "element.shacl.ttl":"ttl","element.shex":"text","species.md":"text","identity.json":"json",
        "placental-stage-teaching-plate.svg":"svg",
    }.items():
        retain(key,kind,run/key)
    vibe=f'// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}\nrequires [capability("capability.invoke")];\n'
    vibe+="let mut asset = {files:[\n"+",\n".join(records)+"]};\n"
    execute_vibe(run,vibe,SLUG+".hmc",list(inputs.values()))
    return run/(SLUG+".hmc")


def stage_plate(run,attempt,reports):
    from xml.sax.saxutils import escape
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="870" viewBox="0 0 1280 870">',
         f'<metadata>{COPYRIGHT}. {LICENSE} {LICENSE_URI}</metadata>',
         '<rect width="1280" height="870" fill="#fcf7ef"/><g font-family="Arial, sans-serif" fill="#2d2525">']
    def text_line(msg,x,y,size=15,fill="#2d2525"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}">{escape(msg)}</text>')
    def paths(file,plane,map_xy,fill):
        mesh=decode_geometry(file)
        values=section_contours(mesh,plane,True)
        for val in values:
            coords=val["points"]
            points=" ".join(f"{x:.2f},{y:.2f}" for x,y in (map_xy(a,b) for a,b in coords))
            svg.append(f'<polygon points="{points}" fill="{fill}" stroke="#3c2626" stroke-width=".7"/>')
    text_line("Placenta, fetal membranes and umbilical cord insertion",37,51,29)
    text_line("Three obstetric-age teaching preparations. Section contours are derived from the native meshes.",38,81)
    colors={"wall":"#c1877f","sac":"#a5d7e1","maternal":"#b64f5d","coelom":"#7960b2"}
    for i,(stage,settings) in enumerate(STAGES.items()):
        tag=f"ga{stage:02d}"
        x=213+i*419
        y=330
        refs=attempt/(tag+"-geometry")/"export"
        text_line(f"GA{stage:02d} · {stage} weeks",x-104,124,19)
        z_offset=settings["scale"][2]*.011
        tilt=(0,0,1,-z_offset)
        mapper=lambda a,b:(x+a*1240,y-b*1240)
        for name,color in colors.items():
            file=refs/(name+".10d")
            if file.exists():
                paths(file,tilt,mapper,color)
        description=("Amnion and chorion separated in a local sector" if stage==8 else
                     "Apposed amnion and smooth chorion")
        text_line(description,x-164,425,13)
        if stage==8:
            text_line("The purple crescent marks the extraembryonic coelom.",x-171,448,12)
        else:
            text_line("Maternal chamber below the fetal plate.",x-143,448,12)
    text_line("Exact GA18 axial local cord section · Y = 35 mm",42,519,22)
    text_line("The fetal cord is enlarged for teaching. Two smaller arteries surround a larger vein.",42,548,15)
    refs=attempt/"cord-local-probe"/"export"
    cut=(0,1,0,-CORD_CUT)
    coords=decode_geometry(refs/"wall.10d")
    rows=section_contours(coords,cut,True)
    mapper=lambda a,b:(360+(a+.020)*5750,707-(b-.011)*5750)
    for index,row in enumerate(rows[:1]):
        points=" ".join(f"{x:.2f},{y:.2f}" for x,y in (mapper(a,b) for a,b in row["points"]))
        svg.append(f'<polygon points="{points}" fill="#dbc3ad" stroke="#412c31" stroke-width=".7"/>')
    vessel_loops=section_contours(decode_geometry(refs/"vessels.10d"),cut,True)
    for row,fill in zip(vessel_loops,("#286e92","#a23342","#a23342")):
        points=" ".join(f"{x:.2f},{y:.2f}" for x,y in (mapper(a,b) for a,b in row["points"]))
        svg.append(f'<polygon points="{points}" fill="{fill}" stroke="#412c31" stroke-width=".7"/>')
    text_line("Blue: umbilical vein",630,626,17)
    text_line("Red: two umbilical arteries",630,663,17)
    text_line("Tan: Wharton jelly matrix and specimen envelope",630,700,17)
    text_line("Cord field is registered to the shared midshaft contours of the complete GA18 model.",630,748,14)
    text_line(f"{COPYRIGHT} · {LICENSE}",37,840,13)
    svg.append("</g></svg>")
    write_text(run/"placental-stage-teaching-plate.svg","\n".join(svg)+"\n")


def write_handoff(run,attempt,strict,reports,metrics,stage_report):
    canonical=[p for p in run.rglob("*") if p.is_file() and p.suffix!=".lock" and "strict" not in p.relative_to(run).parts]
    retained=[p for p in attempt.rglob("*") if p.is_file() and p.suffix not in (".hmc",".lock")
              and not any(part.endswith("-dissection") or part.startswith("superseded-") for part in p.parts)]
    paths=sorted(set(canonical+retained+[strict,HERE/"author.py",FMA_VAULT,UBERON_VAULT,W65_REFERENCE]))
    artifacts=[{"path":p.resolve().as_posix(),"sha256":sha(p)} for p in paths]
    save(HERE/"producer-handoff.json",{
        "schema":"qualia.anatomy.producer-handoff/v1","job":JOB,"assetId":ASSET,"producer":PRODUCER,
        "candidateRun":"canonical","geometryAttempt":attempt.name,"hmc":pin(run/(SLUG+".hmc")),
        "candidateMember":f"outputs/{SLUG}.10d","reopenMatch":sha(strict)==sha(run/(SLUG+".hmc")),
        "primaryStage":"GA18","meshTriangleCount":metrics["meshTriangles"],"sections":reports,"stages":stage_report,
        "scope":"Native engineering and schematic developmental anatomy verification",
        "observations":[
            "Three separately sealed native state surfaces use a common basal-to-fetal axis and obstetric age metadata. GA08 shows a separate extraembryonic crescent and capsularis patch. Later stage registered amnion and smooth chorion share sampled contact vertices. Stage growth dimensions are teaching shapes, without normative fluid-volume interpretation.",
            "The fetal–maternal distinction in the native model is fetal chorionic rooting versus maternal decidua and maternal intervillous-space geography. The distal placental villous projection is physically attached to the chorionic roof and never detached into the maternal chamber.",
            "The fetal-side cord sheath is welded directly to the full amniotic floor and fetal plate. Three physically separate closed vessel voids occupy the Wharton jelly stem. Verified axial full versus local geometric lumen areas are approximately 83.813, 37.285 and 34.649 teaching mm².",
            "The exact parent axial plane includes amniotic fluid and cord geometry. Rule 9b uses the same-coordinate cord crop and correct aggregate vessel IRI. Rule 9a companions isolate amnion and posterior maternal chamber. Exact mixed parents and contours are retained.",
            "The coarse 56³ diagnostic, retained separately, showed two diagonal fetal-vessel to sac voxel routes near the distal teaching crop: artery B through X≈−20/Z≈25/Y≈58 mm and vein through X≈−12/Z≈11/Y≈58 mm. The corresponding geometric vessel walls were closed. The final field adjudication reports which off-target routes persisted.",
            "Refinement on the same intact native wall removes both off-target coarse amniotic connections in its diagnostic signed graph. The pinned indexed cutaway and general 10D decoder both report InsufficientBuffer on the fine working lattice. The sealed primary therefore uses the loadable coarse field. Its same-wall sac and maternal sections and local cord source remain independently source-bound.",
            "The coarse 48³ maternal descriptor source retains one off-target artery B to sac voxel connection near the distal cord tip. Its maternal component stays isolated and the posterior plane intersects only that maternal contour. The refined 56-base diagnostic has 142,462 amniotic and 43,636 maternal positive nodes on the renderer's 111³ working grid, with none of the three cord center witnesses in either fluid component.",
            "Full fields give distinct maternal and amniotic signed components. The local 48³ cord field gives separate positive routes for the two arteries and the vein, with closed crop margins. Local estimated vascular patency excludes physiological inflow, outflow and flow rate.",
            "Directly inspected primary front, side and three-quarter native PNGs. The closed outer membrane dome, uneven placental skirt and asymmetric posterior thickness are distinct in the external views. Registered internal preparations show the early extraembryonic crescent, rooted villous projection, cord insertion and three cord apertures.",
            "Attempt A crossings near the distal tapered cord and local cap planes were rejected, archived and corrected in B; B weld and full-mesh screening passed for all three stages and the local cord.",
        ],
        "sourceTopologyPrecedent":pin(W65_REFERENCE),"openScope":CAVEATS,"artifacts":artifacts,
    })


def finish(attempt,publish=False):
    run=HERE/"canonical"
    run.mkdir(exist_ok=True)
    cuts,_=registered_planes(attempt)
    descriptors=descriptor_pass(attempt,cuts)
    field_review(attempt)
    stage_report=stage_reviews(attempt)
    cord_control(attempt)
    interface_details(attempt)
    stage_plate(run,attempt,stage_report)
    confirm_identity(run)
    prepare_overlay(run,attempt,cuts,stage_report)
    hmc=produce_overlay(run,attempt,cuts,descriptors)
    core=[SLUG+".10d",SLUG+".sdfb","element.q42",SLUG+".q42"]+[
        section_member(x) for x in CAVITIES]+[f"sections/{key}.json" for key in cuts]+[
        f"stages/ga{stage:02d}/placental-state.10d" for stage in STAGES]
    save(run/"bundle-member-verification.json",verify_hmc_members(hmc,run/"export",core))
    metrics=inspect_leaf(run/"export"/(SLUG+".10d"))
    if not all(metrics[key] for key in ("hasHolo","hasSdfb","hasCbld","hasSkl2")) or metrics["hasAref"] or metrics["meshTriangles"]<4500:
        raise RuntimeError(f"Primary 10D did not meet format bar: {metrics}")
    reports=cavity_iri_gate(run,cuts,attempt)
    verify_graphs(run,cuts)
    strict=reopen_overlay(run)
    preview_overlay(run)
    verify_overlay(run)
    validate_overlay(run,metrics)
    if publish:
        write_handoff(run,attempt,strict,reports,metrics,stage_report)
    print(f"Candidate verified: {hmc}",flush=True)




def interface_details(attempt):
    folder=attempt/"interface-details"
    blocks=geometry(18)
    def bisect(name,mesh,point,normal):
        blocks.append(invoke(name,"manifold.bisect_plane",
                     '{mesh:'+mesh+',plane_origin:'+numseq(point)+',plane_normal:'+numseq(normal)+
                     ',clear_outer:true,clear_inner:false,fill_cap:false}'))
    bisect("placental_exposure","wall_mesh",[0,0,-.020],[0,0,1])
    bisect("rooted_placental_crop","placental_exposure",[0,.003,0],[0,1,0])
    bisect("insertion_sagittal","wall_mesh",[-.0215,0,0],[1,0,0])
    outputs={}
    for mesh,key in (("rooted_placental_crop","maternal-villous-attachment"),
                     ("insertion_sagittal","sagittal-fetal-cord-insertion")):
        handle=mesh+"_leaf"
        blocks.append(invoke(handle,"manifold.compile_10d",'{mesh:'+mesh+',entity_iri:'+q(ASSET+"#"+key)+'}'))
        outputs[key+".10d"]=handle
    execute_vibe(folder,source(blocks,outputs),"registered-interfaces.hmc")
    for filename in outputs:
        preview=folder/("preview-"+filename[:-4])
        if not preview.exists():
            native(["preview","--asset",folder/"export"/filename,"--out",preview],
                   folder/(preview.name+".log"))


def admit_refinement(attempt):
    root=attempt/SEAL_DIR
    baseline=root/"sac"/"export"/"sac.sdfb"
    alternative=root/"sac-refined"/"export"/"sac.sdfb"
    results={mode:renderer_graph(path) for mode,path in (("baseline",baseline),("refined",alternative))}
    def cord_touches_sac(evidence):
        return [key for key,row in evidence["finiteGridCordVesselChecks"].items()
                if row["sharesAmnioticSignedComponent"]]
    leaks={mode:cord_touches_sac(evidence) for mode,evidence in results.items()}
    good=not leaks["refined"]
    save(attempt/"refinement-adjudication.json",{"selected":"refined" if good else "baseline",
        "baseResolution":56,"refinementBoxM":[[-.031,.049,.001],[-.004,.074,.033]],
        "amnioticComponentOffTargetVessels":leaks,"signedTopology":results,
        "scope":"Both records are sampled from the identical intact GA18 native wall. Cord flow witnesses use the registered local 48³ field."})
    print(leaks,flush=True)
    return good


if __name__=="__main__":
    action=sys.argv[1] if len(sys.argv)>1 else "ga18"
    attempt=HERE/"attempt-b"
    if action=="review":
        stage_reviews(attempt)
        cord_control(attempt)
        interface_details(attempt)
    elif action=="details":
        interface_details(attempt)
    elif action=="admit-refinement":
        admit_refinement(attempt)
    elif action in ("finish","publish"):
        finish(attempt,action=="publish")
    else:
        main()








