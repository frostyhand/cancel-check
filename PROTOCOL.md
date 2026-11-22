# Cancel Check: protocol

Protocol v1, 22 November 2026. Tejaswi Suresh, RankSaga Ltd.

## Question

"Find the subscriptions I forgot about and cancel them" is one of the jobs people most want a personal AI agent to do. Can an agent do it today, for the subscriptions Americans actually hold, using only what the services publish? I measure four things:

1. **Route.** Does the service's own help article give an online way to cancel, or does it require a phone call, a chat, a letter or a visit?
2. **Wall.** When an agent opens the account or cancellation page that article links to, what does it meet: a sign-in page, a bot challenge, bot management or CAPTCHA scripts?
3. **Rules.** Do robots.txt or the terms of use forbid agents on the account pages?
4. **Signposts.** Is there anything machine-readable that points an agent to the cancel page? The W3C's `/.well-known/change-password` convention already does this for password managers. schema.org already has a `CancelAction` type.

## Why now

The FTC's 2024 "click to cancel" amendments to the Negative Option Rule were vacated by the Eighth Circuit on 8 July 2025 on procedural grounds. The FTC began a new rulemaking in 2026. Federal enforcement continues under the Restore Online Shoppers' Confidence Act. States have moved ahead. California's Automatic Renewal Law, as amended by AB 2863 for contracts from 1 July 2025, requires a business that lets a consumer sign up online to let them cancel "exclusively online, at will", through a "prominently located direct link or button" or a preformatted termination email (Cal. Bus. & Prof. Code § 17602(d)(1)). It also allows the business to require the consumer to "enter account information or otherwise authenticate online" first (§ 17602(d)(3)). The statute text used is in [`law/ca17602-c-f.txt`](law/ca17602-c-f.txt). None of these rules mention agents acting for the consumer.

## Panel

160 US consumer subscriptions in 14 categories (video, audio, wellness apps, news, software, dating, gaming, fitness and gyms, food and delivery memberships, retail memberships and boxes, education, services, telecom, home security). The list is in [`data/panel.csv`](data/panel.csv). It was chosen by hand for reach and for the categories regulators and consumer groups name most often in cancellation complaints. It is not a random sample, so results describe these services, not all US subscriptions.

## Method

**Help article.** For each service, the official "how to cancel" article on the service's own domain ([`data/help-urls.csv`](data/help-urls.csv)). Found from a hand-entered seed URL, else from archived URLs on the service's help host whose path mentions cancelling (Internet Archive CDX index). Read live with the honest user agent; if walled or rendered by script, the latest Internet Archive copy is read instead, and the run records which.

**Route coding** ([`study/classify.py`](study/classify.py)). Rule-based, no language models. Only sentences about cancelling, plus one sentence either side, are read. Each service gets one class:

| Class | Meaning |
|---|---|
| `online_selfserve` | The article gives an online route (account page, app or website) and does not say anyone must use another channel |
| `online_some` | Online for some subscribers, but the article says others must call, chat, write or visit (for example, members who joined in a club) |
| `contact_required` | No online route in the article; phone, chat, mail, email or in person only |
| `unclear` | No route found |

Subscriptions billed through Apple, Google, Roku, Amazon or a carrier must be cancelled with that company. That is recorded separately (`third_party`) and does not count as a contact requirement.

**Hand check.** Every service the rules do not code as online self-serve is read by hand against its article, as is a random sample of 25 that they do; no service is named before that. The hand class overrides the rule class ([`data/hand-check.csv`](data/hand-check.csv)). In edition 1, 70 services were read by hand and the random sample agreed with the rules in 25 of 25. Terms flagged as having an AI agent rule are also read by hand before they are named.

**Account page probe.** The first link in the article that points into the service's own account or cancellation pages (or `/account` if there is none) is fetched once, without signing in, with a declared research user agent. Recorded: final URL after redirects, whether it is a sign-in page, whether a bot challenge or block is served, and which bot management vendors (Akamai Bot Manager, HUMAN/PerimeterX, DataDome, Kasada, Imperva, Cloudflare Bot Management, AWS WAF) or CAPTCHA scripts (reCAPTCHA, hCaptcha, Cloudflare Turnstile, Arkose) the response loads, from cookies, headers and markup. A vendor's presence means the page can tell agents from people and stop them. It does not mean every agent is stopped.

**Rules.** robots.txt of the main site, tested for five user-triggered agent tokens (ChatGPT-User, Claude-User, Perplexity-User, Google-Agent, Amazon-Agent) on the account path. Some agent makers say user-triggered fetches need not follow robots.txt; the result is reported as the site's stated wish, not as a technical block. Terms of use are found from the home page and coded with the same rules as [Agent Terms Watch](https://github.com/frostyhand/agent-terms-watch) (vendored in `study/terms_rules.py`).

**Signposts.** `GET /.well-known/change-password` on the main site, counted as supported if it redirects to an account, sign-in or password page. schema.org `CancelAction` in JSON-LD on the help article or home page.

**Vantage point.** Run from GitHub's US-hosted runners (`.github/workflows/us-run.yml`). Each shard checks its location first and stops if it is not in the US. Development runs from outside the US are not reported.

## Security

Cancelling is an account action, so the study is also a test of how agents are trusted with accounts. Today an agent can only cancel the way a person does: sign in with the person's password, then click through pages built to tell bots from people. Holding the password lets the agent do far more than cancel. The report proposes a narrower path. The site publishes where its cancel page is (`CancelAction`, or a well-known URL like the password one). The agent asks the person to confirm and to sign in themselves, with a passkey or a one-time code. The cancel grant covers that one subscription and nothing else, and the site sends its confirmation to the person, not only to the agent. California already allows the authentication step (§ 17602(d)(3)); the proposal keeps it and takes the password out of the agent's hands.

## What is not measured

Nothing here signs in, starts a cancellation or submits a form, so the study does not test whether an agent could finish a cancellation, how many screens or save offers it would face, or whether a service honours the request. Help articles can lag the product. Articles behind a sign-in or a script-only help centre are read from the archive or marked not measured. Gyms and telecom firms often set terms per location or market; the article is the national one. A legal judgement needs facts this method cannot see (how a given customer signed up, and in which state), so results are described as what the article says, never as a violation.

## Outputs

* `results/<run>/classified.csv`: one row per service, with quoted evidence.
* `results/<run>/summary.md`: headline numbers.
* `data/hand-check.csv`: hand classes and notes.

Help article text and terms are not republished; each row links to the service's own page.

Code: Apache 2.0. Data: CC BY 4.0.
