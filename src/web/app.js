/* OS_MEM_12 Web GUI client — talks to Python stdlib REST API (/api/*) */
(function () {
  "use strict";

  const SEG_COLORS = [
    "#1d4ed8", // CODE - cobalt
    "#059669", // DATA - emerald
    "#b45309", // STACK - amber
    "#0f766e", // HEAP - teal
    "#475569", // SHARED - slate
    "#334155", // KERNEL - dark slate
    "#64748b", // SWAPPED - muted
    "#0369a1", // extra - cyan-blue
  ];

  const state = {
    presets: [],
    currentPresetId: "demo_all",
    ramSize: 8192,
    strict: false,
    strategy: "dict",
    segments: [],
    requests: [],
    results: [],
    analysis: null,
    selectedResult: null,
    lastBatchCsv: "",
    filter: "ALL",
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  function fmtNum(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("en-US");
  }

  function showAlert(msg) {
    const el = $("alertBanner");
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const raw = await res.text();
    let data = {};
    try {
      data = raw ? JSON.parse(raw) : {};
    } catch (_err) {
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${raw.slice(0, 120) || res.statusText}`);
      }
      throw new Error(`Phản hồi không phải JSON hợp lệ (HTTP ${res.status}).`);
    }
    if (!res.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  function segColor(seg) {
    if (!seg.valid) return "#94a3b8";
    if (seg.privilege === "KERNEL") return "#334155";
    return SEG_COLORS[Math.abs(seg.segment_id) % SEG_COLORS.length];
  }

  function renderMetrics() {
    const a = state.analysis;
    if (!a) return;
    $("kpiRam").textContent = `${fmtNum(a.physical_memory_size)} B`;
    $("kpiStlr").textContent = `STLR = ${state.segments.length} segment`;
    $("kpiAlloc").textContent = `${fmtNum(a.total_allocated_bytes)} B`;
    $("kpiUtil").textContent = `${(a.utilization_ratio * 100).toFixed(1)}% dung lượng`;
    $("kpiFree").textContent = `${fmtNum(a.total_free_bytes)} B`;
    $("kpiHoles").textContent = `${a.free_hole_count} lỗ trống`;
    $("kpiFrag").textContent = `${(a.external_fragmentation_ratio * 100).toFixed(1)}%`;
    $("kpiLargestHole").textContent = `Lớn nhất: ${fmtNum(a.largest_free_hole)} B`;

    const warnCount = a.overlaps.length + a.out_of_ram_segments.length;
    const kpiWarn = $("kpiWarnings");
    kpiWarn.textContent = String(warnCount);
    kpiWarn.classList.toggle("has-warn", warnCount > 0);
    if (warnCount === 0) {
      $("kpiWarningHint").textContent = "Không có overlap / vượt RAM";
    } else {
      const parts = [];
      if (a.overlaps.length) parts.push(`${a.overlaps.length} overlap`);
      if (a.out_of_ram_segments.length) parts.push(`${a.out_of_ram_segments.length} vượt RAM`);
      $("kpiWarningHint").textContent = parts.join(", ");
    }
  }

  function renderResultBanner(res) {
    const banner = $("resultSummary");
    banner.classList.remove("result-idle", "result-ok", "result-fault");
    if (!res) {
      banner.classList.add("result-idle");
      $("resCode").textContent = "CHƯA CHẠY";
      $("resMsg").textContent = "Nhập địa chỉ logic và nhấn \"Dịch địa chỉ\" hoặc chọn một dòng trong bảng Batch.";
      $("resPa").textContent = "—";
      $("resPaHex").textContent = "";
      return;
    }

    if (res.status === "OK") {
      banner.classList.add("result-ok");
      $("resCode").textContent = `OK · ${res.fault_code}`;
      $("resPa").textContent = `${fmtNum(res.physical_address)} B`;
      $("resPaHex").textContent = res.physical_address_hex || "";
    } else {
      banner.classList.add("result-fault");
      $("resCode").textContent = `FAULT · ${res.fault_code}`;
      $("resPa").textContent = "BLOCKED";
      $("resPaHex").textContent = res.candidate_address !== null
        ? `(chặn tại ${fmtNum(res.candidate_address)})`
        : "physical_address = None";
    }
    $("resMsg").textContent = res.message;
  }

  function renderTrace(res) {
    const list = $("traceList");
    $("traceStrategyBadge").textContent =
      state.strategy === "dict" ? "dict O(1)" : "linear O(S)";
    list.innerHTML = "";
    if (!res || !res.trace || !res.trace.length) {
      const li = document.createElement("li");
      li.className = "trace-empty";
      li.textContent = "Trace chi tiết 8 bước sẽ hiển thị tại đây sau mỗi lần dịch địa chỉ.";
      list.appendChild(li);
      return;
    }

    for (const step of res.trace) {
      const li = document.createElement("li");
      li.className = `trace-item ${step.passed ? "pass" : "fail"}`;

      const badge = document.createElement("span");
      badge.className = "trace-badge";
      badge.textContent = step.passed ? `B${step.step} PASS` : `B${step.step} FAIL`;

      const body = document.createElement("div");
      const stage = document.createElement("div");
      stage.className = "trace-stage";
      stage.textContent = step.stage;

      const detail = document.createElement("div");
      detail.className = "trace-detail";
      detail.textContent = step.detail;

      body.appendChild(stage);
      body.appendChild(detail);
      li.appendChild(badge);
      li.appendChild(body);
      list.appendChild(li);
    }
  }

  function createSvgEl(tag, attrs = {}) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) {
      el.setAttribute(k, String(v));
    }
    return el;
  }

  function attachTooltip(el, htmlText) {
    const tip = $("mapTooltip");
    const wrap = el.closest(".memory-map-wrap");
    el.addEventListener("mouseenter", (evt) => {
      tip.innerHTML = htmlText;
      tip.classList.remove("hidden");
      const rect = wrap.getBoundingClientRect();
      tip.style.left = `${Math.min(Math.max(evt.clientX - rect.left + 12, 8), rect.width - 250)}px`;
      tip.style.top = `${Math.max(evt.clientY - rect.top - 52, 4)}px`;
    });
    el.addEventListener("mousemove", (evt) => {
      const rect = wrap.getBoundingClientRect();
      tip.style.left = `${Math.min(Math.max(evt.clientX - rect.left + 12, 8), rect.width - 250)}px`;
      tip.style.top = `${Math.max(evt.clientY - rect.top - 52, 4)}px`;
    });
    el.addEventListener("mouseleave", () => {
      tip.classList.add("hidden");
    });
  }

  function renderMemoryMap() {
    const svg = $("memoryMapSvg");
    const a = state.analysis;
    svg.innerHTML = "";
    if (!a) return;

    const W = 760;
    const padX = 28;
    const barX = padX;
    const barW = W - padX * 2;
    const barY = 74;
    const barH = 74;
    const ram = a.physical_memory_size;
    const toX = (addr) => barX + (Math.max(0, Math.min(addr, ram)) / ram) * barW;

    // Defs: overlap hatch pattern
    const defs = createSvgEl("defs");
    const pat = createSvgEl("pattern", {
      id: "overlapHatch",
      width: 8,
      height: 8,
      patternUnits: "userSpaceOnUse",
      patternTransform: "rotate(45)",
    });
    pat.appendChild(createSvgEl("rect", { width: 8, height: 8, fill: "#dc2626", opacity: "0.85" }));
    pat.appendChild(createSvgEl("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "#ffffff", "stroke-width": 2 }));
    defs.appendChild(pat);
    svg.appendChild(defs);

    // Base RAM track (free space)
    svg.appendChild(
      createSvgEl("rect", {
        x: barX,
        y: barY,
        width: barW,
        height: barH,
        rx: 6,
        fill: "#e8edf3",
        stroke: "#94a3b8",
        "stroke-width": 1.2,
      })
    );

    // Draw free holes with tooltips
    for (const hole of a.free_intervals) {
      const x1 = toX(hole.start);
      const w = Math.max(toX(hole.end) - x1, 1);
      const rect = createSvgEl("rect", {
        x: x1,
        y: barY + 1,
        width: w,
        height: barH - 2,
        fill: "#edf2f7",
        opacity: "0.95",
      });
      attachTooltip(
        rect,
        `<strong>FREE HOLE</strong><br>Dải: [${fmtNum(hole.start)}, ${fmtNum(hole.end)})<br>Kích thước: ${fmtNum(hole.size)} B`
      );
      svg.appendChild(rect);
      if (w >= 46) {
        const t = createSvgEl("text", {
          x: x1 + w / 2,
          y: barY + barH / 2 + 4,
          "text-anchor": "middle",
          "font-size": 10.5,
          fill: "#64748b",
          "font-family": "ui-monospace, monospace",
        });
        t.textContent = `${fmtNum(hole.size)}B`;
        svg.appendChild(t);
      }
    }

    // Draw active valid segments
    const activeSegs = state.segments
      .filter((s) => s.valid && s.limit > 0)
      .sort((x, y) => x.base - y.base || x.segment_id - y.segment_id);

    for (const seg of activeSegs) {
      const clampedEnd = Math.min(seg.base + seg.limit, ram);
      if (seg.base >= ram) continue;
      const x1 = toX(seg.base);
      const w = Math.max(toX(clampedEnd) - x1, 3);
      const isSelected = state.selectedResult && state.selectedResult.segment_id === seg.segment_id;

      const rect = createSvgEl("rect", {
        x: x1,
        y: barY,
        width: w,
        height: barH,
        fill: segColor(seg),
        opacity: isSelected ? "1" : "0.88",
        stroke: isSelected ? "#0f172a" : "#ffffff",
        "stroke-width": isSelected ? "2.4" : "1.2",
      });
      attachTooltip(
        rect,
        `<strong>S${seg.segment_id} · ${seg.name}</strong><br>` +
        `Base: ${fmtNum(seg.base)} | Limit: ${fmtNum(seg.limit)}<br>` +
        `Vật lý: [${fmtNum(seg.base)}, ${fmtNum(seg.base + seg.limit)})<br>` +
        `Quyền: ${seg.permissions} | Ring: ${seg.privilege}`
      );
      svg.appendChild(rect);

      if (w >= 42) {
        const lbl = createSvgEl("text", {
          x: x1 + w / 2,
          y: barY + 30,
          "text-anchor": "middle",
          "font-size": 11.5,
          "font-weight": "700",
          fill: "#ffffff",
          "font-family": "ui-monospace, monospace",
        });
        lbl.textContent = `S${seg.segment_id}`;
        svg.appendChild(lbl);

        const sub = createSvgEl("text", {
          x: x1 + w / 2,
          y: barY + 46,
          "text-anchor": "middle",
          "font-size": 9.5,
          fill: "#e2e8f0",
          "font-family": "ui-monospace, monospace",
        });
        if (w >= 86) {
          sub.textContent = seg.name.slice(0, 11);
        } else if (w >= 68) {
          sub.textContent = seg.name.length > 9 ? seg.name.split("_")[0].slice(0, 9) : seg.name;
        } else {
          sub.textContent = seg.permissions;
        }
        svg.appendChild(sub);

        if (w >= 72) {
          const perm = createSvgEl("text", {
            x: x1 + w / 2,
            y: barY + 61,
            "text-anchor": "middle",
            "font-size": 9,
            fill: "#cbd5e1",
            "font-family": "ui-monospace, monospace",
          });
          perm.textContent = seg.privilege === "KERNEL" ? `${seg.permissions} · K` : seg.permissions;
          svg.appendChild(perm);
        }
      }
    }

    // Draw overlap stripes on top
    for (const ov of a.overlaps) {
      const x1 = toX(ov.overlap_start);
      const w = Math.max(toX(ov.overlap_end) - x1, 4);
      const rect = createSvgEl("rect", {
        x: x1,
        y: barY,
        width: w,
        height: barH,
        fill: "url(#overlapHatch)",
        stroke: "#7f1d1d",
        "stroke-width": 1.6,
      });
      attachTooltip(
        rect,
        `<strong>CẢNH BÁO CHỒNG LẤN</strong><br>` +
        `S${ov.segment_a} (${ov.name_a}) ∩ S${ov.segment_b} (${ov.name_b})<br>` +
        `Vùng: [${fmtNum(ov.overlap_start)}, ${fmtNum(ov.overlap_end)}) (${fmtNum(ov.overlap_size)} B)`
      );
      svg.appendChild(rect);
    }

    // Axis ticks (0, 25%, 50%, 75%, 100%)
    const ticks = [0, 0.25, 0.5, 0.75, 1];
    for (const frac of ticks) {
      const val = Math.round(ram * frac);
      const x = toX(val);
      svg.appendChild(
        createSvgEl("line", {
          x1: x,
          y1: barY + barH,
          x2: x,
          y2: barY + barH + 8,
          stroke: "#64748b",
          "stroke-width": 1,
        })
      );
      const tx = createSvgEl("text", {
        x,
        y: barY + barH + 24,
        "text-anchor": frac === 0 ? "start" : frac === 1 ? "end" : "middle",
        "font-size": 11,
        fill: "#475569",
        "font-family": "ui-monospace, monospace",
      });
      tx.textContent = `${fmtNum(val)}`;
      svg.appendChild(tx);
    }

    // Highlight active translated/faulted address pointer
    const res = state.selectedResult;
    if (res) {
      const targetAddr = res.physical_address !== null ? res.physical_address : res.candidate_address;
      if (targetAddr !== null && targetAddr !== undefined) {
        const clamped = Math.max(0, Math.min(targetAddr, ram));
        const px = toX(clamped);
        const isOk = res.status === "OK";
        const color = isOk ? "#059669" : "#b91c1c";

        svg.appendChild(
          createSvgEl("line", {
            x1: px,
            y1: 36,
            x2: px,
            y2: barY + barH + 2,
            stroke: color,
            "stroke-width": 2.4,
            "stroke-dasharray": isOk ? "none" : "4 3",
          })
        );
        svg.appendChild(
          createSvgEl("circle", {
            cx: px,
            cy: 34,
            r: 6.5,
            fill: color,
            stroke: "#ffffff",
            "stroke-width": 2,
          })
        );

        const labelText = isOk
          ? `PA = ${fmtNum(targetAddr)} (${res.physical_address_hex})`
          : `BỊ CHẶN · ${fmtNum(targetAddr)}${targetAddr >= ram ? " (>RAM)" : ""}`;
        const pillW = Math.max(118, labelText.length * 6.8 + 14);
        const pillX = Math.max(8, Math.min(px - pillW / 2, W - pillW - 8));

        svg.appendChild(
          createSvgEl("rect", {
            x: pillX,
            y: 6,
            width: pillW,
            height: 22,
            rx: 5,
            fill: color,
          })
        );
        const pillTxt = createSvgEl("text", {
          x: pillX + pillW / 2,
          y: 20.5,
          "text-anchor": "middle",
          "font-size": 10.5,
          "font-weight": "700",
          fill: "#ffffff",
          "font-family": "ui-monospace, monospace",
        });
        pillTxt.textContent = labelText;
        svg.appendChild(pillTxt);
      }
    }

    // Bottom detail tags
    const details = $("mapDetails");
    details.innerHTML = "";
    if (a.overlaps.length) {
      for (const ov of a.overlaps) {
        const span = document.createElement("span");
        span.innerHTML = `<strong style="color:#b91c1c">Overlap:</strong> S${ov.segment_a} ∩ S${ov.segment_b} = [${fmtNum(ov.overlap_start)}, ${fmtNum(ov.overlap_end)})`;
        details.appendChild(span);
      }
    }
    if (a.out_of_ram_segments.length) {
      const span = document.createElement("span");
      span.innerHTML = `<strong style="color:#b91c1c">Vượt RAM:</strong> Segment ${a.out_of_ram_segments.join(", ")}`;
      details.appendChild(span);
    }
    const inactive = state.segments.filter((s) => !s.valid || s.limit === 0);
    if (inactive.length) {
      const span = document.createElement("span");
      span.textContent =
        "Không chiếm RAM: " +
        inactive.map((s) => `S${s.segment_id} (${!s.valid ? "valid=0" : "limit=0"})`).join(", ");
      details.appendChild(span);
    }
  }

  function renderSegmentTable() {
    const body = $("segmentTableBody");
    body.innerHTML = "";
    const sorted = [...state.segments].sort((a, b) => a.segment_id - b.segment_id);
    for (const seg of sorted) {
      const tr = document.createElement("tr");
      const lastValid = seg.limit > 0 ? fmtNum(seg.base + seg.limit - 1) : "— (rỗng)";
      tr.innerHTML = `
        <td class="mono"><strong>S${seg.segment_id}</strong></td>
        <td>${seg.name}</td>
        <td class="mono">${fmtNum(seg.base)}</td>
        <td class="mono">${fmtNum(seg.limit)}</td>
        <td class="mono">${lastValid}</td>
        <td class="mono"><span class="badge badge-neutral">${seg.permissions}</span></td>
        <td>${seg.valid ? '<span class="badge badge-ok">1</span>' : '<span class="badge badge-fault">0</span>'}</td>
        <td>${seg.privilege === "KERNEL" ? '<span class="badge badge-warn">KERNEL</span>' : '<span class="badge badge-neutral">USER</span>'}</td>
        <td><button type="button" class="btn-danger-sm" data-del-id="${seg.segment_id}">Xóa</button></td>
      `;
      body.appendChild(tr);
    }

    body.querySelectorAll("[data-del-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.getAttribute("data-del-id"));
        if (state.segments.length <= 1) {
          showAlert("Bảng segment phải còn ít nhất 1 dòng.");
          return;
        }
        state.segments = state.segments.filter((s) => s.segment_id !== id);
        await refreshAnalysisAndBatch();
      });
    });
  }

  function renderBatchTable() {
    const body = $("batchTableBody");
    body.innerHTML = "";
    const okCount = state.results.filter((r) => r.status === "OK").length;
    $("batchSummaryPill").textContent = `${okCount} / ${state.results.length} OK`;

    const filter = state.filter;
    const filtered = state.results.filter((r) => {
      if (filter === "ALL") return true;
      if (filter === "OK") return r.status === "OK";
      if (filter === "FAULT") return r.status !== "OK";
      return r.fault_code === filter;
    });

    for (const res of filtered) {
      const tr = document.createElement("tr");
      tr.className = "clickable";
      if (state.selectedResult && state.selectedResult.request_id === res.request_id) {
        tr.classList.add("selected");
      }
      const badgeCls = res.status === "OK" ? "badge-ok" : "badge-fault";
      const logDisplay =
        res.segment_id !== null && res.offset !== null
          ? `<${res.segment_id}, ${res.offset}>`
          : "(invalid)";
      const paDisplay =
        res.physical_address !== null
          ? `${fmtNum(res.physical_address)} (${res.physical_address_hex})`
          : "NONE";

      tr.innerHTML = `
        <td class="mono">${res.request_id}</td>
        <td class="mono">${logDisplay}</td>
        <td class="mono">${res.access_mode}</td>
        <td class="mono">${res.caller_mode}</td>
        <td><span class="badge ${badgeCls}">${res.status}</span></td>
        <td class="mono">${res.fault_code}</td>
        <td>${res.segment_name || "—"}</td>
        <td class="mono">${paDisplay}</td>
        <td>${res.message}</td>
      `;
      tr.addEventListener("click", () => {
        state.selectedResult = res;
        $("inputSegId").value = res.segment_id ?? "";
        $("inputOffset").value = res.offset ?? "";
        if (["R", "W", "X"].includes(res.access_mode)) $("inputAccess").value = res.access_mode;
        if (["USER", "KERNEL"].includes(res.caller_mode)) $("inputCaller").value = res.caller_mode;
        renderResultBanner(res);
        renderTrace(res);
        renderMemoryMap();
        renderBatchTable();
      });
      body.appendChild(tr);
    }

    if (!filtered.length) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td colspan="9" style="text-align:center;color:#64748b;padding:18px;">Không có kết quả nào khớp bộ lọc "${filter}".</td>`;
      body.appendChild(tr);
    }
  }

  async function runSingleTranslate() {
    showAlert("");
    try {
      const data = await apiJson("/api/translate", {
        method: "POST",
        body: JSON.stringify({
          ram_size: state.ramSize,
          strict: state.strict,
          strategy: state.strategy,
          segments: state.segments,
          request: {
            request_id: "MANUAL",
            segment_id: $("inputSegId").value,
            offset: $("inputOffset").value,
            access_mode: $("inputAccess").value,
            caller_mode: $("inputCaller").value,
          },
        }),
      });
      state.analysis = data.analysis;
      state.selectedResult = data.result;
      renderMetrics();
      renderResultBanner(data.result);
      renderTrace(data.result);
      renderMemoryMap();
      renderBatchTable();
    } catch (err) {
      showAlert(`Lỗi dịch địa chỉ: ${err.message}`);
    }
  }

  async function refreshAnalysisAndBatch(selectFirst = false) {
    showAlert("");
    try {
      const data = await apiJson("/api/batch", {
        method: "POST",
        body: JSON.stringify({
          ram_size: state.ramSize,
          strict: state.strict,
          strategy: state.strategy,
          segments: state.segments,
          requests: state.requests,
        }),
      });
      state.analysis = data.analysis;
      state.results = data.results;
      state.lastBatchCsv = data.csv || "";
      if (selectFirst && state.results.length) {
        state.selectedResult = state.results[0];
        $("inputSegId").value = state.selectedResult.segment_id ?? "0";
        $("inputOffset").value = state.selectedResult.offset ?? "0";
        if (["R", "W", "X"].includes(state.selectedResult.access_mode)) {
          $("inputAccess").value = state.selectedResult.access_mode;
        }
        if (["USER", "KERNEL"].includes(state.selectedResult.caller_mode)) {
          $("inputCaller").value = state.selectedResult.caller_mode;
        }
      }
      renderMetrics();
      renderSegmentTable();
      renderBatchTable();
      renderResultBanner(state.selectedResult);
      renderTrace(state.selectedResult);
      renderMemoryMap();
    } catch (err) {
      showAlert(`Lỗi kiểm tra bảng segment / batch: ${err.message}`);
    }
  }

  async function applyPreset(presetId) {
    const preset = state.presets.find((p) => p.id === presetId);
    if (!preset) return;
    state.currentPresetId = preset.id;
    state.ramSize = preset.ram_size;
    state.strict = preset.strict;
    state.segments = structuredClone(preset.segments);
    state.requests = structuredClone(preset.requests);
    $("ramSizeInput").value = state.ramSize;
    $("strictModeToggle").checked = state.strict;
    await refreshAnalysisAndBatch(true);
  }

  function wireEvents() {
    // Tabs
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-tab");
        document.querySelectorAll(".tab-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        document.querySelectorAll(".tab-pane").forEach((p) => {
          p.classList.toggle("active", p.id === target);
        });
      });
    });

    $("presetSelect").addEventListener("change", (e) => applyPreset(e.target.value));
    $("btnResetPreset").addEventListener("click", () => applyPreset(state.currentPresetId));

    $("ramSizeInput").addEventListener("change", async (e) => {
      const val = Number(e.target.value);
      if (val >= 64) {
        state.ramSize = Math.floor(val);
        await refreshAnalysisAndBatch();
      }
    });

    $("strictModeToggle").addEventListener("change", async (e) => {
      state.strict = e.target.checked;
      await refreshAnalysisAndBatch();
    });

    $("lookupStrategy").addEventListener("change", async (e) => {
      state.strategy = e.target.value;
      await refreshAnalysisAndBatch();
    });

    $("translateForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      await runSingleTranslate();
    });

    document.querySelectorAll("[data-quick]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const q = JSON.parse(btn.getAttribute("data-quick"));
        $("inputSegId").value = q.s;
        $("inputOffset").value = q.d;
        $("inputAccess").value = q.a;
        $("inputCaller").value = q.c;
        await runSingleTranslate();
      });
    });

    $("btnRunBatch").addEventListener("click", () => refreshAnalysisAndBatch());
    $("filterFault").addEventListener("change", (e) => {
      state.filter = e.target.value;
      renderBatchTable();
    });

    // Export CSV
    $("btnExportCsv").addEventListener("click", () => {
      if (!state.lastBatchCsv) return;
      const blob = new Blob([state.lastBatchCsv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `trace_${state.currentPresetId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    });

    // Upload requests CSV
    $("reqCsvFile").addEventListener("change", async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const text = await file.text();
      try {
        const data = await apiJson("/api/batch", {
          method: "POST",
          body: JSON.stringify({
            ram_size: state.ramSize,
            strict: state.strict,
            strategy: state.strategy,
            segments: state.segments,
            requests_csv: text,
          }),
        });
        state.results = data.results;
        state.analysis = data.analysis;
        state.lastBatchCsv = data.csv || "";
        state.requests = data.results.map((r) => ({
          request_id: r.request_id,
          segment_id: r.segment_id === null ? "" : String(r.segment_id),
          offset: r.offset === null ? "" : String(r.offset),
          access_mode: r.access_mode,
          caller_mode: r.caller_mode,
        }));
        state.selectedResult = state.results[0] || null;
        renderMetrics();
        renderBatchTable();
        renderResultBanner(state.selectedResult);
        renderTrace(state.selectedResult);
        renderMemoryMap();
        showAlert("");
      } catch (err) {
        showAlert(`Lỗi nạp requests CSV: ${err.message}`);
      }
      e.target.value = "";
    });

    // Upload segments CSV
    $("segCsvFile").addEventListener("change", async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const text = await file.text();
      try {
        const analyzed = await apiJson("/api/analyze", {
          method: "POST",
          body: JSON.stringify({
            ram_size: state.ramSize,
            strict: state.strict,
            segments_csv: text,
          }),
        });
        state.segments = analyzed.entries;
        await refreshAnalysisAndBatch(true);
      } catch (err) {
        showAlert(`Lỗi nạp segments CSV: ${err.message}`);
      }
      e.target.value = "";
    });

    // Add/update segment
    $("addSegmentForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = Number($("segNewId").value);
      const entry = {
        segment_id: id,
        name: $("segNewName").value.trim() || `SEG_${id}`,
        base: Number($("segNewBase").value),
        limit: Number($("segNewLimit").value),
        permissions: $("segNewPerm").value.trim().toUpperCase(),
        valid: $("segNewValid").value === "1",
        privilege: $("segNewPriv").value,
      };
      const existingIdx = state.segments.findIndex((s) => s.segment_id === id);
      const backup = structuredClone(state.segments);
      if (existingIdx >= 0) {
        state.segments[existingIdx] = entry;
      } else {
        state.segments.push(entry);
      }
      try {
        await apiJson("/api/analyze", {
          method: "POST",
          body: JSON.stringify({
            ram_size: state.ramSize,
            strict: state.strict,
            segments: state.segments,
          }),
        });
        await refreshAnalysisAndBatch();
      } catch (err) {
        state.segments = backup;
        showAlert(`Không thể lưu segment: ${err.message}`);
      }
    });
  }

  async function init() {
    wireEvents();
    try {
      const data = await apiJson("/api/presets");
      state.presets = data.presets || [];
      const sel = $("presetSelect");
      sel.innerHTML = "";
      for (const p of state.presets) {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.title;
        sel.appendChild(opt);
      }
      if (state.presets.length) {
        await applyPreset(state.presets[0].id);
      }
      $("backendStatus").textContent = "API OK";
    } catch (err) {
      $("backendStatus").textContent = "API ERR";
      $("backendStatus").style.background = "#fef2f2";
      $("backendStatus").style.color = "#b91c1c";
      $("backendStatus").style.borderColor = "#fecaca";
      showAlert(`Không thể kết nối backend Python (${err.message}). Hãy chạy: python3 -m src.server`);
    }
  }

  init();
})();
