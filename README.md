# Cancel Check

Can your AI agent cancel your subscriptions? Cancel Check reads what 160 big US subscription services publish about cancelling, and what an AI agent meets when it tries to reach their cancellation pages.

For each service it records:

1. **Route.** Does the official help article let you cancel online, or does it send you to a phone line, a chat, a letter or the front desk?
2. **Wall.** Does the account page the article links to send an agent to a sign-in page, serve a bot challenge, or load bot management and CAPTCHA scripts?
3. **Rules.** Do robots.txt or the terms of use forbid AI agents on those pages?
4. **Signposts.** Is there anything machine-readable that tells an agent where to cancel?

No language models are used, nothing signs in, and nothing is submitted. Every service is checked by hand before it is named.

* Protocol: [PROTOCOL.md](PROTOCOL.md)
* First results, 22 Nov 2026: [reports/2026-11-22.md](reports/2026-11-22.md)
* December update, 15 Dec 2026: [reports/2026-12-15.md](reports/2026-12-15.md)
* Proposal for a safe cancel path for agents: [docs/proposal.md](docs/proposal.md)

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python study/fetch.py --out results/local
.venv/bin/python study/classify.py results/local data/hand-check.csv
.venv/bin/python study/summarise.py results/local
```

Reported numbers come from a US network: `gh workflow run us-run.yml`.

Code: Apache 2.0. Data: CC BY 4.0.

## Author

Tejaswi Naidu, RankSaga Ltd.
