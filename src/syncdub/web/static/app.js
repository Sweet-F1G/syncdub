(() => {
  const state = {
    file: null,
    mode: "cli",
    ttsProvider: "edge",
    currentJobId: null,
    bridgeJobId: null,
    currentScript: null,
    pollTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  async function init() {
    await Promise.all([loadDoctor(), loadLanguages()]);
    await loadEdgeVoices($("target-lang").value || "en");
    bindEvents();
  }

  async function loadDoctor() {
    try {
      const res = await fetch("/api/doctor");
      const data = await res.json();
      const box = $("doctor-pills");
      box.innerHTML = "";
      for (const p of data.providers) {
        const pill = document.createElement("span");
        pill.className = "pill " + (p.available ? "pill-ok" : "pill-muted");
        pill.title = p.note || "";
        pill.textContent = `${p.available ? "●" : "○"} ${p.name}`;
        box.appendChild(pill);
      }
    } catch {
      $("doctor-pills").innerHTML = `<span class="pill">API offline</span>`;
    }
  }

  async function loadLanguages() {
    const res = await fetch("/api/languages");
    const data = await res.json();
    const srcSel = $("source-lang");
    const tgtSel = $("target-lang");

    for (const lang of data.languages) {
      const label = `${lang.name} — ${lang.native} (${lang.code})`;
      const opt1 = document.createElement("option");
      opt1.value = lang.code;
      opt1.textContent = label;
      srcSel.appendChild(opt1);

      const opt2 = document.createElement("option");
      opt2.value = lang.code;
      opt2.textContent = label;
      if (lang.code === "en") opt2.selected = true;
      tgtSel.appendChild(opt2);
    }
  }

  async function loadEdgeVoices(langCode) {
    const sel = $("edge-voice");
    sel.innerHTML = `<option value="">Auto-match language & speaker gender</option>`;
    try {
      const res = await fetch(`/api/voices/edge?lang=${encodeURIComponent(langCode)}`);
      const data = await res.json();
      for (const v of data.voices || []) {
        const opt = document.createElement("option");
        opt.value = v.id;
        opt.textContent = `${v.id} · ${v.gender}`;
        sel.appendChild(opt);
      }
    } catch {
      // keep default auto option
    }
  }

  async function loadElevenLabsVoices() {
    const btn = $("load-el-voices");
    const sel = $("el-voice");
    const key = $("el-api-key").value.trim();
    btn.disabled = true;
    btn.textContent = "Loading...";
    try {
      const headers = key ? { "X-ElevenLabs-Key": key } : {};
      const res = await fetch("/api/voices/elevenlabs", { headers });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to load ElevenLabs voices");
      sel.innerHTML = "";
      for (const v of data.voices || []) {
        const opt = document.createElement("option");
        opt.value = v.id;
        opt.textContent = `${v.name} (${v.gender})`;
        sel.appendChild(opt);
      }
      if (!data.voices?.length) {
        sel.innerHTML = `<option value="">No voices found</option>`;
      }
    } catch (err) {
      alert(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Load Voices";
    }
  }

  function setSelectedFile(file) {
    if (!file) return;
    state.file = file;
    state.bridgeJobId = null;
    $("bridge-step2").classList.add("hidden");
    const mb = (file.size / (1024 * 1024)).toFixed(1);
    $("dropzone-label").innerHTML = `<strong>${escapeHtml(file.name)}</strong>`;
    $("file-meta").textContent = `${mb} MB · ready to process`;
    $("bridge-extract-btn").disabled = false;
    updateStartButtonState();
  }

  function updateStartButtonState() {
    if (state.mode === "bridge") {
      $("start-btn").textContent = "Render Dubbed Video from Pasted JSON";
      $("start-btn").disabled = !state.bridgeJobId || !$("bridge-json-input").value.trim();
    } else {
      $("start-btn").textContent = "Translate & Dub Video";
      $("start-btn").disabled = !state.file;
    }
  }

  function bindEvents() {
    const dz = $("dropzone");
    const input = $("video-input");

    dz.addEventListener("click", () => input.click());
    input.addEventListener("change", (e) => setSelectedFile(e.target.files[0]));

    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer.files?.length) setSelectedFile(e.dataTransfer.files[0]);
    });

    $("target-lang").addEventListener("change", (e) => {
      loadEdgeVoices(e.target.value);
    });

    document.querySelectorAll("#mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.mode = btn.dataset.mode;
        $("cli-mode-panel").classList.toggle("hidden", state.mode !== "cli");
        $("bridge-mode-panel").classList.toggle("hidden", state.mode !== "bridge");
        updateStartButtonState();
      });
    });

    $("bridge-extract-btn").addEventListener("click", runBridgeExtract);
    $("bridge-copy-prompt").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("bridge-prompt").value);
        $("bridge-copy-prompt").textContent = "Copied!";
        setTimeout(() => { $("bridge-copy-prompt").textContent = "Copy Prompt"; }, 1800);
      } catch {
        $("bridge-prompt").select();
        document.execCommand("copy");
      }
    });
    $("bridge-json-input").addEventListener("input", updateStartButtonState);

    document.querySelectorAll("#tts-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#tts-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.ttsProvider = btn.dataset.tts;
        $("edge-panel").classList.toggle("hidden", state.ttsProvider !== "edge");
        $("elevenlabs-panel").classList.toggle("hidden", state.ttsProvider !== "elevenlabs");
      });
    });

    $("load-el-voices").addEventListener("click", loadElevenLabsVoices);

    $("el-stability").addEventListener("input", (e) => {
      $("el-stability-val").textContent = Number(e.target.value).toFixed(2);
    });
    $("el-similarity").addEventListener("input", (e) => {
      $("el-similarity-val").textContent = Number(e.target.value).toFixed(2);
    });
    $("ambient-gain").addEventListener("input", (e) => {
      $("ambient-val").textContent = `${Math.round(Number(e.target.value) * 100)}%`;
    });
    $("duck-gain").addEventListener("input", (e) => {
      $("duck-val").textContent = `${Math.round(Number(e.target.value) * 100)}%`;
    });

    document.querySelectorAll(".video-tabs .tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".video-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const view = btn.dataset.view;
        $("dubbed-player").classList.toggle("hidden", view !== "dubbed");
        $("original-player").classList.toggle("hidden", view !== "original");
      });
    });

    $("start-btn").addEventListener("click", () => {
      if (state.mode === "bridge") {
        startBridgeRender();
      } else {
        startDubJob();
      }
    });
    $("rerender-btn").addEventListener("click", rerenderEditedScript);
  }

  async function runBridgeExtract() {
    if (!state.file) return;
    const btn = $("bridge-extract-btn");
    btn.disabled = true;
    btn.textContent = "Extracting MP3 & speech windows...";
    try {
      const form = new FormData();
      form.append("video", state.file);
      form.append("source_lang", $("source-lang").value);
      form.append("target_lang", $("target-lang").value);
      const res = await fetch("/api/bridge/extract", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Extraction failed");
      state.bridgeJobId = data.job_id;
      state.currentJobId = data.job_id;
      $("bridge-audio-link").href = data.audio_url;
      $("bridge-prompt").value = data.prompt;
      $("bridge-step2").classList.remove("hidden");
      btn.textContent = `Extracted (${data.duration_sec}s · ${data.speech_windows_count} windows)`;
      updateStartButtonState();
    } catch (err) {
      showError(err.message);
      btn.textContent = "Step 1: Extract Audio & Build Prompt";
    } finally {
      btn.disabled = false;
    }
  }

  async function startBridgeRender() {
    if (!state.bridgeJobId) return;
    clearInterval(state.pollTimer);
    setWorkingUI(true, "Parsing pasted JSON and synthesizing voiceover...", 45);
    try {
      const res = await fetch(`/api/bridge/${state.bridgeJobId}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          raw_json: $("bridge-json-input").value,
          source_lang: $("source-lang").value,
          target_lang: $("target-lang").value,
          tts_provider: state.ttsProvider,
          voice_id: state.ttsProvider === "elevenlabs" ? $("el-voice").value : $("edge-voice").value,
          elevenlabs_api_key: $("el-api-key").value.trim() || null,
          elevenlabs_model: $("el-model").value,
          elevenlabs_stability: parseFloat($("el-stability").value),
          elevenlabs_similarity: parseFloat($("el-similarity").value),
          ambient_gain: parseFloat($("ambient-gain").value),
          duck_gain: parseFloat($("duck-gain").value),
          burn_subtitles: $("burn-subs").checked,
          clean_dub: $("clean-dub").checked,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Bridge render failed");
      state.currentJobId = data.job_id;
      pollJob(data.job_id);
    } catch (err) {
      showError(err.message);
      updateStartButtonState();
    }
  }

  async function startDubJob() {
    if (!state.file) return;
    clearInterval(state.pollTimer);

    const form = new FormData();
    form.append("video", state.file);
    form.append("source_lang", $("source-lang").value);
    form.append("target_lang", $("target-lang").value);
    form.append("llm_provider", $("llm-provider").value);
    form.append("llm_model", $("llm-model").value.trim());
    form.append("tts_provider", state.ttsProvider);
    form.append(
      "voice_id",
      state.ttsProvider === "elevenlabs" ? $("el-voice").value : $("edge-voice").value
    );
    form.append("elevenlabs_api_key", $("el-api-key").value.trim());
    form.append("elevenlabs_model", $("el-model").value);
    form.append("elevenlabs_stability", $("el-stability").value);
    form.append("elevenlabs_similarity", $("el-similarity").value);
    form.append("ambient_gain", $("ambient-gain").value);
    form.append("duck_gain", $("duck-gain").value);
    form.append("burn_subtitles", $("burn-subs").checked ? "true" : "false");
    form.append("clean_dub", $("clean-dub").checked ? "true" : "false");
    form.append("use_vision_frames", $("use-vision").checked ? "true" : "false");

    setWorkingUI(true, "Uploading video and starting job...", 5);

    try {
      const res = await fetch("/api/jobs", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to create job");
      state.currentJobId = data.job_id;
      pollJob(data.job_id);
    } catch (err) {
      showError(err.message);
      $("start-btn").disabled = false;
    }
  }

  function pollJob(jobId) {
    clearInterval(state.pollTimer);
    state.pollTimer = setInterval(async () => {
      try {
        const res = await fetch(`/api/jobs/${jobId}`);
        const job = await res.json();
        updateProgress(job.message || job.state, job.progress || 0);

        if (job.state === "done") {
          clearInterval(state.pollTimer);
          setWorkingUI(false, job.message || "Done!", 100);
          renderJobResult(job);
        } else if (job.state === "error") {
          clearInterval(state.pollTimer);
          showError(job.error || job.message || "Unknown error");
          $("start-btn").disabled = false;
          $("rerender-btn").disabled = false;
        }
      } catch (err) {
        clearInterval(state.pollTimer);
        showError(`Lost connection to server: ${err.message}`);
        $("start-btn").disabled = false;
      }
    }, 1000);
  }

  function renderJobResult(job) {
    state.currentScript = job.script;
    $("empty-preview").classList.add("hidden");
    $("result-area").classList.remove("hidden");
    $("download-actions").classList.remove("hidden");

    const dubbedPlayer = $("dubbed-player");
    const origPlayer = $("original-player");
    dubbedPlayer.src = job.output_video_url;
    origPlayer.src = job.original_video_url;

    $("download-mp4").href = job.output_video_url;
    $("download-srt").href = job.output_srt_url;
    $("context-summary").textContent = job.script?.context_summary || "";

    const tbody = $("segments-body");
    tbody.innerHTML = "";
    const segs = job.script?.segments || [];
    $("seg-count").textContent = String(segs.length);

    segs.forEach((seg, idx) => {
      const tr = document.createElement("tr");
      tr.dataset.idx = String(idx);
      tr.innerHTML = `
        <td><input type="number" step="0.05" class="seg-start" value="${seg.start}"></td>
        <td><input type="number" step="0.05" class="seg-end" value="${seg.end}"></td>
        <td><input type="text" class="seg-speaker" value="${escapeAttr(seg.speaker)}"></td>
        <td class="orig-cell">${escapeHtml(seg.original_text || "")}</td>
        <td><input type="text" class="seg-translated" value="${escapeAttr(seg.translated_text)}"></td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function rerenderEditedScript() {
    if (!state.currentJobId || !state.currentScript) return;
    const updatedSegments = [];
    document.querySelectorAll("#segments-body tr").forEach((tr, idx) => {
      const base = state.currentScript.segments[idx];
      const translated = tr.querySelector(".seg-translated").value.trim();
      if (!translated) return;
      updatedSegments.push({
        ...base,
        start: Math.max(0, parseFloat(tr.querySelector(".seg-start").value) || 0),
        end: Math.max(0.2, parseFloat(tr.querySelector(".seg-end").value) || 0.5),
        speaker: tr.querySelector(".seg-speaker").value.trim() || "spk1",
        translated_text: translated,
        tts_text: translated === base.translated_text ? base.tts_text : null,
      });
    });

    const payload = {
      script: { ...state.currentScript, segments: updatedSegments },
      tts_provider: state.ttsProvider,
      voice_id: state.ttsProvider === "elevenlabs" ? $("el-voice").value : $("edge-voice").value,
      elevenlabs_api_key: $("el-api-key").value.trim() || null,
      elevenlabs_model: $("el-model").value,
      ambient_gain: parseFloat($("ambient-gain").value),
      duck_gain: parseFloat($("duck-gain").value),
      burn_subtitles: $("burn-subs").checked,
      clean_dub: $("clean-dub").checked,
    };

    $("rerender-btn").disabled = true;
    setWorkingUI(true, "Re-rendering dubbed audio with your edits...", 50);

    try {
      const res = await fetch(`/api/jobs/${state.currentJobId}/rerender`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Re-render failed");
      pollJob(state.currentJobId);
    } catch (err) {
      showError(err.message);
      $("rerender-btn").disabled = false;
    }
  }

  function setWorkingUI(working, message, pct) {
    $("start-btn").disabled = working || !state.file;
    $("rerender-btn").disabled = working;
    $("status-box").classList.remove("hidden");
    $("error-text").classList.add("hidden");
    updateProgress(message, pct);
  }

  function updateProgress(message, pct) {
    $("status-text").textContent = message;
    $("status-pct").textContent = `${pct}%`;
    $("progress-fill").style.width = `${pct}%`;
  }

  function showError(msg) {
    $("status-box").classList.remove("hidden");
    $("error-text").textContent = msg;
    $("error-text").classList.remove("hidden");
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function escapeAttr(str) {
    return escapeHtml(str).replaceAll('"', "&quot;");
  }

  init();
})();
