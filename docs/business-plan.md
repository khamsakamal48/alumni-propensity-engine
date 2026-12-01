# Alumni Propensity & Affinity Engine — Approach and Data Parameters

Oct 13, 2026 · @Kamal

> Mirror of the [leadership Claude Doc](https://claude.ai/code/artifact/1e614f2b-74d9-4e96-b47e-acee7d854415). This file is the source of truth; change it by pull request and the doc is refreshed from it.

## Summary

**We can build a first propensity model now, from data we already hold. Affinity and the ask amount need two things first: a fixed campaign taxonomy and a parallel enrichment programme.**

- **Population.** The CRM holds 75,320 living alumni. 6,877 of them (9.1%) have given at least once, which leaves 68,443 non-donors to score.
- **What is strong today.**
  - Academic record: batch, degree, department and hostel are filled for 93–98% of alumni.
  - Contactability: active email for 80%, phone for 78%, LinkedIn for 65%.
  - Life Membership: 44%.
  - Almabase portal signals: registrations, logins, events and email engagement.
- **What is weak or missing.**
  - Employment data exists for 65% of alumni, but its freshness is unknown. Past jobs are recorded too: 29,510 alumni have two or more employer rows in the CRM.
  - There is no reliable sector field, and no structured seniority, wealth or outside-philanthropy data.
  - 78% of alumni gift value sits in campaigns still tagged "Standalone" in the Level Mapping taxonomy, so affinity labels are thin.
  - One-to-one outreach (meetings, notes, opportunities) touches only 1–3% of alumni.
- **What we model.** Two separate targets:
  1. *Will give*: any gift.
  2. *Major-gift potential*: ₹1 lakh or more lifetime, outside reunion campaigns.

  Reunion timing is a strong driver: first gifts spike 25–29 years after graduation. We treat it as an input, not as the answer.

## Pipeline

![Pipeline](pipeline.png)

Every alum is rescanned monthly. The enrichment loop works the alumni whose scores are uncertain but valuable. Fundraising outcomes feed back so the next model learns from real asks, not just past gifts.

## Our view, and where we differ from the first idea

We agree with the core vision: score, enrich in parallel, rescan, and hand a steady list to fundraisers. We push back on five points.

1. **Enrichment should be prioritised by the model, not run blind.** It can stay a separate programme. But enriching all 68k non-donors at research depth is months of effort. Enrich first where the score is uncertain and the payoff is large: mid-score alumni abroad, senior-career, Life Members.
2. **Fundraiser-touch data must not train the model.** Notes, opportunities and assigned fundraisers exist mostly *because* someone already gave. 1,104 of the 1,565 alumni with an assigned fundraiser are donors. A model that learns from this simply re-finds existing donors. We use these fields only if they are dated before the first gift.
3. **Affinity for thin categories is rules plus research, not ML.** Too few alumni have given to research projects, CoEs or departments (fewer than 35 each in the classified data) for a model to learn from. Hostel, scholarship and batch-legacy labels are large enough to model.
4. **Start with explainable models.** Use logistic regression and gradient-boosted trees, with per-alum driver explanations (SHAP). No deep learning in v1. Leadership asked for no black box, and these models are also the most robust on 75k rows.
5. **Prove it on the future, not the past.** Train on data up to 2023. Then check how well the model ranks the alumni who first gave in 2024–26. This guards against memorisation and gives leadership a number they can trust.

One honest limit: **date\_modified is not a freshness signal in this CRM.** 85% of employer rows and 87% of preferred addresses carry a 2024 modification date. That looks like a migration stamp, not a real check. Freshness has to come from a source date: the Almabase *Profile Last Updated* date, or the date enrichment last verified the fact.

## Where derived and enriched data lives

**Derived values, such as an imputed birth year, are not written into the CRM. They live in a separate `analytics` schema in the same Postgres database, with their provenance attached.**

- **Raw data stays untouched.** The Raiser's Edge and Almabase tables are refreshed from source and never edited by the engine.
- **Every derived value carries its working.** Each one stores its value, whether it is imputed, the method used (for example *median B.Tech graduation age*), its source, a confidence level and when it was computed.
  - Example: birth year is known for 54,683 alumni. For the rest it is imputed as graduation year minus the median graduation age for that degree.
  - The model sees both the year and an *imputed* flag, so it can tell an estimate from a fact.
- **The logic lives in GitHub. The data lives only in Postgres.** Every derivation is a reviewed SQL file in the project repository, and no alumni data is ever committed.
- **Enrichment results land first in `analytics.enrichment`,** with the source URL and date. Only fields a researcher approves get written back to the CRM, and later to Salesforce.

## How sparse data affects the model

**A parameter that exists for 1,000 of 75,000 alumni cannot drive the model. It becomes a research or pitch input instead.** Each parameter in the appendix gets one of four roles:

| Coverage of living alumni | Role | Example |
| --- | --- | --- |
| 60% or more, similar in donors and non-donors | **Core model feature** | Class year, hostel, email status, Life Member |
| 30–60% | **Feature, with a "missing" flag.** Missingness itself is a signal. | Birth year, portal login |
| Under 30% | **Not a model feature.** Shown on the alum card and used in the pitch. | Interests, spouse, awards |
| Mostly present for donors only | **Excluded.** It would leak the answer. | Notes, opportunities, assigned fundraiser, marital status (29% of donors vs 5% of non-donors) |

Employer is the exception. 37% of non-donors have no employer on record against 14% of donors, partly because officers update employment after a gift. An "employer missing" flag would partly re-find donors, so it stays out of the propensity model unless the 2024–26 backtest shows it holds up.

This is also why enrichment matters. Every alum moved from "missing" to "known" on employer, seniority or sector makes their score more reliable. The engine rescans monthly, so enriched records re-score automatically.

## Career history and industry

**The whole career feeds the capacity estimate, not just the current job. The current employer's industry also feeds propensity.**

- **Why the whole career.** A retired bank head or a founder who sold a company and now works elsewhere looks ordinary on current job alone. Both the CRM (109,043 employer rows for alumni) and Almabase (up to five jobs per profile, with start and end years) record past jobs.
- **Capacity features from history.** Total years worked, highest seniority ever held, years at Director/VP level or above, ever a founder or owner, years in high-pay sectors, and "not currently working" combined with age as a likely-retired signal. Each feature is derived and explainable; the raw count of jobs on record is not used, because it reflects how often officers updated the record.
- **Propensity from current industry only.** Some sectors may give more, through employer matching programmes or because their work aligns with IIT Bombay initiatives. It counts only if the time-split backtest confirms it.
- **Industry comes from an LLM, not the existing field.** The Almabase industry field is sparse free text. Instead, each distinct employer (about 40,000 names in the CRM, 34,000 in Almabase) is classified once:
  - The LLM picks from a fixed industry list, or answers "unknown", and gives a confidence level.
  - It returns a canonical company name so variants ("Tata Consultancy Services", "TCS") merge.
  - In the same pass it records listed or private, MNC or Indian, size tier and startup status.
  - Only the employer name, job title and business type are sent, never the alum's identity.
  - A hand-labelled sample of about 200 employers measures accuracy before the labels are used.
  - Results live in the `analytics` schema with provenance.
- **Exits and liquidity events.** Sale values are not held as structured data anywhere. Some exits are mentioned in free text already in the CRM, such as LinkedIn headlines ("acquired by PhonePe") and research bios in notes. These are extracted into `analytics.enrichment` with the CRM as source. The enrichment loop and *donor-research* fill in the rest.

## Philanthropy outside IIT Bombay

**What an alum gives to other causes is a strong clue to their capacity and to which cause to pitch. It helps the shortlist and the pitch, but it does not go into the model in v1, because no regular source covers most alumni.**

- **Why it matters.** Giving elsewhere is the classic best clue to future giving and to the causes someone cares about. It also fills the affinity gap left by the "Standalone" campaigns: a known gift to a hospital or a school is a cause signal our own records lack.
- **Why it stays out of the propensity model for now.**
  - India has no public register of who gave to which charity, so most alumni will have nothing on record. No record does not mean no giving.
  - What we can find is biased towards wealthy, visible and US-based alumni, the same trap as "employer missing".
  - We have no dated history of outside giving before each alum's first IIT Bombay gift, so the 2024–26 backtest cannot test it.
  - Common names cause false matches. A match counts only when batch, employer or city confirms it.
- **How it is used.** The alum is moved up the queue for deep research, and the cause they back elsewhere is suggested as the pitch. It appears on the alum card. It is reconsidered as a model feature after about a year of collected data.
- **What is stored.** One row per finding in `analytics.enrichment`: organisation, cause, role (donor, trustee or founder), amount band, year, source URL and confidence.
- **Where it comes from, and how often:**

| Source | What it gives | How often |
| --- | --- | --- |
| US private foundation returns (Form 990-PF, via ProPublica Nonprofit Explorer); UK Charity Commission register | Alumni who are trustees of a foundation, and what it funds | Quarterly name-match, free |
| Indian Section 8 company directorships (MCA, via Tofler); NGO Darpan office-bearers | Trustee and board roles at Indian non-profits | Quarterly |
| Hurun and EdelGive India Philanthropy List; Forbes Asia Heroes of Philanthropy; other institutions' published donor lists | Named large donors | Yearly |
| *donor-research* on the shortlist | Gifts found in news, donor walls and pledges | Each research run |
| Self-reported: Almabase *Interests*, an alumni survey question, fundraiser meeting notes | Causes the alum says they care about | Ongoing |

Paid US wealth-screening tools (iWave, DonorSearch, WealthEngine) cover few Indian residents. They are worth a trial only for the alumni abroad, who give at 20.3%.

## Company directorships and shareholdings

**Directorships and shareholdings measure wealth that salaries miss, but they run as a separate batch job, so deep research is never slowed down.**

- **What they give.** For alumni in India, wealth often sits in companies they direct or own. Listed-company filings name promoters and holders above 1%. US insider filings (SEC Form 4 and proxy statements) show pay and stock.
- **Kept out of research time.** A quarterly batch job matches alumni against these sources and stores the results in `analytics.enrichment`. *donor-research* only reads them.
- **Model feature only with full coverage.** If only some alumni are looked up, the feature is biased, just like outside philanthropy. It becomes a model input only if every alum is checked the same way.
- **Speed and cost.** BSE/NSE shareholding patterns can be downloaded in bulk and are fast, but they cover few alumni. Directorships through Tofler are one lookup at a time, which is too slow for 68k. A paid bulk API could cover everyone.
- **Matching.** Free MCA data has no birth date, so a match counts only when the employer or company confirms it.
- **Pilot first.** Run 500 alumni through both sources and measure time, cost, match rate and false matches. The pilot decides between a model feature and a capacity input.

## Connections to each alum

**For every shortlisted alum, the engine lists the people who could introduce us. This is a separate layer next to the scores, not a model input.**

It answers "who can open the door?" rather than "will they give?". It matters most when we have no email or phone for the alum. Connectors are found through these ties, closest first:

| Tie | Source in the CRM |
| --- | --- |
| Batch leader of their batch | Batch Leader relationships (39,482 alumni have one) |
| Same batch and same hostel | Academic record |
| Same employer now, or the same years at a past employer | Employer and former-employer relationships with start and end years |
| Same batch and same department | Academic record |
| Same city | Preferred address |
| Their employer, when that company is an IIT Bombay donor | Gifts from organisations (174 donor organisations; 1,631 non-donor alumni work or worked at one) |

- **Ranking within each tie.** Already a donor first, then batch leaders, then people we can reach (valid email or phone), then people already in touch with DRF.
- **Fundraiser data is allowed here.** Assigned fundraisers and notes stay out of model training, but they can be used to find connectors, because this layer predicts nothing.
- **Cost.** It needs no new data. The connector list is rebuilt from the CRM in each monthly rescan and appears on the alum card.

## Data from other institute offices

**Two student-era records would sharpen affinity: scholarships received and student roles. DRF does not hold them today, and we will ask the institute for them.**

- **Scholarship recipients** often want to give back. This is a direct signal for the scholarship cause.
- **Student roles** (Gymkhana, hostel council, sports, cultural) signal attachment to hostels and campus life.
- **DPDP first.** These records were collected for student administration. Using them for fundraising is a new purpose, so Legal reviews the request before it is made.

## What other institutions did

**Universities that succeed with this treat it as "likelihood × capacity × cause", and measure engagement on a standard framework. Off-the-shelf scores mostly do not fit Indian alumni.**

| Who | What they did | What we take from it |
| --- | --- | --- |
| [CASE Alumni Engagement Metrics](https://www.case.org/resources/alumni-engagement-metrics-matter) (about 400 institutions, 18 countries) | Measures engagement in four modes: philanthropic, volunteer, experiential (events) and communication (two-way only) | We group our engagement features into these four modes, so leadership sees a familiar, benchmarkable structure |
| [NTU Singapore](https://www.case.org/system/files/media/file/Data%20Analytic%20_CASE%20Award%20of%20Excellence_20220125.pdf) (CASE award, 2022; deck not readable, summary from search) | Moved from "spray and pray" to an ML model of each alum's donation probability and capacity per appeal, theme and channel. Fundraisers download targeted lists. | The closest peer to our plan. It confirms the propensity + capacity + affinity split. |
| [Blackbaud Prospect Insights](https://www.blackbaud.com/?p=5114) (Raiser's Edge NXT add-on) | AI queues of high-likelihood prospects to qualify, assign or drop. | It gives recommendations [only for US-based constituents](https://community.blackbaud.com/discussion/comment/295615), so it cannot score most of our alumni. |
| Academic studies of alumni giving ([UMN](https://experts.umn.edu/en/publications/using-classification-trees-to-predict-alumni-giving-for-higher-ed/), [UND](https://commons.und.edu/theses/515), [BGSU](https://scholarworks.bgsu.edu/leadership_diss/141)) | Past giving and engagement are the strongest predictors. Simple logistic models classify about 71% of alumni correctly. | Interpretable models are good enough. The gains come from better data, not fancier algorithms. |

**Where these projects usually fail:**

- Gift officers don't trust or use scores they can't explain.
- Models are trained on cultivation data, so they "predict" donors who were already being cultivated.
- Stale employment data inflates capacity.
- Capacity (wealth) gets confused with propensity (inclination).

Our design addresses each one in turn: the explainability dashboard, the leakage rules, freshness tracking, and separate capacity and propensity scores.

## How leadership will see inside the model

**Leadership gets a dashboard that answers three questions: who did the model pick, why, and has it been right before.** It will be built once the first model runs, with six views:

1. **Funnel.** 75k alumni → scored → shortlisted → enriched → researched → asked → converted, with the drop at each step.
2. **What drives giving.** The top factors across all alumni, in plain words. For example: "alumni abroad give at 3× the rate of those in India (20.3% vs 6.2%)" and "Life Members give at 11.0% vs 7.7%".
3. **Why this alum.** A per-person card listing the five factors that raised or lowered the score, their likely cause, the suggested ask band, and the best connectors.
4. **Propensity × capacity quadrant.** Where the shortlist sits. High-high goes to Donor Relations; high propensity with low capacity goes to annual giving.
5. **Affinity mix.** Scholarships vs hostel vs research vs infrastructure, for the shortlist and by batch.
6. **Backtest proof.** "Of the alumni who first gave in 2024–26, X% were in the top 10% of a model trained only on data before 2024." This is the single most persuasive number for a CEO or CFO.

## Can this run in Salesforce?

**Partly, and later. Build and prove the model outside Salesforce now, then move scoring into Salesforce once the migration and data cleanup settle.**

- **Einstein Prediction Builder / Einstein for Nonprofits** can predict a contact's likelihood to become a first-time, recurring or top donor from Salesforce data. ([Trailhead](https://trailhead.salesforce.com/content/learn/modules/einstein-for-nonprofits-quick-look/the-power-of-artificial-intelligence-for-nonprofits), [Cloud for Good](https://cloud4good.com/?p=15658))
  - It is only as good as the data migrated in.
  - It gives less control over leakage rules and backtesting than our own model.
- **Claudeforce** was [announced on 26 Aug 2026](https://www.salesforce.com/news/press-releases/2026/08/26/salesforce-and-anthropic-announce-claudeforce/).
  - Claude is a reasoning model inside Agentforce, running within the Salesforce trust boundary via Amazon Bedrock.
  - A *Salesforce in Claude* plugin is in pilot, with open beta expected from September 2026.
  - The announcement is sales-focused, with no nonprofit or education packaging and no pricing yet.
- **Best fit for us:** our enrichment and donor-research skills could later run as agents inside Agentforce, reading and writing Salesforce records directly. That makes the enrichment loop native to the CRM. The scoring model can be imported as scores or rebuilt in Einstein.
- **Questions for the Salesforce account team:**
  - Pricing for Nonprofit/Education Cloud with Agentforce.
  - Availability in India and data residency under the DPDP Act.
  - Whether external model scores can drive Einstein Next Best Action.

## Decisions and next steps

**Leadership approval is needed for the parameter list and for three data actions. Model v1 can follow within weeks of the Almabase load.**

- [ ] Approve the parameter inventory (appendix) as the scope for the engine
- [ ] Load the Almabase extract into Postgres (103,759 profiles; 70,787 already carry a Raiser's Edge Constituent ID)
- [ ] Extract email-campaign open and click history and event attendance lists into Postgres
- [ ] Ask the Almabase admin what the generic custom fields hold (12k–49k values each, labels unknown)
- [ ] Re-classify the 1,113 "Standalone" campaigns in Level Mapping v9. An LLM proposes the category and a human signs it off (v10).
- [ ] Classify every distinct employer with an LLM (industry, canonical name, listed/private, size tier, startup), validated on a hand-labelled sample
- [ ] Extract exits and liquidity events already mentioned in CRM headlines and notes
- [ ] Collect outside philanthropy: a quarterly match against foundation and non-profit trustee registers, a yearly scrape of philanthropy lists, and a structured philanthropy section in *donor-research*
- [ ] Pilot directorship and shareholding matching on 500 alumni: time, cost, match rate, false matches
- [ ] Build the connector list for shortlisted alumni (batch leader, batch and hostel, employer overlap, batch and department, city, donor employer)
- [ ] Ask the institute for scholarship-recipient and student-role records, after the DPDP review
- [ ] Build the lightweight *alumni-enrichment* skill (role, seniority, sector, founder or investor, exits, philanthropy, cause signals). Keep *donor-research* for the shortlist.
- [ ] Build model v1 (two targets), the backtest and the leadership dashboard
- [ ] Model v2 (requested at the Nov 2026 leadership review): rank never-donors on a first gift in the next 12 months, learning from every year's first gifts (stacked yearly cohorts). Add the Prominent Companies 2026 research as signals, test whether each signal holds across years or comes from one campaign, and let leadership switch the training window (last 1/2/3/5 years or all years).
- [ ] DPDP Act review of profiling and enrichment, with Legal
- [ ] Salesforce account team: Agentforce/Claudeforce pricing, India data residency, external score import

Work is tracked in a private GitHub repository. Collaborators add parameters and raise decisions there.

