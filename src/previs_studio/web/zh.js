// This layer only changes display labels in the library's professional editor.
// It leaves field values, filenames, shot text and serialized project data intact.
(() => {
  if (!location.pathname.startsWith("/studio/")) return;
  document.documentElement.lang="zh-Hant";
  document.title="專業工作室 · Previs Studio";
  const names=new Map(Object.entries({
    "Open Relay":"開啟示範","History":"歷史紀錄","Save":"儲存","Saved":"已儲存","Edited":"已修改",
    "Export ↗":"匯出 ↗","Sequence":"分鏡","＋ Duplicate shot":"＋ 複製分鏡","Preview ↑":"預覽 ↑",
    "Direction":"導演","Repair":"修補","Compare cuts":"比較版本","Single view":"單一畫面",
    "Close ×":"關閉 ×","Undo (⌘Z)":"復原 (⌘Z)","Redo":"重做","Fullscreen":"全螢幕",
    "Previous frame":"前一格","Next frame":"後一格","Play / pause (Space)":"播放或暫停（空白鍵）",
    "Shot":"分鏡","Title":"標題","Length · s":"片長（秒）","Camera":"攝影機","Cut":"版本",
    "Lens · mm":"焦段（毫米）","Yaw · °":"水平角度","Focus blur":"背景模糊","Performance":"表演",
    "Action":"動作","Pause · s":"停頓（秒）","Position":"位置","Visor · all shots":"全片面罩色",
    "Drag horizontally to place the robot. Drag vertically to change yaw.":"水平拖曳調整機器人位置，上下拖曳調整鏡位。",
    "GLB prop · all shots":"全片 GLB 道具","Model exceeds 3 MiB":"模型超過 3 MiB","Remove prop":"移除道具",
    "Move":"運鏡","from · zoom":"起始倍率","to · zoom":"結束倍率","Blocking":"走位","Color":"顏色",
    "Drag on the frame to shift the selected object’s motion path.":"拖曳畫面即可移動所選物件的路徑。",
    "Audio · shot mix":"本鏡音訊","Start · s":"起始秒數","Gain":"增益","Remove audio":"移除音訊",
    "Director HUD":"導演資訊","On":"開","Off":"關","Source":"影片來源","Use previs":"使用預演影片",
    "Drag a rectangle on the source. Run Post in Export to inspect the result.":"拖曳畫出修補範圍。點「匯出」再選「執行後製」查看效果。",
    "＋ Track amber recolor":"＋ 追蹤改為琥珀色","＋ Track text patch":"＋ 追蹤替換文字","＋ Track glow":"＋ 追蹤光暈",
    "Enabled":"啟用","Yes":"是","No":"否","Text":"文字","Replace region":"替換選區","Remove edit":"移除修改",
    "Advanced · project.yaml":"進階設定 · project.yaml","Validate & apply to draft":"驗證並套用至草稿",
    "Valid project":"專案驗證通過","Preparing a local proposal…":"正在本機準備提案…",
    "Shot changed. Preview again.":"分鏡已變動，請重新預覽。","Shot changed. Import again.":"分鏡已變動，請重新匯入。",
    "Review the selected adjustments before applying.":"套用前請確認勾選的調整。",
    "Original":"原始版本","Proposed":"修改提案","Apply to draft":"套用至草稿",
    "Save cancelled":"已取消儲存","File changed on disk. Copy your YAML before reloading.":"檔案已由其他程式修改。請先複製 YAML 再重新整理。",
    "Saved project.yaml":"專案已儲存","Saving project.yaml":"正在儲存專案","Export · local render":"匯出 · 本機製作",
    "Each job saves the current project.yaml first. No paid generation.":"每次執行前會先儲存目前專案。全程在本機製作。",
    "Render previs":"輸出預演影片","Build production pack":"建立製作包","Run post":"執行後製","Saving…":"儲存中…",
    "Download production pack ↓":"下載製作包 ↓","Download previs.mp4":"下載預演影片","Download post.mp4":"下載後製影片",
    "Review last previs on disk":"播放上次預演","Review last post on disk":"播放上次後製影片",
    "Draft monitor · Space to play · Export for full playback with audio":"按空白鍵預覽。匯出後可播放完整有聲影片。",
    "Saved versions":"歷史版本","Restore to the draft, then Save to keep it.":"先還原到草稿，再按儲存保留版本。",
    "No earlier versions.":"還沒有歷史版本。","Complete":"完成",
    "Relay draft · Save or Export replaces the open project. Undo to return.":"示範草稿 · 儲存或匯出將取代目前專案，按復原可返回。",
    "lonely":"孤獨","warm":"溫暖","tense":"緊張","Use lonely":"採用孤獨版","Use warm":"採用溫暖版","Use tense":"採用緊張版",
    "walk":"步行","look":"觀察","repair":"修理","hold":"停留","static":"固定","pan":"平移","zoom":"變焦","orbit":"環繞",
    "recolor_mask":"選區調色","patch_text":"替換文字","tracked_overlay":"追蹤疊圖","extend_shot":"延長鏡頭",
    "hsv_low":"HSV 下限","hsv_high":"HSV 上限","target_hsv":"目標 HSV",
    "enter":"登場","search":"尋找","discover":"發現","celebrate":"歡慶","rest":"休息",
    "Caption":"台詞","Subtitles":"字幕","Mood":"氣氛","Zoom":"遠近","Story":"故事"
  }));
  function translate(node) {
    if(node.nodeType===Node.TEXT_NODE) {
      const parent=node.parentElement;
      if (!parent || parent.closest("textarea,script,style,#title,#shotName,#shot,#shots,#timeline,#beats")) return;
      const text=node.data.trim();
      if (!text) return;
      let result=names.get(text);
      if (!result && text.endsWith("…") && names.has(text.slice(0,-1))) result=names.get(text.slice(0,-1))+"…";
      if (!result) result=text.replace(/^Director · /,"導演 · ").replace(/^Region · /,"範圍 · ")
        .replace(/^Complete · /,"完成 · ").replace(/^Review edits · /,"請確認修改 · ")
        .replace(/^Focus blur /,"背景模糊 ").replace(/^Visual review required · automated checks /,"需要人工檢查 · 自動檢查結果 ");
      if(result!==text) node.data=node.data.replace(text,result);
      return;
    }
    if(node.nodeType!==Node.ELEMENT_NODE) return;
    if(names.has(node.title)) node.title=names.get(node.title);
    for (const child of node.childNodes) translate(child);
  }
  const input=document.getElementById("text");
  if(input) input.placeholder="45毫米、猶豫半秒，或 ai: 保持鏡位，讓角色再等一下";
  translate(document.body);
  new MutationObserver(records=>{
    for(const entry of records) {
      if(entry.type==="characterData") translate(entry.target);
      else for(const node of entry.addedNodes) translate(node);
    }
  }).observe(document.body,{childList:true,subtree:true,characterData:true});
})();
