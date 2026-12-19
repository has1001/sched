#!/usr/bin/env python3
"""出勤表ビルド
キャスト一覧（環境変数 CAST_LIST か casts.csv）の各ページを開いて出勤予定を読み取り、
スマホ向けの site/index.html を作る。ログには件数だけを出し、名前やURLは出さない。
"""
import asyncio, csv, datetime as dt, html, io, json, os, re, sys
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.async_api import async_playwright

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
EXTRACT_JS = (BASE / "extract.js").read_text(encoding="utf-8")
PROFILE_JS = (BASE / "profile.js").read_text(encoding="utf-8").strip()
JST = ZoneInfo("Asia/Tokyo")
DAYS = 7
CONCURRENCY = 6
WEEK = "月火水木金土日"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def read_list_text():
    url = os.environ.get("CAST_LIST_URL", "").strip()
    if url:
        m = re.search(r"/spreadsheets/d/([\w-]+)", url)
        if m and "export" not in url and "pub" not in url:
            url = f"https://docs.google.com/spreadsheets/d/{m[1]}/export?format=csv"
        try:
            import urllib.request
            with urllib.request.urlopen(url, timeout=30) as r:
                text = r.read().decode("utf-8-sig")
            if "http" in text and "<html" not in text[:200].lower():
                return text
            print("list url did not return csv; falling back")
        except Exception as e:
            print(f"list url fetch failed ({type(e).__name__}); falling back")
    return os.environ.get("CAST_LIST") or (ROOT / "casts.csv").read_text(encoding="utf-8-sig")


def load_casts():
    text = read_list_text()
    rows, seen = [], set()
    for r in csv.reader(io.StringIO(text.strip())):
        r = [c.strip() for c in r]
        if not r or not any(r) or r[0] in ("名前", "#") or r[0].startswith("#"):
            continue
        url = next((c for c in r if c.startswith("http")), "")
        if url in seen:
            continue
        seen.add(url)
        if not url:
            continue
        rest = r[:r.index(url)] + ["", "", ""]  # 名前,店名,エリア,URL（URLだけの行もOK）
        rows.append({"name": rest[0], "shop": rest[1], "area": rest[2], "url": url})
    return rows


def norm_time(t):
    if not t:
        return None
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"(\d{1,2})時(\d{1,2})分", lambda m: f"{m[1]}:{int(m[2]):02d}", t)
    t = re.sub(r"(\d{1,2})時", r"\1:00", t)
    t = t.replace("：", ":").replace("翌", "")
    m = re.match(r"(\d{1,2}):(\d{2})[〜～~\-－−ー―|｜]?((\d{1,2}):(\d{2})|LAST|ラスト|ＬＡＳＴ)", t, re.I)
    if not m:
        return t
    end = f"{int(m[4])}:{m[5]}" if m[4] else "LAST"
    return f"{int(m[1])}:{m[2]}〜{end}"


def start_minutes(t):
    m = re.match(r"(\d{1,2}):(\d{2})", t or "")
    if not m:
        return 9999
    h = int(m[1])
    if h < 6:  # 深夜スタートは日付の最後に
        h += 24
    return h * 60 + int(m[2])


def size_text(p):
    if not p:
        return ""
    parts = []
    if p.get("t"):
        parts.append(f"T{p['t']}")
    if p.get("b"):
        parts.append(f"B{p['b']}" + (f"({p['cup']})" if p.get("cup") else ""))
    elif p.get("cup"):
        parts.append(f"{p['cup']}カップ")
    if p.get("w"):
        parts.append(f"W{p['w']}")
    if p.get("h"):
        parts.append(f"H{p['h']}")
    return " ".join(parts)


def guess_name(title):
    t = re.split(r"[|｜│]| - |のプロフィール| プロフィール|さん$", title or "")[0]
    t = re.sub(r"【.*?】|[♦︎🟠]", "", t).strip()
    return t[:20]


async def fetch(ctx, sem, cast):
    async with sem:
        page = await ctx.new_page()
        try:
            for attempt in range(2):
                try:
                    await page.goto(cast["url"], wait_until="domcontentloaded", timeout=30000)
                    break
                except Exception:
                    if attempt:
                        raise
            try:
                await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            try:
                await page.wait_for_function(r"/\d{1,2}(\/|月)\d{1,2}/.test(document.body.innerText)", timeout=5000)
            except Exception:
                pass
            rows = await page.evaluate(EXTRACT_JS)
            title = await page.title()
            name = cast["name"] or guess_name(title)
            try:
                prof = await page.evaluate(f"({PROFILE_JS})({json.dumps(name, ensure_ascii=False)})")
            except Exception:
                prof = {}
            sched = {r["date"]: {"time": norm_time(r["time"]), "place": r.get("place") or ""} for r in rows}
            return {**cast, "name": name, "sched": sched, "ok": bool(rows),
                    "photo": prof.get("photo") or "", "size": size_text(prof), "age": prof.get("age")}
        except Exception:
            return {**cast, "name": cast["name"] or "?", "sched": {}, "ok": False}
        finally:
            await page.close()


def render(results, days, now):
    data = []
    for r in results:
        data.append({
            "n": r["name"], "s": r["shop"], "a": r["area"], "u": r["url"], "ok": r["ok"],
            "p": r.get("photo", ""), "z": r.get("size", ""), "g": r.get("age"),
            "d": {d: v for d, v in r["sched"].items()},
        })
    day_list = [{"iso": d.isoformat(), "label": f"{d.month}/{d.day}", "wd": WEEK[d.weekday()],
                 "sat": d.weekday() == 5, "sun": d.weekday() == 6} for d in days]
    payload = json.dumps({"casts": data, "days": day_list, "updated": now.strftime("%m/%d %H:%M")},
                         ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload)


TEMPLATE = r"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex,nofollow">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Schedule">
<meta name="theme-color" content="#111">
<title>Schedule</title>
<style>
:root{--bg:#0f0f10;--card:#1b1b1e;--line:#2a2a2e;--text:#f2f2f2;--sub:#9a9aa2;--accent:#ff5c8a;--sat:#6ea8ff;--sun:#ff6b6b}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,"Hiragino Sans",sans-serif;font-size:15px;padding-bottom:env(safe-area-inset-bottom)}
header{position:sticky;top:0;z-index:5;background:rgba(15,15,16,.92);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);padding:calc(env(safe-area-inset-top) + 10px) 14px 8px;border-bottom:1px solid var(--line)}
.top{display:flex;justify-content:space-between;align-items:baseline}
.top h1{font-size:17px;margin:0}.top .up{color:var(--sub);font-size:12px}
.mode{display:flex;gap:6px;margin:10px 0 8px}
.mode button,.days button,.chips button{border:1px solid var(--line);background:var(--card);color:var(--text);border-radius:999px;padding:6px 12px;font-size:13px;white-space:nowrap}
.mode button.on,.days button.on,.chips button.on{background:var(--accent);border-color:var(--accent);color:#fff}
.days,.chips{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;padding-bottom:2px}
.days::-webkit-scrollbar,.chips::-webkit-scrollbar{display:none}
.days button{display:flex;flex-direction:column;align-items:center;min-width:52px;border-radius:12px;padding:5px 8px;line-height:1.2}
.days button small{font-size:11px;opacity:.8}.days .sat small{color:var(--sat)}.days .sun small{color:var(--sun)}
.days button.on small{color:#fff}
.days .cnt{font-size:10px;opacity:.75}
.search{width:100%;margin-top:8px;background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:8px 10px;font-size:16px}
.chips{margin-top:8px}
main{padding:10px 12px 40px}
.card{display:flex;gap:12px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:8px;color:inherit;text-decoration:none}
.ph{width:64px;height:64px;border-radius:12px;object-fit:cover;object-position:50% 15%;background:#26262a;flex:none}
.ph.lg{width:64px;height:64px}
.card .t{font-weight:700;font-size:15px;margin-bottom:1px;color:var(--accent);font-variant-numeric:tabular-nums}
.card .n{font-weight:600}.card .n small{color:var(--sub);font-weight:400;font-size:12px;margin-left:4px}
.sz{color:#c9c9d1;font-size:12px;margin-top:2px;font-variant-numeric:tabular-nums}.card .meta{color:var(--sub);font-size:12px;margin-top:2px}
.pl{display:inline-block;background:#2b2230;color:#ffb3c8;border-radius:6px;padding:1px 6px;font-size:11px;margin-right:4px}
.empty{color:var(--sub);text-align:center;padding:40px 0}
.week{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 12px;margin-bottom:8px}
.week .hd{display:flex;gap:10px;align-items:center}.week .hd .nm{flex:1;min-width:0}
.week .hd .nm span{display:block}
.week .hd a{color:var(--text);font-weight:600;text-decoration:none}
.week .hd span{color:var(--sub);font-size:12px}
.grid{display:grid;grid-template-columns:repeat(7,1fr);gap:3px;margin-top:8px}
.grid div{background:#141416;border-radius:6px;text-align:center;padding:4px 0;font-size:10px;color:var(--sub);min-height:40px}
.grid div b{display:block;font-size:10px;font-weight:500}
.grid div.on{background:#3a1d29;color:#ffd0dd}
.grid div.on i{font-style:normal;display:block;font-size:10px;line-height:1.25;margin-top:2px}
.ng{border-color:#5a3a1a}.ng .hd span{color:#ffae57}
h2{font-size:13px;color:var(--sub);font-weight:600;margin:18px 4px 8px}
</style></head><body>
<header>
  <div class="top"><h1>出勤</h1><span class="up" id="up"></span></div>
  <div class="mode"><button id="m-day" class="on">日付</button><button id="m-cast">キャスト</button></div>
  <div class="days" id="days"></div>
  <input class="search" id="q" type="search" placeholder="名前・店・地域で絞り込み">
  <div class="chips" id="chips"></div>
</header>
<main id="main"></main>
<script>
const D = __DATA__;
let mode = "day", day = D.days[0].iso, q = "", area = "";
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const startMin = t => { const m = /^(\d{1,2}):(\d{2})/.exec(t||""); if (!m) return 9999; let h = +m[1]; if (h < 6) h += 24; return h*60 + +m[2]; };
const ph = (c, cls) => c.p ? '<img class="ph'+(cls?" "+cls:"")+'" src="'+esc(c.p)+'" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(Object.assign(document.createElement(\'div\'),{className:this.className}))">' : '<div class="ph'+(cls?" "+cls:"")+'"></div>';
const age = c => c.g ? '<small>'+c.g+'歳</small>' : '';
const hay = (c, p) => (c.n + " " + c.s + " " + c.a + " " + (p||"")).toLowerCase();
const match = (c, p) => (!q || hay(c,p).includes(q.toLowerCase())) && (!area || hay(c,p).includes(area.toLowerCase()));
$("#up").textContent = D.updated + " 更新";

// 地域チップ：出勤ルームと店エリアから多い順に
const freq = {};
D.casts.forEach(c => {
  const set = new Set();
  (c.a||"").split(/[・\/、,\s]+/).forEach(x => x && set.add(x.replace(/ルーム$/,"")));
  Object.values(c.d).forEach(v => v.time && v.place && set.add(v.place.replace(/ルーム$|《.*》|\(.*\)/g,"").trim()));
  set.forEach(x => { if (x && x.length <= 8) freq[x] = (freq[x]||0) + 1; });
});
const areas = Object.entries(freq).sort((a,b)=>b[1]-a[1]).slice(0,16).map(x=>x[0]);
function drawChips(){
  $("#chips").innerHTML = ['<button data-a="" class="'+(area?"":"on")+'">全エリア</button>'].concat(areas.map(a=>'<button data-a="'+esc(a)+'" class="'+(area===a?"on":"")+'">'+esc(a)+'</button>')).join("");
}
$("#chips").onclick = e => { const b = e.target.closest("button"); if (!b) return; area = b.dataset.a; drawChips(); draw(); };

function drawDays(){
  $("#days").style.display = mode==="day" ? "" : "none";
  $("#days").innerHTML = D.days.map((d,i) => {
    const n = D.casts.filter(c => c.d[d.iso]?.time && match(c, c.d[d.iso].place)).length;
    return '<button data-d="'+d.iso+'" class="'+(d.iso===day?"on ":"")+(d.sat?"sat":d.sun?"sun":"")+'">'+(i===0?"今日":i===1?"明日":d.label)+'<small>'+(i<2?d.label+" ":"")+d.wd+'</small><span class="cnt">'+n+'人</span></button>';
  }).join("");
}
$("#days").onclick = e => { const b = e.target.closest("button"); if (!b) return; day = b.dataset.d; draw(); };
$("#m-day").onclick = () => { mode="day"; $("#m-day").classList.add("on"); $("#m-cast").classList.remove("on"); draw(); };
$("#m-cast").onclick = () => { mode="cast"; $("#m-cast").classList.add("on"); $("#m-day").classList.remove("on"); draw(); };
$("#q").oninput = e => { q = e.target.value.trim(); draw(); };

function draw(){
  drawDays();
  const m = $("#main");
  if (mode === "day") {
    const list = D.casts.filter(c => c.d[day]?.time && match(c, c.d[day].place))
      .sort((a,b) => startMin(a.d[day].time) - startMin(b.d[day].time));
    m.innerHTML = list.length ? list.map(c => {
      const v = c.d[day];
      return '<a class="card" href="'+esc(c.u)+'" target="_blank" rel="noreferrer">'+ph(c)+'<div style="min-width:0"><div class="t">'+esc(v.time)+'</div><div class="n">'+esc(c.n)+age(c)+'</div>'+(c.z?'<div class="sz">'+esc(c.z)+'</div>':'')+'<div class="meta">'+(v.place?'<span class="pl">'+esc(v.place)+'</span>':'')+esc(c.s)+(c.a&&!v.place?' ・ '+esc(c.a):'')+'</div></div></a>';
    }).join("") : '<div class="empty">出勤なし</div>';
    const ng = D.casts.filter(c => !c.ok && match(c));
    if (ng.length) m.innerHTML += '<h2>読み取れなかったページ</h2>' + ng.map(c => '<a class="card ng" href="'+esc(c.u)+'" target="_blank" rel="noreferrer"><div class="t" style="color:#ffae57">?</div><div><div class="n">'+esc(c.n)+'</div><div class="meta">'+esc(c.s)+'</div></div></a>').join("");
  } else {
    const list = D.casts.filter(c => match(c, Object.values(c.d).map(v=>v.place).join(" ")))
      .sort((a,b) => {
        const fa = D.days.findIndex(d => a.d[d.iso]?.time), fb = D.days.findIndex(d => b.d[d.iso]?.time);
        return (fa<0?99:fa) - (fb<0?99:fb);
      });
    m.innerHTML = list.map(c => '<div class="week'+(c.ok?"":" ng")+'"><div class="hd">'+ph(c,"lg")+'<div class="nm"><a href="'+esc(c.u)+'" target="_blank" rel="noreferrer">'+esc(c.n)+'</a> '+(c.g?'<small style="color:var(--sub)">'+c.g+'歳</small>':'')+(c.z?'<span class="sz">'+esc(c.z)+'</span>':'')+'<span>'+(c.ok?esc(c.s):"読み取れず")+'</span></div></div><div class="grid">'+
      D.days.map(d => { const v = c.d[d.iso]; return v?.time ? '<div class="on"><b>'+d.label+'</b><i>'+esc(v.time).replace("〜","<br>〜")+'</i>'+(v.place?'<i>'+esc(v.place.slice(0,5))+'</i>':'')+'</div>' : '<div><b>'+d.label+'</b>'+(v?"–":"")+'</div>'; }).join("")+'</div></div>').join("");
  }
}
drawChips(); draw();
</script></body></html>"""


async def main():
    casts = load_casts()
    now = dt.datetime.now(JST)
    today = now.date() if now.hour >= 5 else now.date() - dt.timedelta(days=1)  # 朝5時までは前日扱い
    days = [today + dt.timedelta(days=i) for i in range(DAYS)]
    sem = asyncio.Semaphore(CONCURRENCY)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(locale="ja-JP", timezone_id="Asia/Tokyo", user_agent=UA,
                                        viewport={"width": 1280, "height": 900})
        await ctx.route("**/*", lambda route: route.abort()
                        if route.request.resource_type in ("media", "font") else route.continue_())
        results = await asyncio.gather(*[fetch(ctx, sem, c) for c in casts])
        await browser.close()
    ok = sum(r["ok"] for r in results)
    print(f"{ok}/{len(results)} pages parsed")
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(results, days, now), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
