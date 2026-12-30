/* The paper itself: page pictures, text you can select, highlights and page flags. */

class Reader {
  constructor() {
    this.box = $('pages');
    this.desk = $('desk');
    this.zoom = 1;
    this.layout = [];
    this.lit = null;
    $('zoom-in').addEventListener('click', () => this.setZoom(this.zoom + 0.2));
    $('zoom-out').addEventListener('click', () => this.setZoom(this.zoom - 0.2));
    new ResizeObserver(() => this.fit()).observe(this.desk);
    this.desk.addEventListener('scroll', () => this.showPageNumber(), { passive: true });
    this.watcher = new IntersectionObserver((seen) => {
      for (const s of seen) if (s.isIntersecting) this.addWords(s.target);
    }, { root: this.desk, rootMargin: '600px' });
  }

  open(paperId, layout) {
    this.paperId = paperId;
    this.layout = layout;
    this.lit = null;
    this.watcher.disconnect();
    for (const img of this.box.querySelectorAll('img[src^="blob:"]')) URL.revokeObjectURL(img.src);
    this.box.replaceChildren(...layout.map((page, i) => {
      const sheet = make('div', { class: 'sheet', 'data-page': i + 1, style: `aspect-ratio:${page.width}/${page.height}` },
        make('img', { src: publicSite ? null : address(this.picture(i + 1)), loading: 'lazy', alt: `Page ${i + 1}`, draggable: 'false' }),
        make('div', { class: 'marks' }),
        make('div', { class: 'words' }));
      this.watcher.observe(sheet);
      return sheet;
    }));
    this.desk.scrollTo(0, 0);
    this.fit();
    this.showPageNumber();
  }

  picture(number) { return `/api/papers/${this.paperId}/pages/${number}.png`; }

  /** On the public website, pictures are private and need the visitor's code. */
  async loadPicture(sheet) {
    try {
      sheet.querySelector('img').src = await fileAddress(this.picture(sheet.dataset.page));
    } catch {
      this.watcher.observe(sheet);        // try again when the page is seen again
    }
  }

  sheet(number) { return this.box.children[number - 1]; }

  fit() {
    const small = matchMedia('(max-width: 820px)').matches;
    const room = this.desk.clientWidth - (small ? 38 : 84);
    if (room > 0) this.box.style.setProperty('--fit', `${Math.min(room, 860)}px`);
  }

  setZoom(value) {
    const place = this.desk.scrollTop / this.desk.scrollHeight;
    this.zoom = Math.min(2.4, Math.max(0.6, value));
    this.box.style.setProperty('--zoom', this.zoom.toFixed(1));
    this.desk.scrollTop = place * this.desk.scrollHeight;
  }

  showPageNumber() {
    if (!this.layout.length) return;
    const middle = this.desk.getBoundingClientRect().top + this.desk.clientHeight / 2;
    let now = 1;
    for (const sheet of this.box.children) if (sheet.getBoundingClientRect().top < middle) now = +sheet.dataset.page;
    $('page-now').textContent = `Page ${now} of ${this.layout.length}`;
  }

  /** Invisible text over the picture, so words can be selected. */
  addWords(sheet) {
    this.watcher.unobserve(sheet);
    if (publicSite && !sheet.querySelector('img').src) this.loadPicture(sheet);
    if (sheet.querySelector('.words').childElementCount) return;
    const page = this.layout[sheet.dataset.page - 1];
    const words = sheet.querySelector('.words');
    const spans = page.lines.map((line) => make('span', {
      text: `${line.t}\n`,
      style: `left:${line.x * 100}%;top:${line.y * 100}%;font-size:${line.h * (page.height / page.width) * 100}cqw`,
    }));
    words.append(...spans);
    const full = words.clientWidth;
    const widths = spans.map((s) => s.offsetWidth);
    spans.forEach((s, i) => { if (widths[i]) s.style.transform = `scaleX(${(page.lines[i].w * full) / widths[i]})`; });
  }

  /** items: [{id, kind, source, label, open}] */
  showMarks(items) {
    for (const old of this.box.querySelectorAll('.marks i, .flag')) old.remove();
    for (const { id, kind, source, label, open } of items) {
      const sheet = source && this.sheet(source.page);
      if (!sheet) continue;
      for (const m of source.marks) {
        sheet.querySelector('.marks').append(make('i', {
          class: `k-${kind}`, 'data-mark': id,
          style: `left:${m.x * 100 - 0.3}%;top:${m.y * 100}%;width:${m.w * 100 + 0.6}%;height:${m.h * 100}%`,
        }));
      }
      sheet.append(make('button', {
        class: `flag k-${kind}`, 'data-mark': id, title: label, 'aria-label': `Open note: ${label}`,
        style: `top:${source.marks[0].y * 100}%`, onclick: open,
      }));
    }
    this.light(this.lit);
  }

  light(id) {
    this.lit = id;
    for (const el of document.querySelectorAll('[data-mark]')) el.classList.toggle('now', el.dataset.mark === id);
  }

  goTo(source, id) {
    const sheet = this.sheet(source.page);
    if (!sheet) return;
    this.light(null);
    const top = sheet.offsetTop + source.marks[0].y * sheet.offsetHeight - this.desk.clientHeight * 0.35;
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.desk.scrollTo({ top, behavior: still || Math.abs(top - this.desk.scrollTop) > 4000 ? 'auto' : 'smooth' });
    requestAnimationFrame(() => this.light(id));
  }
}

/** The small menu for selected text: highlight it, or explain it. */
class Selector {
  constructor() {
    this.menu = $('select-menu');
    this.card = $('explain-card');
    this.turn = 0;
    document.addEventListener('selectionchange', () => {
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.offer(), 250);
    });
    $('desk').addEventListener('scroll', () => { this.menu.hidden = true; }, { passive: true });
    this.menu.addEventListener('pointerdown', (e) => e.preventDefault());      // keep the selection
    $('explain-button').addEventListener('click', () => this.explain());
    $('highlight-button').addEventListener('click', () => this.highlight());
    $('explain-close').addEventListener('click', () => this.close());
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.close(); });
  }

  close() {
    this.turn += 1;
    this.card.hidden = true;
    this.menu.hidden = true;
  }

  offer() {
    const selection = getSelection();
    const node = selection.anchorNode;
    const words = node && (node.nodeType === 1 ? node : node.parentElement)?.closest('.words');
    const text = words ? selection.toString().replace(/([a-z])-\s*\n\s*(?=[a-z])/g, '$1').replace(/\s+/g, ' ').trim() : '';
    if (text.length < 3) { this.menu.hidden = true; return; }
    this.text = text;
    this.page = +words.closest('.sheet').dataset.page;
    this.marks = this.places(selection.getRangeAt(0), words);
    const box = selection.getRangeAt(0).getBoundingClientRect();
    this.menu.style.left = `${Math.min(innerWidth - 134, Math.max(134, box.left + box.width / 2))}px`;
    this.menu.style.top = `${Math.min(innerHeight - 130, Math.max(64, box.bottom))}px`;
    this.menu.hidden = false;
  }

  /** Where the selected text is on its page. Empty if it runs over more than one page. */
  places(range, words) {
    if (!words.contains(range.startContainer) || !words.contains(range.endContainer)) return [];
    const page = words.getBoundingClientRect();
    const share = (v) => Math.min(1, Math.max(0, +v.toFixed(4)));
    const found = [];
    for (const line of words.children) {
      if (!range.intersectsNode(line) || !line.firstChild) continue;
      const part = document.createRange();
      const text = line.firstChild;
      part.setStart(text, text === range.startContainer ? range.startOffset : 0);
      part.setEnd(text, text === range.endContainer ? range.endOffset : text.length - 1);
      const box = part.getBoundingClientRect();
      if (box.width < 1) continue;
      found.push({ x: share((box.left - page.left) / page.width), y: share((box.top - page.top) / page.height), w: share(box.width / page.width), h: share(box.height / page.height) });
    }
    return found;
  }

  async highlight() {
    this.menu.hidden = true;
    if (!this.marks.length) { say('Select text on one page at a time.', true); return; }
    const added = await app.notes.mine.add({ page: this.page, quote: this.text, marks: this.marks });
    if (added) getSelection().removeAllRanges();
  }

  async explain() {
    const turn = ++this.turn;
    this.menu.hidden = true;
    $('explain-passage').textContent = this.text;
    $('explain-text').replaceChildren(make('p', { text: 'Writing an explanation…' }));
    this.card.hidden = false;
    let result;
    try {
      result = prose((await api(`/api/papers/${app.paper.id}/explain`, { json: { text: this.text, page: this.page } })).explanation);
    } catch (error) {
      result = make('p', { text: error.message });
    }
    if (turn === this.turn) $('explain-text').replaceChildren(result);
  }
}
