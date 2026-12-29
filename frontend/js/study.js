/* The student's own work: a quiz, and highlights with notes. */

class Quiz {
  constructor(notes) {
    this.notes = notes;
    this.panel = $('panel-quiz');
  }

  async open() {
    const { paper } = this.notes;
    this.start('Check what you remember', 'Five questions about this paper. After each answer you see the page it comes from.', 'Start the quiz');
    const quiz = await api(`/api/study/${paper.id}/quiz`).catch(() => []);
    if (paper === this.notes.paper && quiz.length) this.show(quiz);
  }

  start(title, text, label) {
    this.panel.replaceChildren(make('h2', { text: title }), make('p', { text }),
      make('button', { class: 'main-button', text: label, onclick: () => this.write() }));
  }

  async write() {
    const { paper } = this.notes;
    this.panel.replaceChildren(make('p', { 'aria-live': 'polite', text: "Writing your questions… On Groq's free plan this can take up to a minute." }));
    try {
      const quiz = await api(`/api/study/${paper.id}/quiz`, { method: 'POST' });
      if (paper === this.notes.paper) this.show(quiz);
    } catch (error) {
      if (paper === this.notes.paper) this.start('The quiz could not be written', error.message, 'Try again');
    }
  }

  show(quiz) {
    let answered = 0;
    let right = 0;
    const end = make('div', { class: 'quiz-end', hidden: true, 'aria-live': 'polite' });
    const items = quiz.map((q, n) => {
      const result = make('div', { class: 'result', 'aria-live': 'polite' });
      const buttons = q.options.map((option, i) => make('button', { text: option, onclick: () => {
        const good = i === q.right;
        buttons.forEach((b) => { b.disabled = true; });
        buttons[q.right].classList.add('right');
        if (!good) buttons[i].classList.add('wrong');
        const source = this.notes.source(q.source, 'finding', 'quiz', `quiz-${n}`, q.question);
        this.notes.marks = this.notes.marks.filter((m) => m.id !== `quiz-${n}`);      // the page is one click away, no extra flag
        result.replaceChildren(...[make('p', { text: `${good ? 'Right.' : 'Not quite.'} ${q.why}` }), source].filter(Boolean));
        answered += 1;
        right += good;
        if (answered === quiz.length) {
          end.hidden = false;
          end.replaceChildren(make('p', { text: `You got ${right} of ${quiz.length} right` }),
            make('button', { class: 'main-button', text: 'New questions', onclick: () => this.write() }));
        }
      } }));
      return make('li', {}, make('h3', { text: `${n + 1}. ${q.question}` }), make('div', { class: 'options' }, ...buttons), result);
    });
    this.panel.replaceChildren(make('ol', { class: 'quiz' }, ...items), end);
    this.panel.scrollTop = 0;
  }
}

class MyNotes {
  constructor(notes) {
    this.notes = notes;
    this.panel = $('panel-mine');
  }

  open(highlights) {
    this.list = make('ul', { class: 'my-notes' }, ...highlights.map((h) => this.row(h)));
    this.empty = make('p', { text: 'Select a sentence in the paper and press "Highlight". It appears here, and you can write your own note beside it.' });
    this.panel.replaceChildren(this.empty, this.list);
    this.empty.hidden = highlights.length > 0;
  }

  row({ id, source, note }) {
    const { paper } = this.notes;
    const path = `/api/study/${paper.id}/highlights/${id}`;
    const state = make('span', { 'aria-live': 'polite' });
    let timer;
    let saved = note;
    const save = async () => {
      clearTimeout(timer);
      const text = box.value;
      if (text === saved) return;
      try {
        await api(path, { json: { note: text }, method: 'PUT' });
        saved = text;
        state.textContent = 'Saved';
      } catch (error) {
        state.textContent = `Not saved. ${error.message}`;
      }
    };
    const grow = () => { box.style.height = 'auto'; box.style.height = `${box.scrollHeight + 2}px`; };
    const box = make('textarea', { rows: 1, maxlength: 5000, placeholder: 'Write a note', 'aria-label': 'Your note', onblur: save, onfocus: () => grow(), oninput: () => {
      grow();
      state.textContent = '';
      clearTimeout(timer);
      timer = setTimeout(save, 800);
    } });
    box.value = note;
    const row = make('li', { 'data-page': source.page, 'data-y': source.marks[0].y },
      this.notes.source(source, 'mine', 'mine', `mine-${id}`, note || source.quote.slice(0, 90)), box,
      make('div', { class: 'under' }, state, make('button', { class: 'link-button', text: 'Delete', onclick: async () => {
        if (box.value.trim() && !confirm('Delete this highlight and your note?')) return;
        clearTimeout(timer);
        try {
          await api(path, { method: 'DELETE' });
        } catch (error) {
          say(error.message, true);
          return;
        }
        row.remove();
        this.empty.hidden = this.list.children.length > 0;
        this.notes.dropMarks('mine', `mine-${id}`);
      } })));
    return row;
  }

  async add(source) {
    const { paper } = this.notes;
    let added;
    try {
      added = await api(`/api/study/${paper.id}/highlights`, { json: source });
    } catch (error) {
      say(error.message, true);
      return false;
    }
    if (paper !== this.notes.paper) return true;
    const row = this.row(added);
    const at = (el) => +el.dataset.page + +el.dataset.y;
    const next = [...this.list.children].find((el) => at(el) > at(row));
    this.list.insertBefore(row, next || null);
    this.empty.hidden = true;
    this.notes.reader.showMarks(this.notes.marks);
    this.notes.show('mine');
    row.scrollIntoView({ block: 'nearest' });
    if (!matchMedia('(max-width: 820px)').matches) row.querySelector('textarea').focus({ preventScroll: true });
    else say('Highlighted. Your note is under "My notes".');
    return true;
  }
}
