"""API layer — transport & wiring.

Holds FastAPI routers, dependency-injection wiring (ports -> adapters), HTMX
template views, and SSE streaming endpoints. This layer composes the app: it
picks which adapter satisfies each domain port and hands it to the use cases.

CONCEPT: composition root (the one place concrete choices are made).
"""
