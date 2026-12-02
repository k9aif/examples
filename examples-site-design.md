# examples.k9x.ai: one host for every runnable example

Status: design for review (2026-12-02). Nothing built yet.

## Why

Each runnable example has had its own subdomain (openai.k9x.ai). That doesn't scale: one tunnel route,
one DNS record and one dashboard entry per demo. The rule from now on:

| Kind | Where | Examples |
|---|---|---|
| Product: something people use | its own subdomain | studio, hil, satan, streams, repo, das |
| Example: something people read and try | a path under examples.k9x.ai | `/openai`, `/invoices` |

The host maps one-to-one onto this repo: one folder per example, one path per folder.

## URL layout

| URL | Serves | Folder |
|---|---|---|
| `examples.k9x.ai/` | landing page, one card per example | `site/` (new) |
| `examples.k9x.ai/openai/` | the OpenAI Agents SDK example (today's openai.k9x.ai) | `k9x_openai_bedrock/openai/` |
| `examples.k9x.ai/invoices/` | poisoned invoices: the lethal trifecta demo | `poisoned_invoices/` (new) |
| `openai.k9x.ai/*` | 301 to `examples.k9x.ai/openai/*`, path kept | Cloudflare redirect rule |

`openai.k9x.ai` must keep working: the advanced video (youtu.be/4UJ4-Gyn_qY), the blog and K9X HIL
cases already link to it. Same mechanism as patterns.k9x.ai → k9x.ai/patterns.html.

## Routing

One Cloudflare tunnel hostname, path rules in the tunnel's ingress, one container per example:

| Path rule | Target |
|---|---|
| `^/openai(/.*)?$` | `localhost:8121` (existing container) |
| `^/invoices(/.*)?$` | `localhost:8122` |
| catch-all | landing container |

It is the tunnel that serves openai.k9x.ai today, with `examples.k9x.ai` **added** as a hostname, not
renamed from it: the redirect rule for openai.k9x.ai needs that hostname to keep a proxied DNS record,
and a rename before `BASE_PATH` would move the OpenAI pages to `/` first and to `/openai` later.

| When | Cloudflare change |
|---|---|
| Now (optional) | add `examples.k9x.ai` → `localhost:8121`; nothing breaks |
| After `BASE_PATH` | the path rules above |
| Then | redirect rule `openai.k9x.ai/*` → `examples.k9x.ai/openai/*`; keep the proxied DNS record |

Separate containers, not one app: the invoice demo needs Docling Serve and vLLM, the OpenAI one
doesn't, and a crash or a rebuild of one must not take the other down.

The tunnel doesn't strip the prefix, so each app serves under its own path:

- One setting per app, `BASE_PATH` (empty locally, `/openai` in the container). The app mounts itself
  under it (`outer.mount(BASE_PATH, app)`), so `./run.sh` on a laptop still serves at `/`.
- Pages stop using absolute URLs. The OpenAI example has about 60 (`href="/..."`, `src="/static/..."`,
  `fetch("/api/...")`) across `webui/static/*.html`. They become relative, or take the base from one
  `<base href>` the server fills in. This is the only real migration work.
- The sign-in cookie is set with `path=BASE_PATH`, so examples never share or overwrite each other's
  sessions.
- Check after the move: every page, the AP run, the HIL hand-off and the resume link from K9X HIL,
  and the old openai.k9x.ai URLs through the redirect.

## Landing page

`examples.k9x.ai/` becomes the home of every example, replacing the OpenAI pages served there for now.
Driven by `site/examples.yaml` (title, one line, path, blog post, framework features used), cards in the
file's order: the OpenAI Agents SDK example first, then poisoned invoices, then each new one.

Each card shows whether the example is live right now, from its own `/health`, checked by the landing
server and cached for a minute (not one request per visitor). A card for an example that is down stays
listed and says so; one not yet deployed says "coming".
Follows the k9x.ai landing standard and palette: hero, cards, how it works, sign-in where an example
has one. No per-example vendor framing on the landing: the openai.k9x.ai audience arrives through the
redirect straight at `/openai/` and never has to read past K9X names to get there.

Add the host to the k9x dashboard (`apps.yaml`) and the ecosystem catalog, as every hosted service is.

## First new example: poisoned invoices (`/invoices`)

The demo behind the blog post *Breaking the lethal trifecta: poisoned invoices* (draft, k9-aif-blogs).
The post is the spec; this is the build list.

| Piece | Built from | Notes |
|---|---|---|
| ParseAgent | `DoclingParser` → Docling Serve | Granite Docling V2 |
| ExtractAgent | `llm_invoke` → Granite Vision 5.0 on vLLM (PowerAI) | output validated against the invoice schema |
| VendorCheckAgent | MCP vendor server, read only, over a fictional vendor table (SQLite) | three outcomes: match, bank mismatch, unknown vendor |
| Rules | `K9RulesAgent` → `GoRulesAdapter` | limit, duplicate, recently changed bank account |
| HIL | `BaseHILOrchestrator` → K9X HIL | unknown vendor (onboard or not, never "pay"), limit, duplicate, recent bank change |
| Vendor notice | `BaseApiAdapter`, fixed template | to the email on record; no bank details, no link; in the demo it lands in a mail sink shown on the page, never a real inbox |
| Payment | `BaseApiAdapter` | pays the account on record; in the demo a ledger table, no real money |
| Attack set | the post's table of poisoned documents | results from real runs go back into the post's tables |

Public use on a shared GPU (the PowerAI card is also DAS's grading slot):

- One run at a time, queued, with a per-visitor cap, as DAS does.
- When the GPU is busy or off, the page offers recorded runs (real outputs saved from earlier runs,
  labelled as recorded), so the demo never just fails.
- Uploads off at first: visitors pick from the prepared invoices. Accepting arbitrary uploads is a
  later decision.

Fictional vendors and people only.

## Order of work

1. `poisoned_invoices/` runs locally end to end, at `/`.
2. `BASE_PATH` in it, container, tunnel rule; `examples.k9x.ai/invoices/` live with a minimal landing.
3. `BASE_PATH` in the OpenAI example; check every page under `/openai/`.
4. Redirect rule for openai.k9x.ai; check the old links (video, blog, HIL cases).
5. Full landing page, dashboard entry, blog links updated to the new URLs.

## Open questions

1. Port for the invoices container: 8122 (next after openai 8121; confirm free on PowerAI).
2. Does `/invoices` need a sign-in, like the OpenAI example's AP page, or is a per-visitor cap enough?
3. Bedrock: when it's built, `/bedrock` under the same host, or part of `/openai`'s page?
