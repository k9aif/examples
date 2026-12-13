#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""Draw the sample AWS production deployment of this example as an SVG.

    python3 webui/diagrams/make_aws_diagram.py      # writes webui/diagrams/docling-granite-aws.svg

Facts come from production-design.md and config/router.yaml (route and topic names). The same picture as Mermaid,
to download and customize, is webui/diagrams/docling-granite-aws.mmd; change both together. The page serves both
at diagrams/<name> (webui/app.py).
"""
import base64
from pathlib import Path
from xml.sax.saxutils import escape

ICONS = Path(__file__).with_name("aws-icons")   # official AWS Architecture Icons (aws-icons/README.md)


def icon_href(name):
    return "data:image/png;base64," + base64.b64encode((ICONS / f"{name}.png").read_bytes()).decode()

W, H = 1440, 745
INK, SUB, LINE = "#1d2330", "#5b6475", "#475569"
C = {"net": "#8C4FFF", "compute": "#ED7100", "storage": "#7AA116", "db": "#3B48CC", "sec": "#DD344C",
     "mgmt": "#01A88D", "k9x": "#2f55a4", "user": "#5b6475"}
out = []


def group(x, y, w, h, label, fill="#ffffff", stroke="#c3cad6", dash=None, label_color=SUB, icon=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}"{d}/>')
    tx = x + 12
    if icon:
        out.append(f'<image x="{x + 8}" y="{y + 6}" width="20" height="20" href="{icon_href(icon)}"/>')
        tx = x + 34
    out.append(f'<text x="{tx}" y="{y + 20}" font-size="12" font-weight="700" fill="{label_color}">{escape(label)}</text>')


def box(x, y, w, h, title, lines=(), kind="compute", glyph="", under=False, icon=None):
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="#94a3b8"/>')
    if icon:                                    # an AWS service: its official icon
        out.append(f'<image x="{x + 9}" y="{y + 8}" width="25" height="25" href="{icon_href(icon)}"/>')
    else:                                       # a K9X part: the K9X tile
        out.append(f'<rect x="{x + 10}" y="{y + 10}" width="22" height="22" rx="4" fill="{C[kind]}"/>')
        out.append(f'<text x="{x + 21}" y="{y + 25}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">{escape(glyph)}</text>')
    out.append(f'<text x="{x + 40}" y="{y + 25}" font-size="12.5" font-weight="700" fill="{INK}">{escape(title)}</text>')
    for i, ln in enumerate(lines):
        lx = x + 10 if under else x + 40
        out.append(f'<text x="{lx}" y="{y + 46 + 14 * i if under else y + 42 + 14 * i}" font-size="10.5" fill="{SUB}">{escape(ln)}</text>')


def arrow(d, color=LINE, dashed=False, both=False):
    da = ' stroke-dasharray="5 4"' if dashed else ""
    ms = ' marker-start="url(#as)"' if both else ""
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5"{da}{ms} marker-end="url(#ae)"/>')


def label(x, y, text, anchor="start"):
    out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="10.5" fill="{SUB}">{escape(text)}</text>')


# ── groups ────────────────────────────────────────────────────────────────────────────────────────────────────
group(20, 90, 175, 250, "Users and identity", fill="#fbfcfd", dash="5 4")
group(210, 90, 190, 250, "AWS edge (global)", fill="#fbfcfd", dash="5 4")
group(420, 40, 1000, 680, "AWS account · one region", fill="#fcfcfd", dash="6 5")
group(565, 75, 840, 630, "Amazon VPC · multi-AZ", fill="#ffffff", stroke="#8C4FFF", label_color="#6b3fd4", icon="VirtualPrivateCloud")
group(580, 105, 520, 80, "Public subnets", fill="#eef6fd", stroke="#9cc3e6")
group(580, 200, 810, 495, "Private subnets", fill="#f2f5fc", stroke="#a9b8dc")
group(430, 200, 125, 495, "Regional services", fill="#fbfcfd", stroke="#d5dae3")
group(1120, 225, 255, 455, "Amazon EKS · private nodes", fill="#fff8f0", stroke="#f0b37e", label_color="#b25400", icon="ElasticKubernetesService")
group(1132, 255, 231, 105, "CPU node group", fill="#ffffff", stroke="#d5dae3")
group(1132, 375, 231, 290, "GPU node group · NVIDIA L4 (g6)", fill="#fffbea", stroke="#e8c96b", label_color="#8a6a00")
group(860, 385, 230, 175, "Amazon MSK (Kafka)", fill="#f6f2ff", stroke="#b9a3f5", label_color="#6b3fd4", icon="ManagedStreamingforApacheKafka")

# ── boxes ─────────────────────────────────────────────────────────────────────────────────────────────────────
box(32, 133, 150, 50, "Users", ["signed in"], icon="Users")
box(32, 250, 150, 66, "Identity provider", ["Amazon Cognito, or", "your own OIDC"], icon="Cognito")
box(222, 133, 166, 50, "Amazon Route 53", ["DNS"], icon="Route53")
box(222, 232, 166, 82, "CloudFront + WAF", ["AWS WAF: rate limits,", "bot control, size limits;", "custom origin header"], icon="CloudFront")
box(700, 125, 220, 50, "Application Load Balancer", ["across availability zones"], icon="ElasticLoadBalancing")
box(600, 230, 230, 56, "Web / API · ECS Fargate", ["2+ tasks across AZs"], icon="Fargate")
box(600, 325, 230, 86, "Router · K9EventRouter", ["in the web tasks; admit() signs", "the identity; router.yaml:", "on → MSK, off → direct call"], "k9x", "K9")
box(860, 230, 230, 118, "Orchestrator workers", ["ECS Fargate", "IntakeOrchestrator,", "EmbeddingOrchestrator: squads", "and agents unchanged; k9x Shield", "on every agent; scale on lag"], icon="Fargate")
box(872, 410, 172, 76, "Domain topics", ["docling.intake", "docling.packet.index", "docling.pages.find"], icon="ManagedStreamingforApacheKafka")
box(872, 494, 172, 56, "HIL topics", ["hil.requests.<queue>", "hil.replies.*"], icon="ManagedStreamingforApacheKafka")
box(860, 600, 230, 56, "K9X HIL", ["review tasks (k9x.hil.task/v1)"], "k9x", "HIL")
box(600, 505, 230, 56, "ElastiCache Redis", ["sessions; results with a TTL"], icon="ElastiCache")
box(600, 600, 230, 70, "Amazon RDS PostgreSQL", ["hil_pending: paused flows;", "orchestrators write, Router reads"], icon="RDS")
box(1144, 283, 207, 60, "Docling Serve", ["CPU pods: layout, pages"], icon="Containers")
box(1144, 405, 207, 52, "Granite Docling V2 2B", ["vLLM"], icon="Containers")
box(1144, 467, 207, 52, "Granite Vision 5.0 4B", ["vLLM, OpenAI-compatible"], icon="Containers")
box(1144, 529, 207, 52, "Granite Guardian", ["vLLM; fail closed"], icon="Containers")
box(1144, 591, 207, 52, "Granite Embedding 748M", ["own GPU pods; page search"], icon="Containers")
box(440, 230, 105, 100, "S3", ["SSE-KMS; uploads,", "1-day lifecycle;", "VPC endpoint"], under=True, icon="SimpleStorageService")
box(440, 345, 105, 86, "Secrets", ["Secrets Manager:", "API keys, model", "credentials"], under=True, icon="SecretsManager")
box(440, 446, 105, 86, "Monitoring", ["CloudWatch and", "OpenTelemetry", "traces per job"], under=True, icon="CloudWatch")

# ── connectors: elbows, each stopping just short of the box it enters ─────────────────────────────────────────
arrow("M182,158 H218")                                    # Users → Route 53
label(200, 151, "DNS", "middle")
arrow("M107,183 V246")                                    # Users → identity provider
label(114, 222, "sign in (OIDC)")
arrow("M200,170 V273 H218")                               # Users → CloudFront (HTTPS)
out[-1] = out[-1].replace('d="M200,170', 'd="M182,170 H200')
label(204, 222, "HTTPS")
arrow("M388,250 H408 V24 H810 V121")                     # CloudFront → ALB, above the account border
label(610, 18, "to the origin", "middle")
arrow("M760,175 V226")                                    # ALB → Web
arrow("M715,286 V321")                                    # Web → Router
label(722, 308, "call · admit()")
arrow("M600,258 H549")                                    # Web → S3 (upload)
label(574, 251, "upload", "middle")
arrow("M830,395 H846 V443 H868")                          # Router → domain topics (messaging: on)
arrow("M830,345 H846 V289 H856", dashed=True)             # Router → orchestrator (messaging: off)
arrow("M958,410 V352")                                    # domain topics → orchestrator (consume)
label(964, 375, "consume")
arrow("M1070,348 V522 H1048")                             # orchestrator → hil.requests (RequiresHIL)
arrow("M940,550 V596")                                    # hil.requests → K9X HIL
label(934, 578, "task", "end")
arrow("M1010,600 V554")                                   # K9X HIL → hil.replies
label(1016, 578, "decision")
arrow("M872,532 H852 V475 H760 V415")                     # hil.replies → Router: resumes the flow
label(806, 469, "resumes the flow", "middle")
arrow("M600,272 H590 V533 H596")                          # Web → Redis (sessions)
arrow("M1090,300 H1112 V313 H1140")                       # orchestrator → Docling Serve
arrow("M1340,343 V401")                                   # Docling Serve → Granite Docling
arrow("M1090,325 H1106 V493 H1140")                       # orchestrator → Vision
arrow("M1106,493 V555 H1140")                             # → Guardian
arrow("M1106,555 V617 H1140")                             # → Embedding

defs = ('<defs><marker id="ae" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker>'
        '<marker id="as" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M10,0 L0,5 L10,10 z" fill="{LINE}"/></marker></defs>')
legend = (f'<text x="20" y="738" font-size="10.5" fill="{SUB}">Solid: messaging on (production). Dashed: messaging off, '
          'one process (the demo). A proposal for review, not a deployed system. Source: production-design.md. '
          'AWS icons: AWS Architecture Icons.</text>')
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
       'aria-label="Sample AWS production deployment of the Docling and Granite example" '
       'font-family="Inter, -apple-system, Arial, sans-serif">'
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>{defs}' + "".join(out) + legend + "</svg>\n")
Path(__file__).with_name("docling-granite-aws.svg").write_text(svg, encoding="utf-8")
print("wrote docling-granite-aws.svg")
