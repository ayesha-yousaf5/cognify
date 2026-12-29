/* A chat box. Used twice: for one paper, and for all papers together. */

class Chat {
  /**
   * name: the page has `${name}-messages`, `${name}-form` and `${name}-input`
   * options: path(), intro, starters(), source(source, id, text), and if needed asked(), changed(), cleared()
   */
  constructor(name, options) {
    this.box = $(`${name}-messages`);
    this.form = $(`${name}-form`);
    this.input = $(`${name}-input`);
    this.options = options;
    this.form.addEventListener('submit', (e) => { e.preventDefault(); this.ask(this.input.value); });
    this.input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.ask(this.input.value); }
    });
    this.input.addEventListener('input', () => {
      this.input.style.height = 'auto';
      this.input.style.height = `${this.input.scrollHeight + 2}px`;
    });
  }

  open(history) {
    this.turn = {};                   // answers for a paper that was closed are not shown here
    this.count = 0;
    this.setWaiting(false);
    this.box.replaceChildren();
    for (const m of history) this.box.append(m.role === 'user' ? this.question(m.message) : this.answer(m.message, m.sources));
    if (history.length) this.addClear();
    else {
      this.box.append(make('div', { class: 'starter' }, make('p', { text: this.options.intro }), make('div', { class: 'suggestions' })));
      this.showStarters();
    }
  }

  showStarters() {
    this.box.querySelector('.suggestions')?.replaceChildren(
      ...this.options.starters().map((text) => make('button', { text, onclick: () => this.ask(text) })));
  }

  question(text) { return make('p', { class: 'question', text }); }

  answer(text, sources) {
    const n = this.count++;
    return make('div', { class: 'answer' }, prose(text), ...sources.map((s, i) => this.options.source(s, `answer-${n}-${i}`, text)));
  }

  toEnd() { this.box.scrollTop = this.box.scrollHeight; }

  setWaiting(on) {
    this.waiting = on;
    this.form.querySelector('button').disabled = on;
  }

  addClear() {
    this.box.append(make('button', { class: 'link-button clear-chat', text: 'Clear chat', onclick: async () => {
      if (this.waiting || !confirm('Delete all questions and answers in this chat?')) return;
      try {
        await api(this.options.path(), { method: 'DELETE' });
        this.options.cleared?.();
        this.open([]);
      } catch (error) {
        say(error.message, true);
      }
    } }));
  }

  async ask(text) {
    const question = text.trim();
    if (!question || this.waiting) return;
    const { turn } = this;
    this.setWaiting(true);
    this.box.querySelector('.starter')?.remove();
    this.box.querySelector('.clear-chat')?.remove();
    this.options.asked?.();
    this.input.value = '';
    this.input.style.height = '';
    const reply = make('div', { class: 'answer' }, make('p', { text: 'Looking for the answer…' }));
    this.box.append(this.question(question), reply);
    this.toEnd();
    const slow = setTimeout(() => { reply.firstChild.textContent = "Waiting for Groq's free limit. This can take up to a minute."; }, 8000);
    try {
      const result = await api(this.options.path(), { json: { message: question } });
      if (turn !== this.turn) return;
      reply.replaceWith(this.answer(result.answer, result.sources));
      this.options.changed?.();
      this.addClear();
    } catch (error) {
      if (turn !== this.turn) return;
      reply.replaceChildren(make('p', { class: 'error', text: error.message }));
      if (!this.input.value) this.input.value = question;
    } finally {
      clearTimeout(slow);
      if (turn === this.turn) {
        this.setWaiting(false);
        this.toEnd();
      }
    }
  }
}
