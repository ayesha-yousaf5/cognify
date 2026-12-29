/* The notes beside the paper: overview, findings, map, and references. */

class Notes {
  constructor(reader) {
    this.reader = reader;
    this.tabs = [...document.querySelectorAll('.tabs [role="tab"]')];
    this.tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => this.show(tab.id.slice(4)));
      tab.addEventListener('keydown', (e) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (!step) return;
        const next = this.tabs[(i + step + this.tabs.length) % this.tabs.length];
        this.show(next.id.slice(4));
        next.focus();
      });
    });
    this.chat = new Chat('chat', {
      path: () => `/api/chat/${this.paper.id}`,
      intro: 'Ask anything about this paper. I answer from the paper and show you the sentences I used.',
      starters: () => ['Summarise this paper', 'Explain it to a beginner', 'What are the main results?', ...(this.paper.analysis?.questions || [])],
      source: (source, id, text) => this.source(source, 'answer', 'ask', id, text.slice(0, 90)),
      asked: () => { app.view('notes'); this.show('ask'); },
      changed: () => this.reader.showMarks(this.marks),
      cleared: () => this.dropMarks('answer'),
    });
    this.quiz = new Quiz(this);
    this.mine = new MyNotes(this);
  }

  show(name) {
    this.current = name;
    for (const tab of this.tabs) {
      const on = tab.id === `tab-${name}`;
      tab.setAttribute('aria-selected', on);
      tab.tabIndex = on ? 0 : -1;
      $(tab.getAttribute('aria-controls')).hidden = !on;
    }
    $('chat-form').hidden = name === 'quiz' || name === 'mine';
    if (name === 'ask') this.chat.toEnd();
  }

  /** A newly opened paper: the chat works at once, the notes follow when they are ready. */
  open(paper, history, highlights) {
    this.paper = paper;
    this.marks = [];
    this.chat.open(history);
    this.mine.open(highlights);
    $('panel-overview').replaceChildren(make('div', { id: 'progress', class: 'progress', 'aria-live': 'polite' }));
    for (const name of ['findings', 'map', 'references', 'quiz']) {
      $(`panel-${name}`).replaceChildren(make('p', { text: 'This appears when the whole paper has been read. You can use the chat now.' }));
    }
    if (paper.analysis) this.fill();
    else this.reader.showMarks(this.marks);
    this.show('overview');
  }

  /** Adds the finished notes and leaves the chat as it is. */
  fill() {
    const a = this.paper.analysis;
    this.fillOverview(a);
    $('panel-findings').replaceChildren(this.list(a.findings, 'finding', 'findings') || make('p', { text: 'No findings were noted.' }));
    this.fillMap();
    this.fillReferences(a.references);
    this.chat.showStarters();
    this.quiz.open();
    this.reader.showMarks(this.marks);
  }

  fillOverview(a) {
    const text = make('div');
    const button = (label, content) => make('button', {
      text: label, 'aria-pressed': 'false', onclick: (e) => {
        for (const b of e.currentTarget.parentElement.children) b.setAttribute('aria-pressed', b === e.currentTarget);
        text.replaceChildren(prose(content));
      },
    });
    const choice = make('div', { class: 'choice' }, button('Summary', a.summary), button('In simple words', a.simple));
    const parts = [choice, text];
    const section = (title, content) => { if (content) parts.push(make('h2', { text: title }), content); };
    section('How they did it', this.list(a.method, 'method', 'overview'));
    section('Limitations', this.list(a.limitations, 'limitation', 'overview'));
    section('What could come next', a.future_work ? prose(a.future_work) : null);
    $('panel-overview').replaceChildren(...parts);
    choice.firstChild.click();
  }

  list(items, kind, tab) {
    if (!items.length) return null;
    return make('ul', { class: 'note-list' }, ...items.map((item, i) => make('li', {},
      make('p', { text: item.text }),
      this.source(item.source, kind, tab, `${kind}-${i}`, item.text)
        || make('p', { class: 'no-source', text: 'No matching sentence was found in the paper. Check this one yourself.' }))));
  }

  /** A button that opens the page, and the matching highlight and flag on it. */
  source(source, kind, tab, id, label) {
    if (!source) return null;
    const button = make('button', { class: `source k-${kind}`, 'data-mark': id, onclick: () => { app.view('paper'); this.reader.goTo(source, id); } },
      make('b', { text: `Page ${source.page}` }), make('q', { text: source.quote }));
    this.marks.push({ id, kind, source, label, open: () => {
      app.view('notes');
      this.show(tab);
      button.scrollIntoView({ block: 'center' });
      this.reader.light(id);
    } });
    return button;
  }

  dropMarks(kind, id) {
    this.marks = this.marks.filter((m) => m.kind !== kind || (id && m.id !== id));
    this.reader.showMarks(this.marks);
  }

  fillMap() {
    const svg = drawMap(this.paper.analysis.mind_map);
    $('panel-map').replaceChildren(
      make('div', { class: 'map-box' }, svg),
      make('p', { style: 'margin-top:20px' }, make('button', { class: 'link-button', text: 'Save map as a picture', onclick: () => saveMap(svg) })));
  }

  fillReferences(references) {
    const panel = $('panel-references');
    if (!references.length) {
      panel.replaceChildren(make('p', { text: 'No reference list was found in this paper.' }));
      return;
    }
    const rows = references.map((r) => make('li', {},
      make('p', { text: r.text }),
      make('a', { href: `https://scholar.google.com/scholar?q=${encodeURIComponent(r.text.slice(0, 200))}`, target: '_blank', rel: 'noopener', text: 'Find on Google Scholar' })));
    const none = make('p', { text: 'No reference matches.', hidden: true });
    const search = make('input', { type: 'text', class: 'reference-search', placeholder: `Search ${references.length} references`, 'aria-label': 'Search references', oninput: () => {
      const wanted = search.value.toLowerCase();
      rows.forEach((row, i) => { row.hidden = !references[i].text.toLowerCase().includes(wanted); });
      none.hidden = rows.some((row) => !row.hidden);
    } });
    panel.replaceChildren(search, none, make('ol', { class: 'references' }, ...rows));
  }
}
