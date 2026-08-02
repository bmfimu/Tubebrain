"use strict";

const state = {
  models: [],
  brains: [],
  currentRun: null,
};

const $ = (id) => document.getElementById(id);

function showToast(message, type = "success") {
  const toast = $("toast");
  toast.textContent = message;
  toast.className = `toast ${type}`;
  setTimeout(() => toast.classList.add("hidden"), type === "error" ? 9000 : 4500);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-TubeBrain-Request"] = "1";
  }
  const response = await fetch(path, { ...options, headers });
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`Server returned HTTP ${response.status} without JSON.`);
  }
  if (!response.ok || payload.ok === false) {
    const error = new Error(payload.error || `Request failed with HTTP ${response.status}.`);
    error.code = payload.code || "request_failed";
    error.status = response.status;
    error.providerStatus = payload.provider_status ?? null;
    throw error;
  }
  return payload;
}

function busy(button, active, label = "Working…") {
  if (active) {
    button.dataset.originalText = button.textContent;
    button.textContent = label;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function fmtNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
}

function fmtCost(value) {
  if (value === null || value === undefined) return "Unknown";
  const number = Number(value);
  if (number < 0.0001) return `$${number.toFixed(8)}`;
  if (number < 0.01) return `$${number.toFixed(6)}`;
  return `$${number.toFixed(4)}`;
}

function fmtPercent(value) {
  if (value === null || value === undefined) return "—";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function humanize(value) {
  if (!value) return "—";
  return String(value).replaceAll("_", " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

function metric(label, value) {
  return `<div class="metric"><div class="label">${escapeHtml(label)}</div><div class="value">${escapeHtml(String(value))}</div></div>`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function setBadge(element, text, tone = "neutral") {
  element.textContent = text;
  element.className = `badge ${tone}`;
}

function toneForExperience(label) {
  const value = String(label || "").toUpperCase();
  if (value.includes("STRAIN") || value.includes("POOR") || value.includes("LIMIT")) return "warning";
  if (value.includes("MATCH") || value.includes("SETTLED") || value.includes("PRODUCTIVE")) return "success";
  return "neutral";
}

async function refreshStatus() {
  try {
    const data = await api("/api/status");
    setBadge($("keyBadge"), data.key_present ? "Connected & verified" : "Not connected", data.key_present ? "success" : "neutral");
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function saveKey() {
  const button = $("saveKeyBtn");
  const key = $("apiKey").value;
  busy(button, true, "Verifying…");
  try {
    const data = await api("/api/key", { method: "POST", body: JSON.stringify({ api_key: key }) });
    $("apiKey").value = "";
    const details = data.key || {};
    $("keyMessage").textContent = `${data.message}${details.label ? ` Label: ${details.label}.` : ""}`;
    await refreshStatus();
    showToast("OpenRouter key verified. TubeBrain is ready to run a connected brain.");
  } catch (error) {
    $("keyMessage").textContent = error.message;
    if (error.code === "openrouter_authentication_failed") setBadge($("keyBadge"), "Key rejected", "danger");
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

async function testKey() {
  const button = $("testKeyBtn");
  busy(button, true, "Testing…");
  try {
    const data = await api("/api/key/test", { method: "POST", body: "{}" });
    const details = data.key || {};
    $("keyMessage").textContent = `Connection works${details.label ? ` — ${details.label}` : ""}.`;
    showToast("OpenRouter key test passed.");
  } catch (error) {
    $("keyMessage").textContent = error.message;
    if (error.code === "openrouter_authentication_failed") {
      setBadge($("keyBadge"), "Key rejected", "danger");
      await refreshStatus();
    }
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

async function removeKey() {
  try {
    await api("/api/key", { method: "DELETE", body: "{}" });
    state.models = [];
    renderModelOptions([]);
    await refreshStatus();
    showToast("API key was removed from memory.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function renderModelOptions(models) {
  const select = $("modelSelect");
  const prior = select.value;
  select.innerHTML = '<option value="">Select a model</option>';
  for (const model of models) {
    const option = document.createElement("option");
    option.value = model.id;
    option.textContent = `${model.name} — ${model.id}`;
    select.appendChild(option);
  }
  if ([...select.options].some((option) => option.value === prior)) select.value = prior;
}

function filterModels() {
  const query = $("modelSearch").value.trim().toLowerCase();
  const filtered = !query ? state.models : state.models.filter((model) =>
    model.id.toLowerCase().includes(query) || model.name.toLowerCase().includes(query)
  );
  renderModelOptions(filtered.slice(0, 500));
}

async function loadModels() {
  const button = $("loadModelsBtn");
  busy(button, true, "Loading…");
  try {
    const data = await api("/api/models");
    state.models = data.models || [];
    renderModelOptions(state.models.slice(0, 500));
    $("modelDetails").textContent = `${state.models.length.toLocaleString()} current OpenRouter models loaded. Use the filter to narrow the list.`;
    showToast("Current model list loaded.");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

function showModelDetails() {
  const id = $("modelSelect").value;
  const model = state.models.find((item) => item.id === id);
  if (!model) {
    $("modelDetails").textContent = id ? `Selected model ID: ${id}` : "No model selected.";
    return;
  }
  const promptPrice = model.pricing?.prompt;
  const completionPrice = model.pricing?.completion;
  const pricing = promptPrice !== null && promptPrice !== undefined
    ? `Input ${promptPrice} USD/token; output ${completionPrice ?? "unknown"} USD/token.`
    : "Pricing metadata unavailable.";
  $("modelDetails").textContent = `${model.name}. Context: ${fmtNumber(model.context_length, 0)} tokens. ${pricing}`;
}

function selectedModel() {
  return $("manualModel").value.trim() || $("modelSelect").value;
}

function renderBrainProfiles() {
  const select = $("brainProfileSelect");
  const current = $("brainProfileId").value || select.value;
  select.innerHTML = '<option value="">New unsaved brain</option>';
  for (const brain of state.brains) {
    const option = document.createElement("option");
    option.value = brain.brain_profile_id;
    option.textContent = `${brain.brain_name} — ${brain.model_id}`;
    select.appendChild(option);
  }
  if ([...select.options].some((option) => option.value === current)) select.value = current;
}

async function refreshBrains() {
  try {
    const data = await api("/api/brains");
    state.brains = data.brains || [];
    renderBrainProfiles();
  } catch (error) {
    showToast(error.message, "error");
  }
}

function loadSelectedBrain() {
  const id = $("brainProfileSelect").value;
  if (!id) {
    $("brainProfileId").value = "";
    showToast("This is a new unsaved brain profile.");
    return;
  }
  const brain = state.brains.find((item) => item.brain_profile_id === id);
  if (!brain) return;
  $("brainProfileId").value = brain.brain_profile_id;
  $("brainName").value = brain.brain_name;
  $("brainPurpose").value = brain.purpose || "";
  $("manualModel").value = brain.model_id || "";
  $("systemPrompt").value = brain.system_prompt || "";
  $("temperature").value = brain.temperature ?? 0.3;
  $("maxTokens").value = brain.max_tokens ?? 2500;
  showModelDetails();
  showToast(`Loaded ${brain.brain_name}.`);
}

async function saveBrainProfile() {
  const button = $("saveBrainBtn");
  const payload = {
    brain_profile_id: $("brainProfileId").value || null,
    brain_name: $("brainName").value,
    model_id: selectedModel(),
    purpose: $("brainPurpose").value,
    system_prompt: $("systemPrompt").value,
    temperature: Number($("temperature").value),
    max_tokens: Number($("maxTokens").value),
  };
  busy(button, true, "Saving…");
  try {
    const data = await api("/api/brains", { method: "POST", body: JSON.stringify(payload) });
    $("brainProfileId").value = data.brain.brain_profile_id;
    await refreshBrains();
    $("brainProfileSelect").value = data.brain.brain_profile_id;
    showToast(data.message);
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

async function deleteBrainProfile() {
  const id = $("brainProfileId").value || $("brainProfileSelect").value;
  if (!id) {
    showToast("Select a saved brain profile first.", "error");
    return;
  }
  try {
    await api(`/api/brains/${encodeURIComponent(id)}`, { method: "DELETE", body: "{}" });
    $("brainProfileId").value = "";
    $("brainProfileSelect").value = "";
    await refreshBrains();
    showToast("Brain profile deleted. Existing run history remains intact.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function runTest() {
  const button = $("runBtn");
  const payload = {
    brain_profile_id: $("brainProfileId").value || null,
    brain_name: $("brainName").value,
    brain_notes: $("brainPurpose").value,
    model: selectedModel(),
    project_type: $("projectType").value,
    project_name: $("projectName").value,
    system_prompt: $("systemPrompt").value,
    prompt: $("userPrompt").value,
    temperature: Number($("temperature").value),
    max_tokens: Number($("maxTokens").value),
  };
  busy(button, true, "Running one real brain call…");
  try {
    const data = await api("/api/run", { method: "POST", body: JSON.stringify(payload) });
    renderRun(data.run);
    await refreshTables();
    $("experiencePanel").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    if (error.code === "openrouter_authentication_failed") {
      $("keyMessage").textContent = error.message;
      setBadge($("keyBadge"), "Key rejected", "danger");
      await refreshStatus();
    }
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

function renderRun(run) {
  state.currentRun = run;
  $("experiencePanel").classList.remove("hidden");
  $("eel2Panel").classList.remove("hidden");
  $("resultPanel").classList.remove("hidden");
  $("resultMeta").textContent = `${run.brain_name} • ${run.project_name} • ${run.actual_model}`;
  setBadge(
    $("completionBadge"),
    run.task_output_complete ? "Output complete" : "Output incomplete",
    run.task_output_complete ? "success" : "warning"
  );
  $("runMetrics").innerHTML = [
    metric("Prompt-load sensor", fmtNumber(run.prompt_tokens, 0)),
    metric("Completion-load sensor", fmtNumber(run.completion_tokens, 0)),
    metric("Total processing tokens", fmtNumber(run.total_tokens, 0)),
    metric("End-to-end response", `${fmtNumber(run.latency_seconds, 2)} s`),
    metric("Provider cost / credits", fmtCost(run.cost_usd)),
    metric("Finish reason", run.finish_reason || "Unknown"),
  ].join("");
  $("answerText").textContent = run.response_text || "[No response text]";
  $("truncationActions").classList.toggle("hidden", run.finish_reason !== "length");
  $("rating").value = "";
  $("ratingNotes").value = "";
  renderExperience(run.experience || {});
  renderEEL2(run.eel2 || {});
}

function renderExperience(experience) {
  $("experienceHeadline").textContent = experience.headline || "Operational experience unavailable";
  $("experienceSummary").textContent = experience.summary || "TubeBrain needs more measured data.";
  setBadge($("experienceBadge"), humanize(experience.label || "OBSERVING"), toneForExperience(experience.label));
  const cards = (experience.dimensions || []).map((item) => `
    <article class="experience-card">
      <div class="experience-card-top">
        <strong>${escapeHtml(item.label)}</strong>
        <span class="state-pill">${escapeHtml(humanize(item.state))}</span>
      </div>
      <p>${escapeHtml(item.explanation || "")}</p>
      <ul>${(item.evidence || []).map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul>
    </article>`).join("");
  $("experienceDimensions").innerHTML = cards || '<p class="empty-state">Experience interpretation is unavailable.</p>';
  $("experienceEvidence").innerHTML = (experience.evidence_summary || []).map((line) => `<li>${escapeHtml(line)}</li>`).join("");
  $("experienceCaveat").textContent = experience.caveat || "";
}

function renderEEL2(eel2) {
  const movement = eel2.movement_band || "UNAVAILABLE";
  const tone = movement === "REORGANIZING" ? "warning" : movement === "STABLE" ? "success" : "neutral";
  setBadge($("eel2StatusBadge"), eel2.status || "Unavailable", tone);
  $("eel2Metrics").innerHTML = [
    metric("EEL2 sample", fmtNumber(eel2.sample_count, 0)),
    metric("Reference scales", eel2.scales_ready ? "Ready" : "Learning"),
    metric("Warmup", eel2.warmup_progress || "—"),
    metric("Movement band", movement),
    metric("Field distance D_H", fmtNumber(eel2.field_distance, 6)),
    metric("Short-window trend", humanize(eel2.short_window_trend || "—")),
    metric("Directed relations", fmtNumber(eel2.relation_count, 0)),
    metric("Branch consistency", fmtNumber(eel2.sign_branch_consistency, 6)),
    metric("Same-direction fraction", fmtPercent(eel2.same_direction_fraction)),
  ].join("");

  const rows = (eel2.top_channels || []).map((item) => `
    <tr>
      <td>${escapeHtml(humanize(item.channel))}</td>
      <td>${fmtNumber(item.rho, 6)}</td>
      <td>${fmtNumber(item.relative_change, 6)}</td>
      <td>${fmtNumber(item.surrounding_field, 6)}</td>
      <td>${fmtNumber(item.e_dyn_signed, 9)}</td>
    </tr>`).join("");
  $("channelRows").innerHTML = rows || '<tr><td colspan="5">EEL2 is learning its reference scales. Three valid intervals are required before the full directed field becomes available.</td></tr>';
  $("eel2Json").textContent = JSON.stringify(eel2, null, 2);
}

async function continueRun() {
  if (!state.currentRun) return;
  const button = $("continueBtn");
  busy(button, true, "Continuing missing content…");
  try {
    const data = await api(`/api/run/${encodeURIComponent(state.currentRun.run_id)}/continue`, {
      method: "POST",
      body: JSON.stringify({ max_tokens: Number($("maxTokens").value) }),
    });
    renderRun(data.run);
    await refreshTables();
    showToast("Continuation completed as a separate measured API call.");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    busy(button, false);
  }
}

async function saveRating() {
  if (!state.currentRun) return;
  const payload = { rating: $("rating").value, notes: $("ratingNotes").value };
  try {
    const data = await api(`/api/run/${encodeURIComponent(state.currentRun.run_id)}/rating`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.currentRun.experience = data.experience;
    renderExperience(data.experience || {});
    await refreshTables();
    showToast("Rating saved. Project fit was recalculated locally with zero provider calls.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function copyAnswer() {
  try {
    await navigator.clipboard.writeText($("answerText").textContent);
    showToast("Answer copied.");
  } catch {
    showToast("Browser clipboard access was unavailable.", "error");
  }
}

async function refreshTables() {
  await Promise.all([refreshComparison(), refreshHistory()]);
}

async function refreshComparison() {
  try {
    const data = await api("/api/comparison");
    const rows = (data.comparison || []).map((item) => `
      <tr>
        <td>${escapeHtml(item.brain_name || "Unnamed brain")}</td>
        <td>${escapeHtml(item.actual_model)}</td>
        <td>${escapeHtml(humanize(item.project_type))}</td>
        <td>${fmtNumber(item.runs, 0)}</td>
        <td>${escapeHtml(humanize(item.dominant_project_fit || "NEEDS_MORE_TESTS"))}</td>
        <td>${escapeHtml(humanize(item.dominant_experience || "OBSERVING"))}</td>
        <td>${fmtPercent(item.output_completion_rate)}</td>
        <td>${fmtNumber(item.avg_user_rating, 2)}</td>
        <td>${fmtNumber(item.avg_field_distance, 5)}</td>
        <td>${fmtNumber(item.avg_latency_seconds, 2)} s</td>
        <td>${fmtCost(item.total_known_cost_usd)}${item.unknown_cost_runs ? ` + ${item.unknown_cost_runs} unknown` : ""}</td>
      </tr>`).join("");
    $("comparisonRows").innerHTML = rows || '<tr><td colspan="11">No brain tests have been recorded yet.</td></tr>';
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function refreshHistory() {
  try {
    const data = await api("/api/history?limit=100");
    const rows = (data.runs || []).map((item) => `
      <tr>
        <td>${new Date(item.created_at_utc).toLocaleString()}</td>
        <td>${escapeHtml(item.brain_name || "Unnamed brain")}</td>
        <td>${escapeHtml(item.project_name)}<br><small>${escapeHtml(humanize(item.project_type))}</small></td>
        <td>${escapeHtml(item.actual_model)}</td>
        <td>${escapeHtml(item.experience_headline || humanize(item.experience_label || "OBSERVING"))}</td>
        <td>${escapeHtml(humanize(item.movement_band || "—"))}<br><small>D_H ${fmtNumber(item.field_distance, 5)}</small></td>
        <td>${fmtNumber(item.total_tokens, 0)}</td>
        <td>${fmtNumber(item.latency_seconds, 2)} s</td>
        <td>${fmtNumber(item.user_rating, 0)}</td>
        <td><a class="button secondary small" href="/api/export/run/${encodeURIComponent(item.run_id)}.json">JSON</a></td>
      </tr>`).join("");
    $("historyRows").innerHTML = rows || '<tr><td colspan="10">No run history yet.</td></tr>';
  } catch (error) {
    showToast(error.message, "error");
  }
}

async function resetData() {
  const confirmation = $("resetConfirmation").value;
  try {
    await api("/api/reset", { method: "POST", body: JSON.stringify({ confirmation }) });
    state.currentRun = null;
    $("experiencePanel").classList.add("hidden");
    $("resultPanel").classList.add("hidden");
    $("eel2Panel").classList.add("hidden");
    $("resetConfirmation").value = "";
    await refreshTables();
    showToast("Local run history and EEL2 calibration were reset.");
  } catch (error) {
    showToast(error.message, "error");
  }
}

function bindEvents() {
  $("saveKeyBtn").addEventListener("click", saveKey);
  $("testKeyBtn").addEventListener("click", testKey);
  $("removeKeyBtn").addEventListener("click", removeKey);
  $("loadModelsBtn").addEventListener("click", loadModels);
  $("modelSearch").addEventListener("input", filterModels);
  $("modelSelect").addEventListener("change", showModelDetails);
  $("brainProfileSelect").addEventListener("change", () => { $("brainProfileId").value = $("brainProfileSelect").value; });
  $("loadBrainBtn").addEventListener("click", loadSelectedBrain);
  $("saveBrainBtn").addEventListener("click", saveBrainProfile);
  $("deleteBrainBtn").addEventListener("click", deleteBrainProfile);
  $("runBtn").addEventListener("click", runTest);
  $("continueBtn").addEventListener("click", continueRun);
  $("saveRatingBtn").addEventListener("click", saveRating);
  $("copyAnswerBtn").addEventListener("click", copyAnswer);
  $("refreshDashboardBtn").addEventListener("click", refreshTables);
  $("resetBtn").addEventListener("click", resetData);
}

document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  await Promise.all([refreshStatus(), refreshBrains(), refreshTables()]);
});
