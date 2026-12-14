# VaniStream: 5-minute demo script

A walkthrough for presenting the project. Every question below was run on the real corpus on 15 Dec 2026, and the answers are in the [online demo](https://dazaiful71.github.io/AirInsight-VaniStream/demo/). Use that if the server can't run (no internet, no Gemini quota).

## Before you start

```bash
uvicorn chatbot_api:app --port 8000          # then open http://localhost:8000/newsroom
curl http://localhost:8000/health            # "generation_mode": "LIVE" means Gemini is connected
```

Corpus at the time of writing: 2,607 NewsOnAIR articles and 93 transcribed bulletins (21.7 h of audio), giving 11,286 chunks, Nov 2025 – Nov 2026. Without a Gemini key the same questions still work, but answers quote the sources instead (extractive mode).

## 1. The problem (30 s)

Open **Broadcasts**. *"AIR broadcasts hours of news a day. This is audio: you can't search it, and a general chatbot will make things up about it."* Open one bulletin to show the **timestamped transcript**: every sentence has its start and end second.

## 2. Ask by date and genre (1 min)

**Ask:** `What happened in sports on 8 November 2026?`

What to point out:
- **Understood as:** date 2026-11-08, genre Sports. The date is applied in SQL *before* any vector search, which is why every source is from 8 November.
- Every sentence ends with `[S#]`. Click one to jump to its source card.
- Audio sources show **Play mm:ss–mm:ss**. Press it to hear the exact sentence from the original AIR recording.

## 3. Ask about one programme (45 s)

**Ask:** `What did the Midday News report on 5 November 2026?`

- "Midday News" is recognised as a **programme filter**, so all sources are Midday News 14:00 sentences, with no News at Nine or articles mixed in.
- There are no topic words, so the system **browses** that bulletin in order instead of searching.

## 4. Explain and compare (1 min)

**Ask:** `Why did Asian markets rise on 10 November 2026?` The question type is **explain**, so the answer gives reasons, each cited.

**Ask:** `Compare the international news on 4 November and 9 November 2026`
- Two separate dates are read, and **only those two days** are searched (not the days in between).
- Sources alternate between the two dates, so both days are represented.

## 5. Time of day (30 s)

**Ask:** `What defence and security news was broadcast in the evening on 7 November 2026?`
- "Evening" becomes 17:00–20:59, and the genre becomes Defence & Security.

## 6. It refuses instead of guessing (30 s)

**Ask:** `What is the price of Bitcoin?`
- The answer is **"not covered"**, and no answer is generated.
- The best match is about something else, and "bitcoin" appears nowhere in the archive, so the relevance gate stops it before Gemini is called.

## 7. Under the hood (45 s)

Open **Analytics** (coverage, jobs, retrieval statistics), then the [architecture diagram](README.md#architecture):
- **Write path:** faster-whisper → sentences → MiniLM embeddings → novelty filter (cosine ≥ 0.85 = repeat) → 18 genres → FAISS + SQLite + FTS5.
- **Read path:** SQL prefilter → FAISS + BM25 → Reciprocal Rank Fusion → relevance gate → Gemini with mandatory citations → citation check.
- **Headline result:** with the date prefilter, 96.7% of top-5 passages come from the date asked, against 44.7% with vector search alone.

## If something goes wrong

| Symptom | What to say / do |
|---|---|
| Answers are quotes, not prose | Gemini is out of quota or has no key; the extractive fallback is working as designed. |
| First answer is slow | The embedding model warms up after startup (~20 s on CPU). |
| No internet | Use the [online demo](https://dazaiful71.github.io/AirInsight-VaniStream/demo/) from a phone hotspot, or the screenshots in the README. |
