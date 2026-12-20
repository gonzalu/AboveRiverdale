// The settings editor's pages. Everything happens in this tab: the only requests
// are for this page's own files.

import { TomlError } from "./toml.js";
import * as L from "./logic.js";

const $ = (id) => document.getElementById(id);
let doc, schema, page = "what", opened = "", dirty = false, openRules = new Set();

// el("button.primary", { onclick }, "text", child...)
function el(spec, props = {}, ...children) {
  const [tag, ...classes] = spec.split(".");
  const node = document.createElement(tag);
  if (classes.length) node.className = classes.join(" ");
  const { value, ...rest } = props;
  for (const [k, v] of Object.entries(rest)) {
    if (v === undefined || v === false) continue;
    if (k in node && typeof v !== "string") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  if (value !== undefined) node.value = value;
  return node;
}
let ids = 0;
const nextId = () => `f${++ids}`;

function toast(text) {
  $("toast").textContent = text;
  $("toast").classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => $("toast").classList.remove("show"), 3200);
}

// --- Opening and saving ------------------------------------------------------

function startError(text) {
  $("startError").textContent = text;
  $("startError").hidden = !text;
  if (text) $("startError").scrollIntoView({ block: "nearest" });
}

function open(text, isNew = false) {
  let next;
  try {
    next = new L.Document(text);
    if (!next.sections.some((s) => s.head)) throw new TomlError("There are no settings in it. Is it the right file?");
  } catch (e) {
    if (!(e instanceof TomlError)) throw e;
    const message = `This file cannot be read. ${e.message}`;
    if (doc) toast(message); else startError(message);
    return;
  }
  doc = next;
  opened = doc.toString(); dirty = isNew; openRules.clear();
  page = isNew ? "receiver" : "what";
  startError("");
  $("start").hidden = true;
  $("editor").hidden = $("actions").hidden = false;
  $("paste").value = "";
  draw();
}

function changed(redraw = false) {
  dirty = doc.toString() !== opened;
  if (redraw) draw(); else frame();
}

async function readFile(file) {
  if (!file) return;
  if (file.size > 2e6) return startError("That file is too big to be a config.toml.");
  open(await file.text());
}

function closeFile() {
  if (dirty && !confirm("Close this file? Changes you have not downloaded will be lost.")) return;
  doc = undefined; opened = ""; dirty = false;
  $("page").replaceChildren();
  $("editor").hidden = $("actions").hidden = true;
  $("start").hidden = false;
  $("file").value = "";
}

function download() {
  const url = URL.createObjectURL(new Blob([doc.toString()], { type: "application/toml" }));
  el("a", { href: url, download: "config.toml" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  opened = doc.toString(); dirty = false;
  const errors = L.problems(doc, schema).some((p) => p.level === "error");
  toast(errors ? "Downloaded, but the bot will not start until the problems are fixed" : "Downloaded. Save it as config/config.toml");
}

// --- Fields --------------------------------------------------------------------

// `raw` is how the value is written, when that is not obvious from the value.
function put(section, key, value, raw) {
  if (value === undefined) doc.find(section)?.remove(key);
  else doc.set(section, key, value, raw);
}

const decimal = (n) => (Number.isInteger(n) ? `${n}.0` : String(n));
const commas = (text) => text.split(",").map((x) => x.trim()).filter(Boolean);

// One input for a value of a known type. `set(undefined)` means it was emptied.
function input(spec, value, set, id) {
  const mark = (node, next) => node.classList.toggle("bad", Boolean(L.wrongValue(next, spec)));
  const textInput = (v) => {
    const node = el("input", { id, type: "text", value: v === undefined ? "" : typeof v === "string" ? v : JSON.stringify(v), placeholder: spec.short ?? "", autocomplete: "off", spellcheck: "false" });
    node.oninput = () => { const n = node.value === "" && !spec.emptyOk ? undefined : node.value; mark(node, n); set(n); };
    mark(node, v);
    return node;
  };
  if (["distance", "time", "speed", "climb"].includes(spec.type)) {
    const now = L.amount(value, spec.type);
    if (value && !now) return textInput(value);
    const number = el("input", { id, type: "number", step: "any", value: now ? String(now.number) : "" });
    const fallback = /^([\d.]+) (\S+)$/.exec(spec.short ?? "");
    if (fallback) number.placeholder = fallback[1];
    const unit = el("select", { "aria-label": "Unit" }, [...new Set([now?.unit, ...L.UNIT_NAMES[spec.type]].filter(Boolean))].map((u) => el("option", { value: u }, u)));
    unit.value = now?.unit ?? spec.unit ?? fallback?.[2] ?? { distance: "mi", time: "h", speed: "mph", climb: "ft/min" }[spec.type];
    const save = () => set(number.value === "" ? undefined : `${number.value} ${unit.value}`);
    number.oninput = save; unit.onchange = save;
    return el("div.unit", {}, number, unit);
  }
  if (spec.type === "number" || spec.type === "integer") {
    if (value !== undefined && value !== "" && typeof value !== "number") return textInput(value);
    const node = el("input", { id, type: "number", step: spec.type === "integer" ? "1" : "any", value: value === undefined ? "" : String(value), placeholder: spec.short ?? "" });
    node.oninput = () => {
      const n = node.value === "" ? undefined : Number(node.value);
      mark(node, n);
      set(n, spec.type === "number" && n !== undefined ? decimal(n) : undefined);
    };
    return node;
  }
  if (spec.type === "switch" || spec.type === "choice") {
    if (value !== undefined && spec.type === "switch" && typeof value !== "boolean") return textInput(value);
    const yes = { true: "Yes", false: "No" };
    const choices = spec.type === "switch" ? ["true", "false"] : [...new Set([...spec.choices, value].filter(Boolean))];
    const node = el("select", { id });
    if (!spec.required) node.append(el("option", { value: "" }, spec.short ? `Default: ${yes[spec.short] ?? spec.short}` : "Not set"));
    node.append(...choices.map((c) => el("option", { value: c }, spec.type === "switch" ? yes[c] : c)));
    node.value = value === undefined ? "" : String(value);
    node.onchange = () => set(node.value === "" ? undefined : spec.type === "switch" ? node.value === "true" : node.value);
    return node;
  }
  if (spec.type === "list") {
    const node = el("input", { id, type: "text", value: [value ?? []].flat().join(", "), placeholder: spec.short || "Separate with commas", autocomplete: "off", spellcheck: "false" });
    node.oninput = () => { const v = commas(node.value); set(v.length ? v : undefined); };
    return node;
  }
  if (spec.type === "secret") {
    const node = el("input", { id, type: "password", value: value ?? "", autocomplete: "off", spellcheck: "false" });
    node.oninput = () => set(node.value.trim() || undefined);
    const show = el("button", { type: "button", onclick: () => {
      const hidden = node.type === "password";
      node.type = hidden ? "text" : "password";
      show.textContent = hidden ? "Hide" : "Show";
    } }, "Show");
    return el("div.secret", {}, node, show);
  }
  if (spec.type === "any" && typeof value === "boolean") return input({ ...spec, type: "switch" }, value, set, id);
  return textInput(value);
}

function field(label, section, key, hint, extra = {}) {
  const id = nextId();
  const spec = { ...schema.settings[section][key], ...extra };
  return el("div.field", {}, el("label", { for: id }, label),
    input(spec, doc.get(section, key), (v, raw) => { put(section, key, v, raw); changed(); }, id),
    hint && el("p.hint", {}, hint));
}

function tick(label, checked, onchange, { note, code, disabled } = {}) {
  const box = el("input", { type: "checkbox", checked, disabled });
  box.onchange = () => onchange(box.checked);
  return el("label.tick", {}, box, el("span", {}, label, code && el("span.code", {}, ` ${code}`), note && el("small", {}, note)));
}

const panel = (title, hint, ...children) => el("section.panel", {}, title && el("div", {}, el("h3", {}, title), hint && el("p.hint", {}, hint)), children);
const heading = (title, intro) => el("div", {}, el("h2", {}, title), intro && el("p.intro", {}, intro));
const note = (text, kind = "") => el(`div.note${kind ? `.${kind}` : ""}`, {}, text);
const link = (href, text) => el("a", { href, target: "_blank", rel: "noopener" }, text);

// --- Pages ------------------------------------------------------------------------

const PAGES = {
  receiver: ["Receiver", receiverPage],
  distances: ["Distances", distancesPage],
  what: ["What to post", whatPage],
  specials: ["Special aircraft", specialsPage],
  accounts: ["Accounts", accountsPage],
  text: ["Post text", textPage],
  map: ["Map and photo", mapPage],
  try: ["Try it", tryPage],
  rules: ["All rules", rulesPage],
  settings: ["Every setting", settingsPage],
  file: ["The file", filePage],
};

function receiverPage() {
  const urls = el("textarea", { id: "urls", rows: "3", spellcheck: "false", placeholder: "http://YOUR-PI/skyaware/data/aircraft.json", value: [doc.get("source", "urls") ?? doc.get("source", "url") ?? []].flat().join("\n") });
  urls.oninput = () => {
    put("source", "url", undefined);
    put("source", "urls", urls.value.split("\n").map((u) => u.trim()).filter(Boolean));
    changed();
  };
  const contact = el("input", { id: "contact", type: "text", value: doc.get("routes", "contact") ?? doc.get("render", "operator_contact") ?? "", placeholder: "https://example.com or you@example.com" });
  contact.oninput = () => {
    for (const [s, k] of [["render", "operator_contact"], ["routes", "contact"]]) put(s, k, contact.value.trim() || undefined);
    changed();
  };
  return [
    heading("Receiver", "Where your antenna is, and where the bot reads what it hears."),
    panel("Your location", "Every distance is measured from here. Use decimal degrees: south and west are negative. In Google Maps, right-click your house to see both numbers.",
      el("div.row", {}, field("Latitude", "receiver", "latitude_deg", null, { short: "40.7128" }), field("Longitude", "receiver", "longitude_deg", null, { short: "-74.0060" }))),
    panel("Your receivers", "One address on each line. For PiAware, put your Pi's address in place of YOUR-PI. Several receivers are read as one.",
      el("div.field", {}, el("label", { for: "urls" }, "Addresses of aircraft.json"), urls)),
    panel("Your contact", "The map and route services ask for a way to reach whoever runs a bot.",
      el("div.field", {}, el("label", { for: "contact" }, "Web page or email"), contact)),
  ];
}

function distancesPage() {
  return [
    heading("Distances", "How close an aircraft has to come before the bot looks at it. After that, your choices under What to post decide."),
    panel(null, null, el("div.row", {},
      field("Most aircraft", "tracker", "distance_alarm", "Closer than this, along the ground"),
      field("Military aircraft", "tracker", "military_distance_alarm", "In the air only. Empty: the same as most aircraft", { short: "" }),
      L.specialsOn(doc) ? field("Special aircraft", "tracker", "special_distance_alarm", "In the air only. Empty: the same as most aircraft", { short: "" })
        : el("div.field", {}, el("strong", {}, "Special aircraft"), el("p.hint", {}, "Turned off"), el("div", {}, el("button", { type: "button", onclick: () => go("specials") }, "Set up special aircraft"))))),
    panel("Or high overhead", "An aircraft also counts when it rises higher than this above the horizon, however far away it is. 90 is straight up, so 90 turns this off.",
      el("div.row", {}, field("Degrees above the horizon", "tracker", "elevation_alarm_deg"))),
    panel("The same aircraft again", "With a wait, a helicopter going round in circles is one post, not ten. Empty: no wait.",
      el("div.row", {}, field("Wait before posting it again", "post", "repeat_after", null, { short: "" }))),
  ];
}

function whatPage() {
  const skipped = new Set(L.skippedAirlines(doc));
  const order = Object.keys(L.AIRLINE_NAMES);
  const rank = (c) => (order.includes(c) ? order.indexOf(c) : order.length);
  const toggle = (codes, post) => {
    const next = new Set(skipped);
    for (const c of codes) post ? next.delete(c) : next.add(c);
    L.setAirlines(doc, [...next].sort((a, b) => rank(a) - rank(b)));
    changed(true);
  };
  const others = [...skipped].filter((c) => !order.includes(c));
  const code = el("input", { type: "text", maxlength: "3", size: "6", placeholder: "ABC", "aria-label": "Airline code", autocomplete: "off" });
  const leave = () => {
    const v = code.value.trim().toUpperCase();
    if (/^[A-Z]{3}$/.test(v)) return toggle([v], false);
    toast("An airline code has three letters, like DAL");
    code.focus();
  };
  code.onkeydown = (e) => { if (e.key === "Enter") leave(); };
  const airlines = L.AIRLINES.map(([title, codes]) => {
    const all = Object.keys(codes);
    return el("div", {},
      el("div.inline", {}, el("h3", {}, title),
        el("button.plain", { type: "button", "aria-label": `Post all: ${title}`, onclick: () => toggle(all, true) }, "All"),
        el("button.plain", { type: "button", "aria-label": `Post none: ${title}`, onclick: () => toggle(all, false) }, "None")),
      el("div.ticks", {}, all.map((c) => tick(codes[c], !skipped.has(c), (on) => toggle([c], on), { code: c }))));
  });
  return [
    heading("What to post", "Ticked aircraft are posted when they come close enough. Anything that is not on this page is posted too."),
    panel("Kinds of aircraft", null, el("div.ticks.wide", {}, L.KINDS.map((k) => tick(k.label, L.kindPosted(doc, k), (on) => { L.setKind(doc, k, on); changed(true); }, { note: k.note })))),
    panel("Airlines", "Going by the first three letters of the callsign.", airlines,
      el("div", {}, el("h3", {}, "Another airline"),
        el("p.hint", {}, "Airlines that are not listed above are posted, unless you leave them out here."),
        others.length > 0 && el("div.ticks", {}, others.map((c) => tick(c, false, () => toggle([c], true), { note: "Left out. Tick to post it" }))),
        el("div.inline", {}, code, el("button", { type: "button", onclick: leave }, "Leave it out")))),
    L.specialsOn(doc) && note("Special aircraft are posted even when their airline is not ticked, such as a Delta jet in a special livery."),
  ];
}

const GROUP_NAMES = { government: "Governments", foreign_military: "Foreign militaries", famous: "Famous people", brands: "Companies and teams", liveries: "Special liveries", unusual: "Rare sights", historic: "Historic aircraft", executive: "Other large private jets", police: "Police", medical: "Air ambulances", firefighting: "Firefighting", coastguard: "Coast guard", favorites: "Your own" };

function specialsPage() {
  const on = L.specialsOn(doc);
  const top = [
    heading("Special aircraft", "Foreign governments and militaries, famous owners, company jets such as Google's or Cirque du Soleil's, and airliners in a special livery. The bot looks for them farther out and can say who they are."),
    panel(null, null, tick("Look for special aircraft", on, (v) => { L.setSpecials(doc, v, schema.defaultGroups); changed(true); }, { note: "Needs the bot as of December 18, 2026, or later. An older one will not start with these settings, so update it first" })),
  ];
  if (!on) return top;
  const groups = new Set(doc.get("specials", "groups") ?? schema.defaultGroups);
  const own = doc.all("specials.aircraft");
  const exclude = el("input", { id: "exclude", type: "text", value: (doc.get("specials", "exclude") ?? []).join(", "), placeholder: "N12345, A1B2C3" });
  exclude.oninput = () => { const v = commas(exclude.value); put("specials", "exclude", v.length ? v : undefined); changed(); };
  const cell = (a, key, label, placeholder) => {
    const id = nextId();
    const node = el("input", { id, type: "text", value: a.get(key) ?? "", placeholder });
    node.oninput = () => { const v = node.value.trim(); if (v) a.set(key, v); else a.remove(key); changed(); };
    return el("div.field", {}, el("label", { for: id }, label), node);
  };
  return [...top,
    panel("Which ones", null,
      el("div.ticks.wide", {}, Object.entries(schema.groups).map(([g, text]) => tick(GROUP_NAMES[g] ?? g, groups.has(g), (v) => {
        if (v) groups.add(g); else groups.delete(g);
        doc.set("specials", "groups", Object.keys(schema.groups).filter((x) => groups.has(x)));
        changed();
      }, { note: text[0].toUpperCase() + text.slice(1) }))),
      el("div.row", {}, field("Look for them out to", "tracker", "special_distance_alarm", null, { short: "" }))),
    panel("Your own", "Any aircraft you care about, by its registration or its address. One of the two is enough.",
      own.map((a) => el("div.own", {},
        cell(a, "registration", "Registration", "N12345"), cell(a, "icao", "or address", "A1B2C3"), cell(a, "name", "Name in the post", "The neighbour's Cessna"), cell(a, "group", "Group", "favorites"),
        el("button.danger", { type: "button", "aria-label": `Remove ${a.get("name") ?? "this aircraft"}`, onclick: () => { doc.drop(a); changed(true); } }, "Remove"))),
      el("div", {}, el("button", { type: "button", onclick: () => {
        doc.add("specials.aircraft", { isArray: true, after: own.at(-1) ?? doc.find("specials") });
        changed(true);
        [...document.querySelectorAll(".own")].at(-1)?.querySelector("input").focus();
      } }, "Add an aircraft"))),
    panel("Never treat as special", null, el("div.field", {}, el("label", { for: "exclude" }, "Registrations or addresses, separated with commas"), exclude)),
    panel("Where the lists come from", null, el("p.hint", {}, "Liveries: ", link("liveries.csv", "a short list"), " kept with the bot. Everything else: ", link("https://github.com/sdr-enthusiasts/plane-alert-db", "plane-alert-db"), " by the SDR-Enthusiasts, under the ODbL license.")),
  ];
}

const ACCOUNTS = {
  bluesky: ["Bluesky", "Free. Make an app password in Bluesky's settings. Never use your main password.", [["handle", "Handle"], ["app_password", "App password"]]],
  x: ["X", "Each post costs about $0.015, and one with a link $0.20. The README explains where the keys come from.", [["client_id", "Client ID"], ["client_secret", "Client secret"], ["access_token", "Access token"], ["refresh_token", "Refresh token"]]],
  threads: ["Threads", "Needs Bluesky as well, because it takes the map images from there.", [["access_token", "Access token"]]],
};

function switchAccount(name, on) {
  if (!on) { doc.commentOut(name); return; }
  if (!doc.uncomment(name)) doc.add(name);
  const section = doc.find(name);
  // A sample may name hashtags that this file does not have.
  const tags = L.tagsOf(doc, name);
  for (const k of ["only_tagged", "never_tagged"]) {
    if (!Array.isArray(section.get(k))) continue;
    const keep = section.get(k).filter((t) => tags.includes(t));
    if (keep.length) section.set(k, keep); else section.remove(k);
  }
  if (name === "x" && tags.includes("#Famous") && !section.has("never_tagged")) section.set("never_tagged", ["#Famous"]);
}

function accountsPage() {
  return [
    heading("Accounts", "Where the bot posts. With none turned on, it only keeps its log and web page. Turning one off keeps its keys in the file, as a comment."),
    Object.entries(ACCOUNTS).map(([name, [label, hint, keys]]) => {
      const s = doc.find(name);
      const flip = (on) => { switchAccount(name, on); changed(true); };
      if (!s) return panel(label, hint, tick(`Post to ${label}`, false, flip));
      const tags = L.tagsOf(doc, name);
      const only = s.get("only_tagged");
      const choose = (key, tag, on) => {
        const now = s.get(key) ?? [];
        const next = tags.filter((t) => (t === tag ? on : now.includes(t)));
        if (next.length) s.set(key, next); else s.remove(key);
        changed(!next.length);
      };
      const never = s.get("never_tagged") ?? [];
      const usual = tags.filter((t) => ["#AirForceOne", "#Military", "#Government", "#SpecialLivery"].includes(t));
      return panel(label, hint, tick(`Post to ${label}`, true, flip),
        el("div.row", {}, keys.map(([k, l]) => field(l, name, k, null, { short: "" }))),
        name === "x" && el("div.row", {}, field("Include the tracking links", "x", "links", "A post with a link costs $0.20"), field("Describe images for blind readers", "x", "alt_text", "$0.005 for each image")),
        tick("Post only aircraft with certain hashtags", Boolean(only), (v) => {
          if (v) s.set("only_tagged", usual.length ? usual : tags.slice(0, 1)); else s.remove("only_tagged");
          changed(true);
        }, { disabled: !tags.length, note: "Otherwise everything the bot posts goes here" }),
        only && el("div.ticks", {}, tags.map((t) => tick(t, only.includes(t), (v) => choose("only_tagged", t, v)))),
        el("details", {}, el("summary", {}, `Never post certain hashtags here${never.length ? `: ${never.join(", ")}` : ""}`),
          el("p.hint", {}, "This wins over the choice above. X has suspended accounts that tracked famous people's jets, so for X, #Famous belongs here."),
          el("div.ticks", {}, tags.map((t) => tick(t, never.includes(t), (v) => choose("never_tagged", t, v))))));
    }),
  ];
}

const SAMPLE = { flight: "DAL1475", icao: "A6B47C", registration: "N531DN", type: "A359", desc: "Airbus A-350-900", owner: "Delta Air Lines", airline: "Delta Air Lines", operator: "Delta Air Lines", special: "Delta Team USA livery", year: "2024", category: "heavy", dist_mi: "0.6", dist_km: "1.0", dist_nm: "0.5", alt_ft: "3725", alt_ft_comma: "3,725", alt_m: "1135", alt_m_comma: "1,135", el: "49.8", az: "120", heading: "N", track: "12", speed_mph: "288", speed_kmph: "463", speed_kts: "250", vert_rate_ftpm: "+1200", vert_rate_mpm: "+366", squawk: "1315", rssi: "-12.3", time: "08:54:05", date: "2026-12-18", route: "JFK-ATL", route_full: "JFK-ATL", origin: "JFK", dest: "ATL", origin_icao: "KJFK", dest_icao: "KATL", origin_city: "New York", dest_city: "Atlanta", route_source: "adsb.im", seen: "3", seen_before: "2", seen_ordinal: "3rd", desc_raw: "AIRBUS A-350-900", owner_raw: "DELTA AIR LINES INC", id: "20261218T135405Z_a6b47c" };

const LINKS = {
  "adsb.fi": ["adsb.fi", "Its trail for the day"], "adsb.lol": ["adsb.lol", "Its trail for the day"], "airplanes.live": ["airplanes.live", "Its trail for the day"],
  flightaware: ["FlightAware", "The flight, by callsign"], flightradar24: ["Flightradar24", "The flight, by callsign"],
  jetphotos: ["JetPhotos", "Photos of it. Shown as jp.net on Bluesky"], "airliners.net": ["Airliners.net", "Photos of it. Shown as a.net on Bluesky"],
};

function textPage() {
  const sample = el("div.sample");
  const template = el("textarea", { id: "template", rows: "3", spellcheck: "false", value: doc.get("post", "template") ?? schema.settings.post.template.default.replace(/^"|"$/g, "") });
  const show = () => {
    const text = template.value.replace(/\$\{(\w+)\}/g, (all, name) => SAMPLE[name] ?? all);
    sample.textContent = [text, ...[doc.get("post", "hashtags") ?? []].flat()].join(" ");
  };
  template.oninput = () => { put("post", "template", template.value || undefined); changed(); show(); };
  const add = el("select", { "aria-label": "Insert a detail" }, el("option", { value: "" }, "Insert a detail..."), schema.variables.map((v) => el("option", { value: v }, `${v}: ${SAMPLE[v] ?? "?"}`)));
  add.onchange = () => {
    template.setRangeText(`\${${add.value}}`, template.selectionStart, template.selectionEnd, "end");
    add.value = "";
    template.oninput();
    template.focus();
  };
  const hashtags = field("Hashtags on every post", "post", "hashtags", "Separate them with commas", { short: "#ADSB, #MyTown" });
  hashtags.addEventListener("input", show);
  show();
  return [
    heading("Post text", "What each post says. Rules can add to it or replace it, for example when the route is known."),
    panel("The sentence", null, el("div.field", {}, el("label", { for: "template" }, "Text"), template), el("div.inline", {}, add), el("div.field", {}, el("strong", {}, "Example"), sample)),
    panel(null, null, hashtags, el("div.row", {}, field("Time zone of the post", "post", "timezone", null, { short: "America/New_York" }))),
    panel("Links to tracking and photo sites", "Added under the text on Bluesky and Threads, in the order you tick them. X has a switch of its own, because links cost more there.",
      el("div.ticks", {}, schema.links.map((l) => tick(LINKS[l]?.[0] ?? l, (doc.get("post", "links") ?? []).includes(l), (on) => {
        const now = doc.get("post", "links") ?? [];
        const next = on ? [...now, l] : now.filter((x) => x !== l);
        put("post", "links", next.length ? next : undefined);
        changed();
      }, { note: LINKS[l]?.[1] })))),
  ];
}

function mapPage() {
  const photo = el("select", { id: "photo" }, [["none", "No photo"], ["after", "After the map"], ["before", "Before the map"]].map(([v, t]) => el("option", { value: v }, t)));
  photo.value = doc.get("post", "photo") ?? "none";
  photo.onchange = () => { put("post", "photo", photo.value === "none" ? undefined : photo.value); changed(); };
  return [
    heading("Map and photo", "The pictures in each post."),
    panel("Photo of the aircraft", "A photo of that same aircraft from planespotters.net, when they have one, with credit to the photographer. It needs your contact, on the Receiver page. X gets it only if its links are on, because the credit is a link.",
      el("div.row", {}, el("div.field", {}, el("label", { for: "photo" }, "Add a photo"), photo))),
    panel("Map", null, el("div.row", {},
      field("Post a map", "render", "enabled"),
      field("Style", "render", "style", "classic is the 2018 look and needs nothing else. tar1090 needs a tar1090 page"),
      field("Zoom", "render", "zoom", "One more is twice as close"),
      field("Width in pixels", "render", "width_px"),
      field("Height in pixels", "render", "height_px"),
      field("Range rings", "render", "ring_distances", "Such as 1 km, 5 km, 10 km", { short: "1 mi, 2 mi, 5 mi" }))),
    panel("The posted aircraft", "For the classic style.",
      el("div.row", {},
        field("Mark it with a yellow disc", "render", "marker"),
        field("Wait for a longer trail, at most", "render", "trail_wait", "Such as 60 s. For an aircraft that has just taken off. 0 s draws at once"),
        field("A trail this long needs no wait", "render", "trail_length"))),
    panel("Your privacy", "The usual map is centred on a nearby point, not on your home.",
      el("div.row", {}, field("Show my exact position", "render", "show_receiver"), field("Centre the map on", "render", "center", "grid is the nearby point. receiver is your exact position"))),
  ];
}

const plane = { flight: "DAL1475", type: "A321", category: "", altitude: "3500", distance: "0.8", military: false, special: "" };

function tryPage() {
  const result = el("section.panel", { "aria-live": "polite" });
  const run = () => {
    const metre = (n, unit) => L.amount(`${Number(n) || 0} ${unit}`, "distance").si;
    const altitude = metre(plane.altitude, "ft"), distance = metre(plane.distance, "mi");
    const v = L.verdict(doc, {
      flight: plane.flight.trim().toUpperCase(), type: plane.type.trim().toUpperCase(), category: plane.category || undefined,
      altitude, distance, elevation: (Math.atan2(altitude, distance) * 180) / Math.PI,
      military: plane.military, special: L.specialsOn(doc) && plane.special ? plane.special : undefined,
    });
    const all = doc.all("post.rules");
    const ruleLine = (i) => el("li", {}, el("button.plain", { type: "button", onclick: () => { openRules = new Set([i]); go("rules"); } }, `Rule ${i}`), ` ${L.sentence(all[i])}`);
    const show = (...nodes) => result.replaceChildren(...nodes.filter(Boolean));
    if (v.result === "far") return show(note("Not posted. It does not come close enough, and is not high enough above the horizon."));
    if (v.result === "skipped") return show(note(`Not posted. Rule ${v.rule} leaves it out.`, "warning"), el("ul.list", {}, ruleLine(v.rule)));
    const unsure = v.maybe.filter((i) => all[i].get("skip") === true);
    const accounts = Object.entries(v.accounts);
    show(
      note(unsure.length ? "Posted, unless one of these rules leaves it out. They depend on details this page does not ask for." : "Posted.", unsure.length ? "warning" : "good"),
      unsure.length > 0 && el("ul.list", {}, unsure.map(ruleLine)),
      el("p", {}, el("strong", {}, "Hashtags: "), v.tags.join(" ") || "none from the rules"),
      el("ul.list", {}, accounts.map(([n, t]) => el("li", {}, el("strong", {}, `${ACCOUNTS[n][0]}: `), t)), !accounts.length && el("li", {}, "No account is turned on, so it would only be logged.")),
      v.hits.length > 0 && el("details", {}, el("summary", {}, "The rules that match"), el("ul.list", {}, v.hits.map(ruleLine))));
  };
  const bind = (label, key, node, hint) => {
    node.id = nextId();
    node.value = plane[key];
    node.oninput = () => { plane[key] = node.value; run(); };
    return el("div.field", {}, el("label", { for: node.id }, label), node, hint && el("p.hint", {}, hint));
  };
  const options = (list) => el("select", {}, list.map(([v, t]) => el("option", { value: v }, t)));
  run();
  return [
    heading("Try it", "Describe an aircraft and see what your rules do with it."),
    panel(null, null, el("div.row", {},
      bind("Callsign", "flight", el("input", { type: "text" }), "Empty if it sent none"),
      bind("Type", "type", el("input", { type: "text" }), "Such as A321, GLF6 or C172"),
      bind("Closest distance in miles", "distance", el("input", { type: "number", step: "any", min: "0" })),
      bind("Altitude in feet", "altitude", el("input", { type: "number", step: "any", min: "0" })),
      bind("Category", "category", options([["", "Not known"], ...schema.categories.map((c) => [c, c])])),
      L.specialsOn(doc) && bind("Special", "special", options([["", "No"], ...[...Object.keys(schema.groups), "favorites"].map((g) => [g, GROUP_NAMES[g] ?? g])]))),
    tick("Military", plane.military, (v) => { plane.military = v; run(); })),
    result,
  ];
}

const DO_SPECS = {
  skip: { type: "switch", label: "Leave it out" },
  tag: { type: "text", label: "Add a hashtag" },
  template: { type: "text", label: "Use this text instead" },
  append: { type: "text", label: "Add to the text" },
};

function ruleCard(r, i, all) {
  const said = el("span"), badge = el("span");
  const describe = () => {
    const skips = r.get("skip") === true;
    said.textContent = L.sentence(r);
    badge.className = skips ? "badge skip" : "badge";
    badge.textContent = skips ? "Leaves out" : r.get("tag") || "Text";
  };
  describe();
  const part = (k) => {
    const spec = DO_SPECS[k] ?? schema.conditions[k] ?? { type: "any" };
    const id = nextId();
    const label = DO_SPECS[k]?.label ?? k;
    // Emptied while typing: the line stays, so that it can be filled in again.
    const set = (v, raw) => { r.set(k, v ?? (spec.type === "list" ? [] : ""), raw); describe(); changed(); };
    return el("div.part", {}, el("span", {}, el("label", { for: id }, label)),
      el("div", {}, input({ ...spec, unit: /altitude/.test(k) ? "ft" : undefined, required: true }, r.get(k), set, id), schema.conditions[k] && el("p.hint", {}, schema.conditions[k].help)),
      el("button.plain", { type: "button", "aria-label": `Remove ${label}`, onclick: () => { r.remove(k); changed(true); } }, "Remove"));
  };
  const first = (k, type) => {
    if (k === "tag") return "#";
    if (k === "hours") return "23:00-07:00";
    if (/^distance/.test(k)) return "2 mi";
    if (/^year/.test(k)) return 1980;
    return { switch: true, list: [], distance: "1000 ft", speed: "300 mph", climb: "500 ft/min", number: 45, integer: 1, text: "" }[type];
  };
  const add = (title, options) => {
    const node = el("select", { "aria-label": title }, el("option", { value: "" }, title), options.filter((k) => !r.has(k)).map((k) => el("option", { value: k }, DO_SPECS[k]?.label ?? k)));
    node.onchange = () => {
      const k = node.value, { type } = DO_SPECS[k] ?? schema.conditions[k];
      const v = first(k, type);
      r.set(k, v, type === "number" ? decimal(v) : undefined);
      changed(true);
    };
    return node;
  };
  const move = (step) => () => { doc.move(r, step, "post.rules"); openRules = new Set([i + step]); changed(true); };
  const does = r.keys().filter((k) => L.DO.includes(k)), when = r.keys().filter((k) => !L.DO.includes(k));
  const card = el("details.panel.rule", { open: openRules.has(i) },
    el("summary", {}, el("span.num", {}, String(i)), said, badge),
    el("div.parts", {}, el("h3", {}, "Do this"), does.map(part), el("h3", {}, "When all of these are true"), when.map(part), !when.length && el("p.hint", {}, "Nothing here, so it always applies.")),
    el("div.inline", {}, add("Add a condition...", Object.keys(schema.conditions)), r.get("skip") !== true && add("Add something to do...", L.DO)),
    el("div.inline", {},
      el("button", { type: "button", disabled: i === 0, onclick: move(-1) }, "Move up"),
      el("button", { type: "button", disabled: i === all.length - 1, onclick: move(1) }, "Move down"),
      el("button.danger", { type: "button", onclick: () => {
        if (!confirm(`Delete rule ${i}?\n\n${L.sentence(r)}`)) return;
        doc.drop(r); openRules.clear(); changed(true);
      } }, "Delete")));
  card.addEventListener("toggle", () => { if (card.open) openRules.add(i); else openRules.delete(i); });
  return card;
}

function rulesPage() {
  const all = doc.all("post.rules");
  const create = (key, value) => {
    const r = doc.add("post.rules", { isArray: true, after: all.at(-1) ?? doc.find("post") ?? doc.add("post") });
    r.set(key, value);
    openRules = new Set([all.length]);
    changed(true);
    [...document.querySelectorAll("details.rule")].at(-1)?.scrollIntoView({ block: "center" });
  };
  return [
    heading("All rules", "Every rule in your file, numbered as in the bot's log. An aircraft is posted unless a rule leaves it out, and one such rule is enough. The others add hashtags or change the text."),
    el("div.inline", {}, el("button.primary", { type: "button", onclick: () => create("tag", "#") }, "New hashtag rule"), el("button", { type: "button", onclick: () => create("skip", true) }, "New rule that leaves aircraft out")),
    all.map((r, i) => ruleCard(r, i, all)),
    !all.length && note("There are no rules, so everything that comes close enough is posted."),
    Object.keys(ACCOUNTS).some((n) => doc.all(`${n}.rules`).length) && note("One of your accounts has rules of its own, which replace the hashtags and text here. Edit those on the page The file."),
  ];
}

function settingsPage() {
  return [
    heading("Every setting", "All of it, with what the bot uses when a setting is empty. Most people never need this page."),
    Object.entries(schema.settings).map(([name, specs]) => el("details.panel", {},
      el("summary", {}, `[${name}]`, !doc.find(name) && el("span.hint", {}, " not in your file")),
      el("div", {}, Object.entries(specs).map(([k, spec]) => {
        const id = nextId();
        const given = { ...spec, emptyOk: k === "browser_channel" };
        return el("div.setting", {}, el("label", { for: id }, k),
          input(given, doc.get(name, k), (v, raw) => { put(name, k, v, raw); changed(); }, id),
          el("p.hint", {}, `${spec.help}. Default: ${spec.default || "none"}`));
      })))),
  ];
}

const SECRET = /^(\s*#?\s*(?:api_key|app_password|access_token|refresh_token|client_secret)\s*=\s*)(["']).*?\2/gm;

function filePage() {
  let shown = false;
  const raw = el("textarea", { id: "raw", spellcheck: "false", autocomplete: "off", "aria-label": "The file" });
  const toggle = el("button", { type: "button", onclick: () => { shown = !shown; show(); } });
  const problem = el("p.error", { role: "alert" });
  problem.hidden = true;
  const save = el("button.primary", { type: "button", onclick: () => {
    try {
      doc = new L.Document(raw.value);
    } catch (e) {
      if (!(e instanceof TomlError)) throw e;
      problem.textContent = e.message;
      problem.hidden = false;
      return;
    }
    problem.hidden = true;
    changed();
    toast("Changes applied");
  } }, "Apply my edits");
  const show = () => {
    const text = doc.toString();
    raw.value = shown ? text : text.replace(SECRET, "$1$2hidden$2");
    raw.readOnly = !shown;
    toggle.textContent = shown ? "Hide keys" : "Show keys and edit";
    save.hidden = !shown;
  };
  show();
  return [heading("The file", "What you will download. Passwords and tokens stay hidden until you ask for them."), el("div.inline", {}, toggle, save), problem, raw];
}

function problemsPage(found) {
  const red = found.filter((p) => p.level === "error"), yellow = found.filter((p) => p.level !== "error");
  return [
    heading("Problems", red.length ? "The bot will not start, or not work, until the red ones are fixed." : found.length ? "Nothing that stops the bot, but these are worth a look." : "None found."),
    el("ul.list", {}, [...red, ...yellow].map((p) => el("li", {}, el(`div.note.${p.level}.inline`, {}, el("span", {}, el("strong", {}, p.where), ` ${p.text}. `), el("button.plain", { type: "button", onclick: () => go(p.page) }, `Go to ${PAGES[p.page][0]}`))))),
    el("p.hint", {}, "The bot's own check has the last word: ", el("code", {}, "docker compose run --rm bot check")),
  ];
}

// --- Drawing ------------------------------------------------------------------------

// The bar and the menu, which change with every keystroke; the page itself does not.
function frame() {
  const found = L.problems(doc, schema);
  const errors = found.filter((p) => p.level === "error").length;
  const status = $("problems");
  status.className = `status${errors ? " error" : found.length ? " warning" : ""}`;
  status.textContent = errors ? `${errors} to fix` : found.length ? `${found.length} to check` : "No problems";
  const scroll = $("nav").scrollLeft;
  $("nav").replaceChildren(...Object.entries(PAGES).map(([id, [label]]) => {
    const all = found.filter((p) => p.page === id), red = all.filter((p) => p.level === "error");
    const bad = red.length > 0, here = bad ? red : all;
    return el("button", { type: "button", "aria-current": id === page ? "page" : undefined, onclick: () => go(id) }, label,
      here.length > 0 && el(`span.count${bad ? "" : ".warning"}`, { title: `${here.length} to look at` }, String(here.length)));
  }));
  $("nav").scrollLeft = scroll;
  return found;
}

function draw() {
  const found = frame();
  const scroll = window.scrollY;
  const nodes = page === "problems" ? problemsPage(found) : PAGES[page][1]();
  $("page").replaceChildren(...nodes.flat(Infinity).filter(Boolean));
  window.scrollTo(0, scroll);
}

function go(id) {
  page = id;
  draw();
  $("nav").querySelector("[aria-current]")?.scrollIntoView({ inline: "center", block: "nearest" });
  window.scrollTo(0, 0);
  $("page").focus({ preventScroll: true });
}

// --- Start ----------------------------------------------------------------------------

schema = await (await fetch("schema.json")).json();
for (const specs of Object.values(schema.settings)) {
  for (const s of Object.values(specs)) s.short = s.default.length < 40 && s.default !== "Required" ? s.default.replace(/^"|"$/g, "") : "";
}
$("file").onchange = (e) => readFile(e.target.files[0]);
$("fresh").onclick = async () => open(await (await fetch("starter.toml")).text(), true);
$("pasteOpen").onclick = () => { $("pasteBox").hidden = false; $("paste").focus(); };
$("pasteGo").onclick = () => open($("paste").value);
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(doc.toString());
    toast("Copied, keys included");
  } catch {
    toast("The browser did not allow copying. Use Download instead");
  }
};
$("download").onclick = download;
$("close").onclick = closeFile;
$("problems").onclick = () => go("problems");
for (const type of ["dragover", "dragleave", "drop"]) {
  window.addEventListener(type, (e) => {
    e.preventDefault();
    $("drop").classList.toggle("over", type === "dragover");
    if (type !== "drop") return;
    const file = e.dataTransfer.files[0];
    if (file && (!dirty || confirm("Open this file instead? Changes you have not downloaded will be lost."))) readFile(file);
  });
}
window.addEventListener("beforeunload", (e) => { if (doc && dirty) e.preventDefault(); });
