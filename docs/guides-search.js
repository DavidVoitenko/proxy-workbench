(()=>{
const r=document.getElementById('guides-search'),i=document.getElementById('guides-search-input');
const s=document.currentScript,e=s&&s.src.replace('guides-search.js','guides-search-engine.js');
if(!r||!i||!e)return;let d;
const go=()=>{if(d)return;d=1;r._pwIdx=fetch(r.dataset.index,{credentials:'same-origin'}).then(x=>{if(!x.ok)throw 0;return x.json()});const n=document.createElement('script');n.src=e;n.defer=1;n.onerror=()=>{d=0};document.head.append(n)};
i.addEventListener('input',go,{once:1});
i.addEventListener('keydown',v=>{if(v.key.length==1)go()});
})();
