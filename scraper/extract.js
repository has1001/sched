(() => {
  const now = new Date();
  const DATE_RE = /(?<![\d\/])(\d{1,2})(?:\/|月)(\d{1,2})日?(?![\d:\/])/;
  const TIME_RE = /(\d{1,2})[:：](\d{2})\s*[〜～~\-－−ー―|｜]?\s*(?:翌)?\s*((\d{1,2})[:：](\d{2})|LAST|ラスト|ＬＡＳＴ)/i;
  const JTIME_RE = /(\d{1,2})時(\d{1,2}分)?\s*[〜～~\-－−ー―]\s*(翌)?(\d{1,2})時(\d{1,2}分)?|(\d{1,2})時(\d{1,2}分)?\s*[〜～~\-－−ー―]\s*(LAST|ラスト)/i;
  function toDate(m, d) {
    let best = null;
    for (const y of [now.getFullYear()-1, now.getFullYear(), now.getFullYear()+1]) {
      const dt = new Date(y, m-1, d);
      if (!best || Math.abs(dt-now) < Math.abs(best-now)) best = dt;
    }
    return best;
  }
  const DATE_G = new RegExp(DATE_RE.source, "g");
  const dcount = el => ((el.innerText||"").replace(/\d{4}\//g,"X").replace(/\d{1,2}:\d{2}/g,"T").match(DATE_G)||[]).length;
  const cands = [];
  for (const el of document.body.querySelectorAll("*")) {
    if (["SCRIPT","STYLE","NOSCRIPT"].includes(el.tagName)) continue;
    const t = (el.innerText||"").trim();
    if (!t || t.length > 40 || /\d{4}\//.test(t)) continue;
    const m = t.match(DATE_RE); if (!m) continue;
    if ([...el.children].some(c => DATE_RE.test((c.innerText||"")))) continue;
    if (el.offsetParent === null && getComputedStyle(el).position!=="fixed") continue;
    const dt = toDate(+m[1], +m[2]);
    const diff = (dt - new Date(now.getFullYear(), now.getMonth(), now.getDate()))/864e5;
    if (diff < -1 || diff > 14) continue;
    cands.push({el, dt});
  }
  const out = {};
  for (const {el, dt} of cands) {
    const key = (dt.getMonth()+1)+"/"+dt.getDate();
    let row = el;
    while (row.parentElement && row.parentElement !== document.body && dcount(row.parentElement) <= 1) row = row.parentElement;
    let txt = (row.innerText||"").replace(/\s+/g," ");
    let tm = txt.match(TIME_RE);
    if (!tm && row.nextElementSibling && dcount(row.nextElementSibling)===0) {
      const nt = (row.nextElementSibling.innerText||"").replace(/\s+/g," ");
      const nm = nt.match(TIME_RE) || nt.match(JTIME_RE);
      if (nm) { tm = nm; txt = nt; } else if (nt.trim()) { txt = nt; }
    }
    if (!tm) tm = txt.match(JTIME_RE);
    if (!tm && row.parentElement) {
      const P = row.parentElement, idx = [...P.children].indexOf(row), n = P.children.length;
      let A = P;
      for (let lvl = 0; lvl < 3 && A && !tm; lvl++) {
        let sib = A.nextElementSibling, tries = 0;
        while (sib && tries < 3) {
          const cand = [sib, ...sib.querySelectorAll("*")].find(e => e.children.length === n && dcount(e) === 0);
          if (cand) {
            const ct = (cand.children[idx].innerText||"").replace(/\s+/g," ");
            tm = ct.match(TIME_RE) || ct.match(JTIME_RE); txt = ct;
            A = null; break;
          }
          sib = sib.nextElementSibling; tries++;
        }
        if (A) A = A.parentElement;
      }
    }
    const val = tm ? tm[0] : null;
    let place = "";
    if (val) {
      place = txt.replace(tm[0], " ").replace(DATE_G, " ")
        .replace(/TEL予約|WEB予約|Web予約|ネット予約|本日出勤|出勤|予約(する|不可|受付中|可)?|空きあり|残りわずか|満員御礼|満了|受付終了|詳細|空き状況|翌|\||｜/gi, " ")
        .replace(/\d{1,2}[:：]\d{2}\s*[〜～~\-]?/g, " ")
        .replace(/[\(（\[]\s*(日|月|火|水|木|金|土|祝|SUN|MON|TUE|WED|THU|FRI|SAT)\s*[\)）\]]/gi, " ")
        .replace(/(^|\s)(日|月|火|水|木|金|土|祝|SUN|MON|TUE|WED|THU|FRI|SAT)(?=\s|$)/gi, " ")
        .replace(/\s+/g, " ").trim();
      if (place.length > 16) place = "";
    }
    const ds = dt.getFullYear()+"-"+String(dt.getMonth()+1).padStart(2,"0")+"-"+String(dt.getDate()).padStart(2,"0");
    if (!out[key] || (val && !out[key].time)) out[key] = {date: ds, time: val, place};
  }
  return Object.values(out).sort((a,b)=>a.date<b.date?-1:1);
})()
