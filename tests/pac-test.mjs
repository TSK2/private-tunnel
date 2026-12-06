import { buildPac } from '../extension/lib/pac.js';
const base = { enabled:true, mode:'all', sites:[], bypass:['localhost','*.local','naver.com'], failDirect:false,
  servers:[{id:'a',scheme:'HTTPS',host:'p1.ex.com',port:443},{id:'b',scheme:'HTTPS',host:'pi.ex.com',port:8443}],
  activeId:'a', fallbackIds:['b'] };
function run(s, host){
  const ctx = {
    shExpMatch:(h,p)=>new RegExp('^'+p.replace(/[.+^${}()|[\]\\]/g,'\\$&').replace(/\*/g,'.*').replace(/\?/g,'.')+'$').test(h),
    dnsDomainIs:(h,d)=>h.endsWith(d), isPlainHostName:h=>!h.includes('.'),
    isInNet:(h,n,m)=>{const t=x=>x.split('.').reduce((a,b)=>(a<<8)+ +b,0)>>>0;return ((t(h)&t(m))>>>0)===((t(n)&t(m))>>>0);},
  };
  const f = new Function(...Object.keys(ctx), buildPac(s)+'\nreturn FindProxyForURL;')(...Object.values(ctx));
  return f('https://'+host+'/', host);
}
const cases = [
  [base,'google.com','HTTPS p1.ex.com:443; HTTPS pi.ex.com:8443'],
  [base,'m.naver.com','DIRECT'], [base,'naver.com','DIRECT'], [base,'notnaver.com','HTTPS p1.ex.com:443; HTTPS pi.ex.com:8443'],
  [base,'printer.local','DIRECT'], [base,'192.168.0.5','DIRECT'], [base,'8.8.8.8','HTTPS p1.ex.com:443; HTTPS pi.ex.com:8443'],
  [{...base,mode:'sites',sites:['example.org']},'www.example.org','HTTPS p1.ex.com:443; HTTPS pi.ex.com:8443'],
  [{...base,mode:'sites',sites:['example.org']},'google.com','DIRECT'],
  [{...base,failDirect:true,fallbackIds:[]},'google.com','HTTPS p1.ex.com:443; DIRECT'],
];
let fail=0; for (const [s,h,exp] of cases){ const got=run(s,h); const ok=got===exp; if(!ok)fail++; console.log(ok?'✅':'❌',h,'→',got); }
console.log(buildPac({...base,servers:[]})===null?'✅ 서버 없으면 null':'❌'); process.exit(fail?1:0);
