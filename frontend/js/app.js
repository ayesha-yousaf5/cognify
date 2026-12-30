/* Opens papers, follows the reading progress, and connects the parts of the page. */

class App {
  constructor() {
    this.reader = new Reader();
    this.notes = new Notes(this.reader);
    this.selector = new Selector();
    this.paper = null;
    this.allChat = new Chat('all', {
      path: () => '/api/chat/all',
      intro: 'I search every paper you have added and show you which paper each sentence came from.',
      starters: () => ['What does each paper try to solve?', 'Which methods do the papers use?', 'Where do the papers disagree?'],
      source: (source) => make('button', { class: 'source k-answer', onclick: () => this.openAt(source) },
        make('b', { text: `Page ${source.page}` }), make('q', { text: source.quote }), make('em', { text: source.title })),
    });

    $('logo').addEventListener('click', () => this.home());
    $('add-paper').addEventListener('click', () => this.home());
    $('ask-all').addEventListener('click', () => this.askAll());
    $('library-toggle').addEventListener('click', () => this.library(!document.body.classList.contains('library-open')));
    $('shade').addEventListener('click', () => this.library(false));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.library(false); });
    $('theme-toggle').addEventListener('click', () => {
      const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = theme;
      localStorage.setItem('cognify-theme', theme);
      if (this.paper?.analysis) this.notes.fillMap();
    });
    for (const b of $('view-switch').children) b.addEventListener('click', () => this.view(b.dataset.view));

    $('file-input').addEventListener('change', (e) => { this.upload(e.target.files[0]); e.target.value = ''; });
    for (const type of ['dragover', 'dragleave', 'drop']) {
      document.addEventListener(type, (e) => {
        if (!e.dataTransfer?.types.includes('Files')) return;
        e.preventDefault();
        $('drop-sheet').classList.toggle('over', type === 'dragover');
        if (type === 'drop') this.upload(e.dataTransfer.files[0]);
      });
    }
    $('paste-form').addEventListener('submit', (e) => {
      e.preventDefault();
      this.add('/api/papers/paste', { json: { title: $('paste-title').value, text: $('paste-text').value } }, () => e.target.reset());
    });

    $('compare-open').addEventListener('click', () => this.openCompare());
    $('compare-close').addEventListener('click', () => $('compare-dialog').close());
    $('compare-form').addEventListener('submit', (e) => { e.preventDefault(); this.compare(); });

    this.view('paper');
    this.start();
  }

  async start() {
    try {
      let session = await api('/api/session');
      publicSite = session.public;
      if (publicSite) session = await api('/api/session');       // now in an envelope: opens this visitor's private space
      if (session.visitor) visitor.set(session.visitor);
      this.maxMb = session.max_mb;
      $('max-mb').textContent = session.max_mb;
      document.body.classList.toggle('public', publicSite);
      if (publicSite) this.setUpKey();
    } catch (error) {
      say(error.message, true);
      return;
    }
    await this.loadList();
    addEventListener('hashchange', () => this.openFromAddress());
    this.openFromAddress();
  }

  // ---- Public website: the visitor's own Groq key ----
  setUpKey() {
    const show = () => {
      const has = !!groqKey.get();
      $('key-label').textContent = has ? 'Your Groq key' : 'Add your Groq key';
      $('key-remove').hidden = !has;
    };
    $('key-open').addEventListener('click', () => this.askForKey());
    $('key-close').addEventListener('click', () => $('key-dialog').close());
    $('key-form').addEventListener('submit', (e) => {
      e.preventDefault();
      groqKey.set($('key-input').value.trim());
      e.target.reset();
      show();
      $('key-dialog').close();
      say('Key added. You can read your own papers now.');
    });
    $('key-remove').addEventListener('click', () => { groqKey.set(''); show(); $('key-dialog').close(); say('Key removed'); });
    $('open-sample').addEventListener('click', () => {
      const sample = this.papers?.[this.papers.length - 1];
      if (sample) this.open(sample.id);
      else say('You deleted the sample paper.', true);
    });
    $('download-notes').addEventListener('click', async (e) => {
      if (e.currentTarget.href.startsWith('blob:')) return;
      e.preventDefault();
      const name = `${this.paper.title.replace(/[^\w\- ]/g, '').slice(0, 60)} notes.md`;
      try {
        const link = make('a', { href: await fileAddress(`/api/papers/${this.paper.id}/notes.md`), download: name });
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 10000);
      } catch (error) {
        say(error.message, true);
      }
    });
    show();
  }

  askForKey() {
    $('key-dialog').showModal();
    $('key-input').focus();
  }

  /** On the public website, whole papers are read with the visitor's own key. */
  needsKey() {
    if (!publicSite || groqKey.get()) return false;
    this.askForKey();
    return true;
  }

  openFromAddress() {
    const id = +location.hash.slice(1);
    if (id && id !== this.paper?.id) this.open(id);
    else if (!id && this.paper) this.home();
  }

  view(name) {
    document.body.dataset.view = name;
    for (const b of $('view-switch').children) b.setAttribute('aria-current', b.dataset.view === name);
  }

  library(open) {
    document.body.classList.toggle('library-open', open);
    $('library-toggle').setAttribute('aria-expanded', open);
  }

  home() { this.leave('home'); }

  /** Close the paper and show another screen. */
  leave(screen) {
    clearTimeout(this.timer);
    this.paper = null;
    this.selector.close();
    history.replaceState(null, '', location.pathname);
    document.body.dataset.screen = screen;
    delete document.body.dataset.notes;
    document.title = 'Cognify';
    this.library(false);
    this.markCurrent();
  }

  // ---- Ask all papers ----
  async askAll() {
    this.leave('all');
    const count = this.papers?.length || 0;
    $('all-count').textContent = count === 1 ? 'You have added 1 paper.' : `You have added ${count} papers.`;
    if (this.allChat.waiting) return;
    try {
      this.allChat.open(await api('/api/chat/all/history'));
      this.allChat.toEnd();
    } catch (error) {
      say(error.message, true);
    }
  }

  /** Open the paper an answer came from, at the right sentence. */
  async openAt(source) {
    await this.open(source.paper_id);
    if (this.paper?.id !== source.paper_id) return;
    this.view('paper');
    this.notes.marks.push({ id: 'from-all', kind: 'answer', source, label: 'From "Ask all papers"', open: () => this.askAll() });
    this.reader.showMarks(this.notes.marks);
    this.reader.goTo(source, 'from-all');
  }

  // ---- My papers ----
  async loadList() {
    try {
      this.papers = await api('/api/papers/');
    } catch (error) {
      say(error.message, true);
      return;
    }
    $('paper-list').replaceChildren(...(this.papers.length ? this.papers.map((p) => make('li', { class: 'paper-row', 'data-id': p.id },
      make('button', { class: 'paper-open', onclick: () => { this.library(false); this.open(p.id); } },
        make('strong', { text: p.title }),
        make('small', { text: p.reading ? 'Reading now' : p.has_analysis ? `${p.page_count} ${p.page_count === 1 ? 'page' : 'pages'}` : 'Not read yet' })),
      make('button', { class: 'icon-button paper-delete', 'aria-label': `Delete ${p.title}`, onclick: () => this.remove(p) }, icon('trash'))))
      : [make('li', { class: 'empty', text: 'Your papers will be listed here.' })]));
    this.markCurrent();
  }

  markCurrent() {
    for (const row of document.querySelectorAll('.paper-row')) {
      row.firstChild.setAttribute('aria-current', +row.dataset.id === this.paper?.id);
    }
    $('ask-all').setAttribute('aria-current', document.body.dataset.screen === 'all');
  }

  async remove(paper) {
    if (!confirm(`Delete "${paper.title}" with its notes and questions? This cannot be undone.`)) return;
    try {
      await api(`/api/papers/${paper.id}`, { method: 'DELETE' });
      if (this.paper?.id === paper.id) this.home();
      say('Paper deleted');
    } catch (error) {
      say(error.message, true);
    }
    this.loadList();
  }

  // ---- Adding and opening ----
  upload(file) {
    if (!file) return;
    if (!/\.pdf$/i.test(file.name)) { say('Only PDF files can be added.', true); return; }
    if (file.size > this.maxMb * 1024 * 1024) { say(`The file is larger than ${this.maxMb} MB.`, true); return; }
    const body = new FormData();
    body.append('file', file);
    this.add('/api/papers/upload', { method: 'POST', body });
  }

  async add(path, options, after) {
    if (this.adding || this.needsKey()) return;
    this.adding = true;
    say('Adding the paper…');
    try {
      const { id } = await api(path, options);
      after?.();
      await api(`/api/analysis/${id}/analyze`, { method: 'POST' });
      await this.open(id);
      this.loadList();
    } catch (error) {
      say(error.message, true);
      this.loadList();
    } finally {
      this.adding = false;
    }
  }

  async open(id) {
    clearTimeout(this.timer);
    try {
      const [paper, layout, talk, highlights] = await Promise.all([
        api(`/api/papers/${id}`), api(`/api/papers/${id}/layout`), api(`/api/chat/${id}/history`),
        api(`/api/study/${id}/highlights`),
      ]);
      this.paper = paper;
      this.selector.close();
      history.replaceState(null, '', `#${id}`);
      document.title = `${paper.title} | Cognify`;
      $('paper-title').textContent = paper.title;
      $('download-notes').href = address(`/api/papers/${id}/notes.md`);
      document.body.dataset.screen = 'paper';
      this.reader.open(id, layout);
      this.markCurrent();
      this.notes.open(paper, talk, highlights);
      if (paper.analysis) document.body.dataset.notes = '';
      else this.follow(id);
    } catch (error) {
      say(error.message, true);
      if (!this.paper) this.home();
    }
  }

  // ---- Reading progress ----
  async follow(id) {
    delete document.body.dataset.notes;
    let p;
    try {
      p = await api(`/api/analysis/${id}/progress`);
    } catch (error) {
      p = { state: 'failed', error: error.message };
    }
    if (this.paper?.id !== id) return;
    if (p.state === 'done') {
      const paper = await api(`/api/papers/${id}`).catch(() => null);
      if (this.paper?.id !== id) return;
      if (!paper?.analysis) { this.open(id); return; }
      this.paper.analysis = paper.analysis;
      document.body.dataset.notes = '';
      this.notes.fill();
      this.loadList();
      say('Your notes are ready');
      return;
    }
    this.showProgress(p, id);
    if (p.state === 'running') this.timer = setTimeout(() => this.follow(id), 1000);
  }

  showProgress(p, id) {
    const start = async () => {
      if (this.needsKey()) return;
      try {
        await api(`/api/analysis/${id}/analyze`, { method: 'POST' });
        this.follow(id);
        this.loadList();
      } catch (error) {
        say(error.message, true);
      }
    };
    if (p.state === 'idle') {
      $('progress').replaceChildren(
        make('h2', { text: 'This paper has not been read yet' }),
        make('p', { text: 'Cognify will read every page and write your notes.' }),
        make('button', { class: 'main-button', text: 'Read this paper', onclick: start }));
      return;
    }
    const steps = (p.steps || []).map((s) => ({ state: s.state, text: s.first === s.last ? `Page ${s.first}` : `Pages ${s.first} to ${s.last}` }));
    if (steps.length) steps.push({ state: p.writing ? 'active' : 'waiting', text: 'Writing your notes' });
    const list = make('ol', {}, ...steps.map((s) => make('li', { 'data-state': s.state }, make('span', { text: s.text }))));
    if (p.state === 'failed') {
      $('progress').replaceChildren(
        make('h2', { text: 'Reading stopped' }), list,
        make('p', { class: 'error', text: p.error }),
        make('p', { text: steps.some((s) => s.state === 'done') ? 'The pages already read are kept.' : '' }),
        make('button', { class: 'main-button', text: 'Try again', onclick: start }));
      return;
    }
    $('progress').replaceChildren(
      make('h2', { text: 'Reading the paper' }),
      make('p', { text: "You can read it too, or ask the chat below. Groq's free plan reads about one part a minute." }),
      list,
      make('p', { class: 'wait', text: p.wait ? `Waiting for Groq's free limit: ${p.wait} seconds` : 'Working…' }));
  }

  // ---- Compare ----
  openCompare() {
    const others = (this.papers || []).filter((p) => p.has_analysis && p.id !== this.paper.id);
    $('compare-select').replaceChildren(...others.map((p) => make('option', { value: p.id, text: p.title })));
    $('compare-form').hidden = !others.length;
    $('compare-result').replaceChildren(...(others.length ? [] : [make('p', { text: 'Add and read a second paper first. Then you can compare the two here.' })]));
    $('compare-dialog').showModal();
  }

  async compare() {
    const button = $('compare-form').querySelector('button');
    const names = [this.paper.title, $('compare-select').selectedOptions[0].textContent];
    button.disabled = true;
    $('compare-result').replaceChildren(make('p', { text: 'Comparing the notes on both papers…' }));
    try {
      const r = await api('/api/compare/', { json: { paper_a_id: this.paper.id, paper_b_id: +$('compare-select').value } });
      $('compare-result').replaceChildren(
        make('table', {},
          make('thead', {}, make('tr', {}, make('td'), ...names.map((n) => make('th', { text: n, scope: 'col' })))),
          make('tbody', {}, ...r.rows.map((row) => make('tr', {}, make('th', { text: row.topic, scope: 'row' }),
            make('td', { text: row.a, 'data-paper': names[0] }), make('td', { text: row.b, 'data-paper': names[1] }))))),
        make('div', { class: 'verdict' }, prose(r.verdict)));
    } catch (error) {
      $('compare-result').replaceChildren(make('p', { text: error.message }));
    } finally {
      button.disabled = false;
    }
  }
}

const app = new App();
