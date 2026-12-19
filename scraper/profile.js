((name) => {
  const txt = document.body.innerText.replace(/[：:．.]/g, m => m==="．"||m==="."?".":":");
  const flat = txt.replace(/\s+/g, " ");
  const num = s => s ? +s : null;
  let b=null,cup=null,w=null,h=null,t=null,age=null;
  let m = flat.match(/B\s*:?\.?\s*(\d{2,3})\s*(?:cm)?\s*[（(]?\s*([A-OＡ-Ｏ])?\s*(?:カップ|cup)?\s*[)）]?\s*[\/／・,、]?\s*W\s*:?\.?\s*(\d{2})\s*(?:cm)?\s*[\/／・,、]?\s*H\s*:?\.?\s*(\d{2,3})/i);
  if (!m) { const m2 = flat.match(/スリーサイズ\s*:?\s*(\d{2,3})\s*[（(]?([A-O])?[)）]?\s*[-\/／・]\s*(\d{2})\s*[-\/／・]\s*(\d{2,3})/); if (m2) m = m2; }
  if (m) { b=num(m[1]); cup=m[2]?m[2].replace(/[Ａ-Ｏ]/,c=>String.fromCharCode(c.charCodeAt(0)-0xFEE0)).toUpperCase():null; w=num(m[3]); h=num(m[4]); }
  if (b === null) { const pb = flat.match(/(?:^|[^A-Za-z])B\s*:?\.?\s*(\d{2,3})\s*(?:cm)?\s*[（(]\s*([A-O])/i); if (pb) { b = num(pb[1]); cup = pb[2].toUpperCase(); } }
  if (!cup) { const pc = flat.match(/(?:cm|㎝)\s*[（(]\s*([A-O])\s*(?:カップ)?\s*[)）]/i); if (pc) cup = pc[1].toUpperCase(); }
  if (!cup) { const c = flat.match(/(?:^|[^A-Za-z])([A-O])\s*(?:カップ|cup|CUP)/) || flat.match(/バスト(?:サイズ)?\s*:?\s*([A-O])(?![a-z])/); if (c) cup = c[1].toUpperCase(); }
  const tm = flat.match(/(?:身長|T|Ｔ|height)\s*:?\s*(1[3-8]\d)\s*(?:cm|㎝)?/i) || flat.match(/(1[3-8]\d)\s*(?:cm|㎝)/i);
  if (tm) t = num(tm[1]);
  const am = flat.match(/(?:AGE|年齢)\s*:?\s*(\d{2})/i) || flat.match(/[（(]\s*(\d{2})\s*(?:歳|才)?\s*[)）]/) || flat.match(/(\d{2})\s*(?:歳|才)/);
  if (am && +am[1] >= 18 && +am[1] < 60) age = num(am[1]);
  // 写真：名前入りのaltを優先、なければ上の方にある大きな縦長画像、最後に背景画像
  const nm = (name||"").replace(/\s|　/g,"");
  const abs = u => { try { return new URL(u, location.href).href; } catch(e) { return null; } };
  const bad = /logo|banner|bnr|icon|btn|button|sns|twitter|line|insta|bsky|header|footer|ranking|rank|bg_|title|loading|noimage|no_image|blank|arrow|\.svg|\.gif/i;
  const imgs = [...document.querySelectorAll("img")].map(i => ({src: abs(i.currentSrc || i.getAttribute("data-src") || i.getAttribute("data-lazy-src") || i.src), r: i.getBoundingClientRect(), alt: (i.alt||"").replace(/\s|　/g,"")}))
    .filter(x => x.src && !x.src.startsWith("data:") && !bad.test(x.src));
  let photo = null;
  const byAlt = nm && imgs.find(x => x.alt && x.alt.includes(nm) && x.r.width >= 60);
  if (byAlt) photo = byAlt.src;
  if (!photo) {
    const big = imgs.filter(x => x.r.width >= 150 && x.r.height >= 150 && x.r.height >= x.r.width * 0.9 && x.r.top + scrollY > 80)
      .sort((a,b) => (a.r.top - b.r.top) || (b.r.width*b.r.height - a.r.width*a.r.height));
    if (big[0]) photo = big[0].src;
  }
  if (!photo) {
    for (const el of document.querySelectorAll("[style*='background']")) {
      const u = (el.getAttribute("style").match(/url\(['"]?([^'")]+)/)||[])[1];
      const r = el.getBoundingClientRect();
      if (u && !bad.test(u) && r.width >= 150 && r.height >= 150) { photo = abs(u); break; }
    }
  }
  return {b, cup, w, h, t, age, photo};
})
