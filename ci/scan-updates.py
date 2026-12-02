#!/usr/bin/env python3
# 掃描：對每個現行配方，查 URL 表父目錄的檔案列表，比 pkgver 找新版本。
# 輸出每行 "pkgname 新版本號"；--all 輸出全部現行配方（全量重建）
import json,os,re,sys,html,subprocess
from urllib.parse import urlparse
allf = "--all" in sys.argv
urls=json.load(open(os.path.join(os.path.dirname(__file__),"sources.urls.json")))
def vkey(v):
    # pacman vercmp 語意：數字段視為 (1, 數值, 後綴)，字母後綴排在純數字之前
    # （2.18a < 2.18 < 2.47）。舊寫法把純數字段排成 (0,n)、帶字母段排成 (1,s)，
    # 使 '2.18a' 永遠大於任何 '2.x' → binutils 誤判「落後到 2.18a」。
    out=[]
    for p in re.split(r'[.\-_]',v):
        if p.isdigit(): out.append((1,int(p),''))
        elif p.rstrip('a').isdigit(): out.append((1,int(p.rstrip('a')),p[len(p.rstrip('a')):]))
        else: out.append((0,0,p))
    return out
for pkg in sorted(os.listdir("packages")):
    pb=f"packages/{pkg}/PKGBUILD"
    if not os.path.isfile(pb): continue
    t=open(pb,encoding="utf-8").read()
    if "OBSOLETE" in t: continue
    pv=re.search(r'^pkgver=(\S+)',t,re.M)
    if not pv: continue
    pv=pv.group(1)
    if allf:
        print(pkg); continue
    src=re.search(r'^source=\(([^)]*)\)',t,re.M|re.S)
    if not src: continue
    fn=re.findall(r'([\w.+-]+)\.(?:tar\.(?:xz|gz|bz2|zst)|zip)',src.group(1).replace("${pkgname}",pkg).replace("$pkgname",pkg).replace("${pkgver}",pv).replace("$pkgver",pv))
    if not fn: continue
    # 取主來源檔（與包同名優先）
    main=next((f for f in fn if f.startswith(pkg[:4])),fn[0])
    # 表以完整檔名 indexed（key 帶副檔名），而 main 是去掉副檔名的 stem，
    # 故比對雙方都去附檔名。舊寫法 `startswith(main+"-") or k==main` 永遠不
    # 命中（k=bash-5.3.tar.gz vs main=bash-5.3）→ 101/102 個包安靜 continue，
    # 看起來像「全部最新」。
    key=None
    for k in urls:
        stem=re.sub(r'\.(?:tar\.(?:xz|gz|bz2|zst)|zip)$','',k)
        if stem==main or stem.startswith(main+'-') or main.startswith(stem+'-'):
            key=k; break
    if not key: continue
    base=urls[key].rsplit("/",1)[0]+"/"
    try:
        # ftpmirror.gnu.org/*/ 回 nginx 302 到 mirror 節點，不跟就會拿到
        # 空 HTML 頁 → cands 空 → 安靜跳過。改用 curl -sL（會跟 redirect）。
        raw=subprocess.run(["curl","-sL","--max-time","30","-A","curl/8",base],
                           capture_output=True).stdout.decode("utf-8","ignore")
    except Exception as e:
        print(f"# {pkg} 掃描失敗 {e}",file=sys.stderr); continue
    # 上游套件名前綴：main 含現行版本（bash-5.3），要剝掉才是 name 前綴
    # （bash），否則 `bash-5.3-<ver>.tar.*` 永遠匹配不到 listing 裡真正的
    # `bash-5.3.tar.gz`，cands 恆空 → 每個包都安靜判「無新版」。
    name=main[:-len(pv)] if main.endswith(pv) else main
    cands=set(re.findall(re.escape(name)+r'-?(\d[\w.]*)\.tar\.(?:xz|gz|bz2|zst)',html.unescape(raw)))
    if not cands: continue
    latest=sorted(set(cands),key=vkey)[-1]
    try: newer=vkey(latest)>vkey(pv)
    except TypeError: newer=False
    if newer:
        print(pkg,latest)
