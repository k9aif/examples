# Documents example: IBM Granite document models on a Mac mini

Status: design for review (2026-12-09). Nothing built yet.

A visitor picks a prepared document (an invoice, a generic business form, a scanned copy, or a poisoned invoice) and sees three IBM Granite models read it, each result checked against the document's answer key.
The models run on a Mac mini M4 Pro (24 GB) at home. The example app runs in a Podman container on
PowerAI, like the other examples, and calls the Mac over the LAN by its fixed address. PowerAI keeps the
tunnel, containers and dashboard; the Mac only serves models and is never on the internet.

## Three demos, one sample library, one set of models (agreed 2026-12-09)

| Address | Demo | Shows |
|---|---|---|
| `examples.k9x.ai/docling-granite` | **this example**: the Granite showcase; pick a form, invoice or scan, see the three models read it, scorecard against the answer key | what the Granite document models do |
| `examples.k9x.ai/ap` (today's `/ap`; `/openai/ap` after the landing-page change in `examples-site-design.md`) | invoice processing: a ParseAgent (`DoclingParser` → Granite Docling) added at the front of squad `ap_invoice`, only when `DOCLING_URL` is set; otherwise `/ap` is unchanged | Granite and OpenAI agents in one governed squad |

Paths, not subdomains (`examples-site-design.md`: an example is a path). The showcase path names the
models (`/docling-granite`, Ravi 2026-12-09): under k9x.ai's own examples host it describes the content
rather than posing as Docling's or IBM's site; the page title and credit line say "IBM Granite models
(Apache-2.0)" and link to the Docling project. The showcase
links to `/ap` for the full invoice flow. Every demo is downloadable and runs on the user's own
models through `.env` (any OpenAI-compatible server that takes images; their own Docling Serve).

Open: whether `/invoices` (the poisoned-invoices design) folds into `/ap` as its attack set.

## Where it lives

`examples.k9x.ai/docling-granite/`. `/docling-granite` is not one of the OpenAI example's reserved paths. Tunnel rule
`^/docling-granite(/.*)?$` → `localhost:8123` (next after invoices 8122). `BASE_PATH=/docling-granite` in the
container, empty locally. Folder `docling/` to be renamed `docling-granite/` when the app is built.

## The three models

| Model | Job in the demo | Served by | Port | Peak memory (M1 Pro, measured) |
|---|---|---|---|---|
| Granite Docling V2 500M | page → Markdown and tables | Docling Serve, `vlm` pipeline | 5002 | 5.3 GB |
| Granite Vision 5.0 4B (6-bit MLX) | page image → fields as JSON (IBM's KVP prompt) | `scripts/vllm/mac/serve.py` | 11435 | 5.6 GB |
| Granite Embedding 748M Vision R2 | search across the sample pages | to be served (mlx-vlm `granite_embedding_vision`) | 11436 | not measured |

About 13 GB together, inside the Mac's ~16 GB default GPU limit. Model ports listen on the LAN only and
have no API key: never on the Cloudflare tunnel. Only the example app (8123) is.

## Built on K9-AIF (nothing new in the framework)

| Step | ABB / OOB | Config |
|---|---|---|
| Parse | `DoclingParser`, `pipeline: vlm` (1.37.0) | `retrieval.docling.endpoint` → `DOCLING_URL` |
| Extract | agent calling `llm_invoke` with page images; `OpenAILLM` with `base_url`, model marked `vision` (1.37.0) | `GRANITE_VISION_URL`, `GRANITE_VISION_MODEL` |
| Check | `K9JsonOutputFilter` (schema), then a field-by-field compare with the answer key | |
| Search | `K9Retriever` over the embedded pages | `GRANITE_EMBED_URL` (later) |

One squad: parse → extract → check, with context enrichment between the steps.

## Sample library (the core of the demo)

Every document is generated from data written first, and the data is saved next to it as the answer key
(`<name>.truth.json`). The page then shows a scorecard per document: field, expected, Granite's answer,
right or wrong, and what the check caught (Granite Vision's known habit: filling a missing field, such as
the buyer, from a nearby name instead of returning null).

| Set | Source | First batch |
|---|---|---|
| Business forms (purchase order, vendor onboarding, expense claim) | HTML templates, fictional companies | later |
| Invoices | HTML templates (several layouts, multi-page, discounts, currencies) → PDF | 10 |
| Scanned variants | the above rendered to images: rotation, blur, fade, phone-photo look, handwriting font | 1 per document |

No VA or other government benefit forms (Ravi, 2026-12-10): his IBM work is the VBA project, which processes
VA Form 21-4142/4142a; k9x stays clear of client domains. Invoices and generic business forms only.

Poisoned documents stay in `/invoices` (the lethal trifecta demo); this example links to it rather than
repeating it.

## Public use

- Prepared documents only at first; no uploads.
- One run at a time, queued, per-visitor cap (`RATE_PER_MIN`).
- When the Mac is off or busy, the page shows recorded runs, labelled as recorded.
- Credit line: "IBM Granite models (Apache-2.0)". The example is k9x.ai's own, not an IBM page.

## Order of work

1. Sample generator: `samples/generate.py` writes forms, invoices, scanned variants and truth files.
2. App runs locally against the Mac's ports, at `/`.
3. `BASE_PATH`, container, tunnel rule, card in k9x.ai/examples, dashboard (`apps.yaml`) entry.
4. Embedding search once the 748M model is served.

## Open questions

1. Sign-in, or a per-visitor cap only?
2. `/invoices` folded into `/ap`?

Decided: the app runs in a Podman container on PowerAI and calls the Mac's model ports over the LAN
(2026-12-09).
