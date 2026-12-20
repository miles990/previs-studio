const yamlEl = document.getElementById("yaml");
const errorsEl = document.getElementById("errors");
const validateStatus = document.getElementById("validate-status");
const schemaPill = document.getElementById("schema-pill");
const jobStatus = document.getElementById("job-status");
const badgesEl = document.getElementById("badges");
const selfCheck = document.getElementById("self-check");
const costBody = document.querySelector("#cost-table tbody");

let validateTimer = null;

function showOnboarding() {
  const overlay = document.getElementById("onboard");
  if (!localStorage.getItem("previs-studio-onboarded")) {
    overlay.hidden = false;
  }
  document.getElementById("onboard-dismiss").onclick = () => {
    localStorage.setItem("previs-studio-onboarded", "1");
    overlay.hidden = true;
  };
}

async function api(path, options) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { detail: text }; }
  if (!response.ok) {
    const err = new Error(data.detail || data.title || response.statusText);
    err.payload = data;
    throw err;
  }
  return data;
}

function setBusy(busy, label) {
  for (const id of ["btn-previs", "btn-pack", "btn-post", "btn-save", "btn-validate"]) {
    document.getElementById(id).disabled = busy;
  }
  if (label) jobStatus.textContent = label;
}

function renderErrors(payload) {
  const errors = payload?.errors || [];
  if (!errors.length && payload?.detail) {
    errorsEl.hidden = false;
    errorsEl.textContent = payload.detail;
    return;
  }
  if (!errors.length) {
    errorsEl.hidden = true;
    errorsEl.textContent = "";
    return;
  }
  errorsEl.hidden = false;
  errorsEl.textContent = errors.map((e) => `${e.path}: ${e.message}`).join("\n");
}

function appendCell(rowEl, value) {
  const td = document.createElement("td");
  td.textContent = value == null ? "" : String(value);
  rowEl.appendChild(td);
}

function renderCosts(costs) {
  costBody.replaceChildren();
  if (!costs?.providers) return;
  for (const row of costs.providers) {
    const tr = document.createElement("tr");
    appendCell(tr, row.name);
    appendCell(tr, row.usd_per_second);
    appendCell(tr, row.takes_per_shot);
    appendCell(tr, row.billed_seconds);
    appendCell(tr, `$${Number(row.estimated_usd).toFixed(4)}`);
    costBody.appendChild(tr);
  }
}

function mediaUrl(absPath) {
  if (!absPath) return "";
  const normalized = String(absPath).replaceAll("\\", "/");
  const idx = normalized.lastIndexOf("/output/");
  const rel = idx >= 0 ? normalized.slice(idx + "/output/".length) : normalized.split("/").pop();
  return `/media/${rel}?t=${Date.now()}`;
}

function fillKeys(target, items, key) {
  target.replaceChildren();
  for (const item of items || []) {
    const img = document.createElement("img");
    img.src = mediaUrl(item[key] || item.path);
    img.alt = item.shot || item.id || "keyframe";
    target.appendChild(img);
  }
}

function renderBadges(post) {
  badgesEl.replaceChildren();
  if (!post) {
    selfCheck.textContent = "no post yet";
    selfCheck.className = "pill";
    return;
  }
  selfCheck.textContent = post.self_check === "warn" ? "self-check warn" : "self-check pass";
  selfCheck.className = `pill ${post.self_check === "warn" ? "warn" : "pass"}`;
  for (const op of post.ops || []) {
    const div = document.createElement("div");
    const warn = op.spill_warning || op.self_check === "warn";
    div.className = `badge ${warn ? "warn" : "pass"}`;
    if (op.type === "recolor_mask") {
      div.textContent = `${op.id}: recolor ratio ${op.changed_pixel_ratio} · ${op.spill_warning ? "SPILL WARNING" : "spill pass"}`;
    } else {
      div.textContent = `${op.id}: ${op.type} · ${op.self_check || "done"}`;
    }
    badgesEl.appendChild(div);
  }
}

async function refreshStatus() {
  const status = await api("/api/status");
  if (status.previs_mp4) {
    document.getElementById("previs-video").src = `/media/previs.mp4?t=${Date.now()}`;
  }
  if (status.post_mp4) {
    document.getElementById("post-video").src = `/media/post.mp4?t=${Date.now()}`;
  }
  fillKeys(document.getElementById("previs-keys"), status.previs?.keyframes, "path");
  fillKeys(document.getElementById("post-keys"), status.post?.shots, "keyframe");
  renderBadges(status.post);
  renderCosts(status.costs || status.production_pack?.costs);
}

async function validateLive() {
  try {
    const report = await api("/api/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ yaml: yamlEl.value }),
    });
    validateStatus.textContent = `Valid · ${report.shot_count} shots · ${report.duration_seconds}s`;
    schemaPill.textContent = `schema ${report.schema_version}`;
    renderErrors(null);
    return true;
  } catch (err) {
    validateStatus.textContent = "Schema errors";
    renderErrors(err.payload || { detail: err.message });
    return false;
  }
}

async function loadProject() {
  const data = await api("/api/project");
  yamlEl.value = data.yaml;
  renderCosts(data.costs);
  if (data.validation) {
    validateStatus.textContent = `Valid · ${data.validation.shot_count} shots · ${data.validation.duration_seconds}s`;
    schemaPill.textContent = `schema ${data.validation.schema_version}`;
  } else if (data.error) {
    validateStatus.textContent = "Schema errors";
    renderErrors(data.error);
  }
  await refreshStatus();
}

async function saveYaml() {
  const ok = await validateLive();
  if (!ok) throw new Error("Save blocked by validation");
  await api("/api/project", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ yaml: yamlEl.value }),
  });
}

async function runJob(path, label) {
  setBusy(true, label);
  try {
    await saveYaml();
    const result = await api(path, { method: "POST" });
    jobStatus.textContent = `${label.replace("…", "")} complete`;
    if (result.costs) renderCosts(result.costs);
    await refreshStatus();
  } catch (err) {
    jobStatus.textContent = err.payload?.detail || err.message;
    renderErrors(err.payload || { detail: err.message });
  } finally {
    setBusy(false);
  }
}

yamlEl.addEventListener("input", () => {
  clearTimeout(validateTimer);
  validateTimer = setTimeout(validateLive, 280);
});
document.getElementById("btn-validate").onclick = validateLive;
document.getElementById("btn-save").onclick = async () => {
  setBusy(true, "Saving project.yaml…");
  try {
    await saveYaml();
    jobStatus.textContent = "Saved project.yaml";
  } catch (err) {
    jobStatus.textContent = err.payload?.detail || err.message;
    renderErrors(err.payload || { detail: err.message });
  } finally {
    setBusy(false);
  }
};
document.getElementById("btn-previs").onclick = () => runJob("/api/previs", "Rendering previs…");
document.getElementById("btn-pack").onclick = () => runJob("/api/pack", "Building production pack…");
document.getElementById("btn-post").onclick = () => runJob("/api/post", "Applying post ops…");

showOnboarding();
loadProject().catch((err) => {
  validateStatus.textContent = err.message;
});
