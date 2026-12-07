/* واجهة نظام ملاحق السكن الريفي — JavaScript عادي بلا مكتبات */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => '<bdi dir="ltr">' + String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ' DA</bdi>';
const fdate = d => d ? d.slice(0, 10).split('-').reverse().join('/') : '';
const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

async function api(method, path, body) {
  const r = await fetch('/api' + path, { method, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'خطأ ' + r.status);
  return j;
}
function toast(msg, type = '') {
  const t = document.createElement('div'); t.className = 'toast ' + type; t.textContent = msg;
  $('#toasts').append(t); setTimeout(() => t.remove(), type === 'err' ? 6000 : 3000);
}
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, 'err'); } };

let META, LK, openBen = null;
const TR = () => META.tranches, BT = () => META.building_types;

/* ---------- عارض PDF (معاينة + طباعة) ---------- */
function openViewer(items) {                 // items: [{label, src, download}]
  const m = $('#modal'), frame = $('#m-frame');
  const show = it => {
    frame.src = it.src + '#toolbar=0&navpanes=0';
    $('#m-download').href = it.download; $('#m-tab').href = it.src;
    $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.src === it.src));
  };
  $('#modal-tabs').innerHTML = items.length > 1 ? items.map(i => `<button class="tab" data-src="${i.src}">${esc(i.label)}</button>`).join('') : `<b>${esc(items[0].label)}</b>`;
  $$('.tab').forEach((t, i) => t.onclick = () => show(items[i]));
  m.classList.remove('hidden'); show(items[0]);
}
$('#m-close').onclick = () => { $('#modal').classList.add('hidden'); $('#m-frame').src = 'about:blank'; };
$('#m-print').onclick = () => { try { $('#m-frame').contentWindow.focus(); $('#m-frame').contentWindow.print(); } catch { window.open($('#m-tab').href, '_blank'); } };
const docItem = d => ({ label: `الملحق ${d.annexe}`, src: `/api/documents/${d.id}/pdf`, download: `/api/documents/${d.id}/pdf?download=1` });

/* ---------- الموجِّه ---------- */
const VIEWS = { dashboard, new: newForm, beneficiaries, documents, settings };
async function route() {
  const name = (location.hash.replace('#/', '') || 'dashboard').split('?')[0];
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.r === name));
  try { LK = await api('GET', '/lookups'); await (VIEWS[name] || dashboard)(); } catch (e) { toast(e.message, 'err'); }
}
window.addEventListener('hashchange', route);

/* ---------- لوحة التحكم ---------- */
async function dashboard() {
  const s = await api('GET', '/stats');
  const bars = (rows, label) => {
    const max = Math.max(1, ...rows.map(r => r.n));
    return rows.length ? `<div class="bars">${rows.map(r => `<div class="bar"><span>${esc(label(r.k))}</span><i style="width:${r.n / max * 100}%"></i><em>${r.n}</em></div>`).join('')}</div>` : '<p class="hint">لا توجد بيانات بعد</p>';
  };
  const trLabel = k => TR()[k] || k;
  $('#view').innerHTML = `
    <h1>لوحة التحكم</h1><p class="sub">ملخص الملفات والملاحق المولَّدة</p>
    <div class="grid g5" style="margin-bottom:18px">
      <div class="stat"><span>المستفيدون</span><b>${s.beneficiaries}</b></div>
      <div class="stat"><span>الملاحق المولَّدة</span><b>${s.documents}</b><span>الملحق 05: ${s.documents_05} · الملحق 06: ${s.documents_06}</span></div>
      <div class="stat ok"><span>مبالغ طلبات الصرف</span><b style="font-size:20px">${money(s.amount_requested)}</b></div>
      <div class="stat warn"><span>بانتظار طلب الشطر الثاني</span><b>${s.awaiting_t2}</b></div>
      <div class="stat"><span>بلا أي ملحق بعد</span><b>${s.without_documents}</b></div>
    </div>
    <div class="grid g2">
      <div class="card"><h2>طلبات الصرف حسب الشطر</h2>${bars(s.by_tranche, trLabel)}<p class="hint">${s.by_tranche.map(r => `${trLabel(r.k)}: ${money(r.amount)}`).join(' · ')}</p></div>
      <div class="card"><h2>نوع البناء</h2>${bars(s.by_building, k => BT()[k] || k)}<h2 style="margin-top:18px">البنك</h2>${bars(s.by_bank, k => k)}</div>
      <div class="card"><h2>أكثر البلديات</h2>${bars(s.by_commune, k => k)}</div>
      <div class="card"><h2>الملاحق شهرياً</h2>${bars(s.by_month, k => k)}</div>
    </div>
    ${s.by_subdivisionnaire.length ? `<div class="card"><h2>محاضر المعاينة حسب المعاين</h2>${bars(s.by_subdivisionnaire, k => k)}</div>` : ''}`;
}

/* ---------- ملف جديد / طباعة ---------- */
const opt = (items, sel, ph) => (ph ? `<option value="">${ph}</option>` : '') + items.map(i => `<option value="${esc(i.id ?? i[0])}" ${String(i.id ?? i[0]) === String(sel) ? 'selected' : ''}>${esc(i.name ?? i[1])}</option>`).join('');

async function newForm() {
  const pre = openBen; openBen = null;
  const today = new Date().toISOString().slice(0, 10);
  $('#view').innerHTML = `
  <h1>ملف جديد / طباعة الملاحق</h1><p class="sub">أدخل البيانات مرة واحدة ليتولد الملحقان بنفس شكل النموذج الرسمي</p>
  <div class="card"><h2><span class="num">1</span>الموقع</h2><div class="grid g3">
    <div><label>الولاية</label><select id="f-wilaya"></select></div>
    <div><label>الدائرة</label><select id="f-daira"></select></div>
    <div><label>البلدية<b class="req">*</b></label><select id="f-commune"></select></div></div></div>

  <div class="card"><h2><span class="num">2</span>المستفيد</h2>
    <div class="row"><div><label>رقم القرار / رمز المستفيد<b class="req">*</b> <span class="hint">— اكتب آخر 5 أرقام فقط وسيُكمَّل الباقي تلقائياً إن كان مسجلاً</span></label><input id="f-code" class="ltr" inputmode="numeric" autocomplete="off"></div>
      <div class="fit"><button class="btn" id="b-find">🔍 بحث</button></div></div>
    <div id="matches" class="chips"></div><div id="codehint" class="hint"></div>
    <div class="grid g2" style="margin-top:14px">
      <div><label>الاسم واللقب /اسم الأب (بالحروف اللاتينية)<b class="req">*</b></label><input id="f-nom" class="ltr" placeholder="HAMITI NASSIM /SAID"></div>
      <div><label>العنوان / الفرقة</label><input id="f-adresse" class="ltr"></div>
      <div><label>رقم الحساب (CCP)<b class="req">*</b></label><input id="f-account" class="ltr"></div>
      <div><label>البنك / الدفع</label><select id="f-bank">${META.banks.map(b => `<option>${b}</option>`).join('')}</select></div>
      <div><label>تاريخ القرار<b class="req">*</b></label><input id="f-ddec" type="date"></div>
      <div><label>رقم هاتف (اختياري)</label><input id="f-phone" class="ltr"></div></div></div>

  <div class="card"><h2><span class="num">3</span>الملف والطلب</h2><div class="grid g3">
    <div><label>نوع البناء</label><select id="f-building">${opt(Object.entries(BT()), 'talia')}</select></div>
    <div><label>الشطر المطلوب</label><select id="f-tranche">${opt(Object.entries(TR()), 't1')}</select></div>
    <div><label>الملاحق المراد توليدها</label><div class="seg"><label class="check"><input type="checkbox" id="a05" checked> الملحق 05</label><label class="check"><input type="checkbox" id="a06" checked> الملحق 06</label></div></div>
    <div><label>رقم رخصة البناء <span class="hint">(إجباري للملحق 06)</span></label><input id="f-permis" class="ltr"></div>
    <div><label>تاريخ الرخصة</label><input id="f-permisd" type="date"></div>
    <div id="w-dem"><label>تاريخ الطلب (اختياري — يترك فارغاً للكتابة اليدوية)</label><input id="f-ddem" type="date"></div></div>
    <div id="preview" class="preview" style="margin-top:16px"></div></div>

  <div class="card" id="c06"><h2><span class="num">4</span>الملحق 06 — محضر معاينة الأشغال</h2><div class="grid g3">
    <div><label>الموظف المكلف بالمعاينة</label><select id="f-sub">${opt(LK.subdivisionnaires, '')}</select></div>
    <div><label>تاريخ المعاينة (اختياري)</label><input id="f-dvis" type="date"></div>
    <div><label>تاريخ تحرير المحضر (اختياري)</label><input id="f-dpv" type="date"></div>
    <div><label>ملاحظات الشطر الأول</label><textarea dir="auto" id="f-o1"></textarea></div>
    <div><label>ملاحظات الشطر الثاني</label><textarea dir="auto" id="f-o2"></textarea></div>
    <div><label>ملاحظات تكميلية</label><textarea dir="auto" id="f-oc"></textarea></div></div></div>

  <div class="card"><div class="row" style="align-items:center;margin-bottom:12px"><h2 style="margin:0"><span class="num">5</span>التحرير مباشرة على الوثيقة <span class="hint">(اختياري)</span></h2>
    <div class="fit seg"><button class="btn sm" id="e-05">الملحق 05</button><button class="btn sm" id="e-06">الملحق 06</button>
      <button class="btn sm" id="e-style" title="تبديل نمط التظليل">🎨 خلفية زرقاء</button></div></div>
    <div class="legend"><span><i style="background:rgba(253,224,71,.8);border:2px solid #ca8a04"></i>مكان تكتب فيه</span><span><i style="background:rgba(16,185,129,.25);border:1.5px dashed #059669"></i>يُملأ تلقائياً</span><span>الخلفية هي صفحة PDF الأصلية نفسها، والطباعة بنفس الخط والأحجام.</span></div>
    <div class="doc-wrap hidden" id="e-host"></div></div>

  <div class="sticky-bar"><button class="btn primary big" id="b-gen">🖨️ توليد ومعاينة PDF</button></div>`;

  // --- الولاية → الدائرة → البلدية (علاقة هرمية) ---
  const wSel = $('#f-wilaya'), dSel = $('#f-daira'), cSel = $('#f-commune');
  const dairasOf = () => (LK.wilayas.find(w => w.id == wSel.value) || { dairas: [] }).dairas;
  const fillD = () => { dSel.innerHTML = opt(dairasOf(), '', ''); fillC(); };
  const fillC = () => { const d = dairasOf().find(x => x.id == dSel.value); cSel.innerHTML = opt(d ? d.communes : [], '', ''); };
  wSel.innerHTML = opt(LK.wilayas, ''); wSel.onchange = fillD; dSel.onchange = fillC; fillD();
  const setCommune = id => { for (const w of LK.wilayas) for (const d of w.dairas) if (d.communes.some(c => c.id == id)) { wSel.value = w.id; fillD(); dSel.value = d.id; fillC(); cSel.value = id; return; } };

  const fill = b => {
    $('#f-code').value = b.code; $('#f-nom').value = b.nom_prenom; $('#f-adresse').value = b.adresse; $('#f-account').value = b.account_no;
    $('#f-bank').value = b.bank; $('#f-ddec').value = b.date_decision; $('#f-phone').value = b.phone || '';
    $('#f-building').value = b.building_type; $('#f-permis').value = b.permis_no || ''; $('#f-permisd').value = b.permis_date || '';
    if (b.commune_id) setCommune(b.commune_id); refreshPreview();
  };

  // --- بحث المستفيد بالرمز أو بآخر 5 أرقام ---
  const find = guard(async () => {
    const code = $('#f-code').value.trim(); $('#matches').innerHTML = '';
    if (code.length < 5) return;
    const { matches } = await api('GET', '/beneficiaries/lookup?code=' + encodeURIComponent(code));
    if (!matches.length) { $('#codehint').textContent = 'مستفيد جديد — أكمل البيانات'; return; }
    if (matches.length === 1) { fill(matches[0]); $('#codehint').textContent = '✔ تم العثور على المستفيد وتعبئة بياناته'; return; }
    $('#codehint').textContent = `يوجد ${matches.length} مستفيدين بهذه الأرقام، اختر:`;
    $('#matches').innerHTML = matches.map((m, i) => `<button class="chip" data-i="${i}">${esc(m.nom_prenom)} — ${esc(m.code)}</button>`).join('');
    $$('#matches .chip').forEach(c => c.onclick = () => { fill(matches[c.dataset.i]); $('#matches').innerHTML = ''; });
  });
  $('#f-code').oninput = debounce(find); $('#b-find').onclick = find;

  // --- المحرر المرئي ---
  let lastLogic = null, editor = null, edAnnexe = null;
  const selText = id => $(id).selectedOptions[0]?.textContent || '';
  const BOUND = {
    code_beneficiare: { el: '#f-code' }, nom_prenom_prenom_pere_benificiare: { el: '#f-nom' }, adresse_beneficiare: { el: '#f-adresse' },
    date_decision: { el: '#f-ddec', date: true }, date_demande: { el: '#f-ddem', date: true }, numero_ccp: { el: '#f-account' },
    numero_permis_de_construire: { el: '#f-permis' }, date_permis_de_construire: { el: '#f-permisd', date: true },
    date_visite: { el: '#f-dvis', date: true }, date_elaboration_de_pv: { el: '#f-dpv', date: true },
    observation_1_tranche: { el: '#f-o1' }, observation_2_tranche: { el: '#f-o2' }, observation_complimentaire: { el: '#f-oc' } };
  const computed = k => {
    const l = lastLogic || {};
    switch (k) {
      case 'dernier_cinq_chiffre_code_beneficiare': return $('#f-code').value.trim().slice(-5);
      case 'wilaya': return selText('#f-wilaya').toUpperCase();
      case 'daira': return selText('#f-daira').toUpperCase();
      case 'commune': return selText('#f-commune').toUpperCase();
      case 'nom_subdivisionnaire': return selText('#f-sub');
      case 'montant_en_chiffre': return l.amount_num; case 'montant_en_lettre': return l.amount_txt;
      case 'type_de_travaux_1_tranche': return l.rubrique1; case 'type_de_travaux_2_tranche': return l.rubrique2;
      case 'pourcentage_de_travaux_1_tranche_en_chiffre': return l.pct1_num; case 'pourcentage_de_travaux_2_tranche_en_chiffre': return l.pct2_num;
      case 'pourcentage_de_travaux_1_tranche_en_lettre': return l.pct1_txt; case 'pourcentage_de_travaux_2_tranche_en_lettre': return l.pct2_txt;
      case 'premiere_tranche': return l.is_t1; case 'deuxième_tranche': return l.is_t2;
    }
  };
  const openEditor = guard(async a => {
    edAnnexe = a; $('#e-host').classList.remove('hidden');
    $('#e-05').classList.toggle('primary', a === '05'); $('#e-06').classList.toggle('primary', a === '06');
    editor = await DocEditor.mount($('#e-host'), a, { bound: BOUND, computed });
  });
  $('#e-05').onclick = () => openEditor('05'); $('#e-06').onclick = () => openEditor('06');
  $('#e-style').onclick = () => { const d = $('#e-host .doc'); if (d) { d.classList.toggle('bluebg'); $('#e-style').textContent = d.classList.contains('bluebg') ? '🎨 تظليل أصفر' : '🎨 خلفية زرقاء'; } };
  const ds = debounce(() => editor && editor.sync(), 40);
  $('#view').oninput = e => { e.target.classList && e.target.classList.remove('invalid'); ds(); };   // خاصية (لا addEventListener) كي لا تتراكم المستمعات
  $('#view').onchange = () => editor && editor.sync();

  // --- المعاينة الحية للمنطق ---
  const refreshPreview = guard(async () => {
    const p = await api('POST', '/logic/preview', { building_type: $('#f-building').value, tranche: $('#f-tranche').value });
    const l = p.logic; lastLogic = l; if (editor) editor.sync();
    $('#preview').innerHTML = `<b>معاينة تلقائية</b><br>
      المبلغ: <b class="amount ltr">${esc(l.amount_num)} DA</b> — <span class="ltr">${esc(l.amount_txt)}</span>
      <div class="xmarks" style="margin:6px 0"><span><i>${l.is_t1 ? '✕' : ''}</i> الشطر الأول</span><span><i>${l.is_t2 ? '✕' : ''}</i> الشطر الثاني</span></div>
      الشطر الأول: <span class="ltr">${esc(l.rubrique1)} — ${esc(l.pct1_num)}</span><br>الشطر الثاني: <span class="ltr">${esc(l.rubrique2)} — ${esc(l.pct2_num)}</span>
      <br>الوثائق المرفقة المطلوبة:<ul>${p.pieces.map(x => `<li class="ltr">${esc(x)}</li>`).join('')}</ul>`;
  });
  const toggle = () => { $('#c06').classList.toggle('hidden', !$('#a06').checked); $('#w-dem').classList.toggle('hidden', !$('#a05').checked); };
  $('#f-building').onchange = $('#f-tranche').onchange = refreshPreview; $('#a05').onchange = $('#a06').onchange = toggle;
  toggle(); refreshPreview();
  if (pre) fill(pre);

  // --- التوليد ---
  $('#b-gen').onclick = guard(async () => {
    const btn = $('#b-gen'); btn.disabled = true; btn.textContent = 'جاري التوليد...';
    try {
      const need = [['#f-commune', 'البلدية'], ['#f-code', 'رمز المستفيد'], ['#f-nom', 'الاسم واللقب'], ['#f-ddec', 'تاريخ القرار']];
      if ($('#a05').checked) need.push(['#f-account', 'رقم الحساب']);
      if ($('#a06').checked) need.push(['#f-permis', 'رقم رخصة البناء']);
      const miss = need.filter(([id]) => !$(id).value.trim());
      $$('.invalid').forEach(x => x.classList.remove('invalid'));
      if (miss.length) { miss.forEach(([id]) => $(id).classList.add('invalid')); $(miss[0][0]).scrollIntoView({ behavior: 'smooth', block: 'center' }); throw new Error('أكمل الحقول الإجبارية: ' + miss.map(m => m[1]).join('، ')); }
      const v = id => $(id).value.trim();
      const body = {
        beneficiary: { code: v('#f-code'), nom_prenom: v('#f-nom'), adresse: v('#f-adresse'), account_no: v('#f-account'), bank: v('#f-bank'),
          date_decision: v('#f-ddec'), phone: v('#f-phone'), building_type: v('#f-building'), permis_no: v('#f-permis'), permis_date: v('#f-permisd') || null, commune_id: +cSel.value || null },
        options: { tranche: v('#f-tranche'), date_demande: v('#f-ddem') || null, subdivisionnaire: $('#f-sub').selectedOptions[0]?.textContent || '',
          date_visite: v('#f-dvis') || null, date_pv: v('#f-dpv') || null, observation1: v('#f-o1'), observation2: v('#f-o2'), observation_comp: v('#f-oc') },
        annexes: ['05', '06'].filter(a => $('#a' + a).checked)
      };
      const { documents } = await api('POST', '/documents/generate', body);
      documents.forEach(d => d.warnings.forEach(w => toast('⚠ ' + w, 'err')));
      const items = documents.map(docItem);
      if (documents.length > 1) items.push({ label: 'الملحقان معاً', src: `/api/documents/merged?ids=${documents.map(d => d.id).join(',')}`, download: `/api/documents/merged?ids=${documents.map(d => d.id).join(',')}` });
      openViewer(items); toast('تم التوليد وحفظ الملف في قاعدة البيانات', 'ok');
    } finally { btn.disabled = false; btn.textContent = '🖨️ توليد ومعاينة PDF'; }
  });
}

/* ---------- المستفيدون ---------- */
async function beneficiaries() {
  $('#view').innerHTML = `<h1>المستفيدون</h1><p class="sub">بحث بالاسم أو الرمز أو رقم الحساب أو العنوان</p>
    <div class="card"><div class="grid g4">
      <div><label>بحث</label><input id="s-q" placeholder="اكتب للبحث..."></div>
      <div><label>نوع البناء</label><select id="s-b"><option value="">الكل</option>${opt(Object.entries(BT()), '')}</select></div>
      <div><label>البنك</label><select id="s-bank"><option value="">الكل</option>${META.banks.map(b => `<option>${b}</option>`).join('')}</select></div>
      <div><label>حالة الشطر</label><select id="s-p"><option value="">الكل</option><option value="t1">لم يُطلب الشطر الأول</option><option value="t2">لم يُطلب الشطر الثاني</option></select></div></div></div>
    <div class="card"><div class="tbl" id="list"></div><div class="pager" id="pager"></div></div>`;
  let page = 0; const L = 25;
  const load = guard(async () => {
    const qs = new URLSearchParams({ q: $('#s-q').value, building: $('#s-b').value, bank: $('#s-bank').value, pending: $('#s-p').value, limit: L, offset: page * L });
    const { total, items } = await api('GET', '/beneficiaries?' + qs);
    $('#list').innerHTML = `<table><tr><th>الرمز</th><th>الاسم</th><th>البلدية</th><th>البناء</th><th>البنك</th><th>الشطر 1</th><th>الشطر 2</th><th></th></tr>${items.map(b => `
      <tr><td class="ltr">${esc(b.code)}</td><td class="ltr">${esc(b.nom_prenom)}</td><td>${esc(b.commune || '—')}</td><td>${esc(BT()[b.building_type])}</td><td>${esc(b.bank)}</td>
      <td><span class="badge ${b.t1_done ? 'ok' : 'no'}">${b.t1_done ? 'طُلب' : 'لا'}</span></td><td><span class="badge ${b.t2_done ? 'ok' : 'no'}">${b.t2_done ? 'طُلب' : 'لا'}</span></td>
      <td style="white-space:nowrap"><button class="btn sm primary" data-open="${b.id}">طباعة</button> <button class="btn sm" data-docs="${b.id}">الوثائق (${b.docs_count})</button> <button class="btn sm danger" data-del="${b.id}">حذف</button></td></tr>`).join('') || '<tr><td colspan="8" class="hint">لا نتائج</td></tr>'}</table>`;
    $('#pager').innerHTML = `<span>${total} مستفيد</span><span><button class="btn sm" id="pp" ${page ? '' : 'disabled'}>السابق</button> <button class="btn sm" id="pn" ${(page + 1) * L < total ? '' : 'disabled'}>التالي</button></span>`;
    $('#pp').onclick = () => { page--; load(); }; $('#pn').onclick = () => { page++; load(); };
    $$('[data-open]').forEach(b => b.onclick = () => { openBen = items.find(i => i.id == b.dataset.open); location.hash = '#/new'; });
    $$('[data-docs]').forEach(b => b.onclick = guard(async () => { const d = await api('GET', '/beneficiaries/' + b.dataset.docs); if (!d.documents.length) return toast('لا توجد وثائق لهذا المستفيد'); openViewer(d.documents.map(x => ({ ...docItem(x), label: `الملحق ${x.annexe} · ${fdate(x.created_at)}` }))); }));
    $$('[data-del]').forEach(b => b.onclick = guard(async () => { if (!confirm('حذف المستفيد وكل وثائقه؟')) return; await api('DELETE', '/beneficiaries/' + b.dataset.del); toast('تم الحذف', 'ok'); load(); }));
  });
  ['#s-q'].forEach(s => $(s).oninput = debounce(() => { page = 0; load(); }));
  ['#s-b', '#s-bank', '#s-p'].forEach(s => $(s).onchange = () => { page = 0; load(); });
  load();
}

/* ---------- الوثائق ---------- */
async function documents() {
  $('#view').innerHTML = `<h1>الوثائق المولَّدة</h1><p class="sub">أرشيف كل الملاحق — إعادة طباعة أو تحميل بلا إعادة إدخال</p>
    <div class="card"><div class="grid g5">
      <div><label>بحث</label><input id="d-q"></div>
      <div><label>الملحق</label><select id="d-a"><option value="">الكل</option><option>05</option><option>06</option></select></div>
      <div><label>الشطر</label><select id="d-t"><option value="">الكل</option>${opt(Object.entries(TR()), '')}</select></div>
      <div><label>من</label><input type="date" id="d-from"></div><div><label>إلى</label><input type="date" id="d-to"></div></div></div>
    <div class="card"><div style="margin-bottom:10px"><button class="btn primary sm" id="d-merge">🖨️ طباعة المحدد معاً</button></div><div class="tbl" id="dl"></div><div class="pager" id="dp"></div></div>`;
  let page = 0; const L = 30;
  const load = guard(async () => {
    const qs = new URLSearchParams({ q: $('#d-q').value, annexe: $('#d-a').value, tranche: $('#d-t').value, from: $('#d-from').value, to: $('#d-to').value, limit: L, offset: page * L });
    const { total, items } = await api('GET', '/documents?' + qs);
    $('#dl').innerHTML = `<table><tr><th></th><th>#</th><th>التاريخ</th><th>الملحق</th><th>الاسم</th><th>الشطر</th><th>المبلغ</th><th>البلدية</th><th></th></tr>${items.map(d => `
      <tr><td><input type="checkbox" class="sel" value="${d.id}" style="width:auto"></td><td>${d.id}</td><td>${fdate(d.created_at)}</td><td><span class="badge blue">${d.annexe}</span></td><td class="ltr">${esc(d.nom_prenom)}</td><td>${esc(TR()[d.tranche])}</td><td>${d.annexe === '05' ? money(d.amount) : '—'}</td><td>${esc(d.commune)}</td>
      <td style="white-space:nowrap"><button class="btn sm primary" data-v="${d.id}" data-a="${d.annexe}">عرض / طباعة</button> <button class="btn sm danger" data-x="${d.id}">حذف</button></td></tr>`).join('') || '<tr><td colspan="9" class="hint">لا نتائج</td></tr>'}</table>`;
    $('#dp').innerHTML = `<span>${total} وثيقة</span><span><button class="btn sm" id="dpp" ${page ? '' : 'disabled'}>السابق</button> <button class="btn sm" id="dpn" ${(page + 1) * L < total ? '' : 'disabled'}>التالي</button></span>`;
    $('#dpp').onclick = () => { page--; load(); }; $('#dpn').onclick = () => { page++; load(); };
    $$('[data-v]').forEach(b => b.onclick = () => openViewer([docItem({ id: b.dataset.v, annexe: b.dataset.a })]));
    $$('[data-x]').forEach(b => b.onclick = guard(async () => { if (!confirm('حذف هذه الوثيقة؟')) return; await api('DELETE', '/documents/' + b.dataset.x); load(); }));
  });
  $('#d-merge').onclick = () => { const ids = $$('.sel:checked').map(c => c.value); if (!ids.length) return toast('حدد وثيقة واحدة على الأقل'); const u = '/api/documents/merged?ids=' + ids.join(','); openViewer([{ label: 'الوثائق المحددة', src: u, download: u }]); };
  $('#d-q').oninput = debounce(() => { page = 0; load(); }); ['#d-a', '#d-t', '#d-from', '#d-to'].forEach(s => $(s).onchange = () => { page = 0; load(); });
  load();
}

/* ---------- الإعدادات ---------- */
async function settings() {
  LK = await api('GET', '/lookups');
  const h = await api('GET', '/health'), s = LK.settings;
  const tree = `<ul>${LK.wilayas.map(w => `<li><b>${esc(w.name)}</b> <button class="x" data-del="wilaya/${w.id}">✕</button>
    <span class="inline-add"><input placeholder="دائرة جديدة" data-add="daira" data-p="${w.id}"><button class="btn sm" data-go>＋</button></span>
    <ul>${w.dairas.map(d => `<li>${esc(d.name)} <button class="x" data-del="daira/${d.id}">✕</button>
      <span class="inline-add"><input placeholder="بلدية جديدة" data-add="commune" data-p="${d.id}"><button class="btn sm" data-go>＋</button></span>
      <ul>${d.communes.map(c => `<li>${esc(c.name)} <button class="x" data-del="commune/${c.id}">✕</button></li>`).join('')}</ul></li>`).join('')}</ul></li>`).join('')}</ul>`;
  $('#view').innerHTML = `<h1>الإعدادات</h1><p class="sub">قيم الإعانة والنسب وقوائم الولايات والدوائر والبلديات</p>
    <div class="card"><h2>قوالب PDF الرسمية</h2>${Object.entries(h).map(([a, i]) => `<p>${i.exists ? '<span class="ok-t">✔</span>' : '<span class="bad-t">✘</span>'} الملحق ${a}: <span class="ltr">${esc(i.path)}</span> ${i.exists ? `(${i.fields} حقلاً)` : '— ضع الملف هنا ثم أعد تحميل الصفحة'}</p>`).join('')}</div>
    <div class="card"><h2>قيم الإعانة والنسب والخط</h2><div class="grid g5">
      <div><label>إعانة البناء الأرضي (DA)</label><input id="st-ardhi" value="${esc(s.aid_total_ardhi)}" class="ltr"></div>
      <div><label>إعانة التعلية (DA)</label><input id="st-talia" value="${esc(s.aid_total_talia)}" class="ltr"></div>
      <div><label>نسبة الشطر الأول %</label><input id="st-p1" value="${esc(s.pct_t1)}" class="ltr"></div>
      <div><label>نسبة الشطر الثاني %</label><input id="st-p2" value="${esc(s.pct_t2)}" class="ltr"></div>
      <div><label>خط القيم المطبوعة</label><select id="st-bold"><option value="1" ${s.value_bold === '1' ? 'selected' : ''}>غامق (Gras)</option><option value="0" ${s.value_bold === '0' ? 'selected' : ''}>عادي</option></select></div></div>
      <p class="hint">⚠ نص «D'UN 700.000.00 DA … NOUVELLE HABITATION» مطبوع ثابتاً في الملحق 05 الأصلي ولا يتغير بتغيير هذه القيم.</p>
      <button class="btn primary" id="st-save">حفظ</button></div>
    <div class="card tree"><h2>الولايات والدوائر والبلديات</h2>${tree}
      <p><span class="inline-add" style="margin:0"><input placeholder="ولاية جديدة" data-add="wilaya"><button class="btn sm" data-go>＋</button></span></p></div>
    <div class="card"><h2>المعاينون (Subdivisionnaires)</h2>
      <div class="chips">${LK.subdivisionnaires.map(x => `<span class="chip">${esc(x.name)} <button class="x" style="color:#b91c1c;border:0;background:none;cursor:pointer" data-del="subdivisionnaire/${x.id}">✕</button></span>`).join('')}</div>
      <p><span class="inline-add" style="margin:0"><input placeholder="اسم جديد" data-add="subdivisionnaire"><button class="btn sm" data-go>＋</button></span></p></div>`;
  $('#st-save').onclick = guard(async () => { await api('PUT', '/settings', { aid_total_ardhi: $('#st-ardhi').value.trim(), aid_total_talia: $('#st-talia').value.trim(), pct_t1: $('#st-p1').value.trim(), pct_t2: $('#st-p2').value.trim(), value_bold: $('#st-bold').value }); toast('تم الحفظ', 'ok'); });
  $$('[data-go]').forEach(b => b.onclick = guard(async () => { const i = b.previousElementSibling; await api('POST', '/lookups/' + i.dataset.add, { name: i.value, parent_id: i.dataset.p ? +i.dataset.p : null }); settings(); }));
  $$('[data-add]').forEach(i => i.onkeydown = e => { if (e.key === 'Enter') i.nextElementSibling.click(); });
  $$('[data-del]').forEach(b => b.onclick = guard(async () => { if (!confirm('حذف العنصر (وما تحته)؟')) return; await api('DELETE', '/lookups/' + b.dataset.del); LK = await api('GET', '/lookups'); settings(); }));
}

(async () => { META = await api('GET', '/meta'); route(); })();
