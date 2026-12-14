<div align="center">

# 📻 VaniStream

### All India Radio news, turned into a searchable, cited knowledge base

Ask a question in plain English and get an answer in which **every sentence cites its source**, then **play the exact second** of the original broadcast it came from.

[![Live demo](https://img.shields.io/badge/▶_Live_demo-try_it-d33a2c?style=for-the-badge)](https://dazaiful71.github.io/AirInsight-VaniStream/demo/)
[![Tests](https://github.com/Dazaiful71/AirInsight-VaniStream/actions/workflows/tests.yml/badge.svg)](https://github.com/Dazaiful71/AirInsight-VaniStream/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![FAISS](https://img.shields.io/badge/FAISS-vector%20search-0467DF)
![Gemini](https://img.shields.io/badge/Gemini-cited%20answers-8E75B2?logo=googlegemini&logoColor=white)
![Runs on CPU](https://img.shields.io/badge/runs%20on-CPU-555)

**[Try the demo](https://dazaiful71.github.io/AirInsight-VaniStream/demo/)** · [Screenshots](#screenshots) · [Architecture](#architecture) · [How a question is answered](#how-a-question-is-answered) · [Results](#results) · [Quick start](#quick-start) · [Full guide](docs/GUIDE.md)

<a href="https://dazaiful71.github.io/AirInsight-VaniStream/demo/"><img src="docs/images/demo.png" alt="VaniStream demo: a question, its cited answer and source cards" width="900"></a>

</div>

---

## Why

All India Radio broadcasts hours of news every day, but audio can't be searched. You can't ask *"what did the Midday News say about the elections on 5 November?"* without listening to every bulletin. Asking a general chatbot doesn't help either: it may invent an answer, and it can't point you to where the information came from.

VaniStream:

1. **Transcribes** AIR bulletins with word-level timestamps.
2. **Collects** NewsOnAIR articles.
3. **Removes** stories repeated across bulletins.
4. **Labels** everything with one of 18 genres.
5. **Indexes** everything by meaning, by keyword, and by date and time.

It answers **only** from that archive, cites every claim, and says *"not covered"* when the archive doesn't have the answer.

## Highlights

| | |
|---|---|
| 🎙️ **Speech to text** | faster-whisper (`small`, int8, CPU) with voice-activity detection and word timestamps. Each sentence knows its start and end second in the MP3. |
| 🧹 **De-duplication** | A sentence-embedding novelty filter drops headlines repeated across bulletins. It keeps 80.8% of sentences but **97.4% of the vocabulary**. |
| 🏷️ **18-genre taxonomy** | Decided in order: publisher category → keyword rules → desk rules → zero-shot NLI model as the last fallback (0.8% of articles). |
| 🔎 **Hybrid retrieval** | A SQL prefilter (date, time, programme, genre), then FAISS semantic search and BM25 keyword search, fused with Reciprocal Rank Fusion. |
| 🛡️ **Grounded answers** | A relevance gate refuses weak matches. Gemini may use only the retrieved sources and must cite `[S#]`. Uncited answers are retried, invalid citations are deleted, and a quote-only extractive fallback is used when needed. |
| ▶️ **Play the citation** | Every audio citation links to its exact time range in the original AIR recording. |
| 📡 **Live radio** | Live AIR streams are cut into 30 s windows with 5 s overlap and stitched at word level, so nothing is lost or doubled. |
| 📊 **Analytics** | A dashboard shows coverage, ingestion jobs, genre mix and retrieval and answer statistics. |
| 💸 **Zero cost** | Runs on a laptop CPU. Publish it free with a Cloudflare quick tunnel; the demo is hosted on GitHub Pages. |

## Live demo

**👉 [dazaiful71.github.io/AirInsight-VaniStream/demo](https://dazaiful71.github.io/AirInsight-VaniStream/demo/)**

The demo replays **real answers recorded from the running system**. Click any `[S#]` chip to jump to its source, and ▶ to hear the cited sentence from the original newsonair.gov.in recording. It covers:
- a **sports overview** of one day;
- a **programme-specific** question (*Midday News, 5 Nov*);
- a **why** question;
- a **two-date comparison**;
- an **evening-only** filter;
- a deliberate **refusal** (*"What is the price of Bitcoin?"*).

To run the full system yourself, see the [quick start](#quick-start). For a temporary public link to it, see [Put it online](#put-it-online-free).

## Screenshots

<table>
<tr>
<td width="50%"><img src="docs/images/chat.png" alt="Cited answer"><p align="center"><b>Ask:</b> a structured answer, every claim cited</p></td>
<td width="50%"><img src="docs/images/transcript.png" alt="Source cards and transcript"><p align="center"><b>Verify:</b> source cards, timestamped transcript, ▶ play</p></td>
</tr>
<tr>
<td><img src="docs/images/newsroom.png" alt="Newsroom"><p align="center"><b>Newsroom:</b> 2,607 NewsOnAIR articles by genre</p></td>
<td><img src="docs/images/broadcasts.png" alt="Broadcasts"><p align="center"><b>Broadcasts:</b> transcribed bulletins, live ingestion</p></td>
</tr>
<tr>
<td><img src="docs/images/analytics.png" alt="Analytics dashboard"><p align="center"><b>Analytics:</b> coverage, jobs, retrieval statistics</p></td>
<td><img src="docs/images/home.png" alt="Home page"><p align="center"><b>Home</b></p></td>
</tr>
</table>

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A1[NewsOnAIR articles<br/>WordPress REST API]
        A2[Bulletin MP3s<br/>archive pages]
        A3[Live AIR stream<br/>HLS / MP3]
    end
    subgraph Ingestion["Ingestion (write path)"]
        T[transcriber.py<br/>faster-whisper small int8<br/>VAD · word timestamps]
        N[nlp_pipeline.py · news_articles.py<br/>sentences / 150-word chunks<br/>MiniLM 384-d embeddings]
        D[novelty filter<br/>cosine ≥ 0.85 = repeat]
        G[taxonomy.py<br/>18 genres]
    end
    subgraph Storage["Storage (linked by faiss_id)"]
        F[(FAISS<br/>IndexFlatIP)]
        S[(SQLite<br/>segments · articles · broadcasts)]
        K[(FTS5<br/>BM25)]
    end
    subgraph Serving["Serving (read path)"]
        R[rag_engine.py<br/>parse → prefilter → hybrid search<br/>→ RRF → gate → context]
        L[Gemini<br/>google-genai]
        API[chatbot_api.py<br/>FastAPI · 34 endpoints]
        UI[Web UI<br/>newsroom · ask · analytics]
    end
    A1 --> N
    A2 --> T
    A3 --> T
    T --> N --> D --> G --> F & S & K
    UI <--> API --> R
    R <--> F & S & K
    R <--> L
```

<details>
<summary><b>Detailed architecture diagram: every block explained</b> (click to open)</summary>
<br>
<img src="docs/images/architecture.png" alt="Detailed VaniStream architecture">
</details>

**Key design choices**
- **Two stores, one key.** FAISS holds the vectors; SQLite holds the text and metadata; both are linked by `faiss_id`. SQL filters run before any vector maths, so "news on 6 Nov" never pulls in passages from other dates.
- **Chunk small, answer big.** A bulletin is indexed one sentence per chunk (each with its own audio timestamps), an article in ~150-word paragraph chunks. At answer time a hit grows into its neighbouring sentences or the whole article.
- **No framework.** The pipeline is hand-built and linear: no LangChain or LlamaIndex, and no hosted vector database. Every step is logged with a trace ID.
- **One process.** The FAISS index lives in memory and is updated under a lock, so the server runs one worker.

## How a question is answered

```mermaid
flowchart TD
    Q([Question]) --> P[parse_query<br/>date · time of day · programme · genre · topic]
    P --> T{Topic words?}
    T -- no --> B[Browse the period<br/>chronologically]
    T -- yes --> SQL[SQL prefilter<br/>allowed faiss_ids]
    SQL --> DS[Dense search<br/>FAISS top 30]
    SQL --> KS[Keyword search<br/>BM25 top 30]
    DS & KS --> RRF["Reciprocal Rank Fusion<br/>Σ 1/(60 + rank)"]
    RRF --> G1{Best cosine ≥ 0.40?}
    G1 -- no --> NC([Not covered])
    G1 -- yes --> G2{≥ 0.55, or topic<br/>words in archive?}
    G2 -- no --> NC
    G2 -- yes --> C[Top 6 sources S1–S6<br/>expand: ±1 sentence / whole article]
    B --> C
    C --> GEM[Gemini: only these sources,<br/>cite every claim]
    GEM --> V{Cited?}
    V -- no --> RT[Retry once] --> V2{Cited?}
    V2 -- no --> EX[Extractive answer<br/>quotes the sources]
    V -- yes --> VC[validate_citations<br/>remove invalid S#]
    V2 -- yes --> VC
    VC --> OUT([Answer + source cards + ▶ audio])
    EX --> OUT
```

<details>
<summary><b>Full flowchart and step-by-step walkthrough</b> (click to open)</summary>
<br>
<img src="docs/images/rag_flowchart.png" alt="RAG pipeline flowchart">
<br><br>
<img src="docs/images/rag_pipeline_detail.png" alt="RAG pipeline, 16 steps with a worked example">
</details>

## Results

Measured on the project's real data (Oct–Nov 2026 bulletins and NewsOnAIR articles). These are pilot evaluations; the full method is in the [research paper](research_paper/paper.md).

| What | Result |
|---|---|
| Two-tier retrieval: top-5 passages from the date asked (150 questions) | **96.7%**, against 44.7% for vector search alone |
| Novelty filter at λ = 0.85 (6,524 bulletin sentences) | 80.8% of sentences kept, **97.4% of the vocabulary** preserved |
| Retrieval latency (162 queries) | median **32.5 ms**, p95 54 ms |
| End-to-end answer, warm (Gemini) | median **2.1 s** |
| 12-question RAG set: hit rate / MRR | **1.0** / 0.808 |
| Citation validity / correctness | **1.0** / **1.0** |
| Groundedness (generative / extractive) | 0.84 / 0.91 |

**Current corpus:** 2,607 articles and 93 transcribed bulletins (21.7 h of audio), giving **11,286** searchable chunks across 18 genres, Nov 2025 – Nov 2026.

**Known limits (honest):**
- English only; Hindi and regional languages are planned.
- Transcription word error rate hasn't been measured, because there are no human reference transcripts. ASR mistakes such as "Amit Shah" heard as "Mitch Shaw" pass through.
- The relevance thresholds were set by hand. One off-topic question (FIFA) got past the gate on the 3 Nov set.
- One server process, so it doesn't scale out without a shared vector store.

## Tech stack

| Layer | Tools |
|---|---|
| Speech | faster-whisper (CTranslate2, int8), Silero VAD, ffmpeg / PyAV |
| NLP / ML | sentence-transformers `all-MiniLM-L6-v2`, NLTK, zero-shot NLI (`nli-MiniLM2-L6-H768` / `bart-large-mnli`), DistilBERT fine-tuning script |
| Retrieval | FAISS `IndexFlatIP`, SQLite FTS5 (BM25, Porter stemming), Reciprocal Rank Fusion |
| Generation | Google Gemini via `google-genai` (model fallback and cooldown, temperature 0.2) |
| Backend | FastAPI, Uvicorn, SQLite |
| Frontend | Vanilla HTML/CSS/JS, hand-written SVG charts |
| Ops | pytest (147 offline tests), GitHub Actions (tests + Docker smoke test), Docker, Cloudflare quick tunnel |

## Quick start

Requires **Python 3.11+**. FFmpeg is recommended (`winget install Gyan.FFmpeg`).

```bash
git clone https://github.com/Dazaiful71/AirInsight-VaniStream.git
cd AirInsight-VaniStream
python -m venv venv
.\venv\Scripts\activate            # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # optional: add GEMINI_API_KEY for written answers
```

Build the archive (incremental; safe to re-run):

```bash
python newsonair_ingest.py --articles 10 --broadcasts 1                    # small test batch
python newsonair_ingest.py --from 2026-11-01 --to 2026-11-12 --types midday,evening
```

Run it:

```bash
uvicorn chatbot_api:app --port 8000      # open http://localhost:8000
python -m pytest                         # 147 tests, offline, about a minute
```

Without a Gemini key, the app still answers, by quoting the retrieved sources (extractive mode).

### Keep it up to date

```powershell
.\daily_update.ps1                        # pull new articles and bulletins now
.\daily_update.ps1 -Register -At 07:30    # every day, via Windows Task Scheduler
```

If the server is running, the update runs inside it, so new items are searchable at once; otherwise the script runs the ingestion directly.

### Put it online (free)

```powershell
winget install --id Cloudflare.cloudflared -e
powershell -ExecutionPolicy Bypass -File .\start_public.ps1
```

This prints a public `https://….trycloudflare.com` link that stays live while your PC runs. Public mode rate-limits chat, and the admin and stream controls are locked. Docker and other hosting options are in the [full guide](docs/GUIDE.md#deployment-docker-eg-hugging-face-spaces).

## Project structure

```
├── chatbot_api.py        FastAPI server: 34 JSON endpoints + 3 pages
├── rag_engine.py         Query parsing, hybrid retrieval, relevance gate, grounded generation
├── gemini_client.py      The only module that calls the Gemini API (google-genai)
├── vector_store.py       FAISS + SQLite + FTS5 storage, prefilter, consistency checks
├── transcriber.py        faster-whisper speech-to-text with VAD and word timestamps
├── nlp_pipeline.py       Sentences, MiniLM embeddings, novelty filter, zero-shot genre
├── news_articles.py      Section-aware article chunking
├── taxonomy.py           18 genres and broadcast types
├── newsonair_ingest.py   NewsOnAIR articles + bulletins, incremental, date-range jobs
├── live_stream_ingest.py Live radio: windows, overlap stitching, reconnects
├── analytics.py · ai_health.py · ratelimit.py · tracing.py · config.py
├── static/               Web UI (home, newsroom, analytics)
├── tests/                147 offline tests
├── eval/ · eval_rag.py   Evaluation sets, reports, benchmarks
├── research_paper/       Paper (Markdown, Word, PDF), figures, reproducible stats
├── docs/                 Demo page (GitHub Pages), images, full guide
├── daily_update.ps1      Incremental update, optional daily schedule
└── start_public.ps1      Free public link via Cloudflare quick tunnel
```

## Learn more

- 📘 **[Full guide](docs/GUIDE.md):** setup, configuration, every ingestion mode, live streams, deployment, evaluation, design notes.
- 📄 **[Research paper](research_paper/paper.md):** method, experiments and limitations.
- 🎬 **[Demo walkthrough](DEMO.md):** a 5-minute script for presenting the project.

---

<sub>VaniStream is an independent academic project, not affiliated with Prasar Bharati or All India Radio. News content belongs to NewsOnAIR / AIR; the app links to the original articles and recordings.</sub>
