"use strict";

/* BD Civic MCP dashboard.
   - Tool picker + form are generated from GET /api/tools (MCP inputSchema).
   - If the API is unreachable, a hardcoded fallback tool list keeps the UI
     explorable and the status pill explains what happened.
   - No external requests except to the same-origin API. */

const API_BASE = (() => {
  const override = new URLSearchParams(window.location.search).get("api");
  if (override) return override.replace(/\/+$/, "");
  if (window.location.protocol === "file:") return "http://localhost:8000";
  return ""; // same origin
})();

const I18N = {
  en: {
    tagline: "Open-source MCP server for Bangladesh civic data",
    language: "Language",
    heroHeading: "Try the civic tools",
    heroText:
      "Pick a tool, fill the form generated from its MCP input schema, and run it " +
      "against the live API. The same tools plug into any MCP client " +
      "(Claude Desktop, Cursor, …) over stdio.",
    honestyTitle: "Honest data labels:",
    honestyText:
      "some tools return demo / simulated estimates and say so in their output. " +
      "Nothing here is an official government feed — always verify emergency, " +
      "flood and exam information with official sources.",
    tryExample: "Try:",
    playground: "Tools playground",
    chooseTool: "Choose a tool",
    runTool: "Run tool",
    running: "Running…",
    apiKey: "API key (only if the server requires one)",
    result: "Result",
    copyJson: "Copy JSON",
    copied: "Copied!",
    copy: "Copy",
    resultPlaceholder:
      "Run a tool and its answer will appear here — a readable summary first, " +
      "then the full JSON exactly as the MCP tool returned it.",
    rawJson: "Raw JSON",
    useInClient: "Use it in your MCP client",
    mcpText:
      "Install the package, then add this to your MCP client config " +
      "(e.g. Claude Desktop's claude_desktop_config.json). The MCP server itself " +
      "has zero dependencies — FastAPI is only needed for this web playground.",
    mcpNote:
      "Installed from a checkout? Run pip install . first. If your client needs a " +
      "full path, point \"command\" at the bd-civic-mcp executable in your venv. " +
      "See the README for the exact entry point of your version.",
    httpApi: "HTTP API",
    allTools: "All tools",
    footerNote:
      "built for Bangladesh civic data. Demo/simulated values are labelled in " +
      "tool output; verify critical information with official sources.",
    apiOnline: "API online",
    apiOffline: "API offline — fallback tool list",
    apiChecking: "Checking API…",
    fallbackNote:
      "Could not reach /api/tools, so this is the built-in fallback list. " +
      "Start the API (uvicorn bd_civic_mcp.api:app --port 8000) and reload to run tools.",
    liveNote: "Tools loaded live from /api/tools.",
    noInputs: "This tool needs no inputs — just run it.",
    simulated: "Demo / simulated data",
    source: "Source",
    requestFailed: "Request failed",
    networkError:
      "Could not reach the API. Is it running? Try: uvicorn bd_civic_mcp.api:app --port 8000",
    required: "required",
  },
  bn: {
    tagline: "বাংলাদেশের নাগরিক তথ্যের জন্য ওপেন-সোর্স MCP সার্ভার",
    language: "ভাষা",
    heroHeading: "নাগরিক টুলগুলো ব্যবহার করে দেখুন",
    heroText:
      "একটি টুল বেছে নিন, তার MCP ইনপুট স্কিমা থেকে তৈরি ফর্মটি পূরণ করুন এবং " +
      "লাইভ API-তে চালান। একই টুল যেকোনো MCP ক্লায়েন্টে (Claude Desktop, Cursor, …) " +
      "stdio দিয়ে যুক্ত করা যায়।",
    honestyTitle: "সৎ ডেটা লেবেল:",
    honestyText:
      "কিছু টুল ডেমো / সিমুলেটেড অনুমান দেয় এবং আউটপুটে তা উল্লেখ করে। " +
      "এখানে কিছুই সরকারি অফিসিয়াল ফিড নয় — জরুরি, বন্যা ও পরীক্ষার তথ্য " +
      "সবসময় অফিসিয়াল সূত্রে যাচাই করুন।",
    tryExample: "উদাহরণ:",
    playground: "টুলস প্লেগ্রাউন্ড",
    chooseTool: "একটি টুল বেছে নিন",
    runTool: "টুল চালান",
    running: "চলছে…",
    apiKey: "API কী (শুধু সার্ভার চাইলে)",
    result: "ফলাফল",
    copyJson: "JSON কপি করুন",
    copied: "কপি হয়েছে!",
    copy: "কপি",
    resultPlaceholder:
      "একটি টুল চালালে তার উত্তর এখানে দেখা যাবে — প্রথমে সহজ সারসংক্ষেপ, " +
      "তারপর MCP টুলের হুবহু JSON।",
    rawJson: "কাঁচা JSON",
    useInClient: "আপনার MCP ক্লায়েন্টে ব্যবহার করুন",
    mcpText:
      "প্যাকেজটি ইনস্টল করে MCP ক্লায়েন্টের কনফিগে এটি যোগ করুন " +
      "(যেমন Claude Desktop-এর claude_desktop_config.json)। MCP সার্ভারটির নিজের " +
      "কোনো ডিপেন্ডেন্সি নেই — FastAPI শুধু এই ওয়েব প্লেগ্রাউন্ডের জন্য লাগে।",
    mcpNote:
      "চেকআউট থেকে ইনস্টল করছেন? আগে pip install . চালান। ক্লায়েন্টে পুরো পাথ " +
      "লাগলে \"command\"-এ venv-এর bd-civic-mcp এক্সিকিউটেবল দিন। " +
      "আপনার সংস্করণের সঠিক এন্ট্রি পয়েন্ট README-তে দেখুন।",
    httpApi: "HTTP API",
    allTools: "সব টুল",
    footerNote:
      "বাংলাদেশের নাগরিক তথ্যের জন্য তৈরি। ডেমো/সিমুলেটেড মান টুলের আউটপুটে " +
      "লেবেল করা থাকে; গুরুত্বপূর্ণ তথ্য অফিসিয়াল সূত্রে যাচাই করুন।",
    apiOnline: "API চালু আছে",
    apiOffline: "API বন্ধ — ফলব্যাক টুল তালিকা",
    apiChecking: "API যাচাই হচ্ছে…",
    fallbackNote:
      "/api/tools-এ পৌঁছানো যায়নি, তাই এটি বিল্ট-ইন ফলব্যাক তালিকা। " +
      "API চালু করে (uvicorn bd_civic_mcp.api:app --port 8000) পেজটি রিলোড করুন।",
    liveNote: "টুলগুলো /api/tools থেকে লাইভ লোড হয়েছে।",
    noInputs: "এই টুলের কোনো ইনপুট লাগে না — শুধু চালান।",
    simulated: "ডেমো / সিমুলেটেড ডেটা",
    source: "সূত্র",
    requestFailed: "অনুরোধ ব্যর্থ হয়েছে",
    networkError:
      "API-তে পৌঁছানো যায়নি। এটি কি চলছে? চালান: uvicorn bd_civic_mcp.api:app --port 8000",
    required: "আবশ্যক",
  },
};

/* Fallback catalogue, used only when /api/tools is unreachable.
   Schemas are best-effort mirrors of the real tools. */
function strProp(description, def) {
  const prop = { type: "string", description };
  if (def !== undefined) prop.default = def;
  return prop;
}
const LANG_PROP = { type: "string", enum: ["en", "bn", "banglish"], default: "en", description: "Response language" };

const FALLBACK_TOOLS = [
  { name: "get_weather", description: "Current weather for a Bangladesh city/district.",
    inputSchema: { type: "object", properties: { city: strProp("City or district name", "Dhaka"), lang: LANG_PROP }, required: ["city"] } },
  { name: "get_air_quality", description: "Air quality index (AQI) for a city.",
    inputSchema: { type: "object", properties: { city: strProp("City name", "Dhaka"), lang: LANG_PROP }, required: ["city"] } },
  { name: "get_load_shedding_risk", description: "Estimated load-shedding risk for a city/district.",
    inputSchema: { type: "object", properties: { city: strProp("City or district", "Dhaka"), lang: LANG_PROP }, required: ["city"] } },
  { name: "get_traffic", description: "Traffic conditions for a Dhaka area.",
    inputSchema: { type: "object", properties: { area: strProp("Dhaka area, e.g. Mirpur-10", "Mirpur-10"), lang: LANG_PROP }, required: ["area"] } },
  { name: "plan_route_dhaka", description: "Plan a route between two places in Dhaka.",
    inputSchema: { type: "object", properties: { from_area: strProp("Start area", "Shahbagh"), to_area: strProp("Destination area", "Uttara"), lang: LANG_PROP }, required: ["from_area", "to_area"] } },
  { name: "get_flood_risk", description: "Flood risk estimate for a district.",
    inputSchema: { type: "object", properties: { district: strProp("District name", "Sylhet"), lang: LANG_PROP }, required: ["district"] } },
  { name: "get_prayer_times", description: "Prayer times for a city.",
    inputSchema: { type: "object", properties: { city: strProp("City name", "Dhaka"), date: strProp("Optional date YYYY-MM-DD"), lang: LANG_PROP }, required: ["city"] } },
  { name: "get_exam_info", description: "Bangladesh public exam information (SSC/HSC/JSC/PSC).",
    inputSchema: { type: "object", properties: { exam: { type: "string", enum: ["SSC", "HSC", "JSC", "PSC"], description: "Exam name" }, lang: LANG_PROP }, required: ["exam"] } },
  { name: "search_district", description: "Search Bangladesh districts by name.",
    inputSchema: { type: "object", properties: { query: strProp("District name or keyword", "Sylhet"), lang: LANG_PROP }, required: ["query"] } },
  { name: "get_emergency_numbers", description: "Bangladesh emergency phone numbers.",
    inputSchema: { type: "object", properties: { category: { type: "string", enum: ["police", "fire", "medical", "women", "child", "govt", "utility"], description: "Optional category filter" }, lang: LANG_PROP } } },
  { name: "get_bus_routes_dhaka", description: "Dhaka bus routes between two places.",
    inputSchema: { type: "object", properties: { from: strProp("Optional start stop/area"), to: strProp("Optional destination stop/area"), query: strProp("Optional keyword (route name or stop)"), lang: LANG_PROP } } },
  { name: "get_market_prices", description: "Daily market prices for essential items.",
    inputSchema: { type: "object", properties: { item: strProp("Item or category", "rice"), lang: LANG_PROP } } },
  { name: "plan_my_day", description: "Smart Agent: composite day plan (weather, AQI, load-shedding, prayer, traffic).",
    inputSchema: { type: "object", properties: { city: strProp("City or district", "Dhaka"), area: strProp("Optional Dhaka area", "Farmgate"), lang: LANG_PROP }, required: ["city"] } },
  { name: "is_safe_to_travel", description: "Smart Agent: travel safety verdict between two places.",
    inputSchema: { type: "object", properties: { from_city: strProp("Origin", "Dhaka"), to_city: strProp("Destination", "Sylhet"), lang: LANG_PROP }, required: ["from_city", "to_city"] } },
  { name: "farmer_advisory", description: "Smart Agent: farmer advisory for a district.",
    inputSchema: { type: "object", properties: { district: strProp("District", "Rangpur"), crop: strProp("Crop, e.g. rice", "rice"), lang: LANG_PROP }, required: ["district"] } },
  { name: "exam_day_assistant", description: "Smart Agent: exam-day plan with checklist.",
    inputSchema: { type: "object", properties: { exam: { type: "string", enum: ["SSC", "HSC", "JSC", "PSC"], description: "Exam name" }, city: strProp("City", "Dhaka"), lang: LANG_PROP }, required: ["exam"] } },
  { name: "check_alerts", description: "Evaluate alert subscriptions; optionally deliver triggered alerts.",
    inputSchema: { type: "object", properties: { deliver: { type: "boolean", default: false, description: "Deliver triggered alerts" }, lang: LANG_PROP } } },
  { name: "subscribe_alert", description: "Create a local alert subscription (webhook/Telegram/none).",
    inputSchema: { type: "object", properties: { metric: { type: "string", enum: ["flood_risk", "load_shedding_risk", "aqi", "temperature_c", "traffic_congestion"], description: "Metric" }, place: strProp("City/district/area", "Sunamganj"), threshold: { type: "number", description: "Threshold" }, channel: { type: "string", enum: ["webhook", "telegram", "none"], description: "Channel" }, target: strProp("Webhook URL or Telegram chat ID"), lang: LANG_PROP }, required: ["metric", "place", "threshold"] } },
  { name: "list_alert_subscriptions", description: "List locally stored alert subscriptions.",
    inputSchema: { type: "object", properties: { lang: LANG_PROP } } },
];

/* Example chips. Values are matched to form fields by candidate names so
   they keep working even if the core uses e.g. "location" instead of "city". */
const EXAMPLES = {
  weather: { tool: "get_weather", values: [[["city", "location", "district", "area", "name"], "Dhaka"]] },
  traffic: { tool: "get_traffic", values: [[["area", "location", "zone", "name", "city"], "Mirpur-10"]] },
  district: { tool: "search_district", values: [[["query", "q", "name", "district"], "Sylhet"]] },
  emergency: { tool: "get_emergency_numbers", values: [] },
  planday: { tool: "plan_my_day", values: [[["city"], "Dhaka"], [["area"], "Farmgate"]] },
  travel: { tool: "is_safe_to_travel", values: [[["from_city"], "Dhaka"], [["to_city"], "Sylhet"]] },
  farmer: { tool: "farmer_advisory", values: [[["district"], "Rangpur"], [["crop"], "rice"]] },
  alerts: { tool: "check_alerts", values: [] },
  route: {
    tool: "plan_route_dhaka",
    values: [
      [["origin", "from", "start", "source", "from_area"], "Shahbagh"],
      [["destination", "to", "end", "target", "to_area"], "Uttara"],
    ],
  },
};

const state = {
  lang: "en",
  tools: [],
  toolsLive: false,
  currentTool: null,
  lastResultJson: "",
};

const els = {};
function cacheElements() {
  [
    "api-status", "api-status-text", "lang-select", "tool-select",
    "tool-description", "tools-source", "tool-form", "form-fields",
    "run-button", "api-key", "result-summary", "result-json-wrap",
    "result-json", "result-meta", "copy-json", "copy-config",
    "mcp-config", "tools-grid", "tools-count",
  ].forEach((id) => { els[id] = document.getElementById(id); });
}

function t(key) {
  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
}

function applyI18n() {
  document.documentElement.lang = state.lang === "bn" ? "bn" : "en";
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    node.textContent = t(node.getAttribute("data-i18n"));
  });
  setApiStatus(state.statusKind || "checking");
  if (state.tools.length) {
    els["tools-source"].textContent = state.toolsLive ? t("liveNote") : t("fallbackNote");
  }
  if (state.currentTool) renderForm(state.currentTool, { keepValues: true });
}

/* ------------------------------------------------------------------ */
/* API                                                                 */
/* ------------------------------------------------------------------ */

async function fetchJson(path, options) {
  const response = await fetch(API_BASE + path, options);
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { /* non-JSON body */ }
  if (!response.ok) {
    const detail = (data && (data.detail || data.message)) || text || response.statusText;
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = response.status;
    throw err;
  }
  return data;
}

function setApiStatus(kind) {
  state.statusKind = kind;
  const pill = els["api-status"];
  pill.className = "status-pill status-" + kind;
  els["api-status-text"].textContent =
    kind === "online" ? t("apiOnline") :
    kind === "offline" ? t("apiOffline") : t("apiChecking");
}

async function loadTools() {
  setApiStatus("checking");
  try {
    const data = await fetchJson("/api/tools");
    const tools = Array.isArray(data) ? data : data.tools;
    if (!Array.isArray(tools) || tools.length === 0) throw new Error("empty tool list");
    state.tools = tools;
    state.toolsLive = true;
    setApiStatus("online");
  } catch (err) {
    state.tools = FALLBACK_TOOLS;
    state.toolsLive = false;
    setApiStatus("offline");
  }
  els["tools-source"].textContent = state.toolsLive ? t("liveNote") : t("fallbackNote");
  renderToolPicker();
  renderToolsGrid();
  selectTool(state.tools[0].name);
}

/* ------------------------------------------------------------------ */
/* Tool picker + dynamic form                                          */
/* ------------------------------------------------------------------ */

function toolSchema(tool) {
  return tool.inputSchema || tool.input_schema || { type: "object", properties: {} };
}

function isLangField(name) {
  return name === "lang" || name === "language" || name === "locale";
}

function renderToolPicker() {
  const select = els["tool-select"];
  select.innerHTML = "";
  state.tools.forEach((tool) => {
    const option = document.createElement("option");
    option.value = tool.name;
    option.textContent = tool.name;
    select.appendChild(option);
  });
}

function renderToolsGrid() {
  const grid = els["tools-grid"];
  grid.innerHTML = "";
  els["tools-count"].textContent = "(" + state.tools.length + ")";
  state.tools.forEach((tool) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "tool-card" + (state.currentTool && state.currentTool.name === tool.name ? " active" : "");
    card.dataset.tool = tool.name;
    const name = document.createElement("div");
    name.className = "tool-card-name";
    name.textContent = tool.name;
    const desc = document.createElement("div");
    desc.className = "tool-card-desc";
    desc.textContent = tool.description || "";
    card.appendChild(name);
    card.appendChild(desc);
    card.addEventListener("click", () => {
      selectTool(tool.name);
      document.getElementById("playground-heading").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    grid.appendChild(card);
  });
}

function selectTool(name) {
  const tool = state.tools.find((item) => item.name === name) || state.tools[0];
  if (!tool) return;
  state.currentTool = tool;
  els["tool-select"].value = tool.name;
  els["tool-description"].textContent = tool.description || "";
  renderForm(tool);
  renderToolsGrid();
}

function prettyLabel(name) {
  return name.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function renderForm(tool, options) {
  const keepValues = options && options.keepValues;
  const previous = keepValues ? collectArguments({ includeEmpty: true }) : {};
  const schema = toolSchema(tool);
  const properties = schema.properties || {};
  const required = new Set(schema.required || []);
  const container = els["form-fields"];
  container.innerHTML = "";

  const fieldNames = Object.keys(properties).filter((name) => !isLangField(name));
  if (fieldNames.length === 0) {
    const note = document.createElement("p");
    note.className = "field-hint";
    note.textContent = t("noInputs");
    container.appendChild(note);
    return;
  }

  fieldNames.forEach((name) => {
    const prop = properties[name] || {};
    const fieldId = "field-" + name;
    const initial = previous[name] !== undefined ? previous[name] : prop.default;

    if (prop.type === "boolean") {
      const row = document.createElement("label");
      row.className = "checkbox-row";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.id = fieldId;
      input.name = name;
      input.dataset.field = name;
      input.checked = Boolean(initial);
      row.appendChild(input);
      row.appendChild(document.createTextNode(prettyLabel(name)));
      container.appendChild(row);
    } else {
      const label = document.createElement("label");
      label.className = "field-label";
      label.htmlFor = fieldId;
      label.textContent = prettyLabel(name);
      if (required.has(name)) {
        const mark = document.createElement("span");
        mark.className = "required-mark";
        mark.textContent = " *";
        mark.title = t("required");
        label.appendChild(mark);
      }
      container.appendChild(label);

      let input;
      if (Array.isArray(prop.enum) && prop.enum.length) {
        input = document.createElement("select");
        if (!required.has(name) && prop.default === undefined) {
          const anyOption = document.createElement("option");
          anyOption.value = "";
          anyOption.textContent = "—";
          input.appendChild(anyOption);
        }
        prop.enum.forEach((value) => {
          const option = document.createElement("option");
          option.value = String(value);
          option.textContent = String(value);
          input.appendChild(option);
        });
        if (initial !== undefined) input.value = String(initial);
      } else if (prop.type === "number" || prop.type === "integer") {
        input = document.createElement("input");
        input.type = "number";
        if (prop.type === "integer") input.step = "1";
        if (initial !== undefined) input.value = initial;
      } else if (prop.format === "date") {
        input = document.createElement("input");
        input.type = "date";
        if (initial !== undefined) input.value = initial;
      } else {
        input = document.createElement("input");
        input.type = "text";
        if (initial !== undefined) input.value = initial;
        if (prop.examples && prop.examples.length) input.placeholder = String(prop.examples[0]);
      }
      input.id = fieldId;
      input.name = name;
      input.dataset.field = name;
      if (required.has(name)) input.required = true;
      container.appendChild(input);
    }

    if (prop.description) {
      const hint = document.createElement("p");
      hint.className = "field-hint";
      hint.textContent = prop.description;
      container.appendChild(hint);
    }
  });
}

function collectArguments(options) {
  const includeEmpty = options && options.includeEmpty;
  const tool = state.currentTool;
  const schema = tool ? toolSchema(tool) : {};
  const properties = schema.properties || {};
  const args = {};

  els["form-fields"].querySelectorAll("[data-field]").forEach((input) => {
    const name = input.dataset.field;
    const prop = properties[name] || {};
    if (input.type === "checkbox") {
      args[name] = input.checked;
      return;
    }
    const raw = input.value.trim();
    if (raw === "" && !includeEmpty) return;
    if (prop.type === "number" || prop.type === "integer") {
      const num = Number(raw);
      args[name] = raw === "" || Number.isNaN(num) ? raw : num;
    } else if (prop.type === "array") {
      args[name] = raw.split(",").map((part) => part.trim()).filter(Boolean);
    } else {
      args[name] = raw;
    }
  });

  // Inject the global language selector if the tool accepts a lang field
  // and the selected value is allowed by its enum (when one is declared).
  Object.keys(properties).forEach((name) => {
    if (!isLangField(name)) return;
    const enumValues = properties[name] && properties[name].enum;
    if (!enumValues || enumValues.includes(state.lang)) args[name] = state.lang;
  });

  return args;
}

function fillExample(example) {
  selectTool(example.tool);
  const inputs = Array.from(els["form-fields"].querySelectorAll("[data-field]"));
  const used = new Set();
  example.values.forEach(([candidates, value]) => {
    let input = inputs.find(
      (item) => candidates.includes(item.dataset.field) && !used.has(item)
    );
    if (!input) input = inputs.find((item) => !used.has(item) && item.type === "text");
    if (input) {
      input.value = value;
      used.add(input);
    }
  });
}

/* ------------------------------------------------------------------ */
/* Running tools + rendering results                                   */
/* ------------------------------------------------------------------ */

function escapeText(value) {
  return String(value);
}

function findSummary(result) {
  if (!result || typeof result !== "object") return null;
  const keys = ["summary", "headline", "message", "title", "status_text", "description"];
  for (const key of keys) {
    if (typeof result[key] === "string" && result[key].trim()) return result[key];
  }
  // Some tools nest the payload one level deep.
  for (const key of ["data", "result", "output"]) {
    const nested = result[key];
    if (nested && typeof nested === "object" && !Array.isArray(nested)) {
      const found = findSummary(nested);
      if (found) return found;
    }
  }
  return null;
}

function scalarEntries(result) {
  if (!result || typeof result !== "object" || Array.isArray(result)) return [];
  const skip = new Set(["summary", "headline", "message", "title", "tool", "lang",
    "source", "data_source", "disclaimer", "labels"]);
  const isScalar = (value) =>
    (typeof value === "string" || typeof value === "number" || typeof value === "boolean") &&
    String(value).length <= 120;
  const top = Object.entries(result).filter(([key, value]) => !skip.has(key) && isScalar(value));
  const nested = result.data && typeof result.data === "object" && !Array.isArray(result.data)
    ? Object.entries(result.data).filter(([key, value]) => !skip.has(key) && isScalar(value))
    : [];
  const seen = new Set(top.map(([key]) => key));
  return top.concat(nested.filter(([key]) => !seen.has(key))).slice(0, 12);
}

function renderResult(toolName, payload, elapsedMs) {
  const result = payload && payload.result !== undefined ? payload.result : payload;
  const summaryBox = els["result-summary"];
  summaryBox.innerHTML = "";

  // Honesty badges first: simulated/demo labelling must be impossible to miss.
  const badges = document.createElement("div");
  badges.className = "badge-row";
  const labels = result && Array.isArray(result.labels) ? result.labels : [];
  const isSimulated =
    result && typeof result === "object" &&
    (result.is_simulated === true || result.simulated === true ||
     result.is_demo === true || result.demo === true ||
     labels.some((label) => /simulat|demo|mock|sample|estimate/i.test(String(label))) ||
     (typeof (result.data_source || result.source) === "string" &&
      /simulat|demo|mock/i.test(result.data_source || result.source)));
  if (isSimulated) {
    const badge = document.createElement("span");
    badge.className = "badge badge-simulated";
    badge.textContent = "⚠ " + t("simulated");
    badges.appendChild(badge);
  }
  labels.forEach((label) => {
    const badge = document.createElement("span");
    badge.className = "badge" + (/simulat|demo|sample/i.test(String(label)) ? " badge-simulated" : "");
    badge.textContent = String(label);
    badges.appendChild(badge);
  });
  const sourceText = result && typeof result === "object" &&
    (typeof result.source === "string" ? result.source :
     typeof result.data_source === "string" ? result.data_source : null);
  if (sourceText) {
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = t("source") + ": " + sourceText;
    badges.appendChild(badge);
  }
  if (badges.children.length) summaryBox.appendChild(badges);

  const summary = findSummary(result);
  if (summary) {
    const headline = document.createElement("div");
    headline.className = "summary-headline";
    headline.textContent = escapeText(summary);
    summaryBox.appendChild(headline);
  }

  if (result && typeof result === "object" && typeof result.disclaimer === "string") {
    const disclaimer = document.createElement("p");
    disclaimer.className = "disclaimer";
    disclaimer.textContent = result.disclaimer;
    summaryBox.appendChild(disclaimer);
  }

  const entries = scalarEntries(result);
  if (entries.length) {
    const grid = document.createElement("div");
    grid.className = "kv-grid";
    entries.forEach(([key, value]) => {
      const cell = document.createElement("div");
      cell.className = "kv";
      const keyEl = document.createElement("div");
      keyEl.className = "kv-key";
      keyEl.textContent = prettyLabel(key);
      const valueEl = document.createElement("div");
      valueEl.className = "kv-value";
      valueEl.textContent = escapeText(value);
      cell.appendChild(keyEl);
      cell.appendChild(valueEl);
      grid.appendChild(cell);
    });
    summaryBox.appendChild(grid);
  }

  if (!summary && !entries.length) {
    const note = document.createElement("p");
    note.className = "placeholder";
    note.textContent = toolName + " ✓";
    summaryBox.appendChild(note);
  }

  state.lastResultJson = JSON.stringify(payload, null, 2);
  els["result-json"].textContent = state.lastResultJson;
  els["result-json-wrap"].hidden = false;
  els["result-json-wrap"].open = !summary && !entries.length;
  els["copy-json"].disabled = false;
  els["result-meta"].textContent =
    toolName + " · " + elapsedMs + " ms" +
    (payload && payload.request_id ? " · request " + payload.request_id : "");
}

function renderError(message) {
  const summaryBox = els["result-summary"];
  summaryBox.innerHTML = "";
  const box = document.createElement("div");
  box.className = "error-box";
  box.setAttribute("role", "alert");
  box.textContent = t("requestFailed") + ": " + message;
  summaryBox.appendChild(box);
  els["result-json-wrap"].hidden = true;
  els["copy-json"].disabled = true;
  els["result-meta"].textContent = "";
}

async function runCurrentTool() {
  if (!state.currentTool) return;
  const tool = state.currentTool;
  const args = collectArguments();
  const button = els["run-button"];
  button.disabled = true;
  button.querySelector("span").textContent = t("running");
  const started = performance.now();
  try {
    const headers = { "Content-Type": "application/json" };
    const apiKey = els["api-key"].value.trim();
    if (apiKey) headers["X-API-Key"] = apiKey;
    const payload = await fetchJson("/api/tools/" + encodeURIComponent(tool.name), {
      method: "POST",
      headers,
      body: JSON.stringify({ arguments: args }),
    });
    setApiStatus("online");
    renderResult(tool.name, payload, Math.round(performance.now() - started));
  } catch (err) {
    if (!err.status) {
      setApiStatus("offline");
      renderError(t("networkError"));
    } else {
      renderError(err.message + " (HTTP " + err.status + ")");
    }
  } finally {
    button.disabled = false;
    button.querySelector("span").textContent = t("runTool");
  }
}

/* ------------------------------------------------------------------ */
/* Clipboard                                                           */
/* ------------------------------------------------------------------ */

async function copyText(text, button) {
  const original = button.querySelector("span");
  try {
    await navigator.clipboard.writeText(text);
  } catch (err) {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    document.body.appendChild(textarea);
    textarea.select();
    document.execCommand("copy");
    textarea.remove();
  }
  if (original) {
    const before = original.textContent;
    original.textContent = t("copied");
    setTimeout(() => { original.textContent = before; }, 1600);
  }
}

/* ------------------------------------------------------------------ */
/* Init                                                                */
/* ------------------------------------------------------------------ */

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();

  els["lang-select"].addEventListener("change", (event) => {
    state.lang = event.target.value;
    applyI18n();
  });

  els["tool-select"].addEventListener("change", (event) => selectTool(event.target.value));

  els["tool-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    runCurrentTool();
  });

  document.querySelectorAll("[data-example]").forEach((chip) => {
    chip.addEventListener("click", () => {
      const example = EXAMPLES[chip.dataset.example];
      if (!example) return;
      fillExample(example);
      runCurrentTool();
    });
  });

  els["copy-json"].addEventListener("click", () => copyText(state.lastResultJson, els["copy-json"]));
  els["copy-config"].addEventListener("click", () =>
    copyText(els["mcp-config"].textContent.trim(), els["copy-config"]));

  applyI18n();
  loadTools();
});
