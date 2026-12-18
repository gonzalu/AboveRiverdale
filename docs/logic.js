// What the settings mean: the airlines and kinds of aircraft behind the tick
// boxes, what is wrong with a file, and what the rules do with an aircraft.

import { Document, list } from "./toml.js";

export const AIRLINES = [
  ["Big US airlines", { AAL: "American", DAL: "Delta", UAL: "United", SWA: "Southwest", JBU: "JetBlue", NKS: "Spirit", FFT: "Frontier", ASA: "Alaska", AAY: "Allegiant", MXY: "Breeze" }],
  ["US regional airlines, flying for the big ones", { EDV: "Endeavor", RPA: "Republic", SKW: "SkyWest", ENY: "Envoy", JIA: "PSA", PDT: "Piedmont", GJS: "GoJet", UCA: "CommuteAir", ASH: "Mesa", AWI: "Air Wisconsin" }],
  ["Canada", { ACA: "Air Canada", JZA: "Jazz", ROU: "Rouge", WJA: "WestJet", POE: "Porter" }],
  ["Cargo", { FDX: "FedEx", UPS: "UPS", GTI: "Atlas Air", CLX: "Cargolux", GEC: "Lufthansa Cargo" }],
  ["From abroad", { BAW: "British Airways", VIR: "Virgin Atlantic", EIN: "Aer Lingus", AFR: "Air France", KLM: "KLM", DLH: "Lufthansa", SWR: "Swiss", THY: "Turkish", ELY: "El Al", UAE: "Emirates", ETD: "Etihad", QTR: "Qatar", AIC: "Air India", KAL: "Korean Air", SIA: "Singapore", AVA: "Avianca", CMP: "Copa" }],
];
export const AIRLINE_NAMES = Object.assign({}, ...AIRLINES.map(([, a]) => a));

const BIZJETS = ["GLF2", "GLF3", "GLF4", "GLF5", "GLF6", "GA5C", "GA6C", "GA7C", "GA8C", "G150", "G280", "GALX", "ASTR", "WW24", "GLEX", "GL5T", "GL7T", "CL30", "CL35", "CL60", "C25A", "C25B", "C25C", "C25M", "C500", "C501", "C510", "C525", "C550", "C551", "C55B", "C560", "C56X", "C650", "C680", "C68A", "C700", "C750", "FA10", "FA20", "FA50", "FA6X", "FA7X", "FA8X", "F2TH", "F900", "LJ24", "LJ25", "LJ31", "LJ35", "LJ40", "LJ45", "LJ55", "LJ60", "LJ75", "E35L", "E50P", "E545", "E550", "E55P", "H25A", "H25B", "H25C", "HA4T", "PRM1", "BE40", "EA50", "HDJT", "PC24", "SF50"];
const SEAPLANES = ["A5", "CAT", "CL2P", "CL2T", "DH2T", "DH3T", "DHC2", "DHC3", "G21", "G44", "G73", "G73T", "LA4", "LA25", "SEAW", "SREY", "U16"];
const AIRLINERS = ["A19N", "A20N", "A21N", "A319", "A320", "A321", "A332", "A333", "A339", "A359", "A35K", "B37M", "B38M", "B39M", "B737", "B738", "B739", "B752", "B753", "B763", "B764", "B772", "B77W", "B788", "B789", "B78X", "BCS1", "BCS3", "CRJ2", "CRJ7", "CRJ9", "DH8D", "E135", "E145", "E45X", "E170", "E75L", "E75S", "E190", "E195", "E290", "E295"];

// Each kind is a skip rule while its box is not ticked. `on` is the condition that makes it.
export const KINDS = [
  { id: "military", label: "Military aircraft", on: { military: true } },
  { id: "bizjet", label: "Business jets", on: { type: BIZJETS } },
  { id: "helicopter", label: "Helicopters", on: { category: ["helicopter"] } },
  { id: "light", label: "Small private aircraft", note: "Those that say they are light: Cessnas, Pipers and so on", on: { category: ["light"] } },
  { id: "seaplane", label: "Seaplanes", note: "By type. Caravans on floats have the same type as those on wheels, so they stay", on: { type: SEAPLANES } },
  { id: "slow", label: "Gliders, balloons and ultralights", on: { category: ["glider", "balloon", "ultralight"] } },
  { id: "nameless", label: "Airliners that sent no callsign", note: "The bot cannot tell which airline these are", on: { callsign_known: false, type: AIRLINERS } },
  { id: "temporary", label: "Signals with a temporary ID", note: "Mostly aircraft already seen, with no name or type", on: { anonymous: true } },
];

export const SPECIAL_TAGS = [
  ["#Government", ["government"]],
  ["#ForeignMilitary", ["foreign_military"]],
  ["#Famous", ["famous"]],
  ["#SpecialLivery", ["liveries"]],
  ["#Special", ["brands", "unusual", "favorites", "historic", "executive", "police", "medical", "firefighting", "coastguard"]],
];

export const DO = ["skip", "tag", "template", "append"];
const GUARDS = ["military", "special"];
const rules = (doc) => doc.all("post.rules");
const same = (a, b) => a.length === b.length && a.every((k) => b.includes(k));

// The skip rule that looks at exactly these things, apart from sparing the military and specials.
function skipRule(doc, keys) {
  return rules(doc).find((r) => r.get("skip") === true && r.get("military") !== true && r.get("special") !== true
    && same(r.keys().filter((k) => k !== "skip" && !GUARDS.includes(k)), keys));
}

export function specialsOn(doc) {
  const s = doc.find("specials");
  return Boolean(s) && s.get("enabled") !== false;
}

function addSkip(doc, comment) {
  const all = rules(doc);
  const lastSkip = all.findLast((r) => r.get("skip") === true);
  const where = lastSkip ? { after: lastSkip } : all.length ? { before: all[0] } : { after: doc.find("post") ?? doc.add("post") };
  const rule = doc.add("post.rules", { isArray: true, comment, ...where });
  rule.set("skip", true);
  return rule;
}

function spare(doc, rule) {
  rule.set("military", false);
  if (specialsOn(doc)) rule.set("special", false);
}

export function skippedAirlines(doc) { return skipRule(doc, ["airline"])?.get("airline") ?? []; }

export function setAirlines(doc, codes) {
  let rule = skipRule(doc, ["airline"]);
  if (!codes.length) { if (rule) doc.drop(rule); return; }
  if (!rule) {
    rule = addSkip(doc, "Leave out these airlines: the first three letters of the callsign.");
    spare(doc, rule);
  }
  rule.set("airline", codes, list(codes, AIRLINE_NAMES));
}

export function kindPosted(doc, kind) {
  if (kind.id === "military") return !rules(doc).some((r) => r.get("skip") === true && r.get("military") === true && r.keys().length === 2);
  if (kind.id === "temporary") return !rules(doc).some((r) => r.get("skip") === true && r.get("anonymous") === true && r.keys().length === 2);
  const key = kind.on.type ? "type" : "category";
  const keys = Object.keys(kind.on);
  const have = new Set((skipRule(doc, keys)?.get(key) ?? []).map((v) => v.toLowerCase()));
  return !kind.on[key].every((v) => have.has(v.toLowerCase()));
}

export function setKind(doc, kind, posted) {
  if (kindPosted(doc, kind) === posted) return;
  if (kind.id === "military" || kind.id === "temporary") {
    const [key] = Object.keys(kind.on);
    if (posted) for (const r of rules(doc).filter((r) => r.get("skip") === true && r.get(key) === true && r.keys().length === 2)) doc.drop(r);
    else addSkip(doc, `Leave out: ${kind.label.toLowerCase()}.`).set(key, true);
    return;
  }
  const key = kind.on.type ? "type" : "category";
  const keys = Object.keys(kind.on);
  let rule = skipRule(doc, keys);
  const have = rule?.get(key) ?? [];
  const mine = kind.on[key].map((v) => v.toLowerCase());
  const others = have.filter((v) => !mine.includes(v.toLowerCase()));
  if (posted) {
    if (others.length) rule.set(key, others);
    else doc.drop(rule);
    return;
  }
  if (!rule) {
    rule = addSkip(doc, keys.length > 1 ? `Leave out: ${kind.label.toLowerCase()}.` : `Leave out some kinds of aircraft, by ${key}.`);
    spare(doc, rule);
    for (const k of keys) if (k !== key) rule.set(k, kind.on[k]);
  }
  rule.set(key, [...others, ...kind.on[key]]);
}

export function setSpecials(doc, on, defaultGroups) {
  if (!on) { doc.set("specials", "enabled", false); return; }
  const section = doc.find("specials") ?? doc.add("specials", {
    before: doc.find("web") ?? doc.find("tracker"),
    comment: "Governments, foreign militaries, famous owners, company jets and special liveries.",
  });
  if (section.has("enabled")) section.set("enabled", true);
  if (!section.has("groups")) section.set("groups", defaultGroups);
  const tracker = doc.find("tracker") ?? doc.add("tracker");
  if (!tracker.has("special_distance_alarm")) tracker.set("special_distance_alarm", tracker.get("military_distance_alarm") ?? "10 mi");
  // A skip rule that spares the military spares the specials too.
  for (const r of rules(doc)) if (r.get("skip") === true && r.get("military") === false && !r.has("special") && !r.has("special_group")) r.set("special", false);
  const all = rules(doc);
  let after = all.findLast((r) => r.get("tag") === "#Military") ?? all.findLast((r) => r.get("skip") === true) ?? all.at(-1) ?? doc.find("post") ?? doc.add("post");
  for (const [tag, groups] of SPECIAL_TAGS) {
    if (all.some((r) => r.get("tag") === tag)) continue;
    after = doc.add("post.rules", { isArray: true, after });
    after.set("tag", tag); after.set("special_group", groups);
  }
  if (!all.some((r) => (r.get("append") ?? "").includes("${special}") || (r.get("template") ?? "").includes("${special}"))) {
    after = doc.add("post.rules", { isArray: true, after, comment: "Say who or what makes it special." });
    after.set("special", true); after.set("append", "${special}.");
  }
  const x = doc.find("x");
  if (x && !x.has("never_tagged") && !doc.all("x.rules").length) x.set("never_tagged", ["#Famous"]);
}

export function tagsOf(doc, account) {
  const own = account ? doc.all(`${account}.rules`) : [];
  return [...new Set((own.length ? own : rules(doc)).map((r) => r.get("tag")).filter(Boolean))];
}

// --- Checking -------------------------------------------------------------

const UNITS = {
  distance: { mi: 1609.344, mile: 1609.344, miles: 1609.344, nmi: 1852, km: 1000, m: 1, ft: 0.3048, feet: 0.3048 },
  time: { s: 1, sec: 1, second: 1, seconds: 1, min: 60, minute: 60, minutes: 60, h: 3600, hour: 3600, hours: 3600, d: 86400, day: 86400, days: 86400 },
  speed: { mph: 0.44704, kt: 0.514444, knot: 0.514444, knots: 0.514444, "km/h": 0.277778, kph: 0.277778, "m/s": 1 },
  climb: { "ft/min": 0.00508, "m/s": 1, "m/min": 1 / 60 },
};
export const UNIT_NAMES = { distance: ["mi", "nmi", "km", "m", "ft"], time: ["s", "min", "h", "d"], speed: ["mph", "kt", "km/h", "m/s"], climb: ["ft/min", "m/s"] };

export function amount(text, kind) {
  const m = /^\s*([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z/]+)\s*$/.exec(text ?? "");
  const factor = m && Object.hasOwn(UNITS[kind], m[2]) ? UNITS[kind][m[2]] : undefined;
  return factor === undefined ? null : { number: Number(m[1]), unit: m[2], si: Number(m[1]) * factor };
}

export function wrongValue(value, spec) {
  if (value === undefined) return null;
  switch (spec.type) {
    case "distance": case "time": case "speed": case "climb": {
      if (typeof value !== "string") return `needs quotes and a unit, such as "${{ distance: "2 mi", time: "1 h", speed: "300 mph", climb: "500 ft/min" }[spec.type]}"`;
      return amount(value, spec.type) ? null : `"${value}" is not an amount with a unit it knows (${UNIT_NAMES[spec.type].join(", ")})`;
    }
    case "switch": return typeof value === "boolean" ? null : "must be true or false";
    case "number": return typeof value === "number" ? null : "must be a number, without quotes";
    case "integer": return Number.isInteger(value) ? null : "must be a whole number, without quotes";
    case "choice": return spec.choices.includes(value) ? null : `must be one of ${spec.choices.join(", ")}`;
    case "list": return Array.isArray(value) && value.every((v) => typeof v === "string") ? null : 'must be a list, such as ["a", "b"]';
    case "text": case "secret": return typeof value === "string" ? null : "must be text, in quotes";
    default: return null;
  }
}

const placeholder = (v) => /^\.{3}$|^x{4}-x{4}|^THAA\.\.\.$/.test(v ?? "") || v === "yourbot.bsky.social";

// Everything the bot would refuse, as {level, where, page, text}.
export function problems(doc, schema) {
  const out = [];
  const say = (page, where, text, level = "error") => out.push({ level, where, page, text });
  const pageOf = { receiver: "receiver", source: "receiver", tracker: "distances", specials: "specials", bluesky: "accounts", threads: "accounts", x: "accounts", post: "text", render: "map" };

  for (const [name, keys] of [["receiver", ["latitude_deg", "longitude_deg"]], ["tracker", ["distance_alarm", "elevation_alarm_deg"]]]) {
    for (const k of keys) if (doc.get(name, k) === undefined) say(pageOf[name], `[${name}] ${k}`, "is missing, and the bot needs it");
  }
  for (const s of doc.sections) {
    const spec = schema.settings[s.name];
    if (!s.head || s.isArray || !spec) continue;
    for (const k of s.keys()) {
      const wrong = spec[k] && wrongValue(s.get(k), spec[k]);
      if (wrong) say(pageOf[s.name] ?? "settings", `[${s.name}] ${k}`, wrong);
      else if (!spec[k] && !k.includes(".")) say("settings", `[${s.name}] ${k}`, "is not a setting the bot knows, so it does nothing", "warning");
    }
  }
  const lat = doc.get("receiver", "latitude_deg"), lon = doc.get("receiver", "longitude_deg");
  if (Math.abs(lat) > 90) say("receiver", "Latitude", "must be between -90 and 90");
  if (Math.abs(lon) > 180) say("receiver", "Longitude", "must be between -180 and 180");
  if (lat === 33.7458 && lon === -117.8261) say("receiver", "Your location", "is still the example, Tustin in California", "warning");
  const urls = [doc.get("source", "urls") ?? doc.get("source", "url") ?? []].flat();
  if (doc.get("source", "urls") && doc.get("source", "url")) say("receiver", "[source]", "has both url and urls. Keep one");
  if (doc.find("source")?.has("urls") && !urls.length) say("receiver", "Receivers", "needs at least one address");
  if (new Set(urls).size !== urls.length) say("receiver", "Receivers", "has the same address twice");
  for (const u of urls) if (typeof u === "string" && (/YOUR-PI|PI-ON|PI-IN/.test(u) || !/^https?:\/\/\S+$/.test(u))) say("receiver", "Receivers", `${u || "an empty line"} is not the address of your receiver`);
  if (typeof doc.get("render", "operator_contact") === "string" && /\/YOU\//.test(doc.get("render", "operator_contact"))) say("receiver", "Your contact", "is still the example", "warning");

  const groupNames = [...Object.keys(schema.groups), "favorites", ...doc.all("specials.aircraft").map((a) => a.get("group")).filter(Boolean)];
  for (const g of [doc.get("specials", "groups") ?? []].flat()) if (!(g in schema.groups)) say("specials", "Groups", `${g} is not a group`);
  doc.all("specials.aircraft").forEach((a, i) => {
    const where = `Your special aircraft ${i + 1}`;
    if (!a.get("name")?.trim()) say("specials", where, "needs a name");
    if (!a.get("icao") && !a.get("registration")) say("specials", where, "needs a registration or an address");
    if (a.get("icao") && !/^[0-9a-f]{6}$/i.test(a.get("icao"))) say("specials", where, `${a.get("icao")} is not an address: six characters, 0 to 9 and A to F`);
  });

  for (const family of ["post.rules", "bluesky.rules", "threads.rules", "x.rules"]) {
    doc.all(family).forEach((r, i) => {
      const where = family === "post.rules" ? `Rule ${i}` : `[[${family}]] ${i}`;
      const bad = (text) => say("rules", where, text);
      const does = DO.filter((k) => (k === "skip" ? r.get(k) === true : r.has(k)));
      if (!does.length) bad("says when, but not what to do: skip, or add a hashtag or text");
      if (r.get("skip") === true && does.length > 1) bad("skips the aircraft, so it cannot have a hashtag or text as well");
      if (r.get("skip") === true && family !== "post.rules") bad("cannot skip: skip rules are shared by every account");
      for (const k of r.keys()) {
        if (DO.includes(k)) { if (typeof r.get(k) !== (k === "skip" ? "boolean" : "string")) bad(`${k} is written the wrong way`); continue; }
        const spec = schema.conditions[k];
        if (!spec) { bad(`${k} is not a word the bot knows`); continue; }
        const wrong = wrongValue(r.get(k), spec);
        if (wrong) { bad(`${k} ${wrong}`); continue; }
        const v = r.get(k);
        if (spec.type === "list") {
          if (!v.length) bad(`${k} is an empty list. Remove it`);
          const check = { airline: [/^[a-z]{3}$/i, "is not an airline's three letters"], icao: [/^[0-9a-f]{6}$/i, "is not an aircraft address"], weekdays: [/^(mon|tue|wed|thu|fri|sat|sun)/i, "is not a day"], origin: [/^\w{2,4}$/, "is not an airport code"], destination: [/^\w{2,4}$/, "is not an airport code"] }[k];
          for (const item of v) {
            if (check && !check[0].test(item.trim())) bad(`${item} ${check[1]}`);
            if (k === "special_group" && !groupNames.includes(item)) bad(`${item} is not a group of special aircraft`);
            if (k === "category" && !schema.categories.includes(item.toLowerCase()) && !/^[a-d]\d$/i.test(item)) bad(`${item} is not a category`);
          }
        }
        if (k === "hours" && !/^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$/.test(v)) bad(`hours must look like "23:00-07:00"`);
        if (/^special(_group)?$/.test(k) && v !== false && !specialsOn(doc)) say("rules", where, "looks for special aircraft, which are turned off, so it never matches", "warning");
      }
      for (const k of ["template", "append"]) for (const v of unknownVariables(r.get(k), schema)) bad(`\${${v}} is not something the text can show`);
    });
  }
  for (const s of ["post", "bluesky", "threads", "x"]) for (const v of unknownVariables(doc.get(s, "template"), schema)) say("text", `[${s}] template`, `\${${v}} is not something the text can show`);
  for (const l of [doc.get("post", "links") ?? []].flat()) if (!schema.links.includes(l)) say("text", "Links", `${l} is not a site it can link to`);
  for (const [name, needs] of [["bluesky", ["handle", "app_password"]], ["threads", ["access_token"]], ["x", ["client_id"]]]) {
    const s = doc.find(name);
    if (!s) continue;
    const label = { bluesky: "Bluesky", threads: "Threads", x: "X" }[name];
    for (const k of needs) if (!s.get(k) || placeholder(s.get(k))) say("accounts", label, `needs its ${schema.settings[name][k].type === "secret" ? "password or token" : k.replace("_", " ")} (${k})`);
    if (name === "x" && (placeholder(s.get("access_token")) || placeholder(s.get("refresh_token")) || !s.get("access_token"))) say("accounts", label, "has no tokens yet. Run x-login, as the README says, and put both here", "warning");
    const tags = tagsOf(doc, name);
    for (const k of ["only_tagged", "never_tagged"]) {
      if (!s.has(k)) continue;
      const v = [s.get(k)].flat();
      if (!v.length) say("accounts", label, `${k} is an empty list. Remove it`);
      for (const t of v) if (!tags.includes(t)) say("accounts", label, `${t} in ${k} is not a hashtag of any rule`);
    }
    if (name === "x" && tags.includes("#Famous") && specialsOn(doc) && !(s.get("never_tagged") ?? []).includes("#Famous")) {
      say("accounts", label, "may post famous people's jets. X has suspended accounts for that", "warning");
    }
  }
  if (doc.find("threads") && !doc.find("bluesky") && (doc.get("threads", "images") ?? "bluesky") === "bluesky") say("accounts", "Threads", "takes its images from the Bluesky post. Turn Bluesky on, or set images to none");
  if ((doc.get("post", "photo") ?? "none") !== "none" && !doc.get("render", "operator_contact")) say("text", "Photo", "needs a contact, on the Receiver page");
  return out;
}

export function unknownVariables(text, schema) {
  if (typeof text !== "string") return [];
  return [...text.matchAll(/\$\{(\w+)\}/g)].map((m) => m[1]).filter((v) => !schema.variables.includes(v));
}

// --- Trying an aircraft ----------------------------------------------------

const CODES = { A1: "light", A2: "small", A3: "large", A4: "large", A5: "heavy", A6: "high-performance", A7: "helicopter" };

// Does the rule match? null when it depends on something the page was not told.
export function matches(rule, plane) {
  let unsure = false;
  const within = (value, k, kind) => {
    const bound = (end) => {
      const raw = rule.get(`${k}_${end}`) ?? rule.get(`${k}_${end}_deg`);
      return raw === undefined ? undefined : kind ? amount(raw, kind)?.si : raw;
    };
    const low = bound("min"), high = bound("max");
    if (low === undefined && high === undefined) return true;
    if (value === undefined) return null;
    if (k === "heading" && (low ?? 0) > (high ?? 360)) return value >= low || value <= high;
    return (low === undefined || value >= low) && (high === undefined || value <= high);
  };
  const tests = [
    within(plane.altitude, "altitude", "distance"), within(plane.distance, "distance", "distance"),
    within(plane.speed, "speed", "speed"), within(plane.climb, "vertical_rate", "climb"),
    within(plane.elevation, "elevation"), within(plane.heading, "heading"),
    within(plane.year, "year"), within(plane.seen, "seen"),
  ];
  const upper = (v) => v.map((x) => x.trim().toUpperCase());
  for (const k of rule.keys()) {
    const v = rule.get(k);
    if (DO.includes(k) || /_(min|max)(_deg)?$/.test(k)) continue;
    if (k === "airline") tests.push(/^[A-Z]{3}\d/.test(plane.flight) && upper(v).includes(plane.flight.slice(0, 3)));
    else if (k === "type") tests.push(plane.type ? upper(v).includes(plane.type) : false);
    else if (k === "category") tests.push(plane.category === undefined ? null : v.some((x) => (CODES[x.toUpperCase()] ?? x.toLowerCase()) === plane.category));
    else if (k === "military") tests.push(plane.military === v);
    else if (k === "special") tests.push(Boolean(plane.special) === v);
    else if (k === "special_group") tests.push(v.includes(plane.special));
    else if (k === "callsign_known") tests.push(Boolean(plane.flight) === v);
    else if (k === "anonymous") tests.push(v === false);
    else if (k === "on_ground") tests.push(v === false);
    else tests.push(null);
  }
  if (tests.includes(false)) return false;
  unsure = tests.includes(null);
  return unsure ? null : true;
}

export function verdict(doc, plane) {
  const t = (k) => amount(doc.get("tracker", k), "distance")?.si;
  const limits = [["distance_alarm", true], ["military_distance_alarm", plane.military], ["special_distance_alarm", Boolean(plane.special)]];
  const near = limits.filter(([k, applies]) => applies && t(k) !== undefined && plane.distance < t(k)).map(([k]) => k);
  const high = plane.elevation !== undefined && plane.elevation > (doc.get("tracker", "elevation_alarm_deg") ?? 90);
  if (!near.length && !high) return { result: "far" };
  const maybe = [];
  let skippedBy = -1;
  const hits = [];
  rules(doc).forEach((r, i) => {
    const m = matches(r, plane);
    if (m === null) maybe.push(i);
    else if (m) { if (r.get("skip") === true) { if (skippedBy < 0) skippedBy = i; } else hits.push(i); }
  });
  if (skippedBy >= 0) return { result: "skipped", rule: skippedBy, maybe: [] };
  const tags = [...new Set(hits.map((i) => rules(doc)[i].get("tag")).filter(Boolean))];
  const accounts = {};
  for (const name of ["bluesky", "threads", "x"]) {
    const s = doc.find(name);
    if (!s) continue;
    const own = doc.all(`${name}.rules`);
    const has = own.length ? own.filter((r) => matches(r, plane)).map((r) => r.get("tag")) : tags;
    const never = (s.get("never_tagged") ?? []).filter((x) => has.includes(x));
    const only = s.get("only_tagged");
    accounts[name] = never.length ? `No: never posts ${never.join(", ")}`
      : only && !only.some((x) => has.includes(x)) ? "No: it has none of the hashtags this account posts" : "Yes";
  }
  return { result: "posted", why: near.length ? near[0] : "elevation_alarm_deg", tags, hits, maybe, accounts };
}

// --- Saying a rule in words --------------------------------------------------

export function sentence(rule) {
  const or = (v) => (v.length > 4 ? `${v.slice(0, 3).join(", ")} or ${v.length - 3} more` : v.join(" or "));
  const when = [];
  const range = (k, name) => {
    const g = (e) => rule.get(`${k}_${e}`) ?? rule.get(`${k}_${e}_deg`);
    const low = g("min"), high = g("max");
    if (low !== undefined && high !== undefined) when.push(`${name} is ${low} to ${high}`);
    else if (low !== undefined) when.push(`${name} is ${low} or more`);
    else if (high !== undefined) when.push(`${name} is ${high} or less`);
  };
  const flags = { military: ["it is military", "it is not military"], special: ["it is a special aircraft", "it is not a special aircraft"], interesting: ["the database marks it interesting", "the database does not mark it interesting"], callsign_known: ["it sent a callsign", "it sent no callsign"], anonymous: ["it has a temporary ID", "it has a real ID"], on_ground: ["it is on the ground", "it is in the air"], desc_known: ["its type name is known", "its type name is not known"], year_known: ["its year is known", "its year is not known"], route_known: ["its route is known", "its route is not known"], destination_known: ["its destination is known", "its destination is not known"] };
  const lists = { airline: "the airline is", type: "the type is", category: "it is in the category", icao: "its address is", special_group: "it is in the special group", desc_contains: "the type name contains", operator_contains: "the owner contains", origin: "it came from", destination: "it is going to", route_source: "the route came from", weekdays: "the day is" };
  const done = new Set();
  for (const k of rule.keys()) {
    const v = rule.get(k), base = k.replace(/_(min|max)(_deg)?$/, "");
    if (DO.includes(k)) continue;
    if (base !== k) {
      if (!done.has(base)) range(base, { altitude: "the altitude", distance: "the distance", speed: "the speed", vertical_rate: "the climb", elevation: "the height above the horizon", heading: "the heading", year: "the year built", seen: "the number of times posted" }[base] ?? base);
      done.add(base);
    } else if (flags[k] && typeof v === "boolean") when.push(flags[k][v ? 0 : 1]);
    else if (lists[k] && Array.isArray(v)) when.push(`${lists[k]} ${or(k === "airline" ? v.map((c) => AIRLINE_NAMES[c] ?? c) : v)}`);
    else if (k === "hours") when.push(`the time is ${v}`);
    else when.push(`${k} is ${JSON.stringify(v)}`);
  }
  const does = [];
  if (rule.get("skip") === true) does.push("leave it out");
  if (rule.has("tag")) does.push(`add ${rule.get("tag") || "a hashtag"}`);
  if (rule.has("append")) does.push(`add “${rule.get("append")}”`);
  if (rule.has("template")) does.push("use its own text");
  const doing = does.join(" and ") || "do nothing yet";
  return when.length ? `If ${when.join(", and ")}: ${doing}.` : `Always: ${doing}.`;
}

export { Document };
