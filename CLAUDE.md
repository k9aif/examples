# CLAUDE.md (k9-aif-examples)

Guidance for building and documenting examples in this repo. Each example is an application built on K9-AIF;
the framework's rules (`../k9-aif-framework/CLAUDE.md`, `CAPABILITIES.md`, `SKILLS.md`) apply first. This file adds
the standards every example's code and page follow. The reference example is `docling-granite/`.

## Architecture

- **Every request enters through a Router.** Router → Orchestrator → Squad → Agent, always. In one process use
  `K9EventRouter` with a `router.yaml` and `messaging: off` (k9-aif 1.38.0); with separate services, `messaging: on`,
  and every route needs a topic (k9-aif 1.39.0 refuses to start without one; `k9aif inspect` K9-RTR-001). Wire the
  Router in its own module, `router.py` (reference: `docling-granite/intake/router.py`). Framework Developer Guide 7.3.
  Nothing calls an orchestrator, squad or model service directly from a web handler or at start-up.
- **Every model call is made by an agent** in a squad, so governance (k9x Shield, then a guardian model) screens its
  input and output by construction. That includes indexing and any start-up work.
- **Run `k9aif inspect <example>` before every push** and fix what it reports (or record why a finding stands).

## The Agent Catalog (required on every example's page)

Every example documents its agents in an **Agent Catalog**: one table, one row per agent, on the example's
Architecture tab (or its README when there is no page). It is the agent equivalent of a use-case model's Actor
Catalog, and the same term the industry uses for a registry of agents.

| Column | What goes in it |
|---|---|
| Agent | the class name, e.g. `ExtractAgent` |
| Squad | the squad YAML id it runs in |
| What it does | one line, the agent's job (verbs: reads, extracts, transcribes, ranks, indexes) |
| Model | the model it calls, or "no model" |
| Runs when | every request, or its squad step's `when:` condition in plain words |
| Extends | the K9-AIF class it extends (`BaseAgent`, `DoclingParser`, ...) |

- Introduce it with one sentence: how many agents, in how many squads, and that each extends a K9-AIF agent class, so
  governance screens its input and output without the agent doing anything.
- Give it an anchor (`id="agent-catalog"`) and link to it from the page's workflow summary.
- Keep it in step with the squad YAML: a new or removed agent updates the catalog in the same commit.

## Writing the page

- **Define house terms once**, at the first place a reader lands (e.g. "PowerAI, the host: an NVIDIA RTX 5090
  workstation"), then use the plain term. Never publish hostnames or internal IPs.
- **Show the real order** of the flow (what reads, what screens, what acts), in words and, where it helps, a small
  boxed flow.
- **Every number is measured or labelled as an estimate**, with its source; model facts cite the model card.
- **Known answers (ground truth) belong to the example's own sample dataset** and to non-prod testing; say so, and
  say what production does without them.
- **Diagrams:** elbow connectors that stop just short of each box, one colour per agent and its model, labels never
  on a box or another label; render and look before committing.
- **Close the Architecture tab with a box** linking the example's blog post(s) and its code.
