"""Fastest Python 3.13 maze shortest-path solver, standard library only.

Reads one test from <input>/<id>.in (the only file in <input>): one or
more grid mazes separated by an empty line, each maze rows of '#', '.',
'S', 'E' with no count or size header.  Writes one answer line per maze
to <output>/<id>.out: the fewest moves from S to E, or -1.  <input> and
<output> are MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR when the harness
sets them and /input / /output otherwise.  Standard input is closed and
standard output is not read, so the program does file I/O only and fails
loudly (exit 2) when no input file is mounted.  The output file is
written mode 0644; the output directory itself is never chmod'ed.

Method, cheapest exact test first, per maze:

  * Trivial shapes: S next to E, a single row or column, no walls.
  * Monotone path: if a path exists that only moves toward E, its
    length is the Manhattan distance, which no path can beat.  This is
    decided by a bitset dynamic program over the S-E bounding box,
    iterating over its smaller dimension: each row (or column) keeps
    the reachable cells as one integer, and the within-row closure
    toward E is a Kogge-Stone prefix fill (a handful of bigint shifts
    per row).  Open grids, sparse random walls, rooms, lattices and
    many looped mazes end here in about a millisecond.
  * Otherwise a bidirectional breadth-first search over a padded byte
    grid (visited marked in the grid itself, the smaller frontier
    expanded each level) runs as a probe.  It finishes pockets,
    dense-wall components and short paths outright.  If the probe
    visits a few thousand cells without finishing, the maze's shape
    picks the finisher:
      - few maximal open runs per row/column (serpentines, wall lines,
        diagonals, rectangles): Dijkstra over run segments, where a
        state is (segment, entry column) and crossing to an overlapping
        segment in the next row costs the horizontal travel to the
        overlap plus one step; dominated entries are pruned;
      - sparse walls, squarish grid, wide balanced frontiers (random
        walls): bucket A* with the Manhattan heuristic -- a move toward
        E keeps f, a move away adds 2, so buckets are indexed by
        (f - Manhattan) / 2 -- with a popped-cell cap that falls back
        to the scalar search;
      - otherwise the scalar bidirectional search simply continues
        (perfect and looped corridor mazes, dense walls), with a
        bit-parallel bidirectional BFS over one flat bigint as the
        finisher when the estimated layer cost beats it.

Every engine is exact and deterministic; the choice between them only
affects speed.
"""

import os, sys
from array import array
from heapq import heappush, heappop
TAB_SEP=bytearray(b"1"*256); TAB_SEP[10]=48; TAB_SEP[35]=48; TAB_SEP=bytes(TAB_SEP)
TAB_WALL=bytearray(256); TAB_WALL[35]=1; TAB_WALL[10]=1; TAB_WALL=bytes(TAB_WALL)
TAB_RUN=bytearray([1]*256); TAB_RUN[35]=0; TAB_RUN[10]=0; TAB_RUN=bytes(TAB_RUN)

def _mono(block,R,C,stride,sr,sc,er,ec):
    if abs(er-sr) <= abs(ec-sc):
        c0=sc if sc<ec else ec; c1=ec if sc<ec else sc
        width=c1-c0+1; full=(1<<width)-1; right=ec>sc; dv=1 if er>=sr else -1
        reach=0; r=sr
        while True:
            o=int(block[r*stride+c0:r*stride+c1+1].translate(TAB_SEP),2)
            reach=(1<<(c1-sc)) if r==sr else reach&o
            if reach:
                if o==full:
                    if right: reach=(1<<reach.bit_length())-1
                    else:
                        low=(reach&-reach).bit_length()-1; reach=full^((1<<low)-1)
                else:
                    x=reach; g=o; k=1
                    if right:
                        while g:
                            x|=g&(x>>k); g&=g>>k; k<<=1
                            if k>width: break
                    else:
                        while g:
                            x|=g&(x<<k); g&=g<<k; k<<=1
                            if k>width: break
                    reach=x&o
            if r==er: return bool(reach>>(c1-ec)&1)
            if not reach: return False
            r+=dv
    else:
        r0=sr if sr<er else er; r1=er if sr<er else sr
        height=r1-r0+1; full=(1<<height)-1; down=er>sr; dh=1 if ec>=sc else -1
        reach=0; c=sc; start0=r0*stride; stop0=r1*stride+1
        while True:
            o=int(block[start0+c:stop0+c:stride].translate(TAB_SEP),2)
            reach=(1<<(r1-sr)) if c==sc else reach&o
            if reach:
                if o==full:
                    if down: reach=(1<<reach.bit_length())-1
                    else:
                        low=(reach&-reach).bit_length()-1; reach=full^((1<<low)-1)
                else:
                    x=reach; g=o; k=1
                    if down:
                        while g:
                            x|=g&(x>>k); g&=g>>k; k<<=1
                            if k>height: break
                    else:
                        while g:
                            x|=g&(x<<k); g&=g<<k; k<<=1
                            if k>height: break
                    reach=x&o
            if c==ec: return bool(reach>>(r1-er)&1)
            if not reach: return False
            c+=dh

def _sample(block,R,C,stride):
    # returns wall fraction estimate, est horizontal runs, est vertical runs
    nr=min(R,16); nc=min(C,16)
    walls=0; cells=0; runs_h=0
    for i in range(nr):
        r=(i*R)//nr; row=block[r*stride:r*stride+C]
        walls+=row.count(b"#"); cells+=C
        t=row.translate(TAB_RUN); runs_h+=t.count(b"\x00\x01")+(1 if t[:1]==b"\x01" else 0)
    runs_v=0
    for i in range(nc):
        c=(i*C)//nc; t=block[c::stride].translate(TAB_RUN)
        runs_v+=t.count(b"\x00\x01")+(1 if t[:1]==b"\x01" else 0)
    return walls/cells, runs_h*R//nr, runs_v*C//nc

def _run_graph(block,R,C,stride,sr,sc,er,ec,transpose,limit):
    if transpose:
        rows=block.split(b"\n")
        block=b"\n".join(bytes(col) for col in zip(*rows))
        R,C=C,R; stride=C+1; sr,sc=sc,sr; er,ec=ec,er
    segs=[]; by_row=[[] for _ in range(R)]; start_seg=goal_seg=-1
    t=block.translate(TAB_RUN); i=0
    while True:
        s=t.find(b"\x01",i)
        if s<0: break
        e=t.find(b"\x00",s)
        if e<0: e=len(t)
        r,c1=divmod(s,stride); c2=c1+e-s-1
        idx=len(segs); segs.append((r,c1,c2)); by_row[r].append(idx)
        if r==sr and c1<=sc<=c2: start_seg=idx
        if r==er and c1<=ec<=c2: goal_seg=idx
        if idx>limit: return None
        i=e
    adj=[[] for _ in segs]
    for r in range(R-1):
        A=by_row[r]; B=by_row[r+1]; i=j=0
        while i<len(A) and j<len(B):
            a=segs[A[i]]; b=segs[B[j]]
            o1=a[1] if a[1]>b[1] else b[1]; o2=a[2] if a[2]<b[2] else b[2]
            if o1<=o2:
                adj[A[i]].append((B[j],o1,o2)); adj[B[j]].append((A[i],o1,o2))
            if a[2]<b[2]: i+=1
            elif b[2]<a[2]: j+=1
            else: i+=1; j+=1
    entries=[[] for _ in segs]; heap=[]
    def push(seg,x,d):
        lst=entries[seg]
        for (x0,d0) in lst:
            if d0+abs(x-x0)<=d: return
        entries[seg]=[(x0,d0) for (x0,d0) in lst if d+abs(x0-x)>d0]
        entries[seg].append((x,d))
        heappush(heap,(d+abs(segs[seg][0]-er)+abs(x-ec),d,seg,x))
    push(start_seg,sc,0)
    while heap:
        f,d,seg,x=heappop(heap)
        if seg==goal_seg: return f
        stale=False
        for (x0,d0) in entries[seg]:
            if (x0!=x or d0!=d) and d0+abs(x-x0)<=d: stale=True; break
        if stale: continue
        for nbr,o1,o2 in adj[seg]:
            cx=x if o1<=x<=o2 else (o1 if x<o1 else o2)
            push(nbr,cx,d+abs(cx-x)+1)
    return -1

def _bitset(block,R,C,stride,sr,sc,er,ec):
    nbits=R*stride-1; flat=int(block.translate(TAB_SEP),2)
    fs=1<<(nbits-1-(sr*stride+sc)); fe=1<<(nbits-1-(er*stride+ec))
    ss=fs; se=fe; ds=de=0
    while True:
        ds+=1
        nxt=((fs>>1)|(fs<<1)|(fs>>stride)|(fs<<stride))&flat&~ss
        if nxt&se: return ds+de
        if not nxt: return -1
        ss|=nxt; fs=nxt
        de+=1
        nxt=((fe>>1)|(fe<<1)|(fe>>stride)|(fe<<stride))&flat&~se
        if nxt&ss: return ds+de
        if not nxt: return -1
        se|=nxt; fe=nxt

def _astar(block,R,C,stride,sr,sc,er,ec,cap):
    W=stride
    grid=bytearray(b"\x01"*W+block.translate(TAB_WALL)+b"\x01"*W)
    start=(sr+1)*W+sc; goal=(er+1)*W+ec
    best=array('i',[-1])*len(grid); best[start]=0
    man=abs(sr-er)+abs(sc-ec); buckets=[[(start,sr,sc)]]; cur=0; popped=0
    while cur<len(buckets):
        bucket=buckets[cur]; f=man+2*cur
        while bucket:
            u,r,c=bucket.pop()
            if grid[u]==2: continue
            g=f-abs(r-er)-abs(c-ec)
            if best[u]!=g: continue
            if u==goal: return g
            grid[u]=2; popped+=1
            if popped>cap: return None
            ng=g+1
            if cur+1>=len(buckets): buckets.append([])
            b_same=buckets[cur]; b_next=buckets[cur+1]
            v=u-1
            if grid[v]==0 and (best[v]<0 or best[v]>ng):
                best[v]=ng; (b_same if c>ec else b_next).append((v,r,c-1))
            v=u+1
            if grid[v]==0 and (best[v]<0 or best[v]>ng):
                best[v]=ng; (b_same if c<ec else b_next).append((v,r,c+1))
            v=u-W
            if grid[v]==0 and (best[v]<0 or best[v]>ng):
                best[v]=ng; (b_same if r>er else b_next).append((v,r-1,c))
            v=u+W
            if grid[v]==0 and (best[v]<0 or best[v]>ng):
                best[v]=ng; (b_same if r<er else b_next).append((v,r+1,c))
        cur+=1
    return -1

def _scalar(block,R,C,stride,sr,sc,er,ec,probe_budget,decide):
    grid=bytearray(b"\x01"*stride+block.translate(TAB_WALL)+b"\x01"*stride)
    start=(sr+1)*stride+sc; goal=(er+1)*stride+ec
    grid[start]=2; grid[goal]=3
    cur_s=[start]; cur_e=[goal]; nxt_s=[]; nxt_e=[]; ds=de=0; visited=2; W=stride
    while True:
        if len(cur_e)<len(cur_s):
            de+=1; cur=cur_e; nxt=nxt_e; mark=3; other=2
        else:
            ds+=1; cur=cur_s; nxt=nxt_s; mark=2; other=3
        ap=nxt.append
        for u in cur:
            v=u-1; g=grid[v]
            if g==0: grid[v]=mark; ap(v)
            elif g==other: return ds+de
            v=u+1; g=grid[v]
            if g==0: grid[v]=mark; ap(v)
            elif g==other: return ds+de
            v=u-W; g=grid[v]
            if g==0: grid[v]=mark; ap(v)
            elif g==other: return ds+de
            v=u+W; g=grid[v]
            if g==0: grid[v]=mark; ap(v)
            elif g==other: return ds+de
        if not nxt: return -1
        visited+=len(nxt)
        if mark==3: cur_e,nxt_e=nxt,cur; nxt_e.clear()
        else: cur_s,nxt_s=nxt,cur; nxt_s.clear()
        if decide is not None and visited>=probe_budget:
            action=decide(ds,de,len(cur_s),len(cur_e))
            decide=None
            if action is not None: return action  # sentinel string

def solve(block):
    nl=block.find(b"\n"); C=nl if nl>=0 else len(block)
    stride=C+1; R=(len(block)+1)//stride
    si=block.find(b"S"); ei=block.find(b"E")
    sr,sc=divmod(si,stride); er,ec=divmod(ei,stride)
    man=abs(sr-er)+abs(sc-ec)
    if man==1: return 1
    if R==1:
        lo,hi=(sc,ec) if sc<ec else (ec,sc)
        return man if block.find(b"#",lo,hi)<0 else -1
    if C==1:
        lo,hi=(sr,er) if sr<er else (er,sr)
        # Column slice (stride 2: cell, newline) searched in C, not a loop.
        return -1 if block[lo*stride:hi*stride+1:stride].find(b"#")>=0 else man
    if block.find(b"#")<0: return man
    N=R*C
    wallfrac,est_h,est_v=_sample(block,R,C,stride)
    if wallfrac<=0.42 and _mono(block,R,C,stride,sr,sc,er,ec):
        return man
    est_runs=min(est_h,est_v)
    def decide(ds,de,fs,fe):
        if N>=2000 and est_runs<=max(1500,N//18):
            return "run"
        bal=min(ds,de)/max(ds,de) if max(ds,de) else 1
        frontier_ok=min(fs,fe)>=max(16,int(N**0.5)//16) and bal>=0.55
        if frontier_ok and wallfrac<=0.31 and max(R,C)<=3*min(R,C) and man>=80:
            return "astar"
        # N > 0 here, so the layer-cost comparison man*N < N*(open)*1560
        # simplifies to man against the open fraction alone.
        if frontier_ok and wallfrac<=0.32 and man < (1-wallfrac)*1560:
            return "bitset"
        return None
    budget=max(800,min(4000,N//8)) if N>800 else N+1
    res=_scalar(block,R,C,stride,sr,sc,er,ec,budget,decide)
    if res=="run":
        out=_run_graph(block,R,C,stride,sr,sc,er,ec,est_v<est_h,limit=max(4000,N//10))
        if out is not None: return out
        return _scalar(block,R,C,stride,sr,sc,er,ec,N+1,None)
    if res=="astar":
        out=_astar(block,R,C,stride,sr,sc,er,ec,cap=30*man+5000)
        if out is not None: return out
        return _scalar(block,R,C,stride,sr,sc,er,ec,N+1,None)
    if res=="bitset":
        return _bitset(block,R,C,stride,sr,sc,er,ec)
    return res

def main():
    in_dir=os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir=os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if os.path.isfile(in_dir): in_path=in_dir
    else:
        try: names=os.listdir(in_dir)
        except OSError: names=[]
        picked=None
        for name in names:
            if name.endswith(".in"): picked=name; break
        if picked is None and len(names)==1: picked=names[0]
        if picked is None:
            sys.stderr.write("maze: no input file in %s\n"%in_dir); return 2
        in_path=os.path.join(in_dir,picked)
    with open(in_path,"rb") as fh: data=fh.read()
    if data.endswith(b"\n"): data=data[:-1]
    answers=[str(solve(m)) for m in data.split(b"\n\n")] if data else []
    base=os.path.basename(in_path)
    if base.endswith(".in"): base=base[:-3]
    try: os.makedirs(out_dir,exist_ok=True)
    except OSError: pass
    out_path=os.path.join(out_dir,base+".out")
    with open(out_path,"wb") as fh: fh.write(("\n".join(answers)+"\n").encode("ascii"))
    try: os.chmod(out_path,0o644)
    except OSError: pass
    return 0
if __name__=="__main__": sys.exit(main())
