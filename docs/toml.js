// Edit a TOML file in place: only the values that change are rewritten, so
// comments, order and settings this page does not know about stay as they were.

export class TomlError extends Error {}

const BARE = /^[A-Za-z0-9_-]+/;

class Reader {
  constructor(text) { this.text = text; this.at = 0; }
  get rest() { return this.text.slice(this.at); }
  peek() { return this.text[this.at]; }
  fail(message) {
    const line = this.text.slice(0, this.at).split("\n").length;
    throw new TomlError(`Line ${line}: ${message}`);
  }
  spaces() { while (this.peek() === " " || this.peek() === "\t") this.at++; }
  // Blanks, newlines and comments, as allowed inside a list.
  filler() {
    for (;;) {
      const c = this.peek();
      if (c === " " || c === "\t" || c === "\n" || c === "\r") this.at++;
      else if (c === "#") while (this.at < this.text.length && this.peek() !== "\n") this.at++;
      else return;
    }
  }
  key() {
    const parts = [];
    for (;;) {
      this.spaces();
      const c = this.peek();
      if (c === '"' || c === "'") parts.push(this.string());
      else {
        const m = BARE.exec(this.rest);
        if (!m) this.fail("expected a setting name");
        parts.push(m[0]);
        this.at += m[0].length;
      }
      this.spaces();
      if (this.peek() !== ".") return parts;
      this.at++;
    }
  }
  string() {
    const q = this.peek();
    if (this.text.startsWith(q.repeat(3), this.at)) {
      const start = this.at + 3;
      let end = start;
      for (;;) {
        end = this.text.indexOf(q.repeat(3), end);
        if (end < 0) this.fail("a text in triple quotes is not closed");
        if (q === '"' && /(^|[^\\])(\\\\)*\\$/.test(this.text.slice(start, end))) { end++; continue; }
        break;
      }
      while (this.text[end + 3] === q) end++;
      const raw = this.text.slice(start, end).replace(/^\r?\n/, "");
      this.at = end + 3;
      return q === '"' ? this.unescape(raw.replace(/\\[ \t]*\r?\n\s*/g, "")) : raw;
    }
    let i = this.at + 1;
    while (this.text[i] !== q) {
      if (i >= this.text.length || this.text[i] === "\n") this.fail("a closing quote is missing");
      i += q === '"' && this.text[i] === "\\" ? 2 : 1;
    }
    const raw = this.text.slice(this.at + 1, i);
    const value = q === '"' ? this.unescape(raw) : raw;
    this.at = i + 1;
    return value;
  }
  unescape(raw) {
    const simple = { b: "\b", t: "\t", n: "\n", f: "\f", r: "\r", '"': '"', "\\": "\\" };
    return raw.replace(/\\(u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|[\s\S])/g, (_, e) => {
      if (e.length > 1) return String.fromCodePoint(parseInt(e.slice(1), 16));
      if (!(e in simple)) this.fail(`\\${e} is not allowed in a text`);
      return simple[e];
    });
  }
  value() {
    const c = this.peek();
    if (c === '"' || c === "'") return this.string();
    if (c === "[") {
      this.at++;
      const out = [];
      for (;;) {
        this.filler();
        if (this.peek() === "]") { this.at++; return out; }
        if (this.peek() === undefined) this.fail("a list is not closed with ]");
        out.push(this.value());
        this.filler();
        if (this.peek() === ",") this.at++;
        else if (this.peek() !== "]") this.fail("a comma is missing between two items of a list, or its closing ]");
      }
    }
    if (c === "{") {
      this.at++;
      const out = {};
      for (;;) {
        this.filler();
        if (this.peek() === "}") { this.at++; return out; }
        const key = this.key().join(".");
        if (this.peek() !== "=") this.fail("expected =");
        this.at++; this.spaces();
        out[key] = this.value();
        this.filler();
        if (this.peek() === ",") this.at++;
        else if (this.peek() !== "}") this.fail("expected , or }");
      }
    }
    const m = /^[^\s,\]}#]+/.exec(this.rest);
    if (!m) this.fail("a value is missing after =");
    const word = m[0];
    if (word === "true" || word === "false") { this.at += word.length; return word === "true"; }
    const number = word.replace(/_/g, "");
    if (/^[+-]?(\d+(\.\d+)?([eE][+-]?\d+)?)$/.test(number)) { this.at += word.length; return Number(number); }
    if (/^\d{4}-\d\d-\d\d|^\d\d:\d\d/.test(word) || /^[+-]?(inf|nan)$/.test(word) || /^0[xob]/.test(word)) {
      this.at += word.length;
      return word;
    }
    this.fail(/^(True|False)$/.test(word) ? `write ${word.toLowerCase()} in small letters` : `${word} needs quotes: "${word}"`);
  }
}

// A table: its heading line, the comment right above it, and its lines.
class Section {
  constructor(path, isArray, lead, head) {
    this.path = path; this.isArray = isArray;
    this.lead = lead;      // comment lines that belong to the heading
    this.head = head;      // the heading line itself, "" for the top of the file
    this.items = [];       // {text} for comments and blanks, {key, before, raw, after, value}
  }
  get name() { return this.path.join("."); }
  entry(key) { return this.items.find((i) => i.key === key); }
  has(key) { return Boolean(this.entry(key)); }
  get(key) { return this.entry(key)?.value; }
  keys() { return this.items.filter((i) => i.key !== undefined).map((i) => i.key); }
  set(key, value, raw = write(value)) {
    const found = this.entry(key);
    if (found) {
      if (JSON.stringify(found.value) === JSON.stringify(value)) return;
      found.raw = raw; found.value = value;
      return;
    }
    let i = this.items.length;
    while (i > 0 && this.items[i - 1].key === undefined) i--;
    // Into an empty table: after the comment that opens it.
    if (i === 0) while (i < this.items.length && /^\s*#/.test(this.items[i].text)) i++;
    if (i > 0) this.endLine(this.items[i - 1]);
    this.items.splice(i, 0, { key, before: `${key} = `, raw, after: "\n", value });
  }
  endLine(item) {
    if (item.key === undefined) { if (!item.text.endsWith("\n")) item.text += "\n"; }
    else if (!item.after.endsWith("\n")) item.after += "\n";
  }
  remove(key) { this.items = this.items.filter((i) => i.key !== key); }
  toString() {
    return this.lead + this.head + this.items.map((i) => (i.key === undefined ? i.text : i.before + i.raw + i.after)).join("");
  }
}

export class Document {
  constructor(text) {
    this.crlf = text.includes("\r\n");
    this.sections = parse(text.replace(/^\uFEFF/, "").replace(/\r\n/g, "\n"));
  }
  toString() {
    const text = this.sections.join("");
    return this.crlf ? text.replace(/\n/g, "\r\n") : text;
  }
  find(name) { return this.sections.find((s) => !s.isArray && s.name === name && s.head); }
  all(name) { return this.sections.filter((s) => s.isArray && s.name === name); }
  get(name, key) { return this.find(name)?.get(key); }
  set(name, key, value, raw) { (this.find(name) ?? this.add(name)).set(key, value, raw); }
  // Put a new table after (or before) another one, else at the end of its family, else of the file.
  add(name, { isArray = false, after, before, comment = "" } = {}) {
    const path = name.split(".");
    const head = isArray ? `[[${name}]]\n` : `[${name}]\n`;
    const section = new Section(path, isArray, comment ? comment.trim().split("\n").map((l) => `# ${l}\n`).join("") : "", head);
    let i = this.sections.length;
    if (before) i = this.sections.indexOf(before);
    else if (after) i = this.sections.indexOf(after) + 1;
    else {
      const family = this.sections.findLastIndex((s) => s.head && s.path[0] === path[0]);
      if (family >= 0) i = family + 1;
    }
    if (i > 0) this.blankAfter(this.sections[i - 1]);
    if (i < this.sections.length) section.items.push({ text: "\n" });
    this.sections.splice(i, 0, section);
    return section;
  }
  blankAfter(section) {
    const text = section.toString();
    if (!text.trim() && this.sections.indexOf(section) === 0) return;
    if (section.items.length) section.endLine(section.items.at(-1));
    else if (!section.head.endsWith("\n")) section.head += "\n";
    if (!section.toString().endsWith("\n\n")) section.items.push({ text: "\n" });
  }
  drop(section) {
    const i = this.sections.indexOf(section);
    // Comments further down, after a blank line, are about something else: keep them.
    const last = section.items.findLastIndex((x) => x.key !== undefined);
    const tail = section.items.slice(last + 1);
    const blank = tail.findIndex((x) => !x.text.trim());
    this.sections.splice(i, 1);
    const kept = blank < 0 ? [] : tail.slice(blank + 1);
    if (kept.some((x) => x.text.trim()) && i > 0) {
      this.blankAfter(this.sections[i - 1]);
      this.sections[i - 1].items.push(...kept);
    }
  }
  move(section, step, name) {
    const family = this.all(name);
    const other = family[family.indexOf(section) + step];
    if (!other) return;
    this.blankAfter(section); this.blankAfter(other);
    const i = this.sections.indexOf(section), j = this.sections.indexOf(other);
    [this.sections[i], this.sections[j]] = [other, section];
  }
  // Turn a table (and the tables under it) into comments, and back.
  commentOut(name) {
    const family = this.sections.filter((s) => s.head && (s.name === name || s.name.startsWith(`${name}.`)));
    for (const s of family) {
      const i = this.sections.indexOf(s);
      const last = s.items.findLastIndex((x) => x.key !== undefined);
      const own = s.items.slice(0, last + 1), tail = s.items.slice(last + 1);
      const whole = new Section(s.path, s.isArray, "", s.head);
      whole.items = own;
      const text = whole.toString().replace(/\n$/, "").split("\n").map((l) => (l ? `# ${l}` : "#")).join("\n") + "\n";
      const before = this.sections[i - 1] ?? this.sections[0];
      this.sections.splice(i, 1);
      this.blankAfter(before);
      before.items.push({ text: s.lead + text }, ...tail);
    }
    this.sections = parse(this.sections.join(""));
  }
  uncomment(name) {
    const lines = this.sections.join("").split("\n");
    const heading = new RegExp(`^#\\s?\\[${name.replace(".", "\\.")}\\]\\s*(#.*)?$`);
    const start = lines.findIndex((l) => heading.test(l));
    if (start < 0) return false;
    let end = start;
    while (end < lines.length && lines[end].startsWith("#")) end++;
    const block = lines.slice(start, end).map((l) => l.replace(/^# ?/, ""));
    try {
      const text = [...lines.slice(0, start), ...block, ...lines.slice(end)].join("\n");
      this.sections = parse(text);
      return true;
    } catch (e) {
      if (e instanceof TomlError) return false;
      throw e;
    }
  }
}

function parse(text) {
  const r = new Reader(text);
  const sections = [new Section([], false, "", "")];
  const seen = new Set();
  let current = sections[0];
  while (r.at < text.length) {
    const start = r.at;
    r.spaces();
    const c = r.peek();
    if (c === undefined || c === "\n" || c === "#") {
      const end = text.indexOf("\n", r.at);
      r.at = end < 0 ? text.length : end + 1;
      current.items.push({ text: text.slice(start, r.at) });
      continue;
    }
    if (c === "[") {
      const isArray = text[r.at + 1] === "[";
      r.at += isArray ? 2 : 1;
      const path = r.key();
      if (!r.rest.startsWith(isArray ? "]]" : "]")) r.fail(`the heading needs ${isArray ? "]]" : "]"} at its end`);
      r.at += isArray ? 2 : 1;
      endOfLine(r);
      const id = path.join(".");
      if (!isArray && seen.has(id)) r.fail(`[${id}] is in the file twice`);
      if (!isArray) seen.add(id);
      let lead = "";
      while (current.items.length && /^\s*#/.test(current.items.at(-1).text ?? "")) lead = current.items.pop().text + lead;
      current = new Section(path, isArray, lead, text.slice(start, r.at));
      sections.push(current);
      continue;
    }
    const key = r.key().join(".");
    if (r.peek() !== "=") r.fail(`expected = after ${key}`);
    r.at++; r.spaces();
    const valueAt = r.at;
    const value = r.value();
    const valueEnd = r.at;
    endOfLine(r);
    if (current.has(key)) r.fail(`${key} is in the same block twice. Put everything in one`);
    current.items.push({ key, before: text.slice(start, valueAt), raw: text.slice(valueAt, valueEnd), after: text.slice(valueEnd, r.at), value });
  }
  return sections;
}

function endOfLine(r) {
  r.spaces();
  if (r.peek() === "#") while (r.at < r.text.length && r.peek() !== "\n") r.at++;
  if (r.peek() === "\n") r.at++;
  else if (r.peek() !== undefined) r.fail(`did not expect ${r.rest.split("\n")[0].slice(0, 20)}`);
}

export function quote(text) {
  return `"${String(text).replace(/[\\"]/g, "\\$&").replace(/\n/g, "\\n").replace(/\r/g, "\\r").replace(/\t/g, "\\t")
    .replace(/[\x00-\x1f\x7f]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`)}"`;
}

export function write(value) {
  if (typeof value === "string") return quote(value);
  if (Array.isArray(value)) return list(value);
  return String(value);
}

// A list on one line when it fits, else wrapped; with notes, five to a line and what they are.
export function list(values, notes) {
  const items = values.map(write);
  const line = `[${items.join(", ")}]`;
  if (!notes && line.length <= 80) return line;
  const rows = [];
  if (notes) {
    for (let i = 0; i < items.length; i += 5) {
      const said = values.slice(i, i + 5).map((v) => notes[v]).filter(Boolean).join(", ");
      const row = `    ${items.slice(i, i + 5).join(", ")},`;
      rows.push(said ? `${row.padEnd(44)}# ${said}` : row);
    }
  } else {
    let row = "   ";
    for (const item of items) {
      if (row.length + item.length + 2 > 92 && row.trim()) { rows.push(row); row = "   "; }
      row += ` ${item},`;
    }
    rows.push(row);
  }
  return `[\n${rows.join("\n")}\n]`;
}
