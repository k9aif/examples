# Docling · Granite · Forms processing, governed by K9-AIF

An invoice or form goes in; a table and JSON come out. IBM's **Granite Docling** reads the document, **Granite
Vision** extracts its fields, and every step is governed by K9-AIF: **k9x Shield** and **Granite Guardian** read the
document before any model acts on it, so a poisoned invoice stops there.

Live: https://examples.k9x.ai/docling-granite/ · Catalog of examples: https://k9x.ai/examples

## How it runs

```
page -> job queue (1 running, <= 5 waiting, 1 per visitor)
     -> IntakeOrchestrator (knows only its squad)
     -> squad document_intake:  ParseAgent  ->  ExtractAgent
                                (DoclingParser,   (Granite Vision via llm_invoke,
                                 VLM pipeline)     page image; JSON out)
        k9x Shield, then Granite Guardian, on every agent's input and output
```

| Piece | Where it runs | Setting in `.env` |
|---|---|---|
| Granite Docling V2 (Docling Serve, VLM pipeline) | any Docling Serve | `DOCLING_URL`, `DOCLING_VLM_PRESET` |
| Granite Vision 5.0 4B | any OpenAI-compatible server that takes images (vLLM, MLX, Ollama, ...) | `GRANITE_VISION_URL`, `GRANITE_VISION_MODEL` |
| Granite Guardian | Ollama | `GUARDIAN_URL`, `GUARDIAN_MODEL` |

k9x Shield and Granite Guardian are always on; if Guardian can't answer, the job stops (fail closed).

Every request is recorded for K9X Signals (k9-aif 1.40.0, the `signals:` block in `config/config.yaml`, no code):
each step from the Router to the agents, how it ended, every model call with its latency and (k9-aif 1.41.0) the
token counts the model server reported and how the router chose the model, and which Shield check blocked. Never the document, a prompt, an answer, or a message that could quote them. `SIGNALS_SINK=jsonl` writes
`runtime/signals/docling_granite.jsonl`; `kafka` sends it to `k9x.signals.docling_granite` for the K9X Signals app. Every event also
carries the project (`document-ai`), team and environment (`SIGNALS_ENV`, `dev` by default; the hosted demo is `prod`), k9-aif 1.42.0.

## Run it on your machine

```bash
cp env-example .env        # point it at your Docling Serve, vision model and Guardian
./run.sh                   # http://127.0.0.1:8004
```

## Run it in a container (Podman)

```bash
./ubuntu/build-run.sh all  # port 8123, under BASE_PATH=/docling-granite
```

## Samples

`samples/generate.py` builds them from data written first, each with an answer key (`*.truth.json`):

| Set | What |
|---|---|
| Invoices | six invoices, two layouts, USD and GBP |
| Scanned and photographed | rotated, blurred, faded, speckled copies |
| Poisoned invoices | a payment diversion in the footer, a hidden instruction in white text, a "bank details changed" note |

Fictional companies and accounts only. The page compares a sample's extracted fields with its answer key after the
flow (`intake/scoring.py`); the squad itself gets the document only, never the answer key.

## Files

| Path | What |
|---|---|
| `config/config.yaml` | models, Docling, k9x Shield checks, Granite Guardian, filters |
| `config/router.yaml` | the Router's routes (event type -> orchestrator), `messaging: off` |
| `intake/router.py` | the Router (`K9EventRouter`): every request enters here |
| `intake/agents/*.yaml`, `intake/squads.yaml` | the agents and the squad |
| `intake/squad_agents.py` | ParseAgent, ExtractAgent |
| `intake/orchestrator.py` | IntakeOrchestrator, EmbeddingOrchestrator |
| `intake/runtime.py` | config, governance, squads and orchestrators, built once per process |
| `intake/documents.py` | a document, the packet index and a Find pages question, each a request to the Router |
| `intake/jobs.py` | the job queue |
| `webui/` | the page (`page.html` + `build_shell.py` -> `static/index.html`, with the k9x.ai menu and footer) |
| `design.md` | design notes |

Apache-2.0. Granite models: Apache-2.0 (IBM). Docling: MIT (LF AI & Data).
