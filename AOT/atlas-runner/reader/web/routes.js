// Shared by the reader and local wrappers, before index checks or redirects.
(()=>{
 'use strict';
 if(window.ReaderRoutes)return;
 const free=/^(q|g|filter|search|qaSearch|findsource)$/i;
 function cleanRoute(url,routes){
  const u=new URL(url.href), [key,raw='',extra]=u.hash.slice(1).split('?');
  let transient=null;
  try{
   if(extra!==undefined||!routes.allow(key))throw Error();
   const seen=new Set();
   function clean(input,fragment){
    decodeURIComponent(input); // URLSearchParams alone accepts broken escapes.
    const out=new URLSearchParams();
    for(const [k,v] of new URLSearchParams(input)){
     if(free.test(k)){
      if(fragment&&k==='q'&&routes.search?.(key)){
       if(transient!==null)throw Error();
       transient=v.slice(0,160);
      }
      continue;
     }
     if(seen.has(k))throw Error();
     seen.add(k);
     const value=routes.accept(key,k,v,fragment);
     if(typeof value!=='string')throw Error();
     out.set(k,value);
    }
    return out.size?'?'+out:'';
   }
   u.search=clean(u.search,false);
   u.hash=key+clean(raw,true);
   return {target:u.href,transient,valid:true};
  }catch{
   u.search='';u.hash='invalid';
   return {target:u.href,transient:null,valid:false};
  }
 }
 let stopped=false;
 function scrub(routes,candidate=location){
  if(stopped)return null;
  const source=new URL(location.href);
  if(candidate!==location){source.search=candidate.search;source.hash=candidate.hash}
  const result=cleanRoute(source,routes);
  if(location.href===result.target)return result;
  try{
   history.replaceState(history.state,'',result.target);
   if(location.href===result.target)return result;
  }catch{}
  // Some browsers cannot replace a file query with history. Discard text at reload.
  stopped=true;
  try{
   const fragmentOnly=new URL(result.target).search===location.search;
   location.replace(result.target);
   if(fragmentOnly&&location.href===result.target){
    stopped=false;
    return result;
   }
  }catch{
   const restart=()=>{
    const link=document.createElement('a');
    link.href=result.target;link.textContent='Restart with a clean local address';
    document.querySelector('main').replaceChildren('This address could not be cleared. ',link);
   };
   if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',restart,{once:true});
   else restart();
  }
  return null;
 }
 window.ReaderRoutes=Object.freeze({cleanRoute,scrub,get stopped(){return stopped}});
})();
