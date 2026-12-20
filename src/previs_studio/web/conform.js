"use strict";
// B owns playback time. In a post extension, hold the final frame of A.
window.conform = function conform(root, item) {
  function node(parent, tag, text, props={}) {
    const e=document.createElement(tag);
    if(text!=null) e.textContent=text;
    Object.assign(e,props);
    parent.append(e);
    return e;
  }
  const div=(p,name)=>node(p,"div",null,{className:name});
  const button=(p,t,onclick)=>node(p,"button",t,{type:"button",onclick});
  const local=path=>{
    const u=new URL(path,location.href);
    if(u.origin!==location.origin) throw Error("只能使用工作室內的媒體");
    return u.href;
  };
  const link=(p,text,url)=>node(p,"a",text,{href:local(url),className:"btn"});
  const panel=node(root,"section",null,{className:"conform",ariaLabel:"製作與審片"});
  panel.addEventListener("input",e=>e.stopPropagation());
  const base="/api/films/"+encodeURIComponent(item.id);
  const fps=Number(item.fps)||24;
  const head=div(panel,"cf-line cf-head");
  node(head,"strong","製作與審片");
  const body=div(panel,"cf-body");
  const warning=node(panel,"p","",{className:"cf-warning",role:"status"});
  const modes=[];
  if(item.previs&&item.take&&item.kind!=="video") modes.push(["預演","預演與回片","previs","take"]);
  if(item.post&&(item.take||item.previs)) modes.push([item.take?"原片":"預演","原片與後製",item.take?"take":"previs","post"]);
  if(!modes.length) {
    const key=item.kind==="video"?"take":item.previs?"previs":item.take?"take":"movie";
    if(item[key]) modes.push([key==="take"?"匯入原片":"本機預演","",key,null]);
  }
  let cleanup=()=>{}, pause=()=>{}, currentSource=0;
  const tabButtons=[];
  function monitor(mode) {
    cleanup();
    body.replaceChildren();
    warning.textContent="";
    tabButtons.forEach((b,i)=>b.setAttribute("aria-pressed",String(modes[i]===mode)));
    const [leftName,,leftKey,rightKey]=mode;
    const post=rightKey==="post";
    const view=div(body,"cf-viewport");
    const video=key=>node(view,"video",null,{preload:"auto",playsInline:true,muted:true,src:local(item[key])});
    const a=video(leftKey), b=rightKey?video(rightKey):null, clock=b||a;
    node(view,"span","A　"+leftName,{className:"cf-badge"});
    if(b) {
      node(view,"span",post?"B　後製":"B　模型回片",{className:"cf-badge right"});
      const drag=node(view,"input",null,{type:"range",min:0,max:100,value:50,className:"cf-drag",ariaLabel:"左右拖曳比較兩版"});
      div(view,"cf-wipe");
      drag.oninput=()=>view.style.setProperty("--split",drag.value+"%");
      drag.ondblclick=()=>{drag.value=50;drag.oninput();};
    }
    const bar=div(body,"cf-line cf-transport");
    const play=button(bar,"播放",toggle);
    button(bar,"−1 格",()=>seek(frame-1));
    button(bar,"+1 格",()=>seek(frame+1));
    const scrub=node(bar,"input",null,{type:"range",min:0,max:0,value:0,step:1,className:"cf-scrub",ariaLabel:"影片時間軸"});
    const output=node(bar,"output","讀取中…");
    clock.muted=false;
    const sound=button(bar,"靜音",()=>{
      clock.muted=!clock.muted;
      sound.textContent=clock.muted?"開啟聲音":"靜音";
    });
    if(document.fullscreenEnabled) button(bar,"⛶",()=>document.fullscreenElement?document.exitFullscreen():body.requestFullscreen()).title="全螢幕";
    const line=div(body,"cf-timeline");
    const note=node(body,"small","",{className:"cf-note"});
    let frame=0, ready=false, alive=true, handle=0, cursor=0, original=0, total=1;
    const segments=item.shots.map((s,i)=>{
      const len=Math.max(1,Math.round(s.duration*fps));
      const count=post&&s.postDuration?Math.round(s.postDuration*fps):len;
      const start=cursor, source=original;
      cursor+=count;
      original+=len;
      const title=String(i+1).padStart(2,"0")+"　"+(s.title||s.id);
      const btn=button(line,title,()=>seek(start));
      btn.style.setProperty("--frames",count);
      btn.title=title+" · "+(count/fps).toFixed(2)+" 秒";
      return {start,source,len,count,btn,title};
    });
    const clamp=(n,max)=>Math.max(0,Math.min(n,max-1));
    function draw(n,force) {
      frame=clamp(n,total);
      scrub.value=frame;
      const shot=segments.find(s=>frame<s.start+s.count)||segments.at(-1);
      const localFrame=frame-shot.start, extended=localFrame>=shot.len;
      currentSource=shot.source+clamp(localFrame,shot.len);
      if(b) {
        const expected=Math.min(currentSource/fps,Math.max(0,a.duration-1/fps));
        const drift=Math.abs(a.currentTime-expected);
        if(extended||clock.paused||currentSource/fps>=a.duration) a.pause();
        else if(a.paused) a.play().catch(()=>{});
        if(force||(!a.seeking&&drift>1.5/fps)) a.currentTime=expected;
      }
      output.textContent=(frame/fps).toFixed(2)+" 秒  ·  "+(frame+1)+" / "+total;
      for(const s of segments) {
        s.btn.setAttribute("aria-pressed",String(s===shot));
        s.btn.style.setProperty("--played",Math.min(100,Math.max(0,100*(frame-s.start+1)/s.count))+"%");
      }
      note.textContent=shot.title+"　·　"+fps+" fps"+(b?"　·　拖曳分隔線比較，雙擊復位。聲音來自 B 版。":"")+(extended?"　原片停在本鏡最後一格。":"");
    }
    function tick() {
      if(!alive||clock.paused) return;
      draw(Math.floor(clock.currentTime*fps),false);
      handle=requestAnimationFrame(tick);
    }
    function seek(n) {
      if(!ready) return;
      pause();
      clock.currentTime=clamp(n,total)/fps;
      draw(n,true);
    }
    pause=()=>{
      cancelAnimationFrame(handle);
      clock.pause();
      a.pause();
      play.textContent="播放";
    };
    async function toggle() {
      if(!ready) return;
      if(!clock.paused) return pause();
      if(frame>=total-1) seek(0);
      try {
        await clock.play();
        if(!alive||clock.paused) return;
        play.textContent="暫停";
        tick();
      } catch { if(alive) warning.textContent="影片無法播放。請檢查格式或重新載入。"; }
    }
    clock.onended=()=>{pause(); draw(total-1,true);};
    if(b) {
      clock.onwaiting=()=>a.pause();
      clock.onplaying=()=>draw(Math.floor(clock.currentTime*fps),true);
    }
    function loaded() {
      if(!alive||ready||!Number.isFinite(a.duration)||!Number.isFinite(clock.duration)) return;
      ready=true;
      total=Math.max(1,Math.round(clock.duration*fps));
      scrub.max=total-1;
      view.style.setProperty("--aspect",clock.videoWidth+"/"+clock.videoHeight);
      const mismatch=[];
      if(Math.abs(total-cursor)>1||Math.abs(a.duration*fps-original)>1)
        mismatch.push("影片與分鏡長度不同，請核對切點與片尾。");
      if(b && Math.abs(a.videoWidth/a.videoHeight-b.videoWidth/b.videoHeight)>.01)
        mismatch.push("兩版比例不同，已保留完整畫面。");
      warning.textContent=mismatch.join(" ");
      const at=segments.find(s=>currentSource<s.source+s.len);
      seek(at?at.start+currentSource-at.source:0);
    }
    scrub.oninput=()=>seek(+scrub.value);
    for(const v of new Set([a,clock])) {
      v.onloadedmetadata=loaded;
      v.onerror=()=>{if(alive) warning.textContent="影片讀取失敗，請重新整理或改用 H.264 MP4。";};
    }
    cleanup=()=>{
      alive=false;
      pause();
      for(const v of new Set([a,clock])) {v.removeAttribute("src");v.load();}
    };
  }
  if(modes.length>1) for(const mode of modes)
    tabButtons.push(button(head,mode[1],()=>monitor(mode)));
  if(modes.length) monitor(modes[0]);
  else node(body,"small","先輸出影片，即可逐格審片。");
  const transfer=div(panel,"cf-line cf-transfer");
  const status=node(panel,"p","",{role:"status",className:"cf-warning"});
  async function job(btn,action,body) {
    pause();
    btn.disabled=true;
    status.textContent=action==="pack"?"正在整理已儲存版本的製作包…":"正在本機檢查回片…";
    try {
      const res=await fetch(base+"/"+action,{method:"POST",body,redirect:"error"});
      const data=await res.json();
      if(!res.ok) throw Error(typeof data.detail==="string"?data.detail:"請確認影片長度與格式。");
      if(action==="take") {
        status.textContent="回片已匯入，正在重新載入。";
        location.reload();
      } else {
        status.textContent="";
        link(status,"下載製作包 ↓",data.url).download="production.zip";
      }
    } catch(e) { status.textContent="未完成。"+e.message; }
    finally {btn.disabled=false;}
  }
  if(item.kind!=="video") {
    const pack=button(transfer,"建立乾淨製作包",()=>job(pack,"pack"));
    if(item.previs) {
      const still=link(transfer,"下載本格預演圖",base+"/still?frame=0");
      still.download="frame.png";
      still.onclick=()=>{still.href=base+"/still?frame="+currentSource;};
      const file=node(transfer,"input",null,{type:"file",accept:"video/*",hidden:true});
      const upload=button(transfer,"＋ 匯入模型回片",()=>file.click());
      file.onchange=()=>{
        const selected=file.files[0];
        if(!selected) return;
        file.value="";
        if(selected.size>200000000) {
          status.textContent="請選擇不超過 200 MB 的影片。";
          return;
        }
        if(item.take&&!confirm("將以新回片作為比對來源，確定繼續？")) return;
        const data=new FormData();
        data.append("file",selected);
        job(upload,"take",data);
      };
    }
  }
  if(item.take && item.kind!=="video") {
    const editor=new URL(item.editor,location.href);
    editor.searchParams.set("repair","1");
    link(transfer,"修補原片 ↗",editor.href);
  }
  if(item.post) link(transfer,"下載後製影片 ↓",item.post).download="post.mp4";
  if(item.kind==="video") return;
  node(panel,"small","交付使用已儲存的分鏡。模型回片請選擇相同片長、比例與切點的整支影片（上限 200 MB，"+item.duration+" 秒）。檔案僅傳到本機工作室。",{className:"cf-note"});
  const details=node(panel,"details");
  node(details,"summary","模型費用試算　／　本機製作 $0");
  const calc=div(details,"cf-line cf-price");
  const price=node(node(calc,"label","美元／秒"),"input",null,{type:"number",min:0,value:0,step:"any"});
  const takes=node(node(calc,"label","每鏡生成次數"),"input",null,{type:"number",min:1,value:1,step:1});
  const cost=node(calc,"output");
  const estimate=()=>{
    const value=price.valueAsNumber*takes.valueAsNumber*item.duration;
    cost.textContent=price.validity.valid&&takes.validity.valid&&Number.isFinite(value)?
      "預估 US$ "+value.toFixed(2):"請填寫有效單價和正整數次數";
  };
  calc.oninput=estimate;
  estimate();
  node(details,"small","單價 × 每鏡生成次數 × 全片秒數。此處只試算，不會送出生成請求或扣款。");
};
