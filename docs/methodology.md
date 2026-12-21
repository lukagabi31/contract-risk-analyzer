# Methodology

How a contract becomes a list of risks, how the risks are rated, how the engine was evaluated, and where it is
wrong. Not legal advice.

## Task

Given a contract and the reader's side (`--party`), find the clauses that are unfavourable **to that reader**,
classify each into one of 17 risk types, rate its severity, and explain it in plain language with a negotiation
ask. The unit of analysis is the smallest numbered clause (for example 7.2), split into sentences.

Direction is part of the task. *"The Provider may terminate this Agreement at any time"* is a risk for the
customer and a right for the provider; *"Either party may terminate on 30 days' notice"* is balanced and not a
risk for anyone.

## Pipeline

### 1. Reading

- PDF text comes from `pypdf`. Typographic quotes and dashes are normalised.
- Line-break hyphens: if the part before the hyphen is a common prefix (`non`, `pre`, `re`, `co`, `self`,
  `third` ...), the hyphen is kept (`non-refundable`); otherwise the word is joined (`termination`).
- A PDF with no text layer is rejected with "run OCR first"; encrypted PDFs are rejected too.

### 2. Clauses

- A line starts a clause if it begins with `N`, `N.N`, `N.N.N` (optionally followed by `.` or `)`), or with
  `Section`/`Clause`/`Article` and a number or Roman numeral.
- **Sequence check.** A numbered line is accepted only if its number can follow the previous one: after `3.2`,
  allowed are `3.3`, `3.2.1`, `4`, `4.1` and so on. A wrapped line beginning "30 days of the invoice date" is
  therefore body text, not clause 30.
- A short title-cased or upper-case rest of line is a heading (`7. LIMITATION OF LIABILITY`); sub-clauses inherit
  the nearest heading above them. Text before the first number is the preamble.
- Sentences are split at `. ; : ! ?` followed by a capital or `(`, protecting `e.g.`, `i.e.`, `Ltd.`, `No.`.

### 3. Parties and actors

- **Parties** are the quoted defined terms in the first 4,000 characters (`(the "Provider")`,
  `hereinafter "Tenant"`), filtered against a list of non-party terms (`Agreement`, `Services`, `Premises` ...).
  Consumer terms with `you` and `we/us/our` get those two parties.
- **Actor.** Each rule match has an *anchor* (the risky verb or noun: "may **terminate**", "**liability** shall not
  exceed"). The actor is found relative to the anchor:
  1. a mutual phrase (`either/each/neither/both party`, `the parties`) closer to the anchor than any party name
     → `mutual`;
  2. passive voice after the anchor (`may be terminated by the Provider`) → the party after `by`;
  3. otherwise the last party named before the anchor, skipping names that follow a preposition (`from`, `to`,
     `with`, `against`, `of`, `for` ...), because those are objects: *"shall purchase exclusively **from
     Supplier** and shall not sell competing products"* is about the purchaser;
  4. otherwise the first party named after the anchor.
- Some triggers override this: for "belongs to / vests in X" the giver is the party *other* than X; for "you grant
  us a perpetual licence" the risk is on the granting side; for refunds and deposits the actor is the paying
  party (`Customer`, `Client`, `Tenant`, `Licensee`, `you` ...) whoever the sentence names.
- **Side.** The actor is compared with `--party`: `you`, `them`, `mutual` or `unknown`.

### 4. Rules

Each rule has trigger patterns, optional `requires` and `excludes` patterns, a direction (`risk_if`: `them`,
`you` or `any`) and a severity function. The decision for a matched sentence:

| `risk_if` | side = them | side = you | mutual | unknown |
|---|---|---|---|---|
| `them` (they get a right) | **risk** | in your favour | skip | **risk** |
| `you` (you carry a burden) | in your favour | **risk** | skip* | **risk** |
| `any` (renewal, forum) | **risk** | **risk** | **risk** | **risk** |

\* `rights_waiver` counts mutual waivers as a risk: a waiver of the right to a jury trial binds you even if it binds
the other side too.

Unknown sides are flagged on purpose: when the engine cannot tell who a clause is about, it is safer to show the
clause than to hide it. Within one clause each risk type is reported once, at its worst severity.

### 5. Severity

Severity is decided from the clause's own words and numbers. Examples:

| Risk | High when | Medium | Low |
|---|---|---|---|
| `unilateral_change` | "at any time", "sole discretion", "by posting", "continued use = acceptance", unless 30+ days' notice | otherwise | 30+ days' notice **and** a right to leave |
| `termination_convenience` | no notice and "at any time"/"immediately"/"discretion" | short notice, or pays for work done | 30+ days' notice |
| `auto_renewal` | cancellation notice ≥ 60 days | otherwise | "until you cancel", cancel any time |
| `penalty` | annualised rate ≥ 36%, any per-day charge, liquidated damages | otherwise | |
| `slow_payment` | paid only if satisfied / at their discretion / after they are paid, or ≥ 90 days | 45–89 days | |
| `liability_cap` | any loss excluded, negligence excluded, cap ≤ 3 months of fees or < 1,000 | other caps | only indirect/consequential loss excluded |
| `non_compete` | ≥ 1 year after the end, or worldwide | otherwise | |
| `rights_waiver` | class/jury/all claims/statutory rights, or claim deadline ≤ 6 months | deadline 6–12 months | |

Rates are annualised: 3% per month = 3 × 365 / 30 = 36.5% a year; 1% per day = 365% a year.

### 6. Risk index

Risk index = 100 × (1 − Π(1 − w)), over the **worst** finding of each risk type (so ten late-fee clauses do not
outweigh one IP grab) and the missing protections:

| | high | medium | low |
|---|---|---|---|
| finding | 0.30 | 0.15 | 0.05 |
| missing protection | 0.15 | 0.08 | 0.03 |

Grades: < 20 low, < 45 moderate, < 70 high, ≥ 70 very high. The index orders contracts; it is not a probability
of harm.

### 7. Missing protections

Checked over the whole document when `--party` is known: no termination right for you or for either party; no
limitation of liability that covers you; no governing-law clause; no notice clause.

## Labelling rules

Each gold item is one clause with its parties, the reader's side and a set of risk labels (possibly empty). A label
is given when the clause, read from that side, contains the risk as defined below.

| Label | Given when | Not given when |
|---|---|---|
| `unilateral_change` | the other side can change terms, prices, duties or services without the reader's agreement (with or without notice) | changes need both parties' agreement |
| `termination_convenience` | the other side can end the contract without cause | termination only for breach; mutual right |
| `auto_renewal` | the contract renews unless someone gives notice | renewal needs a new signature |
| `lock_in` | the reader cannot leave early, or leaving costs money (remaining fees, early-termination fee, clawback) | free exit, pro-rata refund |
| `non_refundable` | the reader's payment or deposit is kept | refund minus documented damage |
| `penalty` | the reader pays late fees, interest, penalties, liquidated damages | the other side pays them |
| `slow_payment` | the reader is paid after 45+ days, or only on the payer's satisfaction or after the payer is paid | 14–30 day terms; a good-faith dispute process |
| `liability_cap` | the other side's liability to the reader is capped or excluded (one-sided) | mutual caps; the reader's own cap |
| `unlimited_liability` | the reader's liability is explicitly unlimited, covers indirect loss/lost profit, or is "without limitation" | liability for wilful misconduct only |
| `indemnity` | the reader must indemnify / hold harmless / compensate the other side | mutual indemnity for own breach; the other side indemnifies |
| `ip_assignment` | the reader transfers more than the paid deliverables (prior work, unrelated or out-of-hours work, ideas) or before payment | deliverables only, on full payment; duties-only inventions |
| `non_compete` | the reader cannot work for competitors / others, during or after the contract (incl. exclusive purchasing) | non-solicitation only; free to work for others |
| `data_use` | the other side may use the reader's data or content for its own purposes (sale, sharing, ads, AI training, perpetual licence) | use only to provide the service; anonymised aggregates |
| `dispute_forum` | disputes go exclusively to one named court or to binding arbitration | governing law only; any competent court |
| `rights_waiver` | the reader waives rights (class action, jury, set-off, statutory pay, unknown claims) or must sue within ≤ 12 months | general "no waiver" boilerplate |
| `warranty_disclaimer` | the other side disclaims warranties ("as is", "no warranty", "does not guarantee") | a positive warranty |
| `assignment_free` | the other side can transfer the contract without the reader's consent | mutual consent needed |

## Results

### Sets and protocol

| Set | Items | With risks | Written | Role |
|---|---|---|---|---|
| `dev` | 86 | 55 | after the taxonomy, while writing rules | tuning |
| `test` | 90 | 56 | before the rules were written | one blind run on frozen rules (commit `24840c5`) |
| `stress` | 45 | 31 | after the test run, deliberately in other drafting styles (British, licence, employment, consumer) | one blind run on frozen rules (commit `fc426dd`) |

All three sets were written by the same author as the rules. That is the main weakness of this evaluation: the
`test` set shares the author's phrasing even though it was written first. The `stress` set was written to break
that link and is the better estimate of how the rules do on unfamiliar text. No set comes from real contracts.

### Blind runs (as first measured)

| Run | Micro P | Micro R | Micro F1 | Macro F1 | Exact match | False alarms on clean clauses |
|---|---|---|---|---|---|---|
| test, full engine | 1.000 | 0.948 | **0.973** | 0.965 | 0.967 | 0.0% |
| test, no direction logic | 0.848 | 0.966 | 0.903 | 0.915 | 0.867 | 29.4% |
| test, no exclusions | 0.982 | 0.948 | 0.965 | 0.957 | 0.956 | 0.0% |
| stress, full engine | 0.923 | 0.387 | **0.545** | 0.490 | 0.556 | 7.1% |
| stress, no direction logic | 0.812 | 0.419 | 0.553 | 0.524 | 0.533 | 21.4% |

Raw results: [`reports/eval/test-first-run-24840c5.json`](../reports/eval/test-first-run-24840c5.json),
[`reports/eval/stress-first-run-fc426dd.json`](../reports/eval/stress-first-run-fc426dd.json).

**Ablations.** Turning off the actor/party logic flags every match whoever it is about. Recall barely changes,
but on the test set 10 clean or favourable clauses become false alarms (29% of clean clauses). This is the part of
the design that makes the tool usable: without it, a landlord reading a lease is warned about the tenant's late
fees. The exclusion patterns matter less on these sets (one false positive on test, one on dev) because few
items were written as near-miss look-alikes.

### Test errors (after the blind run)

The blind test run had three misses. They were fixed afterwards, so the current test score (1.00) is no longer a
blind result:

| Item | Miss | Cause | Fix |
|---|---|---|---|
| t047 | jury/class-action waiver | the claim-deadline branch fired on "claims may be brought only in your individual capacity" and returned nothing | the deadline branch now needs "brought ... within" |
| t051 | free assignment | "without Customer's consent": the possessive broke the `without ... consent` pattern | apostrophes allowed |
| t053 | non-compete in a distribution clause | actor taken from "exclusively from **Supplier** and shall not sell": an object, not the subject | party names after prepositions are skipped as objects |

### Stress errors (not fixed)

The stress set is kept as a frozen measurement; its errors are listed, not tuned away:

| Cause | Items | Examples |
|---|---|---|
| Vocabulary the rules never saw | 16 | "revise", "vary", "then-current list price" (change); "at its convenience", "discontinue the service" (termination); "extended ... save where notice" (renewal); "remain liable ... irrespective of any earlier termination", "remain responsible ... until re-let" (lock-in); "cannot be reclaimed" (refund); "administration charge" (penalty); "settle invoices within 45 days", "conditional upon acceptance" (slow payment); "will not be engaged ... competing" (non-compete); "releases ... all claims" (waiver); "novate" (assignment); "exclude all implied warranties" |
| Construction the rules do not parse | 2 | "Under no circumstances will the Provider be responsible" (inverted negative without "in no event"); "assign ... to a purchaser of its assets, provided it notifies" (no consent/third-party wording) |
| Wrong actor | 1 | "keep the Licensor fully indemnified": the object of *keep* is taken as the actor |
| False alarm | 1 | force majeure, "not liable for delays caused by events beyond its reasonable control", read as a liability cap |

Two lessons. First, the risky *ideas* are few but the *wordings* are many; regular expressions reach high
precision quickly and recall slowly. Second, the same author writing rules and tests produces optimistic numbers;
an adversarial set written in other styles exposes this within minutes. The natural next steps are:

1. run the LLM engine on all three sets and compare (code and caching are ready);
2. evaluate on CUAD, the Contract Understanding Atticus Dataset (510 real commercial contracts, 41 clause types,
   CC BY 4.0), mapping its "Uncapped Liability", "Cap on Liability", "Non-Compete", "Exclusivity", "Renewal Term",
   "Termination for Convenience", "Anti-Assignment", "IP Ownership Assignment" and "Liquidated Damages" labels.
   CUAD labels clause types without the reader's side, so it would measure detection, not direction;
3. add a force-majeure exclusion and the vocabulary above, then write a new stress set before measuring again.

## Explanations

Explanations are templates filled with the extracted numbers, so they describe *this* clause ("renews for
another year unless you cancel at least 3 months before the end"). The Georgian text uses Georgian names for the
parties (Provider → მომწოდებელი, Tenant → დამქირავებელი) and puts them in the right case (მომწოდებელს ...).
Both languages were drafted with the help of an AI assistant and reviewed for plain wording; they are not a
lawyer's advice. With `--engine llm`, the model's own English explanation is used and the negotiation ask comes
from the template.

## Privacy and safety

- The rule engine and the web page run locally. The web page binds to 127.0.0.1, keeps uploads in memory and
  sends a restrictive Content-Security-Policy.
- With `--engine llm`, clause text is sent to the chosen provider. Use `ollama:` models to keep it local.
- Reports mask email addresses and phone numbers in quotes.
- The LLM prompt treats the clause as data and tells the model to ignore instructions inside it, and the answer
  is validated against a fixed schema.
