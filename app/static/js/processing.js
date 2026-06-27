(() => {
  let job = null;
  let pollTimer = null;
  const $ = (id) => document.getElementById(id);

  checkHealth();

  async function checkHealth() {
    try {
      const response = await fetch("/api/health");
      const status = await response.json();
      if (!response.ok) {
        const banner = $("system-banner");
        banner.textContent = `Setup required: PostgreSQL ${status.database}; Redis ${status.redis}. Run "flask --app run.py doctor" in PowerShell.`;
        banner.classList.remove("hidden");
      }
    } catch (_) {
      const banner = $("system-banner");
      banner.textContent = "The application health check failed. Check the Flask terminal.";
      banner.classList.remove("hidden");
    }
  }

  $("source-file").addEventListener("change", (event) => {
    $("file-label").textContent = event.target.files[0]?.name || ".xlsx or .csv";
  });

  $("upload-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const file = $("source-file").files[0];
    if (!file) return;
    const data = new FormData();
    data.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/uploads");
    $("upload-progress-wrap").classList.remove("hidden");
    xhr.upload.onprogress = (progress) => {
      if (progress.lengthComputable) {
        const percent = Math.round(progress.loaded / progress.total * 100);
        $("upload-progress").style.width = `${percent}%`;
        setStatus("upload-status", `${percent}% · ${formatBytes(progress.loaded)} / ${formatBytes(progress.total)}`);
      }
    };
    xhr.onload = () => {
      let payload = {};
      try { payload = JSON.parse(xhr.responseText || "{}"); }
      catch (_) { return setStatus("upload-status", `Server error (${xhr.status}). Check the Flask terminal.`, true); }
      if (xhr.status >= 400) return setStatus("upload-status", payload.error || "Upload failed", true);
      job = payload;
      setStatus("upload-status", `${payload.filename} · ${payload.total_rows.toLocaleString()} rows ready`);
      renderPreview(payload);
      renderMapping(payload);
    };
    xhr.onerror = () => setStatus("upload-status", "Upload failed. Check the server connection.", true);
    xhr.send(data);
  });

  function renderPreview(payload) {
    $("preview-panel").classList.remove("hidden");
    $("preview-summary").textContent = `First ${payload.preview.length} rows`;
    const table = $("preview-table");
    table.replaceChildren();
    const head = table.createTHead().insertRow();
    payload.headers.forEach((header) => {
      const th = document.createElement("th");
      th.textContent = header;
      head.appendChild(th);
    });
    const body = table.createTBody();
    payload.preview.forEach((row) => {
      const tr = body.insertRow();
      payload.headers.forEach((header) => { tr.insertCell().textContent = row[header] ?? ""; });
    });
  }

  function renderMapping(payload) {
    $("mapping-panel").classList.remove("hidden");
    $("configuration-panel").classList.remove("hidden");
    $("worker-count").value = payload.defaults.worker_count;
    $("country-code").value = payload.defaults.country_code;
    const tagOptions = $("tag-options");
    tagOptions.replaceChildren();
    (payload.tags || []).forEach((tag) => tagOptions.append(new Option(tag, tag)));
    const grid = $("mapping-grid");
    grid.replaceChildren();
    payload.schema.forEach((field) => {
      if (!["AUTO", "DERIVED"].includes(field.mode) && field.name !== "status") return;
      const row = document.createElement("div");
      row.className = "mapping-row";
      row.dataset.mode = field.mode;
      const label = document.createElement("label");
      label.textContent = field.label + (field.required ? " *" : "");
      row.appendChild(label);
      let modeLabel = field.mode;
      if (field.name === "status") {
        const select = document.createElement("select");
        select.dataset.optionTarget = "status";
        ["UNVERIFIED", "VERIFIED", "SEMI_VERIFIED"].forEach((value) => select.append(new Option(value, value)));
        select.value = "UNVERIFIED";
        row.appendChild(select);
        modeLabel = "Manual";
      } else if (field.mode === "DERIVED" && !payload.suggested_mapping[field.name]) {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.checked = true;
        input.dataset.derived = field.name;
        row.appendChild(input);
        modeLabel = "Derived";
      } else {
        const select = document.createElement("select");
        select.dataset.target = field.name;
        select.append(new Option("Not mapped", ""));
        payload.headers.forEach((header) => select.append(new Option(header, header)));
        select.value = payload.suggested_mapping[field.name] || "";
        select.addEventListener("change", updateCounter);
        row.appendChild(select);
      }
      row.appendChild(updatePolicySelect(field));
      const note = document.createElement("span");
      note.className = "mode-pill";
      note.textContent = modeLabel;
      row.appendChild(note);
      grid.appendChild(row);
    });
    updateCounter();
  }

  function updatePolicySelect(field) {
    const select = document.createElement("select");
    select.dataset.updateTarget = field.name;
    select.append(new Option("Ignore existing", "IGNORE"));
    select.append(new Option("Update existing", "UPDATE"));
    select.value = "IGNORE";
    if (field.name === "mobileNumber") {
      select.disabled = true;
      select.title = "mobileNumber is the unique dedupe key and cannot be replaced.";
    }
    return select;
  }

  function updateCounter() {
    const selects = [...document.querySelectorAll("[data-target]")];
    $("mapping-counter").textContent = `${selects.filter((select) => select.value).length} of ${selects.length} mapped`;
  }

  $("auto-country").addEventListener("change", (event) => { $("country-code").disabled = event.target.checked; });

  $("save-mapping").addEventListener("click", async () => {
    if (!job) return;
    const mapping = Object.fromEntries([...document.querySelectorAll("[data-target]")]
      .filter((node) => node.value)
      .map((node) => [node.dataset.target, node.value]));
    const derivedFields = [...document.querySelectorAll("[data-derived]:checked")].map((node) => node.dataset.derived);
    const options = {
      tag: $("job-tag").value,
      status: document.querySelector("[data-option-target='status']")?.value || "UNVERIFIED",
      profile_type: $("profile-type").value,
      address_type: $("address-type").value,
      worker_count: $("worker-count").value,
      badges: $("badges").value,
      auto_country_code: $("auto-country").checked,
      country_code: $("country-code").value,
    };
    const updatePolicy = Object.fromEntries([...document.querySelectorAll("[data-update-target]")]
      .map((node) => [node.dataset.updateTarget, node.value]));
    const response = await fetch(`/mapping/jobs/${job.job_id}`, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mapping, derived_fields: derivedFields, options, update_policy: updatePolicy}),
    });
    const payload = await response.json();
    if (!response.ok) return setStatus("mapping-status", (payload.details || [payload.error]).join(" · "), true);
    $("start-processing").disabled = false;
    setStatus("mapping-status", "Mapping saved. Ready to process.");
  });

  $("start-processing").addEventListener("click", async () => {
    if (!job) return;
    $("live-panel").classList.remove("hidden");
    resetProgressPanel();
    $("total-rows").textContent = job.total_rows.toLocaleString();
    $("cancel-processing").disabled = false;
    $("start-processing").disabled = true;
    setStatus("process-status", `QUEUED · 0 / ${job.total_rows.toLocaleString()} processed · failed rows 0`);
    setStatus("mapping-status", "Starting processing...");
    const response = await fetch(`/api/jobs/${job.job_id}/start`, {method: "POST"});
    const payload = await response.json();
    if (!response.ok) {
      $("start-processing").disabled = false;
      return setStatus("mapping-status", payload.error, true);
    }
    setStatus("mapping-status", "Processing is running. Live counters update below.");
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = window.setInterval(pollProgress, 750);
    pollProgress();
  });

  function resetProgressPanel() {
    ["processed", "saved", "inserted", "updated", "duplicate", "failed", "dropped", "unprocessed"].forEach((name) => {
      $(`${name}-rows`).textContent = "0";
    });
    $("eta").textContent = "—";
    $("process-progress").style.width = "0%";
  }

  async function pollProgress() {
    const response = await fetch(`/api/jobs/${job.job_id}/progress`);
    const data = await response.json();
    ["processed", "saved", "inserted", "updated", "duplicate", "failed", "dropped", "unprocessed"].forEach((name) => {
      $(`${name}-rows`).textContent = Number(data[`${name}_rows`] || 0).toLocaleString();
    });
    $("eta").textContent = data.eta_seconds == null ? "—" : `${Math.ceil(data.eta_seconds)}s`;
    $("process-progress").style.width = `${data.progress_percent}%`;
    setStatus("process-status", progressMessage(data), data.status === "FAILED");
    if (["COMPLETED", "CANCELLED", "FAILED"].includes(data.status)) {
      clearInterval(pollTimer);
      $("cancel-processing").disabled = true;
      setStatus("mapping-status", terminalMessage(data), data.status === "FAILED");
    }
  }

  $("cancel-processing").addEventListener("click", async () => {
    if (!window.confirm("Are you sure you want to cancel this processing job? Rows already saved will remain in the database.")) return;
    await fetch(`/api/jobs/${job.job_id}/cancel`, {method: "POST"});
    pollProgress();
  });

  function progressMessage(data) {
    const processed = Number(data.processed_rows || 0).toLocaleString();
    const total = Number(data.total_rows || 0).toLocaleString();
    const failed = Number(data.failed_rows || 0).toLocaleString();
    let message = `${data.status} · ${processed} / ${total} processed · failed rows ${failed}`;
    if (data.failure_message) message += ` · Reason: ${data.failure_message}`;
    if ((data.row_error_reasons || []).length) {
      const reasons = data.row_error_reasons
        .map((row) => `${row.reason} (${Number(row.count || 0).toLocaleString()})`)
        .join(", ");
      message += ` · Row reason: ${reasons}`;
    }
    return message;
  }

  function terminalMessage(data) {
    if (data.status === "COMPLETED") {
      const failed = Number(data.failed_rows || 0);
      return failed
        ? `Processing completed successfully with ${failed.toLocaleString()} failed row(s).`
        : "Processing completed successfully.";
    }
    if (data.status === "FAILED") return `Processing failed: ${data.failure_message || "check Upload History errors."}`;
    return `Processing ${data.status.toLowerCase()}.`;
  }

  function setStatus(id, message, error = false) {
    const node = $(id);
    node.textContent = message;
    node.classList.toggle("error", error);
  }

  function formatBytes(value) {
    if (value < 1024) return `${value} B`;
    if (value < 1048576) return `${(value / 1024).toFixed(1)} KB`;
    return `${(value / 1048576).toFixed(1)} MB`;
  }
})();
