/* ============================================================
   SPACETIME · 全球航天员在轨时长看板
   口径：累计生涯时长 / 仅人类 / 主国籍优先 / 在轨中实时累加
   筛选：组内 OR，组间 AND
   ============================================================ */
(function () {
  'use strict';
  const ADB = window.ADB;
  if (!ADB) { document.body.innerHTML = '<p style="color:#fff;padding:40px">data.js 未加载，请先运行 tools/update_data.py</p>'; return; }

  /* ---------------- 常量 ---------------- */
  const CYAN = '#3ddbf0', ORANGE = '#ff9d4d', BLUE = '#4d8dff', VIOLET = '#a98bff',
        GREEN = '#4ade9a', TXT = '#e8f1ff', TXT2 = '#9fb3d1', TXT3 = '#6c82a3',
        GRID = 'rgba(96,165,222,.10)', AXIS = 'rgba(96,165,222,.22)';
  const HUMANS = ADB.astronauts.filter(a => a.human);
  const NOW = Date.now();

  // 实时在轨分钟数：base(已完成任务) + (now − 本次发射)
  function liveMinutes(a) {
    let m = a.minutes || 0;
    if (a.inSpace && a.activeSince) {
      const t = Date.parse(a.activeSince);
      if (!isNaN(t)) m += Math.max(0, (NOW - t) / 60000);
    }
    return m;
  }
  const liveDays = a => liveMinutes(a) / 1440;

  // 国旗：用本地 SVG（Windows 不带 emoji 旗字体，🇺🇸 会退化成 "US" 两个字母）
  const ISO = {
    'Afghanistan':'AF','Antigua and Barbuda':'AG','Australia':'AU','Austria':'AT','Belarus':'BY',
    'Belgium':'BE','Brazil':'BR','Bulgaria':'BG','Canada':'CA','China':'CN','Cuba':'CU',
    'Denmark':'DK','EU':'EU','Egypt':'EG','France':'FR','Germany':'DE','Hungary':'HU',
    'India':'IN','Iran':'IR','Israel':'IL','Italy':'IT','Japan':'JP','Kazakhstan':'KZ',
    'Malaysia':'MY','Malta':'MT','Mexico':'MX','Mongolia':'MN','Netherlands':'NL',
    'New Zealand':'NZ','Norway':'NO','PR':'PR','Pakistan':'PK','Panama':'PA','Poland':'PL',
    'Portugal':'PT','Romania':'RO','Russia':'RU','Saint Kitts and Nevis':'KN',
    'Saudi Arabia':'SA','Singapore':'SG','Slovakia':'SK','South Africa':'ZA','South Korea':'KR',
    'Spain':'ES','Sweden':'SE','Switzerland':'CH','Syria':'SY','Turkey':'TR','UAE':'AE',
    'UK':'GB','USA':'US','Ukraine':'UA','Vietnam':'VN','Czechoslovakia':'CS','USSR':'SU'
  };
  const FALLBACK_FLAG = { 'USSR':'☭', 'Czechoslovakia':'✦' };
  function flagOf(n) {
    const c = (ISO[n] || '').toLowerCase();
    if (!c || c === 'su' || c === 'cs')
      return `<span class="flagemoji">${FALLBACK_FLAG[n] || '◈'}</span>`;
    return `<img class="flagimg" src="flags/${c}.svg" alt="" loading="lazy">`;
  }
  const fmt = n => Math.round(n).toLocaleString('en-US');
  const fmt1 = n => n.toLocaleString('en-US', { maximumFractionDigits: 1 });
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  /* ---------------- 姓名 / 头像 / 航班标签 ---------------- */
  // 头像三级回退：本地缓存 → 远程 CDN（Sanity 缩略图）→ 姓名首字 + 国籍色
  // 远程是否可用要先探测一次：本机没挂代理时 CDN 全被重置，逐张去试会刷满控制台
  let remoteAvOk = false;
  const hueOf = s => { let h = 0; for (let i = 0; i < String(s).length; i++) h = (h * 31 + String(s).charCodeAt(i)) % 360; return h; };
  function avatarOf(a, cls) {
    const base = `av ${cls || 'av-34'}`, h = hueOf(a.nation || '');
    const mono = `<b>${esc(String(a.nameZh || a.name || '?').trim().slice(0, 1))}</b>`;
    if (a.avatar) return `<span class="${base}"><img src="${esc(a.avatar)}" alt="" loading="lazy"></span>`;
    if (a.avatarUrl && remoteAvOk) return `<span class="${base} av-mono" style="--h:${h}">${mono}` +
      `<img src="${esc(a.avatarUrl)}" alt="" loading="lazy" onerror="this.remove()"></span>`;
    return `<span class="${base} av-mono" style="--h:${h}">${mono}</span>`;
  }
  // 用一张样图探路：通就放开远程头像，不通就保持合成头像
  function probeRemoteAvatars() {
    const sample = ADB.astronauts.find(a => a.human && a.avatarUrl && !a.avatar);
    if (!sample) return Promise.resolve(false);
    return new Promise(res => {
      const img = new Image(); let done = false;
      const fin = v => { if (!done) { done = true; remoteAvOk = v; res(v); } };
      img.onload = () => fin(true);
      img.onerror = () => fin(false);
      setTimeout(() => fin(false), 2500);
      img.src = sample.avatarUrl;
    });
  }
  // 榜单里显示哪次航班：在轨者显示当前航班，其余显示最近一次
  function rankFlight(a) {
    if (a.inSpace && a.currentFlight) return a.currentFlight;
    const fl = a.flights || [];
    return fl.length ? fl[fl.length - 1] : null;
  }
  const pendMark = a => a.namePending
    ? ' <span class="rk-pend" title="中文名待核实，暂显示拼音">?</span>' : '';

  /* ---------------- 筛选维度 ---------------- */
  const DIMS = [
    { key:'nation',  name:'国籍',     vals: ADB.dimensions.nations,   badge:'N', get:a=>a.nations,  flag:true },
    { key:'mission',name:'任务系列', vals: ADB.dimensions.missions,  badge:'M', get:a=>a.missions },
    { key:'craft',  name:'飞船',     vals: ADB.dimensions.crafts,    badge:'C', get:a=>a.crafts },
    { key:'agency', name:'机构',     vals: ADB.dimensions.agencies,  badge:'A', get:a=>a.agencies },
    { key:'status', name:'在轨状态', vals: ['在轨中','不在轨'],        badge:'S', get:a=>[a.inSpace?'在轨中':'不在轨'] },
    { key:'gender', name:'性别',     vals: ['male','female','none','unknown'], badge:'G',
      get:a=>[a.gender], label:v=>({male:'男',female:'女',none:'无',unknown:'未知'}[v]||v) },
    { key:'decade', name:'首飞年代', vals: ADB.dimensions.decades.map(String), badge:'D',
      get:a=>a.firstYear?[String(Math.floor(a.firstYear/10)*10)]:[], label:v=>v+'s' }
  ];
  const DIM_BY_KEY = Object.fromEntries(DIMS.map(d => [d.key, d]));
  const state = {
    sel: Object.fromEntries(DIMS.map(d => [d.key, new Set()])),
    keyword: '', sort: 'days', rankMetric: 'days', nationMetric: 'count',
    tableLimit: 30, tableSort: 'days', tableDir: -1
  };

  function dimHit(a, key, v) { return DIM_BY_KEY[key].get(a).includes(v); }
  function matches(a, skipKey) {
    for (const d of DIMS) {
      if (d.key === skipKey) continue;
      const s = state.sel[d.key];
      if (s.size && ![...s].some(v => dimHit(a, d.key, v))) return false;
    }
    if (state.keyword) {
      const k = state.keyword.toLowerCase();
      if (!(a.name.toLowerCase().includes(k) || (a.last||'').toLowerCase().includes(k) ||
            (a.first||'').toLowerCase().includes(k))) return false;
    }
    return true;
  }
  function filtered() { return HUMANS.filter(a => matches(a)); }

  /* ---------------- 星空 ---------------- */
  (function starfield() {
    const cv = document.getElementById('starfield'), ctx = cv.getContext('2d');
    let stars = [], W, H, raf;
    function resize() {
      const dpr = Math.min(devicePixelRatio || 1, 2);
      W = cv.width = innerWidth * dpr; H = cv.height = innerHeight * dpr;
      cv.style.width = innerWidth + 'px'; cv.style.height = innerHeight + 'px';
      ctx.setTransform(dpr,0,0,dpr,0,0);
      const n = Math.min(190, Math.round(innerWidth * innerHeight / 9000));
      stars = Array.from({length:n}, () => ({
        x: Math.random()*innerWidth, y: Math.random()*innerHeight,
        r: Math.random()*1.25 + .25, a: Math.random()*.55 + .12,
        s: Math.random()*.012 + .003, p: Math.random()*6.28
      }));
    }
    function draw(t) {
      ctx.clearRect(0,0,innerWidth,innerHeight);
      for (const st of stars) {
        const al = st.a * (.62 + .38*Math.sin(t*st.s + st.p));
        ctx.beginPath(); ctx.arc(st.x, st.y, st.r, 0, 6.283);
        ctx.fillStyle = `rgba(150,205,255,${al})`; ctx.fill();
      }
      raf = requestAnimationFrame(draw);
    }
    resize(); addEventListener('resize', resize); raf = requestAnimationFrame(draw);
  })();

  /* ---------------- 筛选面板 ---------------- */
  const groupsEl = document.getElementById('filter-groups');
  function buildFilterUI() {
    groupsEl.innerHTML = DIMS.map((d, i) => {
      const opts = d.vals.map(v => `<span class="chip" data-dim="${d.key}" data-val="${esc(v)}">${d.flag?`<span class="flagemoji">${flagOf(v)}</span>`:''}${esc(d.label?d.label(v):v)}<span class="cnt"></span></span>`).join('');
      return `<div class="fgroup ${i<2?'open':''}" data-fg="${d.key}">
        <div class="fg-head"><div class="fg-name">${d.name}<span class="fg-badge" id="badge-${d.key}">0</span></div><span class="fg-arrow">▶</span></div>
        <div class="fg-body">
          ${d.vals.length>12?`<input class="fg-search" placeholder="筛选 ${d.name}…" data-fs="${d.key}">`:''}
          <div class="chips">${opts}</div>
        </div></div>`;
    }).join('');
    groupsEl.querySelectorAll('.fg-head').forEach(h =>
      h.addEventListener('click', () => h.parentElement.classList.toggle('open')));
    groupsEl.querySelectorAll('.chip').forEach(c =>
      c.addEventListener('click', () => {
        if (c.classList.contains('disabled')) return;
        toggleSel(c.dataset.dim, c.dataset.val);
      }));
    groupsEl.querySelectorAll('.fg-search').forEach(inp =>
      inp.addEventListener('input', () => {
        const box = inp.closest('.fg-body'), q = inp.value.trim().toLowerCase();
        box.querySelectorAll('.chip').forEach(c => {
          c.style.display = (!q || c.textContent.toLowerCase().includes(q)) ? '' : 'none';
        });
      }));
  }
  function toggleSel(k, v) {
    const s = state.sel[k];
    s.has(v) ? s.delete(v) : s.add(v);
    refresh();
  }
  function updateFilterUI(rows) {
    // 每个选项的「剩余可选数」= 应用其它维度 + 该选项后命中人数
    DIMS.forEach(d => {
      const saved = state.sel[d.key];
      const others = HUMANS.filter(a => matches(a, d.key));
      d.vals.forEach(v => {
        const el = groupsEl.querySelector(`.chip[data-dim="${d.key}"][data-val="${CSS.escape(String(v))}"]`);
        if (!el) return;
        const n = others.reduce((acc,a) => acc + (dimHit(a,d.key,v)?1:0), 0);
        el.querySelector('.cnt').textContent = n ? n : '';
        const on = saved.has(String(v));
        el.classList.toggle('on', on);
        el.classList.toggle('disabled', n === 0 && !on);
      });
      const badge = document.getElementById('badge-'+d.key);
      if (badge) { badge.textContent = saved.size || ''; badge.style.display = saved.size ? '' : 'none'; }
      void rows;
    });
    // 已选 chips
    const chips = [];
    DIMS.forEach(d => [...state.sel[d.key]].forEach(v =>
      chips.push(`<span class="achip" data-dim="${d.key}" data-val="${esc(v)}"><b>${d.name}</b>${esc(d.label?d.label(v):v)} ✕</span>`)));
    const box = document.getElementById('active-chips');
    box.innerHTML = chips.join('');
    box.querySelectorAll('.achip').forEach(c => c.addEventListener('click', () => toggleSel(c.dataset.dim, c.dataset.val)));
  }

  /* ---------------- KPI 数字滚动 ---------------- */
  const numState = {};
  function animNum(id, target, formatter) {
    const el = document.getElementById(id);
    const from = numState[id] || 0;
    if (from === target) { el.textContent = formatter(target); return; }
    numState[id] = target;
    const t0 = performance.now(), dur = 620;
    let done = false;
    function step(t) {
      // p 必须夹在 [0,1]：首帧时间戳可能早于 t0（后台标签页 rAF 被节流时尤其明显），
      // 不夹会让进度变负、把数字渲染成 -312 这种值
      const p = Math.max(0, Math.min(1, (t - t0) / dur)), e = 1 - Math.pow(1 - p, 3);
      el.textContent = formatter(from + (target - from) * e);
      if (p < 1) requestAnimationFrame(step); else done = true;
    }
    requestAnimationFrame(step);
    // 兜底：rAF 被节流到不再触发时，直接落终值
    setTimeout(() => { if (!done) { done = true; el.textContent = formatter(target); } }, dur + 220);
  }
  function renderKPI(rows) {
    const days = rows.reduce((s,a) => s + liveDays(a), 0);
    const top = rows.reduce((b,a) => !b || liveDays(a) > liveDays(b) ? a : b, null);
    const fem = rows.filter(a => a.gender === 'female').length;
    const insp = rows.filter(a => a.inSpace).length;
    animNum('kpi-count', rows.length, fmt);
    animNum('kpi-days', days, fmt);
    animNum('kpi-inspace', insp, fmt);
    animNum('kpi-female', fem, fmt);
    animNum('kpi-avg', rows.length ? days / rows.length : 0, fmt1);
    document.getElementById('kpi-count-sub').textContent = `占全部人类 ${(rows.length/HUMANS.length*100).toFixed(1)}%`;
    document.getElementById('kpi-days-sub').textContent = `≈ ${fmt1(days/365)} 人年`;
    document.getElementById('kpi-female-sub').textContent = `占比 ${rows.length?(fem/rows.length*100).toFixed(1):0}%`;
    document.getElementById('kpi-record').textContent = top ? top.name : '—';
    document.getElementById('kpi-record-sub').textContent = top ? fmt1(liveDays(top)) + ' 天' : '—';
    document.getElementById('result-txt').innerHTML =
      `命中 <b>${fmt(rows.length)}</b> 位航天员 · 累计 <b>${fmt(days)}</b> 人天 · ` +
      (activeFilterCount() ? `<b>${activeFilterCount()}</b> 个筛选条件生效` : '未设置筛选（全量）');
  }
  function activeFilterCount() {
    return DIMS.reduce((s,d) => s + state.sel[d.key].size, 0) + (state.keyword ? 1 : 0);
  }

  /* ---------------- ECharts 通用 ---------------- */
  const charts = {};
  function chart(id) {
    if (!charts[id]) { charts[id] = echarts.init(document.getElementById(id), null, {renderer:'canvas'}); }
    return charts[id];
  }
  const TOOLTIP = {
    backgroundColor:'rgba(9,15,30,.94)', borderColor:'rgba(96,190,240,.35)', borderWidth:1,
    textStyle:{color:TXT,fontSize:11.5}, extraCssText:'border-radius:8px;box-shadow:0 8px 28px rgba(0,0,0,.5);',
    confine:true
  };
  const axisX = extra => Object.assign({
    type:'value', axisLine:{lineStyle:{color:AXIS}}, axisTick:{show:false},
    axisLabel:{color:TXT3,fontSize:10}, splitLine:{lineStyle:{color:GRID,type:'dashed'}}
  }, extra||{});
  const axisCat = (data, extra) => Object.assign({
    type:'category', data, axisLine:{lineStyle:{color:AXIS}}, axisTick:{show:false},
    axisLabel:{color:TXT2,fontSize:10,interval:0}
  }, extra||{});
  const grad = (c1,c2,horiz) => new echarts.graphic.LinearGradient(horiz===false?0:0, horiz===false?1:0, horiz===false?0:1, horiz===false?0:1, [
    {offset:0,color:c1},{offset:1,color:c2}
  ]);
  function emptyOpt(msg) {
    return { title:{ text: msg||'当前筛选下无数据', left:'center', top:'middle',
      textStyle:{color:TXT3,fontSize:12,fontWeight:400} } };
  }
  function setOpt(id, opt) { chart(id).setOption(opt, true); }

  /* ---------------- TOP20 卡片榜 ---------------- */
  function renderRank(rows) {
    const box = document.getElementById('rank-list');
    const metric = state.rankMetric;
    const unit = metric === 'days' ? '天' : metric === 'evaCount' ? '次 EVA' : '次飞行';
    const val = a => metric === 'days' ? liveDays(a) : (a[metric] || 0);
    document.getElementById('rank-unit').textContent =
      '单位：' + unit + (metric === 'days' ? ' · 行内为最近一次任务' : '');
    if (!rows.length) { box.innerHTML = '<div class="rank-empty">当前筛选下无数据</div>'; return; }
    const top = [...rows].sort((x, y) => val(y) - val(x)).slice(0, 20);
    const max = val(top[0]) || 1;
    box.innerHTML = top.map((a, i) => {
      const v = val(a), pct = Math.max(1.5, (v / max) * 100), f = rankFlight(a);
      const tag = f ? `<span class="ftag"><b>${esc(f.zh)}</b><i>${esc(f.en)}</i></span>` : '';
      return `<div class="rank-item${a.inSpace ? ' live' : ''}">
        <span class="rk-no">${i + 1}</span>
        ${avatarOf(a, 'av-36')}
        <div class="rk-body">
          <div class="rk-line">
            ${flagOf(a.nation)}
            ${a.nameZh
              ? `<span class="rk-zh">${esc(a.nameZh)}</span><span class="rk-en">${esc(a.name)}</span>${pendMark(a)}`
              : `<span class="rk-zh">${esc(a.name)}</span>`}
            <span class="rk-nat">${esc(a.nation)}</span>
          </div>
          <div class="rk-meta">${tag}${metric === 'missionCount' ? '' : `<span class="rk-sub">${a.missionCount} 次飞行</span>`}</div>
        </div>
        <div class="rk-val"><b>${fmt1(v)}</b><span>${unit}</span></div>
        <i class="rk-fill" style="width:${pct}%"></i>
      </div>`;
    }).join('');
  }

  /* ---------------- 在轨实时（按空间站） ---------------- */
  function renderStations() {
    const box = document.getElementById('station-grid');
    if (!box) return;
    const byId = {};
    ADB.astronauts.forEach(a => { byId[a.id] = a; });
    const now = Date.now();
    const cards = (ADB.stations || []).map(st => {
      const crew = (st.crew || []).map(id => byId[id]).filter(Boolean)
        .sort((x, y) => Date.parse(x.activeSince || 0) - Date.parse(y.activeSince || 0));
      const veh = (st.vehicles || []).map(v => {
        const holder = crew.find(c => c.currentFlight && c.currentFlight.en === v);
        const zh = holder && holder.currentFlight.zh ? holder.currentFlight.zh : v;
        return `<span class="veh"><b>${esc(zh)}</b><i>${esc(v)}</i></span>`;
      }).join('');
      const rows = crew.map(a => {
        const d = a.activeSince ? Math.max(0, (now - Date.parse(a.activeSince)) / 86400000) : 0;
        const craft = a.currentFlight ? a.currentFlight.zh : '—';
        return `<div class="crew-row">
          ${avatarOf(a, 'av-30')}
          <div class="crew-main">
            <div class="crew-name">${a.nameZh
              ? `<b>${esc(a.nameZh)}</b> ${esc(a.name)}${pendMark(a)}`
              : `<b>${esc(a.name)}</b>`}</div>
            <div class="crew-sub">${flagOf(a.nation)} ${esc(a.nation)} · ${esc(craft)}</div>
          </div>
          <div class="crew-days"><b>${Math.floor(d) + 1}</b><span>天</span></div>
        </div>`;
      }).join('');
      return `<div class="station-card glass">
        <div class="station-head">
          <div class="station-name">${esc(st.name)}<span class="station-infer">推定</span></div>
          <div class="station-count"><b>${crew.length}</b><span>人</span></div>
        </div>
        <div class="station-veh">${veh || '<span class="veh"><b>飞船未知</b></span>'}</div>
        <div class="crew-list">${rows}</div>
        <div class="station-note">站别依据飞船归属推定 · 快照 ${esc(ADB.meta.snapshotDate)}</div>
      </div>`;
    }).join('');
    box.innerHTML = cards || '<div class="rank-empty">当前没有在轨人员</div>';
    const t = new Date(), p = n => String(n).padStart(2, '0');
    const clock = document.getElementById('station-clock');
    if (clock) clock.textContent = `实时 ${p(t.getHours())}:${p(t.getMinutes())}`;
  }

  /* ---------------- 图表渲染 ---------------- */
  function renderCharts(rows) {
    const has = rows.length > 0;

    /* 01 TOP20 卡片榜（HTML 版，便于塞头像/国旗/任务标签） */
    renderRank(rows);

    /* 02 时长分布直方图 */
    {
      const id='c-hist';
      if (!has) setOpt(id,emptyOpt());
      else {
        const bins=[[0,10],[10,30],[30,100],[100,200],[200,365],[365,730],[730,Infinity]];
        const labs=['0–10','10–30','30–100','100–200','200–365','1–2年','2年+'];
        const cnt=bins.map(([lo,hi])=>rows.filter(a=>{const d=liveDays(a);return d>=lo&&d<hi;}).length);
        setOpt(id,{
          grid:{left:8,right:16,top:20,bottom:26,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',axisPointer:{type:'shadow'},
            formatter:p=>`在轨 ${labs[p[0].dataIndex]} 天<br/><b style="color:${CYAN}">${p[0].value}</b> 人`}),
          xAxis:axisCat(labs,{axisLabel:{color:TXT3,fontSize:9.5,interval:0}}),
          yAxis:axisX({name:'人数',nameTextStyle:{color:TXT3,fontSize:10}}),
          series:[{type:'bar',data:cnt,barMaxWidth:38,z:2,
            itemStyle:{color:grad('rgba(61,219,240,.95)','rgba(77,141,255,.35)',false),borderRadius:[4,4,0,0],
              shadowBlur:14,shadowColor:'rgba(61,219,240,.25)'},
            label:{show:true,position:'top',color:TXT2,fontSize:10,fontFamily:'monospace'}}]
        });
      }
    }

    /* 03 国籍 TOP15 */
    {
      const id='c-nation', byDays=state.nationMetric==='days';
      document.getElementById('nation-unit').textContent = (byDays?'按累计人天':'按人数') + ' · 主国籍优先';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();
        rows.forEach(a=>m.set(a.nation,(m.get(a.nation)||0)+(byDays?liveDays(a):1)));
        const top=[...m.entries()].sort((x,y)=>y[1]-x[1]).slice(0,15).reverse();
        setOpt(id,{
          grid:{left:8,right:56,top:8,bottom:22,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',axisPointer:{type:'shadow'},
            formatter:p=>`${flagOf(p[0].name)} <b>${esc(p[0].name)}</b><br/><span style="color:${CYAN}">${fmt1(p[0].value)}</span> ${byDays?'人天':'人'}`}),
          xAxis:axisX(),
          yAxis:axisCat(top.map(x=>x[0]),{axisLabel:{color:TXT2,fontSize:10,interval:0}}),
          series:[{type:'bar',data:top.map(x=>+x[1].toFixed(1)),barMaxWidth:16,
            itemStyle:{color:grad('#1f6fb8','#41e0f5'),borderRadius:[0,4,4,0],shadowBlur:10,shadowColor:'rgba(61,219,240,.25)'},
            label:{show:true,position:'right',color:TXT2,fontSize:10,fontFamily:'monospace',formatter:p=>fmt(p.value)}}]
        });
      }
    }

    /* 04 机构 treemap */
    {
      const id='c-treemap';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();
        rows.forEach(a=>(a.agencies||[]).forEach(g=>m.set(g,(m.get(g)||0)+liveDays(a))));
        // 深空色阶：值越大越亮（深蓝 → 青），显式给每个方块上色，避免 ECharts 默认高饱和调色板
        const PALETTE=['#123a63','#17538a','#1d6fa8','#2489bd','#2ba5cf','#37c1dd','#3ddbf0','#6ee7d8'];
        const sorted=[...m.entries()].filter(x=>x[1]>0).sort((x,y)=>y[1]-x[1]).slice(0,22);
        const maxV=Math.max(...sorted.map(x=>x[1]),1);
        const data=sorted.map(([name,value],i)=>({
          name, value:+value.toFixed(1),
          itemStyle:{ color:PALETTE[Math.min(PALETTE.length-1,Math.floor(i*PALETTE.length/sorted.length))],
                     borderColor:'#070c18', borderWidth:2 }
        }));
        setOpt(id,{
          tooltip:Object.assign({},TOOLTIP,{formatter:p=>`<b>${esc(p.name)}</b><br/>累计 <span style="color:${CYAN}">${fmt(p.value)}</span> 人天`}),
          series:[{type:'treemap',data,roam:false,nodeClick:false,breadcrumb:{show:false},
            left:2,right:2,top:4,bottom:2,
            itemStyle:{borderColor:'#070c18',borderWidth:2,gapWidth:2},
            label:{show:true,color:'#eaf6ff',fontSize:10.5,overflow:'truncate',formatter:p=>p.name},
            upperLabel:{show:false},
            levels:[{itemStyle:{borderColor:'#070c18',borderWidth:2,gapWidth:2}}]
          }]
        });
      }
    }

    /* 05 首飞年份 · 累计人天 */
    {
      const id='c-timeline';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();
        rows.forEach(a=>{if(a.firstYear)m.set(a.firstYear,(m.get(a.firstYear)||0)+liveDays(a));});
        const yrs=[...m.keys()].sort((a,b)=>a-b);
        const data=yrs.map(y=>+m.get(y).toFixed(0));
        setOpt(id,{
          grid:{left:8,right:16,top:20,bottom:26,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',
            formatter:p=>`<b>${p[0].axisValue}</b> 年首飞<br/>累计 <span style="color:${CYAN}">${fmt(p[0].value)}</span> 人天`}),
          xAxis:axisCat(yrs.map(String),{axisLabel:{color:TXT3,fontSize:9.5,interval:Math.ceil(yrs.length/12)}}),
          yAxis:axisX(),
          series:[{type:'line',data,smooth:.35,symbol:'none',lineStyle:{width:2,color:CYAN,shadowBlur:12,shadowColor:'rgba(61,219,240,.5)'},
            areaStyle:{color:grad('rgba(61,219,240,.45)','rgba(61,219,240,.02)',false)}}]
        });
      }
    }

    /* 06 逐年代人数 */
    {
      const id='c-decade';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();
        rows.forEach(a=>{if(a.firstYear){const d=Math.floor(a.firstYear/10)*10;m.set(d,(m.get(d)||0)+1);}});
        const ds=[...m.keys()].sort((a,b)=>a-b);
        setOpt(id,{
          grid:{left:8,right:16,top:20,bottom:26,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',axisPointer:{type:'shadow'},
            formatter:p=>`<b>${p[0].axisValue}s</b><br/><span style="color:${ORANGE}">${p[0].value}</span> 人首次上天`}),
          xAxis:axisCat(ds.map(d=>d+'s'),{axisLabel:{color:TXT2,fontSize:10,interval:0}}),
          yAxis:axisX(),
          series:[{type:'bar',data:ds.map(d=>m.get(d)),barMaxWidth:42,
            itemStyle:{color:grad('#ff9d4d','#ffcf8a',false),borderRadius:[4,4,0,0],shadowBlur:12,shadowColor:'rgba(255,157,77,.3)'},
            label:{show:true,position:'top',color:TXT2,fontSize:10,fontFamily:'monospace'}}]
        });
      }
    }

    /* 07 任务数 × 时长散点 */
    {
      const id='c-scatter';
      if (!has) setOpt(id,emptyOpt());
      else {
        const pts=rows.filter(a=>a.firstYear&&liveDays(a)>=0).map(a=>[a.missionCount,+liveDays(a).toFixed(1),a.name,a.inSpace]);
        setOpt(id,{
          grid:{left:8,right:18,top:14,bottom:30,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{formatter:p=>`<b>${esc(p.data[2])}</b><br/>${p.data[0]} 次任务 · <span style="color:${CYAN}">${fmt1(p.data[1])}</span> 天`}),
          xAxis:axisX({name:'任务数',nameLocation:'middle',nameGap:24,nameTextStyle:{color:TXT3,fontSize:10},minInterval:1}),
          yAxis:axisX({name:'在轨天数',nameTextStyle:{color:TXT3,fontSize:10}}),
          series:[{type:'scatter',data:pts,
            symbolSize:d=>Math.max(5,Math.min(30,Math.sqrt(d[1]+1)*1.5)),
            itemStyle:{color:p=>p.data[3]?ORANGE:'rgba(61,219,240,.55)',
              borderColor:p=>p.data[3]?'#ffd0a0':'rgba(120,235,255,.8)',borderWidth:.8,
              shadowBlur:8,shadowColor:p=>p.data[3]?'rgba(255,157,77,.5)':'rgba(61,219,240,.3)'},
            emphasis:{focus:'series'}}]
        });
      }
    }

    /* 08 性别环 */
    {
      const id='c-gender';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();rows.forEach(a=>m.set(a.gender,(m.get(a.gender)||0)+1));
        const NM={male:'男',female:'女',none:'无记录',unknown:'未知'};
        const data=[...m.entries()].map(([k,v])=>({name:NM[k]||k,value:v}));
        setOpt(id,{
          tooltip:Object.assign({},TOOLTIP,{trigger:'item',formatter:p=>`${p.name} <b>${p.value}</b> (${p.percent}%)`}),
          legend:{bottom:2,textStyle:{color:TXT2,fontSize:10},itemWidth:10,itemHeight:8},
          series:[{type:'pie',radius:['46%','70%'],center:['50%','45%'],data,
            itemStyle:{borderColor:'#0a1020',borderWidth:2},
            label:{show:true,color:TXT2,fontSize:10,formatter:'{b}\n{d}%'},
            labelLine:{lineStyle:{color:AXIS}},
            color:[CYAN,VIOLET,ORANGE,TXT3]}]
        });
      }
    }

    /* 09 在轨状态环 */
    {
      const id='c-status';
      if (!has) setOpt(id,emptyOpt());
      else {
        const on=rows.filter(a=>a.inSpace).length;
        const data=[{name:'在轨中',value:on},{name:'不在轨',value:rows.length-on}];
        setOpt(id,{
          tooltip:Object.assign({},TOOLTIP,{trigger:'item',formatter:p=>`${p.name} <b>${p.value}</b> (${p.percent}%)`}),
          legend:{bottom:2,textStyle:{color:TXT2,fontSize:10},itemWidth:10,itemHeight:8},
          series:[{type:'pie',radius:['46%','70%'],center:['50%','45%'],data,
            itemStyle:{borderColor:'#0a1020',borderWidth:2},
            label:{show:true,color:TXT2,fontSize:10,formatter:'{b}\n{c} 人'},
            labelLine:{lineStyle:{color:AXIS}},color:[ORANGE,'#2b4a75']}]
        });
      }
    }

    /* 10 EVA TOP10 */
    {
      const id='c-eva';
      if (!has) setOpt(id,emptyOpt());
      else {
        const top=[...rows].filter(a=>a.evaHours>0).sort((x,y)=>y.evaHours-x.evaHours).slice(0,10).reverse();
        if (!top.length) setOpt(id,emptyOpt('当前筛选下无太空行走记录'));
        else setOpt(id,{
          grid:{left:8,right:56,top:8,bottom:22,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',axisPointer:{type:'shadow'},
            formatter:p=>{const a=top[p[0].dataIndex];return `<b>${esc(a.name)}</b><br/>${a.evaCount} 次 EVA · <span style="color:${VIOLET}">${fmt1(a.evaHours)}</span> 小时`;}}),
          xAxis:axisX(),
          yAxis:axisCat(top.map(a=>a.name),{axisLabel:{color:TXT2,fontSize:10,width:110,overflow:'truncate',interval:0}}),
          series:[{type:'bar',data:top.map(a=>a.evaHours),barMaxWidth:15,
            itemStyle:{color:grad('#6f4fd0','#c09bff'),borderRadius:[0,4,4,0],shadowBlur:10,shadowColor:'rgba(169,139,255,.35)'},
            label:{show:true,position:'right',color:TXT2,fontSize:10,fontFamily:'monospace',formatter:p=>fmt1(p.value)}}]
        });
      }
    }

    /* 11 飞船使用人次 */
    {
      const id='c-craft';
      if (!has) setOpt(id,emptyOpt());
      else {
        const m=new Map();rows.forEach(a=>(a.crafts||[]).forEach(c=>m.set(c,(m.get(c)||0)+1)));
        const top=[...m.entries()].sort((x,y)=>y[1]-x[1]).slice(0,12).reverse();
        setOpt(id,{
          grid:{left:8,right:52,top:8,bottom:22,containLabel:true},
          tooltip:Object.assign({},TOOLTIP,{trigger:'axis',axisPointer:{type:'shadow'},
            formatter:p=>`<b>${esc(p[0].name)}</b><br/><span style="color:${GREEN}">${p[0].value}</span> 人次`}),
          xAxis:axisX(),
          yAxis:axisCat(top.map(x=>x[0]),{axisLabel:{color:TXT2,fontSize:10,interval:0}}),
          series:[{type:'bar',data:top.map(x=>x[1]),barMaxWidth:15,
            itemStyle:{color:grad('#1c8f72','#4ade9a'),borderRadius:[0,4,4,0],shadowBlur:10,shadowColor:'rgba(74,222,154,.3)'},
            label:{show:true,position:'right',color:TXT2,fontSize:10,fontFamily:'monospace'}}]
        });
      }
    }
  }

  /* ---------------- 国旗墙 ---------------- */
  function renderFlags(rows) {
    const m=new Map();
    rows.forEach(a=>{
      const o=m.get(a.nation)||{n:0,d:0};o.n++;o.d+=liveDays(a);m.set(a.nation,o);
    });
    const arr=[...m.entries()].sort((x,y)=>y[1].n-x[1].n);
    const maxN=Math.max(1,...arr.map(x=>x[1].n)), maxD=Math.max(1,...arr.map(x=>x[1].d));
    const wall=document.getElementById('flag-wall');
    wall.innerHTML=arr.map(([n,o])=>{
      const sz=50+Math.round((o.n/maxN)*46);
      const lum=.25+.72*(o.d/maxD);
      const on=state.sel.nation.has(n);
      return `<div class="fcell ${on?'on':''} ${sz<68?'sm':''}" data-n="${esc(n)}" title="${esc(n)} · ${o.n} 人 · ${fmt(o.d)} 人天"
        style="width:${sz}px;height:${sz}px;filter:brightness(${(.62+lum*.55).toFixed(2)})">
        <span class="fe">${flagOf(n)}</span><span class="fc">${esc(n)}</span>
        <span class="fn">${o.n}</span><span class="fbar" style="width:${Math.round(o.d/maxD*100)}%"></span></div>`;
    }).join('');
    wall.querySelectorAll('.fcell').forEach(c=>c.addEventListener('click',()=>toggleSel('nation',c.dataset.n)));
  }

  /* ---------------- 名录表格 ---------------- */
  function renderTable(rows) {
    const key=state.tableSort, dir=state.tableDir;
    const val=a=>key==='days'?liveDays(a):key==='nation'?a.nation:key==='firstYear'?(a.firstYear||0):(a[key]||0);
    const sorted=[...rows].sort((x,y)=>{
      const A=val(x),B=val(y);
      return (typeof A==='string'?A.localeCompare(B):A-B)*dir;
    });
    const show=sorted.slice(0,state.tableLimit);
    document.getElementById('astro-tbody').innerHTML=show.map(a=>{
      const nat=(a.nations||[]).slice(0,2).map(n=>`<span class="td-tag">${flagOf(n)} ${esc(n)}</span>`).join('');
      return `<tr>
        <td class="td-av">${avatarOf(a,'av-30')}</td>
        <td class="td-name">${a.nameZh
          ? `<b>${esc(a.nameZh)}</b> ${esc(a.name)}${pendMark(a)}`
          : `<b>${esc(a.name)}</b>`}</td>
        <td>${nat||'—'}</td>
        <td class="td-num">${fmt1(liveDays(a))} 天</td>
        <td>${a.missionCount}</td>
        <td>${a.evaHours?fmt1(a.evaHours)+' h':'—'}</td>
        <td>${a.firstYear||'—'}</td>
        <td>${a.inSpace?'<span class="td-tag tag-live">在轨中 ●</span>':'<span class="td-tag">不在轨</span>'}</td>
      </tr>`;
    }).join('') || `<tr><td colspan="8" style="text-align:center;padding:28px;color:var(--txt3)">当前筛选下无数据</td></tr>`;
    document.getElementById('table-desc').textContent=`共 ${fmt(rows.length)} 人，显示 ${fmt(show.length)} 人`;
    document.getElementById('table-more-info').textContent=`已显示 ${show.length} / ${rows.length}`;
    document.getElementById('btn-more').disabled=show.length>=rows.length;
    document.querySelectorAll('#astro-table th').forEach(th=>th.classList.toggle('sorted',th.dataset.s===key));
  }

  /* ---------------- 主刷新 ---------------- */
  function refresh() {
    const rows=filtered();
    updateFilterUI(rows);
    renderKPI(rows);
    renderCharts(rows);
    renderFlags(rows);
    renderTable(rows);
  }

  /* ---------------- Header / 快照 ---------------- */
  function initHeader() {
    const m=ADB.meta;
    document.getElementById('hdr-count').textContent=fmt(m.humanTotal);
    document.getElementById('hdr-nations').textContent=ADB.dimensions.nations.length;
    document.getElementById('snap-date').textContent=m.snapshotDate;
    document.getElementById('foot-gen').textContent='数据生成于 '+m.generatedAt.replace('T',' ').slice(0,19);
    const days=(Date.now()-Date.parse(m.snapshotDate+'T00:00:00Z'))/86400000;
    const stale=days>14;
    document.getElementById('snap-dot').classList.toggle('stale',stale);
    const box=document.getElementById('snapshot-box');
    box.title=stale?`数据已 ${Math.floor(days)} 天未刷新，建议运行 tools/update_data.bat`:`数据快照日期 ${m.snapshotDate}（新鲜）`;
    if (stale) box.querySelector('.snap-date').style.color='var(--orange)';
    // 源数据自检：任务着陆状态与乘员标记对不上的地方，点开可看
    const warns=m.warnings||[];
    if (warns.length){
      box.classList.add('has-warn');
      box.style.cursor='pointer';
      box.title+=`\n\n⚠ 源数据自检 ${warns.length} 处不一致（点击查看）`;
      box.onclick=()=>showModal('源数据自检提示',
        `<span class="warn">源站的乘员标记与任务记录对不上，以下都已如实标注：</span><br><br>`+
        `<ul style="margin:0;padding-left:18px;line-height:1.9">`+
        warns.map(w=>`<li>${esc(w)}</li>`).join('')+
        `</ul><br>看板只对着陆时间做「已着陆就判不在轨」这一种校正，其余不做推断——`+
        `源站数据修正后，下次刷新中国自动消失。`,true);
    }
  }

  /* ---------------- 刷新按钮 ---------------- */
  function initRefresh() {
    const btn=document.getElementById('btn-refresh'), label=document.getElementById('refresh-label');
    const local=location.protocol==='http:'||location.protocol==='https:';
    // 静态托管（GitHub Pages 等）没有 /api/refresh，按只读快照处理
    const hosted=local && !/^(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)$/.test(location.hostname);
    if (hosted) {
      btn.disabled=true; label.textContent='只读快照';
      btn.title='当前是在线静态演示，数据为构建时的快照。要更新数据请在本地运行 tools/update_data.py。';
      btn.onclick=()=>showModal('在线演示 · 只读快照',
        `当前页面托管在静态服务器上，没有后端，因此不能在这里触发数据刷新。<br><br>`+
        `页面上所有图表都基于 <code>dashboard/data.js</code> 这一份构建时快照，可正常筛选与查看。<br><br>`+
        `要更新数据：把仓库克隆到本地，运行 <code>python tools/update_data.py</code>（或双击 <code>update_data.bat</code>），`+
        `它会重新下载数据源并重建 <code>data.js</code>。<br><br>`+
        `注意：在轨中航天员的时长是打开页面时按当天实时计算的，<span class="ok">不刷新也会增长</span>。`,true);
      return;
    }
    if (!local) {
      btn.disabled=true; label.textContent='离线模式';
      btn.title='离线双击打开时不能直接联网刷新。请双击项目根目录的 update_data.bat，或运行 tools/serve.py 后用 localhost 打开以启用页面内更新。';
      btn.onclick=()=>showModal('离线模式 · 如何更新数据',
        `当前以 <code>file://</code> 打开，浏览器无法直连数据源（源文件未开放 CORS）。<br><br>`+
        `要更新数据，任选其一：<br>`+
        `① 双击项目根目录的 <code>update_data.bat</code>（推荐，无需起服务），完成后刷新本页。<br>`+
        `② 运行 <code>python tools/serve.py</code>，再用 <code>http://localhost:8765</code> 打开本看板，页面内「更新数据」按钮即可用。<br><br>`+
        `另外：在轨中航天员的时长是打开页面时按当天实时计算的，<span class="ok">不刷新也会增长</span>；刷新只影响新任务、返航、新增航天员等结构性变化。`,true);
      return;
    }
    btn.onclick=async()=>{
      btn.disabled=true;btn.classList.add('busy');label.textContent='更新中…';
      showModal('正在更新数据','正在分段下载 Supercluster ADB 全量数据并重建快照，通常需要 1–2 分钟…',false);
      try{
        const r=await fetch('/api/refresh',{method:'POST'});
        const j=await r.json();
        if(j.ok){
          document.getElementById('modal-body').innerHTML=
            `<span class="ok">✓ 更新完成</span><br><br>${esc(j.message||'')}<br><br>页面将在 2 秒后自动刷新以载入新数据。`;
          setTimeout(()=>location.reload(),2000);
        }else{
          document.getElementById('modal-body').innerHTML=`<span class="warn">✕ 更新失败</span><br><br>${esc(j.message||'未知错误')}<br><br>已有数据保持不变，可安全继续使用。`;
          btn.disabled=false;btn.classList.remove('busy');label.textContent='更新数据';
        }
      }catch(e){
        document.getElementById('modal-body').innerHTML=`<span class="warn">✕ 请求失败</span><br><br>${esc(e.message)}<br><br>若直接双击打开了 HTML，请用 <code>python tools/serve.py</code> 启动本地服务后访问 <code>http://localhost:8765</code>。`;
        btn.disabled=false;btn.classList.remove('busy');label.textContent='更新数据';
      }
    };
  }
  function showModal(title,body,closable){
    document.getElementById('modal-title').textContent=title;
    document.getElementById('modal-body').innerHTML=body;
    document.getElementById('modal').hidden=false;
    document.getElementById('modal-close').onclick=()=>document.getElementById('modal').hidden=true;
  }

  /* ---------------- 事件 ---------------- */
  function initEvents(){
    document.getElementById('btn-clear').onclick=()=>{
      DIMS.forEach(d=>state.sel[d.key].clear());
      state.keyword='';document.getElementById('search').value='';
      state.tableLimit=30;refresh();
    };
    let tmr;
    document.getElementById('search').addEventListener('input',e=>{
      clearTimeout(tmr);tmr=setTimeout(()=>{
        state.keyword=e.target.value.trim();state.tableLimit=30;
        document.getElementById('search-count').textContent=state.keyword?'↵':'';
        refresh();
      },180);
    });
    document.getElementById('sort-select').addEventListener('change',e=>{
      state.sort=e.target.value;state.tableSort=e.target.value;state.tableLimit=30;renderTable(filtered());
    });
    document.querySelectorAll('#rank-metric button').forEach(b=>b.onclick=()=>{
      document.querySelectorAll('#rank-metric button').forEach(x=>x.classList.remove('on'));
      b.classList.add('on');state.rankMetric=b.dataset.m;renderCharts(filtered());
    });
    document.querySelectorAll('#nation-metric button').forEach(b=>b.onclick=()=>{
      document.querySelectorAll('#nation-metric button').forEach(x=>x.classList.remove('on'));
      b.classList.add('on');state.nationMetric=b.dataset.m;renderCharts(filtered());
    });
    document.querySelectorAll('#astro-table th').forEach(th=>th.onclick=()=>{
      const k=th.dataset.s;if(!k)return;
      state.tableDir=state.tableSort===k?-state.tableDir:-1;
      state.tableSort=k;renderTable(filtered());
    });
    document.getElementById('btn-more').onclick=()=>{state.tableLimit+=50;renderTable(filtered());};
    let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{
      Object.values(charts).forEach(c=>c.resize());},140);});
    document.getElementById('modal-close').onclick=()=>document.getElementById('modal').hidden=true;
    document.getElementById('modal').addEventListener('click',e=>{
      if(e.target.id==='modal')document.getElementById('modal').hidden=true;});
  }

  /* ---------------- boot ---------------- */
  buildFilterUI();
  initHeader();
  initRefresh();
  initEvents();
  refresh();
  renderStations();
  // 在轨驻留天数每分钟推进一次（页面开着就能看到刷新）
  setInterval(renderStations, 60000);
  // 探测远程头像：通就重渲染成真人照片，不通就保持字母头像（控制台只留一条失败记录）
  probeRemoteAvatars().then(ok => {
    if (!ok) return;
    const rows = filtered();
    renderRank(rows); renderStations(); renderTable(rows);
  });
})();
