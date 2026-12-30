# Cognify

**[Try it live](https://cognify-papers.streamlit.app)** with a sample paper, no key needed (if it is asleep, press the button to wake it and wait a moment)

Cognify helps you read research papers. It reads every page, writes study notes, and marks the sentence in the paper that each note came from.

![A paper with coloured highlights, and the findings beside it with their page numbers](docs/notes.jpg)

## What it does

- **Reads the whole paper**, part by part, and shows its progress. You can start reading while it works.
- **Shows where each note comes from.** Findings, methods and limitations each have a colour. The same colour highlights the sentence on the page, with a flag at the edge.
- **Checks the AI's quotes.** A page number appears only if the quoted sentence is really in the paper.
- **Explains hard sentences.** Select text on the page and press "Explain this".
- **Has a chatbot for each paper.** Ask for a summary, an explanation or any detail. It shows the sentences that support its answer, and it works while the paper is still being read.
- **Answers questions across all your papers** and shows which paper each sentence came from.
- **Makes a quiz** with five questions, and shows the page behind each answer.
- **Keeps your own highlights** and the notes you write beside them.
- **Draws a mind map** that you can save as a picture.
- **Compares two papers** in a table.
- **Lists the references** with search and Google Scholar links.
- **Downloads everything** (its notes, your highlights and the chat) as one Markdown file.
- Works on phones and in light or dark mode.

## Screenshots

**Start page**

![The start page: a stack of papers on a desk, with a label for each highlight colour](docs/home.jpg)

**Chat.** Every answer shows the sentences it is based on.

![A question about the paper and an answer with three quotes](docs/chat.jpg)

**Quiz.** After each answer you see the page it comes from.

![A quiz question with the right answer in green](docs/quiz.jpg)

**Mind map**

![A mind map with the problem, method, results and contributions](docs/map.jpg)

The paper in these pictures was written for this README and its study is invented. The notes, answers and quiz are real output from the app.

## Start it

You need Python 3.10 or newer and a free API key from [console.groq.com](https://console.groq.com).

```bash
git clone https://github.com/ayesha-yousaf5/cognify.git
cd cognify
pip install -r requirements.txt
cp .env.example .env
```

Put your key after `GROQ_API_KEY=` in the `.env` file. Then run:

```bash
python run.py
```

Open http://localhost:8000.

## Put it online

[Streamlit Community Cloud](https://share.streamlit.io) can host Cognify for free. Create an app from your copy of this repository and choose:

- Main file: `cloud/streamlit_app.py`
- Python: 3.12

On any other server, set `PUBLIC=1` and run `python run.py`. In public mode:

- Every browser gets its own database and folder, so visitors cannot see each other's papers.
- Visitors read papers with their own Groq key. It stays in their browser tab and in the server's memory, and is never saved.
- A sample paper is ready to try without a key.
- If you add your `GROQ_API_KEY` to the secrets, visitors without a key can ask a few free questions (5 each and 60 a day in total by default).
- Papers are deleted after 3 hours without use, and when the server restarts.

## How it works

1. PyMuPDF reads the text of every page. The reference list is taken out and split up without AI.
2. The pages are grouped into parts of up to 18,000 characters, so that each part fits in one minute of Groq's free plan.
3. For each part, the AI writes notes. Each note must include a sentence copied from the paper.
4. Cognify searches the paper for that sentence, comparing only letters and numbers, so line breaks and hyphens do not matter. If the sentence is found, its page and position are saved. If not, the note is shown without a page number.
5. One last request turns all the notes into the summary, findings and mind map.

For questions, Cognify picks the passages that fit best with BM25, a keyword ranking method, and sends only those to the AI. For a question about all papers, it ranks the passages of every paper together, and no paper may take more than about half of the space.

The quiz is written from the notes. Cognify mixes the order of the answers itself, because AI models often put the right one first.

Pages full of numbers cost more tokens, so they are read in smaller pieces.

When Groq asks for a pause, Cognify waits and goes on by itself. If the daily limit is reached or something fails, the parts already read are kept until you close the app.

| Part | Made with |
|---|---|
| Backend | Python, FastAPI, SQLite |
| AI | Groq API (Qwen 3.8 27B by default) |
| PDF | PyMuPDF |
| Frontend | HTML, CSS and JavaScript, with marked and DOMPurify |

## Tests

The tests use a pretend Groq, so they need no API key:

```bash
python tests/test_app.py
python tests/test_public.py
```

## Limits

- Groq's free plan allows 8,000 tokens a minute and 100 requests a day (December 2026). A 12-page paper takes about 4 requests and 4 minutes. If you have a paid plan, raise the limits in `.env`.
- A found sentence shows that the paper says it. It does not prove that the AI understood it correctly. The quiz can be wrong too, so check the page.
- Scanned papers without text cannot be read. Figures and tables made of pictures are not read either.
- Paper text is sent to Groq, so do not add confidential papers.
- There is no login. On a public server, always switch on the public mode described below.

## Files

```
run.py                    starts the app
backend/
  main.py                 the web server
  jobs.py                 reads papers in the background
  visitors.py             private spaces on the public website
  sample/                 the sample paper
  routes/                 papers, analysis, chat, compare and study
  services/
    pdf_parser.py         text, page pictures and finding quotes
    paper_text.py         parts, passages and references
    analyzer.py           notes on the whole paper
    chat_engine.py        questions, explanations and comparison
    groq_client.py        Groq requests, limits and errors
    quiz.py               the quiz
    notes_file.py         the notes download
  database/db.py          SQLite
frontend/
  index.html, css/, js/   the reading desk
cloud/                    starts the public website on Streamlit
docs/                     screenshots
tests/                    tests with a pretend Groq
```

## License

MIT License
