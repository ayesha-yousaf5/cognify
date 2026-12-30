/* Small helpers used by every other file. */

const $ = (id) => document.getElementById(id);

/** Make an element. Text is always added as text, never as HTML. */
function make(tag, options = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(options)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'text') el.textContent = value;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...children.filter((c) => c !== null && c !== undefined));
  return el;
}

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}

/** AI text is Markdown. Clean it, so hidden code in a paper can never run. */
function prose(text) {
  const el = make('div', { class: 'prose' });
  try {
    el.innerHTML = DOMPurify.sanitize(marked.parse(text || ''), { FORBID_TAGS: ['img', 'style', 'form', 'input'] });
  } catch {
    el.textContent = text || '';
  }
  return el;
}

/** The visitor's own Groq key on the public website. It lives only as long as the tab. */
const groqKey = {
  get() { try { return sessionStorage.getItem('groq-key') || ''; } catch { return this.value || ''; } },
  set(key) {
    this.value = key;
    try { if (key) sessionStorage.setItem('groq-key', key); else sessionStorage.removeItem('groq-key'); } catch { /* kept in memory */ }
  },
};
let publicSite = false;

/** The secret code of this browser's private space on the public website. */
const visitor = {
  get() { try { return localStorage.getItem('cognify-visitor') || ''; } catch { return this.value || ''; } },
  set(code) { this.value = code; try { localStorage.setItem('cognify-visitor', code); } catch { /* kept in memory */ } },
};

/** Cognify may run under a longer address, so "/api/x" is looked up next to the page. */
const address = (path) => new URL(path.replace(/^\//, ''), document.baseURI.replace(/[?#].*$/, '')).href;

/** Send a request. On the public website it goes in an envelope with the visitor's code and key. */
async function send(path, options = {}) {
  if (!publicSite) return fetch(address(path), options);
  const content = new Response(options.body ?? '');
  const type = options.headers?.['Content-Type'] || content.headers.get('Content-Type');
  const envelope = JSON.stringify({ visitor: visitor.get(), key: groqKey.get(), method: options.method || 'GET', path, type });
  return fetch(address('/api/private'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream' },
    body: new Blob([envelope, '\n', await content.blob()]),
  });
}

/** The address of a picture or file. On the public website it is private, so it is fetched first. */
async function fileAddress(path) {
  if (!publicSite) return address(path);
  const response = await send(path);
  if (!response.ok) throw new Error('The file could not be loaded.');
  return URL.createObjectURL(await response.blob());
}

async function api(path, options = {}) {
  const { json, ...rest } = options;
  if (json) Object.assign(rest, { method: rest.method || 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(json) });
  let response;
  try {
    response = await send(path, rest);
  } catch {
    throw new Error(publicSite ? 'The website did not answer. Check your internet, or try again in a minute.' : 'Cognify is not running. Start it again with "python run.py".');
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Something went wrong (${response.status}).`);
  return data;
}

function say(text, bad = false) {
  const el = make('p', { class: bad ? 'bad' : '', text });
  $('messages').append(el);
  setTimeout(() => el.remove(), bad ? 7000 : 3500);
}
