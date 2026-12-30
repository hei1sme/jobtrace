# Source access policy

Reviewed 2026-11-16, and again on [30 December](#review-of-30-december-2026). Scope: local learning and debugging of the reviewed public
source scopes below. No redistribution of raw live content, candidate/application
endpoints, accounts, contact harvesting, or general crawling. Fixtures use
`example.invalid` and invented jobs. The only live allowlist is in `collector.py`.

Extension reviewed later the same day: Jobicy's official public API adds an
explicit status contract for a fixed three-job cohort. This third source solves
the closure requirement without weakening Greenhouse/Lever absence rules.

## Jobicy / tracked-sample

- [Official contract and fair-use policy](https://github.com/Jobicy/remote-jobs-api),
  reviewed revision `93de6162ef5669c03408aa93cb8078f6b65eaa55`.
  Reviewed README SHA-256:
  `175e3f8c4b1f0b356d97cec22cc92ed0da29a2f5835f680fd53a149bc0e283fc`.
- Discovery is one GET to `https://jobicy.com/api/jobs?count=3`. The resulting
  IDs and canonical attribution URLs are frozen locally for this study. This is
  a **tracked cohort**, not an inventory of all Jobicy jobs. Catalog title/location
  fields remain those of the initial discovery response.
- Status is GET `https://jobicy.com/api/jobs/status?ids=<stored IDs>`; no account,
  API key, application endpoint or paid request is used. The official terms
  permit API access under its fair-use rules; no employer permission is fabricated.
  The robots.txt fetch was unavailable, so no HTML crawling is attempted.
- Source `active` maps to open; explicit `closed` maps to closed on Jobicy;
  `unknown` never maps to closed. Closed means the listing is expired/filled under
  **Jobicy's records**, not that the employer's underlying vacancy is verified
  filled. HTTP errors, incomplete ID sets and malformed/unknown statuses withhold
  the atomic cohort and preserve the last valid status.
- `checkedAt` is a source status-check timestamp, not a job modification or actual
  closure time. Retrieval time remains separate in evidence. Synthetic fixtures
  exercise open → closed → active; the live sample initially returned three
  active listings and is not claimed as a live closure observation.
- Fair use permits ordinary integrations and requires attribution and at most
  one synchronization pass per hour. A persisted, locked one-hour guard includes
  failed passes; daily scheduling is slower. Final status responses are
  pinned per interval; replay does not generate another polling pass. Temporary
  failures may be polled again after the one-hour guard.
  No cursor traversal, broad collection, candidate records or third-party ATS
  access is implemented.

## Greenhouse / greenhouse

- List: `https://boards-api.greenhouse.io/v1/boards/greenhouse/jobs`
- [Official interface](https://developers.greenhouse.io/job-board.html): published
  job-board data and all GET endpoints are public and require no authentication.
  The list response includes `meta.total`; it is not a paginated API.
- [Vendor careers page](https://www.greenhouse.com/careers/opportunities) links the
  vendor's own opportunities. [Legal center](https://www.greenhouse.com/legal)
  describes subscription terms separately; no subscription or My Greenhouse user
  account is used. The account-based My Greenhouse service is outside scope.
- `https://boards-api.greenhouse.io/robots.txt` returned HTTP 200 and only
  `Disallow: /embed/`; the list path is outside that path.
- Engineering decision: allow a bounded read-only local sample via the documented
  list API on this one vendor-owned board. This is an interpretation of the public
  API documentation, not a blanket license for third-party boards or redistribution.
  Review policy again before expanding or running beyond the local observation study.
- One list request per daily interval, 15-second timeout and 2 MB cap. Descriptions
  are not requested (`content=true` is deliberately omitted).

## Lever / leverdemo

- List: `https://api.lever.co/v0/postings/leverdemo?mode=json&limit=50&skip=0`
- [Official Postings API](https://github.com/lever/postings-api) documents the
  public posting interface and explicitly uses `leverdemo` as the example board.
- [Terms](https://www.lever.co/legal/terms-of-service) were reviewed for scope;
  this project does not access customer accounts, internal postings or the Data
  API and does not benchmark or resell Lever's service. Use is limited to the
  vendor's demonstration board and local functional integration checks.
- `https://api.lever.co/robots.txt` returned HTTP 200, `Allow: /`, and a one-second
  crawl delay. The collector spaces requests by at least 1.1 seconds per source
  across local processes, including retries and different intervals.
- At most three pages of fifty records per interval attempt; a full last page at
  the cap is incomplete. The first short page terminates traversal. Pagination is
  not an atomic snapshot contract, so absence still never proves closure.

## Common boundaries

Only GET; fixed endpoint templates; no arbitrary source URL input, redirects,
authentication, remote instructions, or application requests. HTTP failures are
evidence of collection failure. Successful pages are immutable and reused on
retry. Retries of unsuccessful pages are bounded by the scheduler (two retries).
Stop further requests on a restriction or changed access policy; never bypass it.

Live raw content remains ignored local data. Summary counts/hashes can be shared
inside the local project docs; do not publish employer text merely because the
API is public. Recheck policy before any future distribution or new source.

## Review of 30 December 2026

This policy asks for a new review before collection runs beyond the observation study. The server study ended on
2 December, but the server kept collecting every day. That review did not happen until now, so the policy was not
followed between those dates.

The pages below were read again on 30 December. No job endpoint was called.

| Source | What the current pages say | Daily collection | Publishing |
|---|---|---|---|
| Jobicy | The [terms, section 4.7](https://jobicy.com/terms-and-conditions) allow users to "access, store, cache, process, display, and integrate API data". The [fair-use rules](https://github.com/Jobicy/remote-jobs-api#fair-use) allow one polling pass per hour and require attribution and the Jobicy URL. | Allowed; one pass per day is far below the limit | Allowed with attribution, but not needed here |
| Greenhouse | The [API page](https://docs.greenhouse.io/job-board.html) requires authentication only to submit applications, and says requests may be rate limited. `robots.txt` blocks only `/embed/`. No page found gives permission to republish postings. | Nothing found against one request per day | Do not publish postings |
| Lever demo | The [API page](https://github.com/lever/postings-api) says published postings "are publicly viewable" and "may be scraped by third parties". `robots.txt` allows all paths with a one-second delay. The [terms](https://www.lever.co/legal/terms-of-service) are for customers and forbid access only to monitor or benchmark the service. | Nothing found against one request per day | Do not publish postings |

This is an engineering reading, not legal advice. The Jobicy page has changed since November (README SHA-256 is now
`f1dd23d7f1a275aefcbbf232c4ed724337a882a3a94a2b4493a03227d46a1c36`), but the status contract used here is the same:
`active`, `closed` and `unknown`.

**What this repository publishes:** code, invented test data, counts and hashes. No collected title, description,
company or posting URL.

**Recommendation: stop the daily schedule.** The terms do not force a stop, but more days add little. The study is
complete. The server reports that all three tracked Jobicy listings are closed, so the daily check can only find a
reopening. Lever is a demo feed. The study is exported and a [tested backup](BACKUP_RESTORE_RESULT.md) exists, so
the DAG can be paused safely.

To continue instead, write down a new purpose, an end date and a new Jobicy sample. **The owner has not decided yet.**
