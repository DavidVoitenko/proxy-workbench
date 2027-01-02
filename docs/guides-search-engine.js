(()=>{
'use strict';
// -- guides-search helpers start --
const CJK=/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Myanmar}]{2,}/gu,W=/[\p{L}\p{M}\p{N}]+/gu,LN=/[a-z0-9]+/g;
const norm=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/ё/g,'е').replace(/ß/g,'ss').replace(/ı/g,'i').replace(/[أإآ]/g,'ا').replace(/[ةۀ]/g,'ه').replace(/[ىیئ]/g,'ي').replace(/ک/g,'ك').replace(/ؤ/g,'و').replace(/[\u064B-\u065F\u0670\u0640\u200C-\u200F]/g,'').replace(/([\p{Script=Latin}\p{M}]+)/gu,m=>m.normalize('NFD').replace(/[\u0300-\u036f]/g,'')).replace(/\s+/g,' ').trim();
const gfmId=h=>{let o='';for(const c of String(h||'').trim().toLowerCase())o+=c==' '?'-':c=='-'||c=='_'||/[\p{L}\p{M}\p{N}\p{Pc}]/u.test(c)?c:'';return o};
const tok=s=>{const n=norm(s),words=n.match(W)||[],parts=[];for(const r of n.match(CJK)||[]){parts.push(r);const k=/\p{Script=Myanmar}/u.test(r)&&r.length>3?3:2;for(let i=0;i<=r.length-k;i++)if(r.length>k)parts.push(r.slice(i,i+k))}return{n,words,parts}};
const ed1=(a,b)=>{const x=a.length,y=b.length;if(Math.abs(x-y)>1)return 0;let i=0,j=0,d=0;while(i<x&&j<y){if(a[i]==b[j]){i++;j++;continue}if(d++)return 0;if(x==y){if(a[i]==b[i+1]&&a[i+1]==b[i]){i+=2;j+=2;continue}i++;j++}else x>y?i++:j++}return d+x-i+y-j<2};
const ws=(q,w)=>{if(q==w)return 1;const a=q.length,b=w.length;if(Math.min(a,b)>=2&&(w===q+'s'||q===w+'s'))return.9;if(a<4||b<4)return 0;if(w.startsWith(q)||q.startsWith(w))return.85;const m=Math.max(4,Math.min(a,b)-2);if(Math.abs(a-b)<4&&q.slice(0,m)==w.slice(0,m))return.75;if(Math.abs(a-b)<2&&ed1(q,w))return.65;return a>4&&b>a&&ed1(q,w.slice(0,a))?.55:0};
const bs=(t,a,idf,def)=>{let m=0,w='';for(const x of a){const s=ws(t,x);if(s>m||(s==m&&s>0&&(idf.get(x)||def)>(idf.get(w)||def))){m=s;w=x;if(m==1&&(idf.get(w)||def)>=def)break}}return{s:m,i:m?(idf.get(w)||def):0}};
const prepareIndex=d=>{
  const items=(d.i||[]).map(r=>{const f=r[0][0]=='!',slug=f?r[0].slice(1):r[0],title=r[1]||'',desc=r[2]||'',hs=(r[3]||[]).map(h=>{const t=Array.isArray(h)?h[0]:h;return{text:t,anchor:Array.isArray(h)?h[1]:gfmId(t),...tok(t)}});return{slug,foreign:f,title,desc,hs,t:tok(title),d:tok(desc),s:tok(r[4]||'')}});
  const N=items.length||1,df=new Map();
  for(const it of items){const seen=new Set([...it.t.words,...it.d.words,...it.s.words]);for(const h of it.hs)for(const w of h.words)seen.add(w);for(const w of seen)df.set(w,(df.get(w)||0)+1)}
  const idf=new Map();for(const [w,c] of df)idf.set(w,Math.log(1+N/(1+c))*(c>N*0.2?0.2:(w.length<=2&&c>8?0.25:1)));
  return{lang:d.l||'en',items,idf,def:Math.log(1+N)};
};
function searchGuides(p,rq,lim=8){
  const q=tok(rq);if(q.n.length<2)return[];
  const cjk=/^(zh|ja|my)/.test(p.lang)||q.parts.length>0,qn=q.n.replace(/ /g,''),ts=[];
  for(const w of q.words)if(cjk&&/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Myanmar}]/u.test(w))ts.push(...(w.match(LN)||[]).filter(z=>z.length>1));else if(w.length>1||/\d/.test(w))ts.push(w);
  const idf=p.idf||new Map(),def=p.def||1;
  const dNeed=ts.filter(t=>(idf.get(t)??def)>=1.2).length+(q.parts.length?1:0),out=[];
  for(const it of p.items){
    let sc=0,sec=0,ss=0,dHit=0,tHit=0;
    if(it.t.n==q.n)sc+=180*def;else if(q.n.length>2&&(it.t.n.includes(q.n)||cjk&&it.t.n.replace(/ /g,'').includes(qn)))sc+=45*def;else if(q.n.length>2&&it.s.n.includes(q.n))sc+=32*def;else if(q.n.length>3&&it.d.n.includes(q.n))sc+=14*def;
    if(cjk){let ok=0;for(const k of q.parts){const w=k.length>2?2:1;let ts=0,ks=0,hs=0,ds=0;if(it.t.n.includes(k))ts=24*w*def;if(it.s.n.includes(k))ks=24*w*def;for(const h of it.hs)if(h.n.includes(k)){const v=10*w*def;if(v>hs)hs=v;if(v>ss)ss=v,sec=h}if(it.d.n.includes(k))ds=6*w*def;const top=Math.max(ts,ks,hs,ds);if(top)ok=1,sc+=top+0.2*(ts+ks+hs+ds-top)}dHit+=ok}
    for(const t of ts){
      const a=bs(t,it.t.words,idf,def),b=bs(t,it.s.words,idf,def),c=bs(t,it.d.words,idf,def);
      let hv=0,hi=0;for(const x of it.hs){const r=bs(t,x.words,idf,def),w=r.s*r.i*10;if(w>hv*hi*10){hv=r.s;hi=r.i}if(w>ss)ss=w,sec=x}
      if(a.s>0&&(idf.get(t)??def)>=1.2)tHit++;
      const tv=a.s*a.i*24,sv=b.s*b.i*24,hval=hv*hi*10,dv=c.s*c.i*6,top=Math.max(tv,sv,hval,dv);
      if(top>0){if((idf.get(t)??def)>=1.2)dHit++;sc+=top+0.2*(tv+sv+hval+dv-top)}
    }
    if(sc){
      if(tHit)sc+=(tHit/Math.max(2,it.t.words.length))*15;
      out.push({slug:it.slug,foreign:it.foreign,title:it.title,desc:it.desc,section:sec&&ss>=5?{text:sec.text,anchor:sec.anchor}:null,score:sc+(dNeed>1&&dHit>=dNeed?20:0)});
    }
  }
  return out.sort((a,b)=>b.score-a.score||a.foreign-b.foreign||a.title.localeCompare(b.title)).slice(0,lim);
}
// -- guides-search helpers end --
const $=i=>document.getElementById(i),root=$('guides-search');if(!root)return;
const inp=$('guides-search-input'),clr=$('guides-search-clear'),st=$('guides-search-status'),list=$('guides-search-list'),emp=$('guides-search-empty');
const {lang='en',base='/',index='',count='',empty='',error=''}=root.dataset,ru=lang=='ru';
let prep,ld,err;
const load=()=>{
  if(prep)return Promise.resolve(prep);
  if(ld)return ld;
  const src=root._pwIdx||fetch(index,{credentials:'same-origin'}).then(r=>{if(!r.ok)throw 0;return r.json()});
  root._pwIdx=0;
  return ld=src.then(d=>(err=0,prep=prepareIndex(d))).catch(()=>(err=1,ld=0));
};
const el=(t,c,x)=>{const n=document.createElement(t);if(c)n.className=c;if(x)n.textContent=x;return n};
const hide=()=>{list.hidden=emp.hidden=1;list.replaceChildren();st.textContent=''};
function draw(v){
  const q=v.trim();clr.hidden=!v.length;if(q.length<2)return hide();
  if(!prep)return void(err&&(st.textContent=error||(ru?'Не удалось загрузить поиск.':'Could not load search.')));
  const rs=searchGuides(prep,q,8);list.replaceChildren();
  if(!rs.length)return list.hidden=1,emp.hidden=0,void(st.textContent=empty||(ru?'Ничего не нашлось.':'Nothing found.'));
  emp.hidden=1;
  for(const r of rs){
    const li=el('li',r.foreign?'is-en':''),a=el('a');
    a.href=base+'start/'+r.slug+(r.foreign||lang=='en'?'.html':'.'+lang+'.html')+(r.section?.anchor?'#'+encodeURIComponent(r.section.anchor).replace(/%2D/g,'-'):'');
    if(r.foreign)a.dir='ltr';
    a.append(el('strong','',r.title));if(r.desc)a.append(el('span','gs-desc',r.desc));if(r.section)a.append(el('span','gs-sec','§ '+r.section.text));
    li.append(a);list.append(li);
  }
  list.hidden=0;st.textContent=lang=='en'&&rs.length==1?'1 guide found':count.includes('{n}')?count.replace('{n}',rs.length):ru?'Найдено: '+rs.length:rs.length+(rs.length==1?' guide found':' guides found');
}
const reset=()=>{inp.value='';clr.hidden=1;hide();inp.focus()};
inp.addEventListener('keydown',e=>{
  const f=!list.hidden&&list.querySelector('a');
  if(e.key=='Escape')reset();else if(e.key=='ArrowDown'&&f)e.preventDefault(),f.focus();else if(e.key=='Enter'&&f)e.preventDefault(),f.click();else if(!prep&&e.key.length==1)load();
});
inp.addEventListener('input',()=>{clr.hidden=!inp.value.length;prep?draw(inp.value):load().then(()=>draw(inp.value))});
list.addEventListener('keydown',e=>{
  const ls=[...list.querySelectorAll('a')],i=ls.indexOf(document.activeElement);if(i<0)return;
  if(e.key=='ArrowDown'&&i+1<ls.length)e.preventDefault(),ls[i+1].focus();else if(e.key=='ArrowUp')e.preventDefault(),(i?ls[i-1]:inp).focus();else if(e.key=='Escape')reset();
});
clr.addEventListener('click',reset);
load().then(()=>draw(inp.value));
})();
