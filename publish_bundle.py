"""Пакет для выкладки отчётов без локального сервера: data/publish/<имя>/.

Отчёты в data/reports/ ссылаются на кадры ../frames/<md5>/h_NNN.jpg, вне localhost они не открываются.
Скрипт собирает нужные кадры в листы (сотни кадров на файл), кладёт рядом копии отчётов
и общую страницу со вкладками. Сами отчёты не меняются: в копию добавляется только загрузчик кадров.

  .venv/bin/python publish_bundle.py --name wos_ios
"""
import argparse
import json
import re
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent
REPORTS = ROOT / "data" / "reports"
FRAMES = ROOT / "data" / "frames"
FRAME_RE = re.compile(r"\.\./frames/([0-9a-f]{32})/h_(\d+)\.jpg")
SHEET_W, ROW_H, ROWS = 1728, 256, 4  # 12 кадров 144 px в ряд, 4 ряда: лист весит мало и в памяти
META = '<meta charset="utf-8">'

# (файл отчёта, подпись вкладки, якорь, набор кадров, кадры заданы в разметке)
PAGES = [
    ("hooks_plus_{n}.html", "Хуки и тела + история", "main", "hooks", False),
    ("history_{n}.html", "Только история", "history", "hooks", False),
    ("hooks_{n}.html", "Только хуки и тела", "hooks", "hooks", False),
    ("tree_{n}.html", "Древо", "tree", "tree", True),
]

# Загрузчик: перехватывает src кадров и показывает нужный кусок листа фоном картинки (CSS-спрайт).
# Лист подгружается, только когда кадр рядом с экраном.
SHIM = r"""(()=>{
const M=window.FRAME_TILES;if(!M)return;
const RE=/([0-9a-f]{32})\/h_(\d+)\.jpg/;
const tileOf=s=>{const m=RE.exec(String(s));return m&&M.tiles[m[1]]&&M.tiles[m[1]][m[2]]||null};
const setAttr=Element.prototype.setAttribute;
const srcDesc=Object.getOwnPropertyDescriptor(HTMLImageElement.prototype,"src");
const holder=(w,h)=>"data:image/svg+xml,"+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"/>`);
function paint(img){const t=img.__ft;if(!t)return;const [si,x,y,w,h]=t,[W,H]=M.size[si],st=img.style;
 st.backgroundImage=`url("${M.sheets[si]}")`;st.backgroundSize=`${W/w*100}% ${H/h*100}%`;
 st.backgroundPosition=`${W>w?x/(W-w)*100:0}% ${H>h?y/(H-h)*100:0}%`}
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){io.unobserve(e.target);paint(e.target)}}),{rootMargin:"1200px 0px"});
function ask(img,t){img.__ft=t;const st=img.style;st.backgroundImage="";st.backgroundRepeat="no-repeat";st.backgroundColor="rgba(128,128,128,.16)";
 setAttr.call(img,"src",holder(t[3],t[4]));io.unobserve(img);io.observe(img)}
function plain(img){if(!img.__ft)return;img.__ft=null;io.unobserve(img);img.style.backgroundImage="";img.style.backgroundColor=""}
Element.prototype.setAttribute=function(n,v){
 if(n==="src"&&this instanceof HTMLImageElement){const t=tileOf(v);if(t){ask(this,t);return}plain(this)}
 return setAttr.call(this,n,v)};
Object.defineProperty(HTMLImageElement.prototype,"src",{configurable:true,enumerable:true,
 get(){return srcDesc.get.call(this)},set(v){const t=tileOf(v);if(t)ask(this,t);else{plain(this);srcDesc.set.call(this,v)}}});
// кадры из готовой разметки (древо)
function scan(){document.querySelectorAll("img[data-f]").forEach(i=>{const t=tileOf(i.dataset.f);if(t)ask(i,t)})}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",scan);else scan();
// в песочнице смена адреса может быть запрещена — отчёт не должен из-за этого падать
const rs=history.replaceState;history.replaceState=function(){try{return rs.apply(this,arguments)}catch(e){}};
})();
"""

INDEX = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
/* одна строка вкладок сверху, под ней отчёт во всю высоту; цвета — как в самих отчётах */
:root{--page:#f9f9f9;--bar:#fff;--text:#191919;--muted:#666;--line:rgba(11,11,11,.12);--accent:#257de0;--chip:#eef3fb;
 --body:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--page:#0b0b0b;--bar:#191919;--text:#efefef;--muted:#9c9c9c;--line:rgba(255,255,255,.12);--accent:#338ced;--chip:#22262d;color-scheme:dark}}
:root[data-theme="dark"]{--page:#0b0b0b;--bar:#191919;--text:#efefef;--muted:#9c9c9c;--line:rgba(255,255,255,.12);--accent:#338ced;--chip:#22262d;color-scheme:dark}
html,body{height:100%;margin:0}
body{display:flex;flex-direction:column;background:var(--page);color:var(--text);font:14px/1.4 var(--body)}
nav{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;padding:8px 16px 0;background:var(--bar);border-bottom:1px solid var(--line)}
nav button{border:0;background:none;color:var(--muted);font:inherit;font-weight:600;padding:8px 12px;border-bottom:2px solid transparent;cursor:pointer;border-radius:6px 6px 0 0}
nav button:hover{background:var(--chip)}
nav button:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
nav button[aria-selected="true"]{color:var(--text);border-color:var(--accent)}
nav .info{margin-left:auto;color:var(--muted);font-size:12px;padding:0 0 8px;font-variant-numeric:tabular-nums}
main{flex:1;position:relative;min-height:0}
iframe{position:absolute;inset:0;width:100%;height:100%;border:0;background:var(--page)}
</style></head><body>
<nav role="tablist" id="tabs"></nav>
<main id="views"></main>
<script>
const PAGES=__PAGES__;
const tabs=document.getElementById("tabs"),views=document.getElementById("views"),frames={};
PAGES.forEach(p=>{const b=document.createElement("button");b.setAttribute("role","tab");b.id="tab-"+p.id;b.textContent=p.label;
 b.onclick=()=>{show(p.id);try{location.hash=p.id}catch(e){}};tabs.append(b)});
const info=document.createElement("span");info.className="info";info.textContent=__INFO__;tabs.append(info);
function show(id){const p=PAGES.find(x=>x.id===id)||PAGES[0];
 if(!frames[p.id]){const f=document.createElement("iframe");f.title=p.label;f.src=p.file;frames[p.id]=f;views.append(f)}
 PAGES.forEach(x=>{if(frames[x.id])frames[x.id].hidden=x.id!==p.id;document.getElementById("tab-"+x.id).setAttribute("aria-selected",String(x.id===p.id))})}
const fromHash=()=>show(location.hash.slice(1));
addEventListener("hashchange",fromHash);fromHash();
</script></body></html>
"""


def pack(keys, out, prefix):
    """Кадры в листы рядами по 256 px. Возвращает имена листов, их размеры и {md5: {номер: [лист, x, y, w, h]}}."""
    sheets, sizes, tiles = [], [], {}
    cur, x, y, used = None, 0, 0, 0

    def flush():
        nonlocal cur
        if cur is None:
            return
        name = f"{prefix}{len(sheets):02d}.webp"
        cur.crop((0, 0, SHEET_W, used)).save(out / name, "WEBP", quality=82, method=4)
        sheets.append(name)
        sizes.append([SHEET_W, used])
        cur = None

    for md, num in keys:
        with Image.open(FRAMES / md / f"h_{num}.jpg") as im:
            im = im.convert("RGB")
        w, h = im.size
        if h > ROW_H or w > SHEET_W:
            k = min(ROW_H / h, SHEET_W / w)
            im = im.resize((max(1, round(w * k)), max(1, round(h * k))))
            w, h = im.size
        if cur is not None and x + w > SHEET_W:
            x, y = 0, y + ROW_H
        if cur is not None and y + ROW_H > ROW_H * ROWS:
            flush()
        if cur is None:
            cur, x, y, used = Image.new("RGB", (SHEET_W, ROW_H * ROWS)), 0, 0, 0
        cur.paste(im, (x, y))
        tiles.setdefault(md, {})[num] = [len(sheets), x, y, w, h]
        x, used = x + w, y + ROW_H
    flush()
    return sheets, sizes, tiles


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", default="wos_ios", help="суффикс отчётов: hooks_<name>.html и т. д.")
    ap.add_argument("--title", help="заголовок общей страницы; по умолчанию «Креативы <name>»")
    a = ap.parse_args()

    pages = [(f.format(n=a.name), lab, pid, kind, static) for f, lab, pid, kind, static in PAGES]
    pages = [p for p in pages if (REPORTS / p[0]).exists()]
    if not pages:
        raise SystemExit(f"нет отчётов *_{a.name}.html в {REPORTS}")
    html = {p[0]: (REPORTS / p[0]).read_text("utf-8") for p in pages}
    for name, text in html.items():
        if "access_token" in text:
            raise SystemExit(f"{name}: в отчёте есть access_token, выкладывать нельзя")
        if META not in text:
            raise SystemExit(f"{name}: не нашёл {META}")

    out = ROOT / "data" / "publish" / a.name
    if out.exists():
        shutil.rmtree(out)
    (out / "s").mkdir(parents=True)

    # кадры по наборам, в порядке появления в отчётах
    sets = {}
    for name, _, _, kind, _ in pages:
        sets.setdefault(kind, {}).update(dict.fromkeys(FRAME_RE.findall(html[name])))
    for kind, keys in sets.items():
        sheets, sizes, tiles = pack(list(keys), out / "s", kind[0])
        manifest = {"sheets": ["s/" + s for s in sheets], "size": sizes, "tiles": tiles}
        (out / f"tiles_{kind}.js").write_text(
            "window.FRAME_TILES=" + json.dumps(manifest, separators=(",", ":")) + ";\n", "utf-8")
        print(f"{kind}: кадров {len(keys)}, листов {len(sheets)}")

    (out / "shim.js").write_text(SHIM, "utf-8")
    for name, _, _, kind, static in pages:
        text = html[name]
        if static:
            text = text.replace('src="../frames/', 'data-f="')
        inject = f'<script src="tiles_{kind}.js"></script><script src="shim.js"></script>'
        (out / name).write_text(text.replace(META, META + inject, 1), "utf-8")

    snap = next((m.group(1) for t in html.values() for m in [re.search(r'"snap": "(\d{4}-\d\d-\d\d)"', t)] if m), "")
    index = (INDEX
             .replace("__TITLE__", a.title or f"Креативы {a.name}")
             .replace("__PAGES__", json.dumps([{"id": pid, "label": lab, "file": f} for f, lab, pid, _, _ in pages],
                                              ensure_ascii=False))
             .replace("__INFO__", json.dumps(f"срез на {snap}" if snap else "", ensure_ascii=False)))
    (out / "index.html").write_text(index, "utf-8")

    files = sorted(p for p in out.rglob("*") if p.is_file())
    print(f"{out}: файлов {len(files)}, {sum(p.stat().st_size for p in files) / 1048576:.1f} МБ")


if __name__ == "__main__":
    main()
