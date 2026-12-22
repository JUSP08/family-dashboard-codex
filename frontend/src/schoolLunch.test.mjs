import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {loadMenuMonth,menuMonths} from "./schoolLunch.js";
global.document={createElement:()=>({set innerHTML(v){this.value=v}})};
const feeds={"1":[{date:"2026-12-16",menuRecipesData:
  ["Soup","Rice","Pear","Milk"].map(name=>({name,isShowOnMenu:true}))}]};
assert.deepEqual(menuMonths(new Date(2026,11,27)),["2026-12","2027-01"]);
assert.deepEqual(menuMonths(new Date(2027,0,1)),["2026-12","2027-01"]);
assert.deepEqual(menuMonths(new Date(2026,11,16)),["2026-12"]);
global.fetch=async url=>({ok:true,json:async()=>({result:feeds[new URL(url).searchParams.get("locationId")]})});
for(const id of Object.keys(feeds)){
 const days=await loadMenuMonth("2026-12",id);
 const today=days.find(x=>x.date.getDate()===16);
 assert(today.items.length>=4);
 console.log(id,days.filter(x=>x.items.length).length,today.items[0]);
}
const source=readFileSync(new URL("./App.jsx",import.meta.url),"utf8");
const run=new Function("useState","useEffect","setMenuState","menuMonths","loadMenuMonth","currentTime","selectedSchool",source.slice(source.indexOf("  const [menuRetry"),source.indexOf("  const toggleTask =")));
let cleanup,state,retries=0;
const render=(day,loader)=>{cleanup?.();run(()=>[0,()=>retries++],fn=>cleanup=fn(),v=>state=v,menuMonths,loader,day,"2607")};
const flush=()=>new Promise(r=>setImmediate(r));
render(new Date(2026,11,31),async key=>{if(key==="2027-01")throw Error();return ["Dec"]});
await flush();
assert.deepEqual(state.items,["Dec"]);assert.deepEqual(state.failed,["2027-01"]);
render(new Date(2027,0,1),async k=>[k]);await flush();
assert.deepEqual(state.items,["2026-12","2027-01"]);assert.deepEqual(state.failed,[]);
render(new Date(2026,11,16),async()=>["old"]);render(new Date(2026,11,16),async()=>["new"]);await flush();
assert.deepEqual(state.items,["new"]);cleanup();
for(const fake of [{ok:false,status:503},{ok:true,json:async()=>({})},{ok:true,json:async()=>{throw Error()}}]){
 global.fetch=async()=>fake;await assert.rejects(loadMenuMonth("2026-12","2607"));
}
global.fetch=async url=>{assert(url.includes("endDate=2027/01/31"));return {ok:true,json:async()=>({result:[]})}};
assert.deepEqual(await loadMenuMonth("2027-01","2607"),[]);
console.log("Transitions, partial failure, recovery, stale responses, errors and empty month passed");
