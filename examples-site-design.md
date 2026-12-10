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
| `examples.k9x.ai/` | the OpenAI Agents SDK example, the default (today's openai.k9x.ai, unchanged) | `k9x_openai_bedrock/openai/` |
| `examples.k9x.ai/invoices/` | poisoned invoices: the lethal trifecta demo | `poisoned_invoices/` (new) |
| `openai.k9x.ai/*` | keeps working (same container); later, optionally, 301 to `examples.k9x.ai/*`, path kept | tunnel / redirect rule |

`openai.k9x.ai` must keep working: the advanced video (youtu.be/4UJ4-Gyn_qY), the blog and K9X HIL
cases already link to it. Same mechanism as patterns.k9x.ai → k9x.ai/patterns.html.

## Routing

One Cloudflare tunnel hostname, path rules in the tunnel's ingress, one container per example:

| Path rule | Target |
|---|---|
| `^/invoices(/.*)?$` | `localhost:8122` |
| everything else | `localhost:8121`, the OpenAI example (the default) |

It is the tunnel that serves openai.k9x.ai today, with `examples.k9x.ai` **added** as a hostname, not
renamed from it, so every existing openai.k9x.ai link (video, blog, K9X HIL cases) keeps working.

| When | Cloudflare change |
|---|---|
| Now (optional) | add `examples.k9x.ai` → `localhost:8121`; nothing breaks |
| Done 2026-12-02 | `examples.k9x.ai` added; `/invoices` → 8122 above the default → 8121 |
| Later, optional | redirect rule `openai.k9x.ai/*` → `examples.k9x.ai/*`; keep the proxied DNS record |

The OpenAI example owns the root, so it needs no `BASE_PATH` and no migration. The cost: its paths
share one namespace with every other example's prefix. A new example's prefix must not be one of the
OpenAI app's paths: `/static`, `/api`, `/app`, `/ap`, `/login`, `/logout`, `/patterns`, `/guardrails`,
`/health`.

Separate containers, not one app: the invoice demo needs Docling Serve and vLLM, the OpenAI one
doesn't, and a crash or a rebuild of one must not take the other down.

The tunnel doesn't strip the prefix, so every example except the default serves under its own path:

- One setting per app, `BASE_PATH` (empty locally, `/invoices` in the container). The app mounts itself
  under it (`outer.mount(BASE_PATH, app)`), so `./run.sh` on a laptop still serves at `/`.
- Pages use relative URLs, or take the base from one `<base href>` the server fills in, so the same
  pages work at `/` locally and under the prefix in the container.
- The sign-in cookie is set with `path=BASE_PATH` and a name of its own (the OpenAI example's cookie
  has path `/`, so it reaches every prefix), so examples never share or overwrite each other's sessions.

## No landing page

The catalog of examples is https://k9x.ai/examples (`doit/examples.html`): every example, live and
code-only, in the site's own style. examples.k9x.ai has no page of its own: its root is the OpenAI
example, the default. Each live example gets a card in the catalog linking to its path.

Add the host to the k9x dashboard (`apps.yaml`) and the ecosystem catalog, as every hosted service is.

## A landing page, OpenAI under `/openai` (agreed 2026-12-09; BUILT 2026-12-10)

Replaces "No landing page" and "the OpenAI example owns the root". Done 2026-12-10: openai.k9x.ai was removed
from the tunnel (Ravi), so the OpenAI app moved under `/openai` (`BASE_PATH`, `webui/app.py`) and the root is the
landing page (`landing/`, port 8124). Tunnel routes, in this order:

| Route on examples.k9x.ai | Service |
|---|---|
| `^/openai(/.*)?$` | `localhost:8121` (OpenAI example, `BASE_PATH=/openai`) |
| `^/invoices(/.*)?$` | `localhost:8122` (when built) |
| `^/docling-granite(/.*)?$` | `localhost:8123` (when built) |
| everything else | `localhost:8124` (landing page; 8120 is taken on PowerAI) |

Old openai.k9x.ai links (video, blog, K9X HIL tasks): a proxied DNS record for `openai` plus a Cloudflare
Redirect Rule `openai.k9x.ai/*` → `https://examples.k9x.ai/openai/${1}` (301, path kept).

| URL | Serves |
|---|---|
| `examples.k9x.ai/` | landing page: the example families, each with its examples and live status |
| `/openai/...` | OpenAI Agents SDK examples (today's root app, with `BASE_PATH=/openai`) |
| `/claude/...` | Claude Agent SDK examples |
| `/docling-granite/...` | IBM Granite document models (`docling/design.md`), plus `/claims` |
| `/process-studio/...` | Process Studio examples |

What moving the OpenAI app costs (to do in one change):

- `BASE_PATH=/openai`, its own cookie path, pages with relative URLs, as every other example.
- `openai.k9x.ai/*` → `examples.k9x.ai/openai/*` redirect rule, path kept: the video, the blog and K9X HIL
  cases link to openai.k9x.ai, including `/ap`. Check the links stored in existing HIL tasks.
- Tunnel: `^/openai(/.*)?$` → 8121 above the landing page's rule; the root goes to the landing page.
- The reserved-path list above stops mattering: every example has its own prefix.
- k9x.ai/examples links and the dashboard entry updated.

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
2. `BASE_PATH` in it, container, tunnel rule; `examples.k9x.ai/invoices/` live; a card for it in https://k9x.ai/examples.
3. Card in https://k9x.ai/examples, dashboard entry, blog post links to `examples.k9x.ai/invoices/`.
4. Later, optional: openai.k9x.ai → examples.k9x.ai redirect.

## Open questions

1. Port for the invoices container: 8122 (next after openai 8121; confirm free on PowerAI).
2. Does `/invoices` need a sign-in, like the OpenAI example's AP page, or is a per-visitor cap enough?
3. Bedrock: when it's built, `/bedrock` under the same host, or part of `/openai`'s page?
