"use strict";
const $ = (id) => document.getElementById(id);
function element(parent, tag, text, props = {}) {
  const el = document.createElement(tag);
  el.textContent = text;
  Object.assign(el, props);
  parent.append(el);
  return el;
}
const button = (parent, text, onclick, active = false) =>
  element(parent, "button", text, {
    onclick,
    className: active ? "active" : "",
  });
const cuts = ["lonely", "tense", "warm"];
let project,
  index = 0,
  frame = 0,
  playing = false,
  compare = false,
  repair = false,
  selected = 0,
  revision = 0;
let history = [],
  future = [],
  saved = "",
  yaml = "",
  original = "",
  pendingDemo = false;
const shot = () => project.shots[index],
  fps = () => project.output.fps;
const size = (s) => Math.max(1, Math.round(s.duration * fps()));
const offset = (i) =>
  project.shots.slice(0, i).reduce((n, s) => n + size(s), 0);
const clamp = (v, a, b) => Math.max(a, Math.min(v, b));
function status(text, error = false) {
  $("status").textContent = text;
  $("status").className = error ? "error" : "";
  if ($("sheet").open) $("notice").textContent = error ? text : "";
}
window.addEventListener("unhandledrejection", (e) => {
  stop();
  status(e.reason.message, true);
});
async function request(path, body, method = "POST") {
  if (path === "frame") {
    const project = body.project;
    const shots = project.shots.map(({audio, ...s}, i) =>
      i === body.index ? s : {id:s.id,duration:s.duration});
    body = {...body, project:{...project, shots}};
  }
  const options =
    body instanceof FormData
      ? { method, body }
      : body
        ? {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }
        : {};
  const r = await fetch("api/" + path, options);
  if (!r.ok) {
    const data = await r.json();
    throw Error(
      data.errors?.map((e) => e.path + " " + e.message).join(" · ") ||
        JSON.stringify(data.detail || data.title),
    );
  }
  return path === "frame" ? r.blob() : r.json();
}
function snapshot() {
  return { project: structuredClone(project), index, frame, yaml, pendingDemo };
}
function commit(fn) {
  stop();
  const before = snapshot();
  fn();
  history.push(before);
  if (history.length > 80) history.shift();
  future = [];
  yaml = "";
  refresh();
}
function restore(from, to) {
  if (!from.length) return;
  stop();
  to.push(snapshot());
  const item = from.pop();
  ({ project, index, frame, yaml, pendingDemo } = item);
  compare = false;
  refresh();
}
$("undo").onclick = () => restore(history, future);
$("redo").onclick = () => restore(future, history);
function dirty() {
  return JSON.stringify(project) !== saved || (yaml && yaml !== original);
}
function updateState() {
  $("state").textContent = dirty() ? "Edited" : "Saved";
  $("undo").disabled = !history.length;
  $("redo").disabled = !future.length;
}
window.onbeforeunload = (e) => {
  if (project && dirty()) {
    e.preventDefault();
    e.returnValue = true;
  }
};
function stop() {
  playing = false;
  $("play").textContent = "▶";
}
function jump(n) {
  frame = clamp(n, 0, offset(project.shots.length) - 1);
  let next = 0;
  while (frame >= offset(next + 1)) next++;
  if (next !== index) {
    index = next;
    selected = 0;
    layout();
  }
  return paint();
}
function selectShot(i) {
  stop();
  jump(offset(i));
}
function refresh() {
  revision++;
  updateState();
  $("title").textContent = project.project.title;
  $("count").textContent = project.shots.length;
  $("spec").textContent =
    project.output.width +
    " × " +
    project.output.height +
    "   /   " +
    fps() +
    " FPS";
  $("shots").replaceChildren();
  $("timeline").replaceChildren();
  project.shots.forEach((s, i) => {
    const b = button($("shots"), "", () => selectShot(i));
    const img = element(b, "img", "", { alt: s.title || s.id });
    element(b, "small", s.duration + "s");
    element(b, "span", s.id + "  " + (s.title || ""));
    thumbnail(img, i, revision);
    const clip = button($("timeline"), s.id, () => selectShot(i));
    clip.style.flex = size(s) + " 0 0";
    element(clip, "em", "");
  });
  $("seek").max = offset(project.shots.length) - 1;
  $("length").textContent =
    (offset(project.shots.length) / fps()).toFixed(1) + "s";
  frame = clamp(frame, offset(index), offset(index + 1) - 1);
  layout();
  paint();
}
let queue = Promise.resolve();
function thumbnail(img, i, rev) {
  queue = queue
    .then(async () => {
      if (rev !== revision) return;
      const blob = await request("frame", {
        project,
        index: i,
        t: project.shots[i].duration * 0.55,
      });
      if (rev !== revision) return;
      const url = URL.createObjectURL(blob);
      img.onload = () => URL.revokeObjectURL(url);
      img.src = url;
    })
    .catch((e) => status(e.message, true));
}
function layout() {
  roi = null;
  $("shot").textContent = shot().id;
  $("shotName").textContent = shot().title || shot().prompt || "";
  for (const list of ["shots", "timeline"])
    Array.from($(list).children).forEach((b, i) =>
      b.classList.toggle("active", i === index),
    );
  $("beats").replaceChildren();
  for (const beat of shot().beats || [])
    button($("beats"), beat.label + " · " + beat.t + "s", () => {
      stop();
      jump(
        Math.min(
          offset(index + 1) - 1,
          offset(index) + Math.round(beat.t * fps()),
        ),
      );
    });
  $("compare").disabled = repair || !(shot().stage || shot().story);
  $("compare").textContent = compare ? "Single view" : "Compare cuts";
  $("screens").replaceChildren();
  $("screens").className = compare && (shot().stage || shot().story) ? "multi" : "";
  for (const cut of compare && (shot().stage || shot().story) ? cuts : [null]) {
    const fig = element($("screens"), "figure", "");
    const canvas = element(fig, "canvas", "");
    if (cut)
      button(
        fig,
        "Use " + cut,
        () => {
          compare = false;
          commit(() => shot().story ? shot().story.mood = cut : shot().stage.cut = cut);
        },
        (shot().story?.mood ?? shot().stage?.cut) === cut,
      );
    else draggable(canvas);
  }
  inspector();
}
let ticket = 0;
async function paint() {
  const current = ++ticket;
  $("seek").value = frame;
  $("clock").textContent = (frame / fps()).toFixed(2) + "s";
  Array.from($("timeline").children).forEach((clip, i) => {
    clip.lastChild.hidden = i !== index;
    clip.lastChild.style.left =
      (100 * (frame - offset(i))) / size(shot()) + "%";
  });
  const t = (frame - offset(index)) / fps();
  const canvases = Array.from($("screens").querySelectorAll("canvas"));
  const images = await Promise.all(
    canvases.map(async (_, i) => {
      const draft = structuredClone(project);
      if (canvases.length === 3) {
        const s = draft.shots[index];
        if (s.story) s.story.mood = cuts[i];
        else s.stage.cut = cuts[i];
      }
      return createImageBitmap(
        await request("frame", { project: draft, index, t, repair }),
      );
    }),
  );
  images.forEach((img, i) => {
    const c = canvases[i];
    if (ticket === current) {
      c.width = img.width;
      c.height = img.height;
      c.getContext("2d").drawImage(img, 0, 0);
    }
    img.close();
  });
}
$("seek").oninput = (e) => {
  stop();
  jump(+e.target.value);
};
$("back").onclick = () => {
  stop();
  jump(frame - 1);
};
$("forward").onclick = () => {
  stop();
  jump(frame + 1);
};
$("play").onclick = async () => {
  if (playing) return stop();
  playing = true;
  $("play").textContent = "Ⅱ";
  const last = offset(project.shots.length) - 1;
  const first = frame >= last ? 0 : frame,
    start = performance.now();
  while (playing) {
    const n = Math.min(
      last,
      first + Math.floor(((performance.now() - start) * fps()) / 1000),
    );
    await jump(n);
    if (n === last) {
      stop();
      break;
    }
    await new Promise(requestAnimationFrame);
  }
};
$("compare").onclick = () => {
  compare = !compare;
  layout();
  paint();
};
$("full").onclick = () => $("viewer").requestFullscreen();
document.onkeydown = (e) => {
  if ($("sheet").open || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    $(e.shiftKey ? "redo" : "undo").click();
  }
  if (e.code === "Space" && e.target.tagName !== "BUTTON") {
    e.preventDefault();
    $("play").click();
  }
};
$("duplicate").onclick = () =>
  commit(() => {
    const copy = structuredClone(shot());
    copy.id = "S" + Date.now();
    project.shots.splice(++index, 0, copy);
    frame = offset(index);
  });
const objects = () => [...(shot().actors || []), ...(shot().props || [])];
function syncContact(s) {
  if (!s.stage || (s.stage.action ?? "repair") !== "repair") return;
  for (const b of s.beats || [])
    if (b.label.toLowerCase() === "contact")
      b.t =
        s.duration * 0.45 + Math.min(s.duration * 0.25, s.stage.pause ?? 0.5);
}
function inspector() {
  const el = $("inspector"),
    s = shot();
  el.replaceChildren();
  $("repair").classList.toggle("active", repair);
  $("direct").classList.toggle("active", !repair);
  function field(title, value, fn, options = {}) {
    const label = element(el, "label", title);
    const input = element(
      label,
      Array.isArray(options) ? "select" : "input",
      "",
      Array.isArray(options) ? {} : options,
    );
    if (Array.isArray(options))
      for (const v of options) element(input, "option", v, { value: v });
    input.value = value;
    if (input.type === "range")
      input.oninput = () =>
        (label.firstChild.textContent = title + " " + input.value);
    input.onchange = () => {
      if (!input.checkValidity() || !input.value) {
        input.reportValidity();
        return;
      }
      commit(() =>
        fn(
          ["number", "range"].includes(input.type) ? +input.value : input.value,
        ),
      );
    };
  }
  const number = (name, v, fn, min, max, step = 0.01) =>
    field(name, v, fn, { type: "number", min, max, step });
  if (repair) return repairPanel(el, field);
  element(el, "h2", "Shot");
  field("Title", s.title || s.id, (v) => (s.title = v));
  number(
    "Length · s",
    s.duration,
    (v) => {
      const ratio = v / s.duration;
      for (const item of [s, ...(s.actors || []), ...(s.props || [])])
        for (const point of [...(item.beats || []), ...(item.keyframes || [])])
          point.t *= ratio;
      s.duration = v;
      syncContact(s);
    },
    0.01,
    120,
  );
  if (s.story) {
    const a = s.story;
    element(el, "h2", "Story");
    field("Mood", a.mood, v => a.mood=v, cuts);
    number("Zoom", a.zoom ?? 1, v => a.zoom=v, .6, 1.6);
    if (!a.image) {
      field("Action", a.action, v => a.action=v, ["enter","search","discover","celebrate","rest"]);
      field("Color", a.color, v => a.color=v, {type:"color"});
    }
    number("Position", a.x ?? 0, v => a.x=v, -.3, .3);
    field("Subtitles", a.subtitles ? "On":"Off", v => a.subtitles=v==="On", ["On","Off"]);
    element(el,"p",a.caption);
    $("text").placeholder="試試「拉近一點，溫暖」或 ai: 讓氣氛更安靜";
  } else if (s.stage) {
    const a = s.stage;
    element(el, "h2", "Camera");
    field("Cut", a.cut || "warm", (v) => (a.cut = v), cuts);
    number("Lens · mm", a.lens ?? 50, (v) => (a.lens = v), 24, 85, 1);
    number("Yaw · °", a.yaw ?? 0, (v) => (a.yaw = v), -30, 30);
    field("Focus blur", a.focus ?? 0, (v) => (a.focus = v), {
      type: "range",
      min: 0,
      max: 1,
      step: 0.01,
    });
    element(el, "h2", "Performance");
    field("Action", a.action || "repair", (v) => (a.action = v), [
      "walk",
      "look",
      "repair",
      "hold",
    ]);
    if ((a.action ?? "repair") === "repair")
      number(
        "Pause · s",
        a.pause ?? 0.5,
        (v) => {
          a.pause = v;
          syncContact(s);
        },
        0,
        3,
      );
    number("Position", a.x ?? 0, (v) => (a.x = v), -0.1, 0.2);
    field(
      "Visor · all shots",
      project.assets?.visor || "#00e5ff",
      (v) => ((project.assets ??= {}).visor = v),
      { type: "color" },
    );
    element(
      el,
      "p",
      "Drag horizontally to place the robot. Drag vertically to change yaw.",
    );
    element(el, "h2", "GLB prop · all shots");
    const file = element(el, "input", "", {
      type: "file",
      accept: ".glb,.vrm",
    });
    file.style.width = "100%";
    file.onchange = () => {
      const model = file.files[0];
      if (!model) return;
      if (model.size > 3145728) return status("Model exceeds 3 MiB", true);
      const reader = new FileReader();
      reader.onload = async () => {
        const draft = structuredClone(project),
          rev = revision;
        (draft.assets ??= {}).model = reader.result.split(",")[1];
        await request("frame", { project: draft, index, t: 0 });
        if (revision === rev) commit(() => (project = draft));
      };
      reader.readAsDataURL(model);
    };
    if (project.assets?.model)
      button(el, "Remove prop", () =>
        commit(() => delete project.assets.model),
      );
  } else {
    element(el, "h2", "Camera");
    field(
      "Move",
      s.camera?.move || "static",
      (v) => ((s.camera ??= {}).move = v),
      ["static", "pan", "zoom", "orbit"],
    );
    for (const key of ["from", "to"])
      number(
        key + " · zoom",
        s.camera?.[key]?.zoom ?? 1,
        (v) => (((s.camera ??= { move: "zoom" })[key] ??= {}).zoom = v),
        0.01,
        10,
      );
    element(el, "h2", "Blocking");
    const items = objects();
    if (selected >= items.length) selected = 0;
    items.forEach((obj, i) =>
      button(
        el,
        obj.label || obj.id,
        () => {
          selected = i;
          inspector();
        },
        selected === i,
      ),
    );
    const obj = items[selected];
    if (obj) {
      field("Color", obj.color || "#ffffff", (v) => (obj.color = v), {
        type: "color",
      });
      element(
        el,
        "p",
        "Drag on the frame to shift the selected object’s motion path.",
      );
    }
  }
  element(el, "h2", "Audio · shot mix");
  const audio = element(el, "input", "", {type: "file", accept: "audio/*"});
  audio.style.width = "100%";
  audio.onchange = async () => {
    const rev = revision, file = audio.files[0];
    if (!file) return;
    const ctx = new OfflineAudioContext(1, 1, 24000);
    const data = await ctx.decodeAudioData(await file.arrayBuffer());
    const samples = new Int16Array(Math.min(data.length, Math.round(24000*s.duration)));
    for (let i=0; i<data.numberOfChannels; i++) {
      const channel = data.getChannelData(i);
      for (let j=0; j<samples.length; j++)
        samples[j] += clamp(channel[j], -1, 1)*32766/data.numberOfChannels;
    }
    let binary = "";
    const bytes = new Uint8Array(samples.buffer);
    for (let j=0; j<bytes.length; j+=8192)
      binary += String.fromCharCode(...bytes.subarray(j, j+8192));
    if (rev !== revision || s !== shot()) return status("Shot changed. Import again.", true);
    commit(() => (s.audio ??= []).push({label:file.name, pcm:btoa(binary), gain:0.8, start:0}));
  };
  for (const track of s.audio || []) {
    element(el, "p", track.label);
    number("Start · s", track.start, v => track.start=v, 0, s.duration);
    number("Gain", track.gain, v => track.gain=v, 0, 2);
    button(el, "Remove audio", () => commit(() => s.audio.splice(s.audio.indexOf(track),1)));
  }
  field(
    "Director HUD",
    project.output.director_hud === false ? "Off" : "On",
    (v) => (project.output.director_hud = v === "On"),
    ["On", "Off"],
  );
}
$("direct").onclick = () => {
  repair = false;
  layout();
  paint();
};
$("repair").onclick = () => {
  repair = true;
  compare = false;
  layout();
  paint();
};
let roi = null;
function draggable(c) {
  c.onpointerdown = (e) => {
    stop();
    const rect = c.getBoundingClientRect();
    const scale = Math.min(rect.width / c.width, rect.height / c.height);
    const point = (ev) => [
      clamp(
        0.5 + (ev.clientX - rect.left - rect.width / 2) / (scale * c.width),
        0,
        1,
      ),
      clamp(
        0.5 + (ev.clientY - rect.top - rect.height / 2) / (scale * c.height),
        0,
        1,
      ),
    ];
    const [x, y] = point(e);
    const ctx = c.getContext("2d");
    const still = ctx.getImageData(0, 0, c.width, c.height);
    c.setPointerCapture(e.pointerId);
    c.onpointermove = (ev) => {
      const [u, v] = point(ev);
      ctx.putImageData(still, 0, 0);
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#c7f474";
      ctx.beginPath();
      if (repair)
        ctx.rect(
          x * c.width,
          y * c.height,
          (u - x) * c.width,
          (v - y) * c.height,
        );
      else {
        ctx.moveTo(x * c.width, y * c.height);
        ctx.lineTo(u * c.width, v * c.height);
      }
      ctx.stroke();
    };
    c.onpointerup = (ev) => {
      c.onpointermove = null;
      const [u, v] = point(ev);
      if (repair) {
        if (Math.abs(x - u) < 0.01 || Math.abs(y - v) < 0.01) return;
        roi = [
          Math.min(x, u),
          Math.min(y, v),
          Math.abs(x - u),
          Math.abs(y - v),
        ];
        inspector();
        return;
      }
      const s = shot(),
        obj = objects()[selected];
      if (s.story) commit(() => s.story.x = +clamp((s.story.x||0)+(u-x),-.3,.3).toFixed(2));
      else if (s.stage)
        commit(() => {
          s.stage.x = +clamp(
            (s.stage.x || 0) + (u - x) * 0.5,
            -0.1,
            0.2,
          ).toFixed(2);
          s.stage.yaw = Math.round(
            clamp((s.stage.yaw || 0) + (y - v) * 60, -30, 30),
          );
        });
      else if (obj?.keyframes)
        commit(() => {
          for (const k of obj.keyframes) {
            k.x = +clamp((k.x ?? 0.5) + u - x, 0, 1).toFixed(3);
            k.y = +clamp((k.y ?? 0.5) + v - y, 0, 1).toFixed(3);
          }
        });
    };
  };
}
function regionCenter([x,y,w,h]) {
  return [x+w/2,y+h/2];
}
function repairPanel(el, field) {
  element(el, "h2", "Source");
  element(el, "p", project.post?.source || "previs");
  const input = element(el, "input", "", { type: "file", accept: "video/*" });
  input.style.width = "100%";
  input.onchange = async () => {
    const data = new FormData();
    data.append("file", input.files[0]);
    const { source } = await request("import", data);
    commit(() => ((project.post ??= { ops: [] }).source = source));
  };
  button(el, "Use previs", () =>
    commit(() => ((project.post ??= { ops: [] }).source = "previs")),
  );
  element(
    el,
    "p",
    "Drag a rectangle on the source. Run Post in Export to inspect the result.",
  );
  if (roi) {
    element(
      el,
      "h2",
      "Region · " + roi.map((v) => Math.round(v * 100)).join(" / ") + " %",
    );
    const add = (op) =>
      commit(() => {
        const post = (project.post ??= { source: "previs" });
        (post.ops ??= []).push({
          ...op,
          roi,
          id: "edit-" + Date.now(),
          shot: shot().id,
        });
        roi = null;
      });
    button(el, "＋ Track amber recolor", () =>
      add({
        type: "recolor_mask",
        track: true,
        hsv_low: [75, 60, 50],
        hsv_high: [110, 255, 255],
        target_hsv: [18, 200, 255],
      }),
    );
    button(el, "＋ Track text patch", () =>
      add({ type: "patch_text", track: true, text: "RELAY" }),
    );
    button(el, "＋ 旋轉傳送門", () =>
      add({type:"tracked_overlay", mode:"keyframed", overlay:"portal"}));
    button(el, "＋ 橘色轉藍色", () =>
      add({type:"recolor_mask", hsv_low:[4,80,60], hsv_high:[28,255,255], target_hsv:[108,215,255]}));
    button(el, "＋ 尾格延長並發射光束", () =>
      add({type:"extend_shot", mode:"hold", seconds:2, overlay:"beams", origins:[regionCenter(roi)]}));
    button(el, "＋ Track glow", () =>
      add({ type: "tracked_overlay", mode: "template", overlay: "glow" }),
    );
  }
  for (const op of project.post?.ops || []) {
    if ((op.shot || project.shots.at(-1).id) !== shot().id) continue;
    element(el, "h2", op.type);
    field(
      "Enabled",
      op.enabled === false ? "No" : "Yes",
      (v) => (op.enabled = v === "Yes"),
      ["Yes", "No"],
    );
    if (op.type === "patch_text") field("Text", op.text, (v) => (op.text = v));
    if (op.type === "recolor_mask")
      for (const k of ["hsv_low", "hsv_high", "target_hsv"])
        field(k, op[k].join(","), (v) => (op[k] = v.split(",").map(Number)), {
          pattern: "[0-9]{1,3},[0-9]{1,3},[0-9]{1,3}",
        });
    if (op.type === "recolor_mask") {
      if (roi) button(el, "保護此區", () => commit(() => {
        (op.exclude ??= []).push(roi);
        roi = null;
      }));
      if (op.exclude?.length) button(el, "清除保護區（"+op.exclude.length+"）", () =>
        commit(() => {op.exclude = [];}));
    }
    if (op.overlay === "beams") {
      field("延長秒數",op.seconds,v=>op.seconds=Number(v),{type:"number",min:0.1,max:30,step:0.1});
      if (roi) button(el, "新增光束起點", () => commit(() => {
        (op.origins ??= []).push(regionCenter(roi));
        roi = null;
      }));
    }
    if (roi && op.roi && op.type !== "extend_shot")
      button(el, "Replace region", () =>
        commit(() => {
          op.roi = roi;
          roi = null;
        }),
      );
    button(el, "Remove edit", () =>
      commit(() => project.post.ops.splice(project.post.ops.indexOf(op), 1)),
    );
  }
}
function dialog(title) {
  stop();
  $("heading").textContent = title;
  $("notice").textContent = "";
  $("content").replaceChildren();
  $("sheet").showModal();
  return $("content");
}
$("close").onclick = () => $("sheet").close();
$("sheet").onclose = () => $("content").replaceChildren();
async function source() {
  return yaml || (await request("dump", { project })).yaml;
}
function editSource(text) {
  const el = dialog("Advanced · project.yaml");
  const area = element(el, "textarea", "", { value: text, spellcheck: false });
  button(el, "Validate & apply to draft", async () => {
    const data = await request("parse", { yaml: area.value });
    if (project)
      commit(() => {
        project = data.project;
        frame = index = 0;
      });
    else {
      project = data.project;
      refresh();
    }
    yaml = area.value;
    updateState();
    $("sheet").close();
    status(data.continuity?.join(" · ") || "Valid project");
  });
}
$("advanced").onclick = async () => editSource(await source());
$("demo").onclick = async () => {
  const relay = await request("relay");
  commit(() => {
    project = relay;
    pendingDemo = true;
    index = 0;
    frame = Math.floor(size(shot()) * 0.55);
  });
  status(
    "Relay draft · Save or Export replaces the open project. Undo to return.",
  );
};
$("command").onsubmit = async (e) => {
  e.preventDefault();
  stop();
  const rev = revision,
    i = index;
  status("Preparing a local proposal…");
  const draft = await request("direct", {
    project,
    index,
    text: $("text").value,
  });
  if (rev !== revision || i !== index)
    return status("Shot changed. Preview again.", true);
  status("Review the selected adjustments before applying.");
  const el = dialog("Director · " + shot().id);
  const checks = draft.changes.map((change) => {
    const label = element(el, "label", "");
    const check = element(label, "input", "", {type: "checkbox", checked: true});
    element(label, "span", change);
    return check;
  });
  const proposed = () => {
    const updated = structuredClone(project);
    const source = draft.project.shots[i], target = updated.shots[i];
    checks.forEach((check, n) => {
      if (!check.checked) return;
      const key = draft.fields[n];
      if (key === "duration") {
        for (const prop of ["duration","beats","actors","props"])
          if (prop in source) target[prop] = structuredClone(source[prop]);
      } else if (target.story) target.story[key] = source.story[key];
      else target.stage[key] = source.stage[key];
    });
    syncContact(target);
    return updated;
  };
  const previews = element(el, "div", "", { className: "row" });
  for (const [label, p] of [
    ["Original", project],
    ["Proposed", draft.project],
  ]) {
    const fig = element(previews, "figure", "");
    const t = Math.min((frame - offset(i)) / fps(), p.shots[i].duration);
    const blob = await request("frame", { project: p, index: i, t });
    const url = URL.createObjectURL(blob);
    const img = element(fig, "img", "", { src: url, alt: label });
    img.onload = () => URL.revokeObjectURL(url);
    img.style.width = "100%";
    element(fig, "span", label);
  }
  let requestID = 0;
  for (const check of checks) check.onchange = async () => {
    const n = ++requestID;
    const p = proposed();
    const t = Math.min((frame - offset(i)) / fps(), p.shots[i].duration);
    const blob = await request("frame", {project:p, index:i, t});
    if (requestID !== n) return;
    const img = previews.querySelector("figure:last-child img");
    const url = URL.createObjectURL(blob);
    img.onload = () => URL.revokeObjectURL(url);
    img.src = url;
  };
  button(el, "Apply to draft", () => {
    commit(() => (project = proposed()));
    $("sheet").close();
    $("text").value = "";
  });
};
async function save() {
  if (
    pendingDemo &&
    !confirm("Replace the open project.yaml with this Relay draft?")
  )
    throw Error("Save cancelled");
  const text = await source();
  const latest = await request("project");
  if (latest.yaml !== original)
    throw Error("File changed on disk. Copy your YAML before reloading.");
  const check = await request("parse", { yaml: text });
  await request("project", { yaml: text }, "PUT");
  pendingDemo = false;
  original = yaml = text;
  saved = JSON.stringify(project);
  updateState();
  status(check.continuity?.join(" · ") || "Saved project.yaml");
  return check.continuity || [];
}
$("save").onclick = async () => {
  const el = dialog("Saving project.yaml");
  try {
    await save();
    $("sheet").close();
  } catch (e) {
    status(e.message, true);
  }
};
function watch(el, key) {
  element(el, "video", "", {
    src: "media/" + key + ".mp4?t=" + Date.now(),
    controls: true,
  });
  element(el, "a", "Download " + key + ".mp4", {
    href: "media/" + key + ".mp4",
    download: key + ".mp4",
  });
}
$("export").onclick = async () => {
  const el = dialog("Export · local render");
  element(
    el,
    "p",
    "Each job saves the current project.yaml first. No paid generation.",
  );
  for (const [label, path] of [
    ["Render previs", "previs"],
    ["Build production pack", "pack"],
    ["Run post", "post"],
  ]) {
    button(el, label, async () => {
      $("close").disabled = true;
      $("sheet").oncancel = (e) => e.preventDefault();
      el.querySelectorAll("button").forEach((b) => (b.disabled = true));
      const info = element(el, "p", "Saving…");
      try {
        const warnings = await save();
        info.textContent = label + "…";
        const result = await request(path, {});
        info.textContent = ["Complete", ...warnings].join(" · ");
        if (path === "pack") {
          element(el, "a", "Download production pack ↓", {
            href: "api/download",
            download: "pack.zip",
          });
        } else {
          if (path === "post") {
            element(
              el,
              "p",
              "Visual review required · automated checks " + result.self_check,
            );
            if (result.content_warnings?.length)
              element(
                el,
                "p",
                "Review edits · " + result.content_warnings.join(", "),
              );
            for (const shot of result.shots || [])
              if (shot.comparison) {
                const img = element(el, "img", "", {
                  src:
                    "media/post_keyframes/" +
                    encodeURIComponent(shot.id) +
                    ".compare.png?t=" +
                    Date.now(),
                  alt: shot.id + " comparison",
                });
                img.style.width = "100%";
              }
            for (const op of result.ops)
              element(
                el,
                "p",
                [op.id, op.self_check, ...(op.review_reasons || [])].join(
                  " · ",
                ),
              );
          }
          watch(el, path);
        }
      } catch (e) {
        info.textContent = e.message;
      } finally {
        el.querySelectorAll("button").forEach((b) => (b.disabled = false));
        $("close").disabled = false;
        $("sheet").oncancel = null;
      }
    });
  }
  const data = await request("status");
  function appendCell(tr, value) {
    element(tr, "td", String(value));
  }
  const table = element(el, "table", "");
  for (const row of data.costs?.providers || []) {
    const tr = element(table, "tr", "");
    for (const val of [
      row.name,
      row.billed_seconds + " s",
      "$" + row.estimated_usd + " (on disk)",
    ])
      appendCell(tr, val);
  }
  for (const key of ["previs", "post"])
    if (data[key + "_mp4"])
      button(el, "Review last " + key + " on disk", () => watch(el, key));
};
async function init() {
  const data = await request("project");
  original = yaml = data.yaml;
  if (data.error) return editSource(yaml);
  const parsed = await request("parse", { yaml });
  project = parsed.project;
  saved = JSON.stringify(project);
  if (location.pathname.startsWith("/studio/")) {
    const id = location.pathname.split("/")[2];
    $("demo").textContent = "返回作品";
    $("demo").onclick = () => location.assign("/?film=" + id);
    if (new URLSearchParams(location.search).has("repair")) repair=true;
  }
  refresh();
  status(
    parsed.continuity?.join(" · ") ||
      "Draft monitor · Space to play · Export for full playback with audio",
  );
}
init();

$("versions").onclick = async () => {
  const el = dialog("Saved versions");
  const { versions } = await request("history");
  element(
    el,
    "p",
    versions.length
      ? "Restore to the draft, then Save to keep it."
      : "No earlier versions.",
  );
  for (const version of versions)
    button(el, version.id, async () => {
      const { project: restored } = await request("parse", {
        yaml: version.yaml,
      });
      commit(() => {
        project = restored;
        index = frame = 0;
        pendingDemo = false;
      });
      yaml = version.yaml;
      updateState();
      $("sheet").close();
    });
};
