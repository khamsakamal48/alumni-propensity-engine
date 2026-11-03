# Notes on the `re_data` database

What the team's Postgres copy of Raiser's Edge and Almabase contains, how the tables join, and the quirks that matter for the model. Introspected read-only on 13–14 October 2026; counts are approximate. The full column list is in `re_data_columns.md`.

Connection details are not kept in this repo. Each person puts their own in `db_settings.json` (see `db_settings.example.json`) and their password in their own pgpass file.

## Who counts as an alum

`constituent_list` (type 'Individual', not deceased, not inactive) joined to `constituent_code_list` with an active 'Alumni' code: about 75,300 living alumni. The model also needs a valid IITB batch year (`school_list.class_of` between 1950 and 2030), which leaves 73,751.

Join key everywhere: `constituent_id` (bigint) = `constituent_list.id`.

## Tables and what they feed

| Table | Rows | Used for |
|---|---|---|
| `constituent_list` | 91k | Gender (fairness check only), birth year (about 62% filled), country (99%), email/phone/online presence, do-not-email/call flags, marital status (never an input), deceased |
| `school_list` | 74k IITB rows | `class_of` (has 1900 placeholders), degree (many spellings, normalised into groups), `majors_0` = department (95%), `social_organization` = hostel (97%; 9,526 'Other'; some list several hostels) |
| `constituent_code_list` | 167k | Alumni, Life Member (33k, no start dates, so a current value only), Live Alumni - Alums (11k, start year filled), Heritage Foundation (10k), department codes. Major Donor / TG / LG / Annual Giving / Phonathon codes come from giving, so they are never inputs. |
| `constituent_custom_fields` | 1.3M | Chapter (58k), Live Alumni ID (42k), Industry (25k), **Events Attended** (11k rows, 6.7k alumni, dated May 2022 to Sep 2026 only), Verified Email/Location/Phone, Skills, Interests, Awards, Volunteering, Reunion Year |
| `gift_list` | 27k | Types: Donation, Pledge, PledgePayment, GiftInKind, Other, MatchingGiftPledge. `amount_value` is INR (USD gifts converted at about 83). Pledges have no linked payments. Campaign on 99.9% of gifts, fund on 100%, appeal on only 1.6%. Soft credits exist. |
| `fund_list` | 7 | Receiving channel, not purpose: ACR, Heritage Fund (US), 'HF Funds Raised but not received', Alumni Association, IITBCANADA, IITAAUK, Global |
| `campaign_list` | 1,800 | Description only; `campaign_category` is empty, so Level Mapping purposes are not in the database |
| `gift_custom_fields` | 80k | Affiliation, CSR Type, Donor Type, Gift Type, Amount in US Dollars, Legacy Batch Class (703 gifts) |
| `action_list` | 13.8k | Phone call 8.2k (Jul 2020 to Feb 2024), Phonathon 1.9k (Jul 2021), small numbers of meetings and emails. Outcome mostly blank. |
| `opportunity_list` | 3.1k | Major donor and corporate prospects with status and ask date. Use only if dated before the snapshot. |
| `relationship_list` | 296k | Employer (124k rows, 60.5k alumni), Batch Leader (39.8k alumni linked to 126 batch leaders), family, university |
| `notes` | 4k | Cultivation notes. Never model inputs. |
| `almabase_raw` | 103k | 577 columns: Is Engaged, Email Status, Can Email / Can Call (consent), Is Registered, Last Login Date, Profile Last Updated, Profile Completion Score, Life Member, employers, event names (undated), chapter |
| `re_alias_mapping` | 54k | Raiser's Edge ↔ Almabase IDs |
| `raisers_edge_view`, `almabase_view` | matviews | Hold names, emails and phones. Avoid. |

## ID gotcha (verified 14 Oct 2026)

- Almabase **"System Record Id"** = Raiser's Edge `constituent_list.id` (71.7k matches). Some values are huge non-RE numbers, so accept only IDs of up to 15 digits.
- Almabase **"Constituent Id"** and `re_alias_mapping.constituent_id` = Raiser's Edge `lookup_id`, **not** `id`.

## Not in the database

- Email campaign history (Netcore)
- Dated events before May 2022
- Level Mapping gift purposes (L1/L2)
- Live Alumni ratings
