/* Mate OS Unified Shell & SVG Icon Registry (v1.0) */
(function(){
  'use strict';

  const ICONS = {
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V19a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9.5"/><path d="M9.5 21v-6h5v6"/>',
    router: '<path d="M3 6h4c3.5 0 5.5 12 9 12h5m-3-3 3 3-3 3"/><path d="M3 18h4c3.5 0 5.5-12 9-12h5m-3-3 3 3-3 3"/>',
    fm350: '<path d="M4 20v-3m5 3v-7m5 7V9m5 11V4"/>',
    limit: '<rect x="3" y="4" width="18" height="12" rx="2.5"/><path d="M8 20h8m-4-4v4"/>',
    more: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.8"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.8"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.8"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.8"/>',
    sent: '<path d="M21 3 10 14"/><path d="m21 3-7 18-4-7-7-4z"/>',
    ad: '<path d="M12 3 4 6.5v5.5c0 4.8 3.3 8.2 8 9.5 4.7-1.3 8-4.7 8-9.5V6.5z"/><path d="m9 12 2 2 4-4.5"/>',
    share: '<rect x="3" y="4" width="18" height="13" rx="2.5"/><path d="M12 17v4m-4 0h8"/><path d="m9.5 10.5 2.5-2.5 2.5 2.5M12 8v5.5"/>',
    mode: '<path d="M4 8h16l-3.5-3.5"/><path d="M20 16H4l3.5 3.5"/>',
    auto: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v4.8l3.2 2"/>',
    fan: '<circle cx="12" cy="12" r="2.2"/><path d="M12 9.8C12 6.2 14.8 4 17 5.5c1.5 1 .5 3.8-2.8 5.2"/><path d="M14.2 12c3.6 0 5.8 2.8 4.3 5-1 1.5-3.8.5-5.2-2.8"/><path d="M12 14.2c0 3.6-2.8 5.8-5 4.3-1.5-1-.5-3.8 2.8-5.2"/><path d="M9.8 12C6.2 12 4 9.2 5.5 7c1-1.5 3.8-.5 5.2 2.8"/>',
    luci: '<path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3h.1a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8v.1a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    refresh: '<path d="M20 11a8 8 0 1 0 2 5.3"/><path d="M20 4v7h-7"/>',
    bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    broom: '<path d="M4 20h16M7 16l7-7m-1.5-1.5 2-2a2.1 2.1 0 0 1 3 3l-2 2"/><path d="M5 18c.5-2.5 2-4 4.5-4.5L13 17c-.5 2-2 3-5 3"/>',
    undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2.5"/><path d="M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/>'
  };

  function svg(name, cls){
    const d = ICONS[name] || ICONS.more;
    return '<svg class="'+(cls||'')+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';
  }

  function hostBase(){
    if(location.port === '8899') return 'http://192.168.1.1';
    return '';
  }

  function url(path){
    if(/^https?:\/\//.test(path)) return path;
    return hostBase() + path;
  }

  let toastTimer;
  function toast(msg, isErr){
    let el = document.getElementById('m-toast');
    if(!el){
      el = document.createElement('div');
      el.id = 'm-toast';
      el.setAttribute('role','status');
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = 'show' + (isErr ? ' err' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(()=>{ el.className = isErr ? 'err' : ''; }, 2600);
  }

  window.MateUI = { svg, toast, url };

  function mountShell(){
    const page = document.body.dataset.matePage;
    if(!page) return;
    // Hide CPE shell inside iframe (e.g., LuCI /fan wrapper) or local MateShare helper
    if(window.self !== window.top || location.hostname === '127.0.0.1') return;

    document.body.classList.add('m-has-shell');

    const sentUrl = location.port === '8899' ? '/' : 'http://192.168.1.1:8899/';
    const L = '/cgi-bin/luci/admin/services/';
    const sections = [
      { label: '核心状态', items: [
        { id:'home',   name:'概览',     href:url(L+'matehome') },
        { id:'router', name:'智能分流', href:url(L+'routeguard') },
        { id:'fm350',  name:'蜂窝网络', href:url(L+'fm350dash') },
        { id:'limit',  name:'设备限速', href:url(L+'matelimit') },
      ]},
      { label: '家庭服务', items: [
        { id:'sent',   name:'局域网快传', href:sentUrl },
        { id:'ad',     name:'广告过滤', href:url(L+'matead') },
        { id:'share',  name:'屏幕共享', href:url('/share/') },
        { id:'mode',   name:'上网模式', href:url(L+'matemode') },
      ]},
      { label: '系统控制', items: [
        { id:'auto',   name:'自动任务', href:url(L+'autopanel') },
        { id:'fan',    name:'风扇控制', href:url('/fan/') },
        { id:'luci',   name:'LuCI 后台', href:url('/cgi-bin/luci/admin/status/overview') },
      ]}
    ];

    // Desktop Sidebar
    const side = document.createElement('aside');
    side.id = 'm-side';
    side.setAttribute('aria-label', 'Mate NAS 导航');
    let sh = '<div class="m-brand"><div class="m-brand-mark">'+svg('chip')+'</div><div class="m-brand-t"><b>Mate NAS</b><small>M28C · 192.168.1.1</small></div></div>';
    sections.forEach(sec=>{
      sh += '<div class="m-nav-sec"><div class="m-nav-lbl">'+sec.label+'</div>';
      sec.items.forEach(it=>{
        const act = it.id === page ? ' active' : '';
        sh += '<a class="m-nav-item'+act+'" href="'+it.href+'">'+svg(it.id)+'<span>'+it.name+'</span></a>';
      });
      sh += '</div>';
    });
    side.innerHTML = sh;
    document.body.prepend(side);

    // Mobile Bottom Tab Bar
    const morePages = new Set(['sent','ad','share','mode','auto','fan','luci']);
    const tabbar = document.createElement('nav');
    tabbar.id = 'm-tabbar';
    tabbar.setAttribute('aria-label', '底部导航');
    const tabs = [
      { id:'home',   name:'概览', href:url(L+'matehome') },
      { id:'router', name:'分流', href:url(L+'routeguard') },
      { id:'fm350',  name:'蜂窝', href:url(L+'fm350dash') },
      { id:'limit',  name:'设备', href:url(L+'matelimit') },
    ];
    tabbar.innerHTML = tabs.map(t=>
      '<a class="m-tab'+(t.id===page?' active':'')+'" href="'+t.href+'">'+svg(t.id)+'<span>'+t.name+'</span></a>'
    ).join('') + '<button type="button" id="m-more-btn" class="m-tab'+(morePages.has(page)?' active':'')+'">'+svg('more')+'<span>更多</span></button>';
    document.body.appendChild(tabbar);

    // Mobile "More" Sheet
    const sheet = document.createElement('div');
    sheet.id = 'm-sheet';
    const moreApps = [
      { id:'sent',  name:'局域网快传', href:sentUrl, bg:'#007aff' },
      { id:'ad',    name:'广告过滤',   href:url(L+'matead'), bg:'#30b0c7' },
      { id:'mode',  name:'上网模式',   href:url(L+'matemode'), bg:'#34c759' },
      { id:'share', name:'屏幕共享',   href:url('/share/'), bg:'#5856d6' },
      { id:'auto',  name:'自动任务',   href:url(L+'autopanel'), bg:'#ff9500' },
      { id:'fan',   name:'风扇控制',   href:url('/fan/'), bg:'#af52de' },
      { id:'luci',  name:'LuCI 后台',  href:url('/cgi-bin/luci/admin/status/overview'), bg:'#636366' },
    ];
    sheet.innerHTML = '<div id="m-sheet-panel"><div class="m-sheet-head"><b>全部功能</b><button type="button" class="m-sheet-close" id="m-sheet-x" aria-label="关闭">'+svg('close')+'</button></div><div class="m-sheet-grid">'+
      moreApps.map(a=>'<a class="m-sheet-app" href="'+a.href+'"><span class="m-sheet-ico" style="background:'+a.bg+'">'+svg(a.id)+'</span><span>'+a.name+'</span></a>').join('')+
    '</div></div>';
    document.body.appendChild(sheet);

    const closeSheet = ()=> sheet.classList.remove('open');
    document.getElementById('m-more-btn').onclick = ()=> sheet.classList.add('open');
    document.getElementById('m-sheet-x').onclick = closeSheet;
    sheet.onclick = e => { if(e.target === sheet) closeSheet(); };
    document.addEventListener('keydown', e => { if(e.key === 'Escape') closeSheet(); });
  }

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountShell);
  else mountShell();
})();
