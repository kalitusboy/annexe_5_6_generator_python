/* محرر مرئي: صفحة PDF الأصلية خلفية (pdf.js) + حقول كتابة فوق مواضع الحقول الحقيقية.
   ما تكتبه هنا يُكتب في حقول النموذج نفسها، وما يُحسب تلقائياً يظهر مظلَّلاً ولا يُعدَّل. */
const DocEditor = (() => {
  let pdfjs = null;
  const cache = {};
  const key = n => (n || '').normalize('NFC').toLowerCase();
  const iso2fr = v => v ? v.slice(0, 10).split('-').reverse().join('/') : '';
  const fr2iso = v => { const m = /^(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})$/.exec(v.trim()); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : null; };

  async function load(a) {
    if (cache[a]) return cache[a];
    const r = await fetch(`/api/templates/${a}/fields`);
    const info = await r.json();
    if (!r.ok) throw new Error(info.error || 'القالب غير متوفر');
    if (!pdfjs) {
      pdfjs = await import('/vendor/pdf.min.mjs');
      pdfjs.GlobalWorkerOptions.workerSrc = '/vendor/pdf.worker.min.mjs';
    }
    const doc = await pdfjs.getDocument({ url: `/api/templates/${a}/pdf` }).promise;
    return (cache[a] = { info, page: await doc.getPage(1) });
  }

  /** ctx: { bound: {اسم_الحقل: {el:'#id', date?:true}}, computed: name => string|boolean|undefined } */
  async function mount(host, annexe, ctx) {
    host.innerHTML = '<p class="hint">جاري تحميل النموذج…</p>';
    let info, page;
    try { ({ info, page } = await load(annexe)); }
    catch (e) { host.innerHTML = `<p class="hint" style="color:#fecaca">تعذر تحميل النموذج: ${e.message}</p>`; throw e; }
    const cssW = host.clientWidth || 800, scale = cssW / info.width, dpr = window.devicePixelRatio || 1;
    host.innerHTML = '';
    const doc = document.createElement('div'); doc.className = 'doc';
    doc.classList.toggle('bold', !!info.bold);
    doc.style.cssText = `aspect-ratio:${info.width}/${info.height};--k:${scale}`;
    const cv = document.createElement('canvas'); doc.append(cv); host.append(doc);
    const vp = page.getViewport({ scale: scale * dpr });
    cv.width = vp.width; cv.height = vp.height;
    page.render({ canvasContext: cv.getContext('2d'), viewport: vp, annotationMode: 0 });   // 0 = بدون ودجتات الفورم

    const nodes = [];
    for (const f of info.fields) {
      const [x0, y0, x1, y1] = f.rect, k = key(f.name), bound = ctx.bound[k];
      const isCb = f.type === '/Btn';
      const el = document.createElement(isCb || !bound ? 'div' : (f.multiline ? 'textarea' : 'input'));
      el.className = 'fld' + (isCb ? ' cb' : '') + (bound ? ' edit' : ' computed');
      el.title = bound ? f.name : f.name + ' (تلقائي)';
      el.style.cssText = `left:${x0 / info.width * 100}%;top:${y0 / info.height * 100}%;width:${(x1 - x0) / info.width * 100}%;height:${(y1 - y0) / info.height * 100}%;` +
        `font-size:calc(var(--k)*${isCb ? (y1 - y0) * 0.8 : f.size}px);` + (f.align === 'center' ? 'text-align:center;' : f.align === 'right' ? 'text-align:right;' : '');
      if (f.lines) {   // أسطر ثابتة فوق الخطوط المنقّطة (نفس هندسة الطباعة)
        const [b1, l1] = f.lines[0], pitch = f.lines[1][0] - f.lines[0][0];
        el.style.cssText += `padding:calc(var(--k)*${b1 - f.size * 0.82}px) 0 0 calc(var(--k)*${l1}px);line-height:calc(var(--k)*${pitch}px);resize:none;white-space:pre-wrap;`;
      } else if (f.multiline) el.style.cssText += 'line-height:1.15;padding-top:calc(var(--k)*2px);resize:none;';
      else if (!isCb) el.style.lineHeight = `calc(var(--k)*${y1 - y0}px)`;
      if (f.comb && bound) {   // رمز المستفيد: حرف في كل خانة
        const cell = (x1 - x0) / f.comb;
        el.maxLength = f.comb; el.style.letterSpacing = `calc(var(--k)*${cell - f.size * 0.5}px)`;
        el.style.paddingLeft = `calc(var(--k)*${(cell - f.size * 0.5) / 2}px)`;
      }
      if (bound) {
        const src = () => document.querySelector(bound.el);
        el.addEventListener('input', () => {
          const s = src(); if (!s) return;
          if (bound.date) { const iso = fr2iso(el.value); el.classList.toggle('bad', !!el.value && !iso); s.value = iso || ''; }
          else s.value = el.value;
          s.dispatchEvent(new Event('input', { bubbles: true }));
        });
        if (bound.date) el.placeholder = 'jj/mm/aaaa';
      }
      nodes.push({ el, k, bound, isCb });
      doc.append(el);
    }

    function sync() {
      for (const n of nodes) {
        if (n.bound) {
          if (document.activeElement === n.el) continue;
          const s = document.querySelector(n.bound.el);
          n.el.value = s ? (n.bound.date ? iso2fr(s.value) : s.value) : '';
        } else {
          const v = ctx.computed(n.k);
          n.el.textContent = n.isCb ? (v ? '✕' : '') : (v ?? '');
        }
      }
    }
    sync();
    return { sync };
  }
  return { mount };
})();
