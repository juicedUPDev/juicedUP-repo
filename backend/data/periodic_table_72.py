"""Canonical 72-Element Extended Ecosystem Capability Matrix & Reality-Modeling Engine.

Synchronized from Master Enterprise Google Doc (1YQBf7yaYsreN9zRJTMW1EyjthrfMfAa3cXGpSiXQolg)
and Carbon AI #6 Spec (S-Synthesis-710.PeriodicTableAIExplorer / BIB-710.PT72).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

GEMINI_ELEMENT_REACTORS: List[Dict[str, Any]] = [
    {
        "symbol": "H",
        "atomic_number": 1,
        "atomic_mass": "1.008",
        "name": "HYDROGEN AI v1.0",
        "short_name": "Hydrogen",
        "model_id": "gemini-4-hydrogen",
        "wing": "left",
        "color": "cyan",
        "role": "Alpha Core · Ultra-Fast Edge",
        "modality": "Text & Code",
        "latency_ms": 120,
        "context_tokens": "1M",
        "performance_tier": "Tier-1 SOTA Edge",
        "bound_elements": [1, 2, 3, 21, 50],
    },
    {
        "symbol": "Ti",
        "atomic_number": 22,
        "atomic_mass": "47.867",
        "name": "GEMINI TITANIUM 1.5",
        "short_name": "Gemini Titanium",
        "model_id": "gemini-4-titanium",
        "wing": "left",
        "color": "teal",
        "role": "Hardened Defense & Reasoning",
        "modality": "Text, Policy & Audit",
        "latency_ms": 480,
        "context_tokens": "1M",
        "performance_tier": "Tier-1 SOTA Defense",
        "bound_elements": [7, 12, 20, 25, 30],
    },
    {
        "symbol": "C",
        "atomic_number": 6,
        "atomic_mass": "12.011",
        "name": "CARBON AI v2.0",
        "short_name": "Carbon AI",
        "model_id": "gemini-4-carbon",
        "wing": "left",
        "color": "green",
        "role": "Tetravalent Graph Backbone · sp2/sp3/C60",
        "modality": "Full-Stack Multimodal",
        "latency_ms": 620,
        "context_tokens": "2M",
        "performance_tier": "Tier-1 SOTA Architect",
        "bound_elements": [4, 5, 6, 11, 18, 19, 42, 68],
    },
    {
        "symbol": "He",
        "atomic_number": 2,
        "atomic_mass": "4.003",
        "name": "GEMINI HELIUM 2.0",
        "short_name": "Gemini Helium",
        "model_id": "gemini-4-helium",
        "wing": "right",
        "color": "orange",
        "role": "Beta Agent · Ultra-Light Edge",
        "modality": "Fast Routing & Audio",
        "latency_ms": 85,
        "context_tokens": "512K",
        "performance_tier": "Tier-2 Ultra-Light",
        "bound_elements": [13, 32, 40, 45, 48, 49],
    },
    {
        "symbol": "Ne",
        "atomic_number": 10,
        "atomic_mass": "20.180",
        "name": "NEON AI v1.2",
        "short_name": "Neon AI",
        "model_id": "gemini-4-neon",
        "wing": "right",
        "color": "magenta",
        "role": "Gamma Vision · Multimodal & Deep Think",
        "modality": "Image, Video, Audio & CoT",
        "latency_ms": 940,
        "context_tokens": "2M",
        "performance_tier": "Tier-1 Deep Think",
        "bound_elements": [8, 14, 16, 17, 23, 31, 62],
    },
    {
        "symbol": "Ar",
        "atomic_number": 18,
        "atomic_mass": "39.948",
        "name": "ARGON AI v3.0",
        "short_name": "Argon AI",
        "model_id": "gemini-4-argon",
        "wing": "right",
        "color": "violet",
        "role": "Quantum MoE · Autonomous Swarm",
        "modality": "Multi-Agent & Tooling",
        "latency_ms": 710,
        "context_tokens": "2M",
        "performance_tier": "Tier-1 Autonomous MoE",
        "bound_elements": [9, 10, 15, 27, 28, 44, 65],
    },
]

REACTORS_BY_SYMBOL: Dict[str, Dict[str, Any]] = {
    r["symbol"]: r for r in GEMINI_ELEMENT_REACTORS
}

CARBON_ALLOTROPES: List[Dict[str, Any]] = [
    {
        "id": "DIAMOND_LOCKED",
        "hybridization": "sp3_tetrahedral",
        "label": "sp3 Diamond Locked",
        "alpha_phase": 1.0,
        "latency_factor": 1.15,
        "headroom_bps": 1800,
        "description": (
            "Maximum structural rigidity: enforces Pydantic v2 schemas, "
            "Zero-NaN guards, SHA-256 locks, and Triple-Lock gates."
        ),
    },
    {
        "id": "GRAPHENE_MESH",
        "hybridization": "sp2_hexagonal_sheet",
        "label": "sp2 Graphene Mesh",
        "alpha_phase": 0.45,
        "latency_factor": 0.72,
        "headroom_bps": 3600,
        "description": (
            "High-conductivity planar sheet: low-latency FastMCP sync, "
            "tri-layer mesh streaming, and interactive 3D CubeUI telemetry."
        ),
    },
    {
        "id": "FULLERENE_SANDBOX",
        "hybridization": "c60_closed_cage",
        "label": "C60 Fullerene Sandbox",
        "alpha_phase": 0.75,
        "latency_factor": 0.95,
        "headroom_bps": 2400,
        "description": (
            "Closed-cage containment: isolated dry-run staging for diffs, "
            "reality modeling, and synthetic user journeys."
        ),
    },
]

ALLOTROPES_BY_ID: Dict[str, Dict[str, Any]] = {a["id"]: a for a in CARBON_ALLOTROPES}

OMEGA_CORE_UNITS: List[Dict[str, str]] = [
    {
        "id": "/01_LOGIC/",
        "symbol": "Lg",
        "desc": "Deterministic routing tables & model gateways.",
    },
    {
        "id": "/02_ARCH/",
        "symbol": "Ar",
        "desc": "System blueprints & stack architectures.",
    },
    {
        "id": "/03_JUICE/",
        "symbol": "Jc",
        "desc": "Ingestion streams & raw card payloads.",
    },
    {
        "id": "/04_FRACTAL/",
        "symbol": "Fr",
        "desc": "Dynamic growth loops & recursive prompt assets.",
    },
    {
        "id": "/05_ENTROPY/",
        "symbol": "En",
        "desc": "Quarantine void & isolated error logs.",
    },
    {
        "id": "/06_SYNTHESIS/",
        "symbol": "Sn",
        "desc": "Harmonic fusion engine & final builds.",
    },
    {
        "id": "/07_ORCHESTRA/",
        "symbol": "Or",
        "desc": "Workspace Studio environments & FastMCP fabric.",
    },
    {
        "id": "/08_ANCHOR/",
        "symbol": "An",
        "desc": "Vault permanent cold storage & SHA-256 locks.",
    },
]

# Tuple format: (num, sym, name, category, call_num, omega_unit, family, level, hh050, desc, keywords)
_RAW_72_ELEMENTS: Tuple[
    Tuple[int, str, str, str, str, str, str, int, bool, str, Tuple[str, ...]], ...
] = (
    (
        1,
        "Pr",
        "Prompts Architecture",
        "Prompting & Context",
        "BASE.ECO-PRM-001",
        "/01_LOGIC/",
        "lang",
        1,
        False,
        "Zero-Trust XML schema structuring, parameterized snake_case variables with unit suffixes, and prompt hardening.",
        ("prompt", "xml", "template"),
    ),
    (
        2,
        "Em",
        "Vector Embeddings",
        "Foundation AI",
        "BASE.DATA-VEC-001",
        "/03_JUICE/",
        "lang",
        1,
        False,
        "High-dimensional semantic vector representations for multi-modal ingestion.",
        ("embedding", "vector", "semantic"),
    ),
    (
        3,
        "Lg",
        "Large Language Models",
        "Foundation AI",
        "BASE.ECO-LOG-001",
        "/01_LOGIC/",
        "core",
        1,
        False,
        "Core generative LLM execution engines across Gemini 4 elemental models.",
        ("llm", "gemini", "model"),
    ),
    (
        4,
        "Fc",
        "Function Calling",
        "Agentic Systems",
        "BASE.ECO-FNC-001",
        "/07_ORCHESTRA/",
        "agent",
        2,
        False,
        "Native tool binding, structured parameter extraction, and API execution.",
        ("function", "tool", "schema"),
    ),
    (
        5,
        "Vx",
        "Vector Search",
        "Database & RAG",
        "BASE.DATA-VEC-002",
        "/03_JUICE/",
        "lang",
        2,
        False,
        "Nearest-neighbor vector indexing via PostgreSQL pgvector and HNSW.",
        ("vector", "pgvector", "search"),
    ),
    (
        6,
        "Rg",
        "RAG Retrieval",
        "Database & RAG",
        "BASE.DATA-VEC-004",
        "/03_JUICE/",
        "lang",
        2,
        False,
        "Dense/sparse hybrid retrieval, HyDE, and grounded context provision.",
        ("rag", "retrieval", "citation"),
    ),
    (
        7,
        "Gr",
        "Guardrails & Safety",
        "Security & Linters",
        "BASE.ECO-SEC-001",
        "/05_ENTROPY/",
        "trust",
        3,
        True,
        "Deterministic prompt linters, boundary enforcement, and anti-hallucination checks.",
        ("guardrail", "safety", "security"),
    ),
    (
        8,
        "Mm",
        "Multimodal Perception",
        "Multimodal Media",
        "BASE.MEDIA-VEO-001",
        "/06_SYNTHESIS/",
        "lang",
        2,
        False,
        "Native video, audio, image, and text ingestion engines (Gemini 4, Veo 3).",
        ("multimodal", "vision", "audio"),
    ),
    (
        9,
        "Ag",
        "Agentic Execution",
        "Agentic Systems",
        "BASE.ECO-AGE-001",
        "/07_ORCHESTRA/",
        "agent",
        2,
        False,
        "Autonomous goal-oriented execution loops with stateful memory.",
        ("agent", "autonomous", "loop"),
    ),
    (
        10,
        "Fe",
        "Model Fine-Tuning",
        "Foundation AI",
        "BASE.ECO-TNE-001",
        "/04_FRACTAL/",
        "core",
        2,
        False,
        "Parameter-efficient fine-tuning (LoRA/QLoRA) and dataset alignment.",
        ("fine-tune", "lora", "training"),
    ),
    (
        11,
        "Fw",
        "Agent Frameworks",
        "System Architecture",
        "BASE.ECO-FRM-001",
        "/02_ARCH/",
        "sys",
        2,
        False,
        "FastMCP, LangGraph StateGraph, and typed orchestration backbones.",
        ("framework", "mcp", "orchestrat"),
    ),
    (
        12,
        "Re",
        "Red-Teaming QA",
        "Security & Linters",
        "BASE.ECO-SEC-002",
        "/05_ENTROPY/",
        "trust",
        3,
        True,
        "Adversarial prompt stress-testing and zero-trust pressure linting (PPT-01).",
        ("red-team", "adversarial", "audit"),
    ),
    (
        13,
        "Sm",
        "Small Spec Models",
        "Foundation AI",
        "BASE.ECO-MOD-001",
        "/01_LOGIC/",
        "core",
        1,
        False,
        "Low-latency micro-models (Gemini 4 Helium) for classification cascades.",
        ("small", "flash", "edge"),
    ),
    (
        14,
        "Ma",
        "Multi-Agent Swarms",
        "Agentic Systems",
        "BASE.ECO-SWM-001",
        "/07_ORCHESTRA/",
        "agent",
        3,
        False,
        "Heterogeneous agent DAG routing, consensus voting, and role specialization.",
        ("swarm", "multi-agent", "council"),
    ),
    (
        15,
        "Sy",
        "Synthetic Data Gen",
        "Foundation AI",
        "BASE.DATA-SYN-001",
        "/04_FRACTAL/",
        "core",
        2,
        False,
        "High-fidelity synthetic dataset creation for rubric evaluations.",
        ("synthetic", "eval", "dataset"),
    ),
    (
        16,
        "In",
        "Interpretability",
        "Safety & Governance",
        "BASE.GOV-INT-001",
        "/05_ENTROPY/",
        "trust",
        3,
        True,
        "Attention map inspection, citation attribution, and transparent reasoning.",
        ("interpret", "citation", "trace"),
    ),
    (
        17,
        "Th",
        "Thinking / CoT",
        "Reasoning Engines",
        "BASE.COGN-THK-001",
        "/01_LOGIC/",
        "agent",
        3,
        True,
        "Deep chain-of-thought metacognitive schema synthesis (MMM-001).",
        ("thinking", "reasoning", "cot"),
    ),
    (
        18,
        "Epa",
        "Enterprise Prompt Arch",
        "Master Prompt Lib",
        "RARE.PROMPT-EPA-001",
        "/02_ARCH/",
        "lang",
        2,
        False,
        "Single Source of Truth prompt architecture (EPA-001).",
        ("enterprise", "epa", "architecture"),
    ),
    (
        19,
        "Fmg",
        "FastMCP Gateway",
        "Transport & API",
        "RARE.ECO-MCP-001",
        "/07_ORCHESTRA/",
        "sys",
        3,
        False,
        "Streamable HTTP /mcp gateway and greenGPT semantic caching router.",
        ("fastmcp", "mcp", "gateway"),
    ),
    (
        20,
        "Ppt",
        "Pressure Tester",
        "Security & Linters",
        "RARE.ECO-SEC-002",
        "/05_ENTROPY/",
        "trust",
        3,
        True,
        "Triple-Lock prompt stress-testing linter (PPT-01).",
        ("pressure", "lint", "stress"),
    ),
    (
        21,
        "Dvi",
        "Dynamic Variable Ingest",
        "Context Ingestion",
        "RARE.ECO-DVI-001",
        "/03_JUICE/",
        "lang",
        2,
        False,
        "Dynamic long-context variable pre-filling specification (DVI-01).",
        ("variable", "context", "ingest"),
    ),
    (
        22,
        "Dda",
        "Deep Dive Audio",
        "Audio Engineering",
        "RARE.MEDIA-DDA-001",
        "/06_SYNTHESIS/",
        "lang",
        2,
        False,
        "Dual-host vocal coaching and NotebookLM audio overviews (DDA-01).",
        ("audio", "podcast", "notebook"),
    ),
    (
        23,
        "Veo",
        "Avatar Video Cue",
        "Video Generation",
        "RARE.MEDIA-VEO-001",
        "/06_SYNTHESIS/",
        "lang",
        2,
        False,
        "Veo 3 video script cues and avatar generation (VEO-01).",
        ("video", "veo", "avatar"),
    ),
    (
        24,
        "Mmm",
        "Metacognitive Mapping",
        "L2 Cognition",
        "RARE.COGN-MAP-001",
        "/02_ARCH/",
        "core",
        2,
        False,
        "Spatial canvas mind-mapping schema synthesis (MMM-001).",
        ("mindmap", "metacogn", "mapping"),
    ),
    (
        25,
        "Eig",
        "Enterprise AI Gov",
        "Governance & Risk",
        "RARE.ECO-GOV-003",
        "/08_ANCHOR/",
        "trust",
        3,
        True,
        "ISO 42001 compliance, AI Council Triad, and Linear escalation gates.",
        ("governance", "iso", "compliance"),
    ),
    (
        26,
        "Eos",
        "Enterprise Ops Suite",
        "Operations & AR",
        "RARE.ECO-OPS-002",
        "/07_ORCHESTRA/",
        "sys",
        2,
        False,
        "Client onboarding, AR recovery, and Gmail/Tasks lifecycle.",
        ("onboarding", "ops", "client"),
    ),
    (
        27,
        "Omg",
        "OMEGA Control Plane",
        "Control Planes",
        "APEX.ECO-OMEGA-002",
        "/01_LOGIC/",
        "agent",
        3,
        True,
        "10-step execution grammar and FastMCP swarm dispatcher (OMG-001).",
        ("omega", "control", "dispatcher"),
    ),
    (
        28,
        "Omni",
        "Omniskill Orchestrator",
        "Master Synthesis",
        "APEX.ECO-OMNI-001",
        "/06_SYNTHESIS/",
        "agent",
        3,
        True,
        "Multi-platform mesh synthesis engine (OMNI-001).",
        ("omni", "skill", "orchestrat"),
    ),
    (
        29,
        "Jgw",
        "Multi-Modal Workflow",
        "Perception Suite",
        "RARE.OPS-GEM-011",
        "/07_ORCHESTRA/",
        "lang",
        2,
        False,
        "10-capability multimodal Workspace workflow suite (JGW-001).",
        ("workspace", "multimodal", "workflow"),
    ),
    (
        30,
        "Sno",
        "SynthID Watermarking",
        "Safety & Governance",
        "RARE.SEC-SYN-001",
        "/05_ENTROPY/",
        "trust",
        3,
        False,
        "DeepMind SynthID digital watermarking for AI audio and visual assets.",
        ("watermark", "synthid", "provenance"),
    ),
    (
        31,
        "Lyr",
        "Lyria Audio Engine",
        "Generative Audio",
        "RARE.MEDIA-LYR-001",
        "/06_SYNTHESIS/",
        "lang",
        2,
        False,
        "Generative music composition, stem extraction, and dynamic soundtracking.",
        ("lyria", "music", "audio"),
    ),
    (
        32,
        "Wsf",
        "Workspace Studio Flows",
        "Automation",
        "BASE.OPS-WSF-001",
        "/07_ORCHESTRA/",
        "sys",
        2,
        False,
        "Event-driven cross-app triggers and automated daily summarization.",
        ("studio", "automation", "trigger"),
    ),
    (
        33,
        "Gcp",
        "Cloud Run & Vertex",
        "Multi-Cloud",
        "BASE.INFRA-GCP-001",
        "/02_ARCH/",
        "sys",
        2,
        False,
        "GCP serverless containerization, Vertex AI SDK, and Terraform manifests.",
        ("gcp", "vertex", "cloud"),
    ),
    (
        34,
        "Gha",
        "GitHub Actions CI/CD",
        "DevOps & SCM",
        "BASE.DEVOPS-GHA-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "Automated testing, linting, security scans, and quarantine gates.",
        ("github", "ci", "actions"),
    ),
    (
        35,
        "Gtl",
        "GitLab Auto DevOps",
        "DevOps & SCM",
        "BASE.DEVOPS-GTL-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "GitLab CI/CD pipelines, container registries, and SAST scanning.",
        ("gitlab", "devops", "sast"),
    ),
    (
        36,
        "Vsc",
        "VS Code Cloud IDE",
        "Developer Tools",
        "BASE.DEV-VSC-001",
        "/02_ARCH/",
        "sys",
        1,
        False,
        "IDE extensions, coding assistants, task runners, and debuggers.",
        ("vscode", "ide", "debug"),
    ),
    (
        37,
        "Art",
        "Airtable Relational DB",
        "Data Platforms",
        "BASE.DATA-ART-001",
        "/03_JUICE/",
        "sys",
        2,
        False,
        "Relational card schemas, webhooks, dynamic views, and metadata matrix.",
        ("airtable", "schema", "database"),
    ),
    (
        38,
        "Lin",
        "Linear Issue Engine",
        "Project Tracking",
        "BASE.OPS-LIN-001",
        "/07_ORCHESTRA/",
        "sys",
        2,
        False,
        "Cycle tracking, C-Suite escalation gates, and issue key tracking.",
        ("linear", "issue", "cycle"),
    ),
    (
        39,
        "Mir",
        "Miro Spatial Canvas",
        "Visual Mapping",
        "BASE.VIS-MIR-001",
        "/02_ARCH/",
        "lang",
        1,
        False,
        "Concept graphs, visual schema mapping, and spatial canvases.",
        ("miro", "visual", "diagram"),
    ),
    (
        40,
        "App",
        "AppSheet Field Telemetry",
        "Low-Code Apps",
        "BASE.APP-APS-001",
        "/03_JUICE/",
        "sys",
        2,
        False,
        "Enterprise mobile apps, offline caching, and long-context pre-filling.",
        ("appsheet", "mobile", "telemetry"),
    ),
    (
        41,
        "Gsh",
        "Google Sheets Master",
        "Master Registries",
        "BASE.DATA-GSH-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "Master registries, Apps Script automations, and structured exports.",
        ("sheets", "spreadsheet", "registry"),
    ),
    (
        42,
        "Eje",
        "ejesse.com Platform",
        "Web Platform",
        "APEX.WEB-EJE-001",
        "/06_SYNTHESIS/",
        "sys",
        3,
        True,
        "3D CubeUI matrix, bento-box grids, WebMCP, and edge deployment.",
        ("ejesse", "portal", "web"),
    ),
    (
        43,
        "Nlm",
        "NotebookLM Vaults",
        "Research Stack",
        "BASE.RES-NLM-001",
        "/08_ANCHOR/",
        "lang",
        2,
        False,
        "Dual NotebookLM vaults, source grounding, and citation exports.",
        ("notebooklm", "vault", "research"),
    ),
    (
        44,
        "Jb2",
        "JuiceBot 2 Engine",
        "Autonomous Core",
        "APEX.ECO-JB2-001",
        "/06_SYNTHESIS/",
        "agent",
        3,
        True,
        "Atomic challenge generator, answer-key grader, and pack drop simulator.",
        ("juicebot", "challenge", "grader"),
    ),
    (
        45,
        "Gkp",
        "Google Keep Capture",
        "Productivity",
        "BASE.PROD-GKP-001",
        "/03_JUICE/",
        "sys",
        1,
        False,
        "Quick note capture, tag taxonomy sync, and Keep-to-Tasks escalation.",
        ("keep", "capture", "note"),
    ),
    (
        46,
        "Gsch",
        "Google AI Search",
        "Search Grounding",
        "BASE.SCH-GSE-001",
        "/03_JUICE/",
        "lang",
        1,
        False,
        "Real-time web search grounding, citation markers, and Search Console.",
        ("search", "seo", "grounding"),
    ),
    (
        47,
        "Dpr",
        "Deep Research Agent",
        "Research Stack",
        "RARE.RES-DPR-001",
        "/04_FRACTAL/",
        "agent",
        3,
        False,
        "Multi-source research agents, recursive auditing, and briefings.",
        ("research", "audit", "briefing"),
    ),
    (
        48,
        "Gml",
        "Gmail Drafts API",
        "Communications",
        "BASE.COM-GML-001",
        "/07_ORCHESTRA/",
        "sys",
        1,
        False,
        "Automated outreach pipelines, draft funnels, and label sync.",
        ("gmail", "email", "outreach"),
    ),
    (
        49,
        "Gcal",
        "Google Calendar",
        "Scheduling",
        "BASE.OPS-GCL-001",
        "/07_ORCHESTRA/",
        "sys",
        1,
        False,
        "Catalyst calendars, deep focus blocks, and burnout buffer rest blocks.",
        ("calendar", "schedule", "focus"),
    ),
    (
        50,
        "Gspk",
        "Gemini Spark Skills",
        "Skill Catalog",
        "BASE.SKL-SPK-001",
        "/04_FRACTAL/",
        "agent",
        2,
        False,
        "6-phase skill building lifecycle, registered skills index, and drivers.",
        ("skill", "spark", "catalog"),
    ),
    (
        51,
        "Vrc",
        "Vercel Edge Hosting",
        "Multi-Cloud",
        "BASE.INFRA-VRC-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "Edge functions, App Router, and instant deployment rollback protection.",
        ("vercel", "deploy", "rollback"),
    ),
    (
        52,
        "Gdev",
        "Google Developer",
        "Cloud Platform",
        "BASE.DEV-GDEV-001",
        "/02_ARCH/",
        "sys",
        2,
        False,
        "GCP APIs, Firebase Auth/DB, Cloud Console, and VPC-SC perimeters.",
        ("developer", "api", "cloud"),
    ),
    (
        53,
        "Atl",
        "Atlassian Suite",
        "Enterprise Tools",
        "BASE.ENT-ATL-001",
        "/07_ORCHESTRA/",
        "sys",
        2,
        False,
        "Jira issue automation, Confluence knowledge base, and Bitbucket CI.",
        ("jira", "confluence", "enterprise"),
    ),
    (
        54,
        "Gbiz",
        "Google Business",
        "Business Admin",
        "BASE.ENT-GBZ-001",
        "/08_ANCHOR/",
        "trust",
        2,
        False,
        "Profile management, Admin Console, and Workspace security policies.",
        ("business", "admin", "policy"),
    ),
    (
        55,
        "Gep",
        "Gemini Enterprise Prompts",
        "Prompt Registry",
        "RARE.PROMPT-GEP-001",
        "/08_ANCHOR/",
        "lang",
        2,
        False,
        "Zero-Trust XML enterprise prompts and AI Council Triad alignment.",
        ("prompt", "registry", "council"),
    ),
    (
        56,
        "Frb",
        "Firebase Infrastructure",
        "Cloud Backend",
        "BASE.INFRA-FRB-001",
        "/03_JUICE/",
        "sys",
        2,
        False,
        "Firestore document vaults, Realtime DB, and Cloud Functions.",
        ("firebase", "firestore", "backend"),
    ),
    (
        57,
        "Gyr",
        "Gyro Sensor Telemetry",
        "Sensor Stack",
        "BASE.TEL-GYR-001",
        "/03_JUICE/",
        "core",
        1,
        False,
        "Gyroscopic motion telemetry, spatial orientation, and athletic pipelines.",
        ("sensor", "telemetry", "motion"),
    ),
    (
        58,
        "Cbt",
        "CubeBot Cloud Nodes",
        "Cloud Mesh",
        "RARE.INFRA-CBT-001",
        "/07_ORCHESTRA/",
        "agent",
        3,
        False,
        "Autonomous cloud worker nodes and 3D CubeUI spatial task dispatching.",
        ("cubebot", "cube", "worker"),
    ),
    (
        59,
        "Hdb",
        "HustleHack Card DB",
        "Game Database",
        "BASE.DATA-HDB-001",
        "/03_JUICE/",
        "sys",
        2,
        False,
        "138-card metadata matrix, rarity tiers, and visual URL bindings.",
        ("hustlehack", "card", "matrix"),
    ),
    (
        60,
        "Myp",
        "Maypo AI Consulting",
        "Consulting Engine",
        "RARE.ECO-MYP-001",
        "/06_SYNTHESIS/",
        "agent",
        2,
        False,
        "Empathetic AI advisory engine, client onboarding, and FastMCP gateway.",
        ("maypo", "consulting", "advisory"),
    ),
    (
        61,
        "Jbb",
        "Juice Bib Telemetry",
        "Athletic Pipeline",
        "RARE.TEL-BIB-001",
        "/03_JUICE/",
        "core",
        2,
        False,
        "Race bib optical identification and athletic recruiting pipelines.",
        ("bib", "optical", "recruiting"),
    ),
    (
        62,
        "Cui",
        "CubeUI 3D Interface",
        "3D Interfaces",
        "APEX.UI-CUI-001",
        "/06_SYNTHESIS/",
        "sys",
        3,
        True,
        "Interactive 3D CubeUI matrix, multi-dimensional rotation, and spatial UI.",
        ("cubeui", "3d", "interface"),
    ),
    (
        63,
        "Ytb",
        "JuicedUP YouTube",
        "Media & Video",
        "BASE.MED-YTB-001",
        "/06_SYNTHESIS/",
        "lang",
        1,
        False,
        "Video content automation, Veo devlog streaming, and channel telemetry.",
        ("youtube", "video", "media"),
    ),
    (
        64,
        "Hcd",
        "Hustle Card Design",
        "Visual Design",
        "BASE.VIS-HCD-001",
        "/06_SYNTHESIS/",
        "lang",
        1,
        False,
        "Batch card generator, QR payloads, and visual rarity styling.",
        ("design", "canva", "visual"),
    ),
    (
        65,
        "Caf",
        "Connectome AI Fusion",
        "Agent Architecture",
        "APEX.ARCH-CAF-001",
        "/02_ARCH/",
        "core",
        3,
        True,
        "Neural mesh inter-agent communication and dynamic model cascades.",
        ("connectome", "fusion", "neural"),
    ),
    (
        66,
        "Gems",
        "Google Gems Catalog",
        "System Prompts",
        "RARE.ECO-GEM-001",
        "/04_FRACTAL/",
        "lang",
        2,
        False,
        "Standalone persona prompts (HH Card Gem) and schema enforcement.",
        ("gem", "persona", "schema"),
    ),
    (
        67,
        "Jch",
        "Juice Chronicles Lore",
        "Archival Lore",
        "APEX.LORE-JCH-001",
        "/08_ANCHOR/",
        "core",
        3,
        True,
        "Collector holo-foil rarity variants (HH126-HH138) and signatures.",
        ("lore", "chronicles", "apex"),
    ),
    (
        68,
        "Hock",
        "hockhocking Footprint",
        "Git Repository",
        "RARE.GIT-HCK-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "hockhocking/master-prompt-library SSOT registry.",
        ("github", "hockhocking", "sst"),
    ),
    (
        69,
        "Jud",
        "juicedUPDev Org",
        "Git Organization",
        "RARE.GIT-JUD-001",
        "/08_ANCHOR/",
        "sys",
        2,
        False,
        "juicedUPDev org repositories, Maypo, and ejesse.com core codebase.",
        ("juicedup", "github", "org"),
    ),
    (
        70,
        "Ent",
        "JuicedUP ENT Flow",
        "Music Production",
        "RARE.MED-ENT-001",
        "/06_SYNTHESIS/",
        "lang",
        2,
        False,
        "Generative audio production, Lyria stems, and Flow triggers.",
        ("music", "audio", "flow"),
    ),
    (
        71,
        "Gnt",
        "Google Anti-Gravity",
        "Apex Scalability",
        "APEX.SYS-GNT-001",
        "/01_LOGIC/",
        "agent",
        3,
        True,
        "Friction-free operational velocity and zero-latency execution.",
        ("antigravity", "velocity", "sdk"),
    ),
    (
        72,
        "Skc",
        "Skill Creator Engine",
        "Skill Authoring",
        "RARE.SKL-SKC-001",
        "/04_FRACTAL/",
        "agent",
        2,
        False,
        "Dynamic SKILL.md registration, Pydantic plans, and 6-phase lifecycle.",
        ("skill", "creator", "lifecycle"),
    ),
)


def _derive_related(num: int, family: str, omega_unit: str) -> List[int]:
    """Compute bounded bidirectional capability edges anchored on Carbon #6 & neighbors."""
    edges: List[int] = []
    if num != 6:
        edges.append(6)
    for row in _RAW_72_ELEMENTS:
        r_num, _, _, _, _, r_omega, r_family, _, _, _, _ = row
        if r_num == num or r_num in edges:
            continue
        if r_family == family and abs(r_num - num) <= 12:
            edges.append(r_num)
        elif r_omega == omega_unit and len(edges) < 5:
            edges.append(r_num)
        if len(edges) >= 6:
            break
    return sorted(edges)


def _build_elements() -> List[Dict[str, Any]]:
    elements: List[Dict[str, Any]] = []
    for row in _RAW_72_ELEMENTS:
        (
            num,
            sym,
            name,
            category,
            call_number,
            omega_unit,
            family,
            level,
            hh050,
            desc,
            keywords,
        ) = row
        tier = call_number.split(".", 1)[0]
        elements.append(
            {
                "atomic_number": num,
                "symbol": sym,
                "name": name,
                "category": category,
                "capability_tier": tier,
                "call_number": call_number,
                "omega_unit": omega_unit,
                "ptoai_family": family,
                "level": level,
                "requires_hh050": hh050,
                "description": desc,
                "prompt_keywords": list(keywords),
                "related": _derive_related(num, family, omega_unit),
            }
        )
    return elements


PTOAI_72_ELEMENTS: List[Dict[str, Any]] = _build_elements()
PTOAI_72_BY_NUMBER: Dict[int, Dict[str, Any]] = {
    el["atomic_number"]: el for el in PTOAI_72_ELEMENTS
}


def compute_ptoai72_summary() -> Dict[str, Any]:
    """Return tier/family counts and deterministic SHA-256 digest for the 72-element matrix."""
    tier_counts = {"BASE": 0, "RARE": 0, "APEX": 0}
    family_counts: Dict[str, int] = {}
    for el in PTOAI_72_ELEMENTS:
        tier = el["capability_tier"]
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        fam = el["ptoai_family"]
        family_counts[fam] = family_counts.get(fam, 0) + 1
    canonical = json.dumps(
        PTOAI_72_ELEMENTS, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return {
        "total": len(PTOAI_72_ELEMENTS),
        "tiers": tier_counts,
        "families": family_counts,
        "sha256": hashlib.sha256(canonical).hexdigest(),
    }


def compute_ptoai72_sha256() -> str:
    """Return deterministic SHA-256 digest of the canonical 72-element matrix."""
    return compute_ptoai72_summary()["sha256"]


def _score_prompt_match(prompt: Dict[str, Any], keywords: set[str]) -> int:
    haystack = " ".join(
        [
            str(prompt.get("id", "")),
            str(prompt.get("title", "")),
            str(prompt.get("description", "")),
            str(prompt.get("category", "")),
            " ".join(str(t) for t in prompt.get("tags", [])),
        ]
    ).lower()
    return sum(2 for kw in keywords if kw in haystack)


def resolve_bound_prompts(
    element_numbers: Sequence[int],
    prompts: Sequence[Dict[str, Any]],
    cards: Sequence[Dict[str, Any]],
    limit: int = 6,
) -> Dict[str, List[Dict[str, Any]]]:
    """Bind selected 72-element capabilities to live prompts and HustleHack cards."""
    keywords: set[str] = set()
    for num in element_numbers:
        el = PTOAI_72_BY_NUMBER.get(num)
        if el:
            keywords.update(el["prompt_keywords"])
    if not keywords:
        keywords = {"prompt", "agent"}

    scored_prompts: List[Tuple[int, Dict[str, Any]]] = []
    for p in prompts:
        score = _score_prompt_match(p, keywords)
        if score > 0:
            scored_prompts.append(
                (
                    score,
                    {
                        "id": str(p.get("id", "")),
                        "title": str(p.get("title", p.get("id", ""))),
                        "category": str(p.get("category", "General")),
                        "variable_count": len(p.get("variables", [])),
                        "quality_score": p.get("quality_score", 100),
                        "match_score": score,
                    },
                )
            )
    scored_prompts.sort(key=lambda item: (-item[0], item[1]["id"]))

    matched_cards: List[Dict[str, Any]] = []
    for c in cards:
        blob = " ".join(
            [
                str(c.get("card_id", "")),
                str(c.get("name", c.get("card_name", ""))),
                str(c.get("mission", "")),
                str(c.get("category", "")),
            ]
        ).lower()
        if any(kw in blob for kw in keywords):
            matched_cards.append(
                {
                    "card_id": str(c.get("card_id", "")),
                    "name": str(c.get("name", c.get("card_name", ""))),
                    "block": str(c.get("block", "")),
                    "rarity": str(c.get("rarity", c.get("rarity_tier", "BASE"))),
                }
            )
        if len(matched_cards) >= 4:
            break

    return {
        "prompts": [item[1] for item in scored_prompts[:limit]],
        "cards": matched_cards,
    }


def _compute_trinity_72(staged: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    c_raw = 2 + sum(1 for el in staged if el["ptoai_family"] in {"core", "lang"})
    a_raw = 2 + sum(1 for el in staged if el["ptoai_family"] in {"agent", "sys"})
    p_raw = 1 + sum(2 for el in staged if el["ptoai_family"] == "trust")
    c_val = max(1, min(10, c_raw))
    a_val = max(1, min(10, a_raw))
    p_val = max(1, min(10, p_raw))
    while c_val + a_val + p_val > 24:
        if c_val >= a_val and c_val >= p_val and c_val > 1:
            c_val -= 1
        elif a_val >= p_val and a_val > 1:
            a_val -= 1
        elif p_val > 1:
            p_val -= 1
        else:
            break
    return {
        "C": c_val,
        "A": a_val,
        "P": p_val,
        "total": c_val + a_val + p_val,
        "max_bound": 24,
    }


def _check_reality_verdict(
    staged: Sequence[Dict[str, Any]],
    hh050_cleared: bool,
) -> Tuple[str, List[str]]:
    nums = {el["atomic_number"] for el in staged}
    warnings: List[str] = []
    blocked = any(el["requires_hh050"] for el in staged) and not hh050_cleared
    if blocked:
        warnings.append(
            "HH050_GATE_LOCKED: Clear HH050 / Triple-Lock for APEX or trust elements."
        )
    has_agent = bool({9, 14, 27, 28, 44} & nums)
    has_trust = bool({7, 12, 16, 20, 25} & nums)
    if has_agent and not has_trust:
        warnings.append(
            "GA-01 ADVISORY: Pair autonomous agents with #07 Gr / #12 Re / #16 In."
        )
    if blocked or (has_agent and not ({7, 12} <= nums) and not hh050_cleared):
        return "GA-01 BLOCK", warnings
    if has_trust:
        return "APPROVED", warnings
    return "TIER_2_SANDBOX", warnings


def _build_reality_sdk_snippets(
    reactor: Dict[str, Any],
    allotrope: Dict[str, Any],
    staged: Sequence[Dict[str, Any]],
    goal: str,
    gcp_project_id: Optional[str],
    gcp_location: str,
) -> Dict[str, str]:
    symbols = [el["symbol"] for el in staged]
    formula = " · ".join(f"{el['atomic_number']}:{el['symbol']}" for el in staged)
    project_lit = gcp_project_id or "<GCP_PROJECT_ID>"
    model_id = reactor["model_id"]
    # Encode every interpolated value as a source-language string literal.
    contents_lit = json.dumps(f"Simulate [{formula}] ({allotrope['id']}) for: {goal}")
    system_lit = json.dumps(
        f"S-Synthesis-710.PeriodicTableAIExplorer | Elements={symbols}"
    )
    goal_lit = json.dumps(goal)
    ts_system_lit = json.dumps(
        f"S-Synthesis-710.PeriodicTableAIExplorer [{','.join(symbols)}]"
    )
    part_lit = json.dumps(f"[{formula}] {goal}")

    python_genai = (
        '"""Reality-Modeling Synthesis (google-genai) — ejesse Console."""\n'
        "import os\n"
        "from google import genai\n"
        "from google.genai import types\n\n"
        'client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])\n'
        "response = client.models.generate_content(\n"
        f"    model={json.dumps(model_id)},\n"
        f"    contents={contents_lit},\n"
        "    config=types.GenerateContentConfig(\n"
        f"        system_instruction={system_lit},\n"
        f'        temperature={0.1 if allotrope["id"] == "DIAMOND_LOCKED" else 0.3},\n'
        "    ),\n"
        ")\n"
        "print(response.text)\n"
    )
    ts_ai_sdk = (
        'import { generateText } from "ai";\n\n'
        f"// Reality-Modeling Compound: {formula} | Allotrope: {allotrope['id']}\n"
        "const { text } = await generateText({\n"
        f"  model: {json.dumps('google/' + model_id)},\n"
        f"  system: {ts_system_lit},\n"
        f"  prompt: {goal_lit},\n"
        "});\n"
        "console.log(text);\n"
    )
    vertex_py = (
        '"""GCP Vertex AI Agent Platform (Tier R / Dry-Run Preview)."""\n'
        "import vertexai\n"
        "from google.genai import types as genai_types\n"
        "from vertexai import types\n\n"
        f"client = vertexai.Client(project={json.dumps(project_lit)}, "
        f"location={json.dumps(gcp_location)})\n"
        "prompt = types.Prompt(\n"
        "    prompt_data=types.PromptData(\n"
        f"        model={json.dumps(model_id)},\n"
        "        contents=[\n"
        "            genai_types.Content(\n"
        f"                parts=[genai_types.Part(text={part_lit})]\n"
        "            )\n"
        "        ],\n"
        "    )\n"
        ")\n"
        "# Tier M confirmation required before calling client.prompts.create_version(...)\n"
        "print('DRY_RUN_VALIDATED:', prompt.prompt_data.model)\n"
    )
    return {
        "python_google_genai": python_genai,
        "typescript_vercel_ai_sdk": ts_ai_sdk,
        "gcp_vertex_agent_platform": vertex_py,
    }


def simulate_reality_model(
    element_numbers: Sequence[int],
    reactor_symbol: str,
    allotrope_id: str,
    hh050_cleared: bool,
    goal: str,
    prompts: Sequence[Dict[str, Any]],
    cards: Sequence[Dict[str, Any]],
    gcp_project_id: Optional[str] = None,
    gcp_location: str = "global",
) -> Dict[str, Any]:
    """Simulate a prompt-bound reality model for any subset of the 72 AI elements."""
    unique_nums = [n for n in dict.fromkeys(element_numbers) if n in PTOAI_72_BY_NUMBER]
    staged = [PTOAI_72_BY_NUMBER[n] for n in unique_nums]
    reactor = REACTORS_BY_SYMBOL.get(reactor_symbol) or REACTORS_BY_SYMBOL["C"]
    allotrope = ALLOTROPES_BY_ID.get(allotrope_id) or ALLOTROPES_BY_ID["DIAMOND_LOCKED"]

    num_set = set(unique_nums)
    cohesion_edges = sum(
        1 for el in staged for target in el["related"] if target in num_set
    )
    estimated_latency_ms = int(
        round(reactor["latency_ms"] * allotrope["latency_factor"] + len(staged) * 35)
    )
    trinity = _compute_trinity_72(staged)
    verdict, warnings = _check_reality_verdict(staged, hh050_cleared)
    bound = resolve_bound_prompts(unique_nums, prompts, cards)
    snippets = _build_reality_sdk_snippets(
        reactor, allotrope, staged, goal, gcp_project_id, gcp_location
    )

    return {
        "prompt_id": "S-Synthesis-710.PeriodicTableAIExplorer",
        "legacy_alias": "BIB-710.PT72",
        "reactor": reactor,
        "allotrope": allotrope,
        "elements": staged,
        "element_formula": " + ".join(
            f"#{el['atomic_number']} {el['symbol']}" for el in staged
        ),
        "cohesion_edges": cohesion_edges,
        "estimated_latency_ms": estimated_latency_ms,
        "compression_headroom_bps": allotrope["headroom_bps"],
        "trinity_mosaic": trinity,
        "verdict": verdict,
        "warnings": warnings,
        "hh050_cleared": hh050_cleared,
        "goal": goal,
        "bound_prompts": bound["prompts"],
        "bound_cards": bound["cards"],
        "sdk_snippets": snippets,
    }


def build_trilayer_sync_bundle(
    prompts_overview: Dict[str, Any],
    cards_overview: Dict[str, Any],
    featured_prompts: Sequence[Dict[str, Any]],
    featured_cards: Sequence[Dict[str, Any]],
    gcp_project_id: Optional[str] = None,
    gcp_location: str = "global",
) -> Dict[str, Any]:
    """Assemble a portable Tri-Layer (HH / jU / ejesse.com), NotebookLM & GCP bundle."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    summary_72 = compute_ptoai72_summary()
    project_lit = gcp_project_id or "<GCP_PROJECT_ID>"

    manifest = {
        "schema": "ejesse.trilayer.sync.v1",
        "synced_at": now_iso,
        "layers": {
            "hustlehack": {
                "card_count": cards_overview.get("card_count", 138),
                "bundle_sha256": cards_overview.get("bundle_sha256", ""),
            },
            "juicedup_master_prompt_library": {
                "prompt_count": prompts_overview.get("prompt_count", 386),
                "variable_count": prompts_overview.get("variable_count", 1330),
                "bundle_sha256": prompts_overview.get("bundle_sha256", ""),
            },
            "ejesse_periodic_table_72": {
                "element_count": summary_72["total"],
                "tiers": summary_72["tiers"],
                "sha256": summary_72["sha256"],
            },
        },
        "reactors": [r["model_id"] for r in GEMINI_ELEMENT_REACTORS],
        "featured_prompts": list(featured_prompts[:12]),
        "featured_cards": list(featured_cards[:12]),
    }
    digest = hashlib.sha256(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    manifest["trilayer_bundle_sha256"] = digest

    notebooklm_lines = [
        "# Tri-Layer Ecosystem Sync Bundle (HH / jU / ejesse.com)",
        f"- **Timestamp:** `{now_iso}`",
        f"- **Tri-Layer SHA-256:** `{digest}`",
        f"- **Prompts:** {manifest['layers']['juicedup_master_prompt_library']['prompt_count']}",
        f"- **HustleHack Cards:** {manifest['layers']['hustlehack']['card_count']}",
        f"- **PTOAI Elements:** {summary_72['total']} (`{summary_72['tiers']}`)",
        "",
        "## 6 Gemini Element Reactor Models",
        *[
            f"- **{r['symbol']} ({r['atomic_mass']} u)** — `{r['model_id']}`: {r['role']}"
            for r in GEMINI_ELEMENT_REACTORS
        ],
        "",
        "## Featured Prompts",
        *[
            f"- `{p.get('id', '')}` — {p.get('title', '')} ({p.get('category', '')})"
            for p in featured_prompts[:12]
        ],
    ]

    gcp_agent_payload = {
        "id": "ejesse-pt72-architect",
        "base_agent": "antigravity-preview-09-2026",
        "project": project_lit,
        "location": gcp_location,
        "description": "Tri-layer reality-modeling architect for HH/jU/ejesse.com.",
        "system_instruction": (
            "Operate under S-Synthesis-710.PeriodicTableAIExplorer with "
            "Triple-Lock safety gates and SHA-256 provenance."
        ),
        "tools": [
            {"type": "code_execution"},
            {"type": "filesystem"},
            {"type": "google_search"},
        ],
        "safety_tier": "TIER_R_DRY_RUN",
    }

    gcp_prompts_py = (
        '"""Tier-R GCP Vertex AI Agent Platform Export (requires Tier M confirm to write)."""\n'
        "import vertexai\n\n"
        f'PROJECT_ID = "{project_lit}"\n'
        f'LOCATION_ID = "{gcp_location}"\n'
        "client = vertexai.Client(project=PROJECT_ID, location=LOCATION_ID)\n"
        "# Read-only listing (Tier R):\n"
        "# prompts = list(client.prompts.list())\n"
        f'print("Tri-layer SHA-256:", "{digest[:16]}")\n'
    )

    return {
        "trilayer_bundle_sha256": digest,
        "trilayer_manifest_json": manifest,
        "notebooklm_markdown": "\n".join(notebooklm_lines),
        "gcp_vertex_prompts_py": gcp_prompts_py,
        "gcp_managed_agent_json": gcp_agent_payload,
    }
