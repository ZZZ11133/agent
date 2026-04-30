const state = {
  result: null,
  activeListing: 0,
};

const els = {
  form: document.querySelector("#analyzeForm"),
  platform: document.querySelector("#platformSelect"),
  fileInput: document.querySelector("#fileInput"),
  fileList: document.querySelector("#fileList"),
  notes: document.querySelector("#notesInput"),
  audience: document.querySelector("#audienceInput"),
  runButton: document.querySelector("#runButton"),
  loadSample: document.querySelector("#loadSampleButton"),
  empty: document.querySelector("#emptyState"),
  result: document.querySelector("#resultView"),
  qaScore: document.querySelector("#qaScore"),
  qaStatus: document.querySelector("#qaStatus"),
  healthDot: document.querySelector("#healthDot"),
  healthText: document.querySelector("#healthText"),
  panels: {
    facts: document.querySelector("#factsPanel"),
    compliance: document.querySelector("#compliancePanel"),
    copy: document.querySelector("#copyPanel"),
    qa: document.querySelector("#qaPanel"),
    trace: document.querySelector("#tracePanel"),
  },
};

init();

async function init() {
  bindEvents();
  await Promise.all([loadPlatforms(), checkHealth()]);
}

function bindEvents() {
  els.fileInput.addEventListener("change", renderFiles);
  els.form.addEventListener("submit", runAnalyze);
  els.loadSample.addEventListener("click", loadSample);
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => switchTab(button.dataset.tab));
  });
}

async function checkHealth() {
  try {
    const response = await fetch("/api/health");
    if (!response.ok) throw new Error("health check failed");
    els.healthDot.classList.add("ok");
    els.healthText.textContent = "服务已连接";
  } catch {
    els.healthDot.classList.add("error");
    els.healthText.textContent = "服务未连接";
  }
}

async function loadPlatforms() {
  const response = await fetch("/api/platforms");
  const platforms = await response.json();
  els.platform.innerHTML = platforms
    .map((platform) => `<option value="${escapeHtml(platform.id)}">${escapeHtml(platform.name)}</option>`)
    .join("");
}

function renderFiles() {
  const files = Array.from(els.fileInput.files || []);
  els.fileList.innerHTML = files
    .map((file) => `<li><span>${escapeHtml(file.name)}</span><small>${formatBytes(file.size)}</small></li>`)
    .join("");
}

function loadSample() {
  els.notes.value = [
    "Product Name: Stainless Steel Insulated Travel Tumbler",
    "Brand: Northpeak Home",
    "Category: food_contact",
    "Material: 304 stainless steel, BPA-free PP lid, silicone seal",
    "Dimensions: 8.2 x 8.2 x 20.5 cm",
    "Weight: 320 g",
    "Color: matte black, silver",
    "Package Includes: 1 tumbler, 1 lid, 1 straw, 1 cleaning brush",
    "Certification: LFGB, FDA food contact",
    "Use Case: travel, office, outdoor hydration",
    "Warning: not for microwave use",
  ].join("\n");
  els.audience.value = "commuters, office users, and outdoor shoppers";
}

async function runAnalyze(event) {
  event.preventDefault();
  els.runButton.disabled = true;
  els.runButton.innerHTML = '<span class="button-icon">...</span> 处理中';

  const formData = new FormData();
  formData.append("platform", els.platform.value);
  formData.append("target_audience", els.audience.value);
  formData.append("notes", els.notes.value);
  formData.append("locales", getSelectedLocales().join(","));
  Array.from(els.fileInput.files || []).forEach((file) => formData.append("files", file));

  try {
    const response = await fetch("/api/analyze", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      const text = await response.text();
      throw new Error(text || "Analyze failed");
    }
    state.result = await response.json();
    state.activeListing = 0;
    renderResult();
  } catch (error) {
    showError(error);
  } finally {
    els.runButton.disabled = false;
    els.runButton.innerHTML = '<span class="button-icon">▶</span> 开始审核生成';
  }
}

function getSelectedLocales() {
  const selected = Array.from(document.querySelectorAll(".locale-grid input:checked")).map((input) => input.value);
  return selected.length ? selected : ["en-US"];
}

function renderResult() {
  const result = state.result;
  els.empty.classList.add("hidden");
  els.result.classList.remove("hidden");
  els.qaScore.textContent = result.qa.score;
  els.qaStatus.textContent = result.qa.status;
  els.qaStatus.className = `status-pill ${result.qa.status}`;

  renderFacts(result.facts);
  renderCompliance(result.compliance);
  renderCopy(result.listings);
  renderQA(result.qa);
  renderTrace(result.agent_trace);
  switchTab("facts");
}

function renderFacts(facts) {
  const rows = [
    ["商品名", facts.product_name],
    ["品牌", facts.brand || "未识别"],
    ["类目", facts.category],
    ["材质", facts.materials.join(", ")],
    ["尺寸", facts.dimensions],
    ["重量", facts.weight],
    ["颜色", facts.colors.join(", ")],
    ["适配对象", facts.compatible_with.join(", ")],
    ["使用场景", facts.use_cases.join(", ")],
    ["包装清单", facts.package_includes.join(", ")],
    ["认证", facts.certifications.join(", ")],
    ["置信度", `${Math.round(facts.source_confidence * 100)}%`],
  ];
  els.panels.facts.innerHTML = `
    <div class="section-box">
      <div class="section-title">
        <h2>抽取字段</h2>
        <span class="risk-pill">${facts.missing_fields.length ? "需补充" : "字段完整"}</span>
      </div>
      <div class="data-grid">
        ${rows.map(([label, value]) => dataItem(label, value || "未提供")).join("")}
      </div>
    </div>
    <div class="section-box">
      <div class="section-title"><h2>证据片段</h2></div>
      <ul class="check-list">${(facts.evidence || []).map((item) => `<li class="check-item">${escapeHtml(item)}</li>`).join("") || "<li class='check-item muted'>暂无证据片段</li>"}</ul>
    </div>
  `;
}

function renderCompliance(compliance) {
  const issues = compliance.issues || [];
  els.panels.compliance.innerHTML = `
    <div class="section-box">
      <div class="section-title">
        <h2>${escapeHtml(compliance.platform_name)}</h2>
        <span class="risk-pill">Risk ${compliance.risk_score}</span>
      </div>
      <p class="muted">${escapeHtml(compliance.policy_summary || "")}</p>
    </div>
    <div class="section-box">
      <div class="section-title"><h2>问题清单</h2><span>${issues.length} 项</span></div>
      <ul class="issue-list">
        ${
          issues.length
            ? issues.map(renderIssue).join("")
            : "<li class='issue-item'><strong>未发现明显合规问题</strong><p class='muted'>发布前仍建议人工确认平台最新政策。</p></li>"
        }
      </ul>
    </div>
    <div class="section-box">
      <div class="data-grid">
        ${dataItem("必填字段", compliance.required_fields.join(", ") || "无")}
        ${dataItem("缺失字段", compliance.missing_required_fields.join(", ") || "无")}
        ${dataItem("可能需要认证", compliance.certifications_needed.join(", ") || "无")}
        ${dataItem("敏感词", compliance.prohibited_terms_found.join(", ") || "无")}
      </div>
    </div>
  `;
}

function renderIssue(issue) {
  return `
    <li class="issue-item">
      <header>
        <strong>${escapeHtml(issue.title)}</strong>
        <span class="level-pill ${escapeHtml(issue.level)}">${escapeHtml(issue.level)}</span>
      </header>
      <p>${escapeHtml(issue.detail)}</p>
      <p class="muted">${escapeHtml(issue.suggestion)}</p>
    </li>
  `;
}

function renderCopy(listings) {
  const listing = listings[state.activeListing] || listings[0];
  if (!listing) {
    els.panels.copy.innerHTML = "<div class='section-box'>暂无文案</div>";
    return;
  }
  els.panels.copy.innerHTML = `
    <div class="copy-layout">
      <div class="locale-tabs">
        ${listings
          .map(
            (item, index) =>
              `<button class="tab ${index === state.activeListing ? "active" : ""}" type="button" data-listing="${index}">${escapeHtml(item.locale)}</button>`
          )
          .join("")}
      </div>
      <div class="section-box">
        <div class="section-title">
          <h2>标题</h2>
          <button class="copy-button" type="button" data-copy="title">复制</button>
        </div>
        <p class="listing-title" id="copyTitle">${escapeHtml(listing.title)}</p>
      </div>
      <div class="section-box">
        <div class="section-title"><h2>五点描述</h2></div>
        <ol class="bullet-list">${listing.bullets.map((bullet) => `<li>${escapeHtml(bullet)}</li>`).join("")}</ol>
      </div>
      <div class="section-box">
        <div class="section-title"><h2>搜索关键词</h2></div>
        <div class="keyword-row">${listing.search_terms.map((term) => `<span class="keyword">${escapeHtml(term)}</span>`).join("")}</div>
      </div>
      <div class="section-box">
        <div class="section-title"><h2>属性</h2></div>
        <div class="attributes">${Object.entries(listing.attributes).map(([key, value]) => dataItem(key, value)).join("")}</div>
      </div>
      <div class="section-box">
        <div class="section-title">
          <h2>详情页 HTML</h2>
          <button class="copy-button" type="button" data-copy="html">复制</button>
        </div>
        <pre class="raw-json" id="copyHtml">${escapeHtml(listing.description_html)}</pre>
      </div>
    </div>
  `;
  els.panels.copy.querySelectorAll("[data-listing]").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeListing = Number(button.dataset.listing);
      renderCopy(state.result.listings);
    });
  });
  els.panels.copy.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", () => {
      const value = button.dataset.copy === "html" ? listing.description_html : listing.title;
      navigator.clipboard?.writeText(value);
    });
  });
}

function renderQA(qa) {
  els.panels.qa.innerHTML = `
    <div class="section-box">
      <div class="section-title"><h2>质检结果</h2><span class="status-pill ${qa.status}">${qa.status}</span></div>
      <ul class="check-list">
        ${qa.checks.map(renderCheck).join("")}
      </ul>
    </div>
    <div class="section-box">
      <div class="section-title"><h2>修改建议</h2></div>
      <ul class="check-list">
        ${
          qa.revision_suggestions.length
            ? qa.revision_suggestions.map((item) => `<li class="check-item">${escapeHtml(item)}</li>`).join("")
            : "<li class='check-item muted'>暂无修改建议</li>"
        }
      </ul>
    </div>
    <div class="section-box">
      <div class="section-title">
        <h2>完整 JSON</h2>
        <button class="copy-button" type="button" id="copyJsonButton">复制</button>
      </div>
      <pre class="raw-json">${escapeHtml(JSON.stringify(state.result, null, 2))}</pre>
    </div>
  `;
  document.querySelector("#copyJsonButton").addEventListener("click", () => {
    navigator.clipboard?.writeText(JSON.stringify(state.result, null, 2));
  });
}

function renderCheck(check) {
  return `
    <li class="check-item">
      <header>
        <strong>${escapeHtml(check.name)}</strong>
        <span class="level-pill ${check.passed ? "info" : "medium"}">${check.passed ? "pass" : "review"}</span>
      </header>
      <p class="muted">${escapeHtml(check.detail)}</p>
    </li>
  `;
}

function renderTrace(trace) {
  els.panels.trace.innerHTML = `
    <div class="section-box">
      <div class="section-title"><h2>Agent 链路</h2></div>
      <ol class="trace-list">
        ${trace
          .map(
            (step) => `
              <li class="trace-item">
                <header><strong>${escapeHtml(step.agent)}</strong><span>${step.duration_ms} ms</span></header>
                <p class="muted">${escapeHtml(step.summary)}</p>
              </li>
            `
          )
          .join("")}
      </ol>
    </div>
  `;
}

function switchTab(name) {
  document.querySelectorAll(".tab-row .tab").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === name);
  });
  Object.entries(els.panels).forEach(([key, panel]) => {
    panel.classList.toggle("hidden", key !== name);
  });
}

function showError(error) {
  els.empty.classList.add("hidden");
  els.result.classList.remove("hidden");
  els.qaScore.textContent = "!";
  els.qaStatus.textContent = "error";
  els.qaStatus.className = "status-pill blocked";
  Object.values(els.panels).forEach((panel) => panel.classList.add("hidden"));
  els.panels.facts.classList.remove("hidden");
  els.panels.facts.innerHTML = `
    <div class="section-box">
      <h2>请求失败</h2>
      <p class="muted">${escapeHtml(error.message || String(error))}</p>
    </div>
  `;
}

function dataItem(label, value) {
  return `<div class="data-item"><small>${escapeHtml(label)}</small><strong>${escapeHtml(String(value || "未提供"))}</strong></div>`;
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / Math.pow(1024, index)).toFixed(index ? 1 : 0)} ${units[index]}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
