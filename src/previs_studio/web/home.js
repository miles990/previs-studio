"use strict";
const $ = id => document.getElementById(id);
function el(parent, tag, text, props = {}) {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  Object.assign(e, props);
  parent.append(e);
  return e;
}
const btn = (p, text, onclick) => el(p,"button",text,{type:"button",onclick});
function link(p, text, href, style="btn") {
  const u = new URL(href, location.href);
  if (u.origin !== location.origin) throw Error("作品連結不正確");
  return el(p,"a",text,{href:u.href,className:style});
}
function select(p, title, values, value) {
  const input = el(p,"select",null,{ariaLabel:title,title});
  for (const [key,name] of Object.entries(values)) el(input,"option",name,{value:key});
  input.value = value;
  return input;
}
function check(p, title, checked) {
  const label = el(p,"label");
  const box = el(label,"input",null,{type:"checkbox",checked});
  label.append(title);
  return box;
}
function notice(text="") {
  $("notice").hidden = !text;
  $("notice").textContent = text;
  if(text) $("notice").scrollIntoView({block:"nearest"});
}
async function api(path, body) {
  let response;
  try {
    const opts = body instanceof FormData ? {method:"POST",body}
      : body ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)} : {};
    response = await fetch("/api/"+path, opts);
  } catch { throw Error("連不上工作室。請確認應用程式仍開著，再重新整理。"); }
  const data = await response.json().catch(()=>({}));
  if (!response.ok) throw Error(typeof data.detail==="string"? data.detail : "操作失敗，請檢查輸入和檔案格式。");
  return data;
}
const examples = [
  ["fox","月球上的小狐狸","一隻住在月球上的小狐狸，第一次看見地球。開頭有點孤獨，結尾很溫暖。"],
  ["whale","鯨魚追星記","一隻小鯨魚游過深藍的大海，尋找倒映在海面上的星星。"],
  ["cat","城市的燈籠","夜裡，一隻貓咪在城市的街角追著一盞燈籠，找到回家的路。"]
];
let selected = 0;
function showExample(i) {
  selected = i;
  const [file,title] = examples[i];
  $("cover").src = "/gallery/"+file+".jpg";
  $("cover").alt = $("example").textContent = title;
  $("frame").textContent = "0"+(i+1)+" / 03";
  Array.from($("strip").children).forEach((b,n)=>b.setAttribute("aria-pressed",i===n));
}
examples.forEach(([file,title],i)=>{
  const b = btn($("strip"),"",()=>showExample(i));
  el(b,"img",null,{alt:"",src:"/gallery/"+file+".jpg"});
  el(b,"span",title);
});
showExample(0);
let kind="story", files={}, options={}, caps={}, busy=false;
const film=new URLSearchParams(location.search).get("film");
const key="previs-story-draft"+(film?"-"+film:"");
const draftURL="/api/draft"+(film?"?film="+encodeURIComponent(film):"");
let timer, touched=false, leaving=false, pending=Promise.resolve();
function store(data,label) {
  touched=true;
  clearTimeout(timer);
  data.savedAt=Date.now();
  try { localStorage.setItem(key,JSON.stringify(data)); } catch {}
  label.textContent="暫存中…";
  timer=setTimeout(()=>{
    pending=pending.then(async()=>{
      try {
        await persist(data);
        label.textContent="已暫存於本機 · $0";
      } catch { label.textContent="本機暫存失敗，請儲存草稿"; }
    });
  },350);
}
async function persist(data) {
  const response=await fetch(draftURL,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({data}),keepalive:true});
  if(!response.ok) throw Error("無法暫存");
}
async function recover() {
  let disk={};
  try { disk=(await (await fetch(draftURL)).json()).data||{}; }catch{}
  const browser=draft();
  return (disk.savedAt||0)>(browser.savedAt||0)?disk:browser;
}
window.addEventListener("beforeunload", e=>{
  if(busy&&!leaving){e.preventDefault();e.returnValue=true;}
});
function draft() {
  try { return JSON.parse(localStorage.getItem(key)) || {}; } catch { return {}; }
}
const initial=draft();
$("idea").value=initial.prompt||"";
function autosave() {
  if (busy) return;
  const data={kind,prompt:$("idea").value};
  for(const [k,e] of Object.entries(options)) data[k]=e.type==="checkbox"?e.checked:e.value;
  store(data,$("saveState"));
}
function attachments() {
  $("attachments").replaceChildren();
  for (const [type,f] of Object.entries(files)) {
    const p=el($("attachments"),"p",f.name);
    btn(p,"移除",()=>{delete files[type]; attachments();});
  }
}
function picker(type,title,accept) {
  const input=el($("tools"),"input",null,{type:"file",accept,hidden:true});
  input.onchange=()=>{
    const f=input.files[0];
    if (!f) return;
    const max=accept==="video/*"?200:30;
    input.value="";
    if (f.size>max*1000000) return notice("請選擇小於 "+max+" MB 的檔案。");
    files[type]=f;
    attachments();
    notice();
  };
  btn($("tools"),title,()=>input.click());
}
function choose(mode, saved={}) {
  kind=mode;
  options={};
  files={};
  attachments();
  $("tools").replaceChildren();
  const p=$("options");
  p.replaceChildren();
  for (const b of $("modes").children) b.setAttribute("aria-pressed",b.dataset.mode===kind);
  const video=kind==="video", image=kind==="image";
  $("idea").hidden=video;
  $("idea").placeholder=image?"描述圖片的故事與氛圍…":examples[selected][2];
  $("submit").textContent=video?"匯入並編輯　→":"開始創作　→";
  if(video) {
    picker("file","＋ 選擇影片","video/*");
    el(p,"small","最長 120 秒、200 MB。匯入後可在專業工作室框選修補。");
    return;
  }
  if(image) picker("file","＋ 選擇圖片","image/*");
  picker("music","＋ 加入配樂","audio/*");
  options.duration=select($("tools"),"影片長度",{"0":"自動片長",5:"5 秒",10:"10 秒",15:"15 秒",20:"20 秒",30:"30 秒",45:"45 秒",60:"60 秒"},saved.duration||"0");
  options.mode=select(p,"創作方式",{quick:"一鍵成片",direct:"共同執導"},saved.mode||"quick");
  options.engine=select(p,"製作引擎",{auto:"自動選擇",local:"本機 AI",rules:"離線規則"},saved.engine||"auto");
  options.subtitles=check(p,"字幕",saved.subtitles??true);
  options.voice=check(p,"旁白",saved.voice??false);
  const help=el(p,"small");
  help.style.width="100%";
  options.mode.onchange=()=>help.textContent=(image?"以鏡頭遠近讓靜態圖片產生動感。":"")+
    (options.mode.value==="direct"?"先看分鏡，逐鏡修改後再輸出。":"自動分鏡、配樂並輸出影片。可在完成後調整。");
  options.mode.onchange();
}
choose(["image","video"].includes(initial.kind)?initial.kind:"story",initial);
for (const b of $("modes").children) b.onclick=()=>{
  if(kind!==b.dataset.mode){choose(b.dataset.mode);autosave();notice();}
};
$("composer").oninput=autosave;
$("use").onclick=()=>{
  if($("idea").value.trim() && !confirm("用這個故事取代目前的文字？")) return;
  if(kind!=="story") choose("story");
  $("idea").value=examples[selected][2];
  autosave();
  $("idea").focus();
};
async function library() {
  const data=await api("library");
  caps=data;
  $("model").textContent=(data.ai?"本機 AI 可用":"離線規則可用")+" · "+(data.voice?"支援旁白":"未偵測到語音");
  const list=$("projects");
  list.replaceChildren();
  for(const item of data.projects) {
    const a=link(list,"",item.url||"/?film="+encodeURIComponent(item.id),"card");
    if(item.cover) el(a,"img",null,{src:item.cover,alt:"",loading:"lazy"});
    el(a,"h3",item.title);
    el(a,"small",(item.ready?"影片":"草稿")+"　·　"+Math.round(item.duration)+" 秒");
  }
  if(!data.projects.length) el(list,"small","第一部作品會自動出現在這裡。");
}
$("refresh").onclick=()=>library().catch(e=>notice(e.message));
$("array").onclick=()=>run("array",{});
async function run(path,body) {
  if (busy) return;
  busy=true;
  notice();
  $("start").hidden=$("review").hidden=true;
  $("job").hidden=false;
  $("job").querySelector("progress").removeAttribute("value");
  $("stage").textContent="正在準備素材…";
  $("elapsed").textContent="請保留這個視窗";
  window.scrollTo(0,0);
  const now=Date.now();
  try {
    const {job}=await api(path,body);
    while(true){
      const info=await api("jobs/"+encodeURIComponent(job));
      if(info.state==="error") throw Error(info.message||"製作失敗，請重試。");
      if(info.state==="done"){
        if(path==="create"){
        clearTimeout(timer);
        await pending;
        try{localStorage.removeItem(key);}catch{}
        await persist({}).catch(()=>{});
        }
        leaving=true;
        location.assign("/?film="+encodeURIComponent(info.id||film));
        return;
      }
      $("stage").textContent=info.message||"製作中…";
      $("job").querySelector("progress").value=info.progress/100;
      $("elapsed").textContent=Math.round(info.progress)+"%　·　已用 "+Math.round((Date.now()-now)/1000)+" 秒";
      await new Promise(r=>setTimeout(r,850));
    }
  } catch(e) {
    busy=false;
    $("job").hidden=true;
    $(film?"review":"start").hidden=false;
    notice(e.message);
  }
}
$("composer").onsubmit=e=>{
  e.preventDefault();
  const prompt=$("idea").value.trim();
  if(kind!=="story"&&!files.file) return notice(kind==="image"?"請先選擇圖片。":"請先選擇影片。");
  if(kind==="story"&&!prompt){$("idea").focus();return notice("請描述你的故事，或點「套用故事」試拍。");}
  if(options.voice?.checked && caps.voice===false) return notice("這台電腦沒有可用的語音。請取消旁白再試。");
  if(options.engine?.value==="local" && caps.ai===false) return notice("找不到本機模型，請改選自動或離線規則。");
  const data=new FormData();
  data.set("kind",kind);
  data.set("prompt",kind==="video"?"":prompt);
  for(const [k,v] of Object.entries({duration:0,mode:"quick",engine:"auto",voice:false,subtitles:false,...options,...files}))
    data.set(k,v instanceof HTMLElement?(v.type==="checkbox"?v.checked:v.value):v);
  run("create",data);
};
async function review() {
  const root=$("review");
  $("start").hidden=true;
  const path="films/"+encodeURIComponent(film);
  const item=await api(path);
  root.hidden=false;
  el(root,"p",Math.round(item.duration)+" 秒　／　"+(item.kind==="video"?"匯入影片":item.kind==="demo"?"動態預演":item.engine==="local"?"本機 AI":"離線規則"),{className:"eyebrow"});
  el(root,"h1",item.title);
  if(item.warning) el(root,"p",item.warning);
  const actions=el(root,"div",null,{className:"row"});
  if(item.movie && item.ready) {
    link(actions,"下載影片 ↓",item.movie,"btn primary").download="film.mp4";

  } else if(!item.take && item.cover) el(root,"img",null,{src:item.cover,alt:"作品封面",className:"poster"});
  if(item.kind==="video") {
    const editor=new URL(item.editor,location.href);
    editor.searchParams.set("repair","1");
    link(actions,"進入專業工作室修補 ↗",editor.href,"btn primary");
  } else link(actions,"專業工作室 ↗",item.editor);
  link(actions,"＋ 新作品","/");
  window.conform(root,item);
  if(item.kind==="video" || item.kind==="demo") return;
  if(item.prompt) {
    const details=el(root,"details");
    el(details,"summary","原始故事");
    el(details,"p",item.prompt).style.overflowWrap="anywhere";
  }
  const restored=await recover();
  if(restored.savedAt && restored.shots?.length===item.shots.length &&
     item.shots.every((s,i)=>s.id===restored.shots[i].id)) {
    const bar=el(root,"div",null,{className:"row"});
    el(bar,"small","已還原暫存修改。影片與縮圖仍為先前版本。");
    btn(bar,"捨棄暫存",async()=>{
      if(!confirm("捨棄暫存修改，回到上次儲存的版本？")) return;
      clearTimeout(timer);
      await pending;
      await persist({}).catch(()=>{});
      try{localStorage.removeItem(key);}catch{}
      location.reload();
    });
    item.shots=item.shots.map((s,i)=>({...s,...restored.shots[i],cover:s.cover}));
    item.voice=restored.voice;
    item.subtitles=restored.subtitles;
  }
  el(root,"h2","分鏡手稿");
  el(root,"small","可直接修改下方文字與鏡頭。儲存後再輸出，才能看到最新影片。");
  const grid=el(root,"div",null,{className:"grid"});
  const shots=item.shots.map((s,i)=>{
    const card=el(grid,"div",null,{className:"card"});
    if(s.cover) el(card,"img",null,{src:s.cover,alt:s.title});
    el(card,"h3","第 "+(i+1)+" 鏡");
    const field=name=>el(card,"label",name);
    const length=el(field("秒數"),"input",null,{type:"number",min:1,max:120,step:1,value:s.duration});
    const camera=select(field("運鏡"),"運鏡",{auto:"跟隨動作",locked:"固定",push:"推近",pull:"拉遠"},s.camera||"auto");
    const title=el(field("標題"),"input",null,{value:s.title});
    const caption=el(field("台詞"),"textarea",null,{rows:3,value:s.caption||""});
    const mood=select(field("氣氛"),"氣氛",{warm:"溫暖",lonely:"孤獨",tense:"緊張"},s.mood);
    const action=item.kind==="image"?null:select(field("動作"),"動作",{enter:"登場",search:"尋找",discover:"發現",celebrate:"歡慶",rest:"停留"},s.action);
    const zoom=el(field("遠近"),"input",null,{type:"range",min:.6,max:1.6,step:.05,value:s.zoom||1});
    return ()=>({id:s.id,title:title.value.trim()||s.title,caption:caption.value.trim(),mood:mood.value||s.mood,action:action?.value||s.action,zoom:+zoom.value,duration:+length.value,camera:camera.value});
  });
  const controls=el(root,"div",null,{className:"row controls"});
  const voice=check(controls,"旁白",item.voice);
  const subtitles=check(controls,"字幕",item.subtitles);
  const send=render=>run(path,{shots:shots.map(f=>f()),render,voice:voice.checked,subtitles:subtitles.checked});
  btn(controls,"儲存草稿",()=>send(false));
  btn(controls,item.ready?"重新輸出影片":"輸出影片",()=>send(true)).className="primary";
  const saved=el(controls,"small","本機 $0");
  root.addEventListener("input",()=>store({shots:shots.map(f=>f()),voice:voice.checked,subtitles:subtitles.checked},saved));
}
library().catch(e=>notice(e.message));
if(film) review().catch(e=>notice(e.message));

else recover().then(data=>{
  if(!touched&&!busy&&data.savedAt&&!Object.keys(files).length) {
    $("idea").value=data.prompt||"";
    choose(["video","image"].includes(data.kind)?data.kind:"story",data);
    $("saveState").textContent="已還原上次文字 · 本機 $0";
  }
});
