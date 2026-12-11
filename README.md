# jobkit

A small helper for one kind of job search: you need **relocation and visa
sponsorship**, you send **many applications**, and you must never make up a fact.

jobkit does four things:

1. **Finds fresh roles** on public job boards and removes the ones you already handled.
2. **Builds one tailored resume per role** from a fact bank you approved.
3. **Keeps a record** of every application, sent, confirmed or skipped.
4. **Tells you the truth** about your numbers: confirmed applications only.

It runs in a terminal. There is a menu for humans and commands for scripts.

---

## We built and used this on a phone

This repo was written and used with the **Freebuff app on an iPhone**. No laptop
was open. The flow was:

1. Paste a job link into the Freebuff chat.
2. The agent reads the posting and builds the tailored PDF.
3. The agent uploads the PDF to the form and fills the fields.
4. The agent checks Gmail for the confirmation mail and adds the row.

You can use the same flow with any agent that can run shell commands and use a
browser. On a computer, the commands below work the same way.

---

## Quick start

```bash
git clone https://github.com/<you>/jobkit.git
cd jobkit

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m jobkit                 # opens the menu
```

First run: choose **6** to fill your profile. Then open `data/facts.json` and put
your real work history in it. Run **5** to check that everything is ready.

### The menu

```
jobkit - find roles, build a resume, keep a record

  1  Find new roles on the job boards
  2  Build a tailored resume from a job link
  3  Record an application
  4  Show my record
  5  Check my setup
  6  Edit my profile
  q  Quit
```

---

## Commands

| Command | What it does |
|---|---|
| `python -m jobkit` | Opens the menu. |
| `python -m jobkit setup` | Asks you six questions and writes `data/profile.json`. |
| `python -m jobkit check` | Tests the files, the fonts and the Python packages. |
| `python -m jobkit scan` | Lists new roles from the boards in your profile. |
| `python -m jobkit scan --limit 20 --json` | Same, as JSON for a script. |
| `python -m jobkit tailor --url <link>` | Builds one tailored PDF. |
| `python -m jobkit tailor --jd job.txt` | Builds from a text file instead of a link. |
| `python -m jobkit tailor --url <link> --quiet` | Prints only the PDF path. |
| `python -m jobkit record --company X --title Y --url Z` | Adds a row to your record. |
| `python -m jobkit record ... --confirmed` | Marks a row as confirmed by email. |
| `python -m jobkit report` | Shows counts and the last rows. |

Examples:

```bash
python -m jobkit tailor --url "https://jobs.ashbyhq.com/resend/6f0f4c8a-..."
python -m jobkit record --company "Resend" --title "Platform Engineer" \
  --location "Remote, Europe" --url "https://jobs.ashbyhq.com/resend/6f0f4c8a-..." \
  --pdf "data/artifacts/resume-resend-platform-engineer.pdf"
python -m jobkit report
```

---

## How the resume stays truthful

`tailor.py` reads the job description, finds the keywords you listed, and then:

- reorders your approved bullets by relevance,
- keeps the number of bullets you set for each job (`limit`),
- adds a requested skill from your `skill_extras` list, but only if you said you
  have it,
- copies the last page of your master PDF unchanged (a reference letter, for example).

**It never writes a new sentence.** If a job needs a fact that is not in
`data/facts.json`, the tool cannot create it, and you should not apply with a
story you do not have.

Set `"expected_pages": 3` in your profile if you want a warning when the layout
changes. Without it, the tool reports the page count and leaves the judgement to you.

---

## Your data stays private

Everything personal lives in `data/`, and `data/` is in `.gitignore`:

```
data/
  profile.json       your name, links, notice period, salary, boards
  facts.json         your approved bullets, skills, keywords
  applied.tsv        one row per application
  report.md          your written report (optional)
  story-bank.md      your interview stories (optional)
  master-resume.pdf  the PDF whose last page becomes page 3
  resume.pdf         the PDF you upload by default
  artifacts/         every tailored PDF
```

What goes to GitHub: the code, the fonts, `examples/` and `docs/`. Nothing else.

Back up your data with:

```bash
zip -r jobkit-data.zip data/
```

Keep that zip private. It holds your contact details and your salary.

---

## What the scanner can and cannot do

- It reads **Ashby** boards, because Ashby publishes each board as JSON. No login,
  no browser, no scraping tricks.
- Other boards (Lever, Greenhouse, Workday, company career pages) need a link you
  paste yourself. `tailor --url` still reads most of them.
- It applies the filters in `data/profile.json`: title words, title words to avoid,
  and allowed locations. Edit them when your search changes.
- It hides every URL that is already in `data/applied.tsv`.

---

## Rules this tool follows

1. Never invent a fact, a number or an employer.
2. Never defeat an anti-bot gate or a captcha.
3. Never submit where the employer forbids AI-assisted applications.
4. Never guess a legal or demographic answer. Declining is a valid answer.
5. Stop when a board says your application limit is used.

Read [docs/PLAYBOOK.md](docs/PLAYBOOK.md) for the full method: eligibility checks,
form traps, confirmation discipline and a weekly review.

---

## The optional form filler

`tools/autofill.js` fills the text fields of an Ashby form from your profile.
It never clicks Submit and it sends nothing over the network. Paste your profile,
paste the script in the browser console, then review every field by hand.

---

## Folder map

```
jobkit/
  config.py    paths and settings
  tailor.py    the resume builder and the PDF layout
  boards.py    the Ashby board scanner
  ledger.py    the application record
  cli.py       the menu and the commands
examples/
  profile.example.json   the shape of a profile
  facts.example.json     the shape of a fact bank
  sample-jd.txt          a job description for a first test
docs/
  PLAYBOOK.md            the method
tools/
  autofill.js            optional browser helper
fonts/                   Noto Sans and Noto Serif, SIL Open Font License
```

---

## Troubleshooting

**"I cannot find data/profile.json"**
Run `python -m jobkit setup`.

**"no known keyword was found"**
The posting uses words that are not in `data/facts.json` under `keywords`. Add the
missing words with the tags they belong to.

**The PDF has the wrong number of pages**
Your content is longer than the page. Remove a bullet, or set a smaller `limit` for
that job or project.

**The scan finds nothing**
Most boards are empty at a given moment, or your location filter is too narrow.
Open `data/profile.json` and widen `boards.locations`.

**A job page shows "this job is not on the board any more"**
The role closed. Skip it.

---

## Fonts

The PDF layout uses Noto Sans and Noto Serif (SIL Open Font License 1.1), included
in `fonts/`.
