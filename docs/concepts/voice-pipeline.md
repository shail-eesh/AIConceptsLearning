# Concept: Voice pipeline & ticker disambiguation

## What it is
Hands-free interaction (F7): **speech-to-text** in, the existing text pipeline in the middle,
**text-to-speech** out — plus **ticker disambiguation** so an ambiguous spoken name ("Tata")
triggers a clarifying question instead of a wrong guess. Built last, as a thin layer over the
working text pipeline.

## Where implemented
- Voice UI: `src/portfoliopilot/api/templates/chat.html` (Web Speech `SpeechRecognition` in,
  `speechSynthesis` out).
- Disambiguation: `domain/disambiguation.py` (`disambiguate`, `needs_disambiguation`),
  endpoint `GET /v1/disambiguate` in `api/routers/chat.py`.
- Tests: `tests/domain/test_disambiguation.py`, `tests/api/test_voice_endpoints.py`.
- Grep marker: `# CONCEPT: disambiguation UX`.

## How it works here
The mic button starts the browser's Web Speech `SpeechRecognition` (lang `en-IN`); the
transcript fills the input and is sent through the *same* SSE chat pipeline as typed text —
voice is genuinely just a thin front-end layer (the master spec's "voice last, not first").
Replies are read aloud with `speechSynthesis` when "speak replies" is on.

**Disambiguation** is deterministic domain logic (a curated alias map), not an LLM guess:
`disambiguate("Tata")` returns `[TATAMOTORS, TATASTEEL, TCS, TATAPOWER]` and
`needs_disambiguation` is true, so the UI asks "which one?" — while `disambiguate("Tata
Motors")` resolves to a single ticker with no prompt. Keeping this deterministic means the
clarifying question is reliable and testable.

## Why this design
F7 + the master-spec sequencing ("thin layer over a working text pipeline"). Web Speech is
free and browser-native (₹0), with Whisper as the documented upgrade for accents/quality.
Disambiguation as code (not an LLM call) makes voice trustworthy — a wrong ticker guess would
be worse than a quick clarifying question.

## Pros / Cons
- **Pros:** ₹0 voice (browser-native); reuses the entire text pipeline unchanged; reliable,
  testable disambiguation; graceful (falls back to typing if speech isn't supported).
- **Cons:** Web Speech quality/availability varies by browser (Whisper is the upgrade);
  `en-IN` recognition struggles with some tickers (hence disambiguation); the alias map is
  curated and finite (extend as needed).

## Alternatives
- **Whisper API for STT:** better accents/quality, but costs money and adds latency; Web
  Speech first, Whisper as the documented upgrade path.
- **LLM-based disambiguation:** could infer intent, but risks a confident wrong guess and adds
  a call; a deterministic alias map + explicit prompt is safer and free.
- **Server-side STT/TTS:** more control, but heavier; the browser APIs are perfect for a demo.

## Interview Q&A
- **Q:** How did you add voice without rewriting the app? **A:** Web Speech STT fills the same
  input and sends through the identical SSE pipeline; TTS reads the reply. Voice is a thin
  front-end layer over the working text pipeline — built last, exactly as planned.
- **Q:** How do you handle "Tata" meaning four companies? **A:** Deterministic disambiguation:
  the name maps to candidate tickers and the UI asks which one, rather than the LLM guessing.
  It's code, so it's reliable and unit-tested.
- **Q:** Why Web Speech over Whisper? **A:** Free and browser-native for a demo; Whisper is the
  documented upgrade when accent/quality demands it.
