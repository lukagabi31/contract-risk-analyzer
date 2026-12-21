# contract-risk-analyzer

[![CI](https://github.com/lukagabi31/contract-risk-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/lukagabi31/contract-risk-analyzer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Upload a contract and find out which clauses could hurt you, how badly, and what to ask for instead.**
`cra` reads a contract (PDF or text), splits it into numbered clauses, finds 17 kinds of risky wording, rates each
one **from your side of the deal**, and explains it in plain English or Georgian with a concrete negotiation ask.

> **Not legal advice.** This is a portfolio project that finds common risky wording in English-language
> contracts. It can miss clauses or misread them. Ask a qualified lawyer before signing anything important.

```text
$ cra analyze data/contracts/pdf/freelance-services.pdf --party Contractor

Freelance Services Agreement: 16 clauses, read as Contractor
Risk index 95/100 (very high)  |  Automated review, not legal advice.
  HIGH    5.1 Termination              termination_convenience
  HIGH    2.4 Payment                  penalty
  HIGH    2.2 Payment                  slow_payment
  HIGH    2.3 Payment                  slow_payment
  HIGH    6.3 Liability                liability_cap
  HIGH    6.1 Liability                unlimited_liability
  HIGH    6.2 Liability                indemnity
  HIGH    3.1 Intellectual Property    ip_assignment
  HIGH    4.1 Restrictions             non_compete
  MEDIUM  7.1 General                  dispute_forum
  MISSING                              Nothing limits how much you could owe if something goes wrong.

$ cra analyze data/contracts/pdf/freelance-services.pdf --party Client

Freelance Services Agreement: 16 clauses, read as Client
Risk index 15/100 (low)  |  Automated review, not legal advice.
  MEDIUM  7.1 General                  dispute_forum
  in your favour: indemnity, ip_assignment, liability_cap, non_compete, penalty, slow_payment, ...
```

Same contract, opposite verdicts: a clause like *"the Contractor shall indemnify the Client"* is a risk for the
contractor and a protection for the client. Getting that direction right is the core of the project.

Each finding in the report quotes the clause and explains it:

> **The other side can change the deal on its own** · `high` · clause 2.4 Subscription and Fees
>
> *"The Provider reserves the right to increase the Fees at any time by posting a new price list on its website."*
>
> **What it means:** The Provider can change the terms, prices or services on its own at any time. You would be
> bound by conditions you never agreed to.
>
> **What to ask for:** Ask that changes need your written agreement, or at least 30 days' notice and the right to
> leave without cost if you do not accept them.

Sample reports (all four synthetic contracts, English and Georgian):
[SaaS subscription](reports/sample/saas-subscription/en/report.md) ·
[residential lease](reports/sample/residential-lease/en/report.md) ·
[freelance services](reports/sample/freelance-services/en/report.md) ·
[ქართულად](reports/sample/freelance-services/ka/report.md) ·
[balanced control contract](reports/sample/freelance-services-balanced/en/report.md) (scores 0/100).

## Why

Most people sign contracts they have not read closely: a SaaS subscription, a lease, a freelance agreement, an
employment contract. The dangerous parts are a handful of recurring patterns (automatic renewal with a 90-day
cancellation window, a liability cap of one month's fees, an IP clause that takes your earlier work) hidden in
pages of standard text. I studied law (LL.B.) and work in QA and AI, and wanted a tool that does the first pass a
lawyer does: find the clauses that matter, for *this* reader, and say what to push back on.

## The 17 risk types

| Key | Risk | Risk when |
|---|---|---|
| `unilateral_change` | The other side can change terms, prices or duties on its own | they hold the right |
| `termination_convenience` | The other side can end the contract without a reason | they hold the right |
| `auto_renewal` | The contract renews by itself unless you cancel in time | always |
| `lock_in` | Leaving early is not allowed or costs money | you carry it |
| `non_refundable` | Money you pay (fees, deposits) is not refunded | you pay |
| `penalty` | Late fees, interest, penalties, liquidated damages | you pay |
| `slow_payment` | You are paid after 45+ days, or only if they are satisfied | they pay |
| `liability_cap` | The other side limits or excludes its own liability | it is their cap |
| `unlimited_liability` | Your liability has no limit | it is yours |
| `indemnity` | You must cover the other side's losses | you indemnify |
| `ip_assignment` | You give away more IP than the paid work | you assign |
| `non_compete` | Restrictions on working for others or competing | you are restricted |
| `data_use` | Your data or content may be used for their purposes (sale, ads, AI training) | they use it |
| `dispute_forum` | Disputes go to one chosen court or to arbitration | always |
| `rights_waiver` | You give up rights (class action, jury, short claim deadline) | you waive |
| `warranty_disclaimer` | No promise that the product or service works | they disclaim |
| `assignment_free` | The other side can hand the contract to someone else | they hold the right |

The report also lists **missing protections** (no exit right for you, nothing limiting your liability, no
governing law) and **clauses in your favour** (the same patterns pointing the other way).

## How it works

```mermaid
flowchart LR
    A[PDF / TXT / MD] --> B[Extract text<br/>pypdf · fix line-break hyphens]
    B --> C[Clauses<br/>1. / 1.1 / Section 3 / Article IV<br/>numbering must be in sequence]
    C --> D[Parties<br/>defined terms: the &quot;Provider&quot;,<br/>you / we]
    D --> E{Engine}
    E -->|offline, default| F[17 rules<br/>triggers · exclusions ·<br/>actor of each sentence]
    E -->|--engine llm| G[LLM per clause<br/>OpenAI / Anthropic / Gemini / Ollama<br/>JSON-validated, cached]
    F --> H[Direction<br/>risk for you, favourable,<br/>or mutual]
    G --> H
    H --> I[Severity + numbers<br/>notice days, % per year,<br/>caps, places]
    I --> J[Report EN / KA<br/>Markdown · HTML · JSON<br/>risk index 0-100]
```

1. **Read.** PDFs go through `pypdf`; words broken across lines are rejoined (`non-` + `refundable` keeps its
   hyphen, `termi-` + `nation` does not). Password-protected PDFs and scans without a text layer get a clear error.
2. **Clauses.** Numbered lines (`7.`, `7.2`, `Section 7`, `Article IV`) start clauses only if the number can follow
   the previous one, so a wrapped line that starts with "30 days ..." is not mistaken for clause 30. Clauses
   inherit their heading (`7.2` sits under `7. Limitation of Liability`).
3. **Who is who.** Parties come from the definitions in the preamble (`(the "Provider")`) or from `you`/`we` in
   consumer terms. For every matched sentence the engine finds the **actor**: the party that gets the right or
   carries the duty. It handles "Either/each/neither party" (mutual), passive voice ("may be terminated by the
   Provider"), inverted negatives ("In no event shall the Provider be liable"), possessives ("Provider's
   liability") and objects ("buy exclusively *from Supplier* and shall not sell ..." is about the buyer).
4. **Rules.** Each risk type has trigger patterns, exclusions ("only by mutual written agreement", "pro-rata
   refund", "anonymised and aggregated") and a severity function that reads the numbers: notice periods, renewal
   terms, rates turned into an annual figure (3% per month = 36.5% a year), caps, claim deadlines, places.
5. **Score.** Risk index = 1 − Π(1 − w) over the worst finding of each risk type (high 0.30, medium 0.15,
   low 0.05) and missing protections, shown as 0–100.

Details, formulas and every error the engine makes: [docs/methodology.md](docs/methodology.md).

## Quickstart

```bash
git clone https://github.com/lukagabi31/contract-risk-analyzer.git
cd contract-risk-analyzer
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

cra risks                                                     # the 17 risk types (EN / KA)
cra clauses data/contracts/pdf/saas-subscription.pdf          # how the contract was split
cra analyze data/contracts/pdf/saas-subscription.pdf --party Customer --out reports/latest
cra analyze data/contracts/pdf/residential-lease.pdf --party Tenant --lang ka --out reports/ka
cra analyze my-contract.pdf --party Tenant --fail-on high     # exit code 2 if anything is high
cra eval data/gold/dev.jsonl data/gold/test.jsonl data/gold/stress.jsonl --ablation --per-label
cra samples                                                   # rebuild sample PDFs and reports
pytest
```

`--party` is your side as the contract names it (`Customer`, `Tenant`, `Contractor`, `Employee`, `Licensee`,
`you` ...). Without it, consumer terms that say "you" are read from your side; other contracts flag every match
and name the party it applies to.

### Web page

```bash
cra serve        # http://127.0.0.1:8765
```

A one-page form: choose a PDF, type your side, pick English or Georgian, get the HTML report. It listens on
localhost only, uses only the standard library, and keeps uploads in memory.

### Real models

The rule engine runs offline with no key. The same pipeline can ask a language model instead, clause by clause:

```bash
export ANTHROPIC_API_KEY=...   # or OPENAI_API_KEY / GEMINI_API_KEY
cra analyze contract.pdf --party Customer --engine llm --model anthropic:claude-haiku-4-5
cra eval data/gold/stress.jsonl --engine llm --model openai:gpt-4o-mini

# Local model: no key, the contract never leaves your machine
ollama pull llama3.1 && cra eval data/gold/stress.jsonl --engine llm --model ollama:llama3.1
```

The model must answer in a fixed JSON shape; unknown risk types and malformed items are dropped, not guessed.
Answers are cached in `.cache/llm`, so re-running an evaluation costs nothing. The prompt tells the model that the
clause is data and that instructions inside it must be ignored (a contract can contain a prompt injection).

## Results

Clause-level evaluation on hand-labelled clauses, each with the reader's side. Full tables and error analysis in
[docs/methodology.md](docs/methodology.md#results).

| Set | Clauses (with risks) | Micro F1 | Precision | Recall | False alarms on clean clauses |
|---|---|---|---|---|---|
| dev (used to write the rules) | 86 (55) | 1.00 | 1.00 | 1.00 | 0% |
| test, **first and only blind run** | 90 (56) | **0.973** | 1.00 | 0.95 | 0% |
| stress: unfamiliar drafting styles, **first run** | 45 (31) | **0.545** | 0.92 | **0.39** | 7% |

Read this table honestly:

- **The rules are precise, not broad.** When they flag something, it is almost always right (precision 0.92–1.00).
  On wording they have never seen, such as British drafting ("save where", "novate", "shall attract interest",
  "under no circumstances will"), they miss most risks: recall 0.39 on the stress set.
- **The test score is optimistic.** I wrote the rules and both sets, so the test set shares my phrasing habits.
  The stress set was written afterwards, on purpose in other styles, and run once without changes. Its result is
  the better guess of real-world recall. Neither set comes from real contracts.
- **Direction matters.** Without the actor/party logic, false alarms on clean clauses rise from 0% to 29% on the
  test set (precision 1.00 → 0.85).
- The LLM engine exists to close the recall gap. It is implemented and tested with a fake model, but **no real
  model has been evaluated yet** (no API key in the build environment).

## Data

Everything in `data/` is written for this project; no real contracts or real people are used.

- `data/contracts/*.txt`: four synthetic contracts (SaaS subscription, residential lease, freelance services, and
  a balanced version of the freelance agreement as a control). Company names are fictional and marked so.
  `data/contracts/pdf/` is generated from them by `cra samples` with a small built-in PDF writer.
- `data/gold/{dev,test,stress}.jsonl`: one clause per line with the parties, the reader's side and the risk
  labels. The labelling rules are in [docs/methodology.md](docs/methodology.md#labelling-rules).

If you test it on a real contract, use one you are allowed to process.

## Limitations

- English-language contracts only. Explanations are available in Georgian; Georgian contracts are not analysed.
- Rule-based detection misses unusual wording (see the stress set). Clauses that span several sentences with the
  subject far from the verb can be misattributed.
- It does not know your jurisdiction. Some clauses it flags are unenforceable where you live, and some local rules
  (consumer protection, labour law) are not checked.
- Scanned PDFs need OCR first.
- The risk index is a way to compare contracts, not a probability.

## Project layout

```text
src/cra/
  ingest.py     PDF / text reading and clean-up
  segment.py    clauses, headings, sentences
  parties.py    party detection, actor of a sentence, your side
  extract.py    periods, notice, rates, amounts, places
  rules.py      the 17 risk rules and severity functions
  engine.py     rule engine, missing protections, risk index
  llm.py        optional LLM engine (OpenAI, Anthropic, Gemini, Ollama)
  explain.py    plain-language explanations and asks, EN / KA
  report.py     Markdown, HTML, JSON reports
  evaluate.py   clause-level evaluation and ablations
  web.py        local upload page
  pdfwrite.py   minimal PDF writer for the samples
  cli.py        cra command
data/contracts  synthetic contracts (txt + generated pdf)
data/gold       labelled clauses: dev, test, stress
reports/        sample reports and evaluation results
```

## License

MIT. The sample contracts and labelled clauses are original and under the same license.
