(function(){
  'use strict';
  var doc=document, root=doc.documentElement;
  var baseConfig=window.SITE_CONFIG||{};
  var isZh=doc.documentElement.lang==='zh-Hans';
  var C=Object.assign({},baseConfig,isZh?(baseConfig.zh||{}):{});
  var reduce=window.matchMedia('(prefers-reduced-motion: reduce)');

  function fill(t){
    return t.replace(/\{\{([A-Z_]+)\}\}/g,function(all,k){
      return Object.prototype.hasOwnProperty.call(C,k)?C[k]:all;
    }).replace(/([^.])\.\.(?!\.)/g,'$1.');
  }
  doc.querySelectorAll('[data-config]').forEach(function(el){
    var k=el.getAttribute('data-config');
    if(Object.prototype.hasOwnProperty.call(C,k))el.textContent=C[k];
  });
  Array.prototype.forEach.call(doc.querySelectorAll('*'),function(el){
    Array.prototype.slice.call(el.attributes).forEach(function(a){
      if(a.name.indexOf('data-config-')!==0)return;
      var attr=a.name.slice(12);
      if(attr==='text')el.textContent=fill(a.value);
      else el.setAttribute(attr,fill(a.value));
    });
  });

  doc.querySelectorAll('.eos').forEach(function(el){
    var prev=el.previousElementSibling;
    el.hidden=!!(prev&&/\.$/.test(prev.textContent));
  });

  var header=doc.getElementById('header');
  var menu=doc.querySelector('.menu-btn'),nav=doc.getElementById('nav');
  function setMenu(open){
    nav.classList.toggle('open',open);
    header.classList.toggle('menu-open',open);
    menu.setAttribute('aria-expanded',String(open));
    if(!menu.hidden)menu.textContent=open?(isZh?'关闭':'Close'):(isZh?'菜单':'Menu');
  }
  if(menu&&nav){
    menu.addEventListener('click',function(){setMenu(!nav.classList.contains('open'));});
    nav.addEventListener('click',function(e){if(e.target.closest('a'))setMenu(false);});
  }
  var toggles=Array.prototype.slice.call(doc.querySelectorAll('.nav-toggle'));
  function closeDrops(except){
    toggles.forEach(function(t){
      if(t===except)return;
      t.setAttribute('aria-expanded','false');
      doc.getElementById(t.getAttribute('aria-controls')).hidden=true;
    });
  }
  toggles.forEach(function(t){
    t.addEventListener('click',function(){
      var open=t.getAttribute('aria-expanded')!=='true';
      closeDrops(t);
      t.setAttribute('aria-expanded',String(open));
      doc.getElementById(t.getAttribute('aria-controls')).hidden=!open;
    });
  });
  doc.addEventListener('click',function(e){if(!e.target.closest('.has-menu'))closeDrops();});
  doc.addEventListener('keydown',function(e){
    if(e.key!=='Escape')return;
    var active=toggles.filter(function(t){return t.getAttribute('aria-expanded')==='true';})[0];
    closeDrops();
    if(active)active.focus();
    else if(nav.classList.contains('open')){setMenu(false);menu.focus();}
  });
  function onScroll(){if(header)header.classList.toggle('scrolled',window.scrollY>30);}
  window.addEventListener('scroll',onScroll,{passive:true});onScroll();

  // Preserve the current section and form selections when changing language.
  doc.querySelectorAll('[data-lang-switch]').forEach(function(a){
    a.addEventListener('click',function(){
      var u=new URL(a.getAttribute('href'),window.location.href);
      u.search=window.location.search;
      u.hash=window.location.hash;
      a.setAttribute('href',u.href);
    });
  });

  var yr=doc.getElementById('yr');if(yr)yr.textContent=String(new Date().getFullYear());

  var reveals=doc.querySelectorAll('.reveal');
  if('IntersectionObserver' in window&&!reduce.matches){
    root.classList.add('js');
    var io=new IntersectionObserver(function(entries){
      entries.forEach(function(en){
        if(en.isIntersecting){en.target.classList.add('visible');io.unobserve(en.target);}
      });
    },{threshold:.08,rootMargin:'0px 0px -20px 0px'});
    reveals.forEach(function(el){io.observe(el);});
  }else{
    reveals.forEach(function(el){el.classList.add('visible');});
  }

  // Muted inline autoplay. A rejected play() never pauses the video:
  // native autoplay may still start. Do not reset playback with load().
  var mobile=window.matchMedia('(max-width:639px)');
  var connection=navigator.connection||{};
  var saveData=!!connection.saveData;
  var clips=[];
  doc.querySelectorAll('video[data-src-desktop]').forEach(function(v){
    var container=v.closest('.hero')||v.closest('.media');
    var button=container.querySelector('[data-video-toggle]');
    var state={v:v,visible:false,userPaused:false,userStarted:false};

    function source(){
      var src=mobile.matches?(v.dataset.srcMobile||v.dataset.srcDesktop):v.dataset.srcDesktop;
      var poster=mobile.matches?v.dataset.posterMobile:v.dataset.posterDesktop;
      if(poster&&v.getAttribute('poster')!==poster)v.setAttribute('poster',poster);
      if(v.getAttribute('src')!==src)v.setAttribute('src',src);
    }
    function blocked(){
      return state.userPaused||((reduce.matches||saveData)&&!state.userStarted);
    }
    function icon(playing){
      if(!button)return;
      button.hidden=false;
      button.textContent=playing?'Ⅱ':'▶';
      button.setAttribute('aria-label',playing?(isZh?'暂停背景视频':'Pause background video'):(isZh?'播放背景视频':'Play background video'));
    }
    function play(){
      if(!state.visible||doc.hidden||blocked())return;
      source();
      v.muted=true;v.defaultMuted=true;v.playsInline=true;
      v.setAttribute('muted','');v.setAttribute('playsinline','');
      try{
        var p=v.play();
        if(p&&p.catch)p.catch(function(){/* Retry on media readiness or user interaction. */});
      }catch(e){}
    }
    function stop(){try{v.pause();}catch(e){}icon(false);}
    state.play=play;state.stop=stop;
    clips.push(state);
    icon(false);

    v.addEventListener('playing',function(){
      if(blocked()||!state.visible){stop();return;}
      v.classList.add('is-playing');icon(true);
    });
    v.addEventListener('pause',function(){icon(false);});
    ['loadeddata','canplay'].forEach(function(ev){
      v.addEventListener(ev,function(){if(v.paused)play();});
    });
    if(button)button.addEventListener('click',function(){
      if(!v.paused){state.userPaused=true;stop();}
      else{state.userPaused=false;state.userStarted=true;play();}
    });

    if(reduce.matches){v.removeAttribute('autoplay');v.pause();}
    if('IntersectionObserver' in window){
      new IntersectionObserver(function(entries){
        entries.forEach(function(en){
          state.visible=en.isIntersecting;
          if(state.visible)play();else stop();
        });
      },{threshold:.15}).observe(container);
    }else{
      state.visible=true;play();
    }
  });
  doc.addEventListener('visibilitychange',function(){
    clips.forEach(function(s){if(doc.hidden)s.stop();else s.play();});
  });
  function nudge(e){
    if(e.target.closest&&e.target.closest('[data-video-toggle]'))return;
    clips.forEach(function(s){if(s.visible&&s.v.paused)s.play();});
  }
  ['touchend','pointerup','keydown'].forEach(function(ev){doc.addEventListener(ev,nudge,{passive:true});});
  function motionChange(){
    clips.forEach(function(s){
      if(reduce.matches){s.userStarted=false;s.v.removeAttribute('autoplay');s.stop();}
      else s.play();
    });
    if(reduce.matches)reveals.forEach(function(el){el.classList.add('visible');});
  }
  if(reduce.addEventListener)reduce.addEventListener('change',motionChange);
  else if(reduce.addListener)reduce.addListener(motionChange);

  var filter=doc.getElementById('region-filter');
  if(filter)filter.addEventListener('change',function(){
    doc.querySelectorAll('[data-region]').forEach(function(el){
      el.hidden=!!filter.value&&el.getAttribute('data-region')!==filter.value;
    });
  });

  var form=doc.getElementById('demo-form');
  if(form){
    var params=new URLSearchParams(window.location.search);
    ['interest','region'].forEach(function(k){
      var el=doc.getElementById(k),val=params.get(k);
      if(el&&val&&Array.prototype.some.call(el.options,function(o){return o.value===val;}))el.value=val;
    });
    form.addEventListener('submit',function(e){
      e.preventDefault();
      var status=doc.getElementById('form-status');
      status.textContent=isZh?'此预览表单不会发送消息。请发送邮件至 '+(C.CONTACT_EMAIL||'')+' 提交您的咨询。':'This preview form does not send messages. Please email '+(C.CONTACT_EMAIL||'')+' to send your inquiry.';
      status.hidden=false;
    });
  }
})();
